# Adapted from the user-provided teaching lab; shared algorithms live in ai_robot.
from .workspace import Workspace
WORKSPACE = Workspace.from_environment('knn')
from pathlib import Path
from importlib.resources import files
BASE = WORKSPACE.path
DATA = WORKSPACE.file("sensor_data.csv")
MODEL = WORKSPACE.file("knn_model.json")
DEMO = files("ai_maker_labs.resources").joinpath("demo_data.csv")
"""AI 小创客：采集、训练、评估、预测一体化实验室。"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from ai_robot.learning.knn import *


class Lab:
    def __init__(self, root):
        self.root = root
        root.title('AI 小创客 | 虚拟 ESP32 · KNN 实验室')
        root.geometry('920x730')
        root.minsize(770, 670)
        self.rows = load_csv(DATA) if DATA.exists() else []
        self.source = '我的数据' if DATA.exists() else '尚未采集'
        self.model = None
        self.adc = tk.IntVar(value=2048)
        self.input_value = tk.StringVar(value='2048')
        self.label = tk.StringVar(value='medium')
        self.k = tk.StringVar(value='3')
        self.summary = tk.StringVar()
        self.status = tk.StringVar(value='请采集样本，或加载60条演示样本。')
        self.model_status = tk.StringVar(value='尚未训练模型')
        self.result = tk.StringVar(value='请先训练或加载模型')
        self.vote_text = tk.StringVar(value='')
        self.eval_text = tk.StringVar(value='尚未评估')
        self.rule = tk.StringVar()
        top = ttk.Frame(root, padding=(18,12))
        top.pack(fill='x')
        ttk.Label(top, text='虚拟 ESP32 · 机器学习实验室', font=('TkDefaultFont', 19, 'bold')).pack(anchor='w')
        ttk.Label(top, text='01 采集并标注 → 02 训练和测试 → 03 实时预测与设备反馈').pack(anchor='w', pady=(5,0))
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill='both', expand=True, padx=18)
        self.data_tab = ttk.Frame(self.tabs, padding=14)
        self.train_tab = ttk.Frame(self.tabs, padding=14)
        self.predict_tab = ttk.Frame(self.tabs, padding=14)
        for frame, name in [(self.data_tab,'01 数据采集'),(self.train_tab,'02 训练与评估'),(self.predict_tab,'03 实时预测')]:
            self.tabs.add(frame,text=name)
        self.build_data()
        self.build_train()
        self.build_predict()
        ttk.Label(root,textvariable=self.status,wraplength=850,padding=(18,9)).pack(fill='x')
        self.refresh_data()
        self.update_prediction()

    def guarded(self, fn):
        try: fn()
        except (ValueError,OSError,KeyError,TypeError) as exc:
            messagebox.showerror('操作未完成', str(exc),parent=self.root)

    def slider(self, parent):
        row = ttk.Frame(parent)
        row.pack(fill='x',pady=4)
        ttk.Label(row,text='虚拟 ADC  0～4095').pack(side='left')
        ttk.Label(row,textvariable=self.adc,font=('TkDefaultFont',18,'bold')).pack(side='right')
        tk.Scale(parent,from_=0,to=4095,orient='horizontal',showvalue=False,variable=self.adc,
                 command=lambda _: self.update_prediction()).pack(fill='x')

    def build_data(self):
        f=self.data_tab
        ttk.Label(f,text='手动改变虚拟旋钮的数值，为每条数据选择正确标签。').pack(anchor='w')
        self.slider(f)
        row=ttk.Frame(f); row.pack(fill='x',pady=8)
        for c in LABELS:
            ttk.Radiobutton(row,text=f'{NAMES[c]} ({c})',value=c,variable=self.label).pack(side='left',padx=(0,18))
        ttk.Button(row,text='采集样本',command=lambda:self.guarded(self.collect)).pack(side='right')
        row=ttk.Frame(f); row.pack(fill='x',pady=4)
        for title, fn in [('加载60条演示样本',self.demo),('导入 CSV',self.import_data),('保存为个人 CSV',self.save_data),('清空当前数据',self.clear_data)]:
            ttk.Button(row,text=title,command=lambda fn=fn:self.guarded(fn)).pack(side='left',padx=(0,5))
        ttk.Label(f,textvariable=self.summary).pack(anchor='w',pady=5)
        self.plot=tk.Canvas(f,height=125,bg='#f8fafc',highlightthickness=0)
        self.plot.pack(fill='x',pady=5)
        self.plot.bind('<Configure>',lambda _: self.draw_data())
        self.table=ttk.Treeview(f,columns=('adc','label'),show='headings',height=7)
        for c,t in [('adc','ADC 数值'),('label','人工标签')]:
            self.table.heading(c,text=t); self.table.column(c,anchor='center',width=180)
        self.table.pack(fill='both',expand=True)
        ttk.Label(f,text='建议每类至少20个不同读数；故意选错标签可以研究数据质量。',wraplength=720).pack(anchor='w',pady=5)

    def dirty(self):
        self.model=None
        self.model_status.set('数据已变化，请重新训练')
        self.eval_text.set('尚未评估当前数据')
        self.matrix.delete(*self.matrix.get_children())
        self.error_list.delete(*self.error_list.get_children())
        self.refresh_data()
        self.update_prediction()

    def collect(self):
        self.rows.append((self.adc.get(),self.label.get()))
        self.dirty(); self.status.set('已采集一条样本（当前工作区）；点击保存为个人 CSV 持久保存。')

    def demo(self):
        if self.rows and not messagebox.askyesno('替换工作区','加载演示样本将替换当前工作区数据（不会覆盖磁盘文件），继续？'): return
        self.rows=load_csv(DEMO); self.source='演示数据（模拟）'; self.dirty(); self.status.set('已加载60条模拟样本。可切换训练页。')

    def import_data(self):
        path=filedialog.askopenfilename(initialdir=WORKSPACE.path,filetypes=[('CSV','*.csv'),('全部文件','*')])
        if not path: return
        rows=load_csv(path)
        if self.rows and not messagebox.askyesno('替换工作区','导入将替换当前工作区，继续？'): return
        self.rows=rows; self.source=Path(path).name; self.dirty(); self.status.set('已导入 '+path)

    def save_data(self):
        if not self.rows: raise ValueError('当前没有数据。')
        if DATA.exists() and not messagebox.askyesno('覆盖确认','覆盖已有 sensor_data.csv？'): return
        save_csv(DATA,self.rows); self.source='我的数据'; self.refresh_data(); self.status.set('已保存 '+str(DATA))

    def clear_data(self):
        if not messagebox.askyesno('清空工作区','清空当前工作区？磁盘 CSV 不会被删除。'): return
        self.rows=[]; self.source='尚未采集'; self.dirty(); self.status.set('工作区已清空。')

    def refresh_data(self):
        self.summary.set(f'{self.source} | 共 {len(self.rows)} 条：'+' / '.join(f'{NAMES[c]} {sum(l==c for _,l in self.rows)}' for c in LABELS))
        self.table.delete(*self.table.get_children())
        for adc,c in reversed(self.rows[-100:]): self.table.insert('', 'end',values=(adc,f'{NAMES[c]} ({c})'))
        self.draw_data()

    def draw_data(self):
        can=self.plot; can.delete('all'); w=max(can.winfo_width(),300); x0=50; width=w-70
        for i,c in enumerate(LABELS):
            y=23+i*32; can.create_text(23,y,text=NAMES[c]); can.create_line(x0,y,w-20,y,fill='#cbd5e1')
        for adc,c in self.rows:
            x=x0+adc/4095*width; y=23+LABELS.index(c)*32
            can.create_oval(x-3,y-3,x+3,y+3,fill=COLORS[c],outline='')
        for v in [0,1000,2000,3000,4095]: can.create_text(x0+v/4095*width,116,text=str(v),fill='#475569')

    def build_train(self):
        f=self.train_tab
        ttk.Label(f,text='KNN：记住训练样本，寻找距离最近的 K 个样本，再投票决定类别。',wraplength=760).pack(anchor='w')
        row=ttk.Frame(f); row.pack(fill='x',pady=10)
        ttk.Label(row,text='邻居数量 K').pack(side='left')
        ttk.Combobox(row,textvariable=self.k,values=['1','3','5','7','9'],width=6,state='readonly').pack(side='left',padx=8)
        ttk.Button(row,text='训练并评估',command=lambda:self.guarded(self.train)).pack(side='left',padx=5)
        ttk.Button(row,text='保存模型',command=lambda:self.guarded(self.save_model)).pack(side='left',padx=5)
        ttk.Button(row,text='加载模型',command=lambda:self.guarded(self.load_model)).pack(side='left',padx=5)
        ttk.Label(f,textvariable=self.model_status).pack(anchor='w',pady=4)
        ttk.Label(f,textvariable=self.eval_text,font=('TkDefaultFont',13,'bold'),wraplength=760).pack(anchor='w',pady=10)
        ttk.Label(f,text='混淆矩阵：行是实际标签，列是预测标签。对角线为正确预测。').pack(anchor='w',pady=4)
        self.matrix=ttk.Treeview(f,columns=('actual',*LABELS),show='headings',height=3)
        for c in ('actual',*LABELS):
            self.matrix.heading(c,text='实际 / 预测' if c=='actual' else NAMES[c]); self.matrix.column(c,anchor='center',width=120)
        self.matrix.pack(fill='x')
        ttk.Label(f,text='错误样本（测试集）').pack(anchor='w',pady=(14,5))
        self.error_list=ttk.Treeview(f,columns=('adc','actual','predicted'),show='headings',height=5)
        for c,t in [('adc','ADC'),('actual','真实标签'),('predicted','预测标签')]:
            self.error_list.heading(c,text=t); self.error_list.column(c,anchor='center',width=150)
        self.error_list.pack(fill='both',expand=True)
        ttk.Label(f,text='约80%训练、20%测试；相同 ADC 值不会跨两个集合。测试结果只代表本次数据。',wraplength=740).pack(anchor='w',pady=6)

    def train(self):
        train,test=split_data(self.rows)
        model=KNN(int(self.k.get())).fit(train)
        correct,total,matrix,errors=evaluate(model,test)
        self.model=model
        self.model_status.set(f'当前模型：K={model.k}，已记住 {len(train)} 条训练样本')
        self.eval_text.set(f'训练 {len(train)} 条 | 测试 {total} 条 | 准确率 {correct}/{total} = {correct/total:.1%}')
        self.matrix.delete(*self.matrix.get_children())
        for c,row in zip(LABELS,matrix): self.matrix.insert('','end',values=(NAMES[c],*row))
        self.error_list.delete(*self.error_list.get_children())
        for adc,a,p in errors: self.error_list.insert('','end',values=(adc,NAMES[a],NAMES[p]))
        self.status.set('训练与独立测试完成。切换预测页，尝试模型未见过的数值。')
        self.update_prediction()

    def save_model(self):
        if not self.model: raise ValueError('请先训练模型。')
        if MODEL.exists() and not messagebox.askyesno('覆盖确认','覆盖 knn_model.json？'): return
        self.model.save(MODEL); self.status.set('模型已保存 '+str(MODEL))

    def load_model(self):
        path=filedialog.askopenfilename(initialdir=BASE,filetypes=[('KNN JSON 模型','*.json')])
        if not path: return
        self.model=KNN.load(path); self.k.set(str(self.model.k)); self.model_status.set(f'已加载 K={self.model.k} 模型，训练样本 {len(self.model.rows)} 条')
        self.eval_text.set('已加载模型；未对当前工作区数据重新评估。')
        self.matrix.delete(*self.matrix.get_children()); self.error_list.delete(*self.error_list.get_children())
        self.update_prediction(); self.status.set('模型已加载。')

    def build_predict(self):
        f=self.predict_tab; self.slider(f)
        row=ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row,text='精确输入 ADC：').pack(side='left')
        ttk.Entry(row,textvariable=self.input_value,width=10).pack(side='left')
        ttk.Button(row,text='预测',command=lambda:self.guarded(self.exact)).pack(side='left',padx=5)
        for value in [350,1250,2048,2700,3800]: ttk.Button(row,text=str(value),width=6,command=lambda v=value:self.set_adc(v)).pack(side='left',padx=2)
        row=ttk.Frame(f); row.pack(fill='x',pady=8)
        self.robot=tk.Canvas(row,width=230,height=210,bg='#f8fafc',highlightthickness=0)
        self.robot.pack(side='left')
        panel=ttk.Frame(row,padding=(16,8)); panel.pack(side='left',fill='both',expand=True)
        ttk.Label(panel,text='KNN 预测结果',font=('TkDefaultFont',12,'bold')).pack(anchor='w')
        ttk.Label(panel,textvariable=self.result,font=('TkDefaultFont',17,'bold'),wraplength=410).pack(anchor='w',pady=10)
        ttk.Label(panel,textvariable=self.vote_text,wraplength=410).pack(anchor='w')
        ttk.Label(panel,textvariable=self.rule,wraplength=410).pack(anchor='w',pady=8)
        ttk.Label(f,text='最近邻明细（距离 = |当前ADC − 样本ADC|）').pack(anchor='w')
        self.neighbors=ttk.Treeview(f,columns=('adc','label','distance'),show='headings',height=5)
        for c,t in [('adc','邻居 ADC'),('label','邻居标签'),('distance','距离')]:
            self.neighbors.heading(c,text=t); self.neighbors.column(c,anchor='center',width=140)
        self.neighbors.pack(fill='both',expand=True,pady=4)
        ttk.Label(f,text='投票占比不是模型校准后的概率。比较固定规则与模型输出，尤其关注边界数值。',wraplength=740).pack(anchor='w',pady=5)

    def exact(self): self.set_adc(int(self.input_value.get()))
    def set_adc(self,v):
        if not 0<=v<=4095: raise ValueError('ADC 范围为 0～4095。')
        self.adc.set(v); self.update_prediction()

    def update_prediction(self):
        if not hasattr(self,'robot'): return
        adc=self.adc.get(); self.input_value.set(str(adc)); self.neighbors.delete(*self.neighbors.get_children())
        rule='low' if adc<1365 else 'medium' if adc<2730 else 'high'
        self.rule.set(f'固定阈值规则（1365、2730）：{NAMES[rule]}')
        c=None
        if self.model:
            c,votes,neighbors=self.model.predict(adc)
            self.result.set(f'{NAMES[c]} ({c})')
            self.vote_text.set('邻居投票：'+' / '.join(f'{NAMES[l]} {votes[l]}' for l in LABELS)+f'\n获胜票数占比：{votes[c]}/{self.model.k} = {votes[c]/self.model.k:.0%}')
            for x,l in neighbors: self.neighbors.insert('','end',values=(x,NAMES[l],abs(x-adc)))
        else:
            self.result.set('请先训练或加载模型'); self.vote_text.set('')
        can=self.robot; can.delete('all'); color=COLORS[c] if c else '#94a3b8'
        can.create_rectangle(28,15,202,189,fill='#334155',outline='#64748b',width=2)
        for y in range(30,181,12):
            can.create_rectangle(21,y,28,y+4,fill='#c4a35a',outline=''); can.create_rectangle(202,y,209,y+4,fill='#c4a35a',outline='')
        can.create_rectangle(50,30,180,110,fill='#0f172a',outline='')
        can.create_text(115,48,text='ESP32-S3 / SIM',fill='#94a3b8')
        can.create_text(115,70,text=f'ADC {adc}',fill='#67e8f9',font=('TkDefaultFont',14,'bold'))
        can.create_text(115,91,text=NAMES[c] if c else '等待模型',fill='white')
        can.create_oval(95,123,135,163,fill=color,outline='white',width=2)
        can.create_text(115,176,text='虚拟 RGB',fill='white')


def main():
    root=tk.Tk()
    try: lab=Lab(root)
    except (ValueError,OSError) as exc:
        messagebox.showerror('启动失败',str(exc)); root.destroy(); return
    root.mainloop()


if __name__ == "__main__":
    from .__main__ import main as launch
    raise SystemExit(launch(['knn']))
