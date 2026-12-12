"""Grouped image collection, real lightweight training and explicit inference."""
import copy
import json
import queue
import threading
import time
import tkinter as tk
import uuid
import warnings
from tkinter import ttk, filedialog, messagebox

from PIL import ImageTk
from ai_robot.learning import image as core
from .workspace import Workspace


class App:
    def __init__(self, root):
        self.root=root; root.title('AI Maker · 图像训练与拒识'); root.geometry('1050x780')
        self.workspace=Workspace.from_environment('image')
        self.dataset=core.Dataset(self.workspace.path/'dataset')
        self.model=None; self.extractor=None; self.report=None; self.current=None; self.result=None
        self.busy=False; self.closed=False; self.revision=0; self.generation=0
        self.closing=False; self.camera_worker=None; self.camera_running=False
        self.camera_stop=threading.Event(); self.camera_frames=queue.Queue(maxsize=1); self.camera_events=queue.Queue()
        self.camera_generation=0; self.camera_pending=None; self.current_source='image'; self.frame_time=None
        self.camera_group=uuid.uuid4().hex
        self.cancel=threading.Event(); self.q=queue.Queue(); self.worker=None; self.after_id=None
        self.label=tk.StringVar(value='我的物品'); self.group=tk.StringVar(value='')
        self.camera_index=tk.StringVar(value='0'); self.camera_status=tk.StringVar(value='摄像头还没有打开')
        self.sample_summary=tk.StringVar(); self.prediction=tk.StringVar(value='先准备两种物品的照片，再点“开始训练”。')
        self.epochs=tk.StringVar(value='30'); self.roi=tk.StringVar(value='75')
        self.threshold=tk.StringVar(value='0.70'); self.margin=tk.StringVar(value='0.15')
        self.status=tk.StringVar(value='合成样本仅演示流程；真实物品请按采集批次标注，独立测试。')
        ttk.Label(root,text='教电脑认识我的物品',font=('Microsoft YaHei',18,'bold')).pack(anchor='w',padx=12,pady=6)
        ttk.Label(root,text='① 写类别名称　② 换角度拍几张　③ 点击开始训练　④ 点击“我来认一认”',font=('Microsoft YaHei',12)).pack(anchor='w',padx=12)
        ttk.Label(root,textvariable=self.status,wraplength=990).pack(anchor='w',padx=12,pady=3)
        camera_row=ttk.Frame(root,padding=8); camera_row.pack(fill='x')
        ttk.Label(camera_row,text='摄像头编号').pack(side='left'); ttk.Entry(camera_row,textvariable=self.camera_index,width=4).pack(side='left',padx=4)
        self.buttons(camera_row,[('开始看画面',self.start_camera)])
        ttk.Button(camera_row,text='停止预览',command=self.stop_camera).pack(side='left',padx=3)
        self.buttons(camera_row,[('拍一张加入这个类别',self.capture_sample),('新一组（换角度／背景）',self.new_capture_group)])
        ttk.Label(root,textvariable=self.camera_status,wraplength=990).pack(anchor='w',padx=12)
        row=ttk.Frame(root,padding=8); row.pack(fill='x')
        for title,variable,width in [('类别名称',self.label,14),('自定义批次（可留空）',self.group,18)]:
            ttk.Label(row,text=title).pack(side='left'); ttk.Entry(row,textvariable=variable,width=width).pack(side='left',padx=4)
        self.buttons(row,[('导入图片并标注',self.import_samples),('生成45张合成样本',self.demo),('查看分组划分',self.split)])
        row=ttk.Frame(root,padding=8); row.pack(fill='x')
        for title,variable in [('训练轮次',self.epochs),('ROI%',self.roi),('最低分',self.threshold),('最低分差',self.margin)]:
            ttk.Label(row,text=title).pack(side='left'); ttk.Entry(row,textvariable=variable,width=7).pack(side='left',padx=4)
        self.buttons(row,[('开始训练',self.train),('加载NPZ模型',self.load_model),('保存模型',self.save_model),('保存报告',self.save_report)])
        row=ttk.Frame(root,padding=8); row.pack(fill='x')
        self.buttons(row,[('选择待预测图',self.choose_image),('我来认一认',self.predict),('删除选中样本',self.delete)])
        ttk.Button(row,text='取消等待／训练',command=self.stop).pack(side='right')
        body=ttk.Panedwindow(root,orient='horizontal'); body.pack(fill='both',expand=True,padx=10)
        left=ttk.Frame(body); right=ttk.Frame(body); body.add(left,weight=1); body.add(right,weight=1)
        self.tree=ttk.Treeview(left,columns=('label','group','source'),show='headings',height=12)
        for key,title in [('label','人工标签'),('group','采集批次'),('source','来源')]: self.tree.heading(key,text=title); self.tree.column(key,width=130)
        self.tree.pack(fill='both',expand=True); self.tree.bind('<<TreeviewSelect>>',self.select)
        ttk.Label(left,textvariable=self.sample_summary,wraplength=450).pack(anchor='w',pady=5)
        self.preview=ttk.Label(right); self.preview.pack(fill='both',expand=True)
        ttk.Label(right,textvariable=self.prediction,font=('Microsoft YaHei',13,'bold'),wraplength=450).pack(anchor='w',pady=5)
        self.details=tk.Text(right,height=8,wrap='word'); self.details.pack(fill='both',expand=True)
        ttk.Label(root,text='每类至少拍3组，建议更多：同一组可以多拍，换角度／背景后点“新一组”。换类别会自动新建组，避免相似照片同时进入训练和测试。\n训练和识别会先停止预览。分数不是校准概率；灯光映射：红圆→红、黄三角→黄、蓝方→蓝，其他标签不执行。',wraplength=990).pack(anchor='w',padx=10,pady=5)
        self.label.trace_add('write',lambda *_:self.new_capture_group())
        root.protocol('WM_DELETE_WINDOW',self.close); self.after_id=root.after(80,self.poll); self.refresh()

    def buttons(self,parent,items):
        for title,fn in items: ttk.Button(parent,text=title,command=lambda fn=fn:self.guard(fn)).pack(side='left',padx=3)

    def guard(self,fn):
        if self.closed or self.closing: return
        if self.busy: self.status.set('已有任务运行，请等待或取消。'); return
        try: fn()
        except Exception as error: messagebox.showerror('操作失败',str(error),parent=self.root)

    def invalidate(self):
        self.revision+=1; self.result=None

    def run(self,fn,done,label):
        if self.busy or self.closed or self.closing: raise ValueError('已有任务运行或窗口正在关闭')
        self.busy=True; self.cancel=threading.Event(); self.generation+=1
        generation=self.generation; revision=self.revision; cancel=self.cancel
        self.status.set(label)
        def worker():
            try: self.q.put((generation,revision,cancel,done,fn(cancel),None))
            except Exception as error: self.q.put((generation,revision,cancel,done,None,error))
        self.worker=threading.Thread(target=worker,daemon=False); self.worker.start()

    def poll(self):
        self.after_id=None
        if self.closed: return
        self.poll_camera()
        if self.closing:
            if self.camera_worker is None or not self.camera_worker.is_alive(): self.finish_close(); return
            self.after_id=self.root.after(50,self.poll); return
        try:
            while True:
                generation,revision,cancel,done,value,error=self.q.get_nowait()
                if generation!=self.generation: continue
                self.busy=False
                if cancel.is_set() or revision!=self.revision: self.status.set('任务已取消；训练结果未应用。'); self.refresh()
                elif error: self.status.set(str(error)); messagebox.showerror('任务失败',str(error),parent=self.root)
                else:
                    try: done(value); self.status.set('任务完成。')
                    except Exception as error: messagebox.showerror('结果处理失败',str(error),parent=self.root)
        except queue.Empty: pass
        self.after_id=self.root.after(80,self.poll)

    def stop(self):
        self.cancel.set(); self.camera_pending=None; self.stop_camera()
        self.status.set('已请求取消；等待当前计算或采集返回后丢弃结果。')
    def close(self):
        if self.closed or self.closing: return
        self.closing=True; self.cancel.set(); self.camera_pending=None; self.stop_camera()
        if self.camera_worker is not None and self.camera_worker.is_alive():
            self.status.set('正在关闭并释放摄像头，请稍候；不会继续采集照片。'); return
        self.poll_camera()
        self.finish_close()
    def finish_close(self):
        self.closed=True
        if self.after_id is not None:
            self.root.after_cancel(self.after_id); self.after_id=None
        if self.current is not None: self.current.close(); self.current=None
        self.photo=None
        try:
            while True: self.camera_frames.get_nowait()[1].close()
        except queue.Empty: pass
        self.root.destroy()
    def show(self,value): self.details.delete('1.0','end'); self.details.insert('1.0',value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,indent=2))

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        sources={'camera':'摄像头拍照','synthetic':'合成演示','import':'导入图片'}
        for i,row in enumerate(self.dataset.rows): self.tree.insert('', 'end',iid=str(i),values=(row['label'],row.get('group',row['id'])[:18],sources.get(row.get('source'),row.get('source','未知'))))
        labels=sorted({row['label'] for row in self.dataset.rows})
        counts=[]
        for label in labels:
            rows=[row for row in self.dataset.rows if row['label']==label]
            counts.append(f'{label}：{len(rows)}张／{len({row.get("group",row["id"]) for row in rows})}组')
        self.sample_summary.set(f'共有{len(self.dataset.rows)}张照片\n'+'；'.join(counts))

    def set_current(self,im,*,source='image',captured_at=None):
        previous=self.current; self.current=im.copy()
        if previous is not None: previous.close()
        self.current_source=source; self.frame_time=captured_at; self.invalidate()
        preview=self.current.copy(); preview.thumbnail((450,280))
        try: self.photo=ImageTk.PhotoImage(preview,master=self.root); self.preview.configure(image=self.photo)
        finally: preview.close()
        self.prediction.set('看一看当前照片；训练完成后，点击“我来认一认”。')

    def new_capture_group(self,*,clear_manual=True):
        self.camera_group=uuid.uuid4().hex
        if clear_manual: self.group.set('')
        self.camera_status.set(f'当前类别：{self.label.get() or "请写类别名称"}　这一组：{self.camera_group[:6]}；请换角度多拍几张。')

    def start_camera(self):
        if self.closing or self.closed or self.busy: raise ValueError('请等待当前操作结束')
        if self.camera_running or self.camera_worker is not None and self.camera_worker.is_alive(): return
        index=int(self.camera_index.get())
        if not 0<=index<=20: raise ValueError('摄像头编号请填写0～20的整数')
        if not messagebox.askyesno('打开摄像头','只在本机显示物品画面。请先征得在场人员同意，避免拍摄人脸；只有点击拍照才保存样本。',parent=self.root): return
        if self.closing or self.closed or self.busy: return
        self.camera_generation+=1; generation=self.camera_generation
        self.camera_stop=threading.Event(); stop=self.camera_stop; self.camera_running=True
        self.new_capture_group(clear_manual=False); self.camera_status.set('正在打开摄像头，请把要学习的物品放到画面中。')
        def worker():
            capture=None; failure=None
            try:
                import cv2
                import numpy as np
                from PIL import Image
                if stop.is_set(): return
                capture=cv2.VideoCapture(index)
                if not capture.isOpened(): raise RuntimeError('摄像头打不开，请检查编号、系统权限或是否被其他软件占用')
                capture.set(cv2.CAP_PROP_FRAME_WIDTH,640); capture.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
                while not stop.is_set():
                    ok,frame=capture.read()
                    if stop.is_set(): break
                    if not ok or not isinstance(frame,np.ndarray) or frame.dtype!=np.uint8 or frame.ndim!=3 or frame.shape[2]!=3 or min(frame.shape[:2])<1 or frame.shape[0]*frame.shape[1]>16000000:
                        raise RuntimeError('没有读到有效画面，请检查摄像头')
                    im=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
                    try:
                        try: self.camera_frames.put_nowait((generation,im,time.monotonic()))
                        except queue.Full:
                            try: self.camera_frames.get_nowait()[1].close()
                            except queue.Empty: pass
                            self.camera_frames.put_nowait((generation,im,time.monotonic()))
                    except Exception: im.close(); raise
                    stop.wait(.05)
            except Exception as error:
                if not stop.is_set(): failure=str(error)
            finally:
                if capture is not None:
                    try: capture.release()
                    except Exception as error: failure='摄像头退出返回错误，释放状态需核对：'+str(error)
                self.camera_events.put((generation,failure))
        self.camera_worker=threading.Thread(target=worker,daemon=False); self.camera_worker.start()

    def stop_camera(self):
        self.camera_stop.set()
        if self.camera_running: self.camera_status.set('正在停止预览并释放摄像头，请稍候。')

    def poll_camera(self):
        try:
            while True:
                generation,im,captured_at=self.camera_frames.get_nowait()
                try:
                    if generation==self.camera_generation and not self.camera_stop.is_set() and not self.busy and not self.closing and 0<=time.monotonic()-captured_at<=1:
                        self.set_current(im,source='camera',captured_at=captured_at)
                        self.camera_status.set(f'正在预览　类别：{self.label.get()}　点击“拍一张加入这个类别”。')
                finally: im.close()
        except queue.Empty: pass
        try:
            while True:
                generation,failure=self.camera_events.get_nowait()
                if generation!=self.camera_generation: continue
                self.camera_running=False
                if failure:
                    self.status.set(failure)
                    if not self.closing: messagebox.showerror('摄像头提示',failure,parent=self.root)
                    else: warnings.warn(failure,RuntimeWarning)
                elif not self.closing: self.camera_status.set('预览已停止。当前照片保留，可以训练或识别。')
        except queue.Empty: pass
        if not self.camera_running and self.camera_worker is not None and not self.camera_worker.is_alive():
            pending=self.camera_pending; self.camera_pending=None
            if pending is not None and not self.closing:
                try: pending()
                except Exception as error: messagebox.showerror('操作失败',str(error),parent=self.root)

    def stop_before(self,fn,activity):
        if self.camera_worker is not None and self.camera_worker.is_alive():
            self.camera_pending=fn; self.stop_camera(); self.status.set(f'正在停止预览，随后开始{activity}。'); return True
        return False

    def capture_sample(self):
        if self.current is None or self.current_source!='camera': raise ValueError('请先点击“开始看画面”，把物品放到画面中')
        if self.camera_running and (self.frame_time is None or time.monotonic()-self.frame_time>1): raise ValueError('画面暂时没有更新，请等新画面出现后再拍')
        label=self.label.get().strip(); group=self.group.get().strip() or self.camera_group
        if any(row.get('group',row['id'])==group and row['label']!=label for row in self.dataset.rows):
            raise ValueError('这一组已用于其他类别，请点击“新一组”再拍照')
        added=self.dataset.add(self.current,label,'camera',group)
        self.invalidate(); self.refresh()
        self.status.set(f'已把1张照片加入“{label}”。请换个角度再拍；每类至少3组。' if added else '这一张照片已经加入过了。请换个角度，等画面变化后再拍。')

    def select(self,*_):
        if self.busy: return
        selected=self.tree.selection()
        if selected: self.guard(lambda:self.set_current(core.image_read(self.dataset.path(self.dataset.rows[int(selected[0])]))))

    def import_samples(self):
        files=filedialog.askopenfilenames(filetypes=[('图片','*.png *.jpg *.jpeg *.bmp *.webp')])
        if not files: return
        label=self.label.get(); group=self.group.get().strip() or None
        added=0
        for path in files: added+=self.dataset.add(core.image_read(path),label,'import',group)
        self.invalidate(); self.refresh(); self.status.set(f'新增{added}张；同一次拍摄的相似帧应使用同一批次。')

    def demo(self):
        self.dataset.demo(n=15); self.invalidate(); self.refresh(); self.show('已添加45张合成图片；再次点击不会重复添加同一固定种子图片。')

    def split(self):
        labels,parts=core.split_rows(copy.deepcopy(self.dataset.rows))
        self.show({'labels':labels,'split_counts':[len(p) for p in parts], 'groups':{name:sorted({self.dataset.rows[i].get('group',self.dataset.rows[i]['id']) for i in ids}) for name,ids in zip(('train','validation','test'),parts)}})

    def train(self):
        if self.stop_before(self.train,'训练'): return
        rows=copy.deepcopy(self.dataset.rows); root=self.dataset.root
        settings=dict(epochs=int(self.epochs.get()),roi=int(self.roi.get()),threshold=float(self.threshold.get()),margin=float(self.margin.get()))
        core.split_rows(rows)
        def done(result):
            self.model,self.extractor,self.report=result; self.invalidate(); self.show(self.report)
            self.prediction.set('训练好了！换一张照片，再点击“我来认一认”。')
        self.run(lambda cancel:core.train(root,rows,mode='lite',cancelled=cancel.is_set,**settings),done,'正在训练真实轻量MLP；可取消。')

    def choose_image(self):
        if self.stop_before(self.choose_image,'选择照片'): return
        path=filedialog.askopenfilename(filetypes=[('图片','*.png *.jpg *.jpeg *.bmp *.webp')])
        if path: self.set_current(core.image_read(path))

    def predict(self):
        if self.stop_before(self.predict,'识别'): return
        if self.current is None or self.model is None: raise ValueError('先准备图片并训练或加载模型')
        im=self.current.copy(); model=self.model; extractor=self.extractor
        def task(cancel):
            scores=model.forward(extractor.one(core.crop_roi(im,model.roi)))[0]
            return {**core.decide(model.labels,scores,model.threshold,model.margin),'roi':model.roi,'mode':model.mode,'score_kind':'model_score','physical_verified':False}
        def done(result):
            self.result=result; self.show(result)
            self.prediction.set(f'我认为是：{result["label"]}　模型分数：{result["score"]:.2f}' if result['accepted'] else '暂时不能确定：'+result['reason']+'。请换角度或补充照片。')
        self.run(task,done,'正在分类当前图片。')

    def delete(self):
        selected=self.tree.selection()
        if selected: self.dataset.delete(int(selected[0])); self.invalidate(); self.refresh()

    def load_model(self):
        path=filedialog.askopenfilename(filetypes=[('NPZ模型','*.npz')])
        if not path: return
        def task(cancel):
            model=core.Model.load(path); return model,core.Extractor(model.mode)
        def done(result): self.model,self.extractor=result; self.report=None; self.invalidate(); self.show({'mode':self.model.mode,'labels':self.model.labels,'roi':self.model.roi,'threshold':self.model.threshold,'margin':self.model.margin})
        self.run(task,done,'加载本地模型；MobileNet要求教师预先准备离线权重。')

    def save_model(self):
        if self.model is None: raise ValueError('尚无模型')
        path=filedialog.asksaveasfilename(initialdir=self.workspace.path,defaultextension='.npz')
        if path: self.model.save(path)

    def save_report(self):
        if self.report is None: raise ValueError('先训练生成报告')
        path=filedialog.asksaveasfilename(initialdir=self.workspace.path,defaultextension='.json')
        if path: core.write_json(path,{**self.report,'physical_verified':False})

    def hardware_context(self): return (self.revision,id(self.model),id(self.current),json.dumps(self.result,ensure_ascii=False,sort_keys=True))
    def hardware_plan(self):
        if self.busy or self.closing or self.closed or not self.result or not self.result['accepted']: raise ValueError('请先完成当前图片分类；拒识结果不触发灯光')
        colors={'红色圆形':'red','黄色三角形':'yellow','蓝色方形':'blue'}
        color=colors.get(self.result['label'])
        if color is None: raise ValueError('该标签没有已公布的灯光映射')
        return {'reply':'按当前图像分类及公布规则设置灯光','actions':[{'action':'light','color':color}]}
