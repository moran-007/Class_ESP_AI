"""One explicit SDK connection shared by all operations in an experiment."""

from dataclasses import dataclass
import threading
import warnings
from typing import Any


@dataclass(frozen=True)
class HardwareConfig:
    port: str
    adc_pin: int | None = None
    servo_pin: int | None = None
    servo_name: str = 'lab_servo'
    servo_min_angle: int = 30
    servo_max_angle: int = 150
    screen_config: dict[str, Any] | None = None
    audio_config: dict[str, Any] | None = None
    brightness: int = 16

    def validate(self):
        if not isinstance(self.port, str) or not self.port.strip():
            raise ValueError('请明确填写本板串口')
        for name in ('adc_pin', 'servo_pin'):
            pin = getattr(self, name)
            if pin is not None and (type(pin) is not int or not 0 <= pin <= 48):
                raise ValueError(name + '须为0～48整数或不启用')
        if self.adc_pin is not None and not 1 <= self.adc_pin <= 20:
            raise ValueError('ESP32-S3 ADC引脚须为1～20')
        if not isinstance(self.servo_name, str) or not self.servo_name.isascii() or not self.servo_name.replace('_','a').isalnum() or not self.servo_name[0].isalpha() or len(self.servo_name)>24:
            raise ValueError('舵机名称须为ASCII逻辑名称')
        if (type(self.servo_min_angle) is not int or type(self.servo_max_angle) is not int
                or not 0 <= self.servo_min_angle < self.servo_max_angle <= 180):
            raise ValueError('舵机范围须由本人标定，且最小值小于最大值')
        if type(self.brightness) is not int or not 0 <= self.brightness <= 32:
            raise ValueError('RGB亮度须为0～32整数')
        for name in ('screen_config', 'audio_config'):
            config = getattr(self, name)
            if config is not None and (type(config) is not dict or not config):
                raise ValueError(name + '须为非空配置对象或不启用')


