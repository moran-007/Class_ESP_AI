"""Local detection, geometry, and data-only exports. No GUI or device control."""
from __future__ import annotations
from dataclasses import dataclass
from collections import Counter
from pathlib import Path
import math, csv, os, hashlib
import numpy as np
from ..model_io import write_json

def _opencv():
    import cv2
    return cv2

MAX_PIXELS = 16_000_000
MAX_FILE = 32 * 1024 * 1024
WEIGHTS = None  # No bundled or automatically downloaded executable model assets.

@dataclass(frozen=True)
class Detection:
    label: str
    box: tuple[int,int,int,int]  # half-open x1,y1,x2,y2
    score: float | None = None
    class_id: int | None = None
    def __post_init__(self):
        _text(self.label, '类别', 128)
        if not isinstance(self.box, (tuple, list)) or len(self.box) != 4 or any(type(v) is not int for v in self.box):
            raise ValueError('目标框须为四个整数')
        x1,y1,x2,y2=self.box
        if x1<0 or y1<0 or x2<=x1 or y2<=y1:
            raise ValueError('目标框须为正面积半开区间')
        object.__setattr__(self, 'box', tuple(self.box))
        if self.score is not None and (type(self.score) not in (int,float) or not math.isfinite(self.score) or not 0<=self.score<=1):
            raise ValueError('检测分数须为0～1有限数或None')
        if self.class_id is not None and (type(self.class_id) is not int or self.class_id<0):
            raise ValueError('类别ID须为非负整数')
    def as_dict(self, width, height):
        if type(width) is not int or type(height) is not int or min(width,height)<1 or self.box[2]>width or self.box[3]>height:
            raise ValueError('目标框须在有效原图范围内')
        x1,y1,x2,y2 = self.box
        cx,cy=(x1+x2)/2,(y1+y2)/2
        return {'label':self.label,'class_id':self.class_id,'score':self.score,
                'box_xyxy':list(self.box),'center_xy':[cx,cy],
                'center_normalized':[cx/width,cy/height],
                'size_wh':[x2-x1,y2-y1], 'area_pixels':(x2-x1)*(y2-y1),
                'zone': 'left' if cx/width < 1/3 else 'right' if cx/width >= 2/3 else 'center'}

@dataclass(frozen=True)
class Settings:
    conf: float = .35
    iou: float = .45
    imgsz: int = 416
    min_area: int = 400
    label_filter: str = ''
    def __post_init__(self):
        if not all(type(x) in (int,float) and math.isfinite(x) and .05<=x<=.95 for x in (self.conf,self.iou)):
            raise ValueError('置信分数和IoU阈值须在0.05～0.95之间')
        if type(self.imgsz) is not int or self.imgsz not in (320,416,640): raise ValueError('输入尺寸须为320/416/640')
        if type(self.min_area) is not int or not 1<=self.min_area<=100000: raise ValueError('最小面积须为1～100000整数')
        _text(self.label_filter, '类别筛选', 200, empty=True)

def _text(value, name, maximum=128, *, empty=False):
    if not isinstance(value,str) or len(value)>maximum or (not empty and not value) or any(ord(c)<32 for c in value):
        raise ValueError(name+'格式无效')
    try: value.encode('utf-8')
    except UnicodeError as error: raise ValueError(name+'须为有效UTF-8') from error
    return value


def checked_frame(frame):
    if not isinstance(frame,np.ndarray) or frame.dtype!=np.uint8 or frame.ndim!=3 or frame.shape[2]!=3 or min(frame.shape[:2])<1 or frame.shape[0]*frame.shape[1]>MAX_PIXELS:
        raise ValueError('图像须为有效的BGR uint8三通道，最多1600万像素')
    return np.ascontiguousarray(frame)

def read_image(path):
    from PIL import Image, ImageOps
    path=Path(path)
    if path.stat().st_size>MAX_FILE: raise ValueError('图片文件超过32MB')
    with Image.open(path) as img:
        if img.width*img.height>MAX_PIXELS: raise ValueError('图片超过1600万像素')
        rgb=np.array(ImageOps.exif_transpose(img).convert('RGB'))
    return _opencv().cvtColor(rgb,_opencv().COLOR_RGB2BGR)

def normalize_box(raw,width,height):
    if isinstance(raw,np.ndarray) and raw.ndim!=1: raise ValueError('无效目标框')
    if not isinstance(raw,(list,tuple,np.ndarray)) or len(raw)!=4 or any(isinstance(x,(bool,str)) or not isinstance(x,(int,float,np.integer,np.floating)) or not math.isfinite(float(x)) for x in raw): raise ValueError('无效目标框')
    if type(width) is not int or type(height) is not int or min(width,height)<1: raise ValueError('无效图像尺寸')
    x1,y1,x2,y2=map(float,raw)
    if x2<=x1 or y2<=y1: return None
    x1=max(0,min(width,math.floor(x1))); x2=max(0,min(width,math.ceil(x2)))
    y1=max(0,min(height,math.floor(y1))); y2=max(0,min(height,math.ceil(y2)))
    if x2<=x1 or y2<=y1: return None
    return (x1,y1,x2,y2)

