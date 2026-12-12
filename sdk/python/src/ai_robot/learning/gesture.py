"""Shared, local landmark classifier. No camera, GUI, network or hardware imports."""
from __future__ import annotations
import math, random, re, uuid
from collections import Counter
from dataclasses import dataclass, asdict
from ..model_io import read_json, write_json
import numpy as np

VERSION=1
SCHEMA='landmark_xy_aspect_center_rms_v1'
COUNTS={'hand':21,'pose':33}
DIM={'hand':42,'pose':44}
SOURCES={'synthetic','mediapipe'}
MAX_SAMPLES=3000
MAX_FILE=8 * 1024 * 1024
HAND_EDGES=[(0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),(5,9),(9,10),(10,11),(11,12),(9,13),(13,14),(14,15),(15,16),(13,17),(0,17),(17,18),(18,19),(19,20)]
POSE_EDGES=[(0,1),(1,2),(2,3),(3,7),(0,4),(4,5),(5,6),(6,8),(9,10),(11,12),(11,13),(13,15),(15,17),(15,19),(15,21),(12,14),(14,16),(16,18),(16,20),(16,22),(11,23),(12,24),(23,24),(23,25),(25,27),(27,29),(29,31),(24,26),(26,28),(28,30),(30,32)]
POSE_REQUIRED=[11,12,13,14,15,16,23,24,25,26,27,28]
ACTIONS={'不动作':None,'蓝灯':('light','blue'),'红灯':('light','red'),'绿灯':('light','green'),'灯灭':('light','off'),'左转':('servo',30),'居中':('servo',90),'右转':('servo',150),'开心':('face','happy'),'中性':('face','neutral')}

def mode_ok(mode):
    if not isinstance(mode,str) or mode not in COUNTS: raise ValueError('未知关键点模式')

def label_ok(label):
    if not isinstance(label,str) or not 1<=len(label.strip())<=30 or label!=label.strip() or any(ord(c)<32 for c in label): raise ValueError('类别名称须为1～30字符，不能含控制字符')
    try: label.encode('utf-8')
    except UnicodeError as error: raise ValueError('类别名称须为有效UTF-8') from error
    return label

def _numbers(value,shape,message):
    raw=np.asarray(value,dtype=object)
    if raw.shape!=shape or any(isinstance(v,(bool,np.bool_)) or not isinstance(v,(int,float,np.integer,np.floating)) for v in raw.flat):
        raise ValueError(message)
    a=raw.astype(float)
    if not np.isfinite(a).all() or np.max(np.abs(a))>10: raise ValueError(message)
    return a

def vector(mode,points,width,height,visibility=None,min_visibility=.5):
    """Aspect-correct 2D points, translation/scale normalization, no identity features."""
    mode_ok(mode)
    if not all(type(x) is int and 1<=x<=20000 for x in (width,height)): raise ValueError('图像尺寸无效')
    p=_numbers(points,(COUNTS[mode],2),'关键点数量或坐标无效')
    if type(min_visibility) not in (int,float) or not math.isfinite(min_visibility) or not 0<=min_visibility<=1: raise ValueError('可见度阈值无效')
    required=list(range(21)) if mode=='hand' else POSE_REQUIRED
    if (p[required]<0).any() or (p[required]>1).any(): raise ValueError('关键点出框，请完整入镜')
    if mode=='pose' and visibility is not None:
        v=_numbers(visibility,(33,),'关键点可见度无效')
        if (v<0).any() or (v>1).any() or (v[required]<min_visibility).any(): raise ValueError('人体关键点可见度不足，请完整入镜')
    xy=p*np.array([width,height]); origin=xy[0] if mode=='hand' else (xy[23]+xy[24])/2
    selected=xy if mode=='hand' else xy[11:33]
    centered=selected-origin
    scale=float(np.sqrt(np.mean(np.sum(centered**2,axis=1))))
    if scale<3: raise ValueError('关键点范围太小或重合')
    return tuple(float(v) for v in (centered/scale).ravel())

@dataclass(frozen=True)
class Sample:
    id:str
    label:str
    group:str
    feature:tuple

@dataclass(frozen=True)
class Dataset:
    mode:str
    source:str
    samples:tuple

@dataclass(frozen=True)
class Model:
    mode:str
    source:str
    k:int
    labels:tuple
    samples:tuple


def sample(label,group,feature): return Sample(uuid.uuid4().hex,label_ok(label),group,tuple(feature))

