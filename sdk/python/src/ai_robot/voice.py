"""Voice gateway access and configuration for the ESP32 voice assistant."""

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from http.client import HTTPException
import ipaddress
import json
import math
import re
import ssl
from threading import Event, Lock, Thread, current_thread
from time import monotonic, sleep
from urllib import error, parse, request

from .audio import AudioClip, MAX_PCM_BYTES, SAMPLE_RATE, SAMPLE_WIDTH, _duration, _int
from .errors import ConnectionLostError, ProtocolError, RobotError, UnsupportedCapability


class VoiceError(RobotError):
    """A gateway failure or local cancellation, with a known job ID if available."""

    def __init__(self, message: str, *, code: str = "protocol_error", job_id: str | None = None):
        super().__init__(message)
        self.code = code
        self.job_id = job_id


_QUOTA_MESSAGE = "AI 服务额度已用尽或余额不足，请联系管理员"
_DEFAULT_VOICE_URL = "https://voice.bsnlch.xyz"
_QUOTA_MARKER = re.compile(
    r"\b(?:insufficient_quota|insufficient_user_quota|quota_?exhausted|insufficient_balance)\b"
    r"|额度(?:不足|(?:已)?用尽)|余额不足|insufficient (?:account )?balance",
    re.IGNORECASE,
)


def _device_id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{3,64}", value):
        raise ValueError("设备 ID 须为 3～64 个字母、数字或 ._:-")
    return value


def _device_token(value: str, label: str = "设备 Token") -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[!-~]{1,512}", value):
        raise ValueError(f"请填写{label}；不能包含空格、换行或非 ASCII 字符")
    return value


_STANDALONE_PROTOCOL = "voice_gateway_v1"
_STANDALONE_PROTOCOLS = (_STANDALONE_PROTOCOL, "openai_compatible", "custom_json")
_HOST_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
_JSON_FIELD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_DIRECT_SETTINGS = ("model", "stt_model", "tts_model", "tts_voice", "auth_header", "prompt_field", "reply_path")


def _standalone_url(url: str, protocol: str) -> str:
    message = "服务器须为 HTTPS 地址，可使用 ASCII 主机名或 IPv4，地址中不能填写凭据、查询参数或片段"
    if (not isinstance(url, str) or not url or not url.isascii()
            or "?" in url or "#" in url or any(ord(char) <= 32 or ord(char) == 127 for char in url)):
        raise ValueError(message)
    try:
        endpoint = parse.urlsplit(url)
        port = endpoint.port
    except ValueError:
        raise ValueError(message) from None
    if (endpoint.scheme != "https" or not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]{1,5})?", endpoint.netloc)
            or port == 0):
        raise ValueError(message)

    host = endpoint.hostname
    labels = host.split(".")
    if len(host) > 253 or any(not _HOST_LABEL.fullmatch(label) for label in labels):
        raise ValueError(message)
    if all(label.isdigit() for label in labels):
        try:
            host = str(ipaddress.IPv4Address(host))
        except ValueError:
            raise ValueError(message) from None

    path = endpoint.path
    if protocol == _STANDALONE_PROTOCOL:
        if path not in ("", "/", "/voice-api/v1", "/voice-api/v1/"):
            raise ValueError("语音网关地址须为 HTTPS 根地址或 /voice-api/v1")
        path = ""
    else:
        if (not re.fullmatch(r"[A-Za-z0-9._~/-]*", path) or "//" in path
                or any(part in (".", "..") for part in path.split("/"))):
            raise ValueError("服务器路径仅支持 ASCII 字母、数字和 ._~/-，路径段须非空且不能为 . 或 ..")
        path = (path.rstrip("/") or "/v1") if protocol == "openai_compatible" else (path or "/")

    origin = f"https://{host}" + (f":{port}" if port not in (None, 443) else "")
    address = origin + path
    if len(address) > 255:
        raise ValueError("板载语音服务器地址最多 255 个 ASCII 字节")
    return address


def _direct_name(name: str, field: str, limit: int) -> str:
    if not isinstance(name, str) or not 1 <= len(name) <= limit or not re.fullmatch(r"[A-Za-z0-9._:/-]+", name):
        raise ValueError(f"{field} 须为 1～{limit} 个 ASCII 字母、数字或 ._:/-")
    return name


