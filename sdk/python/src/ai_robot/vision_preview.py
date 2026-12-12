"""Private, explicit recognition preview. Importing creates no GUI or devices.

All methods belong to the Python main thread. The caller owns result['image'];
the preview keeps only a separate, resized RGB image and never runs recognition.
Use a fixed, non-sensitive UI title rather than a credential or local file path.
"""
from __future__ import annotations

import math
import threading
import time


_HAND_EDGES = ((0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),
               (5,9),(9,10),(10,11),(11,12),(9,13),(13,14),(14,15),
               (15,16),(13,17),(0,17),(17,18),(18,19),(19,20))
_REASONS = {
    'below_threshold': '分数未达阈值', 'no_classification': '未返回分类结果',
    'no_single_hand': '未检测到恰好一只手', 'unknown_gesture': '未知手势',
    'incomplete_hand': '手部关键点不完整', 'stale_frame': '画面已过期',
    'unstable_gesture': '手势尚未稳定',
}


def _main_thread():
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError('AI识别预览必须在Python主线程创建、显示、等待和关闭')


def _text(value, maximum=256):
    if value is None: return '—'
    if (not isinstance(value,str) or len(value)>maximum
            or any(ord(char)<32 or 127<=ord(char)<=159 for char in value)):
        raise ValueError('预览文字格式无效或过长')
    try: value.encode('utf-8')
    except UnicodeError as error: raise ValueError('预览文字不是有效UTF-8') from error
    return value or '—'


def _landmarks(points):
    if points is None: return None,False
    if not isinstance(points,(tuple,list)) or len(points)!=21: return None,True
    checked=[]
    for point in points:
        if not isinstance(point,(tuple,list)) or len(point)!=2: return None,True
        if any(type(value) not in (int,float) or not 0<=value<=1 or not math.isfinite(value) for value in point):
            return None,True
        checked.append(tuple(point))
    return checked,False


