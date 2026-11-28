# Source reuse map

This file records which forked repositories supply code and which are used
only as design references.

## Directly reused components

### Monaco Editor

- Fork: https://github.com/lxhzt/monaco-editor
- Upstream package version used: `monaco-editor@0.58.0`
- License: MIT
- Reused: the actual editor implementation, text models, editor services,
  syntax-tokenization API, and web-worker integration.
- The npm package is the published ESM build corresponding to the fork's
  source tree. The Lean-specific Monarch tokenizer and theme are our adapter.

### Fluent UI React

- Fork: https://github.com/lxhzt/fluentui
- Source package: `packages/react-components/react-components`
- Package version used: `@fluentui/react-components@9.75.3`
- License: MIT
- Reused: FluentProvider, Button, Badge, TabList, Tab, Input, Divider,
  Tooltip and Text components.
- The Lean-specific workbench layout and inspector composition are our code.

## Design references, not copied code

### Visual Studio Code / Code - OSS

- Fork: https://github.com/lxhzt/vscode
- License: MIT
- Used for: activity rail, explorer/editor/inspector composition, tabs,
  bottom panel and status-bar conventions.
- The full workbench is not copied because it is coupled to VS Code's service
  container, extension host, workbench lifecycle and internal APIs. Monaco is
  the modular editor component reused here.

### Adobe Spectrum Web Components

- Fork: https://github.com/lxhzt/spectrum-web-components
- License: Apache-2.0
- Used for: reference on component density, hierarchy and polished control
  presentation. Not included as a runtime dependency.

### Microsoft WinUI / WinUI Gallery

- Forks:
  - https://github.com/lxhzt/microsoft-ui-xaml
  - https://github.com/lxhzt/WinUI-Gallery
- License: MIT
- Used for: reference on Windows window chrome, Fluent spacing, control states
  and accessibility. Not included as runtime dependencies.

### JetBrains IntelliJ Community

- Fork: https://github.com/lxhzt/intellij-community
- No JetBrains source code is copied. The fork's current root terms include
  additional JetBrains Open-Source Build Terms; individual components also
  carry their own licenses. Its interaction patterns are reference material
  only until a component-specific license review is completed.

## Backend boundary

The React UI calls the `demoProofService` through the interface in
`src/bridge.ts`. The real Python/Lean backend will later implement the same
boundary through Electron IPC. No Lean code or compiler logic belongs in the
renderer.
