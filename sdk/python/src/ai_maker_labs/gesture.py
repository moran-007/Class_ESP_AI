"""AI Maker Lab 05 — local static hand/pose classifier with explicit virtual action."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
import threading,queue,time,uuid,json
from collections import Counter
import numpy as np
from PIL import Image,ImageTk
from ai_robot.learning.gesture import *
from ai_robot.gesture_camera import Landmarker
from .workspace import Workspace

class App:
    def __init__(self,root):
        self.workspace=Workspace.from_environment('gesture'); self.model_paths={}; self.closing=False; self.closed=False
        self.root=root; root.title('AI Maker · 手势与人体识别实验室 V1.0'); root.geometry('1180x790'); root.minsize(980,690)
        self.mode=tk.StringVar(value='hand'); self.source=tk.StringVar(value='synthetic'); self.label=tk.StringVar(value='张开手掌'); self.demo_label=tk.StringVar(value='张开手掌')
        self.camera_id=tk.StringVar(value='0'); self.k=tk.StringVar(value='3'); self.seed=tk.StringVar(value='42'); self.vote=tk.StringVar(value='0.60'); self.distance=tk.StringVar(value='0.45'); self.detect_conf=tk.StringVar(value='0.50')
        self.status=tk.StringVar(value='离线合成关键点演示，不是摄像头AI'); self.result=tk.StringVar(value='尚未预测'); self.batch_text=tk.StringVar(); self.summary=tk.StringVar(); self.robot_text=tk.StringVar(value='虚拟机器人：灯灭 / 90° / 中性')
        self.rows=[]; self.group=uuid.uuid4().hex; self.model=None;self.predictor=None;self.report=None;self.current=None;self.pending=None;self.mapping={}; self.virtual={'light':'off','servo':90,'face':'neutral'}
        self.worker=None;self.stop_event=None;self.q=queue.Queue(maxsize=1); self.running=False; self.generation=0;self.stable=None;self.streak=0;self.photo=None;self.last_params=None
        self.build(); self.refresh(); self.demo_frame();
        for var in (self.vote,self.distance):var.trace_add("write",self.threshold_changed)
        for var in (self.mode,self.source):var.trace_add('write',self.source_changed)
        for var in (self.detect_conf,self.camera_id):var.trace_add('write',self.camera_settings_changed)
        self._tick_after=root.after(50,self.tick); root.protocol('WM_DELETE_WINDOW',self.close)
    def build(self):
        top=ttk.Frame(self.root,padding=8);top.pack(fill='x')
        ttk.Label(top,text='实验05  |  关键点 → 特征 → KNN → 动作',font=('Microsoft YaHei',16,'bold')).pack(side='left')
        ttk.Label(top,textvariable=self.status).pack(side='right')
        bar=ttk.Frame(self.root,padding=(8,0));bar.pack(fill='x')
        for name,value in [('手部 21点','hand'),('人体 33点','pose')]: ttk.Radiobutton(bar,text=name,variable=self.mode,value=value,command=self.change_mode).pack(side='left',padx=4)
        ttk.Label(bar,text='  来源：').pack(side='left')
        for name,value in [('合成演示','synthetic'),('真实 MediaPipe','mediapipe')]: ttk.Radiobutton(bar,text=name,variable=self.source,value=value,command=self.change_mode).pack(side='left')
        ttk.Label(bar,text='摄像头编号').pack(side='left',padx=6);ttk.Entry(bar,textvariable=self.camera_id,width=4).pack(side='left')
        ttk.Button(bar,text='开启摄像头',command=lambda:self.safe(self.start_camera)).pack(side='left',padx=4);ttk.Button(bar,text='关闭',command=self.stop_camera).pack(side='left')
        modelrow=ttk.Frame(self.root,padding=(8,0));modelrow.pack(fill='x')
        ttk.Button(modelrow,text='选择当前模式的可信本地.task模型',command=lambda:self.safe(self.choose_model)).pack(side='left')
        self.asset_text=tk.StringVar(value='真实关键点模型尚未选择；不会自动下载')
        ttk.Label(modelrow,textvariable=self.asset_text).pack(side='left',padx=8)
        body=ttk.Panedwindow(self.root,orient='horizontal');body.pack(fill='both',expand=True,padx=8,pady=8)
        left=ttk.Frame(body); right=ttk.Frame(body);body.add(left,weight=3);body.add(right,weight=2)
        self.canvas=tk.Canvas(left,bg='#172435',width=640,height=480,highlightthickness=0);self.canvas.pack(fill='both',expand=True)
        ttk.Label(left,textvariable=self.result,wraplength=600,font=('Microsoft YaHei',13)).pack(fill='x',pady=5)
        demo=ttk.Frame(left);demo.pack(fill='x');ttk.Label(demo,text='合成姿态：').pack(side='left');self.demo_combo=ttk.Combobox(demo,textvariable=self.demo_label,state='readonly',width=16);self.demo_combo.pack(side='left');self.demo_combo.bind('<<ComboboxSelected>>',lambda _:self.demo_frame());ttk.Button(demo,text='生成90条演示样本',command=lambda:self.safe(self.load_demo)).pack(side='left',padx=4)
        nb=ttk.Notebook(right);nb.pack(fill='both',expand=True);collect=ttk.Frame(nb,padding=8);trainpage=ttk.Frame(nb,padding=8);actions=ttk.Frame(nb,padding=8);nb.add(collect,text='① 采集');nb.add(trainpage,text='② 训练评价');nb.add(actions,text='③ 动作映射')
        ttk.Label(collect,text='自定义类别（每类至少3个独立批次）').pack(anchor='w');ttk.Entry(collect,textvariable=self.label).pack(fill='x',pady=4)
        ttk.Label(collect,textvariable=self.batch_text).pack(anchor='w');ttk.Button(collect,text='新采集批次',command=self.new_batch).pack(fill='x',pady=3);ttk.Button(collect,text='采集当前关键点',command=lambda:self.safe(self.capture)).pack(fill='x',pady=3)
        self.listbox=tk.Listbox(collect,height=9);self.listbox.pack(fill='both',expand=True,pady=5);ttk.Label(collect,textvariable=self.summary,wraplength=400).pack(anchor='w')
        for name,fn in [('删除选中样本',self.delete_sample),('清空数据集',self.clear),('保存数据集 JSON',self.save_ds),('导入数据集 JSON',self.open_ds)]: ttk.Button(collect,text=name,command=lambda f=fn:self.safe(f)).pack(fill='x',pady=2)
        for label,var in [('K 近邻数量',self.k),('随机种子',self.seed),('最低投票比例 0–1',self.vote),('最大近邻距离（RMS）',self.distance),('MediaPipe检测阈值（重开摄像头生效）',self.detect_conf)]:
            row=ttk.Frame(trainpage);row.pack(fill='x',pady=3);ttk.Label(row,text=label,wraplength=230).pack(side='left');ttk.Entry(row,textvariable=var,width=8).pack(side='right')
        ttk.Button(trainpage,text='训练并独立评价',command=lambda:self.safe(self.train_model)).pack(fill='x',pady=4)
        self.eval_text=tk.Text(trainpage,height=15,wrap='word');self.eval_text.pack(fill='both',expand=True)
        for name,fn in [('保存模型 JSON',self.save_m),('加载模型 JSON',self.open_m),('导出评价报告 JSON',self.save_report)]: ttk.Button(trainpage,text=name,command=lambda f=fn:self.safe(f)).pack(fill='x',pady=2)
        ttk.Label(actions,text='仅虚拟机器人；连续3帧一致后可预览，必须确认执行。',wraplength=360).pack(anchor='w')
        self.map_label=tk.StringVar();self.map_action=tk.StringVar(value='不动作'); self.map_combo=ttk.Combobox(actions,textvariable=self.map_label,state='readonly');self.map_combo.pack(fill='x',pady=5);ttk.Combobox(actions,textvariable=self.map_action,values=list(ACTIONS),state='readonly').pack(fill='x')
        ttk.Button(actions,text='保存类别→动作映射',command=lambda:self.safe(self.set_mapping)).pack(fill='x',pady=4);self.map_view=tk.Label(actions,text='',justify='left',anchor='w');self.map_view.pack(fill='x')
        ttk.Button(actions,text='预览当前动作',command=lambda:self.safe(self.preview_action)).pack(fill='x',pady=4);ttk.Button(actions,text='确认执行虚拟动作',command=lambda:self.safe(self.execute)).pack(fill='x',pady=4);ttk.Button(actions,text='停止 / 复位',command=self.reset).pack(fill='x')
        self.robot_canvas=tk.Canvas(actions,height=190,bg='#edf2f7',highlightthickness=0);self.robot_canvas.pack(fill='x',pady=8);ttk.Label(actions,textvariable=self.robot_text,wraplength=350).pack(anchor='w');self.draw_robot()
        ttk.Label(self.root,text='本地处理 · 不上传或保存摄像头图像 · 只保存显式导出的关键点特征 · 禁止未经同意采集他人',padding=5).pack(fill='x')
    def safe(self,fn):
        try: return fn()
        except Exception as e: self.status.set(str(e));messagebox.showerror('操作失败',str(e),parent=self.root)
    def change_mode(self):
        old=getattr(self,'active_mode','hand'); src=getattr(self,'active_source','synthetic')
        if (self.mode.get(),self.source.get())==(old,src):return
        if (self.rows or self.model) and not messagebox.askyesno('切换模式','切换会清空当前内存数据、模型和映射。请先导出。继续？'):self.mode.set(old);self.source.set(src);return
        self.stop_camera();self.rows=[];self.invalidate();self.mapping={};self.current=None;self.new_batch();self.refresh();self.canvas.delete('all');self.result.set('尚未预测')
        if self.source.get()=='synthetic':self.demo_frame()
    def invalidate(self):
        self.model=None;self.predictor=None;self.report=None;self.pending=None;self.stable=None;self.streak=0;self.eval_text.delete('1.0','end');self.result.set('模型待训练')
    def new_batch(self): self.group=uuid.uuid4().hex;self.batch_text.set('当前批次：'+self.group[:8])
    def refresh(self):
        self.active_mode=self.mode.get();self.active_source=self.source.get();
        if hasattr(self,'asset_text'):self.asset_text.set(self.model_paths.get(self.active_mode,'真实关键点模型尚未选择；不会自动下载'))
        labs=demo_labels(self.active_mode); self.demo_combo['values']=labs
        if self.demo_label.get() not in labs:self.demo_label.set(labs[0])
        if not self.rows:self.label.set(labs[0]);self.new_batch()
        self.listbox.delete(0,'end'); counts=Counter(s.label for s in self.rows)
        for s in self.rows:self.listbox.insert('end',f'{s.label} | 批次 {s.group[:6]} | {s.id[:6]}')
        self.summary.set(f'{len(self.rows)}条样本 / {len(counts)}类\n'+'；'.join(f'{l}:{n}条/{len({s.group for s in self.rows if s.label==l})}批' for l,n in sorted(counts.items())))
        labels=self.model.labels if self.model else tuple(sorted(counts));self.map_combo['values']=labels
        if self.map_label.get() not in labels:self.map_label.set(labels[0] if labels else '')
        self.map_view.config(text='\n'.join(f'{a} → {b}' for a,b in self.mapping.items()))
    def demo_frame(self):
        if self.source.get()!='synthetic':return
        p=demo_points(self.mode.get(),self.demo_label.get()); rgb=np.full((480,640,3),32,dtype=np.uint8); f=vector(self.mode.get(),p,640,480)
        self.stable=None;self.streak=0;self.pending=None
        for _ in range(3):self.receive(rgb,p,f,'合成示意关键点')
    def load_demo(self):
        if self.source.get()!='synthetic':raise ValueError('请切换合成演示模式')
        if self.rows and not messagebox.askyesno('覆盖','替换内存数据？'):return
        self.rows=list(demo_dataset(self.mode.get()).samples);self.invalidate();self.new_batch();self.refresh();self.demo_frame()
    def capture(self):
        if self.source.get()!='mediapipe':raise ValueError('合成模式请使用演示样本按钮；真实采集需开启摄像头')
        if not self.current or not self.current[1] or time.monotonic()-self.current[0]>1:raise ValueError('没有新鲜有效关键点')
        if len(self.rows)>=MAX_SAMPLES:raise ValueError('样本达到上限')
        if self.current[2]:raise ValueError('该帧已采集，请变换动作')
        s=sample(self.label.get().strip(),self.group,self.current[1]);candidate=validated_samples(self.mode.get(),self.rows+[s]); self.rows=list(candidate);self.current=(self.current[0],self.current[1],True);self.invalidate();self.refresh()
    def delete_sample(self):
        sel=self.listbox.curselection()
        if sel:del self.rows[sel[0]];self.invalidate();self.refresh()
    def clear(self):
        if messagebox.askyesno('清空','清空内存数据和模型？不会删除导出文件。'):self.rows=[];self.invalidate();self.new_batch();self.refresh()
    def threshold_changed(self,*_):
        self.pending=None;self.stable=None;self.streak=0
        if self.source.get()=="synthetic":self.demo_frame()
        else:self.result.set("阈值已更新，等待新帧")
    def source_changed(self,*_):
        self.current=None;self.pending=None;self.stable=None;self.streak=0
    def camera_settings_changed(self,*_):
        self.pending=None;self.stable=None;self.streak=0
        if self.running:
            self.stop_camera();self.status.set('摄像头配置已变化，请等待释放后重新开启')
    def params(self):
        v=float(self.vote.get());d=float(self.distance.get());
        if not 0<=v<=1 or not 0<=d<=10:raise ValueError('拒识参数超范围')
        return v,d
    def train_model(self):
        v,d=self.params(); self.model,self.report=train(Dataset(self.mode.get(),self.source.get(),tuple(self.rows)),int(self.k.get()),int(self.seed.get()),v,d);self.predictor=Predictor(self.model);self.pending=None;self.stable=None;self.streak=0;self.refresh();self.show_report();self.demo_frame()
    def show_report(self):
        r=self.report;lines=[f"来源 {r['source']} | K={r['k']} | seed={r['seed']}",f"训练/验证/测试 {r['split_counts']} 样本",f"独立批次 {r['group_counts']}"]
        for name,key in [('验证','validation'),('独立测试','test')]:
            e=r[key]; lines += [f"{name}: 准确率 {e['accuracy']:.1%}  接受率 {e['coverage']:.1%}", '真实↓ / 预测→ '+ ' | '.join(e['labels']+['拒识'])]+[l+' : '+ '  '.join(map(str,row)) for l,row in zip(e['labels'],e['matrix'])]+[f"错误/拒识 {len(e['errors'])} 条"]
        self.eval_text.delete('1.0','end');self.eval_text.insert('end','\n'.join(lines))
    def path(self,save=False):
        return (filedialog.asksaveasfilename(initialdir=self.workspace.path,defaultextension='.json',filetypes=[('JSON','*.json')]) if save else filedialog.askopenfilename(initialdir=self.workspace.path,filetypes=[('JSON','*.json')]))
    def save_ds(self):
        p=self.path(True)
        if p:save_dataset(p,Dataset(self.mode.get(),self.source.get(),tuple(self.rows)))
    def open_ds(self):
        p=self.path()
        if not p:return
        ds=load_dataset(p)
        if (ds.mode,ds.source)!=(self.mode.get(),self.source.get()):raise ValueError('请先切换至匹配的关键点模式和来源')
        if self.rows and not messagebox.askyesno('导入','覆盖当前内存数据？'):return
        self.rows=list(ds.samples);self.invalidate();self.new_batch();self.refresh()
    def save_m(self):
        if not self.model:raise ValueError('先训练模型')
        p=self.path(True)
        if p:save_model(p,self.model)
    def open_m(self):
        p=self.path()
        if not p:return
        m=load_model(p)
        if (m.mode,m.source)!=(self.mode.get(),self.source.get()):raise ValueError('模型与当前模式/来源不匹配')
        self.invalidate();self.model=m;self.predictor=Predictor(m);self.k.set(str(m.k));self.refresh();self.demo_frame()
    def save_report(self):
        if not self.report:raise ValueError('先训练并评价')
        p=self.path(True)
        if p:dump(p,self.report)
    def start_camera(self):
        if self.source.get()!='mediapipe':raise ValueError('先选择真实 MediaPipe 来源')
        if self.worker and self.worker.is_alive():raise ValueError('上一摄像头任务尚未退出')
        cid=int(self.camera_id.get()); conf=float(self.detect_conf.get());
        if not 0<=cid<=20 or not math.isfinite(conf) or not 0<=conf<=1:raise ValueError('摄像头编号或阈值无效')
        path=self.model_paths.get(self.mode.get())
        if not path:raise ValueError('请先为当前模式选择可信本地.task模型')
        if not messagebox.askyesno('摄像头授权','仅本地处理摄像头图像。请确认在场人员同意，且只拍摄实验对象。开启？'):return
        self.generation+=1;gen=self.generation;self.stop_event=threading.Event();self.running=True;self.current=None;self.status.set('正在打开摄像头和本地模型…')
        self.worker=threading.Thread(target=self.camera_loop,args=(gen,self.stop_event,self.mode.get(),cid,conf,path),daemon=False);self.worker.start()
    def push(self,item):
        try:self.q.put_nowait(item)
        except queue.Full:
            try:self.q.get_nowait()
            except queue.Empty:pass
            self.q.put_nowait(item)
    def camera_loop(self,gen,stop,mode,cid,conf,path):
        cap=det=None
        try:
            import cv2
            if stop.is_set():return
            det=Landmarker(mode,conf,model_path=path,trusted=True)
            if stop.is_set():return
            cap=cv2.VideoCapture(cid)
            if not cap.isOpened():raise RuntimeError('无法打开摄像头，请检查权限/编号/占用')
            cap.set(cv2.CAP_PROP_FRAME_WIDTH,640);cap.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
            while not stop.is_set():
                ok,frame=cap.read()
                if not ok:raise RuntimeError('摄像头读取失败')
                timestamp=time.monotonic();rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB);pts,f,msg=det.detect(rgb)
                self.push((gen,'frame',(rgb,pts,f,msg,timestamp)));stop.wait(.035)
        except Exception as e:self.push((gen,'error',str(e)))
        finally:
            try:
                if cap is not None:cap.release()
            finally:
                if det is not None:det.close()
    def stop_camera(self):
        self.generation+=1;self.running=False
        if self.stop_event:self.stop_event.set()
        self.current=None;self.pending=None;self.stable=None;self.streak=0;self.status.set('摄像头已请求关闭');self.result.set('已停止识别');self.canvas.delete('all');self.photo=None
    def tick(self):
        timer=getattr(self,'_tick_after',None)
        if timer is not None:self.root.after_cancel(timer);self._tick_after=None
        if self.closed:return
        if self.closing:
            if self.worker is None or not self.worker.is_alive():
                self.closed=True;self.root.destroy();return
            self._tick_after=self.root.after(50,self.tick);return
        try:
            while True:
                gen,kind,item=self.q.get_nowait()
                if gen!=self.generation or not self.running:continue
                if kind=='error':self.stop_camera();self.status.set(item)
                else:self.receive(*item)
        except queue.Empty:pass
        if self.running and self.current and time.monotonic()-self.current[0]>1:
            self.current=None;self.pending=None;self.stable=None;self.streak=0;self.result.set('等待有效新帧')
        self._tick_after=self.root.after(50,self.tick)
    def receive(self,rgb,pts,f,msg,timestamp=None):
        if timestamp is not None and (not math.isfinite(timestamp) or time.monotonic()-timestamp>1 or timestamp>time.monotonic()):
            self.current=None;self.pending=None;self.stable=None;self.streak=0;return
        self.current=(timestamp if timestamp is not None else time.monotonic(),f,False);self.status.set(msg+' | '+self.source.get());self.draw(rgb,pts)
        pred=None
        if f is not None and self.predictor:
            try:
                pred=self.predictor.predict(f,*self.params());self.result.set(f"{pred['label'] or '未知/拒识'} | 候选 {pred['candidate']} | 投票 {pred['vote']:.0%} | 距离 {pred['distance']:.3f}")
            except ValueError:self.result.set('拒识参数无效')
        else:self.result.set('未获得有效关键点' if f is None else '关键点就绪，等待训练模型')
        label=pred['label'] if pred else None
        if label and label==self.stable:self.streak+=1
        else:self.stable=label;self.streak=1 if label else 0;self.pending=None
    def draw(self,rgb,pts):
        h,w=rgb.shape[:2]; cw=max(320,self.canvas.winfo_width());ch=max(240,self.canvas.winfo_height());scale=min(cw/w,ch/h);dw,dh=max(1,int(w*scale)),max(1,int(h*scale));ox,oy=(cw-dw)/2,(ch-dh)/2
        self.photo=ImageTk.PhotoImage(Image.fromarray(rgb).resize((dw,dh)));self.canvas.delete('all');self.canvas.create_image(ox,oy,image=self.photo,anchor='nw')
        if pts is not None:
            xy=[(ox+x*dw,oy+y*dh) for x,y in pts]
            for a,b in (HAND_EDGES if self.mode.get()=='hand' else POSE_EDGES):self.canvas.create_line(*xy[a],*xy[b],fill='#38d9bf',width=3)
            for i,(x,y) in enumerate(xy):self.canvas.create_oval(x-3,y-3,x+3,y+3,fill='#ffcf55',outline='');self.canvas.create_text(x+7,y-7,text=str(i),fill='white',font=('Arial',8))
    def set_mapping(self):
        if not self.model or self.map_label.get() not in self.model.labels:raise ValueError('先训练或加载模型，选择类别')
        self.mapping[self.map_label.get()]=self.map_action.get();self.pending=None;self.refresh()
    def preview_action(self):
        if self.source.get()=='mediapipe' and (not self.current or time.monotonic()-self.current[0]>1):raise ValueError('当前帧过期')
        if self.streak<3 or not self.stable:raise ValueError('等待连续3帧稳定识别')
        act=mapped_action(self.stable,self.mapping)
        if not act:raise ValueError('当前类别未映射动作')
        self.pending=(self.stable,act,self.params()); self.status.set('动作预览：'+json.dumps(act,ensure_ascii=False))
    def execute(self):
        if not self.pending or self.streak<3 or self.pending[0]!=self.stable or self.pending[2]!=self.params():raise ValueError('动作预览已失效，请重新预览')
        if self.source.get()=='mediapipe' and (not self.current or time.monotonic()-self.current[0]>1):raise ValueError('当前帧过期')
        pending=self.pending
        if not messagebox.askyesno('确认虚拟执行',json.dumps(pending[1],ensure_ascii=False)):return
        if self.pending!=pending or self.stable!=pending[0] or self.streak<3 or self.params()!=pending[2] or (self.source.get()=='mediapipe' and (not self.current or time.monotonic()-self.current[0]>1)):raise ValueError('识别状态变化，取消执行')
        a=pending[1]; self.virtual[a['action']]=next(v for k,v in a.items() if k!='action');self.pending=None;self.draw_robot();self.status.set('已执行虚拟动作')
    def reset(self):self.pending=None;self.virtual={'light':'off','servo':90,'face':'neutral'};self.draw_robot()
    def draw_robot(self):
        c=self.robot_canvas;c.delete('all');c.create_rectangle(70,10,230,165,fill='#9ca3af',outline='#334155',width=2);c.create_rectangle(85,25,215,108,fill='#172435',outline='');c.create_oval(110,45,124,65,fill='#67e8f9');c.create_oval(176,45,190,65,fill='#67e8f9');c.create_text(150,84,text='◡' if self.virtual['face']=='happy' else '—',fill='#67e8f9',font=('Arial',20));c.create_oval(137,120,163,146,fill={'off':'#475569','red':'#ef4444','green':'#22c55e','blue':'#38bdf8'}[self.virtual['light']]);c.create_text(150,178,text=f"舵机命令角度 {self.virtual['servo']}°");self.robot_text.set(f"虚拟机器人：{self.virtual['light']} / {self.virtual['servo']}° / {self.virtual['face']}")
    def choose_model(self):
        if self.running or (self.worker and self.worker.is_alive()):raise ValueError('请先关闭摄像头并等待任务释放')
        path=filedialog.askopenfilename(initialdir=self.workspace.path,filetypes=[('MediaPipe任务模型','*.task')])
        if not path:return
        if not messagebox.askyesno('模型来源确认','确认此本地.task文件来自教师已核对的可信官方来源，且与当前手部/人体模式匹配？',parent=self.root):return
        self.model_paths[self.mode.get()]=path;self.pending=None;self.stable=None;self.streak=0;self.refresh()
    def hardware_plan(self):
        if self.closing or self.closed or self.model is None or self.predictor is None:
            raise ValueError('先训练或加载当前模型')
        if (self.model.mode,self.model.source)!=(self.mode.get(),self.source.get()):raise ValueError('模型来源或模式已变化')
        if not self.pending or self.streak<3 or self.pending[0]!=self.stable or self.pending[2]!=self.params():
            raise ValueError('先获得连续3帧稳定结果并预览当前动作')
        if self.source.get()=='mediapipe' and (not self.current or time.monotonic()-self.current[0]>1):raise ValueError('当前帧过期')
        action=mapped_action(self.stable,self.mapping)
        if not action or action!=self.pending[1]:raise ValueError('动作映射已变化，请重新预览')
        return {'reply':'手势类别按已预览映射生成候选动作','actions':[dict(action)]}
    def hardware_context(self):
        fresh=self.source.get()!='mediapipe' or bool(self.current and 0<=time.monotonic()-self.current[0]<=1)
        return (self.generation,id(self.model),self.mode.get(),self.source.get(),self.stable,self.streak>=3,
                self.params(),tuple(sorted(self.mapping.items())),repr(self.pending),fresh,self.closing,self.closed)
    def hardware_finished(self):
        self.pending=None
        self.status.set('真实硬件回执请查看协同窗口；虚拟状态未代替实物反馈。')
    def close(self):
        if self.closing or self.closed:return
        self.closing=True;self.stop_camera()
        if self.worker is None or not self.worker.is_alive():
            self.closed=True
            timer=getattr(self,'_tick_after',None)
            if timer is not None:self.root.after_cancel(timer);self._tick_after=None
            self.root.destroy()
        else:self.status.set('正在关闭，等待当前读取/识别完成并释放摄像头…')

if __name__=='__main__':
    from .__main__ import main
    raise SystemExit(main(['gesture']))
