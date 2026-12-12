"""Local image classification engine. No camera, network or GUI on import."""
from __future__ import annotations
import hashlib, io, json, math, os, random, tempfile, zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageOps, ImageEnhance
from ..model_io import read_json, write_json as _write_json, _pairs, _constant

SCHEMA = 1
MODEL_SCHEMA = 2
MODES = {'lite': '颜色+形状特征 / MLP', 'mobile': 'MobileNetV3 Small / MLP (迁移学习)'}
MAX_IMAGES=3000
BACKGROUND_LABEL='背景/未知'
PRESETS={
    'quick': dict(mode='lite',epochs=30,batch=16,lr=.01,roi=100,copies=0,augment=(),threshold=.70,margin=.15),
    'object': dict(mode='mobile',epochs=80,batch=16,lr=.005,roi=75,copies=2,augment=('rotate','light','zoom'),threshold=.70,margin=.15),
    'lite_object': dict(mode='lite',epochs=60,batch=16,lr=.005,roi=75,copies=2,augment=('rotate','light','zoom'),threshold=.70,margin=.15),
}
AUGMENTS=('flip','rotate','light','zoom')
MAX_MODEL_BYTES = 32_000_000
# 100 labels × 40 Unicode characters, including JSON escapes and UTF-32 NPY
# storage. Keep this bounded separately from the small NPY header budget.
MAX_METADATA_BYTES = 64 * 1024


def _text(value, maximum, name):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum or any(ord(c)<32 for c in value):
        raise ValueError(f'{name}须为1～{maximum}字符，不包含控制字符')
    try: value.encode('utf-8')
    except UnicodeError as error: raise ValueError(f'{name}不是有效UTF-8文字') from error
    return value


def _labels(labels):
    if not isinstance(labels,(list,tuple)) or not 2<=len(labels)<=100:
        raise ValueError('类别须为2～100类')
    for label in labels: _text(label,40,'类别')
    if len(set(labels))!=len(labels): raise ValueError('类别不能重复')
    return list(labels)


def _number_array(value):
    def check(item):
        if isinstance(item,(list,tuple)):
            for child in item: check(child)
        elif isinstance(item,(bool,np.bool_)): raise ValueError('数值不能是布尔值')
    check(value)
    try:
        a=np.asarray(value)
        if a.dtype.kind not in 'fiu' or a.size>8000000: raise ValueError('无效数值数组')
        with np.errstate(over='ignore',invalid='ignore'): a=a.astype(np.float32)
    except (TypeError,OverflowError) as error: raise ValueError('无效数值数组') from error
    if not np.isfinite(a).all(): raise ValueError('数组须为有限数值')
    return a


def _rows(rows):
    if not isinstance(rows,list) or len(rows)>MAX_IMAGES: raise ValueError('样本须为不超过3000条的列表')
    seen=set()
    for row in rows:
        if not isinstance(row,dict): raise ValueError('样本格式无效')
        digest=row.get('id')
        if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest): raise ValueError('样本ID无效')
        if digest in seen: raise ValueError('样本ID重复')
        seen.add(digest); _text(row.get('label'),40,'标签')
        _text(row.get('source','unknown'),128,'来源'); _text(row.get('group',digest),128,'分组')
    return rows


def _sample_path(root,row):
    _rows([row]); folder=Path(root).resolve()/'images'; candidate=folder/(row['id']+'.png')
    if candidate.resolve().parent!=folder.resolve(): raise ValueError('样本路径越界')
    return candidate

def roi_box(size, percent):
    if type(percent) is not int or not 40<=percent<=100: raise ValueError('ROI须为40～100的整数百分比')
    w,h=size
    if any(type(v) is not int or not 1<=v<=25000000 for v in (w,h)): raise ValueError('图像尺寸无效')
    if percent==100: return (0,0,w,h)
    side=max(1,round(min(w,h)*percent/100)); x=(w-side)//2; y=(h-side)//2
    return (x,y,x+side,y+side)

def crop_roi(im, percent):
    return im.crop(roi_box(im.size,percent))

