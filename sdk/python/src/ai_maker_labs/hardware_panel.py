"""Explicit classroom hardware controls; no automatic model-to-device callback."""

import json
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from .hardware import HardwareConfig, HardwareConnection


class HardwarePanel:
    def __init__(self, app, *, plan_provider=None, context_provider=None,
                 adc_receiver=None, audio_receiver=None, text_provider=None,
                 executed=None, action_title='预览并发送当前计划'):
        self.app, self.root = app, app.root
        self.link = HardwareConnection()
        self.plan_provider, self.context_provider = plan_provider, context_provider
        self.adc_receiver, self.audio_receiver, self.text_provider = adc_receiver, audio_receiver, text_provider
        self.executed = executed
        self.events = queue.Queue()
        self.busy, self.alive = False, True
        self.window = tk.Toplevel(self.root)
        self.window.transient(self.root)
        self.window.title('AI小创客 · 软硬件协同（单独启用）')
        self.window.geometry('820x740')
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        frame = ttk.Frame(self.window, padding=12)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='默认仍是模拟。确认本板接线和供电后连接；连接会接管当前板端运行流程。', wraplength=780).pack(anchor='w')
        ttk.Label(frame, text='只设置本次会话映射，不保存Program。回执不是实物确认；教师启用流程不是账号权限系统。', wraplength=780).pack(anchor='w', pady=(3,8))
        config = ttk.LabelFrame(frame, text='教师核验的接线与范围', padding=8)
        config.pack(fill='x')
        self.port = tk.StringVar(value='')
        self.adc = tk.StringVar(value='')
        self.servo = tk.StringVar(value='')
        self.minimum, self.maximum = tk.StringVar(value='30'), tk.StringVar(value='150')
        self.brightness = tk.StringVar(value='16')
        fields = [('串口', self.port), ('ADC GPIO（留空不用）', self.adc), ('舵机GPIO（留空不用）', self.servo),
                  ('舵机最小角度', self.minimum), ('舵机最大角度', self.maximum), ('RGB亮度0～32', self.brightness)]
        for i, (label, variable) in enumerate(fields):
            row, column = divmod(i, 3)
            ttk.Label(config, text=label).grid(row=row*2, column=column, sticky='w', padx=4)
            ttk.Entry(config, textvariable=variable, width=25).grid(row=row*2+1, column=column, sticky='ew', padx=4, pady=(0,5))
            config.columnconfigure(column, weight=1)
        self.screen_enabled, self.audio_enabled = tk.BooleanVar(), tk.BooleanVar()
        ttk.Checkbutton(config, text='启用真实屏幕（先填写本板set参数JSON）', variable=self.screen_enabled).grid(row=4,column=0,columnspan=3,sticky='w')
        self.screen = tk.Text(config, height=2, wrap='word')
        self.screen.grid(row=5,column=0,columnspan=3,sticky='ew')
        self.screen.insert('1.0', '{}')
        ttk.Checkbutton(config, text='启用板端音频（先填写本板set参数JSON）', variable=self.audio_enabled).grid(row=6,column=0,columnspan=3,sticky='w')
        self.audio = tk.Text(config, height=2, wrap='word')
        self.audio.grid(row=7,column=0,columnspan=3,sticky='ew')
        self.audio.insert('1.0', '{}')
        row = ttk.Frame(frame)
        row.pack(fill='x', pady=7)
        self.connect_button = ttk.Button(row, text='连接本板', command=self.connect)
        self.connect_button.pack(side='left')
        self.disconnect_button = ttk.Button(row, text='断开并释放本会话', command=self.disconnect)
        self.disconnect_button.pack(side='left', padx=5)
        if adc_receiver is not None:
            ttk.Button(row, text='读取真实ADC到实验', command=self.read_adc).pack(side='left', padx=5)
        if audio_receiver is not None:
            ttk.Button(row, text='板端录音2秒到实验', command=self.record_audio).pack(side='left', padx=5)
        self.display_text = tk.StringVar(value='你好')
        if text_provider is not None:
            row = ttk.Frame(frame)
            row.pack(fill='x')
            ttk.Button(row, text='取选中文字／当前回答', command=self.load_text).pack(side='left')
            ttk.Entry(row, textvariable=self.display_text).pack(side='left',fill='x',expand=True,padx=5)
            self.display_text.trace_add('write', lambda *_: self.link.invalidate())
        if plan_provider is not None or text_provider is not None:
            ttk.Button(frame, text=action_title, command=self.prepare_action).pack(anchor='w', pady=5)
        self.status = tk.StringVar(value='模拟状态：尚未连接；修改接线参数后须断开再连接。')
        ttk.Label(frame, textvariable=self.status, wraplength=780).pack(fill='x', pady=5)
        self.log = tk.Text(frame, height=9, wrap='word', state='disabled')
        self.log.pack(fill='both',expand=True)
        self.window.after(80, self.poll)

    @staticmethod
    def optional_int(value):
        return None if not value.strip() else int(value)

    def config(self):
        return HardwareConfig(port=self.port.get(), adc_pin=self.optional_int(self.adc.get()),
                              servo_pin=self.optional_int(self.servo.get()),
                              servo_min_angle=int(self.minimum.get()), servo_max_angle=int(self.maximum.get()),
                              brightness=int(self.brightness.get()),
                              screen_config=json.loads(self.screen.get('1.0','end-1c')) if self.screen_enabled.get() else None,
                              audio_config=json.loads(self.audio.get('1.0','end-1c')) if self.audio_enabled.get() else None)

    def write(self, value):
        self.log.configure(state='normal')
        self.log.insert('end', value + '\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def error(self, failure):
        self.status.set(str(failure))
        self.write('未完成：' + str(failure))

    def start(self, work, done):
        if self.busy:
            self.status.set('上一硬件操作尚未结束，请等待。')
            return
        self.busy = True
        generation = self.link.generation
        def worker():
            try:
                self.events.put((generation, done, work(), None))
            except Exception as failure:
                self.events.put((generation, done, None, str(failure)))
        threading.Thread(target=worker, name='ai-maker-hardware-operation',daemon=False).start()

    def poll(self):
        if not self.alive:
            return
        if getattr(self,'_release_was_pending',False) and not self.link.releasing:
            self._release_was_pending = False
            if self.link.release_error is None:
                self.status.set('本会话释放完成；旧结果与计划失效，可核验参数后重新连接。')
        unavailable = self.busy or self.link.connected or self.link.connecting or self.link.releasing
        self.connect_button.configure(state='disabled' if unavailable else 'normal')
        self.disconnect_button.configure(state='disabled' if self.link.releasing else 'normal')
        if not self.link.releasing and self.link.release_error is not None:
            if getattr(self,'_shown_release_error',None) is not self.link.release_error:
                self._shown_release_error = self.link.release_error
                self.error(self.link.release_error)
        try:
            while True:
                generation, done, value, failure = self.events.get_nowait()
                self.busy = False
                # Connect intentionally changes generation. Its callback validates state itself.
                if generation != self.link.generation and done != self.connected:
                    self.write('已丢弃断开或重配之前的硬件返回；不会触发新动作。')
                    continue
                if failure is not None:
                    self.error(failure)
                else:
                    try:
                        done(value)
                    except Exception as failure:
                        self.error(failure)
        except queue.Empty:
            pass
        self.window.after(80, self.poll)

    def connected(self, info):
        if not self.link.connected:
            return
        self.status.set('已连接；仅本次会话配置。修改参数请先断开。')
        self.write('固件：' + str(info.get('firmware_version','未知')) + '；实物确认仍待本人观察。')

    def connect(self):
        try:
            config = self.config()
            config.validate()
            if not messagebox.askyesno('连接并接管设备', '已核对本板串口、引脚、供电与共地？连接会停止当前固化控制，且按勾选配置初始化外设。', parent=self.window):
                return
            generation = self.link.generation
            self.start(lambda: self.link.connect(config,expected_generation=generation), self.connected)
        except Exception as failure:
            self.error(failure)

    def disconnect(self):
        try:
            self.link.begin_disconnect()
            self._release_was_pending = True
            self.connect_button.configure(state='disabled')
            self.disconnect_button.configure(state='disabled')
            self.status.set('旧结果和计划已失效；后台正在释放本会话，请等待后再连接。')
        except Exception as failure:
            self.error(failure)

    def read_adc(self):
        self.start(self.link.read_adc, lambda value: (self.adc_receiver(value), self.write(f'真实ADC：{value}')))

    def record_audio(self):
        if not messagebox.askyesno('本地录音确认', '已征得在场人员同意？只录2秒并带入本地实验，不自动保存或上传。', parent=self.window):
            return
        self.start(lambda: self.link.record_audio(2), lambda clip: (self.audio_receiver(clip), self.write('板端2秒录音已带入；尚未上传。')))

    def load_text(self):
        try:
            self.display_text.set(self.text_provider())
        except Exception as failure:
            self.error(failure)

    def plan(self):
        if self.text_provider is not None:
            return {'reply':'写入本人确认的文字','actions':[{'action':'show_text','text':self.display_text.get()}]}
        return self.plan_provider()

    def context(self):
        return self.context_provider() if self.context_provider is not None else self.display_text.get()

    def prepare_action(self):
        try:
            plan, context = self.plan(), self.context()
            def unchanged():
                if self.context() != context or self.plan() != plan:
                    self.link.invalidate()
                    raise ValueError('实验数据、任务或计划已变化，请重新预览')
            def prepared(ticket):
                unchanged()
                preview = json.dumps(plan,ensure_ascii=False,indent=2) if isinstance(plan,dict) else plan
                self.write('硬件整批校验通过，待本人确认：\n' + preview)
                if not messagebox.askyesno('确认真实硬件动作', '以下动作将操作真实设备，不能保证机械回滚：\n'+preview[:1500], parent=self.window):
                    self.link.invalidate()
                    return
                # A modal Tk dialog runs a nested event loop. Recording/model
                # callbacks can change the experiment while confirmation is open.
                unchanged()
                self.start(lambda: self.link.execute_prepared(ticket, confirmed=True), self.report)
            self.start(lambda: self.link.prepare(plan), prepared)
        except Exception as failure:
            self.error(failure)

    def report(self, report):
        data = report.to_dict()
        self.write(json.dumps(data, ensure_ascii=False, indent=2))
        self.status.set('真实命令执行报告已记录；请本人观察效果，回执不等于实物验收。')
        if self.executed is not None:
            self.executed()

    def close(self):
        self.alive = False
        try:
            self.link.begin_disconnect()
        except Exception as failure:
            self.error(failure)
        if self.window.winfo_exists():
            self.window.destroy()
