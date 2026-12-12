"""Built-in vision models and explicit preparation of separate model folders."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile
import urllib.request

_BUNDLED_DIRECTORY = Path(__file__).parent / 'resources' / 'models'

MODELS = (
    dict(file='gesture_recognizer.task', bytes=8373440,
         sha256='97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482',
         url='https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task'),
    dict(file='efficientnet_lite0.tflite', bytes=18582189,
         sha256='6c7ab0a6e5dcbf38a8c33b960996a55a3b4300b36a018c4545801de3a3c8bde0',
         url='https://storage.googleapis.com/mediapipe-models/image_classifier/efficientnet_lite0/float32/1/efficientnet_lite0.tflite'),
)


def model_directory(directory=None):
    """Use an explicit directory, the environment override or installed assets."""
    value = directory if directory is not None else os.environ.get('AI_MAKER_MODEL_DIR')
    if value is not None:
        return Path(value).expanduser().resolve()
    if _BUNDLED_DIRECTORY.is_dir():
        return _BUNDLED_DIRECTORY
    return (Path.home() / 'AI_Maker_Models').resolve()


def _valid(path, spec):
    if not path.is_file(): return False
    digest, count = hashlib.sha256(), 0
    with path.open('rb') as source:
        while True:
            block = source.read(min(1024*1024, spec['bytes']+1-count))
            if not block: break
            count += len(block); digest.update(block)
            if count > spec['bytes']: return False
    return count == spec['bytes'] and digest.hexdigest() == spec['sha256']


def pretrained_bytes(directory, filename):
    """Read the model in Python so native backends accept Unicode paths."""
    path = directory / filename
    limit = 32 * 1024 * 1024
    if not path.is_file():
        raise FileNotFoundError(f'需要有效的本地识别模型（最多32MiB）：{path}')
    with path.open('rb') as source:
        data = source.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise FileNotFoundError(f'需要有效的本地识别模型（最多32MiB）：{path}')
    if directory == _BUNDLED_DIRECTORY:
        spec = next(model for model in MODELS if model['file'] == filename)
        if len(data) != spec['bytes'] or hashlib.sha256(data).hexdigest() != spec['sha256']:
            raise ValueError(f'SDK内置模型完整性校验失败，请重新安装SDK：{path}')
    return data


def check_vision_models(directory=None):
    """Return fixed-model existence/hash checks; no network or mutation."""
    root = model_directory(directory)
    return [dict(file=spec['file'], path=str(root/spec['file']),
                 valid=_valid(root/spec['file'],spec), sha256=spec['sha256']) for spec in MODELS]


def prepare_vision_models(directory=None):
    """Verify installed models or copy them to a separate directory.

    Existing valid files are reused. For older source trees without bundled
    assets, explicit preparation retains the original official download.
    A different existing file is preserved and reported.
    """
    root = model_directory(directory)
    if root == _BUNDLED_DIRECTORY:
        report = check_vision_models(root)
        if not all(item['valid'] for item in report):
            raise ValueError('SDK内置模型完整性校验失败，请重新安装SDK')
        return report
    root.mkdir(parents=True, exist_ok=True)
    for spec in MODELS:
        target = root/spec['file']
        if _valid(target, spec): continue
        if target.exists():
            if _valid(target, spec): continue  # A concurrent preparer may have won.
            raise ValueError(f'模型文件校验不符，保留原文件；请先人工核对：{target}')
        bundled = _BUNDLED_DIRECTORY / spec['file']
        if bundled.exists():
            source = bundled.open('rb')
        else:
            source = urllib.request.urlopen(spec['url'], timeout=30)
        with source:
            data = source.read(spec['bytes']+1)
        if len(data) != spec['bytes'] or hashlib.sha256(data).hexdigest() != spec['sha256']:
            raise ValueError('模型长度或SHA256不符，不保存或加载')
        temporary = None
        try:
            with tempfile.NamedTemporaryFile('wb',dir=root,prefix='.'+spec['file']+'.',suffix='.tmp',delete=False) as output:
                temporary = Path(output.name)
                output.write(data); output.flush(); os.fsync(output.fileno())
            # Atomic no-clobber publication. A competing preparation may win.
            try: os.link(temporary,target)
            except FileExistsError:
                if not _valid(target,spec): raise ValueError('并发准备产生不同模型，保留原文件') from None
        finally:
            if temporary is not None: temporary.unlink(missing_ok=True)
    return check_vision_models(root)


__all__ = ['prepare_vision_models','check_vision_models']
