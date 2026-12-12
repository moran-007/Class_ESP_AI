"""AI Maker Evaluation Lab — local Tkinter application."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import json, csv
from pathlib import Path
from ai_robot.evaluation import *
from .workspace import Workspace
from ai_robot.evaluation_adapters import evaluate_saved

class App:
    def __init__(self,root):
        self.workspace = Workspace.from_environment('evaluation')
        self.root=root; root.title('AI 小创客 · 模型评价实验室 V1.0'); root.geometry('1100x760'); root.minsize(900,650)
        self.report=None; self.records=None; self.curve=[]; self.bg=None; self.source=''; self.notes=[]
        head=ttk.Frame(root,padding=12); head.pack(fill='x'); ttk.Label(head,text='AI Maker | 模型评价实验室',font=('Microsoft YaHei',19,'bold')).pack(anchor='w'); ttk.Label(head,text='不只看准确率：从错误样本、类别差异、泛化与拒识判断模型表现。').pack(anchor='w')
        bar=ttk.Frame(head);bar.pack(fill='x',pady=8)
        for t,f in [('类别不平衡演示',self.imbalance),('K值与泛化实验',self.knn),('拒识演示',self.reject_demo),('导入预测 CSV',self.load_csv),('导入图像报告',self.load_image)]: ttk.Button(bar,text=t,command=lambda f=f:self.guard(f)).pack(side='left',padx=2)
        bar=ttk.Frame(head);bar.pack(fill='x')
        for t,f in [('评价已有ADC模型',lambda:self.load_model('knn')),('评价已有声音模型',lambda:self.load_model('sound')),('导出JSON报告',self.export_json),('导出样本CSV',self.export_csv)]: ttk.Button(bar,text=t,command=lambda f=f:self.guard(f)).pack(side='left',padx=2)
        self.sound_source=tk.StringVar(value='未声明')
        ttk.Label(bar,text='声音模型来源声明：').pack(side='left',padx=(12,0))
        ttk.Combobox(bar,textvariable=self.sound_source,values=('未声明','模拟','真实/WAV'),state='readonly',width=10).pack(side='left')
        self.status=tk.StringVar();ttk.Label(root,textvariable=self.status,wraplength=1050,padding=(12,4)).pack(fill='x')
        self.tabs=ttk.Notebook(root);self.tabs.pack(fill='both',expand=True,padx=12,pady=(0,12))
        a,b,c,d=[ttk.Frame(self.tabs,padding=10) for _ in range(4)]
        for t,p in zip(('01 指标与混淆矩阵','02 错误样本','03 泛化与训练曲线','04 拒识与分数'),(a,b,c,d)): self.tabs.add(p,text=t)
        self.summary=ttk.Label(a,font=('Microsoft YaHei',13,'bold'),wraplength=1000);self.summary.pack(anchor='w',pady=6)
        self.matrix=tk.Canvas(a,bg='white',height=250,highlightthickness=0);self.matrix.pack(fill='both',expand=True);self.matrix.bind('<Configure>',lambda e:self.draw_matrix())
        self.per=self.tree(a,('label','support','predicted','precision','recall','f1'),('类别','真实数量','预测数量','Precision','Recall','F1'),height=5)
        ttk.Label(a,text='纵轴真实标签，横轴预测标签。无分母的指标显示“—”，宏平均忽略未定义项。',wraplength=1000).pack(anchor='w')
        ttk.Label(b,text='错误样本指原始分类错误；拒识结果在第04页查看。历史图像报告仅含原有错题ID。').pack(anchor='w',pady=5)
        self.err=self.tree(b,('id','actual','predicted','score'),('样本ID','真实类别','预测类别','最高分'),height=18)
        self.curve_info=ttk.Label(c,wraplength=1000);self.curve_info.pack(anchor='w',pady=5)
        self.plot=tk.Canvas(c,bg='white',highlightthickness=0);self.plot.pack(fill='both',expand=True);self.plot.bind('<Configure>',lambda e:self.draw_curve())
        opts=ttk.Frame(d);opts.pack(fill='x');self.th=tk.StringVar(value='0');self.ma=tk.StringVar(value='0');self.background=tk.StringVar(value='无')
        for label,var in [('最高分阈值',self.th),('前两名分差',self.ma)]: ttk.Label(opts,text=label).pack(side='left');ttk.Entry(opts,textvariable=var,width=7).pack(side='left',padx=5)
        ttk.Label(opts,text='背景标签').pack(side='left');self.bgbox=ttk.Combobox(opts,textvariable=self.background,state='readonly',width=15);self.bgbox.pack(side='left',padx=5)
        self.apply=ttk.Button(opts,text='应用阈值（教学探索）',command=lambda:self.guard(self.apply_threshold));self.apply.pack(side='left')
        self.reject_info=ttk.Label(d,wraplength=1000,justify='left');self.reject_info.pack(anchor='w',pady=8)
        self.decisions=self.tree(d,('id','actual','predicted','score','margin','decision','reason'),('ID','真实','原预测','分数','分差','最终决定','理由'),height=12)
        ttk.Label(d,text='拒识阈值不是安全保证。测试集上调整阈值只能作为探索；正式阈值应在验证集上确定，再用新的独立测试集验收。',wraplength=1000).pack(anchor='w')
        self.imbalance()
    def guard(self,f):
        try:f()
        except Exception as e:messagebox.showerror('操作失败',str(e),parent=self.root)
    def tree(self,parent,cols,heads,height):
        frame=ttk.Frame(parent);frame.pack(fill='both',expand=True,pady=4);tree=ttk.Treeview(frame,columns=cols,show='headings',height=height);scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);tree.pack(side='left',fill='both',expand=True);scroll.pack(side='right',fill='y')
        for c,h in zip(cols,heads):tree.heading(c,text=h);tree.column(c,width=135,anchor='center')
        return tree
    def fill(self,tree,rows):
        tree.delete(*tree.get_children());
        for row in rows[:5000]:tree.insert('','end',values=row)
    @staticmethod
    def pct(v):return '—' if v is None else f'{v:.1%}'
    def set_data(self,report,records=None,curve=None,bg=None):
        self.report=report;self.records=records;self.curve=curve or [];self.source=report.get('source','');self.notes=report.get('notes',[]);self.bg=bg;self.th.set('0');self.ma.set('0');self.background.set(bg or '无');self.bgbox['values']=['无',*report['labels']];self.apply.config(state='normal' if records is not None else 'disabled');self.render()
    def imbalance(self):
        r=imbalance_demo();d=evaluate_records(r);d.update(source='教学构造样本（非模型训练）',notes=['95个常见类全部正确，5个少数类全部失败。准确率95%并不代表能识别少数类。']);self.set_data(d,r)
    def knn(self):
        r,curve,best=knn_demo();d=evaluate_records(r);d.update(source='合成ADC数据：实际KNN训练与独立测试',notes=[f'108训练 / 36验证 / 36测试；按验证准确率选择K={best}，测试只评价该K。'],k_curve=curve,best_k=best);self.set_data(d,r,curve)
    def reject_demo(self):
        r=threshold_demo();d=evaluate_records(r,background='背景/未知');d.update(source='教学构造分数（非真实推理）',notes=['用于观察拒识率和正确接受率之间的取舍。']);self.set_data(d,r,bg='背景/未知');self.th.set('.70');self.ma.set('.15');self.apply_threshold();self.tabs.select(3)
    def load_csv(self):
        p=filedialog.askopenfilename(initialdir=self.workspace.path, filetypes=[('CSV','*.csv')]);
        if p:
            r=import_predictions(p);d=evaluate_records(r);d.update(source='外部逐样本预测CSV（用户提供，独立性未验证）',notes=['原始预测数据未重新推理。']);self.set_data(d,r)
    def load_image(self):
        p=filedialog.askopenfilename(initialdir=self.workspace.path, filetypes=[('JSON','*.json')]);
        if p:self.set_data(import_image(p))
    def load_model(self,kind):
        p=filedialog.askopenfilename(initialdir=self.workspace.path, title='选择已保存的模型JSON',filetypes=[('JSON','*.json')]);
        if not p:return
        q=filedialog.askopenfilename(initialdir=self.workspace.path, title='选择独立测试数据CSV',filetypes=[('CSV','*.csv')]);
        if q:
            d,r=evaluate_saved(p,q,kind,sound_source=self.sound_source.get() if kind=='sound' else None);self.set_data(d,r)
    def apply_threshold(self):
        bg=self.background.get();bg=None if bg=='无' else bg;d=evaluate_records(self.records,self.report['labels'],float(self.th.get()),float(self.ma.get()),bg)
        d.update({k:self.report[k] for k in ('source','notes','k_curve','best_k','provenance','overlap_excluded') if k in self.report});self.report=d;self.render()
    def render(self):
        d=self.report;P=self.pct;self.status.set(self.source+' ｜ '+' '.join(self.notes));self.summary.config(text=f"样本 {d['total']}  |  Accuracy {P(d['accuracy'])}  |  Macro F1 {P(d['macro_f1'])}  |  平衡准确率 {P(d['balanced_accuracy'])}  |  Weighted F1 {P(d['weighted_f1'])}")
        self.fill(self.per,[(x['label'],x['support'],x['predicted'],P(x['precision']),P(x['recall']),P(x['f1'])) for x in d['per_class']]);self.fill(self.err,[(x['id'],x['actual'],x['predicted'],P(x.get('score'))) for x in d.get('errors',[])])
        r=d.get('rejection'); orig=d.get('original_rejection');
        if r:self.reject_info.config(text=f"已知类接受率 {P(r['known_coverage'])} ｜ 已接受样本准确率 {P(r['accepted_accuracy'])} ｜ 已知类正确且接受率 {P(r['known_correct_rate'])}\n背景拒识 {r['background_rejected']}/{r['background_total']}（{P(r['background_reject_rate'])}）｜ 原始混淆矩阵与准确率不受拒识设置影响。")
        elif orig:self.reject_info.config(text='原图像报告拒识摘要（不可调整）：\n'+json.dumps({k:v for k,v in orig.items() if k!='rejected_samples'},ensure_ascii=False))
        else:self.reject_info.config(text='此报告未提供逐样本分数或拒识信息。')
        self.fill(self.decisions,[(x['id'],x['actual'],x['predicted'],P(x.get('score')),P(x.get('margin')),x['decision'],x['reason']) for x in d.get('records',[])])
        self.curve_info.config(text=(f"K={d['best_k']} 由验证集选择；测试集仅报告该K。" if self.curve else f"图像训练曲线：最佳轮次 {d.get('best_epoch','—')}；差距仅提示可能过拟合，不能自动诊断。" if d.get('history') else '没有训练曲线。可选择K值与泛化实验或导入图像评价报告。'))
        self.draw_matrix();self.draw_curve()
    def draw_matrix(self):
        c=self.matrix;c.delete('all');d=self.report
        if not d:return
        n=len(d['labels']);w=c.winfo_width();h=c.winfo_height()
        if n>12:c.create_text(10,10,anchor='nw',text='类别超过12：完整矩阵请导出JSON；下方仍显示全部指标。');return
        size=max(12,min((w-125)/(n+1),(h-45)/(n+1),75));x0=max(105,(w-n*size)/2);y0=32;maxv=max(max(r) for r in d['confusion']) or 1
        for i,l in enumerate(d['labels']):
            c.create_text(x0-5,y0+(i+.5)*size,text=l[:12],anchor='e');c.create_text(x0+(i+.5)*size,y0-8,text=l[:8],anchor='s',font=('Arial',9))
            for j,v in enumerate(d['confusion'][i]):
                intensity=v/maxv; color=f'#{int(245-200*intensity):02x}{int(249-100*intensity):02x}{int(250-95*intensity):02x}' if i==j else f'#{int(250-10*intensity):02x}{int(247-130*intensity):02x}{int(244-160*intensity):02x}'
                x=x0+j*size;y=y0+i*size;c.create_rectangle(x,y,x+size,y+size,fill=color,outline='white');c.create_text(x+size/2,y+size/2,text=str(v),fill='white' if i==j and intensity>.7 else '#172435')
    def draw_curve(self):
        c=self.plot;c.delete('all');d=self.report or {}; data=self.curve or d.get('history',[])
        if not data:return
        w=max(c.winfo_width(),300);h=max(c.winfo_height(),250);sets=[('准确率',['train_accuracy','val_accuracy'],1)]
        if not self.curve:sets.append(('Loss',['train_loss','val_loss'],max(.01,max(max(x['train_loss'],x['val_loss']) for x in data))))
        for i,(title,keys,top) in enumerate(sets):
            y0=i*h/len(sets)+35;y1=(i+1)*h/len(sets)-35;x0=65;x1=w-30;c.create_text(10,y0-18,text=title+'：蓝=训练  橙=验证',anchor='w');c.create_line(x0,y0,x0,y1,x1,y1)
            for j in range(5):
                y=y1-(y1-y0)*j/4;c.create_line(x0,y,x1,y,fill='#e2e8f0');c.create_text(x0-5,y,text=f'{top*j/4:.2f}',anchor='e')
            for key,color in zip(keys,('#2563eb','#ea580c')):
                coords=[]
                for j,r in enumerate(data):coords.extend([x0+(x1-x0)*j/max(1,len(data)-1),y1-(y1-y0)*r[key]/top])
                if len(coords)>2:c.create_line(*coords,fill=color,width=2)
                else:c.create_oval(coords[0]-3,coords[1]-3,coords[0]+3,coords[1]+3,fill=color)
            for j,r in enumerate(data):
                if len(data)<=12 or j in (0,len(data)-1):c.create_text(x0+(x1-x0)*j/max(1,len(data)-1),y1+12,text=r.get('k',r.get('epoch')),font=('Arial',9))
    def export_json(self):
        p=filedialog.asksaveasfilename(initialdir=self.workspace.path, defaultextension='.json',filetypes=[('JSON','*.json')]);
        if p:Path(p).write_text(json.dumps(dict(schema_version=1,**self.report),ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    def export_csv(self):
        if self.records is None:raise ValueError('历史图像报告没有完整逐样本预测，不能导出完整CSV')
        p=filedialog.asksaveasfilename(initialdir=self.workspace.path, defaultextension='.csv',filetypes=[('CSV','*.csv')]);
        if p:
            fields=['id','actual','predicted','score','margin','decision','reason']
            # Spreadsheet formula protection for untrusted text; report JSON preserves originals.
            def safe(v):return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
            with open(p,'w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows({k:safe(v) for k,v in r.items()} for r in self.report['records'])



