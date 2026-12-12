"""Local learning/evidence → reviewable plans, without device IO.

Importing or predicting never opens a port, creates a ticket, or executes an
action. Use the shared ActionExecutor to prepare and explicitly confirm a plan.
Static reports remain unverified historical evidence even after import.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math

from .learning import knn
from .model_io import read_json

LABEL_COLORS = {'low': 'blue', 'medium': 'green', 'high': 'red',
                'clap': 'blue', 'knock': 'green', 'noise': 'yellow'}
ZONES = {'left': 'blue', 'center': 'green', 'right': 'red'}
MAX_EVIDENCE_DETECTIONS = 500
MAX_HARDWARE_SAMPLES = 5000


def _number(value, name, low=0, high=1):
    try:
        valid = type(value) in (int, float) and low <= value <= high and math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(f'{name}须为{low}～{high}的有限数值')
    return value


def _text(value, name, maximum=256):
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value)):
        raise ValueError(f'{name}须为1～{maximum}个可显示字符')
    try:
        value.encode('utf-8')
    except UnicodeError as error:
        raise ValueError(f'{name}须为合法UTF-8') from error
    return value


def _source(value):
    return '未声明' if value is None else _text(value, '来源')


def _declared_time(data):
    """Preserve a declaration without interpreting it as a live capture clock."""
    value = next((data[key] for key in ('captured_at', 'timestamp', 'exported_at')
                  if key in data and data[key] is not None), None)
    if value is None:
        return None
    if isinstance(value, str):
        return _text(value, '报告声明时间', 120)
    return _number(value, '报告声明时间', high=float('inf'))


def _suggestion(kind, label, action, reason='', *, source='operator_declared', **metadata):
    accepted = action is not None and not reason
    item = dict(kind=kind, label=label, accepted=accepted, action=action if accepted else None,
                plan=({'reply': '按公开教学规则生成建议，须预览并人工确认。', 'actions': [dict(action)]}
                      if accepted else None),
                reason=reason, source=source, captured_at=None, physical_verified=False)
    item.update(metadata)
    return item


def train_adc(rows, k=3):
    """Grouped ADC split; returns a SDK KNN and the held-out evaluation."""
    if not isinstance(rows, (list, tuple)) or len(rows) > MAX_HARDWARE_SAMPLES:
        raise ValueError('硬件教学最多5000条ADC样本')
    if type(k) is not int or not 1 <= k <= 101:
        raise ValueError('硬件教学K须为1～101的奇数')
    train, test = knn.split_data(rows)
    model = knn.KNN(k).fit(train)
    correct, total, matrix, errors = knn.evaluate(model, test)
    return model, dict(correct=correct, total=total, matrix=matrix, errors=errors,
                       train_count=len(train), physical_verified=False)


def load_adc(path):
    model = knn.KNN.load(path)
    if len(model.rows) > MAX_HARDWARE_SAMPLES or model.k > 101:
        raise ValueError('硬件教学模型最多5000条且K不超过101')
    return model


def adc_action(model, adc, *, source='operator_declared', vote_threshold=2 / 3, max_distance=500):
    """KNN vote/distance rejection; thresholds are teaching defaults."""
    if not isinstance(model, knn.KNN):
        raise ValueError('需要SDK ADC KNN模型')
    _number(vote_threshold, '投票阈值')
    _number(max_distance, 'ADC距离阈值', high=4095)
    source = _source(source)
    label, votes, neighbors = model.predict(adc)
    vote = votes[label] / model.k
    nearest = abs(neighbors[0][0] - adc)
    reason = '邻居投票不足' if vote < vote_threshold else '距离训练样本过远' if nearest > max_distance else ''
    return _suggestion('adc', label, {'action': 'light', 'color': LABEL_COLORS[label]}, reason,
                       source=source, vote=vote, votes=votes, nearest=nearest,
                       score_kind='vote_ratio', limits=dict(vote_threshold=vote_threshold, max_distance=max_distance))


def sound_action(model, audio, *, source='operator_declared', vote_threshold=2 / 3, max_distance=5):
    """Predict explicit normalized samples with the SDK's sound KNN."""
    from .learning import sound
    if not isinstance(model, sound.KNN):
        raise ValueError('需要SDK声音KNN模型')
    if len(model.X) > MAX_HARDWARE_SAMPLES or model.k > 101:
        raise ValueError('硬件教学声音模型最多5000条且K不超过101')
    _number(vote_threshold, '投票阈值')
    _number(max_distance, '声音距离阈值', high=1000)
    source = _source(source)
    samples = sound.normalize_audio(audio)
    if float(abs(samples).max()) < .001:
        return _suggestion('sound', '未知', None, '输入静音，拒绝动作建议', source=source,
                           vote=None, distance=None, score_kind='vote_ratio')
    label, votes, neighbors = model.predict(sound.extract(samples))
    vote, distance = votes[label] / model.k, neighbors[0][1]
    reason = '邻居投票不足' if vote < vote_threshold else '距离训练样本过远' if distance > max_distance else ''
    return _suggestion('sound', label, {'action': 'light', 'color': LABEL_COLORS[label]}, reason,
                       source=source, vote=vote, votes=votes, distance=distance, score_kind='vote_ratio',
                       limits=dict(vote_threshold=vote_threshold, max_distance=max_distance))


