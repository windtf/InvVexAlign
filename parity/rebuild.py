#!/usr/bin/env python3
"""Build the reference programs with the compilers of the time.

    python3 parity/rebuild.py            build into binaries/ (needs Docker and the network)
    python3 parity/rebuild.py --check    build into a scratch folder and compare

The compilers are pinned in toolchain.json: container images by digest, Debian
packages by SHA-256. The compilers themselves run without a network. The flags
are the ones in the authors' makefiles.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
BINARIES = HERE / "binaries"
TOOLCHAIN = json.loads((HERE / "toolchain.json").read_text())
CACHE = HERE.parent / ".tools" / "parity"

GCC, CLANG, LINK = "gcc-4.9.2", "clang-3.4", "ld-2.24"
_TSVC = "-std=c99 -msse4.2"
#: Each binary: the compiler, its flags, the source, and how to link it.
RECIPES = {
    "tsvc-gcc-O1": (GCC, f"{_TSVC} -O1", "TSVC/clean.c", "ld -T TSVC/static_segments.ld"),
    "tsvc-gcc-O3": (GCC, f"{_TSVC} -O3", "TSVC/clean.c", "ld -T TSVC/static_segments.ld"),
    "tsvc-clang-O3": (CLANG, f"{_TSVC} -O3", "TSVC/clean.c", "ld -T TSVC/static_segments_llvm.ld"),
    "paper_example-gcc-O1": (GCC, "-std=c99 -O1", "paper_example/source.c", "gcc"),
    "strlen-gcc-O1": (GCC, "-std=c99 -O1", "strlen/source.c", "gcc"),
    "aplas17-gcc-O0": (GCC, "-std=c99 -O0", "aplas17/source.c", "gcc"),
    "aplas17-gcc-O1": (GCC, "-std=c99 -O1", "aplas17/source.c", "gcc"),
}


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packages() -> pathlib.Path:
    """The pinned Debian packages, fetched once."""
    CACHE.mkdir(parents=True, exist_ok=True)
    for package in TOOLCHAIN["gcc"]["packages"]:
        path = CACHE / pathlib.PurePosixPath(package["file"]).name
        if not path.exists():
            with urllib.request.urlopen(TOOLCHAIN["gcc"]["mirror"] + package["file"], timeout=60) as reply:
                path.write_bytes(reply.read())
        if sha256(path) != package["sha256"]:
            path.unlink()
            sys.exit(f"build: {path.name} does not have the pinned SHA-256")
    return CACHE


def in_container(image: str, output: pathlib.Path, script: list[str], *mounts: str) -> None:
    shared = [f"{HERE / 'sources'}:/sources:ro", f"{output}:/output", *mounts]
    command = ["docker", "run", "--rm", "--network", "none", "--workdir", "/sources"]
    for mount in shared:
        command += ["--volume", mount]
    owner = f"chown -R {os.getuid()}:{os.getgid()} /output"
    done = subprocess.run([*command, "--entrypoint", "/bin/sh", image, "-c", " && ".join([*script, owner])], capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"build: {image} failed\n{done.stdout[-2000:]}{done.stderr[-2000:]}")


def build(output: pathlib.Path) -> None:
    compiled = {GCC: ["dpkg --install --force-depends /packages/*.deb >/dev/null 2>&1"], CLANG: []}
    linked = []
    for name, (compiler, flags, source, link) in RECIPES.items():
        program = {GCC: "gcc-4.9", CLANG: "clang"}[compiler]
        compiled[compiler].append(f"{program} {flags} -c {source} -o /output/{name}.o")
        # The authors discard the linker's warnings too: there is no entry point.
        linked.append(f"{link} /output/{name}.o -o /output/{name} 2>/dev/null")
        linked.append(f"(cd /output && objdump -d -M suffix {name} > {name}.dis)")
    in_container(TOOLCHAIN["gcc"]["image"], output, compiled[GCC], f"{packages()}:/packages:ro")
    in_container(TOOLCHAIN["clang"]["image"], output, compiled[CLANG] + linked)
    for path in output.glob("*.o"):
        path.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="change nothing, fail if a fresh build differs")
    check = parser.parse_args().check
    with tempfile.TemporaryDirectory() as scratch:
        fresh = pathlib.Path(scratch)
        build(fresh)
        names = [file for name in RECIPES for file in (name, f"{name}.dis")]
        changed = [n for n in names if not (BINARIES / n).exists() or sha256(BINARIES / n) != sha256(fresh / n)]
        if not check:
            BINARIES.mkdir(exist_ok=True)
            for name in changed:
                shutil.copy(fresh / name, BINARIES / name)
    print(f"build: {len(names)} files, {len(changed)} {'differ' if check else 'new or changed'}")
    for name in changed if check else ():
        print(f"build: {name} differs")
    return 1 if changed and check else 0


if __name__ == "__main__":
    sys.exit(main())
