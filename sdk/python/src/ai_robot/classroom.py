"""Explicit classroom windows and bundled, editable teaching examples."""
from __future__ import annotations

from importlib import resources
from pathlib import Path


def open_lab(name='image', *, workspace=None):
    """Open one classroom window; importing ai_robot never opens a window.

    Call from the main Python thread. Cameras, microphones and hardware still
    require an explicit action inside the selected lab.
    """
    from ai_maker_labs.__main__ import main, catalog
    if name not in catalog():
        raise ValueError('未知实验：' + str(name))
    arguments = [name]
    if workspace is not None:
        arguments += ['--workspace', str(Path(workspace).expanduser())]
    return main(arguments)


def open_labs(*, workspace=None):
    """Show a graphical lab chooser, then open the selected classroom."""
    import threading
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError('请在Python主线程打开课堂窗口')
    import tkinter as tk
    from tkinter import ttk
    from ai_maker_labs.__main__ import catalog
    selected = []
    root = tk.Tk()
    root.title('AI小创客 · 选择课堂')
    root.geometry('660x460')
    root.minsize(540, 400)
    ttk.Label(root, text='AI小创客', font=('', 22, 'bold')).pack(pady=(24, 8))
    ttk.Label(root, text='选择实验开始学习；摄像头、麦克风和硬件由你主动开启。').pack(pady=6)
    panel = ttk.Frame(root, padding=16)
    panel.pack(fill='both', expand=True)

    def choose(name):
        selected.append(name)
        root.destroy()

    for index, (name, title) in enumerate(catalog().items()):
        ttk.Button(panel, text=title, command=lambda n=name: choose(n)).grid(
            row=index // 2, column=index % 2, sticky='nsew', padx=6, pady=6)
    for column in range(2):
        panel.columnconfigure(column, weight=1)
    for row in range(6):
        panel.rowconfigure(row, weight=1)
    root.mainloop()
    return open_lab(selected[0], workspace=workspace) if selected else 0


def copy_examples(directory, *, overwrite=False):
    """Copy SDK teaching examples to a chosen directory; never run them.

    Existing files are retained by default. Returns paths actually copied.
    """
    if type(overwrite) is not bool:
        raise ValueError('overwrite须为布尔值')
    target = Path(directory).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    copied = []
    source = resources.files('ai_robot').joinpath('examples')
    for item in sorted(source.iterdir(), key=lambda value: value.name):
        if not item.name.endswith(('.py', '.md')):
            continue
        path = target / item.name
        try:
            with path.open('wb' if overwrite else 'xb') as stream:
                stream.write(item.read_bytes())
        except FileExistsError:
            continue
        copied.append(path)
    return copied
