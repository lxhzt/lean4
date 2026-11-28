# University mathematics proof checker — v2 candidate

This branch is independent of v1. The intended release is one Windows x64
EXE with private Lean 4 v4.36.0, Mathlib v4.36.0 and every dependency
locked in Mathlib's manifest. No separately installed Lean, Elan, Python
or VS Code should be needed.

## Build

The separate Windows v2 workflow retrieves the pinned release and Mathlib
cache and runs a real proof suite before publishing an artifact. The
runtime bundle contains all Mathlib source modules and their corresponding
compiled .olean files, all staged dependency sources and library artifacts,
including module sidecars and licenses. Packaging fails if a Mathlib
module is missing. Cache and package completeness still require real
build verification. ProofWidgets rendering and online search are not
implemented by this GUI.

For local build, prepare the complete Windows Lean distribution and
Mathlib v4.36.0 checkout using that exact toolchain, with the full cache
populated. Use a Windows x64 MSVC developer prompt, Python 3.12 with Tk,
and PyInstaller 6.19.0 (build-time dependencies only).

    python -m unittest discover -s local-ide -v
    python local-ide/build_windows.py --runtime D:\Lean --mathlib D:\Mathlib --output LocalLeanIDE-v2.exe

The outer native launcher is statically linked to the C++ runtime; the
small embedded frontend is frozen with Python and Tk. Large Mathlib and
Lean files live in a ZIP64 overlay, avoiding the size limits of a single
PyInstaller archive. On launch the program extracts the payload into a
temporary folder, uses private absolute executable paths, and attempts
cleanup on exit. Disk requirements, Windows loader support for a large
overlay, antivirus warnings, cold-start time, and artifact size must be
verified; persistent runtime caching is future work.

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
embedded runtime loading; launcher.cpp: native launcher; build_windows.py:
single-file packaging; teaching_cases.py: real proof acceptance tests.

The default teaching environment uses direct Lean, not an arbitrary
project's Lake build scripts. Single-file submissions and internal
definitions are supported by design. Arbitrary multi-file Lake projects,
completion, highlighting, Unicode shortcuts, offline theorem search,
rich widgets, and AI integration remain future work. The Mathlib
dependency set includes LeanSearchClient but online search itself is
not an offline capability.

## Release gates

Unit tests, complete Mathlib staging, CLI import smoke test, real classroom
proofs, packaged EXE startup, Tk and LSP diagnostics, and axiom audit must
pass before upload. Hosted Windows testing is not a clean offline Windows
10/11 desktop certification. Verify both on ordinary-user machines with
no development tools before distributing. ARM64/x86 are not certified.
This source commit is not a verified executable.
