"""Bounded, dependency-free classification metrics and teaching experiments.

Scores retain their declared meaning: neighbor votes and constructed scores
are not calibrated probabilities. Rejection never rewrites the raw matrix.
"""
from __future__ import annotations

import csv
import io
import math
from pathlib import Path
import random

from .model_io import read_json as _read_json

REJECT = '拒识'
MAX_ROWS = 50000
MAX_LABELS = 100
MAX_FILE_BYTES = 20_000_000


def read_json(path):
    return _read_json(path, max_bytes=MAX_FILE_BYTES)


def read_csv(path):
    """Read a UTF-8 CSV with a bounded single read and bounded row count."""
    with Path(path).open('rb') as source:
        payload = source.read(MAX_FILE_BYTES + 1)
    if len(payload) > MAX_FILE_BYTES:
        raise ValueError('CSV文件过大（最多20MB）')
    try:
        reader = csv.DictReader(io.StringIO(payload.decode('utf-8-sig'), newline=''), strict=True)
        fields = reader.fieldnames
        if (not fields or any(not field or not field.strip() for field in fields)
                or len(fields) > 128 or len(set(fields)) != len(fields)):
            raise ValueError('CSV表头缺失、重复或超限')
        rows = []
        for row in reader:
            if len(rows) >= MAX_ROWS:
                raise ValueError('CSV样本数超限')
            if None in row or None in row.values():
                raise ValueError('CSV列数错误')
            rows.append(row)
    except (UnicodeError, csv.Error) as error:
        raise ValueError('不是有效的UTF-8 CSV') from error
    if not rows:
        raise ValueError('CSV不能为空')
    return rows


def ratio(a, b):
    return a / b if b else None


def _text(value, name, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f'{name}必须是1～{maximum}字符的文字')
    try:
        value.encode('utf-8')
    except UnicodeError as error:
        raise ValueError(f'{name}必须是合法UTF-8') from error
    return value


def _labels(labels):
    if not isinstance(labels, list) or not 2 <= len(labels) <= MAX_LABELS:
        raise ValueError('类别不合法（2～100个唯一类别）')
    result = [_text(label, '类别', 100) for label in labels]
    if len(set(result)) != len(result):
        raise ValueError('类别不能重复')
    return result


def _number(value, name, low=0, high=1):
    try:
        valid = type(value) in (int, float) and low <= value <= high and math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(f'{name}须为{low}～{high}的有限数值')
    return value


def matrix_metrics(labels, matrix):
    labels = _labels(labels)
    size = len(labels)
    if (not isinstance(matrix, (list, tuple)) or len(matrix) != size
            or any(not isinstance(row, (list, tuple)) or len(row) != size
                   or any(type(value) is not int or value < 0 for value in row)
                   for row in matrix)):
        raise ValueError('混淆矩阵格式错误')
    matrix = [list(row) for row in matrix]
    total = sum(map(sum, matrix))
    if not 0 < total <= MAX_ROWS:
        raise ValueError('样本总数超出范围')
    per_class = []
    for index, label in enumerate(labels):
        correct = matrix[index][index]
        support = sum(matrix[index])
        predicted = sum(row[index] for row in matrix)
        per_class.append(dict(label=label, support=support, predicted=predicted,
                              precision=ratio(correct, predicted), recall=ratio(correct, support),
                              f1=ratio(2 * correct, support + predicted)))
    def average(key):
        values = [row[key] for row in per_class if row[key] is not None]
        return ratio(sum(values), len(values))
    correct = sum(matrix[index][index] for index in range(size))
    return dict(labels=labels, confusion=matrix, total=total, correct=correct,
                accuracy=correct / total, macro_f1=average('f1'),
                balanced_accuracy=average('recall'),
                weighted_f1=sum(row['support'] * (row['f1'] or 0) for row in per_class) / total,
                per_class=per_class)


