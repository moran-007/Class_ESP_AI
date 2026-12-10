"""Retire overlapping distributions before unified SDK installation."""
from importlib.metadata import PackageNotFoundError, version
import subprocess
import sys


def main():
    try:
        old_version = version('ai-maker-labs')
    except PackageNotFoundError:
        old_version = ''
    # Pre-unification distributions owned the same module path/console script.
    # Uninstall them first so a later uninstall cannot remove SDK-owned files.
    if old_version.startswith(('0.1.', '0.2.')):
        subprocess.run([sys.executable, '-m', 'pip', 'uninstall', '-y',
                        'ai-maker-labs'], check=True)
    obsolete = ('opencv-python', 'opencv-python-headless',
                'opencv-contrib-python-headless')
    installed = []
    for name in (*obsolete, 'opencv-contrib-python'):
        try:
            version(name)
            installed.append(name)
        except PackageNotFoundError:
            pass
    if any(name in installed for name in obsolete):
        print('清理当前解释器中重叠的cv2分发，随后统一安装opencv-contrib-python。')
        subprocess.run([sys.executable, '-m', 'pip', 'uninstall', '-y',
                        *installed], check=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
