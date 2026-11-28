# University mathematics proof checker — v2 candidate

This branch is independent of v1. The release is a Windows x64 application
consisting of **LocalLeanIDE-v2.exe + Mathlib-v4.36.0-Windows-x64.zip**.
The EXE contains the GUI and private Lean 4 v4.36.0 runtime. The adjacent
version-locked ZIP contains Mathlib v4.36.0, its complete transitive
dependency sources, compiled .olean files, private/server sidecars, native
libraries, and licenses. No separately installed Lean, Elan, Python,
VS Code, or network connection is needed at runtime. Keep the ZIP beside
the EXE; the application extracts both into a private temporary directory
on launch. This is a two-file portable distribution, not a one-file EXE.

## Build

The separate Windows v2 workflow retrieves the pinned Lean release and
Mathlib cache, builds all Mathlib targets and the module-system private
artifacts, then checks a real Mathlib import. It stages the entire dependency
set and verifies source-to-staged private sidecar parity. The EXE and Mathlib
ZIP are packaged separately; the Mathlib ZIP is not a source-only archive.
The builder fails if a Mathlib module or required sidecar is absent.

For local build, prepare the complete Windows Lean distribution and
Mathlib v4.36.0 checkout using that exact toolchain, with the full cache
populated. Use a Windows x64 MSVC developer prompt, Python 3.12 with Tk,
and PyInstaller 6.19.0 (build-time dependencies only).

    python -m unittest discover -s local-ide -v
    python local-ide/build_windows.py --runtime D:\Lean --mathlib D:\Mathlib --output LocalLeanIDE-v2.exe

The builder creates the EXE and its matching Mathlib ZIP in the same
directory. Do not rename the ZIP independently: its versioned filename is
recorded inside the EXE. The native launcher is statically linked to the
C++ runtime; the small GUI frontend is frozen with Python and Tk. The EXE
contains a ZIP64 overlay for the Lean runtime, while the large Mathlib data
is a separate ZIP64 archive. On launch the program extracts both into a
temporary folder, uses private absolute executable paths, and attempts
cleanup on exit. Disk requirements, startup time, antivirus warnings,
archive size, and Windows compatibility must be verified.

## Proof checking

Paste a complete Lean source or open a file. New documents start with
import Mathlib. Click Verify (F5) to compile the snapshot into a temporary
module and run a separate audit invocation, which collects transitive axiom
dependencies for named theorem declarations found in that module.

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
load embedded Lean and adjacent Mathlib archive; launcher.cpp: native
launcher; build_windows.py: EXE plus data-archive packaging;
teaching_cases.py: real proof acceptance tests.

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
diagnostics, and axiom audit must pass before upload. Hosted Windows testing
is not a clean offline Windows 10/11 desktop certification. Verify on
ordinary-user Windows 10/11 machines with no development tools before
distributing. ARM64/x86 are not certified.
This source commit is not a verified executable.
