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
        self.live_button = None
        self.status = tk.StringVar(value="粘贴或打开证明代码，点击验证证明")
        root.title("大学数学证明验证器")
        root.geometry("1050x700")
        root.minsize(650, 420)

        bar = ttk.Frame(root, padding=4)
        bar.pack(fill="x")
        for label, command in (
            ("新建", self.new_file), ("打开", self.open_file),
            ("保存", self.save), ("验证证明", self.start_verify), ("取消验证", self.cancel_verify),
            ("实时目标（可信代码）", self.restart), ("复制报告", self.copy_report), ("版本", self.runtime_info)):
            button = ttk.Button(bar, text=label, command=command)
            button.pack(side="left", padx=2)
            if label == "验证证明":
                self.verify_button = button
            elif label == "实时目标（可信代码）":
                self.live_button = button

        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=5, pady=3)
        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, weight=3)
        panes.add(right, weight=2)
        self.editor = self.text_box(left, editable=True)
        self.editor.configure(undo=True, font=("Consolas", 13), wrap="none")
        self.editor.tag_configure("diagnostic", underline=True, foreground="#b42318")
        ttk.Label(right, text="证明状态 / 审计结果").pack(anchor="w", padx=3)
        self.goals = self.text_box(right, height=9)
        self.goals.configure(font=("Consolas", 12))
        ttk.Label(right, text="诊断（双击跳转）").pack(anchor="w", padx=3)
        self.diagnostics = tk.Listbox(right, height=7, exportselection=False)
        self.diagnostics.pack(fill="both", expand=True)
        self.diagnostics.bind("<Double-Button-1>", self.jump_diagnostic)
        ttk.Label(right, text="完整验证输出").pack(anchor="w", padx=3)
        self.log = self.text_box(right, height=5)
        ttk.Label(root, textvariable=self.status, padding=5).pack(fill="x")
        self.startup_progress = ttk.Progressbar(root, mode="indeterminate")

        self.editor.bind("<<Modified>>", self.on_modified)
        self.editor.bind("<KeyRelease>", self.cursor_event)
        self.editor.bind("<ButtonRelease-1>", self.cursor_event)
        root.bind("<Control-s>", lambda e: self.save())
        root.bind("<Control-o>", lambda e: self.open_file())
        root.bind("<Control-n>", lambda e: self.new_file())
        root.bind("<F5>", lambda e: self.start_verify())
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.after(40, self.poll)
        if payload_path:
            self.verify_button.configure(state="disabled")
            self.live_button.configure(state="disabled")
            self.startup_progress.pack(fill="x", padx=5, pady=(0, 5))
            self.startup_progress.start(12)
            self.status.set("界面已启动，正在后台准备 Lean 4 与 Mathlib；首次安装只需一次")
            threading.Thread(target=self.install_runtime, args=(payload_path,), daemon=True).start()
        if file:
            self.load(Path(file))
        else:
            self.editor.insert("1.0", "import Mathlib\n\n")
            self.saved_text = self.text()
            self.editor.edit_modified(False)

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
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        widget = tk.Text(frame, height=height, wrap="word", padx=5, pady=4)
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
        name = str(self.file) if self.file else "Untitled"
        dirty = "*" if self.text() != self.saved_text else ""
        self.root.title(dirty + name + " — Local Lean IDE")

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
                    self.status.set("Lean 4 与 Mathlib 已就绪，可以验证证明")
                else:
                    self.runtime_ready = False
                    self.startup_progress.stop()
                    self.startup_progress.pack_forget()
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
