"""把SDK附带的示例复制到当前目录，不覆盖已有文件，也不执行硬件动作。"""
from pathlib import Path
from ai_robot import copy_examples


if __name__ == '__main__':
    for path in copy_examples(Path.cwd() / 'AI_Maker_Examples'):
        print(path)
