"""Check local lab installation without GUI, network, audio or device access."""
from importlib.metadata import version
from pathlib import Path
import sys
import tomllib


def main():
    root = Path(__file__).resolve().parents[1]
    try:
        import ai_robot
        import ai_maker_labs
        expected = tomllib.loads((root/'sdk/python/pyproject.toml').read_text(encoding='utf-8'))['project']['version']
        if (Path(sys.prefix).resolve() != (root/'.venv').resolve()
                or Path(ai_robot.__file__).resolve() != root/'sdk/python/src/ai_robot/__init__.py'
                or Path(ai_maker_labs.__file__).resolve() != root/'sdk/python/src/ai_maker_labs/__init__.py'
                or ai_robot.__version__ != expected
                or version('ai-maker-robot') != expected):
            raise ValueError('local SDK or lab installation is missing/stale')
    except (ImportError, ValueError, OSError) as error:
        print(str(error),file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
