"""Session-owned control of motors, stepper drivers and PWM ESCs."""

import re

from .peripherals import _Peripheral, _integer


def _motor_name(name):
    if not isinstance(name, str) or re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,23}", name) is None:
        raise ValueError("电机名称必须以英文字母开头，最多 24 个字母、数字或下划线")
    return name


def _enable_polarity(value):
    if type(value) is not bool:
        raise ValueError("enable_active_low 必须为布尔值")
    return value


class Motor(_Peripheral):
    """Set and drive a named DC motor using signed duty percentages."""

    def __init__(self, robot):
        super().__init__(robot, "motor")

    def set(self, name, *, pwm_pin, dir_pin=None, in1_pin=None, in2_pin=None,
            enable_pin=None, enable_active_low=False, frequency=1000,
            timeout_ms=500, reversal_ms=20):
        name = _motor_name(name)
        pins = {"pwm_pin": pwm_pin}
        if dir_pin is not None and in1_pin is None and in2_pin is None:
            pins["dir_pin"] = dir_pin
        elif dir_pin is None and in1_pin is not None and in2_pin is not None:
            pins.update(in1_pin=in1_pin, in2_pin=in2_pin)
        else:
            raise ValueError("选择一个 dir_pin，或同时指定 in1_pin 和 in2_pin")
        if enable_pin is not None:
            pins["enable_pin"] = enable_pin
        return self._setup(
            pins,
            name=name,
            enable_active_low=_enable_polarity(enable_active_low),
            frequency=_integer(frequency, "frequency", 100, 50000),
            timeout_ms=_integer(timeout_ms, "timeout_ms", 50, 6000),
            reversal_ms=_integer(reversal_ms, "reversal_ms", 5, 1000),
        )

    def write(self, name, speed):
        return self._request("write", {"name": _motor_name(name), "speed": _integer(speed, "speed", -100, 100)})

    def stop(self, name):
        return self._request("stop", {"name": _motor_name(name)})

    def arm(self, name):
        return self._request("arm", {"name": _motor_name(name)})

    def status(self, name):
        return self._request("status", {"name": _motor_name(name)})

    def release(self, name):
        return self._request("release", {"name": _motor_name(name)})


class Stepper(_Peripheral):
    """Run finite relative moves on a STEP/DIR/EN driver."""

    def __init__(self, robot):
        super().__init__(robot, "stepper")

    def set(self, step_pin, dir_pin, enable_pin, *, enable_active_low=True,
            max_speed=400, acceleration=400):
        return self._setup(
            {"step_pin": step_pin, "dir_pin": dir_pin, "enable_pin": enable_pin},
            enable_active_low=_enable_polarity(enable_active_low),
            max_speed=_integer(max_speed, "max_speed", 20, 2000),
            acceleration=_integer(acceleration, "acceleration", 10, 10000),
        )

    def move(self, steps):
        steps = _integer(steps, "steps", -200000, 200000)
        if steps == 0:
            raise ValueError("steps 必须为非零整数")
        return self._request("move", {"steps": steps})

    def stop(self):
        return self._request("stop")

    def status(self):
        return self._request("status")


class Esc(_Peripheral):
    """Arm and drive a single forward-only 50 Hz PWM ESC."""

    def __init__(self, robot):
        super().__init__(robot, "esc")

    def set(self, pin, *, idle_us=1000, max_us=2000, arm_ms=2000, timeout_ms=500):
        idle_us = _integer(idle_us, "idle_us", 900, 1500)
        max_us = _integer(max_us, "max_us", 1000, 2200)
        if max_us <= idle_us:
            raise ValueError("max_us 必须大于 idle_us")
        return self._setup(
            {"pin": pin},
            idle_us=idle_us,
            max_us=max_us,
            arm_ms=_integer(arm_ms, "arm_ms", 500, 5000),
            timeout_ms=_integer(timeout_ms, "timeout_ms", 50, 6000),
        )

    def arm(self):
        return self._request("arm")

    def write(self, throttle):
        return self._request("write", {"throttle": _integer(throttle, "throttle", 0, 100)})

    def disarm(self):
        return self._request("disarm")

    def status(self):
        return self._request("status")
