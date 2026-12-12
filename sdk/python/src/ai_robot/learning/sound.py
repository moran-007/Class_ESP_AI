"""Two-second sound features and standardized KNN, with explicit audio inputs.

NumPy is optional for the base SDK. This module never opens a microphone;
desktop capture and the SDK's AudioClip are explicit input adapters.
"""
from __future__ import annotations

from numbers import Integral, Real
import wave

try:
    import numpy as np
except ImportError as error:
    raise ImportError("声音学习需要NumPy；请安装SDK的sound可选依赖") from error

from ..model_io import read_json, write_json

RATE = 16000
SECONDS = 2
N = RATE * SECONDS
LABELS = ("clap", "knock", "noise")
NAMES = {"clap": "拍手声", "knock": "敲桌声", "noise": "环境声"}
FEATURES = ("对数能量", "峰均比", "过零率", "瞬态比例", "能量集中度", "低频占比",
            "中低频占比", "中高频占比", "高频占比", "频谱重心", "频谱平坦度")
MAX_SAMPLES = 20000
MAX_AUDIO_SAMPLES = RATE * 30 * 8


def _numeric_array(value):
    if isinstance(value, (list, tuple)):
        def valid(item):
            if isinstance(item, (list, tuple)):
                return all(valid(child) for child in item)
            if isinstance(item, np.ndarray):
                return item.dtype.kind in "iuf" and np.isfinite(item).all()
            return isinstance(item, Real) and not isinstance(item, (bool, np.bool_))
        if not valid(value):
            raise ValueError("数值不能是字符串或布尔值")
    try:
        raw = np.asarray(value)
        if raw.dtype.kind not in "iuf" or raw.size > MAX_AUDIO_SAMPLES:
            raise ValueError("无效或过大的数值数组")
        result = raw.astype(np.float64)
    except (TypeError, OverflowError) as error:
        raise ValueError("无效数值数组") from error
    if not np.isfinite(result).all():
        raise ValueError("数值必须有限")
    return result


def normalize_audio(audio, rate=RATE):
    """Mix/resample explicitly supplied audio, then clip/pad to two seconds.

    Values represent normalized amplitudes. Use ``from_audio_clip`` for PCM16;
    feeding raw integer PCM here would retain the old clipping behavior.
    """
    if (isinstance(rate, (bool, np.bool_)) or not isinstance(rate, Real)
            or not np.isfinite(rate) or rate <= 0):
        raise ValueError("采样率必须为正有限数")
    x = _numeric_array(audio)
    if x.ndim == 2:
        if not 1 <= x.shape[1] <= 8:
            raise ValueError("音频声道数超出1～8范围")
        with np.errstate(over="ignore", invalid="ignore"):
            x = x.mean(axis=1)
    if x.ndim != 1 or not len(x) or not np.isfinite(x).all():
        raise ValueError("无效音频")
    if rate != RATE:
        count = len(x) * (RATE / float(rate))
        if not np.isfinite(count):
            raise ValueError("采样率转换超出数值范围")
        # Only the first two seconds are consumed by the original feature
        # extractor. Bound the interpolation allocation before resampling.
        count = min(N, round(count))
        x = np.interp(np.arange(count) * float(rate) / RATE, np.arange(len(x)), x)
    x = np.clip(x, -1, 1)
    return np.pad(x[:N], (0, max(0, N - len(x)))).astype(np.float32)


def from_audio_clip(clip):
    """Convert a canonical SDK AudioClip to the classifier's amplitude array."""
    from ..audio import AudioClip
    if not isinstance(clip, AudioClip):
        raise ValueError("需要SDK AudioClip")
    return normalize_audio(np.frombuffer(clip.pcm, dtype="<i2").astype(np.float32) / 32768)


def load_wav(path):
    with wave.open(str(path), "rb") as source:
        if source.getsampwidth() != 2 or source.getcomptype() != "NONE":
            raise ValueError("请选择未压缩的16-bit PCM WAV")
        rate, channels = source.getframerate(), source.getnchannels()
        if not 1 <= rate <= 384000 or not 1 <= channels <= 8:
            raise ValueError("WAV采样率或声道数超出限制")
        pcm = source.readframes(rate * SECONDS)
        if len(pcm) % (channels * 2):
            raise ValueError("WAV音频数据不完整")
        x = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    return normalize_audio(x.reshape(-1, channels), rate)


def save_wav(path, x):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes((np.clip(normalize_audio(x), -1, 32767 / 32768) * 32768).astype("<i2").tobytes())


def extract(audio):
    x = normalize_audio(audio).astype(float)
    x -= x.mean()
    rms, eps = np.sqrt(np.mean(x * x)), 1e-12
    frames = x.reshape(-1, 320)
    energy = np.mean(frames ** 2, axis=1)
    power = np.mean(np.abs(np.fft.rfft(frames * np.hanning(320), axis=1)) ** 2, axis=0)
    hz = np.fft.rfftfreq(320, 1 / RATE)
    total = power.sum() + eps
    bands = [power[(hz >= low) & (hz < high)].sum() / total
             for low, high in [(0, 500), (500, 1500), (1500, 4000), (4000, 8001)]]
    zcr = np.mean((x[1:] >= 0) != (x[:-1] >= 0))
    flat = np.exp(np.mean(np.log(power + eps))) / (np.mean(power) + eps)
    return np.array([np.log10(rms + 1e-6), np.max(np.abs(x)) / (rms + 1e-6), zcr,
                     np.mean(energy > max(energy.max() * .1, eps)),
                     np.sort(energy)[-10:].sum() / (energy.sum() + eps), *bands,
                     np.sum(hz * power) / total / 8000, flat])


