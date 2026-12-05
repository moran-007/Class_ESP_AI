"""A single wireless pin node reached through the USB master's bridge.

ESP-NOW and LAN use the same protocol and the same explicit control lease.
No action, failed handshake or timed-out request is automatically replayed.
"""

from __future__ import annotations

import ipaddress
import json
import re
import threading

from .errors import ConnectionLostError, DeviceError, ProtocolError, UnsupportedCapability


_HEARTBEAT_INTERVAL = 1.0
_REMOTE_OPS = frozenset({
    "device.info", "device.status", "pins.list", "session.open",
    "session.heartbeat", "session.close", "outputs.stop", "gpio.setup",
    "gpio.read", "gpio.write", "gpio.release", "adc.read", "pwm.write",
})
_MAC = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\Z")


def _unicast_mac(value):
    if not isinstance(value, str) or _MAC.fullmatch(value) is None:
        return False
    octets = bytes.fromhex(value.replace(":", ""))
    return any(octets) and not octets[0] & 1


class Wireless:
    """Configure one peer, then explicitly open its independent session.

    Configuration is saved for the next manual reset; it never reboots the
    board, closes USB or sends a command to the peer by itself. Keys are not
    retained on this Python object or included in validation errors.
    """

    def __init__(self, robot):
        self._robot = robot
        self._lock = threading.RLock()
        self._node = None
        self._closing = False

    def _check(self):
        if self._robot._closed or self._robot._closing or self._closing:
            raise ConnectionLostError("主机连接已经关闭")
        if self._robot._info.get("capabilities", {}).get("wireless_bridge") is not True:
            raise UnsupportedCapability("当前固件不支持 wireless_bridge，请使用专用主从固件")

    def status(self) -> dict:
        """Read local radio configuration; readiness is not a physical test."""
        self._check()
        result = self._robot._request("wireless.status")
        if (any(not isinstance(result.get(name), str)
                for name in ("role", "mode", "mac", "peer", "ip", "error"))
                or any(type(result.get(name)) is not bool for name in ("configured", "ready"))
                or type(result.get("channel")) is not int or not 0 <= result["channel"] <= 14
                or type(result.get("port")) is not int or not 0 <= result["port"] <= 65535
                or result.get("physical_verified") is not False):
            raise ProtocolError("无线状态回执缺少合法字段或错误声明了实物确认")
        return result

    def configure(self, *, mode: str, peer: str, key: str,
                  channel: int = 6, port: int = 8765) -> dict:
        """Save ESP-NOW MAC or LAN IPv4 settings for the next manual reset.

        key is exactly 32 hexadecimal characters (16 bytes). Both ends must
        use the same key, mode, channel and UDP port as applicable.
        """
        self._check()
        if mode not in ("espnow", "lan"):
            raise ValueError("mode 必须为 espnow 或 lan")
        if not isinstance(peer, str):
            raise ValueError("peer 必须为 ESP-NOW 单播 MAC 或局域网 IPv4 地址")
        if mode == "espnow":
            if not _unicast_mac(peer):
                raise ValueError("ESP-NOW peer 必须为非零单播 MAC 地址，例如 02:11:22:33:44:55")
        else:
            try:
                address = ipaddress.IPv4Address(peer)
            except ipaddress.AddressValueError:
                raise ValueError("LAN peer 必须为 IPv4 地址，端口通过 port 设置") from None
            octets = address.packed
            if (not 1 <= octets[0] < 224 or octets[0] == 127
                    or not 1 <= octets[3] <= 254):
                raise ValueError("LAN peer 必须为有效单播 IPv4 地址")
        if not isinstance(key, str) or re.fullmatch(r"[0-9A-Fa-f]{32}", key) is None:
            raise ValueError("key 必须为 32 个十六进制字符")
        if type(channel) is not int or not 1 <= channel <= 13:
            raise ValueError("channel 必须为 1～13 的整数")
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError("port 必须为 1024～65535 的整数")
        with self._lock:
            self._check()
            if self._node is not None:
                raise ValueError("请先关闭无线节点，再修改无线配置")
            try:
                result = self._robot._request("wireless.configure",
                    dict(mode=mode, peer=peer, key=key, channel=channel, port=port))
            except DeviceError as error:
                # Validation never echoes a key; keep that guarantee even if
                # a device includes the supplied key in its rejection text.
                if key in error.message:
                    raise DeviceError(error.code, error.message.replace(key, "[redacted]"),
                                      error.request_id) from None
                raise
        if result.get("saved") is not True or result.get("reboot_required") is not True:
            raise ProtocolError("无线配置回执无效；请查询状态并手动确认，配置不会自动重发")
        return {"saved": True, "reboot_required": True}

    def node(self) -> RemoteNode:
        """Acquire one peer; only pin I/O, status, stop and close are exposed."""
        with self._lock:
            self._check()
            if self._robot._read_only:
                raise UnsupportedCapability("只读 USB 连接不能打开无线控制会话")
            if self._node is not None:
                raise ValueError("当前主机已经打开无线节点，请先关闭原节点")
            state = self.status()
            if state["role"] != "master" or not state["configured"] or not state["ready"]:
                raise UnsupportedCapability("无线节点需要已配置且就绪的 master 固件")
            node = RemoteNode(self)
            self._node = node
            return node

    def _release(self, node):
        with self._lock:
            if self._node is node:
                self._node = None

    def _close(self):
        # Never hold the parent's request lock (or this registry lock) while
        # waiting for a child heartbeat: that heartbeat may need both.
        with self._lock:
            self._closing = True
            node = self._node
        if node is not None:
            node.close()


