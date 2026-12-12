"""Teaching-lab gateway adapter backed by the existing VoiceClient.

This adapter adds one application-instance cooldown and callback compatibility.
It does not implement another HTTP protocol or provide server-side permissions.
Cancellation stops local waiting; accepted jobs may continue on the server.
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import math
import re
import threading
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler

from .audio import AudioClip
from .voice import VoiceClient, VoiceError


def _ignore(message):
    pass


def _never():
    return False


class GatewayError(RuntimeError):
    """A safe lab error preserving the SDK code and accepted task identifier."""

    def __init__(self, message, *, code="gateway_error", job_id=None):
        super().__init__(message)
        self.code = code
        self.job_id = job_id


class Cooldown:
    """Limits one running task and submission timing within this instance."""

    def __init__(self, interval=10):
        if type(interval) not in (int, float) or not math.isfinite(interval) or interval < 0:
            raise ValueError("调用间隔须为非负有限秒数")
        self.interval = interval
        self.until = 0.0
        self.reason = "调用间隔"
        self._lock = threading.RLock()
        self._pending = False

    def defer(self, seconds, reason):
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
            raise ValueError("冷却须为非负有限秒数")
        if not isinstance(reason, str) or not reason:
            raise ValueError("冷却原因须为非空文字")
        with self._lock:
            until = time.monotonic() + seconds
            if until >= self.until:
                self.until, self.reason = until, reason

    def _check_time(self):
        remaining = math.ceil(self.until - time.monotonic())
        if remaining > 0:
            raise RuntimeError(f"{self.reason}：请等待 {remaining} 秒后手动调用。")

    def check(self):
        with self._lock:
            if self._pending:
                raise RuntimeError("已有任务正在等待，请先结束本次等待")
            self._check_time()

    def reserve(self):
        with self._lock:
            self.check()
            self.defer(self.interval, "调用间隔")

    def _start(self, *, submission):
        with self._lock:
            if self._pending:
                raise RuntimeError("已有任务正在等待，请先结束本次等待")
            if submission:
                self._check_time()
                self.defer(self.interval, "调用间隔")
            self._pending = True

    def _finish(self):
        with self._lock:
            self._pending = False


def retry_seconds(header):
    """Interpret Retry-After seconds or an HTTP date; use 60 when absent."""
    try:
        return max(0, int(header))
    except (ValueError, TypeError, OverflowError):
        try:
            when = parsedate_to_datetime(header)
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            return max(0, math.ceil((when - datetime.now(timezone.utc)).total_seconds()))
        except (ValueError, TypeError, OverflowError, AttributeError):
            return 60


def quota_error(value, depth=0):
    if depth > 5:
        return False
    if isinstance(value, dict):
        return any(quota_error(value.get(k), depth + 1)
                   for k in ("code", "type", "message", "detail", "error"))
    return isinstance(value, str) and bool(re.search(
        r"insufficient[_ ]?(?:user[_ ]?)?(?:quota|balance)|quota[_ ]?exhausted"
        r"|余额不足|额度(?:不足|用尽|已用尽)", value, re.I))


class NoRedirect(HTTPRedirectHandler):
    """Compatibility name; VoiceClient independently rejects redirects."""

    def redirect_request(self, *args):
        return None


class _CallbackCancel(threading.Event):
    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def is_set(self):
        return super().is_set() or bool(self._callback())

    def wait(self, timeout=None):
        end = None if timeout is None else time.monotonic() + timeout
        while not self.is_set():
            remaining = None if end is None else end - time.monotonic()
            if remaining is not None and remaining <= 0:
                return self.is_set()
            super().wait(0.1 if remaining is None else min(0.1, remaining))
        return True


class _LabVoiceClient(VoiceClient):
    @staticmethod
    def _reporter(progress):
        return progress if callable(progress) else VoiceClient._reporter(progress)

    def _submit(self, *args, **kwargs):
        job_id = super()._submit(*args, **kwargs)
        self.on_accept(job_id)
        return job_id


class _RateAwareOpener:
    """Observe a header before VoiceClient consumes the HTTP error body."""

    def __init__(self, opener, limiter):
        self._opener, self._limiter = opener, limiter

    def open(self, *args, **kwargs):
        try:
            return self._opener.open(*args, **kwargs)
        except HTTPError as error:
            if error.code == 429:
                header = error.headers.get("Retry-After") if error.headers is not None else None
                self._limiter.defer(max(10, retry_seconds(header)),
                                    "服务端限流冷却")
            raise


class Gateway:
    """Original lab ask/recognize interface using the canonical SDK transport.

    ``last_job_id`` survives local cancellation/timeout after acceptance.
    ``resume`` waits with GET only and does not spend another submission slot.
    The limiter is local to this object or the explicitly shared Cooldown.
    """

    def __init__(self, url, device, token, timeout=90, limiter=None):
        if not isinstance(url, str):
            raise ValueError("请输入网关地址")
        if limiter is not None and not isinstance(limiter, Cooldown):
            raise ValueError("limiter 须为 Cooldown")
        self.limiter = limiter if limiter is not None else Cooldown()
        self._client = _LabVoiceClient(url.strip(), device, token, timeout=timeout)
        self._client.on_accept = self._accepted
        self._client._opener = _RateAwareOpener(self._client._opener, self.limiter)
        self.last_job_id = None

    def _accepted(self, job_id):
        self.last_job_id = job_id

    def _invoke(self, operation, progress, cancel, *, submission, known_job_id=None):
        if not callable(progress) or not callable(cancel):
            raise ValueError("progress 和 cancel 须为回调函数")
        if cancel():
            raise GatewayError("已停止本地等待；未提交新任务", code="cancelled",
                               job_id=None if submission else known_job_id)
        self.limiter._start(submission=submission)
        if submission:
            self.last_job_id = None
        else:
            self.last_job_id = known_job_id
        try:
            reply = operation(progress=progress, cancel_event=_CallbackCancel(cancel), audio=False)
            self.last_job_id = reply.job_id
            return reply
        except VoiceError as failure:
            self.last_job_id = failure.job_id
            message = str(failure)
            if failure.code == "rate_limited":
                if self.limiter.until <= time.monotonic() + 10:
                    self.limiter.defer(60, "服务端限流冷却")
                remaining = max(0, math.ceil(self.limiter.until - time.monotonic()))
                message = f"HTTP 429：{message}；至少等待 {remaining} 秒后手动重试"
            raise GatewayError(message, code=failure.code, job_id=failure.job_id) from None
        finally:
            self.limiter._finish()

    def ask(self, text, progress=_ignore, cancel=_never):
        # Validate before taking a cooldown slot; no request is issued here.
        VoiceClient._text_body(text)
        return self._invoke(lambda **kw: self._client.ask(text, **kw), progress, cancel,
                            submission=True).answer_text

    def recognize(self, pcm, progress=_ignore, cancel=_never):
        if type(pcm) is not bytes or not 6400 <= len(pcm) <= 320000 or len(pcm) % 2:
            raise ValueError("录音长度必须在0.2～10秒之间，使用16000Hz单声道PCM16LE")
        clip = AudioClip(pcm)
        reply = self._invoke(lambda **kw: self._client.dialogue(clip, **kw), progress, cancel,
                             submission=True)
        if not reply.recognized_text.strip():
            raise GatewayError("未识别到文字，请重录或手动输入", code="empty_transcription",
                               job_id=reply.job_id)
        return reply.recognized_text.strip()

    def resume(self, job_id, progress=_ignore, cancel=_never):
        VoiceClient._job_path(job_id)
        return self._invoke(lambda **kw: self._client.wait_job(job_id, **kw), progress, cancel,
                            submission=False, known_job_id=job_id).answer_text
