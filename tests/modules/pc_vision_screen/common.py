"""Shared module-test plumbing. Importing does not open a device or network."""
from contextlib import contextmanager
import importlib.util
import json
import math
from pathlib import Path
import time

try:
    import hardware_defaults as settings
except ModuleNotFoundError as error:
    if error.name != 'hardware_defaults':
        raise
    import hardware_defaults_example as settings

BASE_DIR = Path(__file__).resolve().parent
ASSET_DIR = BASE_DIR.parents[2] / 'output' / 'pc_vision_screen'


def add_common_arguments(parser):
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--run', action='store_true', help='识别并发送到本板屏幕')
    mode.add_argument('--preview', action='store_true', help='只在电脑预览，不连接开发板')
    parser.add_argument('--check', action='store_true', help='检查条件，不打开设备或网络')
    parser.add_argument('--port', default=settings.PORT)
    parser.add_argument('--camera', type=int, default=settings.CAMERA)
    parser.add_argument('--mode', choices=('text', 'image'), default='text')
    parser.add_argument('--duration', type=float, default=60, help='最长运行秒数，默认60')
    parser.add_argument('--min-score', type=float, default=.65, help='模型分数门槛，不是校准概率')


def validate_options(options):
    if not isinstance(options.port, str) or not options.port.strip() or options.port.upper() == 'AUTO':
        raise ValueError('请指定本板串口，例如COM5；不自动选择设备')
    if type(options.camera) is not int or not 0 <= options.camera <= 20:
        raise ValueError('摄像头编号须为0～20')
    for value, low, high, name in ((options.duration, .1, 3600, 'duration'),
                                    (options.min_score, 0, 1, 'min-score')):
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f'{name}须为{low}～{high}有限数值')


def check_readiness(model_path):
    missing = [name for name in ('ai_robot', 'serial', 'cv2', 'numpy', 'PIL', 'mediapipe')
               if importlib.util.find_spec(name) is None]
    path = Path(model_path).expanduser().resolve()
    exists = path.is_file() and 0 < path.stat().st_size <= 32*1024*1024
    return dict(available=not missing and exists, missing=missing,
                model=str(path), model_present=exists, port=settings.PORT,
                display=dict(settings.DISPLAY), camera_opened=False,
                hardware_connected=False, physical_verified=False)


def load_rgb(path):
    from PIL import Image, ImageOps
    with Path(path).open('rb') as source:
        if source.seek(0, 2) > 32*1024*1024:
            raise ValueError('图片文件不能超过32MiB')
        source.seek(0)
        with Image.open(source) as image:
            if image.width*image.height > 16_000_000:
                raise ValueError('图片不能超过1600万像素')
            return ImageOps.exif_transpose(image).convert('RGB')


def fresh(captured_at, max_age=1, *, now=None):
    now = time.monotonic() if now is None else now
    return (type(captured_at) in (int,float) and type(now) in (int,float)
            and math.isfinite(captured_at) and math.isfinite(now)
            and 0 <= now-captured_at <= max_age)


class StableGate:
    """Consecutive current frames; unknown/old frames clear the candidate."""
    def __init__(self, frames=3, max_age=1):
        self.frames, self.max_age = frames, max_age
        self.label, self.count = None, 0

    def observe(self, label, captured_at, *, now=None):
        if label is None or not fresh(captured_at, self.max_age, now=now):
            self.label, self.count = None, 0
            return None
        self.count = self.count+1 if self.label == label else 1
        self.label = label
        return label if self.count >= self.frames else None


def caption_lines(label, width, maximum=3):
    """Fit the visible caption; callers retain the complete recognition result."""
    label = str(label)
    label = ''.join(c if 32 <= ord(c) and not 127 <= ord(c) <= 159 else ' ' for c in label)
    label.encode('utf-8')
    capacity = max(1, (width-16)//6)
    lines, current, units = [], '', 0
    for char in label:
        size = 2 if ord(char) > 127 else 1
        if units+size > capacity:
            lines.append(current); current, units = '', 0
        current += char; units += size
    if current: lines.append(current)
    if len(lines) > maximum:
        lines = lines[:maximum]
        lines[-1] = lines[-1][:-3] + '...'
    return lines or ['Unknown']


def render_card(size, *, image=None, points=None):
    from PIL import Image, ImageDraw, ImageOps
    width, height = size
    card = Image.new('RGB', size, '#101d30')
    if image is not None:
        fitted = ImageOps.contain(image.convert('RGB'), (width, height-72))
        try: card.paste(fitted, ((width-fitted.width)//2, 72+(height-72-fitted.height)//2))
        finally: fitted.close()
    elif points is not None:
        from ai_robot.learning.gesture import HAND_EDGES
        if len(points) != 21: raise ValueError('手势图卡需要21个关键点')
        xy = []
        for point in points:
            x,y = point[:2]
            if not all(type(v) in (float,int) and math.isfinite(v) and 0 <= v <= 1 for v in (x,y)):
                raise ValueError('关键点须为0～1有限数')
            xy.append((int(12+x*(width-24)), int(76+y*(height-88))))
        draw = ImageDraw.Draw(card)
        for a,b in HAND_EDGES: draw.line((xy[a],xy[b]), fill='#38d9bf', width=3)
        for x,y in xy: draw.ellipse((x-3,y-3,x+3,y+3), fill='#ffcf55')
    ImageDraw.Draw(card).rectangle((0,0,width,71), fill='black')
    return card


class ScreenOutput:
    """Only the already-configured display is driven; never a model tool plan."""
    def __init__(self, robot, mode):
        self.robot, self.mode = robot, mode
        status = robot.get_status().get('display', {})
        self.size = (status.get('width'), status.get('height'))
        if status.get('active') is not True or any(type(v) is not int or not 96 <= v <= 320 for v in self.size):
            raise ValueError('屏幕未初始化或尺寸无效')
        self.last_report = None

    def show(self, label, score=None, *, image=None, points=None):
        if score is not None and (type(score) not in (int,float) or not math.isfinite(score) or not 0 <= score <= 1):
            raise ValueError('分数须为0～1有限数')
        lines = caption_lines(label, self.size[0])
        if self.mode == 'image':
            card = render_card(self.size, image=image, points=points)
            try: self.robot.display.image(card)
            finally: card.close()
        else:
            self.robot.display.fill('black')
        for index, line in enumerate(lines):
            self.robot.display.text(line, x=8, y=8+16*index, color='white')
        if score is not None:
            self.robot.display.text(f'score {score:.2f} (model)', x=8, y=8+16*len(lines), color='cyan')
        self.last_report = dict(state='commanded', mode=self.mode, caption=lines,
                                score=score, score_kind='model_score' if score is not None else 'not_applicable',
                                physical_verified=False)
        return dict(self.last_report)


@contextmanager
def screen_session(options, *, robot_factory=None):
    if not options.run:
        yield None
        return
    from ai_robot import Robot
    factory = Robot if robot_factory is None else robot_factory
    with factory(port=options.port, timeout=10) as robot:
        caps = robot.get_info().get('capabilities', {})
        required = ['display', 'session_pin_claims'] + (['display_bitmap'] if options.mode == 'image' else [])
        if any(caps.get(name) is not True for name in required):
            raise ValueError('教学固件缺少本模块所需能力：'+','.join(required))
        robot.display.set(**settings.DISPLAY)
        robot.start()
        yield ScreenOutput(robot, options.mode)
