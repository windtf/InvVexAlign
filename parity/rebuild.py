#!/usr/bin/env python3
"""Build the reference programs with the compilers of the time.

    python3 parity/rebuild.py            build everything again (needs Docker and the network)
    python3 parity/rebuild.py --check    build into a scratch folder and compare

The compilers are pinned in toolchain.json: container images by digest, Debian packages by
SHA-256. The compilers themselves run without a network. The flags are the ones in the
authors' makefiles. Four sets of files come out:

    binaries/                    the seven images that all comparisons use
    binaries/mutants/            some of them again, with one deliberate mistake each (mutants.toml)
    provenance/archived-layout/  the TSVC images as they were when the authors archived their runs
    provenance/authors-image/    what the authors' makefiles give for the three examples in their image

The third set differs from the first in one thing. The authors later added the kernel s115 and its
array ``aa``, which moved the other code. Without them every function lies where the archive says.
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
import tomllib
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
BINARIES = HERE / "binaries"
PROVENANCE = HERE / "provenance"
TOOLCHAIN = json.loads((HERE / "toolchain.json").read_text())
CACHE = HERE.parent / ".tools" / "parity"

GCC, CLANG = "gcc-4.9.2", "clang-3.4"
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
TSVC = tuple(name for name in RECIPES if name.startswith("tsvc"))
MUTANTS = tomllib.loads((HERE / "mutants.toml").read_text())
#: What the authors' makefiles call each image of an example.
THEIRS = {
    "paper_example-gcc-O1": "paper_example/opt1bin",
    "strlen-gcc-O1": "strlen/opt1bin",
    "aplas17-gcc-O0": "aplas17/opt0bin",
    "aplas17-gcc-O1": "aplas17/opt1bin",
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


def in_container(image: str, sources: pathlib.Path, output: pathlib.Path, script: list[str], *mounts: str) -> None:
    shared = [f"{sources}:/sources:ro", f"{output}:/output", *mounts]
    command = ["docker", "run", "--rm", "--network", "none", "--workdir", "/sources"]
    for mount in shared:
        command += ["--volume", mount]
    owner = f"chown -R {os.getuid()}:{os.getgid()} /output"
    done = subprocess.run([*command, "--entrypoint", "/bin/sh", image, "-c", " && ".join([*script, owner])], capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"build: {image} failed\n{done.stdout[-2000:]}{done.stderr[-2000:]}")


PROGRAM = {GCC: "gcc-4.9", CLANG: "clang"}


def compilers(sources: pathlib.Path, output: pathlib.Path, commands: dict[str, list[str]], linking: tuple[str, ...] = ()) -> None:
    """Run commands with each compiler, and link in the authors' image as they did."""
    if commands[GCC]:
        ready = "dpkg --install --force-depends /packages/*.deb >/dev/null 2>&1"
        in_container(TOOLCHAIN["gcc"]["image"], sources, output, [ready, *commands[GCC]], f"{packages()}:/packages:ro")
    if after := [*commands[CLANG], *linking]:
        in_container(TOOLCHAIN["clang"]["image"], sources, output, after)


def linking(recipe: str, name: str) -> str:
    # The authors discard the linker's warnings too: there is no entry point.
    return f"{RECIPES[recipe][3]} /output/{name}.o -o /output/{name} 2>/dev/null"


def build(sources: pathlib.Path, output: pathlib.Path, names: tuple[str, ...]) -> None:
    """Compile and link some of the recipes from a folder of sources."""
    output.mkdir(parents=True)
    commands: dict[str, list[str]] = {GCC: [], CLANG: []}
    for name in names:
        compiler, flags, source, _ = RECIPES[name]
        commands[compiler].append(f"{PROGRAM[compiler]} {flags} -c {source} -o /output/{name}.o")
    compilers(sources, output, commands, tuple(linking(name, name) for name in names))
    for path in output.glob("*.o"):
        path.unlink()


def build_mutants(sources: pathlib.Path, output: pathlib.Path) -> None:
    """Compile to assembly, change what mutants.toml says, and go on as usual.

    Assembly that nobody changed has to give the pinned image again. So a mutant
    differs from it by the described change alone.
    """
    output.mkdir(parents=True)
    parents = sorted({mutant["image"] for mutant in MUTANTS.values()})
    commands: dict[str, list[str]] = {GCC: [], CLANG: []}
    for name in parents:
        compiler, flags, source, _ = RECIPES[name]
        commands[compiler].append(f"{PROGRAM[compiler]} {flags} -S {source} -o /output/{name}.s")
    compilers(sources, output, commands)
    for name, mutant in MUTANTS.items():
        (output / f"{name}.s").write_text(changed(name, mutant, (output / f"{mutant['image']}.s").read_text()))
    commands = {GCC: [], CLANG: []}
    recipes = {name: name for name in parents} | {name: mutant["image"] for name, mutant in MUTANTS.items()}
    for name, recipe in recipes.items():
        compiler = RECIPES[recipe][0]
        commands[compiler].append(f"{PROGRAM[compiler]} -c /output/{name}.s -o /output/{name}.o")
    compilers(sources, output, commands, tuple(linking(recipe, name) for name, recipe in recipes.items()))
    for name in parents:
        if sha256(output / name) != sha256(BINARIES / name):
            sys.exit(f"build: {name} by way of assembly is not the pinned image")
        (output / name).unlink()
    for path in (*output.glob("*.o"), *output.glob("*.s")):
        path.unlink()


