"""AI Maker multimodal lab; GUI is only an orchestrator."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import threading,queue,json,time,warnings
from pathlib import Path
import numpy as np
import cv2
from PIL import ImageTk
from ai_robot import multimodal as core
from ai_robot.learning import image
from ai_robot.learning import sound
from ai_robot.learning import vision
from ai_robot.lab_gateway import Gateway,Cooldown
from .workspace import Workspace

class App:
    def __init__(self,root):
        self.root=root; root.title('AI Maker · 实验08 多模态实验室 V1.0'); root.geometry('1150x800'); root.minsize(950,680)
        self.workspace=Workspace.from_environment('multimodal'); self.cloud_enabled=tk.BooleanVar(value=False)
        self.generation=0; self.confirming=False; self.yolo_weights=None; self.worker=None; self.after_id=None
        self.closing=False; self.capture_owner=None; self.capture_error=None
        self.busy=False; self.closed=False; self.revision=0; self.q=queue.Queue(); self.cancel=threading.Event(); self.limiter=Cooldown(10); self.attempts=0
        self.frame=None; self.audio=None; self.image_source=''; self.audio_source=''; self.visual=None; self.classification=None; self.sound_result=None; self.transcript=''; self.transcript_source=''; self.pending=None
        self.image_model=None; self.extractor=None; self.sound_model=None; self.sound_model_source=''; self.detector=None
        self.status=tk.StringVar(value='准备就绪 · 所有采集与提交均由你主动触发'); self.image_info=tk.StringVar(value='未选择图片'); self.audio_info=tk.StringVar(value='未选择声音'); self.cloud_info=tk.StringVar(value='云端提交 0/10（本次启动）')
        self.cam=tk.StringVar(value='0'); self.mic=tk.StringVar(value=''); self.duration=tk.StringVar(value='2'); self.engine=tk.StringVar(value='HSV规则（非AI）'); self.conf=tk.StringVar(value='0.35')
        self.url=tk.StringVar(value='https://voice.bsnlch.xyz'); self.device=tk.StringVar(); self.token=tk.StringVar(); self.vlm_model=tk.StringVar(value='gemma3:4b'); self.port=tk.StringVar(value='11434')
        self.question=tk.StringVar(value='根据已有证据描述看到和听到的信息，哪些结论还需要验证？')
        self.transcript_var=tk.StringVar(); self.transcript_var.trace_add('write',self.change_transcript)
        ttk.Label(root,text='AI Maker  |  多模态感知与信息融合',font=('Microsoft YaHei',17,'bold')).pack(anchor='w',padx=14,pady=8)
        self.tabs=ttk.Notebook(root); self.tabs.pack(fill='both',expand=True,padx=10,pady=4)
        for name in ('① 图像感知','② 声音感知','③ 融合与问答','④ 服务设置'):
            f=ttk.Frame(self.tabs,padding=8); self.tabs.add(f,text=name)
        self.a,self.b,self.c,self.d=[self.tabs.nametowidget(i) for i in self.tabs.tabs()]
        self.make_image(); self.make_audio(); self.make_fusion(); self.make_settings(); self.question.trace_add('write',lambda *_:self.invalidate())
        for variable in (self.cloud_enabled,self.url,self.device,self.token,self.vlm_model,self.port): variable.trace_add('write',lambda *_:self.invalidate())
        ttk.Label(root,textvariable=self.status,wraplength=1080).pack(anchor='w',padx=12,pady=6)
        root.protocol('WM_DELETE_WINDOW',self.close); self.after_id=root.after(80,self.poll)
    def buttons(self,parent,items):
        f=ttk.Frame(parent); f.pack(fill='x',pady=3)
        for label,fn in items: ttk.Button(f,text=label,command=lambda fn=fn:self.guard(fn)).pack(side='left',padx=3)
        return f
    def textbox(self,parent,height=10):
        f=ttk.Frame(parent); f.pack(fill='both',expand=True,pady=3); t=tk.Text(f,height=height,wrap='word',font=('Consolas',10)); s=ttk.Scrollbar(f,command=t.yview); t.configure(yscrollcommand=s.set); s.pack(side='right',fill='y'); t.pack(side='left',fill='both',expand=True); t.configure(state='disabled'); return t
    def show(self,t,value): t.configure(state='normal'); t.delete('1.0','end'); t.insert('1.0',value); t.configure(state='disabled')
    def guard(self,fn):
        if self.closed or self.closing: return
        if self.busy or self.confirming: self.status.set('已有任务或确认窗口，请完成或取消等待后操作'); return
        try: fn()
        except Exception as e: messagebox.showerror('操作失败',str(e),parent=self.root)
    def run(self,fn,done,label,*,capture=None):
        if self.busy or self.closed or self.closing: raise ValueError('已有任务运行或窗口正在关闭')
        self.busy=True; self.generation+=1; generation=self.generation; revision=self.revision
        self.capture_owner=capture
        if capture: self.capture_error=None
        self.cancel=threading.Event(); cancel=self.cancel; self.status.set(label)
        def work():
            try: self.q.put((generation,revision,cancel,done,fn(cancel) if capture else fn(),None))
            except Exception as e: self.q.put((generation,revision,cancel,done,None,e.with_traceback(None)))
        self.worker=threading.Thread(target=work,daemon=False); self.worker.start()
    def poll(self):
        self.after_id=None
        if self.closed:return
        try:
            while True:
                generation,revision,cancel,done,value,err=self.q.get_nowait()
                if generation!=self.generation: continue
                was_capture=self.capture_owner; self.capture_owner=None; self.busy=False
                capture_failed = bool(was_capture and err is not None and not
                                      (isinstance(err,InterruptedError) and cancel.is_set()))
                if capture_failed: self.capture_error=str(err)
                if self.closing:
                    if capture_failed:
                        warnings.warn('采集退出返回错误；设备释放状态未确认：'+str(err),RuntimeWarning)
                    self.finish_close(); return
                if cancel.is_set() or revision!=self.revision:
                    self.status.set(('采集退出返回错误，设备释放状态需核对：'+str(err) if capture_failed else '采集已停止，设备已释放；结果已丢弃。')
                                    if was_capture else '已丢弃本地结果；已提交的服务任务可能继续')
                elif err: self.status.set('任务失败'); messagebox.showerror('任务失败',str(err),parent=self.root)
                else:
                    try: done(value); self.status.set('任务完成')
                    except Exception as e: messagebox.showerror('结果处理失败',str(e),parent=self.root)
        except queue.Empty: pass
        if self.closing and (self.worker is None or not self.worker.is_alive()):
            self.capture_owner=None; self.busy=False; self.finish_close(); return
        self.after_id=self.root.after(80,self.poll)
    def close(self):
        if self.closed or self.closing: return
        self.closing=True; self.cancel.set()
        if self.capture_owner is not None and self.worker is not None and self.worker.is_alive():
            self.status.set('正在释放采集设备；等待当前读取返回并完成stop/close，随后关闭窗口。')
            return
        self.finish_close()
    def finish_close(self):
        self.closed=True
        if self.after_id is not None:
            self.root.after_cancel(self.after_id); self.after_id=None
        self.root.destroy()
    def stop(self):
        self.cancel.set()
        if self.closed or self.closing: return
        self.invalidate()
        self.status.set('正在停止采集并释放本应用的设备；等待资源退出。' if self.capture_owner else '停止等待已请求；已提交的服务任务可能继续，未返回前不能再次提交。')
    def signature(self):
        return (self.revision,self.question.get(),self.cloud_enabled.get(),self.url.get(),self.device.get(),self.token.get(),self.vlm_model.get(),self.port.get())
    def require_teacher(self):
        if not self.cloud_enabled.get(): raise ValueError('请由教师启用本次真实AI调用；该操作开关不是身份认证')
    def confirm(self,snapshot,title,text):
        if not self.confirm_local(snapshot,title,text): return False
        self.require_teacher(); return True
    def confirm_local(self,snapshot,title,text):
        self.confirming=True
        try: approved=messagebox.askyesno(title,text,parent=self.root)
        finally: self.confirming=False
        if not approved: return False
        if self.closed or self.closing or snapshot!=self.signature(): raise ValueError('确认期间输入、服务设置或教师开关已变化，请重新预览')
        return True
    def make_image(self):
        self.buttons(self.a,[('合成演示图',lambda:self.set_frame(vision.demo_frame(),'合成演示')),('导入图片',self.import_image),('摄像头单帧',self.camera),('清空图像',self.clear_image)])
        f=ttk.Frame(self.a); f.pack(fill='x'); ttk.Label(f,text='摄像头编号').pack(side='left'); ttk.Entry(f,textvariable=self.cam,width=5).pack(side='left'); ttk.Label(f,text='检测模式').pack(side='left',padx=8); ttk.Combobox(f,textvariable=self.engine,values=['HSV规则（非AI）','YOLO11n（预训练AI）'],state='readonly',width=25).pack(side='left'); ttk.Label(f,text='分数阈值').pack(side='left',padx=6); ttk.Entry(f,textvariable=self.conf,width=6).pack(side='left')
        self.buttons(self.a,[('执行目标检测',self.detect),('选择可信YOLO权重',self.choose_yolo),('加载图像实验NPZ模型',self.load_image_model),('执行自训练图像分类',self.classify)])
        ttk.Label(self.a,textvariable=self.image_info).pack(anchor='w'); self.pic=ttk.Label(self.a,anchor='center'); self.pic.pack(pady=5); self.image_text=self.textbox(self.a,7)
    def make_audio(self):
        self.buttons(self.b,[('合成拍手',lambda:self.set_audio(sound.synth('clap',np.random.default_rng(99)),'合成演示')),('合成敲桌',lambda:self.set_audio(sound.synth('knock',np.random.default_rng(99)),'合成演示')),('导入WAV',self.import_audio),('清空声音',self.clear_audio)])
        f=ttk.Frame(self.b); f.pack(fill='x'); ttk.Label(f,text='麦克风编号（留空=默认）').pack(side='left'); ttk.Entry(f,textvariable=self.mic,width=6).pack(side='left'); ttk.Label(f,text='录音秒数（0.2～10）').pack(side='left',padx=6); ttk.Entry(f,textvariable=self.duration,width=6).pack(side='left'); ttk.Button(f,text='录音',command=lambda:self.guard(self.record)).pack(side='left',padx=6)
        self.buttons(self.b,[('查看音频设备',self.list_mics),('训练合成声音模型',self.train_sound),('加载实验06声音模型JSON',self.load_sound),('分类当前声音',self.classify_sound),('授权上传语音转文字',self.asr)])
        ttk.Label(self.b,textvariable=self.audio_info).pack(anchor='w'); self.wave=tk.Canvas(self.b,height=120,bg='#f1f5f9',highlightthickness=0); self.wave.pack(fill='x',pady=4)
        ttk.Label(self.b,text='语音识别文字（可人工修正；修改后标记为人工输入）').pack(anchor='w'); ttk.Entry(self.b,textvariable=self.transcript_var).pack(fill='x'); self.buttons(self.b,[('将文字带入问题',lambda:self.question.set(self.transcript_var.get()))]); self.audio_text=self.textbox(self.b,8)
    def make_fusion(self):
        ttk.Label(self.c,text='问题（可直接输入，或从声音页带入识别文字）').pack(anchor='w'); ttk.Entry(self.c,textvariable=self.question).pack(fill='x',pady=4)
        self.buttons(self.c,[('本地证据汇总',self.local),('预览纯文字问答',lambda:self.ask(False)),('预览融合问答',lambda:self.ask(True)),('确认发送预览',self.send_preview),('本地视觉语言模型',self.vlm)])
        self.buttons(self.c,[('导出证据JSON（不含媒体）',self.export)])
        # Cancel must work even when a worker is busy.
        ttk.Button(self.c,text='停止等待（服务端可能继续）',command=self.stop).pack(anchor='w',pady=2)
        ttk.Label(self.c,text='发送预览 / 本地证据（纯文字网关不接收原始图片）').pack(anchor='w'); self.preview=self.textbox(self.c,8)
        ttk.Label(self.c,text='结果（需要人工核对）').pack(anchor='w'); self.answer=self.textbox(self.c,9)
    def make_settings(self):
        for label,var,secret in [('现有AI网关地址',self.url,False),('设备ID',self.device,False),('设备Token（仅内存）',self.token,True),('本机Ollama视觉模型名',self.vlm_model,False),('本机Ollama端口',self.port,False)]:
            ttk.Label(self.d,text=label).pack(anchor='w',pady=(7,2)); ttk.Entry(self.d,textvariable=var,show='*' if secret else '').pack(fill='x')
        ttk.Label(self.d,textvariable=self.cloud_info).pack(anchor='w',pady=8)
        ttk.Label(self.d,wraplength=900,justify='left',text='教师配置：现有网关只支持文字与语音对话，不支持直接图片输入。语音识别走原语音问答接口，服务端同时生成回答，本实验只取识别文字。每次启动最多10次提交尝试、最短10秒间隔，不自动重试；班级额度由服务端强制。\n网关和本机生成均须教师启用真实AI调用。本地VLM须教师提前安装Ollama和支持图像的本地模型，关闭其云服务能力。仅请求127.0.0.1，不自动下载。三个结果：固定模板／文字证据LLM／真实JPEG本机VLM。灯光映射仅基于当前声音分类：拍手蓝／敲桌绿／环境黄，生成回答不执行动作。').pack(anchor='w')
    def refresh_image(self,annotated=None):
        if self.frame is None:self.pic.configure(image=''); self.photo=None; self.image_info.set('未选择图片'); self.show(self.image_text,''); return
        im=core.rgb(self.frame if annotated is None else annotated); im.thumbnail((680,310)); self.photo=ImageTk.PhotoImage(im); self.pic.configure(image=self.photo); self.image_info.set(f'{self.image_source} · {self.frame.shape[1]}×{self.frame.shape[0]} · 模型：'+(self.image_model.mode if self.image_model else '未加载'))
        self.show(self.image_text,json.dumps({'检测':self.visual,'分类':self.classification},ensure_ascii=False,indent=2))
    def invalidate(self):
        self.revision+=1; self.pending=None; self.show(self.preview,'输入已变化，请重新汇总或发起问答。'); self.show(self.answer,'')
    def set_frame(self,frame,source):
        self.frame=vision.checked_frame(frame).copy(); self.image_source=source; self.visual=None; self.classification=None; self.refresh_image(); self.invalidate()
    def clear_image(self): self.frame=None; self.image_source=''; self.visual=None; self.classification=None; self.refresh_image(); self.invalidate()
    def import_image(self):
        p=filedialog.askopenfilename(filetypes=[('图片','*.png *.jpg *.jpeg *.bmp *.webp')]);
        if p:self.set_frame(vision.read_image(p),'本地导入')
    def camera(self):
        idx=int(self.cam.get());
        if not 0<=idx<=20:raise ValueError('摄像头编号须为0～20')
        snapshot=self.signature()
        if not self.confirm_local(snapshot,'摄像头授权','采集一张当前画面，仅内存处理。请确保在场人员同意，避免拍摄人脸。'):return
        def task(cancel):
            if cancel.is_set(): raise InterruptedError('已取消摄像头采集')
            cap=cv2.VideoCapture(idx)
            try:
                if not cap.isOpened():raise RuntimeError('无法打开摄像头')
                for _ in range(5):
                    if cancel.is_set(): raise InterruptedError('已取消摄像头采集')
                    ok,frame=cap.read()
                    if cancel.is_set(): raise InterruptedError('已取消摄像头采集')
                    if ok:return vision.checked_frame(frame).copy()
                raise RuntimeError('无法读取画面')
            finally:cap.release()
        self.run(task,lambda f:self.set_frame(f,'摄像头快照'),'正在采集一帧…',capture='camera')
    def choose_yolo(self):
        path=filedialog.askopenfilename(filetypes=[('本地可信YOLO权重','*.pt')])
        if not path: return
        if not self.confirm_local(self.signature(),'可信模型确认','仅加载教师核验来源及许可的本地官方模型。确认此文件可信？'): return
        self.yolo_weights=Path(path); self.visual=None; self.invalidate()
    def detect(self):
        if self.frame is None:raise ValueError('请先选择图像')
        mode=self.engine.get(); settings=vision.Settings(conf=float(self.conf.get())); frame=self.frame.copy(); source=self.image_source; weights=self.yolo_weights
        if not mode.startswith('HSV') and weights is None: raise ValueError('请先选择并确认教师核验的本地YOLO权重')
        def task():
            detector=vision.ColorDetector() if mode.startswith('HSV') else vision.YoloDetector(weights,trusted=True)
            return core.visual_result(frame,detector,settings,source)
        def done(r):self.visual,annotated=r; self.refresh_image(annotated); self.invalidate()
        self.run(task,done,'正在检测…')
    def load_image_model(self):
        p=filedialog.askopenfilename(filetypes=[('NPZ模型','*.npz')]);
        if not p:return
        def task():
            m=image.Model.load(p); return m,image.Extractor(m.mode)
        def done(r):self.image_model,self.extractor=r;self.classification=None;self.refresh_image();self.invalidate()
        self.run(task,done,'正在加载图像模型…')
    def classify(self):
        if self.frame is None or self.image_model is None:raise ValueError('请先选择图像并加载实验02模型')
        frame=self.frame.copy(); model=self.image_model; extractor=self.extractor
        self.run(lambda:core.classify_image(frame,model,extractor),self.got_classification,'正在分类…')
    def got_classification(self,r):self.classification=r;self.refresh_image();self.invalidate()
    def change_transcript(self,*_):
        self.transcript=self.transcript_var.get()[:2000]; self.transcript_source='人工输入/修订' if self.transcript else ''
        if hasattr(self,'preview'):self.invalidate()
    def clear_audio(self):self.audio=None; self.audio_source='';self.sound_result=None;self.transcript_var.set('');self.refresh_audio();self.invalidate()
    def set_audio(self,a,source):self.audio=core.resample(a,16000);self.audio_source=source;self.sound_result=None;self.transcript_var.set('');self.refresh_audio();self.invalidate()
    def refresh_audio(self):
        self.wave.delete('all'); self.audio_info.set('未选择声音' if self.audio is None else f'{self.audio_source} · {len(self.audio)/16000:.2f}秒 · 模型：{self.sound_model_source or "未加载"}')
        if self.audio is not None:
            x=self.audio[::max(1,len(self.audio)//600)];w=max(600,self.wave.winfo_width()); pts=[v for i,a in enumerate(x) for v in (i*w/max(1,len(x)-1),60-float(a)*55)];self.wave.create_line(pts,fill='#167d83')
        self.show(self.audio_text,json.dumps(self.sound_result,ensure_ascii=False,indent=2) if self.sound_result else '')
    def import_audio(self):
        p=filedialog.askopenfilename(filetypes=[('PCM WAV','*.wav')]);
        if p:self.set_audio(core.read_audio(p),'本地WAV')
    def list_mics(self):
        import sounddevice as sd
        messagebox.showinfo('设备',str(sd.query_devices())[:4000])
    def record(self):
        seconds=float(self.duration.get()); idx=int(self.mic.get()) if self.mic.get().strip() else None
        if not .2<=seconds<=10:raise ValueError('录音时长须为0.2～10秒')
        if not self.confirm_local(self.signature(),'录音授权','录音只保存在内存；请确认在场人员同意。不自动上传。'):return
        def task(cancel):
            import sounddevice as sd
            if cancel.is_set(): raise InterruptedError('已取消录音')
            rate=int(sd.query_devices(idx,'input')['default_samplerate'])
            if not 8000<=rate<=96000: raise ValueError('麦克风采样率须为8～96kHz')
            total=round(seconds*rate); audio=np.empty((total,1),dtype=np.float32)
            count=0; complete=threading.Event(); failures=[]
            def receive(indata,frames,time_info,status):
                nonlocal count
                if cancel.is_set():
                    complete.set(); raise sd.CallbackStop
                try:
                    if status: raise RuntimeError('录音缓冲状态异常；本次样本未保存，请重录')
                    take=min(len(indata),total-count)
                    audio[count:count+take]=indata[:take]; count+=take
                except Exception as error:
                    failures.append(error); complete.set(); raise sd.CallbackStop
                if count==total:
                    complete.set(); raise sd.CallbackStop
            deadline=time.monotonic()+seconds+3
            # This context owns exactly this stream. Cancelling never invokes
            # sounddevice.stop(), which would affect another application's IO.
            with sd.InputStream(samplerate=rate,channels=1,dtype='float32',device=idx,callback=receive):
                while not complete.wait(.02):
                    if cancel.is_set(): raise InterruptedError('已取消录音')
                    if time.monotonic()>deadline: raise TimeoutError('麦克风未按时提供足够音频，请检查设备')
                if cancel.is_set(): raise InterruptedError('已取消录音')
                if failures: raise failures[0]
            return core.resample(audio,rate)
        self.run(task,lambda a:self.set_audio(a,'电脑麦克风'),'正在录音…',capture='microphone')
    def train_sound(self): self.run(core.demo_sound_model,lambda m:self.got_sound_model(m,'合成训练'),'正在训练合成声音模型…')
    def load_sound(self):
        p=filedialog.askopenfilename(filetypes=[('JSON模型','*.json')]);
        if not p:return
        if Path(p).stat().st_size>8*1024*1024:raise ValueError('声音模型文件过大')
        demo=messagebox.askyesno('模型来源','此模型是否由合成演示音频训练？\n是=合成模型；否=真实录音模型。旧格式不记录来源，请按实际选择。')
        self.got_sound_model(sound.KNN.load(p),'合成训练' if demo else '真实录音训练（用户声明）')
    def got_sound_model(self,m,src):self.sound_model=m;self.sound_model_source=src;self.sound_result=None;self.refresh_audio();self.invalidate()
    def classify_sound(self):
        if self.audio is None or self.sound_model is None:raise ValueError('请先选择声音并加载/训练声音模型')
        self.sound_result=core.sound_result(self.audio,self.sound_model,self.audio_source,self.sound_model_source);self.refresh_audio();self.invalidate()
    def get_evidence(self):
        e=core.evidence(self.visual,self.classification,self.sound_result,self.transcript,self.image_source,self.audio_source); e['transcript_source']=self.transcript_source or None; return e
    def local(self):
        self.pending=None; e=self.get_evidence();self.show(self.preview,json.dumps(e,ensure_ascii=False,indent=2));self.show(self.answer,core.offline_summary(e))
    def gateway(self):
        self.require_teacher()
        if self.attempts>=10:raise RuntimeError('本次启动的10次云端提交尝试已用完，请联系教师')
        self.limiter.check();return Gateway(self.url.get(),self.device.get(),self.token.get(),limiter=self.limiter)
    def reserve(self):self.attempts+=1;self.cloud_info.set(f'云端提交尝试 {self.attempts}/10（本次启动）')
    def asr(self):
        if self.audio is None or self.audio_source=='合成演示':raise ValueError('请先录制或导入真实语音')
        snapshot=self.signature(); g=self.gateway(); data=core.pcm(self.audio.copy())
        if not self.confirm(snapshot,'确认上传','将当前完整录音上传至所配置的AI网关，服务端可能保存录音并产生费用。原接口同时执行问答，本实验仅提取识别文字。确认发送？'):return
        self.reserve();self.run(lambda:g.recognize(data,cancel=self.cancel.is_set),self.got_transcript,'正在等待语音识别…')
    def got_transcript(self,t):
        self.transcript_var.set(t[:2000]);self.transcript_source='网关语音识别（未人工核对）';self.invalidate()
    def ask(self,fused):
        p=core.build_prompt(self.question.get(),self.get_evidence() if fused else None); self.pending=(fused,p); self.show(self.preview,p); self.show(self.answer,'');self.status.set('请核对预览内容，再点击确认发送预览。')
    def send_preview(self):
        if self.pending is None:raise ValueError('请先生成文字问答预览')
        fused,p=self.pending
        if p!=core.build_prompt(self.question.get(),self.get_evidence() if fused else None):raise ValueError('输入已变更，请重新预览')
        snapshot=self.signature(); g=self.gateway()
        if not self.confirm(snapshot,'教师确认','确认发送刚刚预览的完整文字至所配置网关？不上传图片或录音；可能产生费用及服务端日志。'):return
        if self.pending!=(fused,p) or p!=core.build_prompt(self.question.get(),self.get_evidence() if fused else None): raise ValueError('预览已变化，请重新核对')
        self.pending=None;self.reserve();self.run(lambda:g.ask(p,cancel=self.cancel.is_set),lambda r:self.show(self.answer,('【融合证据问答】\n' if fused else '【纯文字问答】\n')+r),'等待大模型…')
    def vlm(self):
        self.pending=None
        if self.frame is None:raise ValueError('请先选择图像')
        self.require_teacher(); snapshot=self.signature()
        payload=core.vlm_payload(self.frame.copy(),self.question.get(),self.vlm_model.get());port=int(self.port.get());self.show(self.preview,payload['messages'][0]['content']+'\n[另附当前图像缩放后的JPEG；仅提交到本机Ollama]');self.show(self.answer,'')
        if not self.confirm(snapshot,'本机视觉模型确认','将当前原始画面缩放后的JPEG与问题发送到本机Ollama。请确认该服务已关闭云能力且使用本地模型。声音不会发送。继续？'):return
        self.run(lambda:core.local_vlm(payload,port),lambda r:self.show(self.answer,'【视觉语言模型回答】\n'+r),'等待本机视觉语言模型…')
    def export(self):
        snapshot=self.signature(); data=self.get_evidence()
        if not self.confirm_local(snapshot,'导出','导出检测结果、分类结果及语音文字（可能含个人信息），不包含原始图像、录音或凭据。确认？'):return
        p=filedialog.asksaveasfilename(initialdir=self.workspace.path,defaultextension='.json',filetypes=[('JSON','*.json')]);
        if p:
            if snapshot!=self.signature(): raise ValueError('导出期间输入已变化，请重新核对')
            image.write_json(p,data)

    def receive_audio_clip(self,clip):
        if self.busy or self.confirming or self.closing or self.closed: raise ValueError('实验正忙或正在关闭，请等待后再接收板端音频')
        self.set_audio(core.from_audio_clip(clip),'真实ESP32麦克风')

    def hardware_context(self):
        return (self.revision,id(self.audio),id(self.sound_model),json.dumps(self.sound_result,sort_keys=True,ensure_ascii=False))

    def hardware_plan(self):
        if self.busy or self.closing or self.closed or self.sound_result is None: raise ValueError('请先完成当前声音分类；融合文字或生成回答不触发硬件')
        colors={'拍手声':'blue','敲桌声':'green','环境声':'yellow'}
        color=colors.get(self.sound_result['label'])
        if color is None: raise ValueError('该声音类别没有已公布的灯光映射')
        return {'reply':'按当前声音分类及公布规则设置灯光','actions':[{'action':'light','color':color}]}

if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
