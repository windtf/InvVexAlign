#!/usr/bin/env python3
"""Download the pinned Bitwuzla release into .tools/bitwuzla and check its hash.

    python3 tools/get_bitwuzla.py

The archive is the official static Linux x86-64 build. Nothing is unpacked
unless its SHA-256 matches the one written below.
"""

from __future__ import annotations

import hashlib
import io
import pathlib
import shutil
import stat
import subprocess
import sys
import urllib.request
import zipfile

VERSION = "0.11.1"
FOLDER = "Bitwuzla-Linux-x86_64-static"
URL = f"https://github.com/bitwuzla/bitwuzla/releases/download/{VERSION}/{FOLDER}.zip"
SHA256 = "d826fd0ea337f30f988657b44ce3e4867fc81f093f54c8b92178093fad3b4cbb"

TARGET = pathlib.Path(__file__).resolve().parents[1] / ".tools" / "bitwuzla"


def main() -> int:
    binary = TARGET / "bin" / "bitwuzla"
    if binary.is_file() and version(binary) == VERSION:
        print(f"Bitwuzla {VERSION} is already at {binary}")
        return 0
    with urllib.request.urlopen(URL, timeout=120) as reply:
        archive = reply.read()
    digest = hashlib.sha256(archive).hexdigest()
    if digest != SHA256:
        print(f"{URL}\n  has SHA-256 {digest}\n  expected    {SHA256}", file=sys.stderr)
        return 1
    shutil.rmtree(TARGET, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        for item in files.infolist():
            parts = pathlib.PurePosixPath(item.filename).parts
            if item.is_dir() or parts[0] != FOLDER or ".." in parts:
                continue
            path = TARGET.joinpath(*parts[1:])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files.read(item))
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"Bitwuzla {version(binary)} installed at {binary}")
    return 0


def version(binary: pathlib.Path) -> str:
    try:
        return subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=20).stdout.strip()
    except OSError:
        return ""


if __name__ == "__main__":
    sys.exit(main())
