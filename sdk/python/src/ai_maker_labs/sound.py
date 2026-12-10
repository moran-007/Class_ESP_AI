# Adapted from the user-provided teaching lab; shared algorithms live in ai_robot.
from .workspace import Workspace
WORKSPACE = Workspace.from_environment('sound')
"""AI 小创客声音实验室，真实麦克风、模拟音频与 WAV 导入。"""
import csv
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import hashlib
import json
import numpy as np
from ai_robot.learning.sound import *

class Lab:
    def __init__(self, root):
        self.root=root; root.title('AI 小创客 | 声音分类实验室 V1.0'); root.geometry('1050x790'); root.minsize(850,650)
        self.samples=[]; self.model=None; self.audio=None; self.source=''; self.busy=False; self.q=queue.Queue(); self.devices={}; self.rng=np.random.default_rng()
        self.status=tk.StringVar(value='先选择麦克风并录音，或加载模拟数据。'); self.label=tk.StringVar(value='clap'); self.device=tk.StringVar(value='系统默认'); self.k=tk.IntVar(value=3)
        self.origin=tk.StringVar(value='当前没有音频'); self.count=tk.StringVar(value='尚无样本'); self.metrics=tk.StringVar(value='尚未训练'); self.pred=tk.StringVar(value='等待预测'); self.detail=tk.StringVar(value='')
        outer=ttk.Frame(root,padding=12); outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='AI 小创客 · 声音分类实验室',font=('TkDefaultFont',20,'bold')).pack(anchor='w')
        ttk.Label(outer,text='录音 → 人工标注 → 提取特征 → KNN训练 → 识别声音 → 控制虚拟机器人').pack(anchor='w',pady=(2,10))
        inputbox=ttk.LabelFrame(outer,text='1  音频输入（每次2秒，录音前请准备好声音）',padding=8); inputbox.pack(fill='x')
        r=ttk.Frame(inputbox); r.pack(fill='x'); self.combo=ttk.Combobox(r,textvariable=self.device,state='readonly',width=44); self.combo.pack(side='left',fill='x',expand=True)
        ttk.Button(r,text='刷新麦克风',command=self.refresh).pack(side='left',padx=4)
        self.rec=ttk.Button(r,text='● 录音2秒',command=self.record); self.rec.pack(side='left',padx=4)
        ttk.Button(r,text='导入 WAV',command=self.open_wav).pack(side='left',padx=4)
        r=ttk.Frame(inputbox); r.pack(fill='x',pady=(6,2)); ttk.Label(r,text='模拟输入：').pack(side='left')
        for l in LABELS: ttk.Button(r,text=NAMES[l],command=lambda l=l:self.set_audio(synth(l,self.rng),'模拟/'+l)).pack(side='left',padx=3)
        ttk.Button(r,text='保存当前 WAV',command=self.export_wav).pack(side='right')
        ttk.Label(inputbox,textvariable=self.origin).pack(anchor='w')
        self.wave=tk.Canvas(inputbox,height=92,bg='#142335',highlightthickness=0); self.wave.pack(fill='x',pady=4); self.wave.bind('<Configure>',lambda e:self.draw_wave())
        self.feature=tk.StringVar(value='录音后显示音频特征'); ttk.Label(inputbox,textvariable=self.feature,wraplength=970).pack(anchor='w')
        notebook=ttk.Notebook(outer); notebook.pack(fill='both',expand=True,pady=8)
        collect=ttk.Frame(notebook,padding=10); train=ttk.Frame(notebook,padding=10); predict=ttk.Frame(notebook,padding=10)
        notebook.add(collect,text='2  数据采集'); notebook.add(train,text='3  训练与评估'); notebook.add(predict,text='4  实时单次预测')
        r=ttk.Frame(collect); r.pack(fill='x'); ttk.Label(r,text='人工标签：').pack(side='left')
        for l in LABELS: ttk.Radiobutton(r,text=NAMES[l],value=l,variable=self.label).pack(side='left',padx=6)
        ttk.Button(r,text='添加当前样本',command=self.add).pack(side='left',padx=8)
        ttk.Label(collect,textvariable=self.count,font=('TkDefaultFont',12,'bold')).pack(anchor='w',pady=5)
        r=ttk.Frame(collect); r.pack(fill='x');
        for title,cmd in [('加载60条模拟样本',self.demo),('导出数据 CSV',self.export_csv),('导入数据 CSV',self.import_csv),('删除选中',self.delete),('清空数据',self.clear)]: ttk.Button(r,text=title,command=cmd).pack(side='left',padx=3)
        self.tree=ttk.Treeview(collect,columns=('id','label','source','rms','peak'),show='headings',height=8)
        for col,title,width in [('id','序号',55),('label','标签',100),('source','来源',240),('rms','对数能量',120),('peak','峰均比',120)]: self.tree.heading(col,text=title); self.tree.column(col,width=width,anchor='center')
        self.tree.pack(fill='both',expand=True,pady=6)
        ttk.Label(collect,text='建议每类至少20条独立录音；真实样本和模拟样本分开训练，勿采集姓名等隐私。').pack(anchor='w')
        r=ttk.Frame(train); r.pack(fill='x'); ttk.Label(r,text='最近邻 K：').pack(side='left'); ttk.Spinbox(r,from_=1,to=15,increment=2,textvariable=self.k,width=5).pack(side='left'); ttk.Button(r,text='训练并评估',command=self.train).pack(side='left',padx=8); ttk.Button(r,text='保存模型',command=self.save_model).pack(side='left'); ttk.Button(r,text='加载模型',command=self.load_model).pack(side='left',padx=5)
        ttk.Label(train,textvariable=self.metrics,font=('TkDefaultFont',13,'bold'),wraplength=950).pack(anchor='w',pady=10)
        self.matrix=ttk.Treeview(train,columns=('actual',*LABELS),show='headings',height=3)
        for l in ('actual',*LABELS): self.matrix.heading(l,text='真实↓ / 预测→' if l=='actual' else NAMES[l]); self.matrix.column(l,width=160,anchor='center')
        self.matrix.pack(fill='x'); ttk.Label(train,text='按类别随机划分约80%训练、20%测试，标准化只使用训练集。测试集准确率不等于真实环境准确率。',wraplength=920).pack(anchor='w',pady=8)
        r=ttk.Frame(predict); r.pack(fill='x'); ttk.Button(r,text='预测当前声音',command=self.predict).pack(side='left'); self.auto=tk.BooleanVar(value=True); ttk.Checkbutton(r,text='录音/导入后自动预测',variable=self.auto).pack(side='left',padx=8)
        r=ttk.Frame(predict); r.pack(fill='both',expand=True,pady=8); self.robot=tk.Canvas(r,width=240,height=210,bg='#e7eef4',highlightthickness=0); self.robot.pack(side='left',fill='y'); self.robot.bind('<Configure>',lambda e:self.draw_robot())
        side=ttk.Frame(r,padding=12); side.pack(side='left',fill='both',expand=True); ttk.Label(side,textvariable=self.pred,font=('TkDefaultFont',18,'bold')).pack(anchor='w'); ttk.Label(side,textvariable=self.detail,justify='left',wraplength=640).pack(anchor='w',pady=8)
        self.last_label=None; self.draw_robot(); ttk.Label(predict,text='灯光：拍手=蓝，敲桌=绿，环境声=黄；仅模拟设备，不执行真实硬件动作。').pack(anchor='w')
        ttk.Label(outer,textvariable=self.status,wraplength=980).pack(anchor='w'); self.refresh(); root.after(100,self.poll)
    def error(self,e): self.status.set(str(e)); messagebox.showerror('操作失败',str(e))
    def refresh(self):
        self.devices={'系统默认':None}
        try:
            import sounddevice as sd
            for i,d in enumerate(sd.query_devices()):
                if d['max_input_channels']>0: self.devices[f'{i}: {d["name"]}']=i
            self.status.set('选择麦克风后即可录音。若无输入设备，可使用模拟或 WAV。')
        except Exception as e: self.status.set('麦克风不可用：'+str(e)+'；模拟及 WAV 模式仍可使用。')
        self.combo['values']=list(self.devices); self.device.set('系统默认')
    def record(self):
        if self.busy:return
        self.busy=True; self.rec.configure(state='disabled'); self.status.set('正在录音2秒……请拍手、敲桌或保持环境声。'); dev=self.devices.get(self.device.get())
        def work():
            try:
                import sounddevice as sd
                info=sd.query_devices(dev,'input'); rate=int(info['default_samplerate'])
                with sd.InputStream(device=dev,samplerate=rate,channels=1,dtype='float32') as stream:
                    x,overflow=stream.read(rate*SECONDS)
                if overflow: raise RuntimeError('录音缓冲区溢出，请重录')
                self.q.put(('audio',normalize_audio(x,rate)))
            except Exception as e: self.q.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start()
    def poll(self):
        try:
            kind,val=self.q.get_nowait(); self.busy=False; self.rec.configure(state='normal')
            if kind=='audio': self.set_audio(val,'麦克风'); self.status.set('录音结束，可标注或预测。')
            else: self.error('录音失败，请检查麦克风权限、设备和驱动：'+val)
        except queue.Empty: pass
        self.root.after(100,self.poll)
    def set_audio(self,x,source):
        self.audio=normalize_audio(x); self.source=source; self.f=extract(self.audio); self.origin.set(f'当前音频：{source} | 2秒 | 16kHz | 峰值 {np.max(np.abs(self.audio)):.3f}'); self.draw_wave()
        self.feature.set(f'对数能量 {self.f[0]:.2f}   峰均比 {self.f[1]:.2f}   过零率 {self.f[2]:.3f}   低频占比 {self.f[5]:.1%}   高频占比 {self.f[8]:.1%}   频谱重心 {self.f[9]*8000:.0f} Hz')
        self.status.set('已准备当前音频。请选择正确标签或进行预测。')
        if self.model and self.auto.get():self.predict()
    def draw_wave(self):
        c=self.wave; c.delete('all'); w=max(c.winfo_width(),2); h=max(c.winfo_height(),2); c.create_line(0,h/2,w,h/2,fill='#50657c')
        if self.audio is not None:
            for i,block in enumerate(np.array_split(self.audio,max(1,min(w,900)))):
                x=i*w/min(w,900); c.create_line(x,h/2-float(block.max())*h*.46,x,h/2-float(block.min())*h*.46,fill='#67e8f9')
        c.create_text(5,5,text='0s',anchor='nw',fill='#cbd5e1'); c.create_text(w-5,5,text='2s',anchor='ne',fill='#cbd5e1')
    def open_wav(self):
        p=filedialog.askopenfilename(initialdir=WORKSPACE.path,filetypes=[('PCM WAV','*.wav')]);
        if p:
            try:self.set_audio(load_wav(p),'WAV/'+Path(p).name)
            except Exception as e:self.error(e)
    def export_wav(self):
        if self.audio is None:return self.error('请先录音')
        p=filedialog.asksaveasfilename(initialdir=WORKSPACE.path,defaultextension='.wav',filetypes=[('WAV','*.wav')]);
        if p:
            try:save_wav(p,self.audio)
            except Exception as e:self.error(e)
    def invalidate(self): self.model=None; self.metrics.set('数据已变化，请重新训练'); self.matrix.delete(*self.matrix.get_children()); self.pred.set('等待重新训练'); self.detail.set(''); self.last_label=None; self.draw_robot()
    def update(self):
        self.tree.delete(*self.tree.get_children())
        for i,s in enumerate(self.samples):self.tree.insert('','end',iid=str(i),values=(i+1,NAMES[s['label']],s['source'],f"{s['f'][0]:.2f}",f"{s['f'][1]:.2f}"))
        self.count.set('   '.join(f'{NAMES[l]} {sum(s["label"]==l for s in self.samples)}条' for l in LABELS)+f'   合计 {len(self.samples)} 条')
        self.invalidate()
    def add(self):
        if self.audio is None:return self.error('请先获取音频')
        digest=hashlib.sha256(self.audio.tobytes()).hexdigest()
        if any(s['id']==digest for s in self.samples):return self.error('这段录音已采集，请录制不同声音，避免重复数据泄漏到测试集。')
        if self.source.startswith('模拟/') and self.samples and not all(s['source'].startswith('模拟/') for s in self.samples) or not self.source.startswith('模拟/') and any(s['source'].startswith('模拟/') for s in self.samples):return self.error('请先清空模拟或真实数据，避免混合训练。可先导出 CSV。')
        self.samples.append(dict(id=digest,label=self.label.get(),source=self.source,f=self.f.tolist())); self.update(); self.status.set('已标注当前样本。原始声音不会自动保存；可手动保存 WAV。')
    def demo(self):
        if self.samples and not messagebox.askyesno('替换数据','加载模拟数据将替换当前数据，继续？'):return
        rng=np.random.default_rng(2026); self.samples=[]
        for l in LABELS:
            for i in range(20):
                x=synth(l,rng); self.samples.append(dict(id=hashlib.sha256(x.tobytes()).hexdigest(),label=l,source='模拟/'+l,f=extract(x).tolist()))
        self.update(); self.status.set('已加载60条合成声音的特征；请用模拟输入测试，真实麦克风需重新采集训练。')
    def clear(self):
        if self.samples and messagebox.askyesno('清空数据','确定清空当前数据？'):self.samples=[]; self.update()
    def delete(self):
        for i in sorted(map(int,self.tree.selection()),reverse=True):del self.samples[i]
        self.update()
    def export_csv(self):
        p=filedialog.asksaveasfilename(initialdir=WORKSPACE.path,defaultextension='.csv',filetypes=[('CSV','*.csv')]);
        if p:
            try:
                with open(p,'w',encoding='utf-8-sig',newline='') as f:
                    w=csv.writer(f); w.writerow(['id','label','source',*FEATURES]); w.writerows([s['id'],s['label'],s['source'],*s['f']] for s in self.samples)
                self.status.set('数据已导出：'+p)
            except Exception as e:self.error(e)
    def import_csv(self):
        p=filedialog.askopenfilename(initialdir=WORKSPACE.path,filetypes=[('CSV','*.csv')]);
        if not p:return
        try:
            with open(p,encoding='utf-8-sig',newline='') as f:
                rows=list(csv.DictReader(f)); samples=[dict(id=r['id'],label=r['label'],source=r['source'],f=[float(r[k]) for k in FEATURES]) for r in rows]
            if len({s['id'] for s in samples})!=len(samples) or any(s['label'] not in LABELS or not np.isfinite(s['f']).all() for s in samples):raise ValueError('CSV包含重复或无效样本')
            if len({s['source'].startswith('模拟/') for s in samples})>1:raise ValueError('请勿混合模拟和真实录音数据')
            if self.samples and not messagebox.askyesno('替换数据','导入将替换现有数据，继续？'):return
            self.samples=samples; self.update(); self.status.set('已导入特征数据。')
        except Exception as e:self.error(e)
    def train(self):
        try:
            model,m,tr,te=train_eval([s['f'] for s in self.samples],[s['label'] for s in self.samples],self.k.get()); self.model=model; self.model_source='模拟' if all(s['source'].startswith('模拟/') for s in self.samples) else '真实/WAV'
            self.metrics.set(f'{self.model_source}数据 | 训练 {tr} 条 | 测试 {te} 条 | K={model.k} | 准确率 {np.trace(m)/te:.1%}'); self.matrix.delete(*self.matrix.get_children());
            for l,row in zip(LABELS,m):self.matrix.insert('','end',values=(NAMES[l],*row.tolist()))
            self.reset_prediction(); self.status.set('训练完成。预测使用训练集模型，未将测试集加入模型。')
        except Exception as e:self.error(e)
    def save_model(self):
        if self.model is None:return self.error('请先训练模型')
        p=filedialog.asksaveasfilename(initialdir=WORKSPACE.path,defaultextension='.json',filetypes=[('JSON','*.json')]);
        if p:
            try:
                self.model.save(p); d=json.loads(Path(p).read_text(encoding='utf-8')); d['source']=self.model_source; Path(p).write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8'); self.status.set('模型已保存')
            except Exception as e:self.error(e)
    def load_model(self):
        p=filedialog.askopenfilename(initialdir=WORKSPACE.path,filetypes=[('JSON','*.json')]);
        if p:
            try:self.model=KNN.load(p); self.model_source=json.loads(Path(p).read_text(encoding='utf-8')).get('source','未知'); self.k.set(self.model.k); self.metrics.set(f'已加载模型 | {self.model_source} | K={self.model.k} | {len(self.model.y)}条训练数据（未重新评估）'); self.matrix.delete(*self.matrix.get_children()); self.reset_prediction(); self.status.set('已加载模型，可直接预测')
            except Exception as e:self.error(e)
    def reset_prediction(self):
        self.last_label=None; self.pred.set('模型已就绪，等待预测'); self.detail.set(''); self.draw_robot()
        if self.audio is not None and self.auto.get(): self.predict()
    def predict(self):
        if self.model is None:return self.error('请先训练或加载模型')
        if self.audio is None:return self.error('请先录音、模拟或导入WAV')
        label,votes,near=self.model.predict(self.f); self.last_label=label; self.pred.set('预测：'+NAMES[label]); warning=''
        if (self.model_source=='模拟') != self.source.startswith('模拟/'):warning='\n注意：训练与输入来源不同，结果仅供参考。'
        if np.max(np.abs(self.audio))<.002:warning+='\n音量过低，检查麦克风或重录。'
        self.detail.set('近邻投票（不是校准概率）：'+ ' / '.join(f'{NAMES[l]} {votes[l]}/{self.model.k}' for l in LABELS)+'\n最近邻（标准化特征距离）：\n'+', '.join(f'{NAMES[l]} {d:.2f}' for l,d in near)+warning); self.draw_robot()
    def draw_robot(self):
        c=self.robot;c.delete('all'); w=max(c.winfo_width(),240); h=max(c.winfo_height(),210); x=w/2; y=h/2; color={'clap':'#3b82f6','knock':'#22c55e','noise':'#eab308'}.get(self.last_label,'#94a3b8')
        c.create_rectangle(x-75,y-83,x+75,y+80,fill='#34465b',outline='');c.create_rectangle(x-62,y-68,x+62,y+20,fill='#102032',outline='');
        for a in [-28,28]:c.create_oval(x+a-9,y-48,x+a+9,y-26,fill='#67e8f9',outline='')
        c.create_arc(x-22,y-22,x+22,y+7,start=200,extent=140,style='arc',outline='#67e8f9',width=3); c.create_oval(x-17,y+32,x+17,y+66,fill=color,outline=''); c.create_text(x,y+91,text='虚拟 RGB 机器人',fill='#334155')


if __name__ == "__main__":
    from .__main__ import main as launch
    raise SystemExit(launch(['sound']))
