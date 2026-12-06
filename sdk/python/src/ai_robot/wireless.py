"""A single wireless runtime node reached through the USB master's bridge.

ESP-NOW and LAN use the same protocol and the same explicit control lease.
No action, failed handshake or timed-out request is automatically replayed.
"""

from __future__ import annotations

import ipaddress
import json
import re
import secrets
import threading

from .errors import ConnectionLostError, DeviceError, ProtocolError, UnsupportedCapability
from .led_colors import _parse_rgb


_HEARTBEAT_INTERVAL = 1.0
_REMOTE_OPS = frozenset({
    "device.info", "device.status", "pins.list", "session.open",
    "session.heartbeat", "session.close", "outputs.stop", "gpio.setup",
    "gpio.read", "gpio.write", "gpio.release", "adc.read", "pwm.write", "led.set", "led.off",
    "pages.info", "pages.show", "pages.text", "display.begin", "display.fill",
    "display.text", "display.brightness", "display.release",
})
_MAC = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\Z")


def _unicast_mac(value):
    if not isinstance(value, str) or _MAC.fullmatch(value) is None:
        return False
    octets = bytes.fromhex(value.replace(":", ""))
    return any(octets) and not octets[0] & 1


def _peer_ip(value):
    if not isinstance(value, str):
        raise ValueError("预设地址必须为单播 IPv4 字符串")
    try:
        address = ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError:
        raise ValueError("预设地址必须为 IPv4，不能包含端口或前导零") from None
    octets = address.packed
    if not 1 <= octets[0] < 224 or octets[0] == 127 or not 1 <= octets[3] <= 254:
        raise ValueError("预设地址必须为有效单播 IPv4，不能以 0 或 255 结尾")
    return str(address)


def _integer(value, minimum, maximum, name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} 必须为 {minimum}～{maximum} 的整数")
    return value


