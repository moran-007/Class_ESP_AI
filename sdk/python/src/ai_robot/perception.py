"""Host-side classification and image result contracts; importing opens no device.

Image boxes use original-frame pixels: (x, y, width, height), origin top-left.
Providers must undo their own resizing/cropping/rotation before constructing a
result. No camera, model framework, network or hardware backend is implied.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from time import monotonic
from typing import Protocol, runtime_checkable


def _text(value, name, maximum=128):
    if not isinstance(value, str) or not value or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(f'{name} must be non-empty text, at most {maximum} characters')
    try: value.encode('utf-8')
    except UnicodeEncodeError as error: raise ValueError(f'{name} must be valid UTF-8') from error
    return value


def _finite(value, name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < minimum:
        raise ValueError(f'{name} must be finite and >= {minimum}')
    return value


def _score(value, kind):
    if kind not in ('vote_fraction', 'similarity', 'model_score', 'probability'):
        raise ValueError('score_kind must describe the score semantics')
    _finite(value, 'score')
    if kind in ('vote_fraction', 'probability') and value > 1:
        raise ValueError('fraction/probability must be in 0..1')


@dataclass(frozen=True, slots=True)
class ClassificationResult:
    label: str
    score: float
    score_kind: str
    source: str = 'host'
    model_id: str = 'unspecified'

    def __post_init__(self):
        _text(self.label, 'label'); _text(self.source, 'source'); _text(self.model_id, 'model_id')
        _score(self.score, self.score_kind)

    def to_dict(self):
        return {'schema_version': 1, 'kind': 'classification', 'label': self.label,
                'score': self.score, 'score_kind': self.score_kind,
                'source': self.source, 'model_id': self.model_id,
                'physical_verified': False}


@dataclass(frozen=True, slots=True)
class Frame:
    pixels: bytes
    width: int
    height: int
    pixel_format: str
    frame_id: str = 'frame'
    source: str = 'host'
    captured_at: float = field(default_factory=monotonic)

    def __post_init__(self):
        for name in ('width', 'height'):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= 8192:
                raise ValueError(f'{name} must be an integer in 1..8192')
        if not isinstance(self.pixel_format, str): raise ValueError('pixel_format must be text')
        channels = {'gray8': 1, 'rgb24': 3, 'bgr24': 3}.get(self.pixel_format)
        if channels is None:
            raise ValueError('pixel_format must be gray8/rgb24/bgr24')
        expected = self.width*self.height*channels
        if expected > 32*1024*1024 or type(self.pixels) is not bytes or len(self.pixels) != expected:
            raise ValueError('pixel bytes must exactly match dimensions, at most 32MiB')
        _text(self.frame_id, 'frame_id'); _text(self.source, 'source')
        _finite(self.captured_at, 'captured_at')

    def to_dict(self):
        # Never accidentally place a raw image in a log or USB JSON request.
        return {'frame_id': self.frame_id, 'source': self.source,
                'width': self.width, 'height': self.height,
                'pixel_format': self.pixel_format, 'bytes': len(self.pixels),
                'captured_at': self.captured_at}


@dataclass(frozen=True, slots=True)
class Detection:
    label: str
    score: float | None
    bbox: tuple[float, float, float, float]
    score_kind: str = 'model_score'

    def __post_init__(self):
        _text(self.label, 'label')
        if self.score_kind == 'not_applicable':
            if self.score is not None:
                raise ValueError('rule detections use score=None, not a fabricated confidence')
        else:
            _score(self.score, self.score_kind)
        if type(self.bbox) is not tuple or len(self.bbox) != 4:
            raise ValueError('bbox must be a tuple (x,y,width,height)')
        for value in self.bbox: _finite(value, 'bbox coordinate')
        if self.bbox[2] <= 0 or self.bbox[3] <= 0:
            raise ValueError('bbox width and height must be positive')

    def to_dict(self):
        return {'label': self.label, 'score': self.score, 'score_kind': self.score_kind,
                'bbox': list(self.bbox)}


@dataclass(frozen=True, slots=True)
class PerceptionResult:
    frame: Frame
    detections: tuple[Detection, ...] = ()
    model_id: str = 'unspecified'

    def __post_init__(self):
        if not isinstance(self.frame, Frame): raise ValueError('frame must be a Frame')
        if type(self.detections) is not tuple or len(self.detections) > 1000:
            raise ValueError('detections must be a tuple of at most 1000 items')
        _text(self.model_id, 'model_id')
        for item in self.detections:
            if not isinstance(item, Detection): raise ValueError('invalid detection')
            x,y,w,h = item.bbox
            if x+w > self.frame.width or y+h > self.frame.height:
                raise ValueError('bbox lies outside the original frame')

    def is_fresh(self, max_age: float, *, now: float | None = None):
        _finite(max_age, 'max_age')
        current = monotonic() if now is None else _finite(now, 'now')
        return 0 <= current-self.frame.captured_at <= max_age

    def to_dict(self):
        return {'schema_version': 1, 'kind': 'detection', 'frame': self.frame.to_dict(),
                'model_id': self.model_id, 'detections': [d.to_dict() for d in self.detections],
                'physical_verified': False}


@runtime_checkable
class VisionProvider(Protocol):
    """A future host image backend implements this without changing USB RPCs."""
    def predict(self, frame: Frame) -> PerceptionResult: ...