def sound_predict(clip, path, *, source='operator_declared'):
    """Load the unchanged SDK sound model and convert explicit PCM16 AudioClip."""
    from .learning import sound
    samples = sound.from_audio_clip(clip)
    return sound_action(sound.KNN.load(path), samples, source=source)


def _visual_suggestions(visual, inherited):
    if not isinstance(visual, dict):
        raise ValueError('视觉证据须为对象')
    detections = visual.get('detections')
    size = visual.get('image_size', visual.get('size'))
    if 'image_size' in visual and 'size' in visual and visual['image_size'] != visual['size']:
        raise ValueError('视觉image_size与size声明冲突')
    if not isinstance(detections, list) or len(detections) > MAX_EVIDENCE_DETECTIONS:
        raise ValueError('视觉检测列表无效或超过500条')
    if (not isinstance(size, list) or len(size) != 2
            or any(type(value) is not int or not 1 <= value <= 16384 for value in size)):
        raise ValueError('视觉尺寸须为1～16384的整数宽高')
    width, height = size
    engine = _source(visual.get('engine'))
    declared_source = _source(visual.get('source', inherited.get('image_source')))
    declared_time = _declared_time(visual)
    if declared_time is None:
        declared_time = _declared_time(inherited)
    results = []
    for index, detection in enumerate(detections):
        if not isinstance(detection, dict):
            raise ValueError('检测项须为对象')
        label = _text(detection.get('label'), '检测标签')
        box = detection.get('box_xyxy')
        if not isinstance(box, list) or len(box) != 4:
            raise ValueError('检测项必须提供box_xyxy，不能仅信任归一化中心')
        x1 = _number(box[0], '左边界', high=width)
        y1 = _number(box[1], '上边界', high=height)
        x2 = _number(box[2], '右边界', high=width)
        y2 = _number(box[3], '下边界', high=height)
        if x1 >= x2 or y1 >= y2:
            raise ValueError('检测框须有正宽高')
        x, y = (x1 + x2) / (2 * width), (y1 + y2) / (2 * height)
        zone = 'left' if x < 1 / 3 else 'right' if x >= 2 / 3 else 'center'
        score = detection.get('score')
        if score is not None:
            _number(score, '检测分数')
        reason = ('检测分数不足0.5' if score is not None and score < .5
                  else '缺少检测分数且未声明为HSV规则输出'
                  if score is None and 'HSV' not in engine.upper() else '')
        results.append(_suggestion('vision', label, {'action': 'light', 'color': ZONES[zone]}, reason,
                                  source='imported_unverified', evidence_id=f'vision:{index}',
                                  static=True, declared_source=declared_source, declared_captured_at=declared_time,
                                  engine=engine, zone=zone, score=score,
                                  score_kind='rule' if score is None else 'detector_score',
                                  bbox=[x1, y1, x2 - x1, y2 - y1], size=list(size),
                                  center_normalized=[x, y]))
    return results