def evaluate_records(records, labels=None, threshold=0.0, margin=0.0, background=None):
    """Evaluate unique ``id,actual,predicted[,score,margin]`` records.

    Missing scores support ordinary classification, but not nonzero rejection
    thresholds. Undefined denominators remain ``None`` rather than zero.
    """
    _number(threshold, '拒识阈值')
    _number(margin, '分差阈值')
    if not isinstance(records, (list, tuple)) or not 0 < len(records) <= MAX_ROWS:
        raise ValueError('样本须为非空列表且不超过50000条')
    seen, checked = set(), []
    for row in records:
        if not isinstance(row, dict) or not {'id', 'actual', 'predicted'} <= row.keys():
            raise ValueError('每条样本须包含id、actual、predicted')
        sid = _text(row['id'], '样本ID', 256)
        actual = _text(row['actual'], '真实类别', 100)
        predicted = _text(row['predicted'], '预测类别', 100)
        if sid in seen:
            raise ValueError('样本ID重复')
        seen.add(sid)
        score, gap = row.get('score'), row.get('margin')
        if score is not None:
            _number(score, '分数')
        if gap is not None:
            _number(gap, '分差')
        if (threshold and score is None) or (margin and gap is None):
            raise ValueError('当前数据缺少分数/分差，不能调整拒识阈值')
        checked.append(dict(id=sid, actual=actual, predicted=predicted, score=score, margin=gap))
    if labels is None:
        labels = sorted({row['actual'] for row in checked} | {row['predicted'] for row in checked})
    elif not isinstance(labels, (list, tuple)):
        raise ValueError('类别须为列表')
    labels = _labels(list(labels))
    if REJECT in labels:
        raise ValueError('拒识是保留标签')
    if background is not None and (not isinstance(background, str) or background not in labels):
        raise ValueError('背景类别不存在')
    index = {label: i for i, label in enumerate(labels)}
    matrix = [[0] * len(labels) for _ in labels]
    errors, decisions = [], []
    known = accepted = accepted_correct = bg_total = bg_rejected = 0
    for row in checked:
        actual, predicted = row['actual'], row['predicted']
        if actual not in index or predicted not in index:
            raise ValueError('样本类别不在类别列表中')
        matrix[index[actual]][index[predicted]] += 1
        if actual != predicted:
            errors.append(dict(row))
        if background is not None and predicted == background:
            reason = '背景类别'
        elif row['score'] is not None and row['score'] < threshold:
            reason = '最高分不足'
        elif row['margin'] is not None and row['margin'] < margin:
            reason = '分差不足'
        else:
            reason = ''
        if actual == background:
            bg_total += 1
            bg_rejected += bool(reason)
        else:
            known += 1
            if not reason:
                accepted += 1
                accepted_correct += actual == predicted
        decisions.append(dict(row, decision=REJECT if reason else predicted, reason=reason))
    report = matrix_metrics(labels, matrix)
    report.update(records=decisions, errors=errors, physical_verified=False, rejection=dict(
        threshold=threshold, margin=margin, known_total=known, known_accepted=accepted,
        known_coverage=ratio(accepted, known), accepted_accuracy=ratio(accepted_correct, accepted),
        known_correct_rate=ratio(accepted_correct, known), background_total=bg_total,
        background_rejected=bg_rejected, background_reject_rate=ratio(bg_rejected, bg_total)))
    return report


def import_predictions(path):
    rows = read_csv(path)
    if not {'id', 'actual', 'predicted'} <= rows[0].keys():
        raise ValueError('预测CSV须包含id,actual,predicted列')
    records = []
    for row in rows:
        record = {key: row[key] for key in ('id', 'actual', 'predicted')}
        for field in ('score', 'margin'):
            value = row.get(field, '').strip()
            try:
                record[field] = float(value) if value else None
            except ValueError as error:
                raise ValueError('分数/分差不是数值') from error
        records.append(record)
    evaluate_records(records)
    return records


