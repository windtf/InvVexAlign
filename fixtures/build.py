#!/usr/bin/env python3
"""Build the fixtures for x86-64 and AArch64 and record how it was done.

    python3 fixtures/build.py            build everything and rewrite manifest.json
    python3 fixtures/build.py --check    build into a scratch folder and compare
                                         with the committed manifest

Only the standard library, clang and lld are needed. The outputs carry no build
ID or timestamp, so the same compiler gives the same bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import samples

HERE = pathlib.Path(__file__).resolve().parent
SOURCES = HERE / "src"
OUTPUT = HERE / "build"
MANIFEST = HERE / "manifest.json"

TARGETS = {"x86_64": "x86_64-linux-gnu", "aarch64": "aarch64-linux-gnu"}
CFLAGS = [
    "-std=c17",
    "-O1",
    "-ffreestanding",
    "-fPIC",
    "-fomit-frame-pointer",
    # The two bit-flip functions are the experiment. Keep clang from rewriting
    # one loop shape into another.
    "-fno-vectorize",
    "-fno-slp-vectorize",
    "-fno-unroll-loops",
    "-fno-stack-protector",
    "-fno-asynchronous-unwind-tables",
    "-Wall",
    "-Wextra",
    "-Werror",
]
LINK = ["-nostdlib", "-fuse-ld=lld", "-Wl,--build-id=none"]

#: Each library with its source, and with flags of its own if it has any.
LIBRARIES = {
    "bitflip": ["bitflip.c"],
    # Built for size, a loop starts with its test instead of ending with it.
    "bitflip_small": ["bitflip.c", "-Oz"],
    "bitflip_mutants": ["bitflip_mutants.c"],
    "step": ["step.c"],
    "mix": ["mix.c"],
    "alias": ["alias.c"],
}
HARNESS = ["harness.c", "bitflip.c", "bitflip_mutants.c", "mix.c"]


def tool(name: str) -> str:
    """Find a tool under its plain name or its versioned LLVM 18 name."""
    for candidate in (os.environ.get(name.upper().replace("-", "_")), name, f"{name}-18"):
        if candidate and shutil.which(candidate):
            return candidate
    sys.exit(f"fixtures: cannot find {name}; install clang, lld and llvm (version 18)")


def run(command: list[str], text: str | None = None) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True, cwd=SOURCES, input=text).stdout


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output: pathlib.Path) -> dict:
    clang, objdump, nm = tool("clang"), tool("llvm-objdump"), tool("llvm-nm")
    versions = {
        "clang": run([clang, "--version"]).splitlines()[0],
        "lld": run([tool("ld.lld"), "--version"]).strip(),
    }
    files: dict[str, dict] = {}
    for isa, triple in TARGETS.items():
        folder = output / isa
        folder.mkdir(parents=True, exist_ok=True)
        base = [clang, f"--target={triple}", *CFLAGS]
        for name, (source, *flags) in LIBRARIES.items():
            library = folder / f"{name}.so"
            # Relative source paths keep the build folder out of the output.
            run([*base, *flags, *LINK, "-shared", source, "-o", str(library)])
            listing = run([objdump, "-d", "--no-show-raw-insn", str(library)])
            listing = re.sub(r"^.*:\s+file format", f"{name}.so:\tfile format", listing, flags=re.M)
            (folder / f"{name}.dis").write_text(listing.strip() + "\n")
            symbols = {}
            for line in run([nm, "--defined-only", "--print-size", str(library)]).splitlines():
                parts = line.split()
                if len(parts) == 4 and parts[2] == "T":
                    symbols[parts[3]] = {"address": int(parts[0], 16), "size": int(parts[1], 16)}
            files[f"{isa}/{name}.so"] = {
                "sha256": sha256(library),
                "source": source,
                "source_sha256": sha256(SOURCES / source),
                "symbols": symbols,
                **({"further cflags": flags} if flags else {}),
            }
        library = folder / "samples.so"
        run([clang, f"--target={triple}", *LINK, "-shared", "-x", "assembler", "-", "-o", str(library)], samples.source(isa))
        files[f"{isa}/samples.so"] = {"sha256": sha256(library), "source": "../samples.py", "source_sha256": sha256(HERE / "samples.py")}
        harness = folder / "harness"
        run([*base, *LINK, "-static", *HARNESS, "-o", str(harness)])
        files[f"{isa}/harness"] = {"sha256": sha256(harness), "source": " ".join(HARNESS)}
    return {
        "compiler": versions,
        "cflags": CFLAGS,
        "ldflags": LINK,
        "targets": TARGETS,
        "files": files,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="compare a fresh build with the committed manifest")
    if not parser.parse_args().check:
        manifest = build(OUTPUT)
        MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        print(f"fixtures: built {len(manifest['files'])} files with {manifest['compiler']['clang']}")
        return 0

    committed = json.loads(MANIFEST.read_text())
    with tempfile.TemporaryDirectory() as scratch:
        fresh = build(pathlib.Path(scratch))
    if fresh["compiler"] != committed["compiler"]:
        print("fixtures: this compiler is not the pinned one, so the bytes may differ")
        print(f"  pinned: {committed['compiler']}\n  here:   {fresh['compiler']}")
    changed = [n for n in committed["files"] if fresh["files"].get(n, {}).get("sha256") != committed["files"][n]["sha256"]]
    for name in changed:
        print(f"fixtures: {name} differs from the committed manifest")
    if not changed:
        print(f"fixtures: all {len(committed['files'])} files match the committed manifest")
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
