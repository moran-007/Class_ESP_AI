"""Explicit, bounded host plans executed on an existing Robot USB session.

Preflight issues queries only. Hardware RPCs remain sequential and are never
retried or rolled back. This coordinator serializes its own plans; callers must
not concurrently reconfigure or directly control the injected Robot elsewhere.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import re
import threading
from time import monotonic
from uuid import uuid4

from .errors import (ConnectionLostError, DeviceError, ProtocolError, RequestTimeout,
                     UnsupportedCapability)

TOOLS = ('light', 'servo', 'face', 'read_sensor', 'show_text')


def _int(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer in {low}..{high}')


@dataclass(frozen=True, slots=True)
class HardwareBindings:
    servo_name: str | None = None
    servo_min_angle: int = 30
    servo_max_angle: int = 150
    adc_pin: int | None = None
    screen: bool = False
    text_x: int = 0
    text_y: int = 20
    brightness: int = 16
    page_id: str | None = None
    text_index: int = 0

    def __post_init__(self):
        if self.servo_name is not None and (not isinstance(self.servo_name, str) or
            not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,23}', self.servo_name)):
            raise ValueError('servo_name must be a configured logical device name')
        _int(self.servo_min_angle, 'servo_min_angle', 0, 180)
        _int(self.servo_max_angle, 'servo_max_angle', 0, 180)
        if self.servo_min_angle >= self.servo_max_angle: raise ValueError('servo limits must increase')
        if self.adc_pin is not None: _int(self.adc_pin, 'adc_pin', 1, 20)
        if type(self.screen) is not bool: raise ValueError('screen must be bool')
        _int(self.text_x, 'text_x', 0, 319); _int(self.text_y, 'text_y', 0, 319)
        _int(self.brightness, 'brightness', 0, 32)
        _int(self.text_index, 'text_index', 0, 63)
        if self.page_id is not None:
            if not self.screen or not isinstance(self.page_id, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,23}',self.page_id):
                raise ValueError('page_id requires a valid named interactive screen page')


@dataclass(frozen=True, slots=True)
class PreparedPlan:
    payload: str
    created_at: float
    boot_id: str
    session_id: str
    token: str
    fingerprint: str

    def to_dict(self):
        return {'plan': json.loads(self.payload), 'created_at': self.created_at,
                'boot_id': self.boot_id, 'physical_verified': False}


@dataclass(frozen=True, slots=True)
class ExecutionReport:
    ok: bool
    steps: tuple
    error: str | None = None

    def to_dict(self):
        # Copy nested data so editing an exported report cannot edit the object.
        return json.loads(json.dumps({'ok': self.ok, 'steps': self.steps, 'error': self.error,
                                     'physical_verified': False}, ensure_ascii=False))


class ActionExecutor:
    """Owns no USB connection; close only invalidates this plan coordinator."""
    def __init__(self, robot, *, bindings=None, allowed_tools=TOOLS, max_age=30.0):
        self.robot = robot
        self._bindings = HardwareBindings() if bindings is None else bindings
        if not isinstance(self._bindings, HardwareBindings): raise ValueError('invalid bindings')
        if isinstance(allowed_tools, str): raise ValueError('allowed_tools must be a sequence')
        self._allowed = tuple(allowed_tools)
        if any(t not in TOOLS for t in self._allowed) or len(set(self._allowed)) != len(self._allowed):
            raise ValueError('unknown or duplicate tools')
        if isinstance(max_age,bool) or not isinstance(max_age,(float,int)) or not math.isfinite(max_age) or not 0 < max_age <= 300:
            raise ValueError('max_age must be finite and in (0,300] seconds')
        self.max_age = float(max_age)
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._epoch = 0
        self._closed = False
        self._prepared = None

    @property
    def bindings(self): return self._bindings

    def invalidate(self):
        # Safe to call from the GUI while a worker finishes; checked between RPCs.
        with self._state_lock:
            self._epoch += 1
            self._prepared = None

    def close(self):
        with self._state_lock:
            self._closed = True
            self._epoch += 1
            self._prepared = None

    def _live(self):
        if self._closed: raise ValueError('executor is closed')
        if getattr(self.robot, '_closed', False) or getattr(self.robot, '_closing', False):
            raise ConnectionLostError('device connection is closed')
        if getattr(self.robot, '_read_only', False): raise UnsupportedCapability('read-only connection cannot execute plans')
        return self.robot.get_info()

    def _preflight(self, value):
        from .agent import parse
        from .planning import parse_plan, unique_pairs, _invalid_constant
        if isinstance(value, dict):
            try: value = json.dumps(value,ensure_ascii=False,allow_nan=False)
            except (TypeError,ValueError) as e: raise ValueError('plan must be JSON data') from e
        if not isinstance(value,str) or len(value.encode('utf-8')) > 4096:
            raise ValueError('plan must be at most 4096 UTF-8 bytes')
        try:
            header = json.loads(value, object_pairs_hook=unique_pairs, parse_constant=_invalid_constant)
        except (ValueError, RecursionError) as e:
            raise ValueError('plan is not strict JSON') from e
        if isinstance(header, dict) and set(header) == {'actions'}:
            value = json.dumps({'reply':'', 'actions':parse_plan(value)},ensure_ascii=False)
        plan = parse(value, self._allowed)
        info = self._live()
        status = self.robot.get_status()
        if status.get('session_active') is not True or status.get('maintenance') is True or status.get('storage_fault') is True:
            raise ValueError('device has no healthy control session')
        program = status.get('program',{})
        if program.get('cleanup_required') is True: raise ValueError('Program requires cleanup first')
        running = program.get('running') is True
        b = self._bindings
        relevant = {'display': None, 'servo': None, 'adc': None,
                    'program': {k:program.get(k) for k in ('running','interactive','schema_version')}}
        caps = info.get('capabilities',{})
        for action in plan['actions']:
            kind = action['action']
            if running and not (kind == 'show_text' and b.page_id is not None and program.get('interactive') is True):
                raise ValueError('running Program owns outputs; only bound interactive page text is supported')
            capability = {'light':'builtin_led','servo':'servo','face':'display',
                          'show_text':'display','read_sensor':'adc'}[kind]
            if caps.get(capability) is not True: raise UnsupportedCapability(f'device lacks {capability}')
            if kind == 'servo':
                if b.servo_name is None: raise ValueError('servo tool is not bound')
                config = self.robot.config.get()
                mapping = config.get('session_config', config.get('config',{}))
                matches = [s for s in mapping.get('servos',[]) if s.get('name') == b.servo_name]
                if len(matches) != 1: raise ValueError('bound servo is not configured')
                servo = matches[0]
                low, high = servo.get('min_angle'), servo.get('max_angle')
                if type(low) is not int or type(high) is not int or not 0 <= low < high <= 180:
                    raise ProtocolError('invalid configured servo range')
                if not max(low,b.servo_min_angle) <= action['angle'] <= min(high,b.servo_max_angle):
                    raise ValueError('angle exceeds the actual configured/bound servo range')
                relevant['servo'] = servo
            elif kind in ('face','show_text'):
                if not b.screen: raise ValueError('screen tool is not bound')
                display = status.get('display',{})
                if display.get('active') is not True: raise ValueError('screen is not active')
                if not (type(display.get('width')) is int and type(display.get('height')) is int and
                        b.text_x < display['width'] and b.text_y < display['height']):
                    raise ValueError('text origin lies outside the active screen')
                if b.page_id is not None:
                    if kind != 'show_text' or not running or program.get('interactive') is not True:
                        raise ValueError('page binding requires a running interactive text page')
                text = action['text'] if kind == 'show_text' else action['expression']
                encoded = text.encode('utf-8')
                if not 1 <= len(encoded) <= 192 or any((ord(c)<32 and c!='\n') or 127<=ord(c)<=159 for c in text):
                    raise ValueError('screen text must be 1..192 UTF-8 bytes without control characters')
                config = self.robot.config.get()
                mapping = config.get('session_config',config.get('config',{}))
                wiring = mapping.get('display')
                if not isinstance(wiring, dict) or not wiring:
                    raise ValueError('screen wiring must be explicitly configured')
                relevant['display'] = {'status':{k:display.get(k) for k in ('active','panel','width','height')},
                                       'wiring':wiring}
            elif kind == 'read_sensor':
                if b.adc_pin is None: raise ValueError('sensor tool is not bound')
                pins = self.robot.list_pins()
                pin = next((p for p in pins if p.get('pin') == b.adc_pin),{})
                modes = status.get('gpio',[])
                if pin.get('adc') is not True or pin.get('reserved') is not False or pin.get('owner') not in ('','gpio'):
                    raise ValueError('ADC pin unavailable or claimed by a peripheral')
                if not any(g.get('pin')==b.adc_pin and g.get('mode')=='input' for g in modes):
                    raise ValueError('configure bound ADC as plain input first')
                relevant['adc'] = {'pin':b.adc_pin,'mode':'input'}
        fingerprint = json.dumps(relevant,sort_keys=True,separators=(',',':'),allow_nan=False)
        return plan, info, fingerprint

    def prepare(self, plan):
        if not self._lock.acquire(blocking=False): raise ValueError('another plan is executing')
        try:
            with self._state_lock:
                self._epoch += 1
                self._prepared = None
                epoch = self._epoch
            parsed, info, fingerprint = self._preflight(plan)
            ticket = PreparedPlan(json.dumps(parsed,ensure_ascii=False,separators=(',',':')),
                monotonic(), info['boot_id'], self.robot._session, uuid4().hex, fingerprint)
            with self._state_lock:
                if self._closed or self._epoch != epoch:
                    raise ValueError('plan preparation cancelled; prepare again')
                self._prepared = ticket
            return ticket
        finally: self._lock.release()

    preview = prepare

    def execute(self, ticket, *, confirmed=False):
        if type(confirmed) is not bool or not confirmed: raise ValueError('explicit confirmation is required')
        if not self._lock.acquire(blocking=False): raise ValueError('another plan is executing')
        try:
            if not isinstance(ticket,PreparedPlan) or self._prepared is not ticket:
                raise ValueError('plan is invalidated, foreign or already consumed')
            if not 0 <= monotonic()-ticket.created_at <= self.max_age:
                self.invalidate(); raise ValueError('prepared plan expired; prepare and confirm again')
            parsed, info, fingerprint = self._preflight(ticket.payload)
            if info['boot_id'] != ticket.boot_id or self.robot._session != ticket.session_id or fingerprint != ticket.fingerprint:
                self.invalidate(); raise ValueError('device, mapping or execution state changed')
            if self._prepared is not ticket or self._closed:
                raise ValueError('plan cancelled during preflight')
            steps = [{'action':a['action'],'status':'not_sent','result':None} for a in parsed['actions']]
            error = None
            for index, action in enumerate(parsed['actions']):
                if self._prepared is not ticket or self._closed:
                    error = 'plan cancelled; remaining actions not sent'; break
                try:
                    result = self._dispatch(action)
                except (RequestTimeout,ConnectionLostError,ProtocolError,OSError):
                    steps[index]['status'] = 'unknown'
                    error = 'device result unknown; action not retried'; break
                except (DeviceError,UnsupportedCapability,ValueError):
                    steps[index]['status'] = 'failed'
                    error = 'device rejected action; remaining actions not sent'; break
                else:
                    steps[index]['status'] = 'acknowledged'
                    steps[index]['result'] = result
            return ExecutionReport(error is None,tuple(steps),error)
        finally:
            self.invalidate()
            self._lock.release()

    def _dispatch(self, action):
        kind = action['action']; b = self._bindings
        if kind == 'light': return self.robot.led.color(action['color'],brightness=b.brightness)
        if kind == 'servo': return self.robot.servo.move(b.servo_name,action['angle'])
        if kind == 'read_sensor':
            return {'value':self.robot.adc.read(b.adc_pin),'pin':b.adc_pin,'physical_verified':False}
        if kind == 'show_text': text = action['text']
        else:
            from .planning import FACES
            text = FACES[action['expression']]
        if b.page_id is not None:
            return self.robot.program.set_page_text(b.page_id,b.text_index,text)
        # face is a named expression written as text; no fictitious face RPC.
        return self.robot.display.text(text,x=b.text_x,y=b.text_y,color='white')