def preview_roi(im,percent):
    out=im.copy(); x,y,r,b=roi_box(out.size,percent)
    if percent!=100: ImageDraw.Draw(out).rectangle((x,y,r-1,b-1),outline='#00ff66',width=max(2,min(out.size)//150))
    return out

def augment_image(im, methods, rng):
    im=im.convert('RGB')
    if 'flip' in methods and rng.random()<.5: im=ImageOps.mirror(im)
    if 'rotate' in methods: im=im.rotate(float(rng.uniform(-12,12)),resample=Image.Resampling.BILINEAR,fillcolor=im.getpixel((0,0)))
    if 'zoom' in methods:
        w,h=im.size; scale=float(rng.uniform(.85,1.0)); cw,ch=max(1,round(w*scale)),max(1,round(h*scale)); x=int(rng.integers(0,w-cw+1)); y=int(rng.integers(0,h-ch+1)); im=im.crop((x,y,x+cw,y+ch)).resize((w,h),Image.Resampling.BILINEAR)
    if 'light' in methods:
        im=ImageEnhance.Brightness(im).enhance(float(rng.uniform(.8,1.2)))
        im=ImageEnhance.Contrast(im).enhance(float(rng.uniform(.85,1.15)))
    return im

def validate_reject(threshold,margin):
    if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in (threshold,margin)): raise ValueError('拒识阈值及分差须为0～1')

def decide(labels,scores,threshold=.70,margin=.15):
    validate_reject(threshold,margin)
    labels=_labels(labels); p=_number_array(scores)
    if p.shape!=(len(labels),) or (p<0).any() or (p>1).any() or not np.isclose(p.sum(),1,atol=1e-4): raise ValueError('分类分数无效')
    order=np.argsort(-p,kind='stable'); i,j=order[:2]; gap=float(p[i]-p[j]); score=float(p[i]); label=labels[i]
    reason='背景类别' if label==BACKGROUND_LABEL else '最高分不足' if score<threshold else '前两名分差不足' if gap<margin else ''
    return {'label':label,'score':score,'gap':gap,'accepted':not reason,'reason':reason}


def image_read(path):
    with Path(path).open('rb') as source:
        raw=source.read(32*1024*1024+1)
    if len(raw)>32*1024*1024: raise ValueError('图片文件超过32MiB')
    with Image.open(io.BytesIO(raw)) as im:
        if im.width*im.height > 25_000_000: raise ValueError('图片超过2500万像素')
        return ImageOps.exif_transpose(im).convert('RGB')

def write_json(path, data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    _write_json(path,data)

class Dataset:
    def __init__(self, root):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True); (self.root/'images').mkdir(exist_ok=True)
        self.manifest=self.root/'dataset.json'
        self.rows=[]
        if self.manifest.exists():
            d=read_json(self.manifest)
            if not isinstance(d,dict) or type(d.get('schema')) is not int or d['schema']!=SCHEMA: raise ValueError('数据集版本不兼容')
            self.rows=_rows(d.get('samples'))
    def path(self,r):
        return _sample_path(self.root,r)
    def add(self, im, label, source='import', group=None):
        label=_text(label,40,'类别').strip(); _text(source,128,'来源')
        if group is not None: _text(group,128,'分组')
        if not isinstance(im,Image.Image) or im.width*im.height>25000000: raise ValueError('图像无效或过大')
        im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((640,640))
        digest=hashlib.sha256(str(im.size).encode()+im.tobytes()).hexdigest()
        if any(r['id']==digest for r in self.rows): return False
        if len(self.rows)>=MAX_IMAGES: raise ValueError('样本达到上限3000')
        row={'id':digest,'label':label,'source':source,'group':group or digest}
        path=self.path(row); im.save(path); self.rows.append(row)
        try: self.save()
        except Exception:
            self.rows.pop(); path.unlink(missing_ok=True); raise
        return True
    def save(self): write_json(self.manifest,{'schema':SCHEMA,'samples':_rows(self.rows)})
    def delete(self, index):
        if type(index) is not int or not 0<=index<len(self.rows): raise ValueError('样本索引无效')
        r=self.rows.pop(index)
        try: self.save()
        except Exception: self.rows.insert(index,r); raise
        self.path(r).unlink(missing_ok=True)
    def demo(self, n=30, seed=42):
        if type(n) is not int or not 1<=n<=1000: raise ValueError('每类演示样本须为1～1000整数')
        rng=random.Random(seed); count=0
        for label,shape,color in [('红色圆形','circle',(215,45,55)),('黄色三角形','triangle',(235,190,35)),('蓝色方形','square',(40,100,220))]:
            for i in range(n):
                im=Image.new('RGB',(192,192),tuple(rng.randint(195,250) for _ in range(3))); d=ImageDraw.Draw(im)
                x,y=rng.randint(35,80),rng.randint(35,80); s=rng.randint(55,100); c=tuple(max(0,min(255,v+rng.randint(-24,24))) for v in color)
                if shape=='circle': d.ellipse((x,y,x+s,y+s),fill=c)
                elif shape=='triangle': d.polygon([(x+s//2,y),(x,y+s),(x+s,y+s)],fill=c)
                else: d.rectangle((x,y,x+s,y+s),fill=c)
                count+=self.add(im,label,'synthetic')
        return count

def split_rows(rows, seed=42):
    """Group-disjoint stratified split. One capture session must not cross sets."""
    _rows(rows)
    if type(seed) is not int: raise ValueError('随机种子须为整数')
    labels=sorted({r['label'] for r in rows}); rng=random.Random(seed)
    if len(labels)<2: raise ValueError('至少需要2个类别')
    parts=[[],[],[]]; group_labels={}
    for i,r in enumerate(rows):
        g=r.get('group',r['id']); prior=group_labels.setdefault(g,r['label'])
        if prior!=r['label']: raise ValueError('同一采集批次不能跨类别；换类别前请新建批次')
    for label in labels:
        groups={}
        for i,r in enumerate(rows):
            if r['label']==label: groups.setdefault(r.get('group',r['id']),[]).append(i)
        keys=list(groups); rng.shuffle(keys); n=len(keys)
        if n<3: raise ValueError(f'{label} 至少需要3个独立采集批次/图片，建议10批以上')
        nv=max(1,round(n*.2)); nt=max(1,round(n*.2)); nv=min(nv,n-2); nt=min(nt,n-nv-1)
        for part, ks in zip(parts,[keys[nv+nt:],keys[:nv],keys[nv:nv+nt]]):
            part.extend(i for g in ks for i in groups[g])
    for part in parts: rng.shuffle(part)
    return labels,parts

def lite_feature(im):
    a=np.asarray(im.convert('RGB').resize((64,64)),dtype=np.float32)/255
    # pooled colors, histograms, edge strengths; not deep neural features
    grid=a.reshape(4,16,4,16,3).mean(axis=(1,3)).ravel()
    hist=np.concatenate([np.histogram(a[:,:,k],bins=8,range=(0,1))[0]/4096 for k in range(3)])
    gray=a.mean(2); dx=np.abs(np.diff(gray,axis=1)); dy=np.abs(np.diff(gray,axis=0))
    edge=np.array([dx.mean(),dy.mean(),dx.std(),dy.std()])
    return np.concatenate([grid,hist,edge]).astype(np.float32)

class Extractor:
    def __init__(self, mode, *, test_untrained=False):
        if mode not in MODES: raise ValueError('未知特征模式')
        self.mode=mode
        if mode=='mobile':
            import torch
            from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights
            self.torch=torch; self.device='cuda' if torch.cuda.is_available() else 'cpu'
            weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1
            if not test_untrained:
                cached=Path(torch.hub.get_dir())/'checkpoints'/weights.url.rsplit('/',1)[-1]
                if not cached.is_file(): raise ValueError('预训练权重未缓存；请由教师预先准备可信MobileNetV3 Small官方权重')
            self.transform=weights.transforms(); net=mobilenet_v3_small(weights=None)
            # Loading from a checked local file avoids torchvision's download path.
            if not test_untrained: net.load_state_dict(torch.load(cached,map_location='cpu',weights_only=True))
            self.net=torch.nn.Sequential(net.features,net.avgpool,torch.nn.Flatten()).to(self.device).eval()
            for p in self.net.parameters(): p.requires_grad_(False)
    def many(self, images):
        if not isinstance(images,(list,tuple)) or not 1<=len(images)<=3000 or any(not isinstance(i,Image.Image) or i.width*i.height>25000000 for i in images): raise ValueError('图像列表无效或过大')
        images=[i.convert('RGB') for i in images]
        for i in images: i.thumbnail((640,640))
        if self.mode=='lite': return np.stack([lite_feature(i) for i in images])
        torch=self.torch
        with torch.inference_mode(): return self.net(torch.stack([self.transform(i) for i in images]).to(self.device)).cpu().numpy().astype(np.float32)
    def one(self, im): return self.many([im])[0]

def softmax(z):
    z=z-z.max(1,keepdims=True); a=np.exp(z); return a/a.sum(1,keepdims=True)

def metrics(y,p,labels):
    c=np.zeros((len(labels),len(labels)),dtype=int)
    for a,b in zip(y,p): c[int(a),int(b)]+=1
    per=[]
    for i,label in enumerate(labels):
        tp=int(c[i,i]); prec=tp/max(1,int(c[:,i].sum())); rec=tp/max(1,int(c[i,:].sum())); f=2*prec*rec/(prec+rec) if prec+rec else 0
        per.append({'label':label,'precision':prec,'recall':rec,'f1':f,'support':int(c[i,:].sum())})
    return {'accuracy':float(np.trace(c)/max(1,c.sum())),'confusion':c.tolist(),'per_class':per,'macro_f1':float(np.mean([r['f1'] for r in per]))}

def _npy(member, *, shape=None, text=False):
    """Inspect the NPY header before NumPy can allocate from untrusted shapes."""
    stream=io.BytesIO(member)
    try:
        version=np.lib.format.read_magic(stream)
        if version==(1,0): found,fortran,dtype=np.lib.format.read_array_header_1_0(stream,max_header_size=8192)
        elif version==(2,0): found,fortran,dtype=np.lib.format.read_array_header_2_0(stream,max_header_size=8192)
        else: raise ValueError('不支持的NPY版本')
        if text:
            if found!=() or dtype.kind not in 'US' or dtype.itemsize>MAX_METADATA_BYTES: raise ValueError('模型元数据格式无效')
        elif found!=shape or dtype.kind not in 'fiu': raise ValueError('模型数组形状/类型无效')
        count=math.prod(found)
        if dtype.hasobject or count*dtype.itemsize!=len(member)-stream.tell(): raise ValueError('模型数组长度无效')
        return np.load(io.BytesIO(member),allow_pickle=False,max_header_size=8192)
    except (EOFError,OSError,TypeError,OverflowError) as error:
        raise ValueError('模型数组损坏') from error


class Model:
    def __init__(self,mode,labels,mean,std,w1,b1,w2,b2,*,roi=100,threshold=.70,margin=.15):
        roi_box((100,100),roi); validate_reject(threshold,margin)
        self.roi=roi; self.threshold=threshold; self.margin=margin
        self.mode=mode; self.labels=_labels(labels)
        self.mean,self.std,self.w1,self.b1,self.w2,self.b2=[_number_array(v).copy() for v in (mean,std,w1,b1,w2,b2)]
        self._validate()
    def _validate(self):
        if not isinstance(self.mode,str): raise ValueError('模型模式须为文字')
        dim={'lite':76,'mobile':576}.get(self.mode)
        if dim is None: raise ValueError('未知特征模式')
        _labels(self.labels); roi_box((100,100),self.roi); validate_reject(self.threshold,self.margin)
        values=(self.mean,self.std,self.w1,self.b1,self.w2,self.b2)
        expected=((dim,),(dim,),(dim,64),(64,),(64,len(self.labels)),(len(self.labels),))
        if any(not isinstance(a,np.ndarray) or a.shape!=s or a.dtype.kind not in 'fiu' or not np.isfinite(a).all() for a,s in zip(values,expected)) or (self.std<=0).any(): raise ValueError('模型参数无效')
    def forward(self,x):
        self._validate(); a=_number_array(x)
        if a.ndim not in (1,2) or a.shape[-1]!=len(self.mean) or not a.size: raise ValueError('特征形状无效')
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            a=(np.atleast_2d(a)-self.mean)/self.std
            logits=np.maximum(0,a@self.w1+self.b1)@self.w2+self.b2
            if not np.isfinite(logits).all(): raise ValueError('模型计算超出数值范围')
            result=softmax(logits)
        if not np.isfinite(result).all(): raise ValueError('分类结果非有限数值')
        return result
    def save(self,path):
        self._validate(); path=Path(path); temporary=None
        try:
            with tempfile.NamedTemporaryFile('wb',dir=path.parent,prefix='.'+path.name+'.',suffix='.tmp',delete=False) as f:
                temporary=Path(f.name)
                np.savez_compressed(f,meta=np.array(json.dumps({'schema':MODEL_SCHEMA,'mode':self.mode,'labels':self.labels,'roi':self.roi,'threshold':self.threshold,'margin':self.margin},ensure_ascii=False,allow_nan=False)),mean=self.mean,std=self.std,w1=self.w1,b1=self.b1,w2=self.w2,b2=self.b2)
                f.flush(); os.fsync(f.fileno())
            os.replace(temporary,path)
        finally:
            if temporary is not None: temporary.unlink(missing_ok=True)
    @classmethod
    def load(cls,path):
        with Path(path).open('rb') as source: raw=source.read(MAX_MODEL_BYTES+1)
        if len(raw)>MAX_MODEL_BYTES: raise ValueError('模型文件过大')
        names=('meta','mean','std','w1','b1','w2','b2')
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                entries=z.infolist()
                if len(entries)!=7 or {i.filename for i in entries}!={n+'.npy' for n in names} or sum(i.file_size for i in entries)>MAX_MODEL_BYTES or any(i.flag_bits&1 for i in entries): raise ValueError('模型成员无效或过大')
                metadata=_npy(z.read('meta.npy'),text=True).item()
                if isinstance(metadata,bytes): metadata=metadata.decode('utf-8')
                d=json.loads(metadata,object_pairs_hook=_pairs,parse_constant=_constant)
                if not isinstance(d,dict) or type(d.get('schema')) is not int or d['schema'] not in (1,MODEL_SCHEMA): raise ValueError('模型版本无效')
                mode=d.get('mode')
                if not isinstance(mode,str): raise ValueError('模型模式须为文字')
                dim={'lite':76,'mobile':576}.get(mode); labels=_labels(d.get('labels'))
                if dim is None: raise ValueError('模型模式无效')
                shapes=((dim,),(dim,),(dim,64),(64,),(64,len(labels)),(len(labels),))
                a=[_npy(z.read(name+'.npy'),shape=shape) for name,shape in zip(names[1:],shapes)]
                if d['schema']==MODEL_SCHEMA and not all(k in d for k in ('roi','threshold','margin')): raise ValueError('V1.1模型缺少ROI/拒识配置')
                return cls(mode,labels,*a,roi=d['roi'] if d['schema']==MODEL_SCHEMA else 100,threshold=d['threshold'] if d['schema']==MODEL_SCHEMA else .70,margin=d['margin'] if d['schema']==MODEL_SCHEMA else .15)
        except (zipfile.BadZipFile,KeyError,UnicodeError,json.JSONDecodeError,RecursionError,OSError) as error:
            raise ValueError('无效NPZ模型') from error

def train(root, rows, mode='lite', epochs=30, batch=16, lr=.01, seed=42, augment=False, progress=lambda *a:None, cancelled=lambda:False, *, roi=100, methods=None, copies=1, threshold=.70, margin=.15):
    if type(epochs) is not int or type(batch) is not int or not 1<=epochs<=200 or not 1<=batch<=128 or type(lr) not in (int,float) or not math.isfinite(lr) or not 0<lr<=.1: raise ValueError('训练参数超出范围')
    _rows(rows)
    if type(seed) is not int or type(augment) is not bool or not callable(progress) or not callable(cancelled): raise ValueError('种子、增强或回调无效')
    roi_box((100,100),roi); validate_reject(threshold,margin)
    methods=tuple(methods) if methods is not None else (('flip',) if augment else ())
    if any(m not in AUGMENTS for m in methods) or type(copies) is not int or not 0<=copies<=3: raise ValueError('增强设置无效')
    copies=copies if methods else 0
    labels,parts=split_rows(rows,seed); tr,va,te=parts
    if len([l for l in labels if l!=BACKGROUND_LABEL])<2: raise ValueError('背景/未知之外至少需要2个目标类别')
    if len(labels)>100: raise ValueError('最多100类')
    rng=np.random.default_rng(seed); ex=Extractor(mode); root=Path(root)
    xx=[]; total=len(rows)+copies*len(tr)
    def check():
        if cancelled(): raise InterruptedError('已取消')
    for start in range(0,len(rows),16):
        check(); imgs=[crop_roi(image_read(_sample_path(root,r)),roi) for r in rows[start:start+16]]; xx.extend(ex.many(imgs)); progress('features',min(start+16,len(rows)),total)
    X=np.array(xx,dtype=np.float32); y=np.array([labels.index(r['label']) for r in rows]); xt=X[tr]; yt=y[tr]
    if copies:
        aug=[]; done=len(rows)
        for _ in range(copies):
            for start in range(0,len(tr),16):
                check(); imgs=[augment_image(crop_roi(image_read(_sample_path(root,rows[i])),roi),methods,rng) for i in tr[start:start+16]]; aug.extend(ex.many(imgs)); done+=len(imgs); progress('features',done,total)
        xt=np.concatenate([xt,np.array(aug)]); yt=np.tile(yt,copies+1)
    mean=xt.mean(0); std=np.maximum(xt.std(0),.01); x=(xt-mean)/std; dim=x.shape[1]
    w1=(rng.standard_normal((dim,64))*math.sqrt(2/dim)).astype(np.float32); b1=np.zeros(64,np.float32); w2=(rng.standard_normal((64,len(labels)))*math.sqrt(2/64)).astype(np.float32); b2=np.zeros(len(labels),np.float32)
    model=Model(mode,labels,mean,std,w1,b1,w2,b2); history=[]; best=None; bestloss=float('inf')
    w1,b1,w2,b2=model.w1,model.b1,model.w2,model.b2
    def score(ids):
        p=model.forward(X[ids]); return float((p.argmax(1)==y[ids]).mean()),float(-np.log(np.clip(p[np.arange(len(ids)),y[ids]],1e-9,1)).mean())
    for ep in range(1,epochs+1):
        check(); order=rng.permutation(len(x))
        for start in range(0,len(x),batch):
            check(); ids=order[start:start+batch]; a=x[ids]; h=np.maximum(0,a@w1+b1); p=softmax(h@w2+b2); p[np.arange(len(ids)),yt[ids]]-=1; p/=len(ids)
            dh=(p@w2.T)*(h>0); w2-=lr*(h.T@p); b2-=lr*p.sum(0); w1-=lr*(a.T@dh); b1-=lr*dh.sum(0)
        ta,tl=score(tr); vaa,vl=score(va)
        if not all(math.isfinite(v) for v in (ta,tl,vaa,vl)): raise ValueError('训练出现非有限数值，请降低学习率')
        rec={'epoch':ep,'train_accuracy':ta,'val_accuracy':vaa,'train_loss':tl,'val_loss':vl}; history.append(rec); progress('epoch',rec,epochs)
        if vl<bestloss: bestloss=vl; best=([z.copy() for z in (w1,b1,w2,b2)],ep)
    check(); params,ep=best; model=Model(mode,labels,mean,std,*params,roi=roi,threshold=threshold,margin=margin); pred=model.forward(X[te]); guess=pred.argmax(1); result=metrics(y[te],guess,labels)
    result.update({'schema':SCHEMA,'mode':mode,'labels':labels,'parameters':{'epochs':epochs,'batch':batch,'lr':lr,'seed':seed,'augment':list(methods),'copies':copies,'roi':roi,'threshold':threshold,'margin':margin},'best_epoch':ep,'split_counts':[len(tr),len(va),len(te)],'splits':{n:[rows[i]['id'] for i in idx] for n,idx in zip(('train','validation','test'),parts)},'sources':sorted({r.get('source','unknown') for r in rows}),'history':history,'errors':[{'id':rows[i]['id'],'actual':labels[y[i]],'predicted':labels[j],'score':float(p[j])} for i,j,p in zip(te,guess,pred) if y[i]!=j]})
    decisions=[decide(labels,p,threshold,margin) for p in pred]
    known=[i for i,a in enumerate(y[te]) if labels[a]!=BACKGROUND_LABEL]; bg=[i for i,a in enumerate(y[te]) if labels[a]==BACKGROUND_LABEL]
    accepted=[i for i in known if decisions[i]['accepted']]; correct=sum(guess[i]==y[te][i] for i in accepted)
    result['rejection']={'threshold':threshold,'margin':margin,'known_total':len(known),'known_accepted':len(accepted),'known_coverage':len(accepted)/len(known) if known else None,'accepted_accuracy':float(correct/len(accepted)) if accepted else None,'background_total':len(bg),'background_rejected':sum(not decisions[i]['accepted'] for i in bg),'rejected_samples':[{'id':rows[te[i]]['id'],'actual':labels[y[te][i]],**d} for i,d in enumerate(decisions) if not d['accepted']]}
    result['training_augmented_count']=len(xt)
    return model,ex,result
