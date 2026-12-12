# Adapted from the user-provided teaching lab; shared algorithms live in ai_robot.
from .workspace import Workspace
WORKSPACE = Workspace.from_environment('knowledge')
"""Experiment 05: visible RAG workflow, manual memory, optional real AI."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
import json
from pathlib import Path
import threading
import queue
from ai_robot.knowledge import (DEMO, MAX_DOCS, MAX_MEMORY, retrieve, format_hits,
    validate_document, validate_memory, read_text, load_memory, build_prompt,
    plain_prompt, offline_answer, citation_status)
from ai_robot.lab_gateway import Gateway, Cooldown

QUESTIONS=['科技节在哪里举行？','机器人比赛每组有几分钟展示时间？','图书馆最多可以借几本书？','连接舵机之前应该做什么？','火星上有没有海洋？']

class App:
    def __init__(self, root):
        self.root=root;root.title('AI小创客 · 实验05 知识库与AI记忆 V1.0');root.geometry('1160x820');root.minsize(900,680)
        self.docs=dict(DEMO);self.memory={};self.limiter=Cooldown(10);self.calls=0;self.budget=10;self.busy=False;self.cancel=threading.Event();self.q=queue.Queue();self.prepared=None
        self.url=tk.StringVar(value='https://voice.bsnlch.xyz');self.device=tk.StringVar();self.token=tk.StringVar();self.count=tk.StringVar(value='真实提交尝试 0/10');self.status=tk.StringVar(value='就绪 · 默认离线 · 资料与记忆仅在本机内存')
        self.question=tk.StringVar(value=QUESTIONS[0]);self.k=tk.StringVar(value='3');self.use_memory=tk.BooleanVar(value=False);self.mode=tk.StringVar(value='rag');self.doc_name=tk.StringVar();self.mem_key=tk.StringVar();self.mem_value=tk.StringVar()
        bar=ttk.LabelFrame(root,text='真实 AI 网关（可选 · Token 不保存）',padding=8);bar.pack(fill='x',padx=12,pady=8)
        for i,(name,var,show,width) in enumerate([('地址',self.url,'',32),('Device ID',self.device,'',18),('Token',self.token,'*',20)]):
            ttk.Label(bar,text=name).grid(row=0,column=i*2,padx=3,sticky='w');ttk.Entry(bar,textvariable=var,show=show,width=width).grid(row=0,column=i*2+1,padx=3,sticky='ew');bar.columnconfigure(i*2+1,weight=1)
        ttk.Label(bar,text='单次问答1次提交 · 至少10秒间隔 · 每次启动最多10次尝试 · 失败不自动重发',wraplength=950).grid(row=1,column=0,columnspan=6,sticky='w',pady=(5,0));ttk.Label(bar,textvariable=self.count).grid(row=2,column=0,columnspan=6,sticky='w')
        self.tabs=ttk.Notebook(root);self.tabs.pack(fill='both',expand=True,padx=12,pady=(0,6));self.ask_tab=ttk.Frame(self.tabs,padding=8);self.docs_tab=ttk.Frame(self.tabs,padding=8);self.mem_tab=ttk.Frame(self.tabs,padding=8)
        self.tabs.add(self.ask_tab,text='01 知识检索与问答');self.tabs.add(self.docs_tab,text='02 管理知识库');self.tabs.add(self.mem_tab,text='03 管理AI记忆')
        self.create_ask();self.create_docs();self.create_memory();self.refresh_docs();self.refresh_memory()
        ttk.Label(root,textvariable=self.status,wraplength=1050).pack(fill='x',padx=12,pady=(0,8));root.after(80,self.poll);root.protocol('WM_DELETE_WINDOW',self.close)
        for var in (self.question,self.k,self.use_memory,self.mode):var.trace_add('write',self.invalidate)
    @staticmethod
    def text(parent,height=8):
        return ScrolledText(parent,height=height,wrap='word',font=('TkDefaultFont',11))
    @staticmethod
    def put(widget,text,readonly=True):
        widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text)
        if readonly:widget.configure(state='disabled')
    def create_ask(self):
        tab=self.ask_tab
        ttk.Label(tab,text='输入问题（建议先用内置虚构校园资料）',font=('TkDefaultFont',12,'bold')).pack(anchor='w');ttk.Combobox(tab,textvariable=self.question,values=QUESTIONS).pack(fill='x',pady=5)
        options=ttk.Frame(tab);options.pack(fill='x',pady=3);ttk.Label(options,text='Top K').pack(side='left');ttk.Combobox(options,textvariable=self.k,values=['1','2','3','4','5'],state='readonly',width=4).pack(side='left',padx=4);ttk.Radiobutton(options,text='带知识库 RAG',variable=self.mode,value='rag').pack(side='left',padx=8);ttk.Radiobutton(options,text='无知识库对照',variable=self.mode,value='plain').pack(side='left');ttk.Checkbutton(options,text='允许附带手动记忆（RAG模式）',variable=self.use_memory).pack(side='left',padx=8)
        row=ttk.Frame(tab);row.pack(fill='x',pady=4);self.search_btn=ttk.Button(row,text='离线检索 / 预览提示词',command=self.preview);self.search_btn.pack(side='left');self.send_btn=ttk.Button(row,text='发送预览给真实AI（1次）',command=self.remote,state='disabled');self.send_btn.pack(side='left',padx=5);self.stop=ttk.Button(row,text='停止等待',command=self.stop_wait,state='disabled');self.stop.pack(side='left')
        self.summary=ttk.Label(tab,text='先检索，再查看将发送的完整内容；离线不会联网。',wraplength=1000);self.summary.pack(anchor='w',pady=(4,0))
        body=ttk.Panedwindow(tab,orient='horizontal');body.pack(fill='both',expand=True,pady=5)
        left=ttk.Frame(body);right=ttk.Frame(body);body.add(left,weight=1);body.add(right,weight=1)
        ttk.Label(left,text='检索结果 · 片段 / 匹配词 / 相似度',font=('TkDefaultFont',11,'bold')).pack(anchor='w');self.hits_box=self.text(left,11);self.hits_box.pack(fill='both',expand=True,pady=(3,6));self.put(self.hits_box,'等待检索。')
        ttk.Label(left,text='完整提示词 · 真实发送内容').pack(anchor='w');self.prompt_box=self.text(left,10);self.prompt_box.pack(fill='both',expand=True,pady=3);self.put(self.prompt_box,'等待预览。')
        ttk.Label(right,text='回答 / 原文摘录',font=('TkDefaultFont',11,'bold')).pack(anchor='w');self.answer_box=self.text(right,18);self.answer_box.pack(fill='both',expand=True,pady=3);self.put(self.answer_box,'离线模式只显示真实检索片段，不生成AI回答。')
        self.cite=ttk.Label(right,text='真实 AI 可能产生错误，引用编号也需要核查。',wraplength=480);self.cite.pack(fill='x',pady=5)
    def create_docs(self):
        tab=self.docs_tab;ttk.Label(tab,text='可导入UTF-8 TXT / Markdown，或直接编辑正文。最多20份，每份12000字符。',wraplength=1000).pack(anchor='w',pady=4)
        body=ttk.Frame(tab);body.pack(fill='both',expand=True);body.columnconfigure(1,weight=1);body.rowconfigure(0,weight=1)
        side=ttk.Frame(body);side.grid(row=0,column=0,sticky='ns',padx=(0,10));self.doc_list=tk.Listbox(side,width=30,exportselection=False);self.doc_list.pack(fill='both',expand=True);self.doc_list.bind('<<ListboxSelect>>',self.select_doc)
        for title,fn in [('新建空白资料',self.new_doc),('导入 TXT / MD',self.import_doc),('删除选中资料',self.delete_doc),('恢复示例知识库',self.reset_docs)]:ttk.Button(side,text=title,command=fn).pack(fill='x',pady=3)
        main=ttk.Frame(body);main.grid(row=0,column=1,sticky='nsew');ttk.Label(main,text='资料名称（同名保存会替换）').pack(anchor='w');ttk.Entry(main,textvariable=self.doc_name).pack(fill='x',pady=4);ttk.Label(main,text='正文 · 空行用于分段').pack(anchor='w');self.doc_text=self.text(main,15);self.doc_text.pack(fill='both',expand=True,pady=4);ttk.Button(main,text='保存到当前知识库',command=self.save_doc).pack(anchor='w',pady=4)
        ttk.Label(main,text='资料保存在本次运行内存中。可导出选中资料保留副本。请勿导入个人身份或敏感信息。',wraplength=700).pack(anchor='w');ttk.Button(main,text='导出当前已保存资料',command=self.export_doc).pack(anchor='w',pady=4)
    def create_memory(self):
        tab=self.mem_tab;ttk.Label(tab,text='手动记忆：例如“机器人名称 = 小星”“喜欢的回答方式 = 简短并举例”。不自动记录对话。',wraplength=1000).pack(anchor='w',pady=6)
        form=ttk.Frame(tab);form.pack(fill='x');form.columnconfigure(1,weight=1)
        for i,(name,var) in enumerate([('记忆名称',self.mem_key),('记忆值',self.mem_value)]):ttk.Label(form,text=name).grid(row=i,column=0,sticky='w',padx=4,pady=4);ttk.Entry(form,textvariable=var).grid(row=i,column=1,sticky='ew',padx=4,pady=4)
        ttk.Button(form,text='添加 / 更新记忆',command=self.save_mem).grid(row=0,column=2,rowspan=2,padx=5)
        self.mem_list=ttk.Treeview(tab,columns=('key','value'),show='headings',selectmode='browse');self.mem_list.heading('key',text='名称');self.mem_list.heading('value',text='值');self.mem_list.column('key',width=200,stretch=False);self.mem_list.column('value',width=650);self.mem_list.pack(fill='both',expand=True,pady=8);self.mem_list.bind('<<TreeviewSelect>>',self.select_mem)
        row=ttk.Frame(tab);row.pack(fill='x');
        for name,fn in [('删除选中',self.delete_mem),('清空全部',self.clear_mem),('导出JSON',self.export_mem),('导入JSON（替换）',self.import_mem)]:ttk.Button(row,text=name,command=fn).pack(side='left',padx=(0,6))
        ttk.Label(tab,text='默认仅在内存中，关闭软件即清除；只有主动导出才写入文件。仅勾选问答页的记忆选项，才会在 RAG 模式预览中附带记忆。请勿记录姓名、住址、账号、密码等隐私。',wraplength=1000).pack(anchor='w',pady=8)
    def invalidate(self,*_):
        self.prepared=None;self.send_btn.configure(state='disabled');self.summary.configure(text='设置或资料已变化，请重新检索并预览。下方如有内容是上次快照。')
    def refresh_docs(self):
        self.doc_list.delete(0,'end')
        for name in self.docs:self.doc_list.insert('end',name)
        self.invalidate()
    def select_doc(self,event=None):
        if self.doc_list.curselection():
            name=self.doc_list.get(self.doc_list.curselection()[0]);self.doc_name.set(name);self.put(self.doc_text,self.docs[name],False)
    def new_doc(self):self.doc_list.selection_clear(0,'end');self.doc_name.set('');self.put(self.doc_text,'',False)
    def set_doc(self,name,text):
        name,text=validate_document(name,text)
        if name not in self.docs and len(self.docs)>=MAX_DOCS:raise ValueError('最多20份资料')
        self.docs[name]=text;self.refresh_docs();self.doc_name.set(name);self.put(self.doc_text,text,False);self.status.set('资料已保存到内存：'+name)
    def save_doc(self):
        try:self.set_doc(self.doc_name.get(),self.doc_text.get('1.0','end-1c'))
        except ValueError as e:self.status.set(str(e))
    def import_doc(self):
        path=filedialog.askopenfilename(initialdir=WORKSPACE.path,filetypes=[('文本资料','*.txt *.md'),('所有文件','*.*')]);
        if not path:return
        try:
            name=Path(path).stem
            if name in self.docs and not messagebox.askyesno('替换同名资料？',name):return
            self.set_doc(name,read_text(path))
        except (ValueError,OSError) as e:self.status.set('导入失败：'+str(e))
    def delete_doc(self):
        sel=self.doc_list.curselection()
        if not sel:self.status.set('请先选择要删除的资料');return
        name=self.doc_list.get(sel[0])
        if name in self.docs and messagebox.askyesno('删除资料','删除已保存资料：'+name+'？'):
            del self.docs[name];self.refresh_docs();self.new_doc();self.status.set('资料已删除；不会删除原始文件')
    def reset_docs(self):
        if messagebox.askyesno('恢复示例','替换全部当前资料为3份内置示例？'):
            self.docs=dict(DEMO);self.refresh_docs();self.new_doc();self.status.set('已恢复虚构校园示例')
    def export_doc(self):
        name=self.doc_name.get().strip()
        if name not in self.docs:self.status.set('请先保存或选择资料');return
        p=filedialog.asksaveasfilename(initialdir=WORKSPACE.path,defaultextension='.txt',filetypes=[('文本','*.txt')]);
        if p:
            try:Path(p).write_text(self.docs[name],encoding='utf-8');self.status.set('已导出资料')
            except OSError as e:self.status.set(str(e))
    def refresh_memory(self):
        for i in self.mem_list.get_children():self.mem_list.delete(i)
        for k,v in self.memory.items():self.mem_list.insert('','end',values=(k,v))
        self.invalidate()
    def select_mem(self,event=None):
        if self.mem_list.selection():
            k,v=self.mem_list.item(self.mem_list.selection()[0],'values');self.mem_key.set(k);self.mem_value.set(v)
    def save_mem(self):
        try:
            k,v=validate_memory(self.mem_key.get(),self.mem_value.get())
            if k not in self.memory and len(self.memory)>=MAX_MEMORY:raise ValueError('最多12条记忆')
            self.memory[k]=v;self.refresh_memory();self.status.set('记忆已更新（本机内存）')
        except ValueError as e:self.status.set(str(e))
    def delete_mem(self):
        sel=self.mem_list.selection()
        if sel:
            k=self.mem_list.item(sel[0],'values')[0];self.memory.pop(k,None);self.mem_key.set('');self.mem_value.set('');self.refresh_memory();self.status.set('已删除记忆；不影响曾导出的文件或服务器记录')
    def clear_mem(self):
        if messagebox.askyesno('清空记忆','删除本次运行中的全部记忆？'):
            self.memory.clear();self.mem_key.set('');self.mem_value.set('');self.refresh_memory();self.status.set('已清空本机内存中的记忆')
    def export_mem(self):
        p=filedialog.asksaveasfilename(initialdir=WORKSPACE.path,defaultextension='.json',filetypes=[('JSON','*.json')]);
        if p:
            try:Path(p).write_text(json.dumps(self.memory,ensure_ascii=False,indent=2),encoding='utf-8');self.status.set('记忆已导出为明文文件，请妥善保管')
            except OSError as e:self.status.set(str(e))
    def import_mem(self):
        p=filedialog.askopenfilename(initialdir=WORKSPACE.path,filetypes=[('JSON','*.json')]);
        if p:
            try:
                memory=load_memory(p)
                if messagebox.askyesno('替换记忆','用导入文件替换本次运行中的全部记忆？'):
                    self.memory=memory;self.refresh_memory();self.status.set('记忆已导入到内存')
            except (OSError,ValueError) as e:self.status.set('导入失败：'+str(e))
    def preview(self):
        if self.busy:return
        self.invalidate()
        try:
            question=self.question.get().strip();rag=self.mode.get()=='rag';hits=retrieve(self.docs,question,int(self.k.get())) if rag else [];mem=dict(self.memory) if rag and self.use_memory.get() else {};p=build_prompt(question,hits,mem) if rag else plain_prompt(question)
        except ValueError as e:self.status.set(str(e));return
        self.prepared=(p,tuple(hits),question,rag,len(mem));self.put(self.hits_box,format_hits(hits) if rag else '对照模式：不检索、不附带资料或记忆。');self.put(self.prompt_box,p)
        self.put(self.answer_box,offline_answer(hits,mem) if rag else '无知识库对照模式，离线不生成回答。可手动发送给真实 AI。');self.cite.configure(text='离线展示不是AI生成；相似度也不是答案正确率。')
        self.summary.configure(text=f'已预览：{len(hits)}个资料片段、{len(mem)}条记忆、{len(p)}字符；发送按钮只发送该快照。');self.send_btn.configure(state='normal');self.status.set('离线检索完成，未发起网络请求')
    def remote(self):
        if not getattr(self, "cloud_enabled", None) or not self.cloud_enabled.get():
            self.status.set("真实AI调用尚未由教师启用；可继续本地实验。")
            return
        if self.busy or self.prepared is None:return
        if self.calls>=self.budget:self.status.set('本次启动提交预算已用完，请联系教师');return
        snapshot=self.prepared;p,hits,question,rag,mem_count=snapshot
        try:self.limiter.check();g=Gateway(self.url.get(),self.device.get().strip(),self.token.get(),limiter=self.limiter)
        except Exception as e:self.status.set(str(e));return
        if not messagebox.askyesno('确认向服务器发送',f'将发送预览中的完整文字（{len(hits)}个资料片段、{mem_count}条记忆）。服务器可能保存内容并计费。请确认不含隐私。继续？'):return
        self.busy=True;self.cancel.clear();self.calls+=1;self.count.set(f'真实提交尝试 {self.calls}/{self.budget}');self.search_btn.configure(state='disabled');self.send_btn.configure(state='disabled');self.stop.configure(state='normal');self.status.set('正在提交真实AI任务…');self.put(self.answer_box,'等待真实AI回复。')
        def work():
            try:self.q.put(('done',g.ask(p,lambda s:self.q.put(('progress',s)),self.cancel.is_set),snapshot))
            except Exception as e:self.q.put(('error',str(e),snapshot))
        threading.Thread(target=work,daemon=True).start()
    def stop_wait(self):self.cancel.set();self.status.set('已请求停止本地等待；服务端任务可能仍继续')
    def poll(self):
        try:
            while True:
                item=self.q.get_nowait()
                if item[0]=='progress':
                    if not self.cancel.is_set():self.status.set(item[1]);continue
                    continue
                self.busy=False;self.search_btn.configure(state='normal');self.stop.configure(state='disabled');self.send_btn.configure(state='normal' if self.prepared is not None else 'disabled')
                if self.cancel.is_set():self.status.set('已停止本地等待，忽略返回结果');self.put(self.answer_box,'已停止等待。');continue
                if self.prepared is not item[2]:self.status.set('设置或资料已变化，已丢弃旧回复；请重新预览');self.put(self.answer_box,'旧请求结果未展示。');continue
                if item[0]=='done':
                    p,hits,q,rag,_=item[2];self.put(self.answer_box,'真实 AI 回复\n问题：'+q+'\n模式：'+('带知识库' if rag else '无知识库对照')+'\n\n'+item[1]);self.cite.configure(text=citation_status(item[1],hits) if rag else '无知识库模式：未提供资料，请独立核实回答。');self.status.set('真实AI回复完成（未自动保存对话或记忆）')
                else:self.status.set(item[1]);self.put(self.answer_box,'调用失败：'+item[1]);self.cite.configure(text='未生成有效回答，不自动重试。')
        except queue.Empty:pass
        self.root.after(80,self.poll)
    def close(self):self.cancel.set();self.root.destroy()


if __name__ == "__main__":
    from .__main__ import main as launch
    raise SystemExit(launch(['knowledge']))
