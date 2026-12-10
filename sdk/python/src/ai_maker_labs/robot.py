# Adapted from the user-provided teaching lab; shared algorithms live in ai_robot.
from .workspace import Workspace
WORKSPACE = Workspace.from_environment('robot')
import tkinter as tk
from tkinter import ttk, messagebox
import threading, queue, math
from ai_robot.planning import State, prompt, parse_plan, offline, apply, describe, COLORS, FACES
from ai_robot.lab_gateway import Gateway, Cooldown

EXAMPLES=['打开蓝灯','向左转，然后显示开心表情','打开红灯，然后向右转，然后显示惊讶表情','我想要一盏像天空一样的灯','请把头转向左边，露出笑脸','不要开灯','转到180度','运行任意Python代码']
PALETTE={'off':'#334155','red':'#ef4444','green':'#22c55e','blue':'#38bdf8','yellow':'#facc15','white':'#ffffff'}

class App:
    def __init__(self,root):
        self.root=root; root.title('AI小创客 · 实验04 自然语言控制机器人 V1.0'); root.geometry('1080x790'); root.minsize(900,680)
        self.state=State(); self.pending=None; self.busy=False; self.cancel=threading.Event(); self.q=queue.Queue(); self.limiter=Cooldown(interval=10); self.calls=0; self.budget=10
        self.url=tk.StringVar(value='https://voice.bsnlch.xyz'); self.device=tk.StringVar(); self.token=tk.StringVar(); self.command=tk.StringVar(value=EXAMPLES[1]); self.status=tk.StringVar(value='就绪 · 离线规则无需联网'); self.count=tk.StringVar(value='本次启动真实提交：0/10'); self.source=tk.StringVar(value='尚无计划')
        top=ttk.LabelFrame(root,text='真实 AI 网关（可选，设备凭据仅留在内存）',padding=8); top.pack(fill='x',padx=12,pady=8)
        for i,(name,var,show,w) in enumerate([('地址',self.url,'',32),('Device ID',self.device,'',16),('Token',self.token,'*',22)]):
            ttk.Label(top,text=name).grid(row=0,column=i*2,sticky='w',padx=4); ttk.Entry(top,textvariable=var,show=show,width=w).grid(row=0,column=i*2+1,sticky='ew',padx=4);top.columnconfigure(i*2+1,weight=1)
        ttk.Label(top,text='一次指令最多一次提交；间隔至少10秒；每次启动最多10次尝试。失败不自动重发。请勿输入学生隐私。',wraplength=1000).grid(row=1,column=0,columnspan=6,sticky='w',pady=4)
        ttk.Label(top,textvariable=self.count).grid(row=2,column=0,columnspan=6,sticky='w')
        body=ttk.Frame(root,padding=(12,0));body.pack(fill='both',expand=True); body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2);body.rowconfigure(0,weight=1)
        left=ttk.Frame(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,10));right=ttk.Frame(body);right.grid(row=0,column=1,sticky='nsew')
        ttk.Label(left,text='01  输入自然语言',font=('TkDefaultFont',13,'bold')).pack(anchor='w'); ttk.Combobox(left,textvariable=self.command,values=EXAMPLES).pack(fill='x',pady=5)
        row=ttk.Frame(left);row.pack(fill='x');self.local_btn=ttk.Button(row,text='离线规则规划',command=self.local);self.local_btn.pack(side='left');self.remote_btn=ttk.Button(row,text='真实AI规划（1次）',command=self.remote);self.remote_btn.pack(side='left',padx=5); self.stop=ttk.Button(row,text='停止等待',command=self.stop_wait,state='disabled');self.stop.pack(side='left')
        ttk.Label(left,text='02  查看提示词（提交的内容）',font=('TkDefaultFont',12,'bold')).pack(anchor='w',pady=(10,0));self.prompt_box=tk.Text(left,height=5,wrap='word');self.prompt_box.pack(fill='x');self.put(self.prompt_box,prompt(self.command.get()))
        ttk.Label(left,text='03  模型原始输出 / 手工JSON实验',font=('TkDefaultFont',12,'bold')).pack(anchor='w',pady=(8,0));self.raw=tk.Text(left,height=7,wrap='word',undo=True);self.raw.pack(fill='x');self.raw.bind('<<Modified>>',self.raw_changed);self.raw.edit_modified(False)
        row=ttk.Frame(left);row.pack(fill='x',pady=4);self.validate_btn=ttk.Button(row,text='校验当前JSON',command=self.validate_manual);self.validate_btn.pack(side='left');ttk.Label(row,textvariable=self.source).pack(side='left',padx=8)
        ttk.Label(left,text='04  安全校验和执行预览',font=('TkDefaultFont',12,'bold')).pack(anchor='w');self.preview=tk.Text(left,height=5,wrap='word');self.preview.pack(fill='both',expand=True);self.put(self.preview,'先生成或手动输入JSON，再校验。校验通过仍不会自动执行。')
        row=ttk.Frame(left);row.pack(fill='x',pady=6);self.execute_btn=ttk.Button(row,text='确认执行已校验动作',command=self.execute,state='disabled');self.execute_btn.pack(side='left');self.reset_btn=ttk.Button(row,text='复位机器人',command=self.reset);self.reset_btn.pack(side='left',padx=6)
        ttk.Label(right,text='虚拟 ESP32-S3 机器人',font=('TkDefaultFont',13,'bold')).pack(anchor='w');self.canvas=tk.Canvas(right,width=390,height=340,bg='#172435',highlightthickness=0);self.canvas.pack(fill='both',expand=True,pady=5);self.canvas.bind('<Configure>',lambda e:self.draw());self.state_label=ttk.Label(right,text='',wraplength=340);self.state_label.pack(anchor='w')
        ttk.Label(right,text='执行记录（模拟设备状态，不代表物理反馈）').pack(anchor='w',pady=(8,0));self.log=tk.Text(right,height=7,wrap='word');self.log.pack(fill='x');self.put(self.log,'等待执行。')
        ttk.Label(root,textvariable=self.status,wraplength=1000).pack(fill='x',padx=12,pady=8);self.command.trace_add('write',self.command_changed);root.after(80,self.poll);root.protocol('WM_DELETE_WINDOW',self.close);self.draw()
    def put(self,widget,text,readonly=True):
        widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text)
        if readonly: widget.configure(state='disabled')
    def invalidate(self):self.pending=None;self.execute_btn.configure(state='disabled')
    def command_changed(self,*_):
        self.invalidate();self.source.set('指令已修改，需重新规划');self.put(self.raw,'',False);self.raw.edit_modified(False)
        try:self.put(self.prompt_box,prompt(self.command.get()))
        except ValueError as e:self.put(self.prompt_box,str(e))
        self.put(self.preview,'指令已修改，请重新规划。')
    def raw_changed(self,event=None):
        if self.raw.edit_modified():
            self.raw.edit_modified(False);self.invalidate();self.source.set('手工编辑 · 待校验');self.put(self.preview,'JSON 已修改，必须重新校验。')
    def show_plan(self,raw,source):
        self.put(self.raw,raw,False);self.raw.edit_modified(False);self.source.set(source);self.validate(raw)
    def validate(self,raw):
        self.invalidate()
        try:actions=parse_plan(raw)
        except ValueError as e:self.put(self.preview,'拒绝：'+str(e));self.status.set('校验失败，未执行任何动作');return
        if not actions:self.put(self.preview,'合法空计划：未识别到受支持的动作，不执行。');self.status.set('无可执行动作');return
        self.pending=raw;self.put(self.preview,'校验通过，等待确认：\n'+'\n'.join(f'{i+1}. {describe(a)}' for i,a in enumerate(actions)));self.execute_btn.configure(state='normal' if not self.busy else 'disabled');self.status.set('计划通过白名单校验，请核对是否符合原意')
    def validate_manual(self):
        if self.busy:return
        self.source.set('手工JSON校验');self.validate(self.raw.get('1.0','end-1c'))
    def local(self):
        if self.busy:return
        self.show_plan(offline(self.command.get()),'离线精确匹配规则（非AI）')
    def remote(self):
        if not getattr(self, "cloud_enabled", None) or not self.cloud_enabled.get():
            self.status.set("真实AI调用尚未由教师启用；可继续本地实验。")
            return
        if self.busy:return
        if self.calls>=self.budget:self.status.set('本次启动提交预算已用完，请联系教师');return
        try:
            self.limiter.check();p=prompt(self.command.get());g=Gateway(self.url.get(),self.device.get().strip(),self.token.get(),limiter=self.limiter)
        except Exception as e:self.status.set(str(e));return
        if not messagebox.askyesno('确认真实调用','向网关提交当前文字一次，可能产生费用。是否继续？'):return
        self.invalidate();self.put(self.raw,'',False);self.raw.edit_modified(False);self.put(self.preview,'等待真实模型回复，不会自动执行。');self.source.set('真实AI等待中');self.cancel.clear();self.busy=True;self.calls+=1;self.count.set(f'本次启动真实提交尝试：{self.calls}/{self.budget}');self.buttons(False);self.status.set('提交真实AI任务…');original=self.command.get()
        def worker():
            try:self.q.put(('done',g.ask(p,lambda s:self.q.put(('progress',s)),self.cancel.is_set),original))
            except Exception as e:self.q.put(('error',str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def buttons(self,enabled):
        for b in (self.local_btn,self.remote_btn,self.validate_btn,self.reset_btn):b.configure(state='normal' if enabled else 'disabled')
        self.stop.configure(state='disabled' if enabled else 'normal')
    def stop_wait(self):self.cancel.set();self.invalidate();self.status.set('已请求停止本地等待，服务端任务可能仍继续')
    def poll(self):
        try:
            while True:
                item=self.q.get_nowait()
                if item[0]=='progress':self.status.set(item[1]);continue
                self.busy=False;self.buttons(True)
                if self.cancel.is_set():self.status.set('已停止本地等待，忽略返回结果');self.invalidate()
                elif item[0]=='done' and item[2]==self.command.get():self.show_plan(item[1],'真实AI网关回复')
                elif item[0]=='done':self.status.set('输入已变化，已丢弃旧回复');self.invalidate()
                else:self.status.set(item[1]);self.source.set('调用失败');self.invalidate()
        except queue.Empty:pass
        self.root.after(80,self.poll)
    def execute(self):
        if self.busy or self.pending is None:return
        raw=self.raw.get('1.0','end-1c')
        if raw!=self.pending:self.invalidate();self.status.set('JSON已修改，请重新校验');return
        try:actions=parse_plan(raw);new_state=apply(self.state,raw)
        except ValueError as e:self.invalidate();self.status.set(str(e));return
        self.state=new_state;self.draw();self.put(self.log,'执行顺序：\n'+'\n'.join(f'{i+1}. {describe(a)} → 模拟状态已更新' for i,a in enumerate(actions)));self.invalidate();self.status.set('模拟动作已执行；本计划不可重复执行，需重新校验')
    def reset(self):
        self.state=State();self.invalidate();self.draw();self.put(self.log,'机器人已复位。');self.put(self.preview,'已复位；如需执行，请重新校验。');self.status.set('已复位（不清除调用预算或冷却）')
    def draw(self):
        c=self.canvas;c.delete('all');w=max(c.winfo_width(),200);h=max(c.winfo_height(),200);scale=min(w/390,h/340);ox=(w-390*scale)/2;oy=(h-340*scale)/2
        def xy(*a):return [ox+v*scale if i%2==0 else oy+v*scale for i,v in enumerate(a)]
        def rect(*a,**k):c.create_rectangle(*xy(*a),**k)
        def oval(*a,**k):c.create_oval(*xy(*a),**k)
        def line(*a,**k):c.create_line(*xy(*a),**k)
        def label(x,y,t,sz=12,color='#cbd5e1'):c.create_text(*xy(x,y),text=t,fill=color,font=('TkDefaultFont',max(8,int(sz*scale))))
        rect(78,28,312,230,fill='#94a3b8',outline='');rect(96,45,294,167,fill='#0f172a',outline='');oval(135,83,158,112,fill='#67e8f9',outline='');oval(232,83,255,112,fill='#67e8f9',outline='')
        face=self.state.expression
        if face=='happy':c.create_arc(*xy(163,108,227,148),start=200,extent=140,style='arc',outline='#67e8f9',width=4)
        elif face=='sad':c.create_arc(*xy(163,130,227,160),start=20,extent=140,style='arc',outline='#67e8f9',width=4)
        elif face=='surprised':oval(183,123,207,147,outline='#67e8f9',width=3)
        else:line(173,137,217,137,fill='#67e8f9',width=4)
        oval(178,183,212,217,fill=PALETTE[self.state.color],outline='#e2e8f0',width=2);label(195,249,'舵机角度示意');oval(165,275,225,335,fill='#475569',outline='');angle=math.radians(180-self.state.angle);line(195,305,195+55*math.cos(angle),305-55*math.sin(angle),fill='#fbbf24',width=5);label(280,305,f'{self.state.angle}°')
        self.state_label.configure(text=f'RGB：{COLORS[self.state.color]}    舵机：{self.state.angle}°    表情：{FACES[self.state.expression]}')
    def close(self):self.cancel.set();self.root.destroy()


if __name__ == "__main__":
    from .__main__ import main as launch
    raise SystemExit(launch(['robot']))
