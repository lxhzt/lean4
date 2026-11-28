"""Local Lean IDE — standard library + Tk only."""
from pathlib import Path
import argparse
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from lean_backend import LeanBackend, position
from runtime import LeanRuntime
from proof_check import verify


class IDE:
    BG = "#171a21"
    PANEL = "#202631"
    PANEL_ALT = "#252d39"
    EDITOR_BG = "#171d27"
    BORDER = "#303a49"
    TEXT = "#e6edf3"
    MUTED = "#93a1b2"
    ACCENT = "#4f9cf9"
    ACCENT_HOVER = "#3988e8"
    GREEN = "#3fb98b"
    RED = "#f07878"

    def __init__(self, root, file=None, payload_path=None):
        self.root = root
        self.file = None
        self.backend = None
        self.saved_text = ""
        self.change_job = None
        self.goal_job = None
        self.last_cursor = None
        self.last_diagnostics = []
        self.audit_queue = queue.Queue()
        self.audit_cancel = None
        self.audit_source = None
        self.runtime_ready = payload_path is None
        self.runtime_install_queue = queue.Queue()
        self.startup_progress = None
        self.verify_button = None
        self.cancel_button = None
        self.live_button = None
        self.runtime_badge = None
        self.file_label = None
        self.cursor_info = tk.StringVar(value="Ln 1  Col 1")
        self.status = tk.StringVar(value="粘贴或打开 Lean 代码，开始验证")
        self._configure_theme()

        root.title("Local Lean IDE — 大学数学证明工作台")
        root.geometry("1180x760")
        root.minsize(900, 600)
        root.configure(bg=self.BG)

        app = ttk.Frame(root, style="App.TFrame", padding=(14, 0, 14, 0))
        app.pack(fill="both", expand=True)

        header = ttk.Frame(app, style="App.TFrame", padding=(2, 16, 2, 12))
        header.pack(fill="x")
        brand = ttk.Frame(header, style="App.TFrame")
        brand.pack(side="left", fill="x", expand=True)
        ttk.Label(brand, text="Lean Proof Studio", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            brand,
            text="Lean 4  ·  Mathlib  ·  本地形式化证明工作台",
            style="Subtitle.TLabel"
        ).pack(anchor="w", pady=(3, 0))
        self.runtime_badge = ttk.Label(
            header,
            text="环境就绪" if self.runtime_ready else "环境初始化中",
            style="ReadyBadge.TLabel" if self.runtime_ready else "PendingBadge.TLabel",
            padding=(12, 6)
        )
        self.runtime_badge.pack(side="right", padx=(10, 0))

        toolbar = ttk.Frame(app, style="Toolbar.TFrame", padding=(10, 8))
        toolbar.pack(fill="x", pady=(0, 10))
        for label, command, style_name in (
            ("＋ 新建", self.new_file, "Tool.TButton"),
            ("打开", self.open_file, "Tool.TButton"),
            ("保存", self.save, "Tool.TButton"),
        ):
            ttk.Button(toolbar, text=label, command=command, style=style_name).pack(
                side="left", padx=(0, 5)
            )
        ttk.Separator(toolbar, orient="vertical").pack(
            side="left", fill="y", padx=8, pady=3
        )
        self.verify_button = ttk.Button(
            toolbar, text="▶  验证证明", command=self.start_verify,
            style="Accent.TButton"
        )
        self.verify_button.pack(side="left", padx=(0, 5))
        self.cancel_button = ttk.Button(
            toolbar, text="取消验证", command=self.cancel_verify,
            style="Tool.TButton"
        )
        self.cancel_button.pack(side="left", padx=3)
        ttk.Separator(toolbar, orient="vertical").pack(
            side="left", fill="y", padx=8, pady=3
        )
        self.live_button = ttk.Button(
            toolbar, text="实时模式", command=self.restart,
            style="Tool.TButton"
        )
        self.live_button.pack(side="left", padx=3)
        ttk.Button(
            toolbar, text="复制报告", command=self.copy_report,
            style="Tool.TButton"
        ).pack(side="left", padx=3)
        ttk.Button(
            toolbar, text="环境信息", command=self.runtime_info,
            style="Tool.TButton"
        ).pack(side="right", padx=2)

        panes = ttk.Panedwindow(app, orient="horizontal", style="App.TPanedwindow")
        panes.pack(fill="both", expand=True, pady=(0, 10))
        left = ttk.Frame(panes, style="Panel.TFrame", padding=1)
        right = ttk.Frame(panes, style="App.TFrame")
        panes.add(left, weight=3)
        panes.add(right, weight=2)

        editor_header = ttk.Frame(left, style="Panel.TFrame", padding=(14, 11))
        editor_header.pack(fill="x")
        ttk.Label(editor_header, text="代码编辑器", style="Section.TLabel").pack(side="left")
        self.file_label = ttk.Label(
            editor_header, text="未命名文件", style="Muted.TLabel"
        )
        self.file_label.pack(side="right")
        ttk.Separator(left, orient="horizontal").pack(fill="x")
        self._build_editor(left)

        result_card = ttk.LabelFrame(
            right, text="  证明状态与公理审计  ",
            style="Card.TLabelframe", padding=(10, 8)
        )
        result_card.pack(fill="both", expand=True, pady=(0, 8))
        self.goals = self.text_box(result_card, height=9)
        self.goals.configure(font=("Consolas", 11))

        diagnostics_card = ttk.LabelFrame(
            right, text="  诊断信息 · 双击跳转  ",
            style="Card.TLabelframe", padding=(10, 8)
        )
        diagnostics_card.pack(fill="both", expand=True, pady=(0, 8))
        self.diagnostics = tk.Listbox(
            diagnostics_card, height=7, exportselection=False,
            bg=self.EDITOR_BG, fg=self.TEXT, selectbackground="#315d91",
            selectforeground="#ffffff", highlightthickness=1,
            highlightbackground=self.BORDER, highlightcolor=self.ACCENT,
            relief="flat", borderwidth=0, activestyle="none",
            font=("Consolas", 10), padx=8, pady=6
        )
        self.diagnostics.pack(fill="both", expand=True)
        self.diagnostics.bind("<Double-Button-1>", self.jump_diagnostic)

        log_card = ttk.LabelFrame(
            right, text="  详细输出  ",
            style="Card.TLabelframe", padding=(10, 8)
        )
        log_card.pack(fill="both", expand=True)
        self.log = self.text_box(log_card, height=5)
        self.log.configure(font=("Consolas", 9))

        statusbar = ttk.Frame(app, style="Status.TFrame", padding=(12, 7))
        statusbar.pack(fill="x", pady=(0, 12))
        ttk.Label(
            statusbar, textvariable=self.status, style="Status.TLabel"
        ).pack(side="left", fill="x", expand=True)
        ttk.Label(
            statusbar, textvariable=self.cursor_info, style="Muted.TLabel"
        ).pack(side="right", padx=(12, 0))
        self.startup_progress = ttk.Progressbar(
            statusbar, mode="indeterminate", length=130,
            style="Lean.Horizontal.TProgressbar"
        )

        self.editor.bind("<<Modified>>", self.on_modified)
        self.editor.bind("<KeyRelease>", self.cursor_event)
        self.editor.bind("<ButtonRelease-1>", self.cursor_event)
        self.editor.bind("<Configure>", lambda event: self._refresh_line_numbers())
        self.line_numbers.bind(
            "<MouseWheel>",
            lambda event: self.editor.yview_scroll(int(-1 * (event.delta / 120)), "units")
        )
        root.bind("<Control-s>", lambda event: self.save())
        root.bind("<Control-o>", lambda event: self.open_file())
        root.bind("<Control-n>", lambda event: self.new_file())
        root.bind("<F5>", lambda event: self.start_verify())
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.after(40, self.poll)

        if payload_path:
            self.verify_button.configure(state="disabled")
            self.live_button.configure(state="disabled")
            self.startup_progress.pack(side="right", padx=(12, 0))
            self.startup_progress.start(12)
            self.status.set("界面已启动，正在后台准备 Lean 4 与 Mathlib")
            threading.Thread(
                target=self.install_runtime, args=(payload_path,), daemon=True
            ).start()

        if file:
            self.load(Path(file))
        else:
            self.editor.insert("1.0", "import Mathlib\n\n")
            self.saved_text = self.text()
            self.editor.edit_modified(False)
            self._refresh_line_numbers()
            self._update_cursor_info()
        self.title()

    def _configure_theme(self):
        style = ttk.Style(self.root)
        try:
            if "clam" in style.theme_names():
                style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", font=("Segoe UI", 10))
        style.configure("App.TFrame", background=self.BG)
        style.configure("Panel.TFrame", background=self.PANEL)
        style.configure("Toolbar.TFrame", background=self.PANEL, relief="flat")
        style.configure("Status.TFrame", background=self.PANEL_ALT)
        style.configure("Title.TLabel", background=self.BG, foreground=self.TEXT,
                        font=("Segoe UI Semibold", 19))
        style.configure("Subtitle.TLabel", background=self.BG, foreground=self.MUTED,
                        font=("Segoe UI", 9))
        style.configure("Section.TLabel", background=self.PANEL, foreground=self.TEXT,
                        font=("Segoe UI Semibold", 10))
        style.configure("Muted.TLabel", background=self.PANEL, foreground=self.MUTED,
                        font=("Segoe UI", 9))
        style.configure("Status.TLabel", background=self.PANEL_ALT, foreground="#c7d0dc",
                        font=("Segoe UI", 9))
        style.configure("ReadyBadge.TLabel", background="#173d35", foreground="#77d6b2",
                        font=("Segoe UI Semibold", 9))
        style.configure("PendingBadge.TLabel", background="#493b1e", foreground="#f0c674",
                        font=("Segoe UI Semibold", 9))
        style.configure("Card.TLabelframe", background=self.PANEL,
                        bordercolor=self.BORDER, borderwidth=1, relief="solid")
        style.configure("Card.TLabelframe.Label", background=self.PANEL,
                        foreground="#cbd5e1", font=("Segoe UI Semibold", 9))
        style.configure("TSeparator", background=self.BORDER)
        style.configure("TPanedwindow", background=self.BG)
        style.configure("Tool.TButton", background=self.PANEL_ALT, foreground=self.TEXT,
                        bordercolor=self.BORDER, padding=(12, 7), relief="flat",
                        font=("Segoe UI", 9))
        style.map("Tool.TButton",
                  background=[("disabled", self.PANEL), ("pressed", "#303b4b"),
                              ("active", "#303b4b")],
                  foreground=[("disabled", "#687587"), ("!disabled", self.TEXT)])
        style.configure("Accent.TButton", background=self.ACCENT, foreground="#ffffff",
                        bordercolor=self.ACCENT, padding=(16, 7), relief="flat",
                        font=("Segoe UI Semibold", 9))
        style.map("Accent.TButton",
                  background=[("disabled", "#34465d"), ("pressed", "#347fcf"),
                              ("active", self.ACCENT_HOVER)],
                  foreground=[("disabled", "#9ba9ba"), ("!disabled", "#ffffff")])
        style.configure("TProgressbar", background=self.ACCENT, troughcolor=self.PANEL_ALT,
                        bordercolor=self.PANEL_ALT, lightcolor=self.ACCENT,
                        darkcolor=self.ACCENT)
        style.configure("Lean.Horizontal.TProgressbar", background=self.ACCENT,
                        troughcolor=self.PANEL_ALT, bordercolor=self.PANEL_ALT)

    def _build_editor(self, parent):
        shell = ttk.Frame(parent, style="Panel.TFrame")
        shell.pack(fill="both", expand=True)
        shell.rowconfigure(0, weight=1)
        shell.columnconfigure(1, weight=1)

        self.line_numbers = tk.Text(
            shell, width=5, padx=10, pady=10, wrap="none",
            bg=self.PANEL, fg="#718096", font=("Consolas", 11),
            relief="flat", borderwidth=0, highlightthickness=0,
            takefocus=0, state="disabled"
        )
        self.editor = tk.Text(
            shell, undo=True, wrap="none", padx=14, pady=10,
            bg=self.EDITOR_BG, fg=self.TEXT, insertbackground="#ffffff",
            selectbackground="#315d91", selectforeground="#ffffff",
            font=("Consolas", 11), relief="flat", borderwidth=0,
            highlightthickness=1, highlightbackground=self.BORDER,
            highlightcolor=self.ACCENT, tabs=("4c",)
        )
        self.editor_scroll = ttk.Scrollbar(
            shell, orient="vertical", command=self.editor.yview
        )
        self.editor_xscroll = ttk.Scrollbar(
            shell, orient="horizontal", command=self.editor.xview
        )
        self.editor.configure(
            yscrollcommand=self._on_editor_scroll,
            xscrollcommand=self.editor_xscroll.set
        )
        self.line_numbers.grid(row=0, column=0, sticky="ns")
        self.editor.grid(row=0, column=1, sticky="nsew")
        self.editor_scroll.grid(row=0, column=2, sticky="ns")
        self.editor_xscroll.grid(row=1, column=1, sticky="ew")
        self.editor.tag_configure("diagnostic", underline=True, foreground=self.RED)
        self.editor.tag_configure("current_line", background="#202a38")
        self.editor.tag_lower("current_line")

    def _on_editor_scroll(self, first, last):
        self.editor_scroll.set(first, last)
        self.line_numbers.yview_moveto(first)

    def _refresh_line_numbers(self):
        if not hasattr(self, "editor") or not self.editor.winfo_exists():
            return
        line_count = int(self.editor.index("end-1c").split(".")[0])
        content = "\n".join(str(number) for number in range(1, line_count + 1))
        self.line_numbers.configure(state="normal")
        self.line_numbers.delete("1.0", "end")
        self.line_numbers.insert("1.0", content)
        self.line_numbers.configure(state="disabled")
        self.line_numbers.yview_moveto(self.editor.yview()[0])

    def _update_cursor_info(self):
        if not hasattr(self, "editor") or not self.editor.winfo_exists():
            return
        line, column = self.editor.index("insert").split(".")
        self.cursor_info.set("Ln {}  Col {}".format(line, int(column) + 1))
        self.editor.tag_remove("current_line", "1.0", "end")
        self.editor.tag_add("current_line", line + ".0", line + ".end")

    def _set_runtime_badge(self, ready, error=False):
        if not self.runtime_badge:
            return
        if error:
            self.runtime_badge.configure(text="环境异常", style="PendingBadge.TLabel")
        elif ready:
            self.runtime_badge.configure(text="Lean 环境就绪", style="ReadyBadge.TLabel")
        else:
            self.runtime_badge.configure(text="环境初始化中", style="PendingBadge.TLabel")

    def install_runtime(self, executable):
        """Install the large Lean/Mathlib payload without blocking the GUI."""
        try:
            from payload import load_payload
            result = load_payload(executable, show_progress=False)
            self.runtime_install_queue.put(("ready", result))
        except Exception as exc:
            self.runtime_install_queue.put(("error", str(exc)))

    @staticmethod
    def text_box(parent, editable=False, height=10):
        frame = ttk.Frame(parent, style="Panel.TFrame")
        frame.pack(fill="both", expand=True)
        widget = tk.Text(
            frame, height=height, wrap="word", padx=10, pady=8,
            bg="#171d27", fg="#dce5ef", insertbackground="#ffffff",
            selectbackground="#315d91", selectforeground="#ffffff",
            relief="flat", borderwidth=0, highlightthickness=1,
            highlightbackground="#303a49", highlightcolor="#4f9cf9",
            font=("Segoe UI", 10)
        )
        scrollbar = ttk.Scrollbar(frame, command=widget.yview)
        widget.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        widget.pack(side="left", fill="both", expand=True)
        if not editable:
            widget.configure(state="disabled")
        else:
            horizontal = ttk.Scrollbar(parent, orient="horizontal", command=widget.xview)
            widget.configure(xscrollcommand=horizontal.set)
            horizontal.pack(fill="x")
        return widget

    @staticmethod
    def show(widget, text, append=False):
        widget.configure(state="normal")
        if not append:
            widget.delete("1.0", "end")
        widget.insert("end", text)
        if append:
            if int(widget.index("end-1c").split(".")[0]) > 1000:
                widget.delete("1.0", "201.0")
            widget.see("end")
        widget.configure(state="disabled")

    def text(self):
        return self.editor.get("1.0", "end-1c")

    def title(self):
        name = str(self.file) if self.file else "未命名文件"
        dirty = "*" if self.text() != self.saved_text else ""
        self.root.title(dirty + name + " — Local Lean IDE")
        if self.file_label is not None:
            self.file_label.configure(text=(self.file.name if self.file else "未命名文件") + dirty)

    def confirm_discard(self):
        if self.text() == self.saved_text:
            return True
        answer = messagebox.askyesnocancel("Unsaved changes", "Save current changes?")
        return False if answer is None else (self.save() if answer else True)

    def new_file(self):
        if not self.confirm_discard():
            return
        name = filedialog.asksaveasfilename(defaultextension=".lean", filetypes=[("Lean", "*.lean")])
        if not name:
            return
        path = Path(name)
        try:
            if not path.exists():
                path.write_text("import Mathlib\n\n", encoding="utf-8")
            self.load(path)
        except OSError as exc:
            messagebox.showerror("New file", str(exc))

    def open_file(self):
        if not self.confirm_discard():
            return
        name = filedialog.askopenfilename(filetypes=[("Lean", "*.lean"), ("All files", "*")])
        if name:
            self.load(Path(name))

    def load(self, path):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            messagebox.showerror("Open file", str(exc))
            return
        self.stop()
        self.cancel_verify()
        self.file = path.resolve()
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.saved_text = text
        self._refresh_line_numbers()
        self._update_cursor_info()
        self.title()
        self.show(self.goals, "")
        self.show(self.log, "")
        self.status.set("已打开文件，尚未验证")
        self.editor.focus_set()

    def save(self):
        if self.file is None:
            name = filedialog.asksaveasfilename(defaultextension=".lean", filetypes=[("Lean", "*.lean")])
            if not name:
                return False
            self.file = Path(name).resolve()
        try:
            with self.file.open("w", encoding="utf-8", newline="\n") as stream:
                stream.write(self.text())
        except OSError as exc:
            messagebox.showerror("Save file", str(exc))
            return False
        self.saved_text = self.text()
        self.title()
        if self.backend:
            self.flush_change()
            self.backend.saved()
        return True

    def runtime_info(self):
        if not self.runtime_ready:
            self.status.set("Lean/Mathlib 正在初始化，请稍候")
            return
        try:
            runtime = LeanRuntime()
            import json
            manifest = json.loads((runtime.mathlib / "manifest.json").read_text(encoding="utf-8"))
            messagebox.showinfo("内置数学环境", manifest["toolchain"] + "\nMathlib: " + str(manifest["mathlib_modules"]) + " modules")
        except OSError as exc:
            messagebox.showerror("Bundled Lean", str(exc))

    def stop(self):
        for attr in ("change_job", "goal_job"):
            job = getattr(self, attr)
            if job is not None:
                self.root.after_cancel(job)
                setattr(self, attr, None)
        if self.backend:
            self.backend.close()
            self.backend = None

    def restart(self):
        if not self.runtime_ready:
            self.status.set("Lean/Mathlib 正在初始化，请稍候")
            return
        if not messagebox.askyesno("可信代码", "实时模式会执行当前及后续输入的 Lean 代码，不能隔离恶意程序。仅对可信代码启用？"):
            return
        self.cancel_verify()
        self.stop()
        self.last_cursor = None
        self.clear_diagnostics()
        self.show(self.goals, "")
        self.show(self.log, "")
        if self.file is None:
            self.status.set("Open or save a .lean file first")
            return
        try:
            self.backend = LeanBackend(self.file, self.text(), self.on_backend)
            self.status.set("Starting Lean: " + " ".join(self.backend.command))
        except (OSError, ValueError) as exc:
            self.status.set("Cannot start Lean")
            self.show(self.log, str(exc))
            messagebox.showerror("Lean startup", str(exc))

    def clear_diagnostics(self):
        self.editor.tag_remove("diagnostic", "1.0", "end")
        self.diagnostics.delete(0, "end")
        self.last_diagnostics = []

    def on_modified(self, event=None):
        if not self.editor.edit_modified():
            return
        self.editor.edit_modified(False)
        self._refresh_line_numbers()
        self._update_cursor_info()
        self.title()
        self.clear_diagnostics()
        self.cancel_verify()
        self.show(self.goals, "代码已修改，先前审计结果失效")
        if self.backend:
            self.backend.cancel_goal()
            self.show(self.goals, "Waiting for Lean...")
            if self.change_job is not None:
                self.root.after_cancel(self.change_job)
            if self.goal_job is not None:
                self.root.after_cancel(self.goal_job)
                self.goal_job = None
            self.change_job = self.root.after(250, self.flush_change)

    def flush_change(self):
        if self.change_job is not None:
            self.root.after_cancel(self.change_job)
            self.change_job = None
        if self.backend:
            self.backend.change(self.text())
            self.schedule_goal()

    def cursor_event(self, event=None):
        self._update_cursor_info()
        cursor = self.editor.index("insert")
        if cursor != self.last_cursor:
            self.last_cursor = cursor
            if self.backend:
                self.backend.cancel_goal()
            self.schedule_goal()

    def schedule_goal(self):
        if self.goal_job is not None:
            self.root.after_cancel(self.goal_job)
        self.goal_job = self.root.after(180, self.request_goal)

    def request_goal(self):
        if self.goal_job is not None:
            self.root.after_cancel(self.goal_job)
            self.goal_job = None
        if self.backend and self.backend.ready:
            if self.change_job is not None:
                self.flush_change()
                return
            self.backend.goal(position(self.editor.get("1.0", "insert")))

    def tk_index(self, pos):
        line = int(pos["line"]) + 1
        target = int(pos["character"])
        content = self.editor.get(str(line) + ".0", str(line) + ".end")
        units = 0
        count = 0
        for char in content:
            if units >= target:
                break
            units += len(char.encode("utf-16-le")) // 2
            count += 1
        # Let Tk compute the index from the actual prefix (including non-BMP characters).
        prefix = content[:count]
        tk_count = int(self.root.tk.call("string", "length", prefix))
        return str(line) + "." + str(tk_count)

    def jump_diagnostic(self, event=None):
        selected = self.diagnostics.curselection()
        if selected:
            start = self.last_diagnostics[selected[0]]["range"]["start"]
            index = self.tk_index(start)
            self.editor.mark_set("insert", index)
            self.editor.see(index)
            self.editor.focus_set()
            self.cursor_event()

    def on_backend(self, kind, data):
        if kind == "ready":
            self.status.set("Connected: " + data)
            self.schedule_goal()
        elif kind == "goal":
            if self.change_job is None:
                self.show(self.goals, data)
        elif kind == "diagnostics":
            if self.change_job is not None:
                return
            self.clear_diagnostics()
            self.last_diagnostics = data
            for d in data:
                start, end = d["range"]["start"], d["range"]["end"]
                severity = {1: "Error", 2: "Warning", 3: "Info", 4: "Hint"}.get(d.get("severity"), "Note")
                self.diagnostics.insert("end", "{}:{} {}: {}".format(
                    start["line"] + 1, start["character"] + 1, severity,
                    d["message"].replace("\n", " ")))
                if d.get("severity") == 1:
                    self.editor.tag_add("diagnostic", self.tk_index(start), self.tk_index(end))
        elif kind == "progress":
            if any(item.get("kind") == 2 for item in data):
                self.status.set("Lean reported a fatal processing error")
            elif data:
                self.status.set("Lean processing...")
            else:
                self.status.set("Lean idle (see diagnostics)")
                self.schedule_goal()
        elif kind == "exit":
            self.status.set("Lean server stopped; use Restart Lean")
            self.show(self.goals, "Disconnected")
        elif kind in ("log", "error"):
            self.show(self.log, str(data) + "\n", append=True)
            if kind == "error":
                self.status.set("Lean communication error; see log")

    def start_verify(self):
        if not self.runtime_ready:
            self.status.set("Lean/Mathlib 正在初始化，请稍候")
            return
        self.cancel_verify()
        if not messagebox.askyesno("验证可信代码", "Lean 可以执行任意元程序。当前资源限制不是安全沙箱，请仅验证可信代码。继续？"):
            return
        self.stop()
        source = self.text()
        self.audit_source = source
        token = threading.Event()
        self.audit_cancel = token
        self.show(self.goals, "正在进行定理及公理依赖审计……")
        self.show(self.log, "")
        self.clear_diagnostics()
        self.status.set("正在验证，可取消")
        def worker():
            result = verify(source, token)
            self.audit_queue.put((token, source, result))
        threading.Thread(target=worker, daemon=False).start()

    def cancel_verify(self):
        if self.audit_cancel is not None:
            self.audit_cancel.set()
            self.audit_cancel = None
            self.status.set("已请求取消；结果失效")

    def copy_report(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.goals.get("1.0", "end-1c") + "\n\n" +
                                   self.log.get("1.0", "end-1c"))

    def poll(self):
        try:
            while True:
                kind, payload_result = self.runtime_install_queue.get_nowait()
                if kind == "ready":
                    self.runtime_ready = True
                    self.startup_progress.stop()
                    self.startup_progress.pack_forget()
                    self.verify_button.configure(state="normal")
                    self.live_button.configure(state="normal")
                    self._set_runtime_badge(True)
                    self.status.set("Lean 4 与 Mathlib 已就绪，可以开始验证")
                else:
                    self.runtime_ready = False
                    self.startup_progress.stop()
                    self.startup_progress.pack_forget()
                    self._set_runtime_badge(False, error=True)
                    self.show(self.log, str(payload_result))
                    self.status.set("数学环境初始化失败，验证功能不可用")
                    messagebox.showerror("Lean 环境初始化失败", str(payload_result))
        except queue.Empty:
            pass
        try:
            while True:
                token, source, result = self.audit_queue.get_nowait()
                if token is not self.audit_cancel or source != self.text():
                    continue
                self.audit_cancel = None
                labels = {"passed": "证明通过（所列定理）",
                          "incomplete": "证明未完成：依赖 sorry",
                          "extra_axioms": "依赖额外公理",
                          "failed": "验证失败", "timeout": "验证超时",
                          "cancelled": "验证取消", "no_theorem": "未检测到可审计的命名定理",
                          "audit_error": "审计未完成（不判定通过）"}
                label = labels.get(result.status, result.status)
                lines = [label, "耗时：{:.2f} 秒".format(result.elapsed_seconds),
                         "本结果不验证形式化命题是否与原题一致。", ""]
                for row in result.theorems:
                    lines.append(row["name"] + "： " + labels.get(row["status"], row["status"]))
                    lines.append("  公理: " + (", ".join(row["axioms"]) or "无"))
                self.show(self.goals, "\n".join(lines))
                self.show(self.log, result.output)
                self.status.set(label)
        except queue.Empty:
            pass
        if self.backend:
            self.backend.poll()
        self.root.after(40, self.poll)

    def quit(self):
        if self.confirm_discard():
            self.cancel_verify()
            self.stop()
            self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="Local Lean IDE")
    parser.add_argument("file", nargs="?")
    parser.add_argument("--self-test", metavar="REPORT", help=argparse.SUPPRESS)
    parser.add_argument("--cache-self-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--payload", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        payload_result = None
        # CI self-tests install synchronously so they can inspect the result.
        # Normal users get the GUI immediately; the large payload installs in
        # a background thread while the editor remains responsive.
        if args.self_test or args.cache_self_test:
            if args.payload:
                from payload import load_payload
                payload_result = load_payload(args.payload, show_progress=False)
        if args.cache_self_test:
            if payload_result is None or not payload_result.cache_hit:
                raise RuntimeError("Persistent Lean/Mathlib cache was not reused on the second launch.")
            return 0
        if args.self_test:
            from selftest import run
            return run(args.self_test, IDE, payload_result)
        root = tk.Tk()
        IDE(root, args.file, payload_path=args.payload)
        root.mainloop()
        return 0
    except Exception as exc:
        messagebox.showerror("启动失败", str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
