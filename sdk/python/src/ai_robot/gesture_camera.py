"""Optional MediaPipe landmark backend. Explicit trusted local assets only.

Importing this module does not import MediaPipe, download a model or open a camera.
The caller owns camera capture and must close this landmarker in a finally block.
"""
from pathlib import Path
import math
import numpy as np
from .learning.gesture import mode_ok, vector


class Landmarker:
    def __init__(self,mode,confidence=.5,*,model_path=None,trusted=False):
        mode_ok(mode)
        if type(confidence) not in (int,float) or not math.isfinite(confidence) or not 0<=confidence<=1:
            raise ValueError('检测阈值须为0～1有限数')
        if model_path is None:
            raise FileNotFoundError('请显式指定已核对的本地MediaPipe .task文件；不会自动下载')
        path=Path(model_path).expanduser().resolve()
        if path.suffix.casefold()!='.task' or not path.is_file():
            raise FileNotFoundError('需要已存在的本地MediaPipe .task文件')
        if trusted is not True: raise ValueError('加载前须确认模型来源可信（trusted=True）')
        try:
            import mediapipe as mp
            from mediapipe.tasks import python
            from mediapipe.tasks.python import vision
        except ImportError as error:
            raise RuntimeError('真实关键点识别需要可选MediaPipe依赖') from error
        self.mode=mode; self.mp=mp; self.closed=False
        base=python.BaseOptions(model_asset_path=str(path))
        if mode=='hand':
            options=vision.HandLandmarkerOptions(base_options=base,running_mode=vision.RunningMode.IMAGE,
                num_hands=2,min_hand_detection_confidence=confidence,min_hand_presence_confidence=confidence)
            self.detector=vision.HandLandmarker.create_from_options(options)
        else:
            options=vision.PoseLandmarkerOptions(base_options=base,running_mode=vision.RunningMode.IMAGE,
                num_poses=2,min_pose_detection_confidence=confidence,min_pose_presence_confidence=confidence)
            self.detector=vision.PoseLandmarker.create_from_options(options)
    def detect(self,rgb):
        if self.closed: raise RuntimeError('关键点检测器已关闭')
        if not isinstance(rgb,np.ndarray) or rgb.dtype!=np.uint8 or rgb.ndim!=3 or rgb.shape[2]!=3 or min(rgb.shape[:2])<1 or rgb.shape[0]*rgb.shape[1]>16_000_000:
            raise ValueError('需要最多1600万像素的RGB uint8图像')
        rgb=np.ascontiguousarray(rgb); h,w=rgb.shape[:2]
        image=self.mp.Image(image_format=self.mp.ImageFormat.SRGB,data=rgb)
        result=self.detector.detect(image)
        found=result.hand_landmarks if self.mode=='hand' else result.pose_landmarks
        if len(found)!=1: return None,None,'请保持恰好一只手或一个人入镜'
        points=np.array([(p.x,p.y) for p in found[0]],dtype=float)
        visibility=None if self.mode=='hand' else [p.visibility for p in found[0]]
        try: feature=vector(self.mode,points,w,h,visibility)
        except ValueError as error: return points,None,str(error)
        return points,feature,'关键点有效'
    def close(self):
        if not self.closed:
            self.closed=True
            self.detector.close()
    def __enter__(self): return self
    def __exit__(self,*_): self.close()
