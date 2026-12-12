"""Writable learner files are separate from installed source and sample resources."""

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Workspace:
    root: Path
    lab: str

    def __post_init__(self):
        if self.lab not in ('knn', 'image', 'evaluation', 'vision', 'gesture', 'sound',
                            'text', 'multimodal', 'knowledge', 'robot', 'agent', 'hardware'):
            raise ValueError('未知实验工作区')
        object.__setattr__(self, 'root', Path(self.root).expanduser().resolve())
        self.path.mkdir(parents=True, exist_ok=True)

    @property
    def path(self):
        return self.root / self.lab

    def file(self, name):
        if not isinstance(name, str) or not name or Path(name).name != name or name in ('.', '..') or '\\' in name or '/' in name:
            raise ValueError('工作区文件名不能包含路径')
        return self.path / name

    @classmethod
    def from_environment(cls, lab):
        root = os.environ.get('AI_MAKER_LAB_WORKSPACE')
        return cls(Path(root) if root else Path.home() / 'AI_Maker_Labs', lab)