class HardwareConnection:
    def __init__(self, *, robot_factory=None, executor_factory=None, bindings_factory=None):
        self._robot_factory = robot_factory
        self._executor_factory = executor_factory
        self._bindings_factory = bindings_factory
        self.robot = None
        self.executor = None
        self.config = None
        self.generation = 0
        self._state_lock = threading.Lock()
        self._connecting = False
        self._releasing = False
        self._release_error = None
        self._release_thread = None

    @property
    def connected(self):
        return self.robot is not None

    @property
    def connecting(self):
        with self._state_lock:
            return self._connecting

    @property
    def releasing(self):
        with self._state_lock:
            return self._releasing

    @property
    def release_error(self):
        with self._state_lock:
            return self._release_error

    def _ensure_generation(self, generation):
        with self._state_lock:
            if generation != self.generation:
                raise ValueError('本次连接已取消，不继续配置硬件')

    def connect(self, config, *, expected_generation=None):
        config.validate()
        with self._state_lock:
            if self.connected or self._connecting or self._releasing:
                raise ValueError('已有连接、正在连接或正在释放；请等待释放完成')
            if expected_generation is not None and expected_generation != self.generation:
                raise ValueError('连接请求已取消')
            self._connecting = True
            self._release_error = None
            generation = self.generation
        robot = None
        try:
            if self._robot_factory is None or self._executor_factory is None or self._bindings_factory is None:
                from ai_robot import Robot, ActionExecutor, HardwareBindings
                robot_factory = self._robot_factory or Robot
                executor_factory = self._executor_factory or ActionExecutor
                bindings_factory = self._bindings_factory or HardwareBindings
            else:
                robot_factory, executor_factory, bindings_factory = self._robot_factory, self._executor_factory, self._bindings_factory
            robot = robot_factory(port=config.port.strip(), timeout=4)
            self._ensure_generation(generation)
            if config.servo_pin is not None or config.screen_config is not None or config.audio_config is not None:
                if robot.get_info().get('capabilities', {}).get('session_pin_claims') is not True:
                    raise ValueError('本界面要求session_pin_claims能力，避免临时实验改变持久接线')
            if config.servo_pin is not None:
                self._ensure_generation(generation)
                robot.servo.set(config.servo_pin, name=config.servo_name,
                                min_angle=config.servo_min_angle, max_angle=config.servo_max_angle)
            if config.screen_config is not None:
                self._ensure_generation(generation)
                robot.display.set(**config.screen_config)
            if config.audio_config is not None:
                self._ensure_generation(generation)
                robot.audio.set(**config.audio_config)
            self._ensure_generation(generation)
            robot.start()
            if config.adc_pin is not None:
                self._ensure_generation(generation)
                robot.analog.set(config.adc_pin)
            bindings = bindings_factory(servo_name=config.servo_name if config.servo_pin is not None else None,
                                        servo_min_angle=config.servo_min_angle, servo_max_angle=config.servo_max_angle,
                                        adc_pin=config.adc_pin, screen=config.screen_config is not None,
                                        brightness=config.brightness)
            executor = executor_factory(robot, bindings=bindings)
            info = robot.get_info()
            with self._state_lock:
                if generation != self.generation:
                    executor.close()
                    raise ValueError('连接期间已取消；本次设备会话已释放')
                self.robot, self.executor, self.config = robot, executor, config
                self.generation += 1
        except BaseException:
            if robot is not None:
                robot.close()
            raise
        finally:
            with self._state_lock:
                self._connecting = False
        return info

    def _require(self):
        return self._resources()[0]

    def _resources(self):
        with self._state_lock:
            if self.robot is None:
                raise ValueError('尚未显式连接硬件；当前仍为模拟实验')
            return self.robot, self.executor, self.config

    def read_adc(self):
        robot, _, config = self._resources()
        if config.adc_pin is None:
            raise ValueError('连接前请填写真实ADC引脚')
        return robot.adc.read(config.adc_pin)

    def record_audio(self, seconds=2):
        robot, _, config = self._resources()
        if config.audio_config is None:
            raise ValueError('连接前请启用并核验音频接线配置')
        return robot.audio.record(seconds)

    def execute(self, plan, *, confirmed=False):
        self._require()
        if confirmed is not True:
            raise ValueError('真实动作必须由本人显式确认')
        return self.execute_prepared(self.prepare(plan), confirmed=True)

    def prepare(self, plan):
        _, executor, _ = self._resources()
        return executor.prepare(plan)

    def execute_prepared(self, ticket, *, confirmed=False):
        _, executor, _ = self._resources()
        if confirmed is not True:
            raise ValueError('真实动作必须由本人显式确认')
        return executor.execute(ticket, confirmed=True)

    def invalidate(self):
        with self._state_lock:
            self.generation += 1
            executor = self.executor
        if executor is not None:
            executor.invalidate()

    def begin_disconnect(self):
        """Invalidate/detach synchronously; bounded SDK close runs off the UI thread.

        The release worker is non-daemon, so process exit does not abandon it.
        Reconnection is rejected until it finishes. An in-flight connect has its
        own non-daemon owner and observes this generation before publication.
        """
        with self._state_lock:
            if self._releasing:
                return self._release_thread
            self.generation += 1
            executor, robot = self.executor, self.robot
            self.executor = self.robot = self.config = None
            self._releasing = True
            self._release_error = None
            errors = []
            if executor is not None:
                try:
                    executor.invalidate()
                except Exception as failure:
                    errors.append(str(failure))
            def release():
                try:
                    if executor is not None:
                        try:
                            executor.close()
                        except Exception as failure:
                            errors.append(str(failure))
                    if robot is not None:
                        try:
                            robot.close()
                        except Exception as failure:
                            errors.append(str(failure))
                finally:
                    with self._state_lock:
                        self._release_error = RuntimeError('; '.join(errors)) if errors else None
                        self._releasing = False
                    if errors:
                        warnings.warn('硬件释放结果未完全确认：' + '; '.join(errors), RuntimeWarning)
            self._release_thread = threading.Thread(target=release,name='ai-maker-hardware-release',daemon=False)
            self._release_thread.start()
            return self._release_thread

    def disconnect(self):
        """Blocking convenience for non-UI callers; panels use begin_disconnect."""
        worker = self.begin_disconnect()
        worker.join()
        if self.release_error is not None:
            raise self.release_error
