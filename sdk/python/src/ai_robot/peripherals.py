"""Session-scoped peripherals for the local teaching board."""

from .errors import ProtocolError, UnsupportedCapability

MAX_BYTES = 64
MAX_WS2812_PIXELS = 60


def _integer(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} 必须是 {low}～{high} 的整数")
    return value


def _transmit(data):
    if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_BYTES:
        raise ValueError("发送数据必须为不超过 64 字节的 bytes 或 bytearray")
    return list(data)


def _receive(reply, minimum, maximum):
    data = reply.get("rx")
    if not isinstance(data, list) or not minimum <= len(data) <= maximum or any(
        type(byte) is not int or not 0 <= byte <= 255 for byte in data
    ):
        raise ProtocolError("总线回执的字节数或内容无效")
    return bytes(data)


class _Peripheral:
    def __init__(self, robot, name):
        self._robot = robot
        self._name = name

    def _request(self, action, args=None):
        if self._robot._info.get("capabilities", {}).get(self._name) is not True:
            raise UnsupportedCapability(f"当前固件不支持 {self._name}")
        return self._robot._request(f"{self._name}.{action}", args)

    def _setup(self, pins, **settings):
        for name, value in pins.items():
            _integer(value, name, 0, 48)
        if len(set(pins.values())) != len(pins):
            raise ValueError("同一外设的信号必须使用不同 GPIO")
        return self._request("setup", {**pins, **settings})

    def release(self):
        return self._request("release")


class I2c(_Peripheral):
    def __init__(self, robot):
        super().__init__(robot, "i2c")

    def set(self, sda, scl, *, frequency=100000):
        return self._setup({"sda": sda, "scl": scl}, frequency=_integer(frequency, "frequency", 10000, 400000))

    def transfer(self, address, *, write=b"", read=0):
        _integer(address, "address", 0x08, 0x77)
        _integer(read, "read", 0, MAX_BYTES)
        data = _transmit(write)
        if not data and not read:
            raise ValueError("至少发送或接收一个字节")
        return _receive(self._request("transfer", {"address": address, "tx": data, "read": read}), read, read)


class Spi(_Peripheral):
    def __init__(self, robot):
        super().__init__(robot, "spi")

    def set(self, sck, miso, mosi, cs, *, frequency=1000000, mode=0):
        return self._setup({"sck": sck, "miso": miso, "mosi": mosi, "cs": cs},
                           frequency=_integer(frequency, "frequency", 10000, 8000000), mode=_integer(mode, "mode", 0, 3))

    def transfer(self, data):
        tx = _transmit(data)
        if not tx:
            raise ValueError("至少发送一个字节")
        return _receive(self._request("transfer", {"tx": tx}), len(tx), len(tx))


class Uart(_Peripheral):
    def __init__(self, robot):
        super().__init__(robot, "uart")

    def set(self, tx, rx, *, baudrate=9600):
        return self._setup({"tx": tx, "rx": rx}, baudrate=_integer(baudrate, "baudrate", 9600, 1000000))

    def write(self, data):
        tx = _transmit(data)
        if not tx:
            raise ValueError("至少发送一个字节")
        written = self._request("write", {"tx": tx}).get("written")
        if type(written) is not int or written != len(tx):
            raise ProtocolError("UART 发送回执长度无效")
        return written

    def read(self, size=MAX_BYTES):
        _integer(size, "size", 1, MAX_BYTES)
        return _receive(self._request("read", {"read": size}), 0, size)


class Encoder(_Peripheral):
    def __init__(self, robot):
        super().__init__(robot, "encoder")

    def set(self, a, b, *, filter_ns=1000):
        return self._setup({"a": a, "b": b}, filter_ns=_integer(filter_ns, "filter_ns", 0, 10000))

    def read(self):
        value = self._request("read").get("count")
        if type(value) is not int or not -(2**31) <= value < 2**31:
            raise ProtocolError("编码器计数回执无效")
        return value

    def clear(self):
        return self._request("clear")


class IrReceiver(_Peripheral):
    def __init__(self, robot):
        super().__init__(robot, "ir")

    def set(self, pin):
        return self._setup({"pin": pin})

    def read(self):
        reply = self._request("read")
        if "frame" not in reply:
            raise ProtocolError("红外解码回执缺少 frame")
        frame = reply["frame"]
        if frame is None:
            return None
        if (not isinstance(frame, dict) or not isinstance(frame.get("protocol"), str) or not frame["protocol"]
                or type(frame.get("address")) is not int or not 0 <= frame["address"] <= 0xffff
                or type(frame.get("command")) is not int or not 0 <= frame["command"] <= 0xffff
                or type(frame.get("repeat")) is not bool):
            raise ProtocolError("红外解码回执无效")
        return frame


class Ws2812(_Peripheral):
    def __init__(self, robot):
        super().__init__(robot, "ws2812")

    def set(self, pin, count, *, brightness=32):
        return self._setup({"pin": pin}, count=_integer(count, "count", 1, MAX_WS2812_PIXELS),
                           brightness=_integer(brightness, "brightness", 0, 255))

    def write(self, rgb):
        """Send a full frame of packed R, G, B bytes in pixel order."""
        if (not isinstance(rgb, (bytes, bytearray))
                or not 3 <= len(rgb) <= 3 * MAX_WS2812_PIXELS or len(rgb) % 3):
            raise ValueError("rgb 必须为完整的 RGB 字节序列，每颗灯 3 字节")
        return self._request("write", {"rgb": list(rgb)})

    def fill(self, red, green, blue):
        rgb = [_integer(value, "RGB 分量", 0, 255) for value in (red, green, blue)]
        return self._request("fill", {"rgb": rgb})

    def off(self):
        return self.fill(0, 0, 0)