class Wireless:
    """Configure one peer, then explicitly open its independent session.

    Pairing configuration is saved for the next manual reset; indicator
    configuration applies locally without reset. Neither reboots the board,
    closes USB or sends a command to the peer by itself. Shortcuts keep a key
    in RAM until one save attempt or disconnect; it is never logged.
    """

    def __init__(self, robot):
        self._robot = robot
        self._lock = threading.RLock()
        self._node = None
        self._closing = False
        self._presets = {}
        self._pending_reset = False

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

    def _check_edit(self):
        self._check()
        if self._robot._read_only:
            raise UnsupportedCapability("只读 USB 连接不能准备或保存配对")
        if self._node is not None:
            raise ValueError("请先关闭无线节点，再准备或保存配对")

    def configure_indicator(self, mode: str = "rgb", *, pin=None,
                            brightness: int = 8, connected_color=None,
                            traffic_color=None) -> dict:
        """Save this USB board's dedicated connection light without rebooting.

        Explicitly enter maintenance first and call start() after success.
        RGB reserves the built-in LED; GPIO reserves one active-high output.
        Use mode='off' to release it before ordinary LED/GPIO control. Only
        RGB accepts brightness (1..32); off/GPIO require its default of 8 and
        omit it from the request. Pin is required only for GPIO.

        Optional RGB colors use the same six names as led.color(), scaled
        by brightness, or an absolute (red, green, blue) tuple as led.set().
        Explicit colors require wireless_indicator_colors on this board.
        Omitted colors retain the firmware's green/blue defaults and remain
        compatible with the original wireless_indicator firmware.

        This never changes pairing presets, enters/exits maintenance, starts
        outputs, retries a request or forwards the operation to the peer.
        Read status()['indicator'] for configuration and runtime state.
        """
        with self._lock:
            self._check()
            if self._robot._info.get("capabilities", {}).get("wireless_indicator") is not True:
                raise UnsupportedCapability("连接灯需要两板均升级到支持 wireless_indicator 的专用固件")
            if self._robot._read_only:
                raise UnsupportedCapability("只读 USB 连接不能配置连接灯")
            if self._node is not None:
                raise ValueError("请先关闭无线节点，再通过本板 USB 配置连接灯")
            if mode not in ("off", "rgb", "gpio"):
                raise ValueError("mode 必须为 off、rgb 或 gpio")
            _integer(brightness, 1, 32, "brightness")
            options = {"mode": mode}
            if mode == "gpio":
                options["pin"] = _integer(pin, 0, 48, "pin")
            elif pin is not None:
                raise ValueError("只有 gpio 模式可以指定 pin")
            if mode == "rgb":
                options["brightness"] = brightness
            elif brightness != 8:
                raise ValueError("只有 rgb 模式可以指定 brightness；off/gpio 请保留默认值 8")
            colors = {name: value for name, value in
                      (("connected_color", connected_color), ("traffic_color", traffic_color))
                      if value is not None}
            if colors and mode != "rgb":
                raise ValueError("只有 rgb 模式可以指定 connected_color 或 traffic_color")
            if colors:
                if self._robot._info.get("capabilities", {}).get("wireless_indicator_colors") is not True:
                    raise UnsupportedCapability("自定义连接灯颜色需要两板均升级到支持 wireless_indicator_colors 的专用固件")
                options.update({name: _parse_rgb(value, brightness) for name, value in colors.items()})
            result = self._robot._request("wireless.indicator.configure", options)
        if result.get("saved") is not True or result.get("reboot_required") is not False:
            raise ProtocolError("连接灯配置回执无效；请查询状态确认，配置不会自动重发")
        return result

    def NOW(self, mac: str, *, index: int = 1, channel: int = 6) -> str:
        """Prepare an ESP-NOW group in RAM; pair(index) applies one peer."""
        with self._lock:
            self._check_edit()
            _integer(index, 1, 16, "预设编号")
            if not _unicast_mac(mac):
                raise ValueError("NOW 的 MAC 必须为非零单播 MAC 地址")
            _integer(channel, 1, 13, "channel")
            group = dict(self._presets.get(index, {}))
            group.update(mode="espnow", peer=mac.lower(), channel=channel, port=8765)
            self._presets[index] = group
            return mac.lower()

    def mac(self) -> str:
        """Read this board's STA MAC, including when no peer is configured."""
        with self._lock:
            value = self.status()["mac"]
            if not _unicast_mac(value):
                raise ProtocolError("本机 STA MAC 回执无效")
            return value.lower()

    def ip(self, index=None, address=None, *, port: int = 8765) -> str:
        """Read local DHCP IPv4, or get/set one of 16 RAM peer presets.

        ip() reads the local link; ip(3) reads group 3's LAN address;
        ip(3, address) prepares that LAN group, preserving its own code.
        Select it explicitly with pair(3); NOW groups return an empty string.
        No preset changes the board's own IP or creates another active peer.
        """
        with self._lock:
            self._check()
            if index is not None:
                _integer(index, 1, 16, "预设编号")
                if address is None:
                    group = self._presets.get(index, {})
                    return group.get("peer", "") if group.get("mode") == "lan" else ""
                self._check_edit()
                peer = _peer_ip(address)
                _integer(port, 1024, 65535, "port")
                group = dict(self._presets.get(index, {}))
                group.update(mode="lan", peer=peer, channel=6, port=port)
                self._presets[index] = group
                return peer
            if address is not None:
                raise ValueError("设置对端预设请提供 1～16 的预设编号；ip() 不设置本机 IP")
            if self._robot._info.get("capabilities", {}).get("wifi_provisioning") is not True:
                return ""
            if self.status()["mode"] == "espnow":
                return ""
            wifi = self._robot.wifi.status()
            if wifi.get("state") != "connected" or not isinstance(wifi.get("ip"), str):
                return ""
            try:
                value = ipaddress.IPv4Address(wifi.get("ip", ""))
            except ipaddress.AddressValueError:
                return ""
            first = value.packed[0]
            return str(value) if 1 <= first < 224 and first != 127 else ""

    def pairing_code(self, code=None, *, index: int = 1) -> str:
        """Generate once or stage this group's shared 32-hex code, without I/O.

        Give the same returned code to both boards. This is not a short PIN,
        and does not retrieve the key stored on a board.
        """
        with self._lock:
            self._check_edit()
            _integer(index, 1, 16, "预设编号")
            if code is not None:
                if not isinstance(code, str) or re.fullmatch(r"[0-9A-Fa-f]{32}", code) is None:
                    raise ValueError("配对码必须为 32 个十六进制字符")
                selected = code.lower()
            else:
                selected = self._presets.get(index, {}).get("key") or secrets.token_hex(16)
            self._presets.setdefault(index, {})["key"] = selected
            return selected

    配对码 = pairing_code

    def pair(self, index: int = 1) -> dict:
        """Apply exactly one complete RAM group to single-peer firmware.

        Complete attempts consume only that group's code even on failure.
        Addresses remain available, but this connection cannot save another
        group or control a node until reset/reconnect. No automatic reboot.
        """
        with self._lock:
            self._check_edit()
            _integer(index, 1, 16, "预设编号")
            if self._pending_reset:
                raise ValueError("当前固件只保存一个对端；本连接已尝试配对，请关闭连接、手动复位后重新连接")
            group = self._presets.get(index, {})
            if any(name not in group for name in ("mode", "peer", "key")):
                raise ValueError("所选组尚不完整：请设置该组 NOW/IP 地址及同组配对码")
            options = dict(group)
            del group["key"]
            self._pending_reset = True
            return self.configure(**options)

    配对 = pair

    def _discard_draft(self):
        """Erase RAM secrets/presets; safe only outside the parent's USB lock."""
        with self._lock:
            self._presets.clear()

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
            # Explicit configure never reads RAM groups and never removes a
            # pending-reset guard installed by pair().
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

    def node(self, index=None) -> RemoteNode:
        """Acquire the active peer, optionally checking one prepared group.

        With no index, group 1 is checked when present; otherwise the legacy
        active-peer entry is preserved. This never applies another group.
        """
        with self._lock:
            self._check()
            if self._robot._read_only:
                raise UnsupportedCapability("只读 USB 连接不能打开无线控制会话")
            if self._pending_reset:
                raise ValueError("已尝试保存配对；请关闭连接、手动复位后重新连接再控制从机")
            if self._node is not None:
                raise ValueError("当前主机已经打开无线节点，请先关闭原节点")
            selected = 1 if index is None and 1 in self._presets else index
            group = None
            if selected is not None:
                _integer(selected, 1, 16, "预设编号")
                group = self._presets.get(selected)
                if group is not None and "key" in group:
                    raise ValueError("所选组有待应用配对码；请先配对、手动复位并重新连接")
                if group is None or "peer" not in group:
                    raise UnsupportedCapability("所选组尚无地址；当前固件只支持一个已应用对端")
            state = self.status()
            if state["role"] != "master" or not state["configured"] or not state["ready"]:
                raise UnsupportedCapability("无线节点需要已配置且就绪的 master 固件")
            if group is not None:
                same = state["mode"] == group["mode"] and state["peer"].lower() == group["peer"].lower()
                same = same and (state["channel"] == group["channel"] if group["mode"] == "espnow"
                                 else state["port"] == group["port"])
                if not same:
                    raise UnsupportedCapability("当前固件只支持一个已应用对端；所选组与活动配置不符，请先配对该组、RESET并重连")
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
            self._discard_draft()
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
            raise UnsupportedCapability("无线节点仅支持状态、会话、板载灯、常规引脚和运行态屏幕操作")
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


