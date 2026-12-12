"""Evaluate saved classroom KNN models using their original SDK predictors."""
from __future__ import annotations

import math

from .evaluation import read_csv, evaluate_records
from .learning import knn

MAX_TRAIN_ROWS = 10000
MAX_COMPARISONS = 5_000_000


def _budget(train_count, test_count):
    if train_count > MAX_TRAIN_ROWS or train_count * test_count > MAX_COMPARISONS:
        raise ValueError('模型/数据计算量过大（训练最多10000，比较最多500万）')


def _sound_source(value):
    if value is None or value == '未声明':
        return None
    if value not in ('模拟', '真实/WAV'):
        raise ValueError('声音模型来源须明确声明为模拟或真实/WAV')
    return value


def _test_source(value):
    if value == '模拟' or value.startswith('模拟/'):
        return '模拟'
    if (value in ('真实/WAV', '麦克风', '真实ESP32麦克风')
            or value.startswith(('真实/', 'WAV/', '麦克风/'))):
        return '真实/WAV'
    return '未声明'


def evaluate_saved(model_path, csv_path, kind, *, sound_source=None):
    """Return ``(report,records)``; old three-argument calls remain valid.

    ``sound_source`` is an operator declaration, never authenticated provenance.
    Source-less SDK models stay unchanged. Missing declarations are explicitly
    reported as unknown; known synthetic/real mismatches are rejected.
    """
    if kind not in ('knn', 'sound'):
        raise ValueError('未知模型类型')
    rows = read_csv(csv_path)
    provenance = dict(model_source='未声明', test_source='未声明', verified=False,
                      independence_verified=False)
    if kind == 'knn':
        if not {'adc', 'label'} <= rows[0].keys():
            raise ValueError('ADC CSV须包含adc,label列')
        model = knn.KNN.load(model_path)
        _budget(len(model.rows), len(rows))
        samples = []
        for i, row in enumerate(rows, 1):
            try:
                adc = int(row['adc'])
            except ValueError as error:
                raise ValueError('ADC须为0～4095整数') from error
            if not 0 <= adc <= 4095 or row['label'] not in knn.LABELS:
                raise ValueError('ADC值或类别无效')
            samples.append((str(i), adc, row['label']))
        overlap = {adc for adc, _ in model.rows}
        labels = list(knn.LABELS)
    else:
        from .learning import sound
        model = sound.KNN.load(model_path)
        _budget(len(model.X), len(rows))
        if set(model.y) != set(sound.LABELS):
            raise ValueError('评价需要包含三类的声音训练模型')
        if not {'id', 'label', *sound.FEATURES} <= rows[0].keys():
            raise ValueError('声音CSV须包含id,label及全部11个特征列')
        declared = _sound_source(sound_source)
        sources = [row.get('source', '').strip() for row in rows]
        groups = {_test_source(source) for source in sources}
        if len(groups) > 1:
            raise ValueError('请勿混合模拟、真实或未声明来源的声音测试数据')
        test_source = next(iter(groups))
        if declared is not None and test_source != '未声明' and declared != test_source:
            raise ValueError('声音模型与测试数据的来源声明不一致')
        provenance.update(model_source=declared or '未声明', test_source=test_source)
        samples = []
        for row in rows:
            try:
                features = tuple(float(row[name]) for name in sound.FEATURES)
            except ValueError as error:
                raise ValueError('声音特征须为有限数值') from error
            if not all(math.isfinite(value) for value in features) or row['label'] not in sound.LABELS:
                raise ValueError('声音特征或类别无效')
            samples.append((row['id'], features, row['label']))
        overlap = {tuple(features) for features in model.X.tolist()}
        labels = list(sound.LABELS)
    # Validate all IDs/classes even if a duplicate training feature is excluded.
    evaluate_records([dict(id=sid, actual=actual, predicted=actual)
                      for sid, _, actual in samples], labels)
    test = [sample for sample in samples if sample[1] not in overlap]
    if not test:
        raise ValueError('没有独立测试样本：CSV中的特征均出现在训练模型中')
    records = []
    for sid, values, actual in test:
        predicted, votes, _ = model.predict(values)
        counts = sorted(votes.values(), reverse=True)
        records.append(dict(id=sid, actual=actual, predicted=predicted,
                            score=votes[predicted] / model.k, margin=(counts[0] - counts[1]) / model.k))
    report = evaluate_records(records, labels)
    excluded = len(samples) - len(test)
    report.update(source='已有' + ('ADC KNN' if kind == 'knn' else '声音KNN') + '模型重新推理',
                  overlap_excluded=excluded, provenance=provenance,
                  notes=[f'排除了{excluded}条与模型训练特征完全相同的样本；采集批次独立性未验证。',
                         '分数为邻居投票比例，不是校准概率。',
                         '模型与数据来源均为操作者声明；未声明来源不能认定为真实采集。'])
    return report, records


__all__ = ['evaluate_saved', 'MAX_TRAIN_ROWS', 'MAX_COMPARISONS']
