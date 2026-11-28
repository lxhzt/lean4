# Lean Proof Studio — UI Showcase

This is a standalone, UI-only prototype for the Local Lean IDE.

It is intentionally separate from the Lean backend and does not contain Lean,
Mathlib, Lake, a proof checker, or any compiler. The verification button is a
demonstration interaction and must never be interpreted as a real proof result.

## Design and source reuse

- **Monaco Editor 0.58.0** is used as the actual code editor component.
- **Fluent UI React 9.75.3** supplies the primary control and component system.
- The overall workbench composition is informed by VS Code.
- Adobe Spectrum and WinUI Gallery are reference material for visual hierarchy
  and control behavior; they are not bundled as competing component systems.
- The Lean backend is represented by a small TypeScript service interface so a
  later Python/Lean process can be connected without rewriting the UI.
- See [SOURCE_REUSE.md](SOURCE_REUSE.md) for the source and license map.

## Run in development

Requirements: Node.js 22.12+ and npm.

```powershell
cd ui-showcase
npm install
npm run dev
```

## Build a Windows portable executable

```powershell
npm run dist:win
```

The build bundles Electron 45.5.0's Chromium/Node runtime and the UI assets.
It does not require a separate browser or Node.js installation on the target
computer. The resulting portable executable is written to `release/`.

Before packaging, the build collects available license and notice files from
the installed npm dependency tree into `licenses/dependencies/`.

## Current limitations

- Proof results, goals, diagnostics, and axiom information are illustrative.
- No Lean executable is launched.
- Open and Save operate on local `.lean` files; the proof engine is not connected.
- The UI is a prototype, not yet merged into the functional v3 branch.
