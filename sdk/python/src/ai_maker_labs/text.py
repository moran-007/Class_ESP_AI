# Adapted from the user-provided teaching lab; shared algorithms live in ai_robot.
from .workspace import Workspace
WORKSPACE = Workspace.from_environment('text')
import tkinter as tk
from tkinter import ttk, messagebox
import queue
import threading
from ai_robot.lab_gateway import Gateway, Cooldown
from ai_robot.learning.text import LABELS, TRAIN, TEST, LocalModel, rule, classify_prompt, parse_label, batch_prompt, parse_batch

class App:
    def __init__(self,root):
        self.root=root; root.title('AI小创客 · 实验03 文本语义实验室 V1.1'); root.geometry('1050x780'); root.minsize(850,660)
        self.q=queue.Queue(); self.busy=False; self.cancel=threading.Event(); self.model=LocalModel(); self.buttons=[]; self.limiter=Cooldown(10)
        top=ttk.LabelFrame(root,text='AI 网关设置（仅真实AI调用需要；凭据仅保存在本次运行内存）',padding=8); top.pack(fill='x',padx=12,pady=8)
        self.url=tk.StringVar(value='https://voice.bsnlch.xyz'); self.device=tk.StringVar(); self.token=tk.StringVar()
        for col,(label,var,width,show) in enumerate([('网关地址',self.url,37,''),('设备ID',self.device,18,''),('设备Token',self.token,24,'*')]):
            ttk.Label(top,text=label).grid(row=0,column=col,sticky='w'); ttk.Entry(top,textvariable=var,width=width,show=show).grid(row=1,column=col,sticky='ew',padx=(0,8)); top.columnconfigure(col,weight=1)
        ttk.Label(top,text='本地规则和本地模型无需联网。真实AI按钮会向上述网关提交文字，可能产生费用；提交间隔至少10秒。请勿输入学生隐私。',wraplength=900).grid(row=2,column=0,columnspan=3,sticky='w',pady=(6,0))
        self.tabs=ttk.Notebook(root); self.tabs.pack(fill='both',expand=True,padx=12,pady=5)
        self.class_tab=ttk.Frame(self.tabs,padding=12); self.prompt_tab=ttk.Frame(self.tabs,padding=12); self.eval_tab=ttk.Frame(self.tabs,padding=12); self.data_tab=ttk.Frame(self.tabs,padding=12)
        for tab,title in [(self.class_tab,'01 语义分类'),(self.prompt_tab,'02 提示词对比'),(self.eval_tab,'03 分类评估'),(self.data_tab,'04 本地训练数据')]: self.tabs.add(tab,text=title)
        bottom=ttk.Frame(root,padding=8); bottom.pack(fill='x'); self.status=tk.StringVar(value='就绪 · 本地模型已使用60条示例文本训练'); ttk.Label(bottom,textvariable=self.status,wraplength=850).pack(side='left'); self.stop=ttk.Button(bottom,text='停止本地等待',command=self.cancel.set,state='disabled'); self.stop.pack(side='right')
        self.build_class(); self.build_prompt(); self.build_eval(); self.build_data(); root.after(80,self.poll); root.protocol('WM_DELETE_WINDOW',self.close)
    def text(self,parent,height=4):
        t=tk.Text(parent,height=height,wrap='word',font=('TkDefaultFont',12)); t.pack(fill='x',pady=4); return t
    def get(self,t): return t.get('1.0','end-1c').strip()
    def put(self,t,s): t.configure(state='normal'); t.delete('1.0','end'); t.insert('1.0',s); t.configure(state='disabled')
    def btn(self,parent,label,cmd,remote=False):
        b=ttk.Button(parent,text=label,command=cmd); b.pack(side='left',padx=(0,6));
        if remote: self.buttons.append(b)
        return b
    def build_class(self):
        p=self.class_tab; ttk.Label(p,text='同一句话，比较关键词规则、训练出的本地小模型和云端大模型。',font=('TkDefaultFont',12,'bold')).pack(anchor='w')
        ttk.Label(p,text='输入文字（例如：房间有点暗，能亮一点吗）').pack(anchor='w',pady=(8,0)); self.input=self.text(p,3); self.input.insert('1.0',TEST[0][0]);
        row=ttk.Frame(p); row.pack(fill='x'); self.example=ttk.Combobox(row,values=[x[0] for x in TEST],state='readonly',width=36); self.example.pack(side='left',padx=(0,6)); self.example.bind('<<ComboboxSelected>>',lambda e:(self.input.delete('1.0','end'),self.input.insert('1.0',self.example.get()))); self.btn(row,'本地对比',self.local); self.btn(row,'真实AI分类',self.remote_class,True)
        ttk.Label(p,text='类别：灯光控制 / 动作控制 / 知识问答 / 日常聊天 / 无法判断').pack(anchor='w',pady=4)
        ttk.Label(p,text='补充分类规则（可选，真实AI提示词实验）').pack(anchor='w'); self.extra=self.text(p,2)
        self.local_out=self.text(p,6); self.put(self.local_out,'点击本地对比查看结果与模型分数。'); self.remote_out=self.text(p,4); self.put(self.remote_out,'真实AI输出将在这里显示。不会执行硬件动作。')
    def local(self):
        s=self.get(self.input)
        if not s: return messagebox.showwarning('提示','请输入文字')
        r,h=rule(s); m,w,fs=self.model.predict(s); scores='；'.join(f'{LABELS[k]} {v:.1%}' for k,v in w.items()) or '无已知特征'
        self.put(self.local_out,f'关键词规则：{LABELS[r]} | 命中：'+('、'.join(x[1] for x in h) or '无')+f'\n本地朴素贝叶斯模型：{LABELS[m]}\n模型归一化分数（不是实测准确率）：{scores}\n已知字符特征：'+('、'.join(dict.fromkeys(fs)) or '无'))
    def gateway(self):
        if not getattr(self, "cloud_enabled", None) or not self.cloud_enabled.get():
            raise ValueError("真实AI调用尚未由教师启用；可继续本地实验。")
        return Gateway(self.url.get(),self.device.get().strip(),self.token.get(),limiter=self.limiter)
    def remote_class(self):
        s=self.get(self.input)
        if not s: return messagebox.showwarning('提示','请输入文字')
        prompt=classify_prompt(s,self.get(self.extra));
        def run(g):
            a=g.ask(prompt,self.progress,self.cancel.is_set)
            try: result=LABELS[parse_label(a)]
            except ValueError as e: result=str(e)
            return f'真实AI分类：{result}\n原始回复：{a}'
        self.start(run,lambda v:self.put(self.remote_out,v))
    def build_prompt(self):
        p=self.prompt_tab; ttk.Label(p,text='同一个问题，使用两种提示词。两次真实调用独立提交，不保证服务端没有历史上下文。',wraplength=900).pack(anchor='w'); ttk.Label(p,text='问题').pack(anchor='w'); self.question=self.text(p,2); self.question.insert('1.0','为什么会有白天和黑夜？')
        self.prompt_a=self.text(p,2); self.prompt_a.insert('1.0','你是一名小学科学老师，用简单语言和比喻回答，最多80字。'); self.prompt_b=self.text(p,2); self.prompt_b.insert('1.0','你是一位英语老师，用简单英语回答，并附中文翻译。')
        row=ttk.Frame(p); row.pack(fill='x'); self.btn(row,'发送提示词 A',lambda:self.remote_prompt('A'),True); self.btn(row,'发送提示词 B',lambda:self.remote_prompt('B'),True); self.btn(row,'查看离线示例',self.demo_prompt)
        frame=ttk.Frame(p); frame.pack(fill='both',expand=True,pady=8); frame.columnconfigure(0,weight=1); frame.columnconfigure(1,weight=1); frame.rowconfigure(1,weight=1)
        self.answers={}
        for i,k in enumerate(('A','B')):
            ttk.Label(frame,text='回复 '+k).grid(row=0,column=i,sticky='w'); t=tk.Text(frame,wrap='word',height=10,width=35); t.grid(row=1,column=i,sticky='nsew',padx=4); self.answers[k]=t; self.put(t,'尚未调用')
    def demo_prompt(self):
        self.put(self.answers['A'],'【固定离线示例，不是模型生成】\n地球像一个转动的球，面向太阳的一侧是白天，背向太阳的一侧是黑夜。'); self.put(self.answers['B'],'【固定离线示例，不是模型生成】\nThe Earth spins. We see daylight when our side faces the Sun.\n地球自转。我们所在的一面朝向太阳时就是白天。')
    def remote_prompt(self,k):
        p=self.get(self.prompt_a if k=='A' else self.prompt_b); q=self.get(self.question)
        if not q: return messagebox.showwarning('提示','请输入问题')
        prompt=p+'\n问题：'+q
        self.start(lambda g:g.ask(prompt,self.progress,self.cancel.is_set),lambda v:self.put(self.answers[k],'【真实AI回复】\n'+v))
    def build_eval(self):
        p=self.eval_tab; ttk.Label(p,text='15条独立示例测试语句；本地模型训练数据与测试语句不同。准确率仅针对该小样本。',wraplength=900).pack(anchor='w'); row=ttk.Frame(p); row.pack(fill='x',pady=6); self.btn(row,'运行本地评估',self.evaluate); self.btn(row,'快速AI评估（5题/1次）',lambda:self.remote_eval(False),True); self.btn(row,'完整AI评估（15题/1次）',lambda:self.remote_eval(True),True)
        self.eval_summary=tk.StringVar(value='尚未评估'); ttk.Label(p,textvariable=self.eval_summary,wraplength=900).pack(anchor='w'); self.table=ttk.Treeview(p,columns=('text','truth','rule','local','ai'),show='headings',height=15)
        for k,n,w in [('text','测试语句',300),('truth','人工标签',105),('rule','规则',105),('local','本地模型',105),('ai','真实AI',130)]: self.table.heading(k,text=n); self.table.column(k,width=w,anchor='w')
        self.table.pack(fill='both',expand=True); self.evaluate()
    def evaluate(self,ai=None):
        self.table.delete(*self.table.get_children()); rc=mc=ac=0; ai=ai or {}
        for i,(s,y) in enumerate(TEST):
            r=rule(s)[0]; m=self.model.predict(s)[0]; a=ai.get(i); rc+=r==y; mc+=m==y; ac+=a==y
            self.table.insert('','end',values=(s,LABELS[y],LABELS[r],LABELS[m],LABELS.get(a,a or '未调用')))
        n=len(TEST); self.eval_summary.set(f'规则：{rc}/{n} = {rc/n:.1%}    本地模型：{mc}/{n} = {mc/n:.1%}'+(f'    真实AI：{ac}/{len(ai)} = {ac/len(ai):.1%}（仅本次测试题目）' if ai else '    真实AI：未测试'))
    def remote_eval(self,full=False):
        ids=list(range(len(TEST))) if full else [0,3,6,9,12]
        if not messagebox.askyesno('确认',f'将 {len(ids)} 条语句合并为一次模型请求，可能产生费用。继续？'): return
        def run(g):
            self.progress(f'批量分类：{len(ids)}题，1次模型任务')
            return parse_batch(g.ask(batch_prompt([(i,TEST[i][0]) for i in ids]),self.progress,self.cancel.is_set),ids)
        self.start(run,self.evaluate)
    def build_data(self):
        p=self.data_tab; ttk.Label(p,text='每行一条训练语句。修改样本后重新训练，再观察分类结果。请勿直接复制测试语句到训练集。',wraplength=900).pack(anchor='w'); self.label=tk.StringVar(value='light'); self.training={k:list(v) for k,v in TRAIN.items()}; self.shown='light'
        row=ttk.Frame(p); row.pack(fill='x',pady=5); cb=ttk.Combobox(row,textvariable=self.label,values=list(LABELS),state='readonly'); cb.pack(side='left'); cb.bind('<<ComboboxSelected>>',self.switch_data); self.btn(row,'保存当前类别并重新训练',self.retrain); self.btn(row,'恢复默认样本',self.reset_data)
        self.data_text=self.text(p,14); self.load_data(); ttk.Label(p,text='算法：字符一元/二元特征 + 多项式朴素贝叶斯；训练只在电脑内存中进行，关闭程序后修改不会保留。',wraplength=850).pack(anchor='w')
    def save_data(self): self.training[self.shown]=[x.strip() for x in self.get(self.data_text).splitlines() if x.strip()]
    def load_data(self): self.data_text.delete('1.0','end'); self.data_text.insert('1.0','\n'.join(self.training[self.shown]))
    def switch_data(self,e=None): self.save_data(); self.shown=self.label.get(); self.load_data()
    def retrain(self):
        self.save_data()
        try: self.model=LocalModel(self.training)
        except ValueError as e: return messagebox.showwarning('训练失败',str(e))
        self.evaluate(); self.status.set(f'已重新训练：{sum(map(len,self.training.values()))}条样本')
    def reset_data(self): self.training={k:list(v) for k,v in TRAIN.items()}; self.load_data(); self.retrain()
    def progress(self,s): self.q.put(('progress',s))
    def start(self,work,callback):
        if self.busy:return
        try:
            self.limiter.check(); g=self.gateway()
        except Exception as e:return messagebox.showwarning('配置错误',str(e))
        self.busy=True; self.cancel.clear(); self.status.set('正在请求真实AI网关…'); self.stop.configure(state='normal')
        for b in self.buttons:b.configure(state='disabled')
        def worker():
            try:self.q.put(('done',callback,work(g)))
            except Exception as e:self.q.put(('error',str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def poll(self):
        try:
            while True:
                item=self.q.get_nowait(); kind=item[0]
                if kind=='progress':self.status.set(item[1]);continue
                self.busy=False; self.stop.configure(state='disabled')
                for b in self.buttons:b.configure(state='normal')
                if kind=='done':item[1](item[2]);self.status.set('真实AI调用完成；下一次提交需满足10秒间隔')
                else:self.status.set('调用失败或已停止：'+item[1]);messagebox.showwarning('AI调用',item[1])
        except queue.Empty:pass
        self.root.after(80,self.poll)
    def close(self):self.cancel.set();self.root.destroy()


if __name__ == "__main__":
    from .__main__ import main as launch
    raise SystemExit(launch(['text']))
