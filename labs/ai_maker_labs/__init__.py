"""Source-tree compatibility loader; installed code belongs to ai-maker-robot.

This folder is not packaged by the compatibility metapackage. It lets old
source-tree launch commands find the single canonical GUI implementation.
"""
from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[2] /
                'sdk' / 'python' / 'src' / 'ai_maker_labs')]