class _RemoteScreen:
    def __init__(self, robot, master):
        self._robot = robot
        self._master = master

    def _check(self):
        if any(robot._info.get("capabilities", {}).get("wireless_display") is not True
               for robot in (self._master, self._robot)):
            raise UnsupportedCapability("无线屏幕需要主机和从机均更新至 0.11.0-dev.2 或以上专用固件（wireless_display）")


class _RemoteDisplay(_RemoteScreen):
    """Runtime drawing only; wiring, images and persistence stay local."""

    def begin(self) -> dict:
        self._check()
        return self._robot.display.begin()

    def fill(self, color="black") -> dict:
        self._check()
        return self._robot.display.fill(color)

    clear = fill

    def text(self, text: str, x: int = 0, y: int = 0, color="white") -> dict:
        self._check()
        return self._robot.display.text(text, x=x, y=y, color=color)

    def brightness(self, percent: int) -> dict:
        self._check()
        return self._robot.display.brightness(percent)

    def release(self) -> dict:
        self._check()
        return self._robot.display.release()


class _RemotePages(_RemoteScreen):
    """Show saved pages and change their runtime text without flash writes."""

    def info(self) -> dict:
        self._check()
        return self._robot.pages.info()

    def show(self, id: str = "home") -> dict:
        self._check()
        return self._robot.pages.show(id)

    def text(self, id: str, text: str) -> dict:
        self._check()
        return self._robot.pages.text(id, text)

    set_text = text


class RemoteNode:
    """Runtime pin, LED and screen control with its own heartbeat and lease.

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
        self.led = self._robot.led
        self.display = _RemoteDisplay(self._robot, wireless._robot)
        self.pages = _RemotePages(self._robot, wireless._robot)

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