def box_iou(a,b):
    x1,y1,x2,y2=a; X1,Y1,X2,Y2=b
    inter=max(0,min(x2,X2)-max(x1,X1))*max(0,min(y2,Y2)-max(y1,Y1))
    union=(x2-x1)*(y2-y1)+(X2-X1)*(Y2-Y1)-inter
    return inter/union if union>0 else 0.

def apply_filter(detections,settings):
    names={n.strip().casefold() for n in settings.label_filter.replace('，',',').split(',') if n.strip()}
    return [d for d in detections if (not names or d.label.casefold() in names) and (d.box[2]-d.box[0])*(d.box[3]-d.box[1])>=settings.min_area and (d.score is None or d.score>=settings.conf)]

class ColorDetector:
    """Transparent HSV rules, NOT a trained AI model."""
    name='HSV规则（非AI）'
    def detect(self,frame,settings):
        hsv=_opencv().cvtColor(checked_frame(frame),_opencv().COLOR_BGR2HSV)
        masks={'red':_opencv().inRange(hsv,(0,100,80),(10,255,255))|_opencv().inRange(hsv,(170,100,80),(179,255,255)),
               'green':_opencv().inRange(hsv,(40,90,70),(85,255,255)),
               'blue':_opencv().inRange(hsv,(95,100,70),(135,255,255)),
               'yellow':_opencv().inRange(hsv,(19,100,100),(35,255,255))}
        out=[]
        for label,mask in masks.items():
            mask=_opencv().morphologyEx(mask,_opencv().MORPH_OPEN,np.ones((3,3),np.uint8))
            contours,_=_opencv().findContours(mask,_opencv().RETR_EXTERNAL,_opencv().CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                if _opencv().contourArea(cnt)<settings.min_area: continue
                x,y,w,h=_opencv().boundingRect(cnt); out.append(Detection(label,(x,y,x+w,y+h)))
        return sorted(apply_filter(out,settings),key=lambda d:(d.label,d.box))[:100]

class YoloDetector:
    name='YOLO11n（预训练AI）'
    def __init__(self,weights=WEIGHTS,*,trusted=False,sha256=None):
        # PyTorch model files can execute code. The caller must explicitly trust
        # this local asset; a filename is not a trust decision.
        if weights is None:
            raise FileNotFoundError('请显式指定教师已核对的本地YOLO .pt文件；不会自动下载')
        weights=Path(weights).expanduser().resolve()
        if not weights.is_file() or weights.suffix.casefold()!='.pt':
            raise FileNotFoundError('需要已存在的本地YOLO .pt文件')
        if trusted is not True:
            raise ValueError('加载.pt前须显式确认可信来源（trusted=True）')
        if sha256 is not None:
            if not isinstance(sha256,str) or len(sha256)!=64 or any(c not in '0123456789abcdefABCDEF' for c in sha256):
                raise ValueError('sha256须为64位十六进制字符串')
            digest=hashlib.sha256()
            with weights.open('rb') as source:
                for block in iter(lambda:source.read(1024*1024),b''): digest.update(block)
            if digest.hexdigest()!=sha256.lower(): raise ValueError('本地模型SHA256不匹配')
        os.environ['YOLO_AUTOINSTALL']='false'
        from ultralytics import YOLO, settings as usettings
        usettings.update({'sync':False})
        self.model=YOLO(str(weights),task='detect')
    def detect(self,frame,settings):
        frame=checked_frame(frame)
        result=self.model.predict(source=frame,conf=settings.conf,iou=settings.iou,imgsz=settings.imgsz,device='cpu',max_det=100,verbose=False,save=False,show=False)[0]
        return parse_yolo_result(result,frame.shape[1],frame.shape[0],settings)

def parse_yolo_result(result,width,height,settings):
    if result.boxes is None: return []
    b=result.boxes
    coords=b.xyxy.cpu().tolist(); scores=b.conf.cpu().tolist(); classes=b.cls.cpu().tolist()
    if len(coords)>1000 or len(coords)!=len(scores) or len(coords)!=len(classes): raise ValueError('检测结果长度不一致')
    out=[]
    for raw,score,cls in zip(coords,scores,classes):
        if type(score) not in (int,float) or type(cls) not in (int,float) or not math.isfinite(score) or not 0<=score<=1 or not math.isfinite(cls) or cls<0 or int(cls)!=cls: raise ValueError('检测模型返回无效类别或分数')
        box=normalize_box(raw,width,height)
        if box is None: continue
        label=str(result.names[int(cls)])
        out.append(Detection(label,box,float(score),int(cls)))
    return apply_filter(out,settings)

def demo_frame():
    f=np.full((480,640,3),230,np.uint8)
    _opencv().circle(f,(100,120),45,(20,20,220),-1)
    _opencv().circle(f,(220,330),38,(20,20,220),-1)
    _opencv().rectangle(f,(330,70),(430,180),(220,40,20),-1)
    _opencv().rectangle(f,(465,260),(570,390),(20,180,30),-1)
    _opencv().fillPoly(f,[np.array([[250,60],[300,150],[200,150]],np.int32)],(0,220,245))
    return f

def annotate(frame,detections,selected=-1):
    out=checked_frame(frame).copy(); h,w=out.shape[:2]
    detections=_checked_detections(detections,w,h)
    for i,d in enumerate(detections):
        x,y,X,Y=d.box; c=(0,190,0) if i!=selected else (0,180,255)
        _opencv().rectangle(out,(x,y),(X-1,Y-1),c,3 if i==selected else 2)
        cx,cy=(x+X)//2,(y+Y)//2; _opencv().drawMarker(out,(cx,cy),c,_opencv().MARKER_CROSS,12,2)
        label=f'{i+1} {d.label}'+('' if d.score is None else f' {d.score:.2f}')
        _opencv().putText(out,label,(x,max(15,y-4)),_opencv().FONT_HERSHEY_SIMPLEX,.5,(20,20,20),3,_opencv().LINE_AA)
        _opencv().putText(out,label,(x,max(15,y-4)),_opencv().FONT_HERSHEY_SIMPLEX,.5,(255,255,255),1,_opencv().LINE_AA)
    for x in (w//3,2*w//3): _opencv().line(out,(x,0),(x,h-1),(125,125,125),1)
    return out

def crop(frame,detection):
    frame=checked_frame(frame); h,w=frame.shape[:2]
    b=normalize_box(detection.box,w,h)
    if b is None: raise ValueError('目标区域为空')
    x,y,X,Y=b; return frame[y:Y,x:X].copy()

def report(frame,detections,source,engine,settings,elapsed_ms,frame_id,manual_count=None):
    h,w=checked_frame(frame).shape[:2]
    detections=_checked_detections(detections,w,h)
    _text(source,'来源'); _text(engine,'检测器')
    if type(frame_id) is not int and not isinstance(frame_id,str): raise ValueError('帧ID格式无效')
    if isinstance(frame_id,str): _text(frame_id,'帧ID')
    if type(elapsed_ms) not in (int,float) or not math.isfinite(elapsed_ms) or elapsed_ms<0: raise ValueError('推理时长无效')
    if manual_count is not None and (type(manual_count) is not int or not 0<=manual_count<=10000): raise ValueError('人工数量无效')
    return {'schema_version':1,'source':source,'engine':engine,'frame_id':frame_id,
            'image_size':[w,h],'inference_ms':round(elapsed_ms,2),'settings':vars(settings),
            'count':len(detections),'counts':dict(Counter(d.label for d in detections)),
            'manual_count':manual_count,'count_error':None if manual_count is None else len(detections)-manual_count,
            'detections':[d.as_dict(w,h) for d in detections]}

def save_image(path,frame):
    from PIL import Image
    Image.fromarray(_opencv().cvtColor(checked_frame(frame),_opencv().COLOR_BGR2RGB)).save(path)

def save_report(path,data):
    write_json(path,data)

def save_csv(path,data):
    def safe(value):
        if isinstance(value,str) and value.startswith(('=','+','-','@','\t','\r','\n')): return "'"+value
        return value
    # Every textual field is untrusted spreadsheet data.
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f); writer.writerow(['frame_id','engine','label','score','x1','y1','x2','y2','cx','cy','cx_norm','cy_norm','zone'])
        for d in data['detections']:
            writer.writerow([safe(v) for v in [data['frame_id'],data['engine'],d['label'],d['score'],*d['box_xyxy'],*d['center_xy'],*d['center_normalized'],d['zone']]])


def _checked_detections(detections,width,height):
    if not isinstance(detections,(list,tuple)) or len(detections)>1000:
        raise ValueError('检测结果最多1000项')
    for detection in detections:
        if not isinstance(detection,Detection) or detection.box[2]>width or detection.box[3]>height:
            raise ValueError('检测框须在原图范围内')
    return tuple(detections)


def to_perception(frame,detections,*,frame_id,source,captured_at,model_id):
    """Convert original BGR pixels and half-open xyxy boxes to SDK xywh.

    HSV matches carry score=None / not_applicable; no confidence is invented.
    No camera, model, network or hardware is opened by this conversion.
    """
    from ..perception import Frame, Detection as SDKDetection, PerceptionResult
    frame=checked_frame(frame); h,w=frame.shape[:2]
    detections=_checked_detections(detections,w,h)
    original=Frame(frame.tobytes(),w,h,'bgr24',frame_id,source,captured_at)
    boxes=tuple(SDKDetection(d.label,d.score,(d.box[0],d.box[1],d.box[2]-d.box[0],d.box[3]-d.box[1]),
                            'not_applicable' if d.score is None else 'model_score') for d in detections)
    return PerceptionResult(original,boxes,model_id)
