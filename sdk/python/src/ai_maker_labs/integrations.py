"""Each experiment shares the SDK connection panel and keeps a deliberate action step."""

import tkinter as tk
from tkinter import ttk

from .hardware_panel import HardwarePanel


def light_plan(color):
    return {'reply':'将当前分类按已公布规则映射到灯光','actions':[{'action':'light','color':color}]}


def install(app, kind):
    root = app.root
    if not hasattr(app, 'cloud_enabled'):
        app.cloud_enabled = tk.BooleanVar(value=False)
    app.hardware_panel = None
    bar = ttk.Frame(root, padding=(10,5))
    bar.pack(side='bottom', fill='x')
    if kind in ('text', 'knowledge', 'robot', 'agent', 'multimodal'):
        ttk.Checkbutton(bar, text='教师已组织本次真实AI调用（操作开关，非身份权限）', variable=app.cloud_enabled).pack(side='left')
    options = {}
    if kind == 'knn':
        def plan():
            if app.model is None:
                raise ValueError('先训练或加载当前KNN模型')
            label, _, _ = app.model.predict(app.adc.get())
            return light_plan({'low':'blue','medium':'green','high':'red'}[label])
        options.update(plan_provider=plan, adc_receiver=app.set_adc,
                       context_provider=lambda:(id(app.model),app.adc.get()),
                       action_title='当前KNN分类→真实RGB（低蓝／中绿／高红）')
    elif kind == 'sound':
        def plan():
            from ai_robot.learning.sound import extract
            if app.model is None or app.audio is None:
                raise ValueError('先训练模型并准备当前声音')
            label, _, _ = app.model.predict(extract(app.audio))
            return light_plan({'clap':'blue','knock':'green','noise':'yellow'}[label])
        options.update(plan_provider=plan, context_provider=lambda:(id(app.model),id(app.audio)),
                       audio_receiver=lambda clip:receive_audio(app,clip),
                       action_title='当前声音分类→真实RGB（拍手蓝／敲桌绿／环境黄）')
    elif kind == 'text':
        def plan():
            label, _, _ = app.model.predict(app.get(app.input))
            if label != 'light':
                raise ValueError('当前小模型未判断为灯光类别；不执行动作')
            return light_plan('blue')
        options.update(plan_provider=plan, context_provider=lambda:(id(app.model),app.get(app.input)),
                       action_title='当前小模型灯光类别→真实蓝灯（其他类别不动作）')
    elif kind == 'knowledge':
        def selected_text():
            try:
                return app.answer_box.get('sel.first','sel.last')
            except tk.TclError:
                return app.answer_box.get('1.0','end-1c').strip()
        options.update(text_provider=selected_text, action_title='校验短文字→真实屏幕（≤40字符且≤192个UTF-8字节）')
    elif kind == 'robot':
        def plan():
            raw = app.raw.get('1.0','end-1c')
            if app.busy or app.pending != raw:
                raise ValueError('先在原实验中校验当前计划，等待网关结束')
            return raw
        options.update(plan_provider=plan, context_provider=lambda:(app.command.get(),app.pending),
                       executed=app.invalidate, action_title='已校验Robot计划→真实硬件')
    elif kind == 'agent':
        def plan():
            from ai_robot.agent import parse
            raw = app.get(app.planbox)
            if app.busy or app.approved != (raw,app.signature()):
                raise ValueError('先在原实验中预览并校验当前Agent计划')
            parse(raw,app.allowed())
            return raw
        def adc(value):
            app.adc.set(value)
            app.change_adc(value)
            app.clear_plan()
        def finished():
            app.approved = None
            app.preview = None
            app.log('真实硬件回执在协同窗口；虚拟状态未冒充实物反馈。')
        options.update(plan_provider=plan, context_provider=app.signature, adc_receiver=adc,
                       audio_receiver=lambda clip:receive_audio(app,clip), executed=finished,
                       action_title='已校验Agent计划→真实硬件（沿用当前工具权限）')
    elif callable(getattr(app, 'hardware_plan', None)):
        options.update(plan_provider=app.hardware_plan,
                       context_provider=app.hardware_context,
                       action_title='核查当前来源与映射→预览真实动作')
        if callable(getattr(app, 'set_adc', None)):
            options['adc_receiver'] = app.set_adc
        if callable(getattr(app, 'receive_audio_clip', None)):
            options['audio_receiver'] = app.receive_audio_clip
        if callable(getattr(app, 'hardware_finished', None)):
            options['executed'] = app.hardware_finished
    def show():
        panel = app.hardware_panel
        if panel is not None and panel.alive:
            panel.window.lift()
            return
        app.hardware_panel = HardwarePanel(app, **options)
    ttk.Button(bar,text='软硬件协同设置／真实操作',command=show).pack(side='right')
    previous_close = getattr(app, 'close', root.destroy)
    def close():
        if hasattr(getattr(app, 'cancel', None), 'set'):
            app.cancel.set()
        if hasattr(app, 'alive'):
            app.alive = False
        if app.hardware_panel is not None:
            app.hardware_panel.close()
        previous_close()
    root.protocol('WM_DELETE_WINDOW', close)


def receive_audio(app, clip):
    from ai_robot.learning.sound import from_audio_clip
    samples = from_audio_clip(clip)
    app.set_audio(samples, '真实ESP32麦克风')
