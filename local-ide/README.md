# Local Lean IDE (prototype v0.1)

A standalone desktop editor for Lean 4. No changes to Lean's kernel,
compiler, Lake or server, and no third-party Python packages.

## Requirements

- Python 3.10+ with tkinter (check with `python -m tkinter`).
- An installed Lean 4 toolchain providing lean and optionally lake.
  Installing Python/Lean is outside this prototype. The IDE itself does
  not download anything. Lake and Elan can still download dependencies
  or toolchains according to the project and local configuration.

## Run

From this fork's local-ide branch, open a terminal at the repository root:

    python local-ide/main.py local-ide/examples/Basic.lean

On Windows, use py instead of python if needed. To explicitly select a
toolchain, pass its bin directory (not the executable):

    python local-ide/main.py --toolchain "C:\path\to\lean\bin" local-ide/examples/Basic.lean

The Toolchain button can also switch between PATH and a selected bin
directory. This selection is per session. Restart Lean restarts the
server with the current editor buffer. The IDE does not build Lean itself.
For a custom source build, select the bin directory of the built toolchain.

Open a .lean file in a Lake project to use lake serve from the nearest
ancestor containing lakefile.lean or lakefile.toml. Otherwise the IDE
starts lean --server in the file's directory. With Elan on PATH,
the project's lean-toolchain file selects the version. The selected
bin directory instead bypasses the PATH shims. Use trusted Lean projects:
elaboration and build scripts can execute local code.

Mathlib is not bundled; open a configured Mathlib-dependent Lake project
with its matching toolchain and built dependencies.

## Architecture

    main.py         Tk user interface and document lifecycle
    lean_backend.py Lean adapter, LSP session, toolchain selection
    lsp.py          UTF-8 JSON-RPC framing, stdio process transport

The adapter exposes change, saved, goal, poll and close methods and emits
ready, diagnostics, goal, progress, log, error and exit events. The UI
does not construct JSON-RPC messages. The transport has no Lean-specific
knowledge. To support a newer Lean version, change the executable path;
if the protocol changes, adapt lean_backend.py rather than the UI.

This fork's Lean server advertises incremental text synchronization.
The adapter sends a single ranged replacement, uses UTF-16 positions,
and cancels stale goal requests. The proof panel uses $/lean/plainGoal,
not the web-based Infoview.

## Features and scope

- Single-document editing, open/new/save, undo/redo through Tk.
- Live diagnostics with error underlines and double-click navigation.
- Plain-text proof goals at the cursor, server logs and progress.
- Toolchain selection and restart.

Not yet implemented: tabs, project tree, syntax highlighting, completion,
Unicode input shortcuts, semantic highlighting, rich Infoview widgets,
persistent preferences, native installer, or full project management.
This is an initial prototype, not a replacement for the official VS Code
extension. No real Lean integration or GUI test has been run in the
authoring environment.

## Tests

    python -m unittest discover -s local-ide -v

Tests use a fake transport and cover framing, UTF-16 positions, project
discovery, document synchronization and stale responses. They do not
replace a live integration test. For manual testing, open Basic.lean,
move the cursor across tactics, introduce a type error, save/restart,
and try a second installed toolchain. Check that diagnostics and goals
update and that the window closes cleanly.
