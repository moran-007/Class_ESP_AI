"""Lazy launcher: selecting a text lab does not import audio or open a device."""

import argparse
import importlib
import importlib.util
import json
import os
from pathlib import Path

LABS = {
    'knn': ('旋钮数据与KNN', 'ai_robot.learning.knn', ()),
    'image': ('图像采样、训练与拒识', 'ai_robot.learning.image', ('numpy', 'PIL')),
    'evaluation': ('模型评价与数据核查', 'ai_robot.evaluation', ()),
    'vision': ('视觉检测与原图坐标', 'ai_robot.learning.vision', ('numpy', 'PIL', 'cv2')),
    'gesture': ('手势姿态与分组训练', 'ai_robot.learning.gesture', ('numpy', 'PIL')),
    'sound': ('声音采样与分类', 'ai_robot.learning.sound', ('numpy',)),
    'text': ('文本规则、小模型与提示词', 'ai_robot.learning.text', ()),
    'multimodal': ('多模态证据与融合', 'ai_robot.multimodal', ('numpy', 'PIL', 'cv2')),
    'knowledge': ('知识资料与依据问答', 'ai_robot.knowledge', ()),
    'robot': ('自然语言动作计划', 'ai_robot.planning', ()),
    'agent': ('智能体与工具组合', 'ai_robot.agent', ()),
    'hardware': ('智能硬件与证据协同', 'ai_robot.hardware_learning', ('numpy',)),
}

GUI_MODULES = {'hardware': 'hardware_lab'}


def catalog():
    return {name: value[0] for name, value in LABS.items()}


def check(name):
    if name not in LABS:
        raise ValueError('未知实验：' + str(name))
    _, core, requirements = LABS[name]
    missing = []
    for dependency in ('tkinter', 'ai_robot', *requirements):
        try:
            found = importlib.util.find_spec(dependency) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            missing.append(dependency)
    if not missing:
        try:
            importlib.import_module(core)
        except ImportError as failure:
            missing.append(str(failure))
    return {'lab': name, 'available': not missing, 'missing': missing,
            'microphone_optional': name in ('sound', 'agent', 'multimodal', 'hardware'),
            'camera_optional': name in ('image', 'vision', 'gesture', 'multimodal'),
            'hardware_connected': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description='AI小创客：选择实验，默认本地/模拟，硬件和联网单独启用。')
    parser.add_argument('lab', nargs='?', choices=LABS)
    parser.add_argument('--list', action='store_true', help='列出实验，不导入GUI')
    parser.add_argument('--check', action='store_true', help='检查所选实验依赖，不打开窗口/设备/网络')
    parser.add_argument('--workspace', type=Path, help='学习数据目录；默认用户目录下AI_Maker_Labs')
    options = parser.parse_args(argv)
    if options.list or options.lab is None:
        for name, title in catalog().items():
            print(f'{name:10} {title}')
        return 0
    if options.check:
        result = check(options.lab)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result['available'] else 1
    if options.workspace is not None:
        os.environ['AI_MAKER_LAB_WORKSPACE'] = str(options.workspace.expanduser().resolve())
    result = check(options.lab)
    if not result['available']:
        parser.exit(1, '缺少运行条件：' + ', '.join(result['missing']) + '\n请按labs/README.md安装对应依赖。\n')
    import tkinter as tk
    from .integrations import install
    module = importlib.import_module('.' + GUI_MODULES.get(options.lab, options.lab), __package__)
    root = tk.Tk()
    try:
        app = getattr(module, 'App', getattr(module, 'Lab', None))(root)
        install(app, options.lab)
        root.mainloop()
    except Exception:
        root.destroy()
        raise
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