class RecognitionPreview:
    """One owned Tk window. Q, q, Escape and X close it permanently.

    ``show`` and ``wait`` return whether this same window is still open. Neither
    method recreates a closed window. Importing this module needs no Tk/Pillow;
    those dependencies are loaded only by explicit construction on the main thread.
    """

    def __init__(self,title='AI识别预览'):
        _main_thread()
        if not isinstance(title,str) or not title.strip() or len(title)>80:
            raise ValueError('预览标题须为1～80字符固定文字')
        _text(title,80)
        self.closed=False; self.window=None; self._display_image=None; self._photo=None
        try:
            import tkinter as tk
            from tkinter import ttk
            from PIL import Image,ImageTk,ImageDraw
            self._tk=tk; self._Image=Image; self._ImageTk=ImageTk; self._ImageDraw=ImageDraw
            # An independent interpreter/root prevents destroying another
            # application's default Tk root or any of its child windows.
            self.window=tk.Tk()
            self.window.title(title)
            body=ttk.Frame(self.window,padding=10); body.pack(fill='both',expand=True)
            self._body=body
            self.image_view=ttk.Label(body,anchor='center'); self.image_view.grid(row=0,column=0,columnspan=2,pady=(0,8))
            self.values={}; self.fields={}
            titles=(('name','显示名称'),('label','英文标签'),('score','模型分数'),
                    ('accepted','识别状态'),('reason','拒识原因'),('candidate','候选类别'))
            for row,(key,label) in enumerate(titles,1):
                ttk.Label(body,text=label+'：').grid(row=row,column=0,sticky='nw',padx=(0,8),pady=2)
                variable=tk.StringVar(master=self.window,value='等待结果' if key=='accepted' else '—')
                field=ttk.Label(body,textvariable=variable,wraplength=680,justify='left')
                field.grid(row=row,column=1,sticky='nw',pady=2)
                self.values[key]=variable; self.fields[key]=field
            body.columnconfigure(1,weight=1)
            ttk.Label(body,text='Q / Esc 或关闭本窗口退出；分数不是校准概率，输出需要人工核对。',
                      wraplength=780).grid(row=7,column=0,columnspan=2,sticky='w',pady=(8,0))
            for sequence in ('<KeyPress-q>','<KeyPress-Q>','<Escape>'):
                self.window.bind(sequence,self._quit)
            self.window.protocol('WM_DELETE_WINDOW',self.close)
        except Exception as error:
            self.closed=True
            if self.window is not None:
                try: self.window.destroy()
                except Exception: pass
            raise RuntimeError('无法打开AI识别预览窗口；请检查Tk、Pillow和桌面图形环境') from error

    def _quit(self,event=None):
        self.close()
        return 'break'

    def _alive(self):
        if self.closed: return False
        try: exists=self.window.winfo_exists()
        except self._tk.TclError: exists=False
        if not exists:
            self.close(); return False
        return True

    def show(self,result):
        _main_thread()
        if not self._alive(): return False
        if not isinstance(result,dict): raise ValueError('预览需要Vision返回的结果字典')
        original=result.get('image')
        if (not isinstance(original,self._Image.Image) or original.mode!='RGB'
                or min(original.size)<1 or original.width*original.height>16000000):
            raise ValueError('预览需要最多1600万像素的Pillow RGB图片')
        accepted=result.get('accepted')
        if type(accepted) is not bool: raise ValueError('预览accepted须为布尔值')
        if accepted and (not isinstance(result.get('label'),str) or not result['label'].strip()):
            raise ValueError('已识别结果必须有类别标签')
        values={key:_text(result.get(key)) for key in ('name','label','candidate')}
        score=result.get('score')
        if score is not None and (type(score) not in (int,float) or not 0<=score<=1 or not math.isfinite(score)):
            raise ValueError('预览分数须为0～1有限数或None')
        values['score']='—' if score is None else f'{score:.3f}（模型分数）'
        reason=_text(result.get('reason'),512)
        if reason in _REASONS: reason=f'{_REASONS[reason]}（{reason}）'
        points,invalid_points=_landmarks(result.get('points'))
        if invalid_points:
            accepted=False; reason='手势关键点无效；未显示为已识别'
        values['accepted']='已识别' if accepted else '拒识 / 未识别'
        values['reason']=reason
        # Reserve measured space for every result row. A fixed 600px image
        # hides rejection/exit information on common 720/768px laptops.
        client_width=max(300,min(820,self.window.winfo_screenwidth()-80))
        for field in self.fields.values():
            field.configure(wraplength=max(160,client_width-140))
        for key,value in values.items(): self.values[key].set(value)
        self.window.update_idletasks()
        text_height=self._body.winfo_reqheight()-self.image_view.winfo_reqheight()
        client_height=max(240,self.window.winfo_screenheight()-100)
        current_height=self.window.winfo_height()
        if current_height>300:
            client_height=min(client_height,current_height)
        image_height=max(64,min(600,client_height-text_height-8))
        display=original.copy()
        try:
            display.thumbnail((client_width-20,image_height),self._Image.Resampling.LANCZOS)
            if points is not None:
                draw=self._ImageDraw.Draw(display)
                coords=[(round(x*(display.width-1)),round(y*(display.height-1))) for x,y in points]
                color='#22dd88' if accepted else '#ffbb33'
                for first,second in _HAND_EDGES: draw.line((coords[first],coords[second]),fill=color,width=2)
                for x,y in coords: draw.ellipse((x-3,y-3,x+3,y+3),fill=color)
            photo=self._ImageTk.PhotoImage(display,master=self.window)
            self.image_view.configure(image=photo)
            for key,value in values.items(): self.values[key].set(value)
            previous=self._display_image
            self._display_image=display; self._photo=photo
            if previous is not None: previous.close()
        except Exception:
            display.close(); raise
        return self.wait(0)

    def wait(self,seconds=0):
        """Pump main-thread Tk events; sleep at most 10 ms between updates."""
        _main_thread()
        if type(seconds) not in (int,float) or not 0<=seconds<=3600 or not math.isfinite(seconds):
            raise ValueError('预览等待时间须为0～3600秒的有限数')
        deadline=time.monotonic()+seconds
        while self._alive():
            try:
                self.window.update_idletasks(); self.window.update()
            except self._tk.TclError:
                self.close(); return False
            if not self._alive(): return False
            remaining=deadline-time.monotonic()
            if remaining<=0: return True
            time.sleep(min(.01,remaining))
        return False

    def close(self):
        _main_thread()
        if self.closed: return
        self.closed=True
        self._photo=None
        if self._display_image is not None:
            self._display_image.close(); self._display_image=None
        if self.window is not None:
            try: self.window.destroy()
            except self._tk.TclError: pass
