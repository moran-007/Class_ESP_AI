"""One-feature ADC KNN with grouped evaluation and explicit data paths."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import io
import random
from pathlib import Path

from ..model_io import MAX_MODEL_BYTES, read_json, write_json

LABELS = ("low", "medium", "high")
NAMES = dict(zip(LABELS, ("低档", "中档", "高档")))
COLORS = dict(zip(LABELS, ("#3b82f6", "#16a34a", "#ef4444")))
MAX_SAMPLES = 20000


def validate(rows):
    result = []
    try:
        for row in rows:
            if len(result) >= MAX_SAMPLES:
                raise ValueError("样本数量超出限制")
            if not isinstance(row, (tuple, list)) or len(row) != 2:
                raise ValueError("每条样本必须包含ADC与标签")
            adc, label = row
            if type(adc) is not int or not 0 <= adc <= 4095 or label not in LABELS:
                raise ValueError("样本必须为0～4095整数及low/medium/high标签")
            result.append((adc, label))
    except TypeError as error:
        raise ValueError("样本必须为可迭代的ADC与标签记录") from error
    return result


def load_csv(path):
    with Path(path).open("rb") as source:
        data = source.read(MAX_MODEL_BYTES + 1)
    if len(data) > MAX_MODEL_BYTES:
        raise ValueError("CSV文件超出大小限制")
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
        if reader.fieldnames != ["adc", "label"]:
            raise ValueError("CSV表头必须为adc,label")
        rows = []
        for item in reader:
            if set(item) != {"adc", "label"} or item["adc"] is None or item["label"] is None:
                raise ValueError("CSV样本列数不正确")
            if len(rows) >= MAX_SAMPLES:
                raise ValueError("样本数量超出限制")
            rows.append((int(item["adc"]), item["label"]))
        return validate(rows)
    except (UnicodeError, csv.Error) as error:
        raise ValueError("不是有效的UTF-8样本CSV") from error


def save_csv(path, rows):
    rows = validate(rows)
    with Path(path).open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(["adc", "label"])
        writer.writerows(rows)


def split_data(rows, seed=42):
    """Keep all copies of one ADC reading on the same side of the split."""
    rows = validate(rows)
    groups = defaultdict(list)
    for adc, label in rows:
        groups[adc].append((adc, label))
    buckets = defaultdict(list)
    for adc, group in sorted(groups.items()):
        counts = Counter(label for _, label in group)
        dominant = max(LABELS, key=lambda label: counts[label])
        buckets[dominant].append(adc)
    rng = random.Random(seed)
    train, test = [], []
    for label in LABELS:
        values = buckets[label]
        if len(values) < 2:
            raise ValueError(f"{NAMES[label]}需要至少两个不同且以此标签为主的ADC值")
        rng.shuffle(values)
        size = min(len(values) - 1, max(1, round(len(values) * 0.2)))
        for adc in values[:size]:
            test.extend(groups[adc])
        for adc in values[size:]:
            train.extend(groups[adc])
    return train, test


class KNN:
    """Store labeled ADC samples, then use the original nearest-neighbor vote."""

    def __init__(self, k=3):
        if type(k) is not int or not 1 <= k <= MAX_SAMPLES or k % 2 == 0:
            raise ValueError("K必须为样本上限以内的正奇数")
        self.k = k
        self.rows = []

    def fit(self, rows):
        rows = validate(rows)
        if len(rows) < self.k:
            raise ValueError(f"训练样本数不能少于K={self.k}")
        if {label for _, label in rows} != set(LABELS):
            raise ValueError("训练数据必须包含三个类别")
        self.rows = rows
        return self

    def predict(self, adc):
        if type(adc) is not int or not 0 <= adc <= 4095:
            raise ValueError("ADC必须是0～4095的整数")
        if not self.rows:
            raise ValueError("请先训练或加载模型")
        neighbors = sorted(self.rows, key=lambda row: (
            abs(row[0] - adc), row[0], LABELS.index(row[1])))[:self.k]
        votes = Counter(label for _, label in neighbors)
        best = min(LABELS, key=lambda label: (
            -votes[label], next((abs(x - adc) for x, c in neighbors if c == label), float("inf")),
            LABELS.index(label)))
        return best, {label: votes[label] for label in LABELS}, neighbors

    def save(self, path):
        rows = validate(self.rows)
        if not rows:
            raise ValueError("请先训练模型")
        # Retain the supplied version-1 format; strict keys distinguish it
        # from audio KNN and text NB model files.
        write_json(path, {"version": 1, "algorithm": "knn", "k": self.k, "samples": rows})

    @classmethod
    def load(cls, path):
        data = read_json(path)
        if (type(data) is not dict or set(data) != {"version", "algorithm", "k", "samples"}
                or type(data["version"]) is not int or data["version"] != 1
                or data["algorithm"] != "knn" or not isinstance(data["samples"], list)):
            raise ValueError("不支持的ADC KNN模型文件")
        return cls(data["k"]).fit(data["samples"])


def evaluate(model, rows):
    rows = validate(rows)
    if not rows:
        raise ValueError("测试集不能为空")
    matrix, errors = [[0] * 3 for _ in LABELS], []
    for adc, actual in rows:
        predicted, _, _ = model.predict(adc)
        matrix[LABELS.index(actual)][LABELS.index(predicted)] += 1
        if actual != predicted:
            errors.append((adc, actual, predicted))
    return sum(matrix[i][i] for i in range(3)), len(rows), matrix, errors


def demo_rows():
    rng = random.Random(23)
    return [(value, label) for label, low, high in (
        ("low", 0, 1000), ("medium", 1500, 2500), ("high", 3000, 4095))
        for value in sorted(rng.sample(range(low, high + 1), 20))]


__all__ = ["LABELS", "NAMES", "COLORS", "MAX_SAMPLES", "validate", "load_csv", "save_csv",
           "split_data", "KNN", "evaluate", "demo_rows"]