def validated_samples(mode,rows):
    mode_ok(mode)
    if not isinstance(rows,(list,tuple)) or len(rows)>MAX_SAMPLES: raise ValueError('数据集过大')
    ids=set(); groups={}; out=[]
    for s in rows:
        if not isinstance(s,Sample): raise ValueError('样本格式错误')
        label_ok(s.label)
        if not isinstance(s.id,str) or not re.fullmatch(r'[0-9a-f]{32}',s.id) or s.id in ids: raise ValueError('样本ID无效或重复')
        if not isinstance(s.group,str) or not re.fullmatch(r'[0-9a-f]{32}',s.group): raise ValueError('采集批次ID无效')
        if s.group in groups and groups[s.group]!=s.label: raise ValueError('同一采集批次只能属于一个类别，请新建批次')
        a=_numbers(s.feature,(DIM[mode],),'特征格式无效')
        ids.add(s.id); groups[s.group]=s.label; out.append(Sample(s.id,s.label,s.group,tuple(map(float,a))))
    if len(set(groups.values()))>20: raise ValueError('最多20个类别')
    return tuple(out)

def validate_dataset(ds):
    if not isinstance(ds,Dataset) or not isinstance(ds.source,str) or ds.source not in SOURCES: raise ValueError('数据来源无效')
    return Dataset(ds.mode,ds.source,validated_samples(ds.mode,ds.samples))