class _TunnelTransport:
    """One nested protocol response buffered for an internal Robot reader."""

    def __init__(self, parent):
        self._parent = parent
        self._closed = False
        self._buffer = bytearray()

    def write(self, data: bytes) -> None:
        if self._closed:
            raise ConnectionLostError("无线节点连接已经关闭")
        request = json.loads(data)
        if not isinstance(request, dict) or request.get("op") not in _REMOTE_OPS:
            raise UnsupportedCapability("无线节点首版仅支持状态、会话和常规引脚操作")
        result = self._parent._request("wireless.request", {"request": request})
        reply = result.get("response")
        if (not isinstance(reply, dict) or reply.get("kind") != "response"
                or type(reply.get("protocol_version")) is not int or reply["protocol_version"] != 1
                or reply.get("request_id") != request.get("request_id")
                or type(reply.get("ok")) is not bool or not isinstance(reply.get("code"), str)):
            raise ProtocolError("无线节点返回了不匹配或无效的协议回执；动作结果可能未知")
        self._buffer.extend(json.dumps(reply, ensure_ascii=False, separators=(",", ":"),
                                       allow_nan=False).encode("utf-8") + b"\n")

    def read(self, size: int, timeout: float) -> bytes:
        if self._closed:
            raise ConnectionLostError("无线节点连接已经关闭")
        result = bytes(self._buffer[:size])
        del self._buffer[:size]
        return result

    def close(self) -> None:
        self._closed = True
        self._buffer.clear()


class RemoteNode:
    """A pin-only view of one slave with a separate heartbeat and lease.

    The internal reader allows at least two seconds for a remote response.
    The parent's explicit USB timeout still controls the outer request and
    is never silently increased; the normal parent default is two seconds.
    """

    def __init__(self, wireless):
        # Local import avoids client -> wireless -> client import recursion.
        from .client import Robot
        self._wireless = wireless
        self._close_lock = threading.Lock()
        self._robot = Robot(transport=_TunnelTransport(wireless._robot),
                            timeout=max(2.0, wireless._robot._timeout),
                            heartbeat_interval=_HEARTBEAT_INTERVAL)
        self.gpio = self._robot.gpio
        self.adc = self._robot.adc
        self.pwm = self._robot.pwm
        self.digital = self._robot.digital
        self.analog = self._robot.analog

    def get_info(self) -> dict:
        return self._robot.get_info()

    def get_status(self) -> dict:
        return self._robot.get_status()

    def list_pins(self) -> list[dict]:
        return self._robot.list_pins()

    def stop(self) -> dict:
        return self._robot.stop()

    def close(self) -> None:
        with self._close_lock:
            try:
                self._robot.close()
            finally:
                self._wireless._release(self)

    def __enter__(self) -> RemoteNode:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if exc_type is None:
            self.close()
        else:
            try:
                self.close()
            except Exception:
                pass  # Keep the learner's original exception visible.
