"""Explicit preparation only: download two fixed Google models, verify SHA256.

Run --check for local hash validation without a network request.
Inference scripts never call this downloader.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import urllib.request

BASE_DIR = Path(__file__).resolve().parent
ASSET_DIR = BASE_DIR.parents[2] / 'output' / 'pc_vision_screen'
MODELS = [
    dict(file='gesture_recognizer.task', bytes=8373440,
         sha256='97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482',
         url='https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task'),
    dict(file='efficientnet_lite0.tflite', bytes=18582189,
         sha256='6c7ab0a6e5dcbf38a8c33b960996a55a3b4300b36a018c4545801de3a3c8bde0',
         url='https://storage.googleapis.com/mediapipe-models/image_classifier/efficientnet_lite0/float32/1/efficientnet_lite0.tflite'),
]


def valid_file(path, spec):
    if not path.is_file(): return False
    with path.open('rb') as source:
        data = source.read(spec['bytes']+1)
    return len(data) == spec['bytes'] and hashlib.sha256(data).hexdigest() == spec['sha256']


def prepare(check=False):
    results = []
    if not check: ASSET_DIR.mkdir(parents=True, exist_ok=True)
    for spec in MODELS:
        target = ASSET_DIR / spec['file']
        if not valid_file(target, spec) and not check:
            print('下载固定版本模型：'+spec['file'])
            with urllib.request.urlopen(spec['url'], timeout=30) as source:
                data = source.read(spec['bytes']+1)
            if len(data) != spec['bytes'] or hashlib.sha256(data).hexdigest() != spec['sha256']:
                raise ValueError('模型长度或SHA256不符，不保存、不加载')
            temporary = None
            try:
                with tempfile.NamedTemporaryFile('wb', dir=ASSET_DIR, suffix='.download', delete=False) as output:
                    temporary = Path(output.name)
                    output.write(data); output.flush(); os.fsync(output.fileno())
                os.replace(temporary, target)
            finally:
                if temporary is not None: temporary.unlink(missing_ok=True)
        results.append(dict(file=spec['file'], valid=valid_file(target, spec), sha256=spec['sha256']))
    print(json.dumps(results, indent=2))
    return 0 if all(item['valid'] for item in results) else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    try:
        raise SystemExit(prepare(parser.parse_args().check))
    except (OSError,ValueError) as error:
        print('模型准备失败：'+str(error),file=sys.stderr)
        raise SystemExit(1)
