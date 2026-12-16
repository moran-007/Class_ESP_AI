"""Configure the board's dashboard over the local USB session."""

from ipaddress import IPv4Address
import re

from .errors import ProtocolError, UnsupportedCapability


_WIDGET_TYPES = ("status", "camera", "program")
_TOKEN = re.compile(r"[A-Za-z0-9_-]{16,64}")


def _label(value: str, limit: int, name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name}须为字符串")
    try:
        length = len(value.encode("utf-8"))
    except UnicodeEncodeError:
        raise ValueError(f"{name}须为有效的 UTF-8") from None
    if not 1 <= length <= limit or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value):
        raise ValueError(f"{name}须为 1～{limit} 个 UTF-8 字节，不能包含控制字符")
    return value


def _dashboard(title: str, widgets: list[dict[str, str]]) -> dict:
    title = _label(title, 48, "标题")
    if not isinstance(widgets, list) or not 1 <= len(widgets) <= 3:
        raise ValueError("widgets 须包含 1～3 个组件")
    result = []
    types = set()
    for widget in widgets:
        if not isinstance(widget, dict) or widget.keys() != {"type", "label"}:
            raise ValueError("组件须包含 type 和 label")
        kind = widget["type"]
        if kind not in _WIDGET_TYPES or kind in types:
            raise ValueError("组件类型须为 status、camera 或 program，且不能重复")
        result.append({"type": kind, "label": _label(widget["label"], 32, "组件名称")})
        types.add(kind)
    return {"title": title, "widgets": result}


def _dashboard_reply(reply: dict) -> dict:
    try:
        return _dashboard(reply["title"], reply["widgets"])
    except (KeyError, ValueError):
        raise ProtocolError("板载网页布局回执无效") from None


def _web_status(reply: dict) -> dict:
    try:
        result = {key: reply[key] for key in ("enabled", "active", "ip", "port", "editable", "error")}
        if any(type(result[key]) is not bool for key in ("enabled", "active", "editable")):
            raise ValueError
        ip = result["ip"]
        if not isinstance(ip, str) or (ip and str(IPv4Address(ip)) != ip):
            raise ValueError
        if type(result["port"]) is not int or not 1 <= result["port"] <= 65535:
            raise ValueError
        if not isinstance(result["error"], str):
            raise ValueError
    except (KeyError, ValueError):
        raise ProtocolError("板载网页状态回执无效") from None
    return result


class Web:
    """Read and configure the unified firmware's local dashboard."""

    def __init__(self, robot):
        self._robot = robot

    def _request(self, op, args=None):
        if self._robot._info.get("capabilities", {}).get("web_dashboard") is not True:
            raise UnsupportedCapability("当前固件未声明 web_dashboard 能力")
        return self._robot._request(op, args)

    def status(self) -> dict:
        """Return the dashboard's HTTP address, availability, and editing state."""
        return _web_status(self._request("web.status"))

    def configure(self, *, enabled: bool, token: str | None = None) -> dict:
        """Save the dashboard switch. Omit token to keep it, or pass an empty string to clear it."""
        if type(enabled) is not bool:
            raise ValueError("enabled 须为布尔值")
        if token is not None and (not isinstance(token, str) or (token and not _TOKEN.fullmatch(token))):
            raise ValueError("网页管理令牌须为 16～64 个 ASCII 字母、数字、下划线或连字符；空字符串清除")
        args = {"enabled": enabled}
        if token is not None:
            args["token"] = token
        return _web_status(self._request("web.configure", args))

    def dashboard(self) -> dict:
        """Read the saved title and ordered widgets."""
        return _dashboard_reply(self._request("web.dashboard.get"))

    def set_dashboard(self, *, title: str, widgets: list[dict[str, str]]) -> dict:
        """Save the title and ordered status, camera, or program widgets."""
        return _dashboard_reply(self._request("web.dashboard.set", _dashboard(title, widgets)))