def synth(label, rng=None):
    """Synthetic demonstration audio does not establish microphone accuracy."""
    if label not in LABELS:
        raise ValueError("未知声音类别")
    rng = np.random.default_rng() if rng is None else rng
    x = rng.normal(0, rng.uniform(.002, .009), N)
    if label == "noise":
        x += rng.normal(0, rng.uniform(.008, .045), N)
        x += rng.uniform(0, .015) * np.sin(2 * np.pi * 60 * np.arange(N) / RATE)
    else:
        count = int(rng.integers(1, 4))
        starts = rng.choice(np.arange(3000, N - 5000, 4500), count, replace=False)
        t = np.arange(4000) / RATE
        for start in starts:
            if label == "clap":
                raw = rng.normal(0, 1, len(t))
                burst = np.diff(raw, prepend=0) * np.exp(-t / rng.uniform(.012, .035))
            else:
                burst = (np.sin(2 * np.pi * rng.uniform(100, 280) * t)
                         + .4 * np.sin(2 * np.pi * rng.uniform(350, 650) * t)) * np.exp(-t / rng.uniform(.035, .085))
            x[start:start + len(t)] += burst * rng.uniform(.13, .35)
    return normalize_audio(x)


def _samples(X, y):
    X = _numeric_array(X)
    y = np.asarray(y)
    if (X.ndim != 2 or X.shape[1] != len(FEATURES) or not 1 <= len(X) <= MAX_SAMPLES
            or y.ndim != 1 or len(X) != len(y) or not set(y) <= set(LABELS)):
        raise ValueError("训练数据或特征维度不合法")
    return X, y


class KNN:
    def __init__(self, X, y, k=3):
        X, y = _samples(X, y)
        if isinstance(k, (bool, np.bool_)) or not isinstance(k, Integral) or not 1 <= k <= len(X):
            raise ValueError("K必须为不超过样本数的正整数")
        # Copy arrays so later edits to a GUI workspace do not silently change
        # the already-trained model or invalidate its normalization.
        self.X, self.y, self.k = X.copy(), y.copy(), int(k)
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            self.mean = self.X.mean(axis=0)
            self.scale = np.maximum(self.X.std(axis=0), 1e-6)
            self.Z = (self.X - self.mean) / self.scale
        if not all(np.isfinite(value).all() for value in (self.mean, self.scale, self.Z)):
            raise ValueError("训练数值导致标准化溢出")

    def predict(self, features):
        f = _numeric_array(features)
        if f.shape != (len(FEATURES),):
            raise ValueError("无效声音特征")
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            distances = np.linalg.norm(self.Z - (f - self.mean) / self.scale, axis=1)
        if not np.isfinite(distances).all():
            raise ValueError("声音特征距离超出数值范围")
        indices = np.argsort(distances, kind="stable")[:self.k]
        votes = {label: int(np.sum(self.y[indices] == label)) for label in LABELS}
        best = max(votes.values())
        label = next(str(self.y[i]) for i in indices if votes[self.y[i]] == best)
        return label, votes, [(str(self.y[i]), float(distances[i])) for i in indices]

    def save(self, path):
        write_json(path, {"version": 1, "features": FEATURES, "X": self.X.tolist(),
                          "y": self.y.tolist(), "k": self.k})

    @classmethod
    def load(cls, path):
        data = read_json(path)
        if (type(data) is not dict or set(data) != {"version", "features", "X", "y", "k"}
                or type(data["version"]) is not int or data["version"] != 1
                or data["features"] != list(FEATURES)
                or not isinstance(data["X"], list) or not isinstance(data["y"], list)):
            raise ValueError("不支持的声音KNN模型格式")
        return cls(data["X"], data["y"], data["k"])


def train_eval(X, y, k=3, seed=42):
    X, y = _samples(X, y)
    rng = np.random.default_rng(seed)
    train, test = [], []
    for label in LABELS:
        indices = np.where(y == label)[0]
        rng.shuffle(indices)
        if len(indices) < 5:
            raise ValueError(f"{NAMES[label]}至少需要5条独立录音，建议20条")
        size = max(1, round(len(indices) * .2))
        test.extend(indices[:size])
        train.extend(indices[size:])
    model = KNN(X[train], y[train], k)
    matrix = np.zeros((3, 3), dtype=int)
    for i in test:
        predicted, _, _ = model.predict(X[i])
        matrix[LABELS.index(y[i]), LABELS.index(predicted)] += 1
    return model, matrix, len(train), len(test)


__all__ = ["RATE", "SECONDS", "N", "LABELS", "NAMES", "FEATURES", "MAX_SAMPLES",
           "normalize_audio", "from_audio_clip", "load_wav", "save_wav", "extract",
           "synth", "KNN", "train_eval"]