def split(ds,seed=42):
    ds=validate_dataset(ds); by={}
    if type(seed) is not int or not 0<=seed<=2**32-1: raise ValueError('随机种子须为0～2^32-1整数')
    for s in ds.samples: by.setdefault(s.label,{}).setdefault(s.group,[]).append(s)
    if len(by)<2: raise ValueError('至少需要两个类别')
    rng=random.Random(seed); train=[]; val=[]; test=[]
    for label,groups in sorted(by.items()):
        keys=sorted(groups); n=len(keys)
        if n<3: raise ValueError(f'{label} 至少需要3个独立采集批次（建议5～10）')
        rng.shuffle(keys); held=max(1,round(n*.2)); held=min(held,(n-1)//2)
        for key in keys[:held]: val.extend(groups[key])
        for key in keys[held:2*held]: test.extend(groups[key])
        for key in keys[2*held:]: train.extend(groups[key])
    return train,val,test

def fit(mode,source,rows,k):
    if not isinstance(source,str) or source not in SOURCES: raise ValueError('来源无效')
    rows=validated_samples(mode,rows); labels=tuple(sorted(set(s.label for s in rows)))
    if len(labels)<2 or type(k) is not int or not 1<=k<=min(31,len(rows)): raise ValueError('至少2类，K须为1～31且不超过训练样本数')
    return Model(mode,source,k,labels,rows)

class Predictor:
    def __init__(self,model):
        self.model=fit(model.mode,model.source,model.samples,model.k)
        self.x=np.asarray([s.feature for s in self.model.samples]); self.y=[s.label for s in self.model.samples]
    def predict(self,feature,min_vote=.6,max_distance=.45):
        a=_numbers(feature,(DIM[self.model.mode],),'输入特征无效')
        if type(min_vote) not in (int,float) or type(max_distance) not in (int,float) or not math.isfinite(min_vote) or not math.isfinite(max_distance) or not 0<=min_vote<=1 or not 0<=max_distance<=10: raise ValueError('拒识参数无效')
        d=np.sqrt(np.mean((self.x-a)**2,axis=1)); order=np.argsort(d,kind='stable')[:self.model.k]
        votes=Counter(self.y[i] for i in order); best=min(votes,key=lambda l:(-votes[l],next(j for j,i in enumerate(order) if self.y[i]==l),l))
        fraction=votes[best]/self.model.k; nearest=float(d[order[0]])
        accepted=fraction>=min_vote and nearest<=max_distance
        return {'label':best if accepted else None,'candidate':best,'vote':fraction,'distance':nearest,'accepted':accepted,'votes':dict(votes)}

def evaluate(predictor,rows,min_vote=.6,max_distance=.45):
    labels=list(predictor.model.labels); matrix=[[0]*(len(labels)+1) for _ in labels]; wrong=[]; accepted=correct=0
    for s in rows:
        r=predictor.predict(s.feature,min_vote,max_distance); pred=r['label']; matrix[labels.index(s.label)][labels.index(pred) if pred is not None else len(labels)]+=1
        accepted+=int(r['accepted']); correct+=int(pred==s.label)
        if pred!=s.label: wrong.append({'id':s.id,'true':s.label,**r})
    n=len(rows)
    return {'labels':labels,'matrix':matrix,'total':n,'accuracy':correct/n if n else 0,'coverage':accepted/n if n else 0,'accepted_accuracy':correct/accepted if accepted else None,'errors':wrong}

def train(ds,k=3,seed=42,min_vote=.6,max_distance=.45):
    a,b,c=split(ds,seed); model=fit(ds.mode,ds.source,a,k); pred=Predictor(model)
    return model,{'schema_version':1,'mode':ds.mode,'source':ds.source,'k':k,'seed':seed,'min_vote':min_vote,'max_distance':max_distance,'split_counts':[len(a),len(b),len(c)],'group_counts':[len(set(s.group for s in x)) for x in (a,b,c)],'validation':evaluate(pred,b,min_vote,max_distance),'test':evaluate(pred,c,min_vote,max_distance)}

def dump(path,data):
    """Atomically write strict, bounded data-only JSON (at most 8 MiB)."""
    write_json(path,data,max_bytes=MAX_FILE)


def load(path):
    return read_json(path,max_bytes=MAX_FILE)

def save_dataset(path,ds):
    ds=validate_dataset(ds); dump(path,{'schema_version':VERSION,'feature_schema':SCHEMA,'kind':'dataset',**asdict(ds)})

def _read(path,kind):
    d=load(path)
    keys={'schema_version','feature_schema','kind','mode','source','samples'}|({'k','labels'} if kind=='model' else set())
    if not isinstance(d,dict) or set(d)!=keys or type(d['schema_version']) is not int or d['schema_version']!=VERSION or d['feature_schema']!=SCHEMA or d['kind']!=kind: raise ValueError('文件类型或版本不兼容')
    if not isinstance(d['samples'],list) or len(d['samples'])>MAX_SAMPLES: raise ValueError('样本数无效')
    if any(not isinstance(s,dict) or set(s)!={'id','label','group','feature'} for s in d['samples']): raise ValueError('样本字段无效')
    rows=tuple(Sample(**s) for s in d['samples']); return d,rows

def load_dataset(path):
    d,rows=_read(path,'dataset'); return validate_dataset(Dataset(d['mode'],d['source'],rows))

def save_model(path,model):
    model=fit(model.mode,model.source,model.samples,model.k); dump(path,{'schema_version':VERSION,'feature_schema':SCHEMA,'kind':'model',**asdict(model)})

def load_model(path):
    d,rows=_read(path,'model'); m=fit(d['mode'],d['source'],rows,d['k'])
    if list(m.labels)!=d['labels']: raise ValueError('模型标签不一致')
    return m

def demo_points(mode,label):
    mode_ok(mode)
    if mode=='hand':
        p=[(.50,.82),(.43,.73),(.35,.66),(.28,.60),(.22,.55)]
        for idx,x in enumerate([.40,.49,.58,.67]):
            extended=label=='张开手掌' or label=='剪刀手' and idx<2
            if extended: p.extend([(x,.61),(x,.44),(x,.30),(x,.18)])
            else: p.extend([(x,.61),(x,.51),(x+.02,.55),(x+.03,.63)])
        if label!='张开手掌': p[1:5]=[(.43,.73),(.39,.65),(.43,.61),(.48,.60)]
        return np.array(p)
    p=np.tile([.5,.17],(33,1)); p[11]=(.4,.30);p[12]=(.6,.30);p[23]=(.44,.57);p[24]=(.56,.57)
    for s,idx in [(-1,0),(1,1)]:
        elbow=(.5+s*.19,.40); wrist=(.5+s*.20,.53)
        if label=='双手举高': elbow=(.5+s*.20,.20);wrist=(.5+s*.22,.06)
        elif label=='双臂平举': elbow=(.5+s*.26,.30);wrist=(.5+s*.40,.30)
        p[13+idx]=elbow;p[15+idx]=wrist
        for j in [17,19,21]: p[j+idx]=wrist
        p[25+idx]=(.5+s*.09,.73);p[27+idx]=(.5+s*.11,.91);p[29+idx]=(.5+s*.11,.93);p[31+idx]=(.5+s*.15,.94)
    return p

def demo_labels(mode): return ['张开手掌','握拳','剪刀手'] if mode=='hand' else ['双手举高','双臂平举','双手放下']

def demo_dataset(mode,seed=42):
    rng=np.random.default_rng(seed); rows=[]
    for label in demo_labels(mode):
        base=demo_points(mode,label)
        for _ in range(5):
            group=uuid.uuid5(uuid.NAMESPACE_URL,f"ai-maker-demo/{mode}/{seed}/{label}/{_}").hex; bias=rng.normal(0,.009,base.shape)
            for j in range(6):
                points=np.clip((base-.5)*rng.uniform(.85,.98)+.5+bias+rng.normal(0,.008,base.shape),.01,.99)
                rows.append(Sample(uuid.uuid5(uuid.NAMESPACE_URL,f"{group}/{j}").hex,label,group,vector(mode,points,640,480)))
    return Dataset(mode,'synthetic',tuple(rows))

def mapped_action(label,mapping):
    action=ACTIONS.get(mapping.get(label,'不动作')) if label is not None else None
    return {'action':action[0],{'light':'color','servo':'angle','face':'expression'}[action[0]]:action[1]} if action else None
