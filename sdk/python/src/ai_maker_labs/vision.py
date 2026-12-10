"""AI Maker Lab 04 - desktop teaching UI. Camera/model work is off Tk thread."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import threading, queue, time
import cv2
from PIL import Image, ImageTk
from ai_robot.learning.vision import *
from .workspace import Workspace

class Lab(ttk.Frame):
    def __init__(self,root):
        self.workspace=Workspace.from_environment('vision'); self.generation=0; self.task=None; self.result_at=None; self.yolo_weights=None
        super().__init__(root,padding=10); self.root=root; self.pack(fill='both',expand=True)
        root.title('AI Maker · 实验04 物体检测 V1.0'); root.geometry('1120x790'); root.minsize(950,650)
        self.engine=tk.StringVar(value='HSV规则（非AI）'); self.conf=tk.DoubleVar(value=.35); self.iou=tk.DoubleVar(value=.45)
        self.size=tk.StringVar(value='416'); self.area=tk.StringVar(value='400'); self.filter=tk.StringVar(); self.cam=tk.StringVar(value='0'); self.manual=tk.StringVar()
        self.status=tk.StringVar(value='就绪：默认使用非AI颜色规则，YOLO需选择已核对的本地模型。'); self.summary=tk.StringVar(value='暂无结果'); self.detail=tk.StringVar(value='选择目标查看位置'); self.source='合成演示'; self.frame=demo_frame(); self.result=None; self.selected=-1; self.serial=0
        self.detectors={'HSV规则（非AI）':ColorDetector()}; self.events=queue.Queue(maxsize=2); self.stop_event=threading.Event(); self.running=False; self.camera_active=False; self.closed=False; self.closing=False; self.photo=None
        ttk.Label(self,text='04  AI 视觉识别与物体检测',font=('TkDefaultFont',18,'bold')).pack(anchor='w')
        ttk.Label(self,text='分类回答“是什么”；检测还回答“在哪里、有几个”。所有画面仅在电脑本地处理。').pack(anchor='w',pady=(3,8))
        controls=ttk.LabelFrame(self,text='输入与检测参数',padding=6); controls.pack(fill='x')
        row=ttk.Frame(controls); row.pack(fill='x',pady=3)
        self.buttons=[]
        def btn(parent,label,cmd):
            b=ttk.Button(parent,text=label,command=cmd); b.pack(side='left',padx=3); self.buttons.append(b); return b
        self.engine_box=ttk.Combobox(row,textvariable=self.engine,values=['HSV规则（非AI）','YOLO11n（预训练AI）'],state='readonly',width=24); self.engine_box.pack(side='left',padx=4)
        btn(row,'合成演示图',self.demo); btn(row,'导入图片',self.open_image); btn(row,'检测当前图',self.detect_once)
        ttk.Label(row,text='摄像头编号').pack(side='left',padx=(10,2)); self.cam_box=ttk.Entry(row,textvariable=self.cam,width=4); self.cam_box.pack(side='left')
        btn(row,'开启摄像头检测',self.start_camera)
        self.stop_button=ttk.Button(row,text='停止摄像头',command=self.stop_camera,state='disabled'); self.stop_button.pack(side='left',padx=3)
        row=ttk.Frame(controls); row.pack(fill='x',pady=3)
        self.params=[]
        for label,var in [('分数阈值',self.conf),('NMS IoU',self.iou)]:
            ttk.Label(row,text=label).pack(side='left',padx=(5,2)); e=ttk.Entry(row,textvariable=var,width=6); e.pack(side='left'); self.params.append(e)
        ttk.Label(row,text='YOLO输入尺寸').pack(side='left',padx=(8,2)); self.size_box=ttk.Combobox(row,textvariable=self.size,values=['320','416','640'],state='readonly',width=5); self.size_box.pack(side='left')
        ttk.Label(row,text='最小面积(px²)').pack(side='left',padx=(8,2)); e=ttk.Entry(row,textvariable=self.area,width=8); e.pack(side='left'); self.params.append(e)
        ttk.Label(row,text='类别筛选(逗号分隔)').pack(side='left',padx=(8,2)); e=ttk.Entry(row,textvariable=self.filter,width=20); e.pack(side='left',fill='x',expand=True); self.params.append(e)
        ttk.Label(controls,text='HSV：仅面积与类别筛选生效；YOLO：分数、IoU及输入尺寸均生效。参数在下一次检测或重新开启摄像头时生效。').pack(anchor='w')
        modelrow=ttk.Frame(controls); modelrow.pack(fill='x')
        ttk.Button(modelrow,text='选择可信本地YOLO模型',command=self.choose_weights).pack(side='left',padx=3)
        self.model_text=tk.StringVar(value='未选择模型；不会自动下载')
        ttk.Label(modelrow,textvariable=self.model_text).pack(side='left')
        pan=ttk.Panedwindow(self,orient='horizontal'); pan.pack(fill='both',expand=True,pady=8)
        left=ttk.LabelFrame(pan,text='检测画面（中心十字 / 左中右区域）',padding=5); right=ttk.Frame(pan,padding=4); pan.add(left,weight=3); pan.add(right,weight=2)
        self.preview=tk.Label(left,bg='#202b38'); self.preview.pack(fill='both',expand=True); self.preview.bind('<Configure>',lambda e:self.render())
        ttk.Label(right,textvariable=self.summary,wraplength=410,justify='left').pack(anchor='w',pady=5)
        table=ttk.Frame(right); table.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(table,columns=('label','score','center','zone'),show='headings',selectmode='browse',height=8)
        for c,t,w in [('label','类别',90),('score','分数',55),('center','中心像素',115),('zone','位置',60)]: self.tree.heading(c,text=t); self.tree.column(c,width=w,anchor='center',stretch=True)
        scroll=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview); self.tree.configure(yscrollcommand=scroll.set); self.tree.pack(side='left',fill='both',expand=True); scroll.pack(side='right',fill='y'); self.tree.bind('<<TreeviewSelect>>',self.select)
        ttk.Label(right,textvariable=self.detail,wraplength=410,justify='left').pack(anchor='w',pady=6)
        cnt=ttk.Frame(right); cnt.pack(fill='x',pady=4); ttk.Label(cnt,text='人工核对数量').pack(side='left'); ttk.Entry(cnt,textvariable=self.manual,width=6).pack(side='left',padx=3); ttk.Button(cnt,text='核对',command=self.compare).pack(side='left')
        ttk.Label(right,text='数量仅指当前画面，不跨帧累计。停止摄像头后可选框并导出。',wraplength=410).pack(anchor='w')
        row=ttk.Frame(self); row.pack(fill='x',pady=4)
        self.exports=[]
        for label,cmd in [('保存标注图',lambda:self.export('annotated')),('保存选中目标裁剪',lambda:self.export('crop')),('导出JSON',lambda:self.export('json')),('导出CSV',lambda:self.export('csv'))]:
            b=ttk.Button(row,text=label,command=cmd); b.pack(side='left',padx=3); self.exports.append(b)
        ttk.Label(self,textvariable=self.status,wraplength=1000).pack(anchor='w',pady=3)
        root.protocol('WM_DELETE_WINDOW',self.close);
        for value in (self.engine,self.conf,self.iou,self.size,self.area,self.filter): value.trace_add('write',lambda *_:self.reset_result())
        self.update_controls(); self._poll_after=self.root.after(50,self.poll); self._render_after=self.root.after_idle(self.render)
    def config(self): return Settings(self.conf.get(),self.iou.get(),int(self.size.get()),int(self.area.get()),self.filter.get())
    def update_controls(self):
        state='disabled' if self.running else 'normal'
        for b in self.buttons+self.params+[self.cam_box]: b.configure(state=state)
        self.engine_box.configure(state='disabled' if self.running else 'readonly'); self.size_box.configure(state='disabled' if self.running else 'readonly')
        self.stop_button.configure(state='normal' if self.camera_active else 'disabled')
        for b in self.exports: b.configure(state='normal' if not self.running and self.result is not None else 'disabled')
    def reset_result(self):
        self.result=None; self.result_at=None; self.selected=-1; self.manual.set(''); self.tree.delete(*self.tree.get_children()); self.summary.set('尚未检测'); self.detail.set(''); self.render(); self.update_controls()
    def demo(self): self.frame=demo_frame(); self.source='合成演示'; self.reset_result(); self.status.set('合成图片已加载；请选择HSV规则进行实验。')
    def open_image(self):
        path=filedialog.askopenfilename(initialdir=self.workspace.path,filetypes=[('图片','*.jpg *.jpeg *.png *.bmp *.webp'),('全部','*.*')]);
        if not path:return
        try: self.frame=read_image(path); self.source='本地图片'; self.reset_result(); self.status.set('图片已导入，请检测。')
        except Exception as e: messagebox.showerror('读取失败',str(e))
    def render(self):
        f=self.frame if self.result is None else annotate(self.frame,self.result[0],self.selected)
        image=Image.fromarray(cv2.cvtColor(f,cv2.COLOR_BGR2RGB)); image.thumbnail((max(1,self.preview.winfo_width()-5),max(1,self.preview.winfo_height()-5)))
        self.photo=ImageTk.PhotoImage(image); self.preview.configure(image=self.photo)
    def get_detector(self,name):
        if name not in self.detectors: self.detectors[name]=YoloDetector(self.yolo_weights,trusted=True)
        return self.detectors[name]
    def emit(self,event):
        # Backpressure: keep at most one unconsumed frame, never queue unbounded video.
        while not self.closed:
            try: self.events.put(event,timeout=.1); return
            except queue.Full: pass
    def worker(self,generation,name,settings,frame,source,camera=None):
        cap=None
        try:
            det=self.get_detector(name)
            if camera is not None:
                if self.stop_event.is_set():return
                cap=cv2.VideoCapture(camera)
                if not cap.isOpened(): raise RuntimeError('无法打开摄像头，请检查编号、权限和占用')
                cap.set(cv2.CAP_PROP_FRAME_WIDTH,640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
            while not self.stop_event.is_set():
                if cap is not None:
                    ok,frame=cap.read()
                    if not ok: raise RuntimeError('摄像头读取失败')
                captured_at=time.monotonic(); t=time.perf_counter(); ds=det.detect(frame,settings); ms=(time.perf_counter()-t)*1000
                if self.stop_event.is_set(): break
                self.emit((generation,'result',frame,ds,source,name,settings,ms,captured_at))
                if cap is None: break
                self.stop_event.wait(max(0,.15-ms/1000))
        except Exception as e:self.emit((generation,'error',str(e)))
        finally:
            if cap is not None:cap.release()
            self.emit((generation,'done'))
    def launch(self,camera=None):
        if self.running:return
        try: settings=self.config()
        except (ValueError,tk.TclError) as e:messagebox.showerror('参数错误',str(e));return
        if self.task is not None and self.task.is_alive():return
        self.generation+=1
        self.reset_result(); self.stop_event.clear(); self.running=True; self.camera_active=camera is not None; self.update_controls(); self.status.set('正在加载检测器 / 检测中…')
        self.task=threading.Thread(target=self.worker,args=(self.generation,self.engine.get(),settings,self.frame.copy(),'摄像头' if camera is not None else self.source,camera),daemon=False); self.task.start()
    def detect_once(self):self.launch()
    def start_camera(self):
        try:
            idx=int(self.cam.get()); assert 0<=idx<=9
        except (ValueError,AssertionError):messagebox.showerror('摄像头','编号须为0～9整数');return
        if messagebox.askyesno('摄像头授权','仅本地实时处理，不自动保存或上传。确认已获在场人员同意并避免拍摄无关人员？'):self.launch(idx)
    def stop_camera(self):self.stop_event.set(); self.reset_result(); self.status.set('正在停止，等待当前摄像头读取/推理结束…')
    def poll(self):
        self._poll_after=None
        if self.closed:return
        try:
            while True:
                event=self.events.get_nowait()
                if event[0]!=self.generation:continue
                e=event[1:]
                if e[0]=='result':
                    if self.stop_event.is_set():continue
                    _,self.frame,ds,self.source,name,settings,ms,self.result_at=e; self.serial+=1; self.result=(ds,name,settings,ms,self.serial); self.selected=-1; self.manual.set(''); self.display_result()
                elif e[0]=='error':self.status.set('检测失败：'+e[1]); self.had_error=True
                elif e[0]=='done':
                    self.running=False; self.camera_active=False; self.update_controls()
                    if self.closing:
                        self.closed=True
                        timer=getattr(self,'_render_after',None)
                        if timer is not None:self.root.after_cancel(timer)
                        self.root.destroy(); return
                    if not getattr(self,'had_error',False):self.status.set('检测结束；结果可导出。' if self.result is not None else '已停止，无结果。')
                    self.had_error=False
        except queue.Empty:pass
        self._poll_after=self.root.after(50,self.poll)
    def display_result(self):
        ds,name,settings,ms,_=self.result; h,w=self.frame.shape[:2]; counts=Counter(d.label for d in ds)
        self.summary.set(f'{name} | {self.source}\n{len(ds)} 个目标 | 推理 {ms:.1f} ms | {w}×{h}\n'+(' / '.join(f'{k}: {v}' for k,v in counts.items()) or '未检测到目标'))
        self.tree.delete(*self.tree.get_children())
        for i,d in enumerate(ds):
            data=d.as_dict(w,h); self.tree.insert('','end',iid=str(i),values=(d.label,'—' if d.score is None else f'{d.score:.2f}',f'{data["center_xy"][0]:.0f}, {data["center_xy"][1]:.0f}',data['zone']))
        self.detail.set('选择目标查看边界框；HSV分数为空（不是AI概率）。'); self.render(); self.status.set('正在检测摄像头…' if self.camera_active else '检测完成。')
    def select(self,event=None):
        sel=self.tree.selection()
        if not sel or self.result is None:return
        i=int(sel[0]); ds=self.result[0]
        if not 0<=i<len(ds):return
        self.selected=i; h,w=self.frame.shape[:2]; d=ds[i].as_dict(w,h); cx,cy=d['center_normalized']; self.detail.set(f'{d["label"]} | 框 {d["box_xyxy"]}\n中心归一化 ({cx:.3f}, {cy:.3f}) | 区域 {d["zone"]}\n宽高 {d["size_wh"]} px'); self.render()
    def manual_value(self):
        if not self.manual.get().strip():return None
        v=int(self.manual.get())
        if not 0<=v<=10000:raise ValueError('人工数量须为0～10000整数')
        return v
    def compare(self):
        if self.running or self.result is None:return
        try:
            v=self.manual_value()
            if v is None:raise ValueError('请输入人工数量')
            self.status.set(f'人工 {v} 个，检测 {len(self.result[0])} 个，数量差 {len(self.result[0])-v:+d}；数量相同也不代表框和类别正确。')
        except ValueError as e:messagebox.showerror('数量',str(e))
    def export(self,kind):
        if self.running or self.result is None:return
        ds,name,settings,ms,serial=self.result
        if kind=='crop' and not 0<=self.selected<len(ds):messagebox.showinfo('提示','请先选中一个目标');return
        try: data=report(self.frame,ds,self.source,name,settings,ms,serial,self.manual_value())
        except ValueError as e:messagebox.showerror('数量',str(e));return
        ext={'annotated':'.png','crop':'.png','json':'.json','csv':'.csv'}[kind]; path=filedialog.asksaveasfilename(initialdir=self.workspace.path,defaultextension=ext,filetypes=[(ext,'*'+ext)])
        if not path:return
        try:
            if kind=='annotated':save_image(path,annotate(self.frame,ds,self.selected))
            elif kind=='crop':save_image(path,crop(self.frame,ds[self.selected]))
            elif kind=='json':save_report(path,data)
            else:save_csv(path,data)
            self.status.set('已保存：'+Path(path).name)
        except Exception as e:messagebox.showerror('保存失败',str(e))
    def choose_weights(self):
        if self.running:return
        path=filedialog.askopenfilename(initialdir=self.workspace.path,filetypes=[('教师已核对的YOLO权重','*.pt')])
        if not path:return
        if not messagebox.askyesno('模型来源确认','仅加载教师已从可信官方来源核对的本地.pt文件。模型文件可能执行代码。确认此文件来源可信？',parent=self.root):return
        self.yolo_weights=path; self.detectors.pop('YOLO11n（预训练AI）',None)
        self.model_text.set(Path(path).name); self.reset_result()
    def hardware_plan(self):
        if self.closed or self.closing or self.running or self.result is None or self.source=='摄像头':
            raise ValueError('请先检测静态图片并选择目标；连续摄像头检测尚未提供目标跟踪与硬件映射')
        ds,name,settings,_,_=self.result
        if settings!=self.config() or not 0<=self.selected<len(ds):raise ValueError('请选择当前参数下的一个检测目标')
        data=ds[self.selected].as_dict(self.frame.shape[1],self.frame.shape[0])
        color={'left':'blue','center':'green','right':'red'}[data['zone']]
        return {'reply':'选中目标位置→灯光：左蓝／中绿／右红','actions':[{'action':'light','color':color}]}
    def hardware_context(self):
        return (self.generation,self.serial,self.selected,self.source,self.result[2] if self.result else None,self.config(),self.closing,self.closed)
    def close(self):
        self.stop_event.set()
        if self.running:
            self.closing=True; self.status.set('正在关闭，等待当前读取/推理结束并释放摄像头…')
        else:
            self.closed=True
            for timer in (getattr(self,'_poll_after',None),getattr(self,'_render_after',None)):
                if timer is not None:self.root.after_cancel(timer)
            self.root.destroy()

App=Lab

if __name__=='__main__':
    from .__main__ import main
    raise SystemExit(main(['vision']))