def _direct_settings(protocol: str, *, model: str, stt_model: str, tts_model: str, tts_voice: str,
                     auth_header: str, prompt_field: str, reply_path: str) -> dict:
    if protocol == "openai_compatible":
        _direct_name(model, "model", 128)
        if (auth_header, prompt_field, reply_path) != ("Authorization", "text", "answer"):
            raise ValueError("自定义鉴权头和 JSON 字段仅适用于 custom_json")
    elif model != "":
        raise ValueError("custom_json 通过 prompt_field 构造请求，无需填写 model")

    if auth_header not in ("Authorization", "X-API-Key", "Api-Key"):
        raise ValueError("auth_header 须为 Authorization、X-API-Key 或 Api-Key")
    if not isinstance(prompt_field, str) or len(prompt_field) > 64 or not _JSON_FIELD.fullmatch(prompt_field):
        raise ValueError("prompt_field 须为最长 64 字符的 ASCII 字段名")
    if (not isinstance(reply_path, str) or not 1 <= len(reply_path) <= 128
            or any(not _JSON_FIELD.fullmatch(part) and not re.fullmatch(r"[0-9]{1,5}", part)
                   for part in reply_path.split("."))):
        raise ValueError("reply_path 须为最长 128 字符的点分 JSON 路径，支持字段名和数组下标")
    return {
        "model": model,
        "stt_model": _direct_name(stt_model, "stt_model", 128),
        "tts_model": _direct_name(tts_model, "tts_model", 128),
        "tts_voice": _direct_name(tts_voice, "tts_voice", 64),
        "auth_header": auth_header,
        "prompt_field": prompt_field,
        "reply_path": reply_path,
    }


def _standalone_audio(button_pin: int, options: dict) -> dict:
    audio = {key: options[key] for key in ("bclk", "ws", "din", "dout", "sd", "mic_channel", "volume")}
    pins = [_int(button_pin, 0, 48, "button_pin")]
    pins.extend(_int(audio[key], 0, 48, key) for key in ("bclk", "ws", "din", "dout"))
    sd = _int(audio["sd"], -1, 48, "sd")
    if sd != -1:
        pins.append(sd)
    if len(set(pins)) != len(pins):
        raise ValueError("按键与音频信号的 GPIO 须互不重复")
    if audio["mic_channel"] not in ("left", "right"):
        raise ValueError("mic_channel 须为 left 或 right")
    _int(audio["volume"], 0, 100, "volume")
    return audio


def _standalone_status(reply: dict) -> dict:
    try:
        status = {key: reply[key] for key in ("enabled", "active", "state", "error", "physical_verified")}
        if (type(status["enabled"]) is not bool or type(status["active"]) is not bool
                or not isinstance(status["state"], str) or not isinstance(status["error"], str)
                or status["physical_verified"] is not False):
            raise ValueError
        if status["enabled"]:
            protocol = reply["protocol"]
            if protocol not in _STANDALONE_PROTOCOLS:
                raise ValueError
            url = reply["url"]
            _standalone_url(url, protocol)
            status.update(
                url=url,
                protocol=protocol,
                button_pin=reply["button_pin"],
                record_seconds=_int(reply["record_seconds"], 1, 10, "record_seconds"),
                audio=_standalone_audio(reply["button_pin"], reply["audio"]),
            )
            if protocol != _STANDALONE_PROTOCOL:
                direct = reply["direct"]
                settings = _direct_settings(protocol, **{key: direct[key] for key in _DIRECT_SETTINGS})
                speech_url = direct["speech_url"]
                if speech_url != "" or protocol == "custom_json":
                    _standalone_url(speech_url, "openai_compatible")
                status["direct"] = {**settings, "speech_url": speech_url}
    except (KeyError, TypeError, ValueError):
        raise ProtocolError("板载语音助手状态回执无效") from None
    return status


def _reports_quota(value, depth=0):
    if isinstance(value, str):
        return bool(_QUOTA_MARKER.search(value))
    if isinstance(value, dict) and depth < 4:
        return any(_reports_quota(value.get(key), depth + 1) for key in ("code", "type", "message", "detail", "error"))
    return False