def _sound_evidence(data, inherited):
    if not isinstance(data, dict):
        raise ValueError('声音证据须为对象')
    label = _text(data.get('label'), '声音标签')
    label = {'拍手声': 'clap', '敲桌声': 'knock', '环境声': 'noise'}.get(label, label)
    vote = _number(data.get('vote_ratio'), '投票比例')
    distance = data.get('nearest_distance')
    if distance is not None:
        _number(distance, '声音距离', high=float('inf'))
    reason = ('声音类别未知' if label not in ('clap', 'knock', 'noise')
              else '缺少最近距离，不能通过拒识检查' if distance is None
              else '邻居投票不足' if vote < 2 / 3 else '距离训练样本过远' if distance > 5 else '')
    color = LABEL_COLORS.get(label)
    declared_time = _declared_time(data)
    if declared_time is None:
        declared_time = _declared_time(inherited)
    return _suggestion('sound', label, {'action': 'light', 'color': color} if color else None, reason,
                       source='imported_unverified', evidence_id='sound:0', static=True,
                       declared_source=_source(data.get('source', inherited.get('audio_source'))),
                       declared_model_source=_source(data.get('model_source')),
                       declared_captured_at=declared_time,
                       vote=vote, distance=distance, score_kind='vote_ratio')


def _image_evidence(data, inherited):
    if not isinstance(data, dict):
        raise ValueError('图像分类证据须为对象')
    label = _text(data.get('label'), '图像分类标签')
    score = _number(data.get('score'), '分类分数')
    if 'accepted' in data and type(data['accepted']) is not bool:
        raise ValueError('图像accepted须为布尔值')
    reason = ('图像分类未通过原报告拒识' if data.get('accepted') is not True
              else '图像分类分数不足0.7' if score < .7
              else '屏幕文字超过40字符或192字节' if len(label) > 40 or len(label.encode('utf-8')) > 192 else '')
    declared_time = _declared_time(data)
    if declared_time is None:
        declared_time = _declared_time(inherited)
    return _suggestion('image', label, {'action': 'show_text', 'text': label}, reason,
                       source='imported_unverified', evidence_id='image:0', static=True,
                       declared_source=_source(data.get('source', inherited.get('image_source'))),
                       declared_captured_at=declared_time,
                       score=score, score_kind='model_score')


def import_evidence(path):
    """Read a static visual/multimodal report as data, returning an envelope.

    Only boxes, classification values and source declarations are consumed.
    Report commands/permissions/physical verification claims are ignored.
    ``captured_at`` always remains None; ``declared_captured_at`` is historical
    text/data, never the process-monotonic live Frame freshness clock.
    """
    data = read_json(path)
    if (not isinstance(data, dict) or type(data.get('schema_version')) is not int
            or data['schema_version'] != 1):
        raise ValueError('仅支持schema_version=1的视觉/多模态报告')
    visual = data.get('visual') if 'visual' in data else data if 'detections' in data else None
    suggestions = _visual_suggestions(visual, data) if visual is not None else []
    if data.get('sound_classification') is not None:
        suggestions.append(_sound_evidence(data['sound_classification'], data))
    if data.get('image_classification') is not None:
        suggestions.append(_image_evidence(data['image_classification'], data))
    if visual is None and data.get('sound_classification') is None and data.get('image_classification') is None:
        raise ValueError('报告未包含已支持的视觉、声音或图像分类证据')
    return dict(schema_version=1, source='imported_unverified', static=True, captured_at=None,
                declared_source=_source(data.get('source', data.get('image_source'))),
                declared_captured_at=_declared_time(data),
                imported_at=datetime.now(timezone.utc).isoformat(), suggestions=suggestions,
                physical_verified=False,
                notes=['静态导入证据，来源和声明时间未验证；导入时间不等于捕获时间。',
                       '仅生成建议，需逐项预览并确认；命令回执不能证明实物效果。',
                       '投票/模型分数不是校准概率，阈值只是教学起点。'])


__all__ = ['LABEL_COLORS', 'ZONES', 'train_adc', 'load_adc', 'adc_action', 'sound_action',
           'sound_predict', 'import_evidence']
