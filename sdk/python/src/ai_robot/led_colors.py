"""Private board-RGB parsing shared by ordinary LED and indicator commands."""


_NAMED_RGB = {
    "red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1),
    "yellow": (1, 1, 0), "white": (1, 1, 1), "off": (0, 0, 0),
}


def _channel(value, label):
    if type(value) is not int or not 0 <= value <= 32:
        raise ValueError(f"{label} 必须为 0～32 的整数")
    return value


def _rgb_channels(*, red=0, green=0, blue=0):
    return {"red": _channel(red, "red"),
            "green": _channel(green, "green"),
            "blue": _channel(blue, "blue")}


def _named_rgb(name, brightness=16):
    if not isinstance(name, str) or name not in _NAMED_RGB:
        raise ValueError("颜色须为 red/green/blue/yellow/white/off")
    _channel(brightness, "brightness")
    red, green, blue = _NAMED_RGB[name]
    return _rgb_channels(red=red * brightness, green=green * brightness, blue=blue * brightness)


def _parse_rgb(color, brightness):
    if isinstance(color, str):
        return _named_rgb(color, brightness)
    if isinstance(color, tuple) and len(color) == 3:
        return _rgb_channels(red=color[0], green=color[1], blue=color[2])
    raise ValueError("连接灯颜色须为 red/green/blue/yellow/white/off 或三项 0～32 整数的 RGB 元组")