def _check_cancel(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise VoiceError("已停止本地等待；服务器已接收的任务可能仍在运行", code="cancelled")


def _read_limited(response, limit, deadline, cancel_event=None):
    data = bytearray()
    while len(data) <= limit:
        _check_cancel(cancel_event)
        if monotonic() >= deadline:
            raise VoiceError("读取 AI 服务响应超时，请稍后手动重试", code="timeout")
        block = response.read1(min(65536, limit + 1 - len(data)))
        _check_cancel(cancel_event)
        if not block:
            break
        data.extend(block)
    return data


def _http_failure(exc, deadline, cancel_event=None):
    status = exc.code
    with exc:
        _check_cancel(cancel_event)
        if status == 401:
            return VoiceError("AI 服务 HTTP 401：Token 已失效或设备 ID 不匹配，请更新本机 AI 配置",
                              code="invalid_credentials")
        if status == 402:
            return VoiceError(_QUOTA_MESSAGE, code="quota_exhausted")
        if status == 429:
            try:
                if exc.headers.get_content_type() == "application/json":
                    data = _read_limited(exc, 4096, deadline, cancel_event)
                    if len(data) <= 4096 and _reports_quota(json.loads(data)):
                        return VoiceError(_QUOTA_MESSAGE, code="quota_exhausted")
            except VoiceError as failure:
                if failure.code == "cancelled":
                    raise
            except (OSError, HTTPException, ValueError, RecursionError):
                _check_cancel(cancel_event)
            return VoiceError("AI 服务正在限流，请稍后手动重试（HTTP 429）", code="rate_limited")
    detail = {
        403: "设备没有此接口权限",
        404: "检查服务器地址、接口版本或任务是否过期",
        413: "录音太长，请缩短后再试",
        503: "AI 服务未就绪或已停用",
    }.get(status)
    if 300 <= status < 400:
        detail = "不跟随重定向，请填写最终服务器地址"
    return VoiceError(f"AI 服务 HTTP {status}" + (f"：{detail}" if detail else ""), code="http_error")


@dataclass(frozen=True, slots=True)
class VoiceReply:
    job_id: str
    recognized_text: str
    answer_text: str
    audio: AudioClip | None = None


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class VoiceClient:
    """Use the same HTTP endpoints and device credentials as the original robot."""

    def __init__(self, url: str, device_id: str | None = None, token: str | None = None, *, timeout: float = 90):
        if not isinstance(url, str) or not url or any(ord(char) <= 32 or ord(char) == 127 for char in url):
            raise ValueError("请填写有效的 AI 服务器地址")
        try:
            endpoint = parse.urlsplit(url)
            port = endpoint.port
        except ValueError:
            raise ValueError("请填写有效的 AI 服务器地址") from None
        host = endpoint.hostname
        if (endpoint.scheme not in {"http", "https"} or not host or port == 0 or endpoint.username is not None
                or endpoint.query or endpoint.fragment or endpoint.path.rstrip("/") not in {"", "/voice-api/v1"}):
            raise ValueError("请填写服务器根地址或 /voice-api/v1 地址，不要在 URL 中填写凭据")
        if endpoint.scheme == "http":
            try:
                loopback = ipaddress.ip_address(host).is_loopback
            except ValueError:
                loopback = host == "localhost"
            if not loopback:
                raise ValueError("远程 AI 服务器须使用 HTTPS；HTTP 仅用于本机测试")
        if type(timeout) not in (int, float) or not 0 < timeout <= 300 or not math.isfinite(timeout):
            raise ValueError("timeout 须为大于 0 且不超过 300 秒的数值")
        self._base = f"{endpoint.scheme}://{endpoint.netloc}/voice-api/v1"
        self._headers: dict[str, str] = {}
        if device_id is not None:
            self.AIID(device_id)
        if token is not None:
            self.AItoken(token)
        self._timeout = timeout
        self._opener = request.build_opener(request.ProxyHandler({}), _NoRedirect())

    def AIID(self, device_id: str) -> None:
        """Set the registered device ID in memory without making a request."""
        self._headers["X-Device-ID"] = _device_id(device_id)

    def AItoken(self, token: str) -> None:
        """Set the device Token in memory without making a request."""
        self._headers["Authorization"] = f"Bearer {_device_token(token)}"

    set_device_id = AIID
    set_token = AItoken

    def _fetch(self, path, *, deadline, limit, status, body=None, content_type=None, cancel_event=None):
        _check_cancel(cancel_event)
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise VoiceError("等待 AI 服务超时，请稍后手动重试", code="timeout")
        headers = self._headers.copy()
        if content_type is not None:
            headers["Content-Type"] = content_type
        call = request.Request(self._base + path, data=body, headers=headers)
        try:
            with self._opener.open(call, timeout=min(15, remaining)) as response:
                if response.status != status:
                    raise VoiceError(f"AI 服务返回意外的 HTTP 状态：{response.status}")
                if response.headers.get("Content-Encoding", "identity").lower() not in {"", "identity"}:
                    raise VoiceError("AI 服务返回了不支持的压缩响应")
                length = response.headers.get("Content-Length")
                if length is not None:
                    if not length.isascii() or not length.isdecimal() or len(length) > 12 or int(length) > limit:
                        raise VoiceError("AI 服务响应长度无效或超过上限")
                    length = int(length)
                data = _read_limited(response, limit, deadline, cancel_event)
                if len(data) > limit or (length is not None and len(data) != length):
                    raise VoiceError("AI 服务响应过大或不完整")
                return bytes(data), response.headers
        except error.HTTPError as exc:
            raise _http_failure(exc, deadline, cancel_event) from None
        except (OSError, HTTPException) as exc:
            _check_cancel(cancel_event)
            reason = exc.reason if isinstance(exc, error.URLError) else exc
            if isinstance(reason, TimeoutError):
                raise VoiceError("等待 AI 服务超时，请稍后手动重试", code="timeout") from None
            if isinstance(reason, ssl.SSLError):
                raise VoiceError("AI 服务 HTTPS 连接失败，请检查服务器证书和电脑时间",
                                 code="tls_error") from None
            raise VoiceError("连接 AI 服务失败，请检查电脑网络和服务器地址", code="connection_error") from None

    def _json(self, path, deadline, *, body=None, content_type=None, cancel_event=None):
        data, _ = self._fetch(path, deadline=deadline, limit=128 * 1024, status=202 if body is not None else 200,
                              body=body, content_type=content_type, cancel_event=cancel_event)
        try:
            result = json.loads(data)
        except (ValueError, RecursionError):
            raise VoiceError("AI 服务返回的 JSON 无效") from None
        if not isinstance(result, dict):
            raise VoiceError("AI 服务未返回任务对象")
        return result

    @staticmethod
    def _wait_options(on_text, on_segment, after_segment, cancel_event):
        if on_text is not None and not callable(on_text):
            raise ValueError("on_text 须为接收一个文字片段的函数")
        if on_segment is not None and not callable(on_segment):
            raise ValueError("on_segment 须为接收段号、文字和 AudioClip 的函数")
        if type(after_segment) is not int or after_segment < -1:
            raise ValueError("after_segment 须为大于或等于 -1 的整数")
        if after_segment != -1 and on_text is None and on_segment is None:
            raise ValueError("after_segment 须与 on_text 或 on_segment 一起使用")
        if cancel_event is not None and not isinstance(cancel_event, Event):
            raise ValueError("cancel_event 须为 threading.Event 或 None")

    @staticmethod
    def _job_path(job_id):
        if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{32}", job_id):
            raise ValueError("job_id 须为服务器返回的 32 位小写十六进制任务编号")
        return f"/jobs/{job_id}"

    @staticmethod
    def _job_error(job):
        if _reports_quota(job.get("error")):
            return VoiceError(_QUOTA_MESSAGE, code="quota_exhausted")
        return VoiceError("AI 服务任务失败，请用任务编号查看服务器日志", code="job_failed")

    @staticmethod
    def _validate_job(job, job_id):
        if job.get("job_id") != job_id:
            raise VoiceError("AI 服务返回的任务编号不匹配")
        if job.get("status") not in ("queued", "transcribing", "generating", "completed", "failed"):
            raise VoiceError("AI 服务返回了未知的任务状态")

    @staticmethod
    def _with_job(failure, job_id):
        return VoiceError(f"任务 {job_id}：{failure}", code=failure.code, job_id=job_id)

    def _submit(self, path, body, content_type, deadline, cancel_event=None):
        self._check_credentials()
        job_id = self._json(path, deadline, body=body, content_type=content_type,
                            cancel_event=cancel_event).get("job_id")
        if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{32}", job_id):
            raise VoiceError("AI 服务未返回有效任务编号")
        return job_id

    def submit_text(self, text: str) -> str:
        """Submit once and return the job ID without polling or downloading."""
        return self._submit("/text-dialogue", self._text_body(text), "application/json",
                            monotonic() + self._timeout)

    def submit_audio(self, clip: AudioClip) -> str:
        """Submit existing PCM once, without opening a microphone or waiting."""
        return self._submit("/dialogue", self._clip_body(clip), "audio/L16",
                            monotonic() + self._timeout)

    def get_job(self, job_id: str) -> dict:
        """Read one task snapshot; failed tasks are returned without raw errors."""
        path = self._job_path(job_id)
        try:
            self._check_credentials()
            job = self._json(path, monotonic() + self._timeout)
            self._validate_job(job, job_id)
            recognized, answer, count = (job.get("recognized_text"), job.get("answer_text"),
                                         job.get("segment_count"))
            if (not isinstance(recognized, str) or not isinstance(answer, str)
                    or type(count) is not int or count < 0
                    or (job["status"] == "completed" and not answer.strip())):
                raise VoiceError("AI 服务返回的任务文字或分段数量无效")
            failure = self._job_error(job) if job["status"] == "failed" else None
            return {"job_id": job_id, "status": job["status"], "recognized_text": recognized,
                    "answer_text": answer, "segment_count": count,
                    "error": str(failure) if failure is not None else None}
        except VoiceError as failure:
            raise self._with_job(failure, job_id) from None

    def wait_job(self, job_id: str, *, audio: bool = False, progress: bool = False,
                 on_text=None, on_segment=None, after_segment: int = -1, cancel_event=None) -> VoiceReply:
        """Wait using GET only; resume segments after the last processed index."""
        self._job_path(job_id)
        self._wait_options(on_text, on_segment, after_segment, cancel_event)
        started = monotonic()
        try:
            self._check_credentials()
            return self._wait_job(job_id, started + self._timeout, started, audio,
                                  self._reporter(progress), on_text, on_segment, after_segment, cancel_event)
        except VoiceError as failure:
            raise self._with_job(failure, job_id) from None

    @staticmethod
    def _reporter(progress):
        def report(message):
            if progress:
                print(f"[AI] {message}", flush=True)
        return report

    def _dialogue(self, path, body, content_type, audio, progress, on_text=None, on_segment=None,
                  cancel_event=None):
        self._wait_options(on_text, on_segment, -1, cancel_event)
        started = monotonic()
        deadline = started + self._timeout
        report = self._reporter(progress)
        _check_cancel(cancel_event)
        report("正在提交问题…")
        job_id = self._submit(path, body, content_type, deadline, cancel_event)
        report(f"服务器已接收，任务号：{job_id}")
        try:
            return self._wait_job(job_id, deadline, started, audio, report, on_text, on_segment,
                                  -1, cancel_event)
        except VoiceError as failure:
            raise self._with_job(failure, job_id) from None

    def _wait_job(self, job_id, deadline, started, audio, report, on_text, on_segment,
                  after_segment=-1, cancel_event=None):
        path = f"/jobs/{job_id}"
        stages = {"queued": "排队中", "transcribing": "正在识别语音", "generating": "正在生成回复"}
        previous = None
        reminder = monotonic() + 10
        after = after_segment
        read_segments = on_text is not None or on_segment is not None
        while True:
            job = self._json(f"{path}/segments?after={after}" if read_segments else path, deadline,
                              cancel_event=cancel_event)
            _check_cancel(cancel_event)
            self._validate_job(job, job_id)
            status = job.get("status")
            if status == "failed":
                raise self._job_error(job)
            now = monotonic()
            if status != "completed" and status != previous:
                report(stages[status] + "…")
                previous = status
                reminder = now + 10
            elif status != "completed" and now >= reminder:
                report(f"仍在等待服务器（已用时 {int(now - started)} 秒）…")
                reminder = now + 10
            if read_segments:
                segments = job.get("segments")
                if not isinstance(segments, list):
                    raise VoiceError("AI 服务未返回有效的回复分段")
                for segment in segments:
                    if (not isinstance(segment, dict) or type(segment.get("index")) is not int
                            or segment["index"] != after + 1 or not isinstance(segment.get("text"), str)
                            or not segment["text"].strip()):
                        raise VoiceError("AI 服务返回的文字分段或顺序无效")
                    _check_cancel(cancel_event)
                    if on_text is not None:
                        callback_started = monotonic()
                        on_text(segment["text"])
                        deadline += monotonic() - callback_started
                    _check_cancel(cancel_event)
                    if on_segment is not None:
                        clip = self._segment_audio(path, segment, deadline, cancel_event)
                        _check_cancel(cancel_event)
                        callback_started = monotonic()
                        on_segment(segment["index"], segment["text"], clip)
                        deadline += monotonic() - callback_started
                    _check_cancel(cancel_event)
                    after = segment["index"]
            if status == "completed":
                if read_segments:
                    job = self._json(path, deadline, cancel_event=cancel_event)
                    if job.get("job_id") != job_id or job.get("status") != "completed":
                        raise VoiceError("AI 服务没有确认同一任务已完成")
                if read_segments and (
                    after < 0 or type(job.get("segment_count")) is not int or job["segment_count"] != after + 1
                ):
                    raise VoiceError("AI 服务的回复分段不完整")
                break
            if on_segment is not None and segments:
                continue
            delay = max(0, min(0.5, deadline - monotonic()))
            if cancel_event is None:
                sleep(delay)
            else:
                cancel_event.wait(delay)
            _check_cancel(cancel_event)
        recognized = job.get("recognized_text")
        answer = job.get("answer_text")
        if not isinstance(recognized, str) or not isinstance(answer, str) or not answer.strip():
            raise VoiceError("AI 任务已完成，但回复文字无效")
        clip = None
        if audio:
            report("正在下载回复音频…")
            clip = self._audio(path + "/audio", deadline, cancel_event=cancel_event)
        _check_cancel(cancel_event)
        report(f"回复已完成，用时 {monotonic() - started:.1f} 秒。")
        return VoiceReply(job_id, recognized, answer, clip)

    def _segment_audio(self, path, segment, deadline, cancel_event=None):
        size = segment.get("byte_count")
        if (type(size) is not int or not 0 < size <= MAX_PCM_BYTES or size % SAMPLE_WIDTH
                or type(segment.get("sample_rate")) is not int or segment["sample_rate"] != SAMPLE_RATE):
            raise VoiceError("AI 回复分段的字节数或采样率无效")
        return self._audio(f"{path}/segments/{segment['index']}/audio", deadline, expected_bytes=size,
                           cancel_event=cancel_event)

    def _audio(self, path, deadline, *, expected_bytes=None, cancel_event=None):
        limit = MAX_PCM_BYTES if expected_bytes is None else expected_bytes
        data, headers = self._fetch(path, deadline=deadline, limit=limit, status=200, cancel_event=cancel_event)
        if expected_bytes is not None and len(data) != expected_bytes:
            raise VoiceError("AI 回复分段的实际长度与声明不一致")
        if headers.get_content_type() != "audio/l16" or headers.get("X-Audio-Sample-Rate") != str(SAMPLE_RATE):
            raise VoiceError("AI 回复音频须为服务器约定的 16000 Hz PCM")
        for name, expected in (("X-Audio-Channels", "1"), ("X-Audio-Bits", "16"),
                               ("X-Audio-Byte-Order", "little"), ("X-Audio-Format", "pcm_s16le")):
            if headers.get(name, expected) != expected:
                raise VoiceError("AI 回复音频格式与单声道 PCM16LE 不符")
        try:
            return AudioClip(data)
        except ValueError:
            raise VoiceError("AI 回复的 PCM 为空、长度不完整或超过 30 秒") from None

    @staticmethod
    def _text_body(text):
        if not isinstance(text, str) or not text.strip() or len(text) > 8000:
            raise ValueError("问题须为 1～8000 字符的非空文字")
        return json.dumps({"text": text.strip()}, ensure_ascii=False).encode("utf-8")

    @staticmethod
    def _clip_body(clip):
        if not isinstance(clip, AudioClip):
            raise ValueError("语音输入须为 AudioClip；文件可先用 AudioClip.from_wav() 加载")
        return clip.pcm

    def ask(self, text: str, *, audio: bool = False, progress: bool = False,
            on_text: Callable[[str], None] | None = None,
            on_segment: Callable[[int, str, AudioClip], None] | None = None, cancel_event=None) -> VoiceReply:
        """Submit text; optionally receive text and playable segments as ready."""
        return self._dialogue("/text-dialogue", self._text_body(text), "application/json", audio, progress,
                               on_text, on_segment, cancel_event)

    def dialogue(self, clip: AudioClip, *, audio: bool = True, progress: bool = False,
                 on_segment: Callable[[int, str, AudioClip], None] | None = None,
                 on_text: Callable[[str], None] | None = None, cancel_event=None) -> VoiceReply:
        """Submit existing AudioClip PCM with the original server's wire format."""
        return self._dialogue("/dialogue", self._clip_body(clip), "audio/L16", audio, progress,
                               on_text, on_segment, cancel_event)

    def _check_credentials(self):
        if "X-Device-ID" not in self._headers:
            raise VoiceError("请先调用 set_device_id(device_id) 或 AIID(device_id) 设置设备 ID")
        if "Authorization" not in self._headers:
            raise VoiceError("请先调用 set_token(token) 或 AItoken(token) 设置设备 Token")


class _Recording:
    def __init__(self, audio, max_seconds):
        self.stop = Event()
        self.result: Future[AudioClip | None] = Future()
        self.thread = Thread(target=self._capture, args=(audio, max_seconds), daemon=True)

    def _capture(self, audio, max_seconds):
        try:
            clip = audio.record_while(lambda: not self.stop.is_set(), max_seconds=max_seconds)
        except BaseException as failure:
            self.result.set_exception(failure)
        else:
            self.result.set_result(clip)


class RobotVoice:
    def __init__(self, robot):
        self._robot = robot
        self._client = None
        self._recording: _Recording | None = None
        self._recording_lock = Lock()
        self._talking = False

    def set(self, url, device_id=None, token=None, *, timeout=90):
        """Set the PC-side gateway credentials for this Robot object."""
        self._client = VoiceClient(url, device_id, token, timeout=timeout)

    def _check_standalone(self):
        if self._robot._info.get("capabilities", {}).get("standalone_voice") is not True:
            raise UnsupportedCapability("当前固件未声明 standalone_voice 能力")

    def standalone_status(self) -> dict:
        """Read the saved board-side voice mode and current state over USB."""
        self._check_standalone()
        return _standalone_status(self._robot._request("voice.assistant.status"))

    def configure_standalone(
        self, *, enabled: bool, url: str | None = None, protocol: str = _STANDALONE_PROTOCOL,
        api_key: str | None = None, username: str | None = None, device_id: str | None = None,
        button_pin: int = 2, record_seconds: int = 4, bclk: int = 42, ws: int = 41,
        din: int = 21, dout: int = 40, sd: int = 39, mic_channel: str = "left", volume: int = 20,
        model: str | None = None, speech_url: str | None = None, speech_api_key: str | None = None,
        stt_model: str = "whisper-1", tts_model: str = "tts-1", tts_voice: str = "alloy",
        auth_header: str = "Authorization", prompt_field: str = "text", reply_path: str = "answer",
    ) -> dict:
        """Save the ESP32's selected voice service, or clear it with enabled=False."""
        self._check_standalone()
        if self._robot._read_only:
            raise UnsupportedCapability("保存板载语音助手配置需要 USB 控制连接")
        if type(enabled) is not bool:
            raise ValueError("enabled 须为布尔值")
        if not enabled:
            return _standalone_status(self._robot._request("voice.assistant.configure", {"enabled": False}))

        if protocol not in _STANDALONE_PROTOCOLS:
            raise ValueError("protocol 须为 voice_gateway_v1、openai_compatible 或 custom_json")
        if username is None:
            username = ""
        if not isinstance(username, str) or not re.fullmatch(r"[A-Za-z0-9._@:-]{0,64}", username):
            raise ValueError("用户名最多 64 个 ASCII 字母、数字或 ._@:-")
        if device_id is None:
            device_id = ""
        if device_id != "":
            _device_id(device_id)
        profile = {
            "enabled": True, "url": _standalone_url(url, protocol), "protocol": protocol,
            "api_key": _device_token(api_key, "API 密钥"), "username": username, "device_id": device_id,
            "button_pin": button_pin, "record_seconds": _int(record_seconds, 1, 10, "record_seconds"),
            "audio": _standalone_audio(button_pin, dict(
                bclk=bclk, ws=ws, din=din, dout=dout, sd=sd, mic_channel=mic_channel, volume=volume,
            )),
        }
        if protocol == _STANDALONE_PROTOCOL:
            if (any(value not in (None, "") for value in (model, speech_url, speech_api_key))
                    or (stt_model, tts_model, tts_voice, auth_header, prompt_field, reply_path)
                    != ("whisper-1", "tts-1", "alloy", "Authorization", "text", "answer")):
                raise ValueError("模型、独立语音地址和 JSON 映射仅适用于直连协议")
        else:
            if device_id:
                raise ValueError("device_id 仅用于 voice_gateway_v1")
            settings = _direct_settings(
                protocol, model="" if model is None else model, stt_model=stt_model, tts_model=tts_model,
                tts_voice=tts_voice, auth_header=auth_header, prompt_field=prompt_field, reply_path=reply_path,
            )
            if protocol == "custom_json" or speech_url not in (None, "") or speech_api_key not in (None, ""):
                settings["speech_url"] = _standalone_url(speech_url, "openai_compatible")
                settings["speech_api_key"] = _device_token(speech_api_key, "语音服务 API 密钥")
            else:
                settings.update(speech_url="", speech_api_key="")
            profile["direct"] = settings
        if len(json.dumps(profile, separators=(",", ":"))) > 3072:
            raise ValueError("板载语音助手配置最多 3072 个序列化字节")
        return _standalone_status(self._robot._request("voice.assistant.configure", profile))

    def _configured(self):
        if self._client is None:
            raise UnsupportedCapability("请先调用 robot.ai.set(url) 设置 AI 服务器")
        return self._client

    def _credentials_client(self):
        if self._client is None:
            self.set(_DEFAULT_VOICE_URL)
        return self._client

    def AIID(self, device_id: str) -> None:
        self._credentials_client().AIID(device_id)

    def AItoken(self, token: str) -> None:
        self._credentials_client().AItoken(token)

    set_device_id = AIID
    set_token = AItoken

    def submit_text(self, text):
        return self._configured().submit_text(text)

    def submit_audio(self, clip):
        return self._configured().submit_audio(clip)

    def get_job(self, job_id):
        return self._configured().get_job(job_id)

    def wait_job(self, job_id, *, audio=False, progress=False, on_text=None, on_segment=None,
                 after_segment=-1, cancel_event=None):
        return self._configured().wait_job(job_id, audio=audio, progress=progress, on_text=on_text,
                                           on_segment=on_segment, after_segment=after_segment,
                                           cancel_event=cancel_event)

    def ask(self, text, *, audio=False, progress=False, on_text=None, on_segment=None, cancel_event=None):
        return self._configured().ask(text, audio=audio, progress=progress, on_text=on_text,
                                      on_segment=on_segment, cancel_event=cancel_event)

    def dialogue(self, clip, *, audio=True, progress=False, on_segment=None, on_text=None, cancel_event=None):
        return self._configured().dialogue(clip, audio=audio, progress=progress, on_segment=on_segment,
                                           on_text=on_text, cancel_event=cancel_event)

    def _check_audio(self, *, play):
        client = self._configured()
        client._check_credentials()
        if self._robot._read_only:
            raise UnsupportedCapability("语音录放需要普通 USB 控制连接")
        self._robot.audio._check("audio_in")
        if play:
            self._robot.audio._check("audio_out")
        setup = self._robot.audio.info()
        if not setup.get("active") or setup.get("din", -1) < 0 or (play and setup.get("dout", -1) < 0):
            raise UnsupportedCapability("请先用 robot.audio.set(...) 配置收音和所需的功放引脚，再调用 robot.start()")
        if setup.get("recording") or setup.get("playing"):
            raise VoiceError("开发板正在录音或播放，请等待本轮结束", code="recording_busy")
        return client

    def record_start(self, *, max_seconds=20, play=True) -> None:
        """Start local capture in the background; pressing alone makes no HTTP request."""
        if _duration(max_seconds) / SAMPLE_RATE < 0.2:
            raise ValueError("AI 录音上限至少为 0.2 秒")
        if type(play) is not bool:
            raise ValueError("play 须为布尔值")
        with self._recording_lock:
            if self._recording is not None or self._talking:
                raise VoiceError("上一轮录音或回复尚未结束", code="recording_busy")
            self._check_audio(play=play)
            recording = _Recording(self._robot.audio, max_seconds)
            self._recording = recording
            try:
                recording.thread.start()
            except BaseException:
                recording.stop.set()
                self._recording = None
                raise

    def record_end(self, *, progress=True, play=True, on_text=None, on_segment=None,
                   cancel_event=None) -> VoiceReply | None:
        """Stop capture, submit once, and optionally play or receive ready segments."""
        VoiceClient._wait_options(on_text, on_segment, -1, cancel_event)
        if type(play) is not bool:
            raise ValueError("play 须为布尔值")
        with self._recording_lock:
            recording = self._recording
            if recording is None or recording.stop.is_set():
                raise VoiceError("请先调用 robot.ai.start_recording() 开始录音（旧名 record_start）", code="recording_inactive")
            recording.stop.set()

        def show_text(text):
            if progress:
                print(f"AI：{text}", flush=True)
            if on_text is not None:
                on_text(text)

        def play_segment(index, text, clip):
            if on_segment is not None:
                on_segment(index, text, clip)
            _check_cancel(cancel_event)
            if play:
                self._robot.audio.play(clip)

        try:
            clip = recording.result.result()
            if self._robot._closing or self._robot._closed:
                raise ConnectionLostError("连接已经关闭")
            _check_cancel(cancel_event)
            if clip is None or clip.duration_seconds < 0.2:
                if progress:
                    print("录音太短，请按住按钮说完再松开。", flush=True)
                return None
            # Recheck the output before submitting if capture began without one.
            self._check_audio(play=play)
            return self.dialogue(clip, audio=False, progress=progress,
                                  on_text=show_text if progress or on_text is not None else None,
                                  on_segment=play_segment if play or on_segment is not None else None,
                                  cancel_event=cancel_event)
        finally:
            recording.thread.join()
            with self._recording_lock:
                if self._recording is recording:
                    self._recording = None

    start_recording = record_start
    finish_recording = record_end

    def cancel_recording(self) -> bool:
        """Discard an unsubmitted capture and wait until its USB input is free."""
        with self._recording_lock:
            recording = self._recording
            if recording is None:
                return False
            if recording.stop.is_set():
                raise VoiceError("录音正在结束或提交，请等待本轮结束", code="recording_busy")
            recording.stop.set()
        try:
            recording.result.result()
            return True
        finally:
            recording.thread.join()
            with self._recording_lock:
                if self._recording is recording:
                    self._recording = None

    def _discard_recording(self):
        with self._recording_lock:
            recording = self._recording
            if recording is not None:
                recording.stop.set()
        if recording is not None and recording.thread is not current_thread():
            recording.thread.join()
        with self._recording_lock:
            if self._recording is recording:
                self._recording = None

    def talk(self, seconds=3, *, play=True, progress=False, stream=False, on_text=None, cancel_event=None):
        """Record once, submit to the gateway and optionally play the answer."""
        VoiceClient._wait_options(on_text, None, -1, cancel_event)
        if type(stream) is not bool or type(play) is not bool:
            raise ValueError("stream 和 play 须为布尔值")
        with self._recording_lock:
            if self._recording is not None or self._talking:
                raise VoiceError("上一轮录音或回复尚未结束", code="recording_busy")
            self._talking = True
        try:
            _check_cancel(cancel_event)
            client = self._check_audio(play=play)
            clip = self._robot.audio.record(seconds)

            def play_segment(index, text, segment):
                if progress:
                    print(f"AI 第 {index + 1} 段：{text}", flush=True)
                self._robot.audio.play(segment)

            reply = client.dialogue(clip, audio=play and not stream, progress=progress, on_text=on_text,
                                    on_segment=play_segment if stream and play else None,
                                    cancel_event=cancel_event)
            try:
                _check_cancel(cancel_event)
            except VoiceError as failure:
                raise VoiceClient._with_job(failure, reply.job_id) from None
            if play and not stream:
                if progress:
                    print("[AI] 正在通过功放播放回复…", flush=True)
                self._robot.audio.play(reply.audio)
            return reply
        finally:
            with self._recording_lock:
                self._talking = False
