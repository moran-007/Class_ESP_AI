"""Classroom image collection/training helpers; optional libraries load on use.

Data uses the existing image Dataset and NPZ model format shared by the GUI and
Vision. Importing this module does not create files, open a camera or load a model.
One ImageTrainer instance is intended for one calling thread.
"""
from __future__ import annotations

import copy
import math
from pathlib import Path
import time
import uuid

from ..vision import Vision


class ImageTrainer:
    """Collect explicit labels, train, and export a model for Vision(image_model=...).

    ``root`` defaults to ``Path.cwd() / 'AI_Maker_Training'``. Constructing a
    trainer creates/loads this dataset directory but never opens a camera.
    Each capture() call receives one capture-group ID; collect separate scenes
    in separate calls to obtain independent groups for train/validation/test.
    """
    def __init__(self, root=None, *, camera=0):
        self._vision = Vision(camera=camera)
        try:
            from .image import Dataset
        except ImportError as error:
            raise RuntimeError('图像训练需要可选NumPy与Pillow依赖') from error
        self.dataset = Dataset(Path(root).expanduser() if root is not None else Path.cwd()/'AI_Maker_Training')
        self._closed, self._busy = False, False
        self.last_report = None

    def _require(self):
        if self._closed: raise RuntimeError('ImageTrainer已经关闭，请新建实例')
        if self._busy: raise RuntimeError('训练正在进行，请等待或通过cancelled回调取消')

    @property
    def root(self):
        return self.dataset.root

    @property
    def rows(self):
        """Return an independent snapshot of saved sample metadata."""
        return copy.deepcopy(self.dataset.rows)

    def _label_group(self, label, group):
        from .image import _text
        label = _text(label,40,'类别').strip()
        if group is not None:
            group = _text(group,128,'分组')
            if any(row.get('group',row['id']) == group and row['label'] != label for row in self.dataset.rows):
                raise ValueError('同一采集批次不能跨类别；请为新类别新建批次')
        return label, group

    def add(self, image, label, *, source='import', group=None):
        """Save an imported path/Pillow/Frame image with its explicit label.

        Returns True when added, False for an exact duplicate. Input image
        ownership stays with the caller; only an independent conversion closes.
        """
        self._require()
        label, group = self._label_group(label, group)
        if image is None: raise ValueError('add需要明确图像；摄像头采样请调用capture')
        prepared, _ = self._vision._input_image(image)
        try: return self.dataset.add(prepared, label, source=source, group=group)
        finally: prepared.close()

    def capture(self, label, *, count=1, interval=.1, group=None, cancelled=None):
        """Save up to 100 camera samples in one group; no recognition model needed.

        Cancellation/failure stops immediately, preserving already saved images.
        Repeated identical images are deduplicated by the existing dataset core.
        """
        self._require()
        label, group = self._label_group(label, group)
        if type(count) is not int or not 1 <= count <= 100:
            raise ValueError('count须为1～100整数')
        if type(interval) not in (int,float) or not math.isfinite(interval) or not 0 <= interval <= 5:
            raise ValueError('interval须为0～5秒有限数值')
        if cancelled is not None and not callable(cancelled): raise ValueError('cancelled须为回调或None')
        group = uuid.uuid4().hex if group is None else group
        paths = []
        for index in range(count):
            if cancelled is not None and cancelled(): raise InterruptedError('采集已取消；已保存样本保留')
            with self._vision.capture() as image:
                if cancelled is not None and cancelled(): raise InterruptedError('采集已取消；已保存样本保留')
                if self.dataset.add(image, label, source=f'camera:{self._vision.camera}', group=group):
                    paths.append(str(self.dataset.path(self.dataset.rows[-1])))
            if interval and index+1 < count: time.sleep(interval)
        return dict(label=label, group=group, requested=count, added=len(paths), paths=paths,
                    physical_verified=False)

    def train(self, model_path, *, report_path=None, mode='lite', epochs=30, batch=16,
              lr=.01, seed=42, roi=100, methods=None, copies=1,
              threshold=.70, margin=.15, progress=None, cancelled=None):
        """Train grouped data and atomically save compatible NPZ; return report.

        Default lite mode is local NumPy training. Optional mobile mode requires
        teacher-prepared offline MobileNet weights. Model ROI and rejection
        settings are exported and reused by Vision. report_path is optional;
        model saving and optional report saving are separate filesystem actions.
        """
        self._require()
        target = Path(model_path).expanduser()
        if target.suffix.lower() != '.npz': raise ValueError('model_path须以.npz结尾')
        report_target = Path(report_path).expanduser() if report_path is not None else None
        if report_target is not None:
            if report_target.suffix.lower() != '.json': raise ValueError('report_path须以.json结尾')
            if report_target.resolve() in (target.resolve(), self.dataset.manifest.resolve()):
                raise ValueError('评价报告不能覆盖模型或数据集清单')
        if progress is not None and not callable(progress): raise ValueError('progress须为回调或None')
        if cancelled is not None and not callable(cancelled): raise ValueError('cancelled须为回调或None')
        from . import image
        self._busy = True
        try:
            model, _, report = image.train(
                self.dataset.root, self.rows, mode=mode, epochs=epochs, batch=batch,
                lr=lr, seed=seed, roi=roi, methods=methods, copies=copies,
                threshold=threshold, margin=margin,
                progress=progress if progress is not None else lambda *args:None,
                cancelled=cancelled if cancelled is not None else lambda:False)
            if self._closed: raise RuntimeError('训练器已关闭，不继续导出模型')
            target.parent.mkdir(parents=True, exist_ok=True)
            model.save(target)
            report = {**report, 'model_file':target.name, 'physical_verified':False}
            if report_target is not None: image.write_json(report_target, report)
            self.last_report = copy.deepcopy(report)
            return report
        finally:
            self._busy = False

    def close(self):
        if self._closed: return
        self._closed = True
        self._vision.close()

    def __enter__(self):
        self._require()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is None:
            self.close()
        else:
            try: self.close()
            except Exception as error:
                import warnings
                warnings.warn(str(error), RuntimeWarning)


__all__ = ['ImageTrainer']
