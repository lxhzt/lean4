"""Stage every Mathlib dependency from its locked Lake manifest.

Copy complete library artifacts, including module-system sidecars, native
libraries and source trees. No Lake/network dependency at application runtime.
"""
import argparse
import json
import os
from pathlib import Path
import shutil


def link_or_copy(source, destination):
    try:
        os.link(source, destination)
        return destination
    except OSError:
        return shutil.copy2(source, destination)


def stage_mathlib(source, destination):
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    manifest = json.loads((source / "lake-manifest.json").read_text(encoding="utf-8"))
    version = (source / "lean-toolchain").read_text(encoding="utf-8").strip()
    packages = [(manifest["name"], source, None)]
    for package in manifest["packages"]:
        path = source / manifest["packagesDir"] / package["name"]
        if package.get("subDir"):
            path /= package["subDir"]
        packages.append((package["name"], path, package["rev"]))
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    entries = []
    for name, path, revision in packages:
        library = path / ".lake" / "build" / "lib"
        if not (library / "lean").is_dir():
            raise FileNotFoundError("Missing built library for " + name)
        target = destination / name
        # Include source and license files; omit VCS and generated build caches.
        shutil.copytree(path, target / "source", ignore=shutil.ignore_patterns(
            ".git", ".lake", "node_modules", "__pycache__"), copy_function=link_or_copy)
        shutil.copytree(library, target / "lib", copy_function=link_or_copy)
        source_private = {p.relative_to(library).as_posix() for p in library.rglob("*.olean.private")}
        staged_private = {p.relative_to(target / "lib").as_posix() for p in (target / "lib").rglob("*.olean.private")}
        if source_private != staged_private:
            missing = sorted(source_private - staged_private)
            extra = sorted(staged_private - source_private)
            raise RuntimeError("Private OLean staging mismatch for " + name +
                               ": missing=" + repr(missing[:10]) + ", extra=" + repr(extra[:10]))
        entries.append({"name": name, "revision": revision,
                        "lib": name + "/lib/lean", "src": name + "/source"})
    math = destination / manifest["name"]
    # Fail closed if even one Mathlib module is absent (not merely root import).
    sources = list((math / "source" / "Mathlib").rglob("*.lean"))
    if not sources:
        raise RuntimeError("Mathlib source tree empty")
    sources.append(math / "source" / "Mathlib.lean")
    missing = [str(p.relative_to(math / "source")) for p in sources
               if not (math / "lib" / "lean" /
                       p.relative_to(math / "source").with_suffix(".olean")).is_file()]
    if missing:
        raise RuntimeError("Incomplete Mathlib: " + str(len(missing)) + " modules: " + repr(missing[:20]))
    (destination / "manifest.json").write_text(json.dumps({
        "toolchain": version, "packages": entries, "mathlib_modules": len(sources),
        "olean_private_files": sum(len(list((destination / p["name"] / "lib").rglob("*.olean.private"))) for p in entries),
        "lake_manifest": manifest,
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination")
    args = parser.parse_args()
    stage_mathlib(args.source, args.destination)