def changed(name: str, mutant: dict, assembly: str) -> str:
    """Assembly with one instruction of one function replaced."""
    head, start, rest = assembly.partition(f"\n{mutant['function']}:")
    body, end, tail = rest.partition(f"\n\t.size\t{mutant['function']},")
    lines = body.split("\n")
    places = [i for i, line in enumerate(lines) if " ".join(line.partition("#")[0].split()) == mutant["instruction"]]
    if not (start and end) or len(places) != 1:
        sys.exit(f"build: {name}: {mutant['function']} has {len(places)} times {mutant['instruction']!r}, not once")
    lines[places[0] : places[0] + 1] = [f"\t{line}" for line in mutant["becomes"]]
    return head + start + "\n".join(lines) + end + tail


def _without(text: str, pattern: str, replacement: str = "") -> str:
    """Make one change that has to be possible exactly once."""
    changed, count = re.subn(pattern, replacement, text, flags=re.DOTALL | re.MULTILINE)
    if count != 1:
        sys.exit(f"build: {pattern!r} fits {count} places in the authors' sources")
    return changed


def archived_sources(folder: pathlib.Path) -> None:
    """The TSVC sources without the kernel that the archived images did not have yet."""
    shutil.copytree(HERE / "sources" / "TSVC", folder / "TSVC")
    code = folder / "TSVC" / "clean.c"
    text = _without(code.read_text(), r"^TYPE s115\(int count\) \{.*?^\}\n")
    code.write_text(_without(text, r"^TYPE aa\[LEN2\]\[LEN2\][^\n]*\n"))
    for script in ("static_segments.ld", "static_segments_llvm.ld"):
        path = folder / "TSVC" / script
        text = _without(path.read_text(), r"^  seg_f : ORIGIN = 0x602000, LENGTH = 0x400\n")
        text = _without(text, r"^  SEGMENT_F : \{ \*\(\.data\) \} > seg_f\n")
        path.write_text(_without(text, r"ram   : ORIGIN = 0x603000", "ram   : ORIGIN = 0x602000"))


def authors_image(output: pathlib.Path) -> None:
    """Run the authors' own makefiles in their image, without their disassembler."""
    output.mkdir(parents=True)
    script = ["mkdir /tmp/bin", "printf '#!/bin/sh\\n' > /tmp/bin/stoke", "chmod +x /tmp/bin/stoke", "export PATH=/tmp/bin:$PATH", "cp -r /sources /tmp/w"]
    for example in sorted({path.partition("/")[0] for path in THEIRS.values()}):
        script.append(f"make -C /tmp/w/{example} all >/dev/null 2>&1")
    script += [f"cp /tmp/w/{path} /output/{name}" for name, path in THEIRS.items()]
    in_container(TOOLCHAIN["clang"]["image"], HERE / "sources", output, script)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="change nothing, fail if a fresh build differs")
    check = parser.parse_args().check
    with tempfile.TemporaryDirectory() as scratch:
        fresh = pathlib.Path(scratch)
        build(HERE / "sources", fresh / "binaries", tuple(RECIPES))
        build_mutants(HERE / "sources", fresh / "binaries" / "mutants")
        archived_sources(fresh / "sources")
        build(fresh / "sources", fresh / "provenance" / "archived-layout", TSVC)
        authors_image(fresh / "provenance" / "authors-image")
        names = sorted(path.relative_to(fresh) for part in ("binaries", "provenance") for path in (fresh / part).rglob("*") if path.is_file())
        changed = [n for n in names if not (HERE / n).exists() or sha256(HERE / n) != sha256(fresh / n)]
        for name in () if check else changed:
            (HERE / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(fresh / name, HERE / name)
    print(f"build: {len(names)} files, {len(changed)} {'differ' if check else 'new or changed'}")
    for name in changed if check else ():
        print(f"build: {name} differs")
    return 1 if changed and check else 0


if __name__ == "__main__":
    sys.exit(main())
