# Lean UI Showcase

A standalone Windows desktop UI prototype for the university mathematics proof-checking application.

- WPF / .NET 8
- No third-party NuGet packages
- No Lean runtime, Mathlib, compiler, or proof-checking backend
- Demo proof actions are explicitly simulated
- UI structure takes inspiration from VS Code workbench, IntelliJ tool windows, and Microsoft Fluent design language

## Build

On Windows with the .NET 8 SDK:

```powershell
dotnet publish .\LeanUIShowcase.csproj -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true
```

The publish output is a standalone Windows x64 executable with the .NET runtime included. It is a UI prototype only.

## Source projects studied

- VS Code: https://github.com/microsoft/vscode (MIT)
- IntelliJ Platform: https://github.com/JetBrains/intellij-community (review applicable module licenses)
- Fluent UI: https://github.com/microsoft/fluentui (review package-specific licenses)
- WinUI: https://github.com/microsoft/microsoft-ui-xaml (MIT)
- WinUI Gallery: https://github.com/microsoft/WinUI-Gallery (MIT)
- Adobe Spectrum Web Components: https://github.com/adobe/spectrum-web-components (Apache-2.0)
- Monaco Editor: https://github.com/microsoft/monaco-editor (MIT)

This prototype currently reimplements the selected visual patterns in WPF rather than embedding incompatible React/TypeScript/WinUI widgets. No third-party source files are copied into this folder.
