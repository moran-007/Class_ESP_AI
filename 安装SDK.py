"""在准备上课的Python解释器中运行一次；统一安装SDK、课堂界面和依赖。"""
import os
from pathlib import Path
import subprocess
import sys


def main():
    source = Path(__file__).resolve().parent / 'sdk' / 'python'
    mirror = os.environ.get('AI_MAKER_PIP_INDEX',
                            'https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple')
    if sys.version_info < (3, 11):
        raise RuntimeError('需要Python 3.11或更高版本，并安装Tcl/Tk组件')
    print('安装到当前解释器：', sys.executable)
    subprocess.run([sys.executable, str(source.parents[1] / 'scripts' /
                                        'retire_legacy_labs.py')], check=True)
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check',
                    '--index-url', mirror, str(source)], check=True)
    print('安装完成。现在可以运行“启动AI课堂.py”，或在代码中导入ai_robot。')


if __name__ == '__main__':
    main()
