# Lean UI Showcase — superseded prototype

This WPF / .NET 8 program was an early visual-only mockup. It is retained for
historical comparison only and is **not** the production UI architecture.

The UI direction has changed to a direct Code - OSS foundation:

- UI source repository: https://github.com/lxhzt/vscode/tree/lean-proof-studio
- Built-in extension: extensions/lean-classroom
- Existing Monaco editor and VS Code workbench are reused from the fork.
- The Lean backend remains separate in this repository.

Do not extend this WPF prototype for production. The next UI work should be
made in the Code - OSS fork so that we reuse the actual upstream workbench,
editor, panels, theme system, and extension architecture.
