# Lean Proof Studio — UI Showcase

This is a standalone, UI-only prototype for the Local Lean IDE.

It is intentionally separate from the Lean backend and does not contain Lean,
Mathlib, Lake, a proof checker, or any compiler. The verification button is a
demonstration interaction and must never be interpreted as a real proof result.

## Design and source reuse

- **Monaco Editor** is used as the actual code editor component.
- **Fluent UI React** supplies the primary control and component system.
- The overall workbench composition is informed by VS Code.
- Adobe Spectrum and WinUI Gallery are reference material for visual hierarchy
  and control behavior; they are not bundled as competing component systems.
- The Lean backend is represented by a small TypeScript service interface so a
  later Python/Lean process can be connected without rewriting the UI.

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

The portable build bundles Electron's Chromium/Node runtime and the UI assets.
It does not require a separate browser installation. The resulting file is
written to `release/`.

## Current limitations

- Proof results, goals, diagnostics, and axiom information are illustrative.
- No Lean executable is launched.
- Open and Save operate on local `.lean` files; the proof engine is not connected.
- The UI is a prototype, not yet merged into the functional v3 branch.
