# UI architecture — Code - OSS foundation

## Decision

The production UI is based directly on the user's fork of Code - OSS:

- Repository: https://github.com/lxhzt/vscode
- Working branch: lean-proof-studio
- Lean extension: extensions/lean-classroom

This is not a WPF recreation of VS Code. The application inherits the actual
Code - OSS desktop shell and Monaco editor from the upstream source tree.

## Reused upstream architecture

- Electron desktop process and renderer architecture
- TypeScript workbench and service/contribution structure
- Monaco editor core and editor models
- Workbench layout, activity bar, sidebar, panel, status bar, command palette,
  menus, keyboard bindings, and theme service
- Built-in extension architecture for Lean-specific views and commands

Useful source locations in the Code - OSS fork:

- src/vs/workbench/workbench.desktop.main.ts
- src/vs/workbench/workbench.common.main.ts
- src/vs/workbench/browser/workbench.ts
- src/vs/workbench/browser/layout.ts
- src/vs/workbench/browser/parts/sidebar/sidebarPart.ts
- src/vs/workbench/browser/parts/panel/panelPart.ts
- src/vs/editor/

## Lean-specific UI layer

The built-in extension lives in the Code - OSS fork under
extensions/lean-classroom. It currently contributes:

- Lean Proof activity-bar container
- Proof Overview, Current Goals, and Axiom Audit views
- Lean 4 file association and basic syntax grammar
- Verify and Refresh commands
- Lean-specific editor command shortcut
- Runtime, verification timeout, and allowed-axiom settings

The current Verify action is deliberately a placeholder. It must not display
a successful result until the real Lean backend has returned one.

## Backend boundary

The existing Lean implementation remains in this repository:

- local-ide/lean_backend.py — Lean LSP process adapter
- local-ide/lsp.py — JSON-RPC/LSP transport
- local-ide/runtime.py — bundled Lean/Mathlib runtime discovery
- local-ide/proof_check.py — compilation and transitive axiom audit

The UI must communicate with the backend through a process/LSP boundary.
The extension must not import Python modules or Lean internals. This preserves
the ability to replace or upgrade the Lean runtime without redesigning the UI.

## How the other forked projects are used

- Monaco: already represented by the editor core inside Code - OSS; its
  standalone fork is a reference for editor APIs and implementation details.
- Fluent UI: candidate source for additional Fluent-style web components in
  extension webviews, if a concrete component is needed.
- Adobe Spectrum Web Components: candidate source for accessible web
  components; do not mix its component system into the workbench without need.
- IntelliJ Community: study its tool-window organization and IDE interaction
  patterns; its JVM platform is not a drop-in dependency for the Electron app.
- WinUI / WinUI Gallery: study native Windows controls and Fluent styling;
  C#/XAML controls cannot be embedded directly into the Electron workbench.

Do not combine all seven projects into one application. Reuse source only
where the language, runtime, component model, and license are compatible.
Preserve each copied component's license and copyright notices.

## Packaging implications

Code - OSS is an Electron desktop application. Its normal Windows distribution
is a portable application directory containing the executable and resources,
not a lone native executable. If a single-file EXE remains a hard requirement,
a self-extracting launcher can be designed later to unpack the application
into a persistent cache. This packaging decision is separate from the UI
architecture and should be tested after the UI and backend integration work.
