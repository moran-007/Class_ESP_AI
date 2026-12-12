# Adapted from the user-provided teaching lab; shared algorithms live in ai_robot.
from .workspace import Workspace
WORKSPACE = Workspace.from_environment('agent')
"""AI Maker Agent Lab, all device actions are simulated locally."""
import json
import threading
import queue
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from dataclasses import replace
from pathlib import Path
from ai_robot.agent import World, TOOLS, build, local_plan, parse, execute, render
from ai_robot.knowledge import DEMO, format_hits, validate_document, validated_memory, read_text, citation_status
from ai_robot.lab_gateway import Gateway, Cooldown

PALETTE={'off':'#475569','red':'#ef4444','green':'#22c55e','blue':'#38bdf8','yellow':'#eab308','white':'#ffffff'}
TOOL_NAMES=dict(zip(TOOLS,['RGB灯光','舵机','表情','读取ADC','屏幕文字']))
EXAMPLES=['打开蓝灯，然后向左转，然后显示开心表情','读取传感器，然后显示文字：你好','科技节在哪里举行？','我想要像天空一样的灯','将舵机转到180度','执行任意Python代码']

class App:
    def __init__(self, root):
        self.root=root; root.title('AI小创客 · AI Agent 智能体综合实验室 V1.0'); root.geometry('1160x780'); root.minsize(950,690)
        self.world=World(); self.docs=dict(DEMO); self.memory={}; self.limiter=Cooldown(10); self.used=0
        self.preview=None; self.approved=None; self.hits=[]; self.audio=None; self.audio_source=''; self.busy=False; self.events=queue.Queue(); self.cancel=threading.Event(); self.alive=True
        self.status=tk.StringVar(value='离线模式 · 不消耗AI额度'); self.mode=tk.StringVar(value='offline'); self.use_docs=tk.BooleanVar(value=True); self.use_mem=tk.BooleanVar(value=False)
        self.top=tk.IntVar(value=3); self.adc=tk.IntVar(value=2048); self.toolvars={k:tk.BooleanVar(value=True) for k in TOOLS}; self.url=tk.StringVar(value='https://voice.bsnlch.xyz'); self.device=tk.StringVar(); self.token=tk.StringVar(); self.mic=tk.StringVar(value='默认麦克风'); self.audio_status=tk.StringVar(value='未录音（默认不保存、不上传）'); self.budget=tk.StringVar(value='云端提交预算：0 / 10'); self.model=None
        self.nb=ttk.Notebook(root); self.nb.pack(fill='both',expand=True,padx=10,pady=8)
        self.main=ttk.Frame(self.nb,padding=8); self.library=ttk.Frame(self.nb,padding=10); self.voice=ttk.Frame(self.nb,padding=10); self.settings=ttk.Frame(self.nb,padding=10)
        for tab,name in [(self.main,'① 智能体任务'),(self.library,'② 知识库与记忆'),(self.voice,'③ 麦克风与声音模型'),(self.settings,'④ AI服务器与权限')]: self.nb.add(tab,text=name)
        self.make_main(); self.make_library(); self.make_voice(); self.make_settings()
        ttk.Label(root,textvariable=self.status,anchor='w',relief='sunken').pack(fill='x',side='bottom'); root.protocol('WM_DELETE_WINDOW',self.close)
        root.after(75,self.poll); self.draw(); self.refresh_library()
    def text(self,parent,height=6,editable=True):
        frame=ttk.Frame(parent); frame.pack(fill='both',expand=True,pady=2); t=tk.Text(frame,height=height,wrap='word',font=('TkDefaultFont',11),undo=editable); y=ttk.Scrollbar(frame,command=t.yview); t.configure(yscrollcommand=y.set); y.pack(side='right',fill='y'); t.pack(side='left',fill='both',expand=True)
        if not editable:t.configure(state='disabled')
        return t
    def write(self,t,value):
        prev=str(t.cget('state')); t.configure(state='normal'); t.delete('1.0','end'); t.insert('1.0',value); t.configure(state=prev)
    def get(self,t): return t.get('1.0','end-1c')
    def log(self,s):
        self.logbox.configure(state='normal'); self.logbox.insert('end',s+'\n'); self.logbox.see('end'); self.logbox.configure(state='disabled')
    def report(self,e): self.status.set(str(e)); messagebox.showwarning('提示',str(e),parent=self.root)
    def idle(self):
        if self.busy: self.report('当前有任务运行，请等待或停止本地等待。'); return False
        return True
    def make_main(self):
        left=ttk.Frame(self.main); right=ttk.Frame(self.main,width=350); left.pack(side='left',fill='both',expand=True,padx=(0,10)); right.pack(side='right',fill='both',expand=False); right.pack_propagate(False)
        ttk.Label(left,text='任务输入（文字或从麦克风页导入识别文字）',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
        example=ttk.Combobox(left,values=EXAMPLES,state='readonly'); example.pack(fill='x'); example.bind('<<ComboboxSelected>>',lambda e:self.write(self.question,example.get()))
        self.question=self.text(left,3); self.write(self.question,EXAMPLES[0])
        row=ttk.Frame(left); row.pack(fill='x'); ttk.Radiobutton(row,text='离线规则/检索',variable=self.mode,value='offline').pack(side='left'); ttk.Radiobutton(row,text='真实AI规划',variable=self.mode,value='cloud').pack(side='left'); ttk.Checkbutton(row,text='知识库',variable=self.use_docs).pack(side='left'); ttk.Checkbutton(row,text='附带记忆',variable=self.use_mem).pack(side='left')
        row=ttk.Frame(left); row.pack(fill='x',pady=4); ttk.Button(row,text='1. 预览检索与提示词',command=self.make_preview).pack(side='left'); ttk.Button(row,text='2. 生成计划',command=self.generate).pack(side='left',padx=4); ttk.Button(row,text='停止等待',command=self.cancel.set).pack(side='right')
        ttk.Label(left,text='检索结果 / 完整待发送提示词（不会自动提交）').pack(anchor='w'); self.promptbox=self.text(left,6,False)
        ttk.Label(left,text='模型/规则计划 JSON（可手动编辑；修改后须重新校验）').pack(anchor='w'); self.planbox=self.text(left,5)
        row=ttk.Frame(left); row.pack(fill='x',pady=4); ttk.Button(row,text='3. 安全校验',command=self.validate).pack(side='left'); ttk.Button(row,text='4. 确认并执行',command=self.run_plan).pack(side='left',padx=5); ttk.Button(row,text='清除计划',command=self.clear_plan).pack(side='right')
        ttk.Label(left,text='工具执行日志 / 反馈（不自动再次调用 AI）').pack(anchor='w'); self.logbox=self.text(left,5,False)
        ttk.Label(right,text='虚拟 ESP32-S3 机器人',font=('TkDefaultFont',13,'bold')).pack(pady=5)
        self.canvas=tk.Canvas(right,width=340,height=300,bg='#e9eef5',highlightthickness=0); self.canvas.pack(fill='x')
        self.state_label=ttk.Label(right,wraplength=330); self.state_label.pack(pady=5)
        ttk.Label(right,text='虚拟传感器 ADC（0～4095）').pack(anchor='w'); tk.Scale(right,from_=0,to=4095,orient='horizontal',variable=self.adc,command=self.change_adc).pack(fill='x')
        ttk.Button(right,text='复位机器人',command=self.reset).pack(fill='x',pady=4); ttk.Label(right,textvariable=self.budget).pack(anchor='w'); ttk.Label(right,text='每个计划最多4个动作；舵机30°～150°；不执行任意代码。\n先预览，再生成、校验与确认执行。',wraplength=330).pack(anchor='w',pady=8)
    def make_library(self):
        ttk.Label(self.library,text='知识资料（本地内存，内置资料为虚构校园示例）',font=('TkDefaultFont',12,'bold')).pack(anchor='w')
        row=ttk.Frame(self.library); row.pack(fill='x'); self.doc_choice=ttk.Combobox(row,state='readonly',width=35); self.doc_choice.pack(side='left'); self.doc_choice.bind('<<ComboboxSelected>>',lambda e:self.select_doc()); self.doc_name=ttk.Entry(row,width=32); self.doc_name.pack(side='left',padx=6); ttk.Button(row,text='保存/新增资料',command=self.save_doc).pack(side='left'); ttk.Button(row,text='删除选中',command=self.delete_doc).pack(side='left'); ttk.Button(row,text='导入TXT/MD',command=self.import_doc).pack(side='left')
        self.doc_body=self.text(self.library,8)
        ttk.Label(self.library,text='记忆（JSON对象；只填非敏感的机器人名称或回答偏好）',font=('TkDefaultFont',12,'bold')).pack(anchor='w'); self.mem_box=self.text(self.library,6); self.write(self.mem_box,'{}')
        row=ttk.Frame(self.library); row.pack(fill='x'); ttk.Button(row,text='应用记忆',command=self.save_mem).pack(side='left'); ttk.Button(row,text='清空记忆',command=self.clear_mem).pack(side='left'); ttk.Button(row,text='恢复示例资料',command=self.restore_docs).pack(side='right')
        ttk.Label(self.library,text='注意：修改后需点击保存/应用；资料、记忆只有在任务页启用并预览、确认后才会发送。关闭程序后不自动保存。',wraplength=950).pack(anchor='w',pady=8)
    def make_voice(self):
        ttk.Label(self.voice,text='真实电脑麦克风 · 录音与声音识别',font=('TkDefaultFont',13,'bold')).pack(anchor='w'); ttk.Label(self.voice,text='录制前征得在场人员同意。不自动录音、不连续监听、不自动上传；录音仅留在内存。').pack(anchor='w',pady=8)
        row=ttk.Frame(self.voice); row.pack(fill='x'); self.mic_combo=ttk.Combobox(row,textvariable=self.mic,state='readonly',values=['默认麦克风'],width=45); self.mic_combo.pack(side='left'); ttk.Button(row,text='扫描麦克风',command=self.scan).pack(side='left'); ttk.Button(row,text='录制2秒（声音分类）',command=lambda:self.record(2)).pack(side='left',padx=4); ttk.Button(row,text='录制5秒（语音指令）',command=lambda:self.record(5)).pack(side='left')
        ttk.Label(self.voice,textvariable=self.audio_status).pack(anchor='w',pady=8); self.wave=tk.Canvas(self.voice,height=155,bg='#172435',highlightthickness=0); self.wave.pack(fill='x'); self.wave.bind('<Configure>',lambda e:self.draw_wave())
        row=ttk.Frame(self.voice); row.pack(fill='x',pady=8); ttk.Button(row,text='加载实验02声音模型',command=self.load_sound_model).pack(side='left'); ttk.Button(row,text='训练合成演示模型',command=self.demo_model).pack(side='left'); ttk.Button(row,text='本地分类当前声音',command=self.classify).pack(side='left'); ttk.Button(row,text='生成模拟拍手音',command=self.synth).pack(side='left'); ttk.Button(row,text='清除录音',command=self.clear_audio).pack(side='right')
        ttk.Label(self.voice,text='本地声音分类结果（合成模型不能代表真实识别准确率）').pack(anchor='w'); self.sound_result=self.text(self.voice,4,False)
        ttk.Label(self.voice,text='语音转文字：使用原 AI 网关 /dialogue（该接口同时生成回复；本实验仅取 recognized_text）。计入一次云端预算。',wraplength=950).pack(anchor='w',pady=5)
        row=ttk.Frame(self.voice); row.pack(fill='x'); ttk.Button(row,text='确认上传录音并识别文字',command=self.transcribe).pack(side='left'); ttk.Button(row,text='把文字带入任务页',command=self.use_recognized).pack(side='left',padx=8)
        self.recognized=self.text(self.voice,3); ttk.Label(self.voice,text='识别后可以先修改文字，再到任务页预览；云端规划属于第二次独立提交。').pack(anchor='w')
    def make_settings(self):
        ttk.Label(self.settings,text='AI网关配置（仅内存，不保存凭据）',font=('TkDefaultFont',12,'bold')).pack(anchor='w')
        for name,var,show in [('服务器地址',self.url,''),('Device ID',self.device,''),('Token',self.token,'*')]:
            row=ttk.Frame(self.settings); row.pack(fill='x',pady=5); ttk.Label(row,text=name,width=14).pack(side='left'); ttk.Entry(row,textvariable=var,show=show).pack(side='left',fill='x',expand=True)
        ttk.Label(self.settings,textvariable=self.budget).pack(anchor='w',pady=8); ttk.Label(self.settings,text='共享限流：提交间隔至少10秒、任务等待沿用SDK协议、单进程单任务、每次启动最多10次尝试。429按Retry-After冷却，不自动重试。').pack(anchor='w',pady=6)
        ttk.Label(self.settings,text='工具权限（教师演示；不是服务器权限隔离）',font=('TkDefaultFont',12,'bold')).pack(anchor='w',pady=8)
        for k in TOOLS: ttk.Checkbutton(self.settings,text=TOOL_NAMES[k]+' / '+k,variable=self.toolvars[k]).pack(anchor='w',pady=3)
        row=ttk.Frame(self.settings); row.pack(anchor='w',pady=10); ttk.Label(row,text='知识库 Top K：').pack(side='left'); ttk.Spinbox(row,from_=1,to=5,textvariable=self.top,width=5).pack(side='left')
        ttk.Label(self.settings,text='真实服务可能保存对话、录音并产生费用。教师须配置未成年人安全策略、设备权限和班级总额度。',wraplength=900).pack(anchor='w',pady=8)
    def allowed(self): return tuple(k for k in TOOLS if self.toolvars[k].get())
    def signature(self): return (self.get(self.question).strip(),self.mode.get(),self.use_docs.get(),self.use_mem.get(),self.top.get(),self.allowed(),self.world,tuple(self.docs.items()),tuple(self.memory.items()))
    def make_preview(self):
        if not self.idle():return
        try:
            sig=self.signature(); p,h=build(sig[0],self.docs,self.memory if self.use_mem.get() else {},self.world,self.allowed(),self.use_docs.get(),self.top.get()); self.preview=(sig,p); self.hits=h; self.approved=None; self.write(self.planbox,''); self.write(self.promptbox,format_hits(h)+'\n\n--- 提示词 ---\n'+p); self.status.set('预览完成；请核对资料与记忆后生成计划。'); self.log('① 已构建任务上下文。')
        except Exception as e:self.report(e)
    def generate(self):
        if not self.idle():return
        try:
            if self.preview is None or self.preview[0]!=self.signature(): raise ValueError('任务、状态或配置已变化，请重新预览。')
            sig,p=self.preview; self.approved=None; self.write(self.planbox,'')
            if self.mode.get()=='offline': self.write(self.planbox,local_plan(sig[0],self.hits,self.use_docs.get(),self.allowed())); self.log('② 离线规则/检索计划已生成（不是大模型）。'); return
            g=self.cloud_gateway()
            if not messagebox.askyesno('确认发送','将发送预览中的任务、资料、勾选记忆及虚拟状态到AI服务器。确认不含隐私信息？',parent=self.root):return
            self.reserve_budget(); self.worker(lambda:g.ask(p,progress=self.progress,cancel=self.cancel.is_set),lambda a:self.receive_plan(a,sig))
        except Exception as e:self.report(e)
    def receive_plan(self,raw,sig):
        if self.preview is None or sig!=self.signature() or self.preview[0]!=sig: self.log('任务或设置已变化，丢弃旧回复。'); return
        self.write(self.planbox,raw); self.log('② 收到真实AI原始输出；请先安全校验。')
    def validate(self):
        if not self.idle():return
        self.approved=None
        try:
            if self.preview is None or self.preview[0]!=self.signature(): raise ValueError('请先预览当前任务及状态。')
            raw=self.get(self.planbox); p=parse(raw,self.allowed()); self.approved=(raw,self.signature()); self.log('③ 安全校验通过：'+str(len(p['actions']))+'个动作。'); self.log('计划回复（未执行）：'+p['reply']);
            if '[S' in p['reply']:self.log(citation_status(p['reply'],self.hits))
            self.status.set('校验通过；执行前仍需人工确认。')
        except Exception as e:self.log('③ 拒绝：'+str(e)); self.report(e)
    def run_plan(self):
        if not self.idle():return
        try:
            raw=self.get(self.planbox); sig=self.signature()
            if self.approved!=(raw,sig):raise ValueError('计划或状态变化，必须重新预览或校验。')
            p=parse(raw,self.allowed());
            if not messagebox.askyesno('执行确认',f'执行 {len(p["actions"])} 个虚拟动作？\n{raw[:1500]}',parent=self.root):return
            self.world,logs=execute(self.world,raw,self.allowed()); self.approved=None; self.preview=None; self.draw(); self.log('④ '+('\n    '.join(logs) if logs else '没有动作；仅展示计划中的回复。')); self.status.set('本地执行完成，没有额外AI调用。')
        except Exception as e:self.report(e)
    def clear_plan(self):self.preview=None; self.approved=None; self.write(self.planbox,''); self.write(self.promptbox,'')
    def change_adc(self,value):self.world=replace(self.world,adc=int(float(value))); self.draw()
    def reset(self):self.world=World(); self.adc.set(2048); self.clear_plan(); self.draw(); self.log('机器人已复位。')
    def draw(self):
        c=self.canvas;c.delete('all'); r=self.world.robot
        c.create_rectangle(28,20,215,267,fill='#94a3b8',outline='#64748b',width=2); c.create_rectangle(42,35,201,181,fill='#0f172a',outline=''); c.create_oval(70,65,86,94,fill='#67e8f9',outline=''); c.create_oval(157,65,173,94,fill='#67e8f9',outline='')
        if r.expression=='happy':c.create_arc(92,87,151,133,start=180,extent=180,style='arc',outline='#67e8f9',width=4)
        elif r.expression=='sad':c.create_arc(92,110,151,143,start=0,extent=180,style='arc',outline='#67e8f9',width=4)
        elif r.expression=='surprised':c.create_oval(110,102,133,131,outline='#67e8f9',width=4)
        else:c.create_line(105,117,139,117,fill='#67e8f9',width=4)
        c.create_text(122,155,text=self.world.display,width=146,fill='white',font=('TkDefaultFont',10)); c.create_oval(100,208,143,251,fill=PALETTE[r.color],outline='white',width=2)
        import math
        x,y=276,148; c.create_oval(x-32,y-32,x+32,y+32,fill='#334155',outline=''); angle=math.radians(180-r.angle); c.create_line(x,y,x+43*math.cos(angle),y-43*math.sin(angle),fill='#fbbf24',width=6); c.create_text(x,204,text=f'{r.angle}°',fill='#172435',font=('TkDefaultFont',12,'bold')); c.create_text(x,225,text='虚拟舵机',fill='#172435'); self.state_label.configure(text=f'RGB: {r.color}  |  舵机: {r.angle}°  |  表情: {r.expression}\nADC: {self.world.adc}（模拟）')
    def refresh_library(self):
        names=list(self.docs); self.doc_choice.configure(values=names)
        if names:self.doc_choice.set(names[0]); self.select_doc()
        else:self.doc_choice.set(''); self.doc_name.delete(0,'end'); self.write(self.doc_body,'')
    def select_doc(self):
        n=self.doc_choice.get(); self.doc_name.delete(0,'end'); self.doc_name.insert(0,n); self.write(self.doc_body,self.docs.get(n,''))
    def save_doc(self):
        try:
            n,t=validate_document(self.doc_name.get(),self.get(self.doc_body));
            if n not in self.docs and len(self.docs)>=20:raise ValueError('最多20份资料')
            self.docs[n]=t; self.refresh_library(); self.doc_choice.set(n); self.select_doc(); self.status.set('资料已保存到本地内存；请重新预览。')
        except Exception as e:self.report(e)
    def delete_doc(self): self.docs.pop(self.doc_choice.get(),None); self.refresh_library()
    def import_doc(self):
        p=filedialog.askopenfilename(initialdir=WORKSPACE.path,filetypes=[('文本资料','*.txt *.md'),('全部文件','*.*')]);
        if p:
            try:self.doc_name.delete(0,'end'); self.doc_name.insert(0,Path(p).name); self.write(self.doc_body,read_text(p)); self.save_doc()
            except Exception as e:self.report(e)
    def restore_docs(self):self.docs=dict(DEMO); self.refresh_library()
    def save_mem(self):
        try:self.memory=validated_memory(json.loads(self.get(self.mem_box))); self.status.set('记忆已应用；仅在勾选时加入提示词。')
        except Exception as e:self.report(e)
    def clear_mem(self):self.memory={};self.write(self.mem_box,'{}');self.status.set('记忆已清空。')
    def cloud_gateway(self):
        if not getattr(self, "cloud_enabled", None) or not self.cloud_enabled.get():
            raise ValueError("真实AI调用尚未由教师启用；可继续本地实验。")
        if self.used>=10:raise RuntimeError('本次启动的10次云端提交预算已用完。')
        self.limiter.check(); return Gateway(self.url.get(),self.device.get().strip(),self.token.get(),limiter=self.limiter)
    def reserve_budget(self):self.limiter.check(); self.used+=1; self.budget.set(f'云端提交预算：{self.used} / 10（尝试次数）')
    def progress(self,s):self.events.put(('progress',s,None))
    def worker(self,fn,done):
        self.busy=True; self.cancel.clear(); self.status.set('处理中…')
        def job():
            try:self.events.put(('done',fn(),done))
            except Exception as e:self.events.put(('error',str(e),None))
        threading.Thread(target=job,daemon=True).start()
    def poll(self):
        if not self.alive:return
        try:
            while True:
                k,v,cb=self.events.get_nowait()
                if k=='progress':self.status.set(v)
                else:
                    self.busy=False
                    if k=='error':self.report(v)
                    else:
                        self.status.set('处理完成。')
                        try:cb(v)
                        except Exception as e:self.report(e)
        except queue.Empty:pass
        self.root.after(75,self.poll)
    def scan(self):
        try:
            import sounddevice as sd
            values=['默认麦克风']+[f'{i}: {d["name"]}' for i,d in enumerate(sd.query_devices()) if d['max_input_channels']>0]; self.mic_combo.configure(values=values);self.mic.set(values[0]);self.status.set(f'发现 {len(values)-1} 个输入设备。')
        except Exception as e:self.report('请安装音频依赖并检查麦克风权限：'+str(e))
    def record(self,seconds):
        if not self.idle():return
        if not messagebox.askyesno('录音确认',f'确认已征得在场人员同意？录制 {seconds} 秒，暂不上传。'):return
        dev=self.mic.get(); dev=None if dev=='默认麦克风' else int(dev.split(':',1)[0]); self.clear_audio()
        def fn():
            import numpy as np
            import sounddevice as sd
            # Native rate fallback for devices that cannot capture directly at 16 kHz.
            try:sd.check_input_settings(device=dev,channels=1,dtype='float32',samplerate=16000); rate=16000
            except Exception:rate=int(sd.query_devices(dev,'input')['default_samplerate'])
            x=sd.rec(int(rate*seconds),samplerate=rate,channels=1,dtype='float32',device=dev,blocking=True).reshape(-1)
            if self.cancel.is_set():raise RuntimeError('已取消录音结果')
            if rate!=16000:x=np.interp(np.arange(seconds*16000)*rate/16000,np.arange(len(x)),x)
            return np.clip(x,-1,1).astype('float32')
        self.worker(fn,lambda x:self.set_audio(x,'真实麦克风'))
    def set_audio(self,x,source):self.audio=x;self.audio_source=source; self.audio_status.set(f'{source} · {len(x)/16000:.1f}秒 · 仅内存'); self.draw_wave(); self.write(self.sound_result,'');self.write(self.recognized,'')
    def clear_audio(self):
        if not self.idle():return
        self.audio=None;self.audio_source='';self.audio_status.set('未录音');self.draw_wave();self.write(self.sound_result,'');self.write(self.recognized,'')
    def draw_wave(self):
        c=self.wave;c.delete('all');w=max(10,c.winfo_width());h=max(10,c.winfo_height());c.create_line(0,h/2,w,h/2,fill='#64748b')
        if self.audio is not None:
            n=len(self.audio);step=max(1,n//max(1,w//2));
            for i in range(0,n,step):
                chunk=self.audio[i:i+step];x=i*w/n;c.create_line(x,h/2-float(max(chunk))*h*.45,x,h/2-float(min(chunk))*h*.45,fill='#67e8f9')
    def load_sound_model(self):
        if not self.idle():return
        p=filedialog.askopenfilename(initialdir=WORKSPACE.path,filetypes=[('实验02模型','*.json')]);
        if p:
            try:
                from ai_robot.learning.sound import KNN
                if Path(p).stat().st_size>2_000_000:raise ValueError('模型文件过大')
                self.model=KNN.load(p);self.status.set('已加载声音模型：'+Path(p).name)
            except Exception as e:self.report(e)
    def demo_model(self):
        if not self.idle():return
        def fn():
            import numpy as np
            from ai_robot.learning.sound import KNN, synth, extract, LABELS
            rng=np.random.default_rng(42);y=[l for l in LABELS for _ in range(20)];return KNN([extract(synth(l,rng)) for l in y],y)
        def done(m):self.model=m;self.status.set('合成演示模型已训练（60条样本，不代表真实声学效果）。')
        self.worker(fn,done)
    def synth(self):
        if not self.idle():return
        try:
            from ai_robot.learning.sound import synth
            self.set_audio(synth('clap'),'合成拍手音')
        except Exception as e:self.report(e)
    def classify(self):
        if not self.idle():return
        try:
            from ai_robot.learning.sound import extract,NAMES
            if self.model is None or self.audio is None:raise ValueError('先加载/训练声音模型，再录音或生成模拟音。')
            if len(self.audio)!=32000:raise ValueError('声音分类请使用2秒录音。')
            label,votes,_=self.model.predict(extract(self.audio));self.write(self.sound_result,f'预测：{NAMES[label]}\n最近邻投票：{votes}\n仅为分类结果，需人工核对。'); self.status.set('本地声音分类完成，未使用云端。')
        except Exception as e:self.report(e)
    def transcribe(self):
        if not self.idle():return
        try:
            if self.audio is None or self.audio_source not in ('真实麦克风','真实ESP32麦克风'):raise ValueError('请先录制电脑或ESP32的真实麦克风声音。')
            import numpy as np
            g=self.cloud_gateway(); pcm=(np.clip(self.audio,-1,32767/32768)*32768).astype('<i2').tobytes()
            if not messagebox.askyesno('上传确认','原始录音将发送到AI网关，可能被服务端保存并产生费用。确认录音无私人信息且在场人员同意？'):return
            self.reserve_budget(); self.worker(lambda:g.recognize(pcm,progress=self.progress,cancel=self.cancel.is_set),lambda t:self.write(self.recognized,t))
        except Exception as e:self.report(e)
    def use_recognized(self):
        text=self.get(self.recognized).strip()
        if not text:self.report('请输入或识别文字。');return
        self.write(self.question,text); self.clear_plan(); self.nb.select(self.main)
    def close(self): self.alive=False;self.cancel.set();self.root.destroy()


if __name__ == "__main__":
    from .__main__ import main as launch
    raise SystemExit(launch(['agent']))
