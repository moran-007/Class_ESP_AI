"""Hardware learning workbench; actual IO belongs to the shared HardwarePanel."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from ai_robot import hardware_learning as learning
from ai_robot.agent import parse, render
from ai_robot.learning import knn
from .workspace import Workspace


class App:
    def __init__(self, root):
        self.root = root
        self.workspace = Workspace.from_environment('hardware')
        self.rows, self.records, self.evidence = [], [], []
        self.model = self.sound_model = self.audio = self.current = None
        self.evidence_report = None
        self.rows_source = None
        self.adc_source, self.audio_source = '模拟/手动ADC', '未声明'
        self.revision = 0
        self.virtual_state = dict(light='off', servo=90, text='AI Maker', face='neutral', tone=None)
        self.adc = tk.IntVar(value=2048)
        self.label, self.k = tk.StringVar(value='medium'), tk.StringVar(value='3')
        self.action_kind, self.action_value = tk.StringVar(value='light'), tk.StringVar(value='blue')
        self.status = tk.StringVar(value='默认模拟。先准备证据、生成建议，再单独预览和确认真实动作。')
        self.result = tk.StringVar(value='当前没有动作建议')
        self.data_summary = tk.StringVar(value='当前没有ADC样本')
        self.sound_summary = tk.StringVar(value='当前没有声音模型或音频')
        self.evidence_summary = tk.StringVar(value='静态报告不等于实时感知；来源与时间声明未验证。')
        root.title('AI 小创客 · 学习与硬件协同实验室')
        root.geometry('1050x790')
        root.minsize(880, 690)
        outer = ttk.Frame(root, padding=12)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='AI Maker | 从模型证据到硬件动作', font=('TkDefaultFont', 19, 'bold')).pack(anchor='w')
        ttk.Label(outer, text='采集／导入 → 预测与拒识 → 人工选择建议 → 虚拟观察 → 单独确认真实动作',
                  wraplength=1000).pack(anchor='w', pady=(4, 8))
        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill='both', expand=True)
        self.adc_tab, self.evidence_tab, self.sound_tab, self.action_tab, self.log_tab = [
            ttk.Frame(self.tabs, padding=12) for _ in range(5)]
        for tab, title in ((self.adc_tab, '01 ADC与KNN'), (self.evidence_tab, '02 静态视觉／多模态证据'),
                           (self.sound_tab, '03 声音建议'), (self.action_tab, '04 动作与虚拟设备'),
                           (self.log_tab, '05 回执与人工观察')):
            self.tabs.add(tab, text=title)
        self.build_adc()
        self.build_evidence()
        self.build_sound()
        self.build_action()
        self.build_log()
        ttk.Label(outer, textvariable=self.status, wraplength=1000).pack(fill='x', pady=6)
        self.adc.trace_add('write', self.adc_changed)
        self.action_kind.trace_add('write', self.change_action_kind)
        self.action_value.trace_add('write', lambda *_: self.invalidate())
        self.draw_virtual()

    def guarded(self, fn):
        try:
            return fn()
        except (ValueError, OSError, ImportError, tk.TclError) as failure:
            self.status.set(str(failure))
            messagebox.showerror('操作未完成', str(failure), parent=self.root)

    def buttons(self, parent, items):
        row = ttk.Frame(parent)
        row.pack(fill='x', pady=5)
        for title, fn in items:
            ttk.Button(row, text=title, command=lambda fn=fn: self.guarded(fn)).pack(side='left', padx=(0, 6))
        return row

    def invalidate(self):
        self.revision += 1
        self.current = None
        if hasattr(self, 'result'):
            self.result.set('输入或选择已变化，请重新生成／选择当前建议。')

    def adc_changed(self, *_):
        self.adc_source = '模拟/手动ADC'
        self.invalidate()

    def set_adc(self, value):
        if type(value) is not int or not 0 <= value <= 4095:
            raise ValueError('ADC必须为0～4095整数')
        self.adc.set(value)
        self.adc_source = '真实ESP32ADC（命令回执，实物效果未验证）'
        self.invalidate()
        self.status.set(f'已带入本次真实ADC={value}；不会自动发送动作。')
        self.record('adc_received', dict(value=value, source=self.adc_source))

    def build_adc(self):
        tab = self.adc_tab
        ttk.Label(tab, text='模拟数据与真实采集分别训练；相同ADC值不会分到训练集和测试集两侧。').pack(anchor='w')
        tk.Scale(tab, from_=0, to=4095, orient='horizontal', variable=self.adc).pack(fill='x', pady=5)
        row = ttk.Frame(tab)
        row.pack(fill='x')
        for label in knn.LABELS:
            ttk.Radiobutton(row, text=knn.NAMES[label], variable=self.label, value=label).pack(side='left', padx=6)
        ttk.Label(row, text='K（奇数）').pack(side='left', padx=(20, 4))
        ttk.Entry(row, textvariable=self.k, width=6).pack(side='left')
        self.buttons(tab, [('添加当前样本', self.collect), ('模拟60条数据', self.demo),
                           ('清空工作区样本', self.clear_rows), ('导入ADC CSV', self.load_rows),
                           ('保存ADC CSV', self.save_rows)])
        self.buttons(tab, [('训练并独立测试', self.train), ('加载ADC模型', self.load_model),
                           ('保存ADC模型', self.save_model), ('生成当前ADC建议', self.predict_adc)])
        ttk.Label(tab, textvariable=self.data_summary, wraplength=950).pack(anchor='w', pady=6)
        self.data_table = ttk.Treeview(tab, columns=('adc', 'label'), show='headings', height=9)
        self.data_table.heading('adc', text='ADC')
        self.data_table.heading('label', text='人工标签')
        self.data_table.pack(fill='both', expand=True)
        ttk.Label(tab, text='投票至少2/3且最近ADC距离≤500才提供建议；阈值是教学起点，不能保证未知输入安全。',
                  wraplength=950).pack(anchor='w', pady=8)

    def refresh_rows(self):
        self.data_table.delete(*self.data_table.get_children())
        for adc, label in self.rows[-500:]:
            self.data_table.insert('', 'end', values=(adc, label))
        self.data_summary.set(f'{self.rows_source or "尚无来源"}：{len(self.rows)}条；当前只显示最后500条。')

    def collect(self):
        source = '真实ADC' if self.adc_source.startswith('真实') else '模拟'
        if self.rows_source is not None and self.rows_source != source:
            raise ValueError('请清空当前样本后再换采集来源，不混合模拟与真实／外部声明数据。')
        rows = knn.validate([(self.adc.get(), self.label.get())])
        if len(self.rows) >= learning.MAX_HARDWARE_SAMPLES:
            raise ValueError('最多5000条样本')
        self.rows.extend(rows)
        self.rows_source, self.model = source, None
        self.invalidate()
        self.refresh_rows()

    def demo(self):
        if self.rows and not messagebox.askyesno('替换当前样本', '用模拟数据替换当前工作区样本？磁盘文件保留。', parent=self.root):
            return
        self.rows, self.rows_source, self.model = knn.demo_rows(), '模拟', None
        self.invalidate()
        self.refresh_rows()

    def clear_rows(self):
        if not messagebox.askyesno('清空当前样本', '清空当前内存样本？磁盘文件保留。', parent=self.root):
            return
        self.rows, self.rows_source, self.model = [], None, None
        self.invalidate()
        self.refresh_rows()

    def load_rows(self):
        path = filedialog.askopenfilename(initialdir=self.workspace.path, filetypes=[('ADC CSV', '*.csv')])
        if not path:
            return
        rows = knn.load_csv(path)
        if len(rows) > learning.MAX_HARDWARE_SAMPLES:
            raise ValueError('硬件教学最多5000条ADC样本')
        if self.rows and not messagebox.askyesno('替换当前样本', '用导入数据替换当前工作区样本？', parent=self.root):
            return
        self.rows, self.rows_source, self.model = rows, '外部CSV，来源未验证', None
        self.invalidate()
        self.refresh_rows()

    def save_rows(self):
        if not self.rows:
            raise ValueError('当前没有ADC样本')
        path = filedialog.asksaveasfilename(initialdir=self.workspace.path, defaultextension='.csv', filetypes=[('CSV', '*.csv')])
        if path:
            knn.save_csv(path, self.rows)

    def train(self):
        model, report = learning.train_adc(self.rows, int(self.k.get()))
        self.invalidate()
        self.model = model
        self.data_summary.set(f'{self.rows_source}；训练{report["train_count"]}，测试{report["total"]}，正确{report["correct"]}。')
        self.record('adc_training', dict(report, source=self.rows_source))

    def load_model(self):
        path = filedialog.askopenfilename(initialdir=self.workspace.path, filetypes=[('ADC KNN', '*.json')])
        if path:
            model = learning.load_adc(path)
            self.invalidate()
            self.model = model
            self.status.set('ADC模型已加载；来源由操作者声明，软件未验证。')

    def save_model(self):
        if self.model is None:
            raise ValueError('先训练或加载ADC模型')
        path = filedialog.asksaveasfilename(initialdir=self.workspace.path, defaultextension='.json', filetypes=[('JSON', '*.json')])
        if path:
            self.model.save(path)

    def show_suggestion(self, suggestion):
        self.invalidate()
        self.current = deepcopy(suggestion)
        self.result.set(('可预览建议' if suggestion['accepted'] else '拒识：' + suggestion['reason']) +
                        f' ｜ {suggestion["kind"]} / {suggestion["label"]} / {suggestion["source"]}')
        self.record('suggestion', suggestion)

    def predict_adc(self):
        if self.model is None:
            raise ValueError('先训练或加载ADC模型')
        self.show_suggestion(learning.adc_action(self.model, self.adc.get(), source=self.adc_source))

    def build_evidence(self):
        tab = self.evidence_tab
        ttk.Label(tab, text='导入视觉/多模态JSON只生成静态建议；盒子坐标重新计算左右区，文件命令不被执行。',
                  wraplength=950).pack(anchor='w')
        self.buttons(tab, [('导入静态证据JSON', self.load_evidence), ('选中项作为当前建议', self.choose_evidence)])
        ttk.Label(tab, textvariable=self.evidence_summary, wraplength=950).pack(anchor='w', pady=5)
        self.evidence_list = tk.Listbox(tab, height=12, exportselection=False)
        self.evidence_list.pack(fill='both', expand=True)
        self.evidence_details = tk.Text(tab, height=7, wrap='word', state='disabled')
        self.evidence_details.pack(fill='x', pady=5)
        self.evidence_list.bind('<<ListboxSelect>>', lambda *_: self.invalidate())

    def load_evidence(self):
        path = filedialog.askopenfilename(initialdir=self.workspace.path, filetypes=[('静态报告', '*.json')])
        if path:
            self.load_evidence_path(path)

    def load_evidence_path(self, path):
        report = learning.import_evidence(path)
        self.invalidate()
        self.evidence_report, self.evidence = report, report['suggestions']
        self.evidence_list.delete(0, 'end')
        for item in self.evidence:
            status = '建议' if item['accepted'] else '拒识'
            self.evidence_list.insert('end', f'{status} ｜ {item["kind"]} {item["label"]} ｜ {item["declared_source"]}')
        self.evidence_summary.set(f'静态未验证报告：{len(self.evidence)}项；导入时间 {report["imported_at"]}，不作为捕获时间。')
        self.evidence_details.configure(state='normal')
        self.evidence_details.delete('1.0', 'end')
        self.evidence_details.insert('1.0', json.dumps({key: value for key, value in report.items() if key != 'suggestions'}, ensure_ascii=False, indent=2))
        self.evidence_details.configure(state='disabled')
        self.record('static_evidence_import', {key: value for key, value in report.items() if key != 'suggestions'})

    def choose_evidence(self):
        selection = self.evidence_list.curselection()
        if not selection:
            raise ValueError('先在列表中选择一条证据')
        self.select_evidence(selection[0])

    def select_evidence(self, index):
        if type(index) is not int or not 0 <= index < len(self.evidence):
            raise ValueError('证据选择无效')
        self.show_suggestion(self.evidence[index])

    def build_sound(self):
        tab = self.sound_tab
        ttk.Label(tab, text='复用声音实验的11特征KNN；通过协同窗口录音2秒，或显式导入WAV／合成音频。',
                  wraplength=950).pack(anchor='w')
        self.buttons(tab, [('加载声音模型JSON', self.load_sound_model), ('导入WAV', self.load_wav),
                           ('合成拍手声', lambda: self.synthetic_audio('clap')),
                           ('合成敲桌声', lambda: self.synthetic_audio('knock')),
                           ('合成环境声', lambda: self.synthetic_audio('noise'))])
        self.buttons(tab, [('生成当前声音建议', self.predict_sound)])
        ttk.Label(tab, textvariable=self.sound_summary, wraplength=950).pack(anchor='w', pady=10)
        ttk.Label(tab, text='投票至少2/3且标准化最近距离≤5；静音拒识。合成数据不证明真实麦克风效果。',
                  wraplength=950).pack(anchor='w')

    def load_sound_model(self):
        from ai_robot.learning.sound import KNN
        path = filedialog.askopenfilename(initialdir=self.workspace.path, filetypes=[('声音KNN JSON', '*.json')])
        if path:
            model = KNN.load(path)
            self.invalidate()
            self.sound_model = model
            self.sound_summary.set(f'已加载声音模型，{len(model.X)}条训练；模型来源未验证。')

    def set_audio(self, samples, source='operator_declared'):
        from ai_robot.learning.sound import normalize_audio
        audio = normalize_audio(samples)
        self.invalidate()
        self.audio, self.audio_source = audio.copy(), source
        self.sound_summary.set(f'当前音频：{source}，归一化2秒；尚未生成建议。')
        self.record('audio_received', dict(source=source, seconds=2))

    def receive_audio_clip(self, clip):
        from ai_robot.learning.sound import from_audio_clip
        self.set_audio(from_audio_clip(clip), '真实ESP32麦克风（本地，实物效果未验证）')

    def load_wav(self):
        from ai_robot.learning.sound import load_wav
        path = filedialog.askopenfilename(initialdir=self.workspace.path, filetypes=[('WAV', '*.wav')])
        if path:
            self.set_audio(load_wav(path), '外部WAV，来源未验证')

    def synthetic_audio(self, label):
        from ai_robot.learning.sound import synth
        self.set_audio(synth(label), '模拟/' + label)

    def predict_sound(self):
        if self.sound_model is None or self.audio is None:
            raise ValueError('先加载声音模型并准备当前音频')
        self.show_suggestion(learning.sound_action(self.sound_model, self.audio, source=self.audio_source))

    def build_action(self):
        tab = self.action_tab
        ttk.Label(tab, textvariable=self.result, wraplength=950).pack(anchor='w', pady=8)
        ttk.Label(tab, text='手工动作：light颜色；servo角度30～150；show_text文字≤40字；face表情；read_sensor读取ADC。',
                  wraplength=950).pack(anchor='w')
        row = ttk.Frame(tab)
        row.pack(fill='x', pady=5)
        ttk.Combobox(row, textvariable=self.action_kind,
                     values=('light', 'servo', 'show_text', 'face', 'read_sensor', 'tone'),
                     state='readonly', width=16).pack(side='left')
        ttk.Entry(row, textvariable=self.action_value, width=35).pack(side='left', padx=6)
        self.buttons(tab, [('生成手工建议', self.preview_manual), ('仅应用到虚拟设备', self.simulate)])
        ttk.Label(tab, text='tone仅虚拟演示（200～1000Hz），没有真实音频动作接口。真实操作使用下方统一协同窗口。',
                  wraplength=950).pack(anchor='w', pady=4)
        self.canvas = tk.Canvas(tab, height=200, bg='#f0f5fa', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True, pady=8)

    def change_action_kind(self, *_):
        defaults = {'light': 'blue', 'servo': '90', 'face': 'happy',
                    'show_text': '你好', 'read_sensor': '', 'tone': '440'}
        self.action_value.set(defaults.get(self.action_kind.get(), ''))
        self.invalidate()

    def preview_manual(self):
        kind, value = self.action_kind.get(), self.action_value.get()
        if kind == 'tone':
            frequency = int(value)
            if not 200 <= frequency <= 1000:
                raise ValueError('虚拟音调须为200～1000Hz')
            self.show_suggestion(dict(kind='tone', label=f'{frequency}Hz', accepted=False,
                source='simulated', action=None, plan=None, reason='音调仅虚拟演示，没有真实动作接口',
                virtual_tone=frequency, physical_verified=False))
            return
        if kind == 'light':
            action = dict(action=kind, color=value)
        elif kind == 'servo':
            action = dict(action=kind, angle=int(value))
        elif kind == 'face':
            action = dict(action=kind, expression=value)
        elif kind == 'show_text':
            action = dict(action=kind, text=value)
        elif kind == 'read_sensor':
            action = dict(action=kind)
        else:
            raise ValueError('未知动作')
        plan = parse(render(dict(reply='本人填写的手工教学动作，待确认。', actions=[action])))
        self.show_suggestion(dict(kind='manual', label=kind, accepted=True, source='operator_declared',
                                 action=action, plan=plan, reason='', physical_verified=False))

    def hardware_plan(self):
        if self.current is None or not self.current.get('accepted') or self.current.get('plan') is None:
            raise ValueError('先显式生成／选择一条通过拒识的当前建议；音调只支持虚拟演示。')
        # Re-parse a defensive copy; reports never grant extra tools or pins.
        return parse(render(self.current['plan']))

    def hardware_context(self):
        return (self.revision, id(self.model), id(self.sound_model), id(self.audio),
                self.adc.get(), self.adc_source, self.audio_source,
                json.dumps(self.current, ensure_ascii=False, sort_keys=True, allow_nan=False))

    def hardware_finished(self):
        self.invalidate()
        self.record('hardware_receipt', dict(source='shared_hardware_panel',
            note='详细命令回执在协同窗口；实物效果未验证，当前建议已消费。'))
        self.status.set('协同窗口已收到命令回执；当前建议已消费，请本人观察实物。')

    def simulate(self):
        if self.current is not None and self.current.get('virtual_tone') is not None:
            self.virtual_state['tone'] = self.current['virtual_tone']
        else:
            for action in self.hardware_plan()['actions']:
                kind = action['action']
                if kind == 'light':
                    self.virtual_state['light'] = action['color']
                elif kind == 'servo':
                    self.virtual_state['servo'] = action['angle']
                elif kind == 'show_text':
                    self.virtual_state['text'] = action['text']
                elif kind == 'face':
                    self.virtual_state['face'] = action['expression']
                elif kind == 'read_sensor':
                    self.record('virtual_adc', dict(value=self.adc.get(), source='simulated'))
        self.record('virtual_execution', dict(source='simulated', state=deepcopy(self.virtual_state)))
        self.draw_virtual()
        self.status.set('虚拟状态已更新；真实设备没有因本按钮执行动作。')

    def draw_virtual(self):
        self.canvas.delete('all')
        state = self.virtual_state
        color = {'off': '#cbd5e1'}.get(state['light'], state['light'])
        self.canvas.create_oval(35, 40, 125, 130, fill=color, outline='#64748b')
        self.canvas.create_text(180, 40, anchor='w', text=f'虚拟舵机：{state["servo"]}°  ｜ 表情：{state["face"]}')
        self.canvas.create_text(180, 85, anchor='w', text='虚拟屏幕：' + state['text'])
        self.canvas.create_text(180, 130, anchor='w', text=f'虚拟音调：{state["tone"]}  ｜ 实物效果未验证')

    def build_log(self):
        tab = self.log_tab
        ttk.Label(tab, text='命令回执在共享协同窗口。下方只保存实验日志与独立的人工观察声明。',
                  wraplength=950).pack(anchor='w')
        self.buttons(tab, [('记录人工观察', self.observe), ('导出本地记录JSON', self.export_records)])
        self.log_box = tk.Text(tab, wrap='word', state='disabled', height=18)
        self.log_box.pack(fill='both', expand=True)

    def record(self, kind, data):
        entry = dict(time=datetime.now(timezone.utc).isoformat(), kind=kind,
                     data=deepcopy(data), physical_verified=False)
        self.records.append(entry)
        # Keep classroom sessions bounded without recording raw audio or secrets.
        del self.records[:-5000]
        if hasattr(self, 'log_box'):
            self.log_box.configure(state='normal')
            self.log_box.insert('end', json.dumps(entry, ensure_ascii=False, allow_nan=False) + '\n')
            self.log_box.see('end')
            self.log_box.configure(state='disabled')

    def record_observation(self, text, *, confirmed=False):
        if type(confirmed) is not bool or not confirmed:
            raise ValueError('人工观察记录需本人明确确认')
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 500:
            raise ValueError('观察说明须为1～500字符')
        self.record('manual_observation', dict(text=text.strip(), source='operator_declared',
                                             operator_confirmed=True, independently_verified=False))

    def observe(self):
        text = simpledialog.askstring('人工观察（独立声明）', '请描述本人看到的效果；这不会把命令回执改为实物验收通过。', parent=self.root)
        if text:
            self.record_observation(text, confirmed=True)

    def export_records(self):
        path = filedialog.asksaveasfilename(initialdir=self.workspace.path, defaultextension='.json', filetypes=[('JSON', '*.json')])
        if path:
            with open(path, 'w', encoding='utf-8') as output:
                json.dump(dict(schema_version=1, records=self.records, physical_verified=False),
                          output, ensure_ascii=False, indent=2, allow_nan=False)
