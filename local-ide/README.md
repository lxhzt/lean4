# University mathematics proof checker — v3 UI candidate

This branch is the independent v3 line, based on the successful v2 candidate.
The Windows x64 distribution consists of **LocalLeanIDE-v3.exe** and its
matching **Mathlib-v4.36.0-Windows-x64.zip**. The EXE contains the GUI,
Lean 4 v4.36.0 runtime, and a manifest that cryptographically identifies
the matching Mathlib data archive. The adjacent ZIP contains Mathlib,
all pinned dependencies, compiled .olean files, private/server sidecars,
native libraries, and licenses.

## First launch and persistent installation

The native launcher caches the extracted GUI frontend under the persistent
data directory. It sets TEMP and TMP to a subdirectory on the selected data
drive by default, so the small PyInstaller bootstrap does not fill the
system temporary drive.

The Python frontend then installs Lean and Mathlib once into:

    <data directory>/runtimes/<bundle-id>/runtime/

The default data directory is LocalLeanIDE-data beside the EXE. If that
directory is not writable, the launcher falls back to:

    %LOCALAPPDATA%\UniversityProofChecker\LocalLeanIDE-v3

To select another drive explicitly, set LEAN_IDE_HOME before launching,
for example:

    $env:LEAN_IDE_HOME = 'E:\LeanData'
    & 'E:\Lean\LocalLeanIDE-v3.exe'

To choose a separate temporary directory, set LEAN_IDE_TEMP. The launcher
passes the selected paths to the GUI process. The GUI opens before the large Lean/Mathlib installation begins. On a first
launch, the editor remains responsive while an indeterminate progress bar
shows that the runtime is being installed in the background; proof verification
and live Lean mode stay disabled until installation completes. A completion
marker is written only after checking the Mathlib manifest, Lean runtime, and
required private module sidecar. Extraction is staged and published only after
validation. Interrupted staging directories are removed on the next attempt.

Subsequent launches validate the marker and key runtime files, then reuse
the persistent installation without extracting Lean or Mathlib again.
Closing the GUI does not delete the installed runtime or frontend cache.
Different bundle identities use separate runtime directories, allowing
version upgrades without mixing Lean and Mathlib files.

The Mathlib archive must remain beside the EXE and must come from the same
build. The embedded manifest stores its filename, size, SHA-256 identity,
Mathlib manifest digest, and bundle identity. On first install or repair,
the installer verifies the archive size, manifest digest, and full archive
SHA-256; ZIP CRCs are also checked as files are extracted. These expensive
checks are skipped on a normal cached launch.

This is a two-file portable distribution, not a single-file EXE. No
separately installed Lean, Elan, Python, VS Code, or network connection is
needed at runtime. The PyInstaller one-file frontend still uses its own
small temporary bootstrap extraction on each launch; this is distinct from
the large Lean/Mathlib installation, which is persistent.

## Build and CI

The v3 workflow builds on Windows x64 with Lean v4.36.0 and the matching
Mathlib tag. It retrieves the complete Mathlib cache, builds Mathlib and
the required private module sidecar, stages all dependencies, and runs
the real classroom proof acceptance cases.

The build creates the Mathlib ZIP first and embeds its SHA-256 identity in
the EXE. It then builds the native launcher and frozen GUI, embeds the Lean
runtime and metadata, and appends the v3 footer.

CI tests include:
- Python unit tests, including safe extraction and persistent cache reuse
- Mathlib import smoke test
- Real classroom proof and axiom-audit cases
- Packaged GUI, LSP, diagnostics, and goal retrieval with no system Lean
- First-run extraction into a persistent directory
- A second packaged launch proving the existing runtime is reused without
  rewriting its installation marker

For local build, prepare the complete Windows Lean distribution and
Mathlib v4.36.0 checkout using that exact toolchain, with the full cache
populated. Use a Windows x64 MSVC developer prompt, Python 3.12 with Tk,
and PyInstaller 6.19.0 (build-time dependencies only).

    python -m unittest discover -s local-ide -v
    python local-ide/build_windows.py --runtime D:\Lean --mathlib D:\Mathlib --output LocalLeanIDE-v3.exe

The builder creates the EXE and its matching Mathlib ZIP in the same
directory. Do not rename the ZIP independently: its versioned filename is
recorded inside the EXE.

## Desktop interface

This branch is based on the v3 functional line and focuses on the desktop
experience. The Tk/ttk interface uses a dark editor workspace, a dedicated
line-number gutter, clearer proof-result and diagnostics panels, a compact
toolbar, runtime readiness indicator, and cursor-position status. The UI
refresh uses only Python's standard Tk interface and does not add a runtime
package dependency. The proof engine and packaging behavior are inherited
from the v3 functional branch.

## Proof checking

Paste a complete Lean source or open a file. New documents start with
import Mathlib. Click Verify (F5) to compile the snapshot and run the axiom audit in one Lean
process. The audit command is appended to the temporary source, so Mathlib is
imported only once per verification. The default local verification timeout is
300 seconds, with no arbitrary 6 GB job-memory cap; the GUI remains responsive
and supports cancellation while Lean runs.

- Passed: each reported theorem has only allowed standard axioms.
- Incomplete: any reported theorem depends on sorryAx (including indirect
  dependence and admit).
- Extra axioms: any reported theorem uses axioms outside propext,
  Classical.choice, Quot.sound.
- Failed: source elaboration failed; timeout and cancellation are distinct.
- No theorem: no auditable named theorem, e.g. only #check or example.
- Audit error: no pass may be claimed.

A report is invalidated on edit. Audit checks statements as formalized,
not whether they faithfully translate the original mathematics question.
Anonymous examples and hidden declarations are not certified; use named
theorems for assessment. Arbitrary user-defined axioms are allowed by Lean
but are not accepted by the standard teaching policy when used by a
reported theorem.

## Security / release blocker

Lean can execute arbitrary metaprograms and access files/network as the
current user. The verification worker uses temporary files, a Windows
Job Object memory cap, timeout and cancellation. That is resource
management, not a security sandbox. Opening a document does not execute
it. Verification and optional live mode require explicit trust.
Do not run hostile or untrusted code; a genuine OS isolation boundary,
including filesystem and network restrictions, is required before this
can be certified for automatic grading of untrusted submissions.

## Architecture

main.py: Chinese teaching GUI; proof_check.py: compile and audit;
runtime.py: private runtime and dependency paths; lean_backend.py:
interactive LSP adapter; lsp.py: JSON-RPC; process_limits.py: worker
controls; mathlib_bundle.py: locked library staging; payload.py:
persistent one-time runtime installer and progress window; launcher.cpp:
native launcher and persistent GUI cache; build_windows.py: EXE plus
version-locked Mathlib archive packaging; teaching_cases.py: real proof
acceptance tests.

The default teaching environment uses direct Lean, not an arbitrary
project's Lake build scripts. Single-file submissions and internal
definitions are supported by design. Arbitrary multi-file Lake projects,
completion, highlighting, Unicode shortcuts, offline theorem search,
rich widgets, and AI integration remain future work. The Mathlib
dependency set includes LeanSearchClient but online search itself is
not an offline capability.

## Release gates

Unit tests, complete Mathlib staging, CLI import smoke test, real classroom
proofs, packaged EXE startup with its adjacent Mathlib ZIP, Tk and LSP
diagnostics, persistent first-run installation, second-run cache reuse,
and axiom audit must pass before upload. Hosted Windows testing is not a
clean offline Windows 10/11 desktop certification. Verify on ordinary-user
Windows 10/11 machines with no development tools before distributing.
ARM64/x86 are not certified.
