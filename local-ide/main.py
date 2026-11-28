"""Local Lean IDE — standard library + Tk only."""
from pathlib import Path
import argparse
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from lean_backend import LeanBackend, position


class IDE:
    def __init__(self, root, file=None, toolchain=None):
        self.root = root
        self.file = None
        self.backend = None
        self.toolchain = toolchain
        self.saved_text = ""
        self.change_job = None
        self.goal_job = None
        self.last_cursor = None
        self.last_diagnostics = []
        self.status = tk.StringVar(value="Open a .lean file to begin")
        root.title("Local Lean IDE")
        root.geometry("1050x700")
        root.minsize(650, 420)

        bar = ttk.Frame(root, padding=4)
        bar.pack(fill="x")
        for label, command in (
            ("New", self.new_file), ("Open", self.open_file),
            ("Save", self.save), ("Toolchain...", self.choose_toolchain),
            ("Restart Lean", self.restart), ("Goal", self.request_goal)):
            ttk.Button(bar, text=label, command=command).pack(side="left", padx=2)

        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=5, pady=3)
        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, weight=3)
        panes.add(right, weight=2)
        self.editor = self.text_box(left, editable=True)
        self.editor.configure(undo=True, font=("Consolas", 13), wrap="none")
        self.editor.tag_configure("diagnostic", underline=True, foreground="#b42318")
        ttk.Label(right, text="Proof state").pack(anchor="w", padx=3)
        self.goals = self.text_box(right, height=9)
        self.goals.configure(font=("Consolas", 12))
        ttk.Label(right, text="Diagnostics (double-click to jump)").pack(anchor="w", padx=3)
        self.diagnostics = tk.Listbox(right, height=7, exportselection=False)
        self.diagnostics.pack(fill="both", expand=True)
        self.diagnostics.bind("<Double-Button-1>", self.jump_diagnostic)
        ttk.Label(right, text="Lean server log").pack(anchor="w", padx=3)
        self.log = self.text_box(right, height=5)
        ttk.Label(root, textvariable=self.status, padding=5).pack(fill="x")

        self.editor.bind("<<Modified>>", self.on_modified)
        self.editor.bind("<KeyRelease>", self.cursor_event)
        self.editor.bind("<ButtonRelease-1>", self.cursor_event)
        root.bind("<Control-s>", lambda e: self.save())
        root.bind("<Control-o>", lambda e: self.open_file())
        root.bind("<Control-n>", lambda e: self.new_file())
        root.bind("<F5>", lambda e: self.restart())
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.after(40, self.poll)
        if file:
            self.load(Path(file))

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
                path.touch()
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
        self.file = path.resolve()
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.saved_text = text
        self.title()
        self.restart()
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
        else:
            self.restart()
        return True

    def choose_toolchain(self):
        if messagebox.askyesno("Toolchain", "Use the default Lean/Lake from PATH?\nChoose No to select a specific bin directory."):
            self.toolchain = None
        else:
            folder = filedialog.askdirectory(title="Select Lean toolchain bin directory")
            if not folder:
                return
            self.toolchain = folder
        self.restart()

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
        self.stop()
        self.last_cursor = None
        self.clear_diagnostics()
        self.show(self.goals, "")
        self.show(self.log, "")
        if self.file is None:
            self.status.set("Open or save a .lean file first")
            return
        try:
            self.backend = LeanBackend(self.file, self.text(), self.on_backend, self.toolchain)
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

    def poll(self):
        if self.backend:
            self.backend.poll()
        self.root.after(40, self.poll)

    def quit(self):
        if self.confirm_discard():
            self.stop()
            self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="Local Lean IDE")
    parser.add_argument("file", nargs="?")
    parser.add_argument("--toolchain", help="Directory containing lean and lake executables")
    args = parser.parse_args()
    root = tk.Tk()
    IDE(root, args.file, args.toolchain)
    root.mainloop()


if __name__ == "__main__":
    main()