def import_image(path):
    """Recalculate an image lab's historical report without rerunning a model."""
    data = read_json(path)
    if (not isinstance(data, dict) or type(data.get('schema')) is not int
            or data['schema'] != 1 or data.get('mode') not in ('lite', 'mobile')):
        raise ValueError('不支持的图像评价报告版本')
    report = matrix_metrics(data.get('labels'), data.get('confusion'))
    history, errors = data.get('history', []), data.get('errors', [])
    if not isinstance(history, list) or len(history) > 200:
        raise ValueError('训练曲线格式错误')
    for epoch, row in enumerate(history, 1):
        if not isinstance(row, dict) or type(row.get('epoch')) is not int or row['epoch'] != epoch:
            raise ValueError('训练曲线轮次须从1连续递增')
        for key in ('train_accuracy', 'val_accuracy'):
            _number(row.get(key), key)
        for key in ('train_loss', 'val_loss'):
            _number(row.get(key), key, high=float('inf'))
    if not isinstance(errors, list) or len(errors) > MAX_ROWS:
        raise ValueError('错误样本格式错误')
    seen = set()
    for row in errors:
        if (not isinstance(row, dict) or row.get('actual') not in report['labels']
                or row.get('predicted') not in report['labels'] or row['actual'] == row['predicted']):
            raise ValueError('错误样本类别无效')
        sid = _text(row.get('id'), '错误样本ID', 256)
        if sid in seen:
            raise ValueError('错误样本ID重复')
        seen.add(sid)
        if row.get('score') is not None:
            _number(row['score'], '错误样本分数')
    best_epoch = data.get('best_epoch')
    if best_epoch is not None and (type(best_epoch) is not int or not 1 <= best_epoch <= len(history)):
        raise ValueError('最佳轮次超出曲线范围')
    counts = data.get('split_counts')
    if counts is not None:
        if isinstance(counts, dict) and len(counts) <= 100:
            values = counts.values()
        elif isinstance(counts, list) and len(counts) == 3:
            values = counts
        else:
            raise ValueError('数据划分须为数量对象或[训练,验证,测试]列表')
        if any(type(value) is not int or not 0 <= value <= MAX_ROWS for value in values):
            raise ValueError('数据划分数量无效')
    rejection = data.get('rejection')
    if rejection is not None and not isinstance(rejection, dict):
        raise ValueError('历史拒识摘要须为对象')
    report.update(history=history, errors=errors, best_epoch=best_epoch, split_counts=counts,
                  source='图像实验历史报告（只读；未重新推理）',
                  original_rejection=rejection, physical_verified=False,
                  notes=['指标从原始混淆矩阵重算；历史摘要不能重建全部逐样本结果或调整阈值。'])
    return report


def imbalance_demo():
    return [dict(id=f'A{i}', actual='常见类', predicted='常见类', score=.90, margin=.80)
            for i in range(95)] + [dict(id=f'B{i}', actual='少数类', predicted='常见类',
                                      score=.65, margin=.30) for i in range(5)]


def threshold_demo():
    rng, rows = random.Random(42), []
    labels = ('苹果', '香蕉', '背景/未知')
    for actual in labels:
        for i in range(30):
            correct = rng.random() < (.8 if actual != '背景/未知' else .55)
            predicted = actual if correct else rng.choice([label for label in labels if label != actual])
            score = rng.uniform(.52, .99) if correct else rng.uniform(.34, .93)
            rows.append(dict(id=f'{actual}-{i}', actual=actual, predicted=predicted,
                             score=score, margin=max(0, 2 * score - 1)))
    return rows


def knn_demo(seed=42):
    """Synthetic noisy ADC: select K on validation, test only selected K.

    The SDK's existing KNN determines distances and ties; ADC values never
    overlap between the three splits. Labels use its stable low/medium/high.
    """
    from .learning.knn import KNN, LABELS
    rng, rows = random.Random(seed), []
    for i in range(180):
        adc = i * 22
        label = LABELS[min(2, adc // 1320)]
        if rng.random() < .17:
            label = rng.choice([value for value in LABELS if value != label])
        rows.append((adc, label))
    rng.shuffle(rows)
    train, validation, test = rows[:108], rows[108:144], rows[144:]
    models, curve = {}, []
    def accuracy(model, part):
        return sum(model.predict(adc)[0] == label for adc, label in part) / len(part)
    for k in (1, 3, 5, 7, 9, 15, 25, 51):
        model = models[k] = KNN(k).fit(train)
        curve.append(dict(k=k, train_accuracy=accuracy(model, train), val_accuracy=accuracy(model, validation)))
    best = max(curve, key=lambda row: row['val_accuracy'])['k']
    records = []
    for adc, actual in test:
        predicted, votes, _ = models[best].predict(adc)
        counts = sorted(votes.values(), reverse=True)
        records.append(dict(id=str(adc), actual=actual, predicted=predicted,
                            score=votes[predicted] / best, margin=(counts[0] - counts[1]) / best))
    return records, curve, best


__all__ = ['REJECT', 'MAX_ROWS', 'MAX_FILE_BYTES', 'read_json', 'read_csv', 'ratio',
           'matrix_metrics', 'evaluate_records', 'import_predictions', 'import_image',
           'imbalance_demo', 'threshold_demo', 'knn_demo']
