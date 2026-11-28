# Third-party notices

This UI showcase includes code from open-source packages and retains their
upstream licenses and copyright notices. During packaging,
`scripts/collect-licenses.mjs` scans the installed npm dependency tree and
copies available LICENSE, LICENCE, NOTICE and COPYING files into
`licenses/dependencies/`. That folder is included in the portable Windows
build. The project license is included separately as
`licenses/PROJECT-APACHE-2.0.txt`.

## Direct dependencies

| Component | Source | Version | License | Use |
|---|---|---:|---|---|
| Monaco Editor | https://github.com/microsoft/monaco-editor | 0.58.0 | MIT | Actual code editor and worker |
| Fluent UI React Components | https://github.com/microsoft/fluentui | 9.75.3 | MIT | Buttons, tabs, badges, inputs and component primitives |
| React / React DOM | https://github.com/facebook/react | 19.1.1 | MIT | UI rendering |
| Electron | https://github.com/electron/electron | 45.5.0 | MIT | Bundled desktop runtime |
| Vite | https://github.com/vitejs/vite | 7.1.12 | MIT | Build tooling |

Fluent UI's upstream repository notes that some referenced fonts and icons
have separate terms. This showcase uses its own small inline SVG glyphs and
system fonts, and does not bundle those separately licensed assets.

## Project license

The UI showcase resides in the Local Lean IDE repository and includes the
repository's Apache License 2.0 text in `licenses/PROJECT-APACHE-2.0.txt`.

## Repositories used for reference only

- **Visual Studio Code / Code - OSS**: MIT. Its complete workbench is tightly
  integrated with VS Code services and the extension host. This project
  reuses Monaco as a modular editor instead of copying the entire workbench.
- **Adobe Spectrum Web Components**: Apache-2.0. Used as a design reference;
  its components are not bundled.
- **Microsoft WinUI and WinUI Gallery**: MIT. Used as Windows design/control
  references; their code is not bundled.
- **JetBrains IntelliJ Community**: no JetBrains source code is copied. The
  fork's current root terms include additional JetBrains Open-Source Build
  Terms and identify Apache 2.0 third-party/open-source components.

The generated dependency license directory should be reviewed whenever
package versions change. It is not a substitute for a release-time license
audit of the complete dependency tree.
