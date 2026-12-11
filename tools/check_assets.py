#!/usr/bin/env python3
"""Verify that a WebLinux checkout is complete enough to boot.

Checks
  * every local asset referenced by index.html resolves to a file
  * the emulator engine files are real WebAssembly modules
  * BIOS ROMs are present and non-empty
  * images that the README marks "local-only" are reported, not failed

Usage:
    python tools/check_assets.py            # human readable
    python tools/check_assets.py --strict   # also fail on missing optional images

Exit code 0 when every required asset is present.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"

REQUIRED_PREFIXES = ("v86", "bios/", "images/")
WASM_MAGIC = b"\x00asm"

# Shipped in the repository.
REQUIRED_FILES = [
    "index.html",
    "v86.js",
    "v86.wasm",
    "bios/seabios.bin",
    "bios/vgabios.bin",
    "images/buildroot-bzimage.bin",
]

# Present in index.html but intentionally not committed (see README).
OPTIONAL_FILES = [
    "images/freebsd-bootonly.iso",
    "images/haiku-master-hrev59921-x86_gcc2h-anyboot.iso",
    "images/win2000.img",
    "images/Windows2000ProfessionalSP3.iso",
]

ASSET_RE = re.compile(r"((?:images|bios)/[A-Za-z0-9_.\-]+|v86[A-Za-z0-9_.\-]*\.(?:js|wasm))")


def referenced_assets() -> set[str]:
    html = INDEX.read_text(encoding="utf-8", errors="replace")
    found: set[str] = set()
    for match in ASSET_RE.finditer(html):
        found.add(match.group(1))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="fail when optional images are absent")
    args = parser.parse_args()

    if not INDEX.exists():
        print("FAIL: index.html is missing")
        return 1

    problems: list[str] = []
    warnings: list[str] = []

    def warn(message: str) -> None:
        if message not in warnings:
            warnings.append(message)

    assets = referenced_assets()
    print(f"index.html references {len(assets)} local assets")

    for relative in sorted(assets):
        path = ROOT / relative
        if not path.exists():
            if relative in OPTIONAL_FILES:
                warn(f"optional image not present: {relative}")
            else:
                problems.append(f"referenced asset missing: {relative}")
            continue
        if path.stat().st_size == 0:
            problems.append(f"referenced asset is empty: {relative}")

    for relative in REQUIRED_FILES:
        path = ROOT / relative
        if not path.exists():
            problems.append(f"required file missing: {relative}")

    for relative in OPTIONAL_FILES:
        if not (ROOT / relative).exists():
            warn(f"optional image not present: {relative}")

    for wasm in ("v86.wasm", "v86-fallback.wasm"):
        path = ROOT / wasm
        if not path.exists():
            problems.append(f"engine file missing: {wasm}")
            continue
        with path.open("rb") as handle:
            magic = handle.read(4)
        if magic != WASM_MAGIC:
            problems.append(f"{wasm} is not a WebAssembly module (magic={magic!r})")

    rom_minimums = {"bios/seabios.bin": 64 * 1024, "bios/vgabios.bin": 16 * 1024}
    for rom, minimum in rom_minimums.items():
        path = ROOT / rom
        if path.exists() and path.stat().st_size < minimum:
            problems.append(f"{rom} looks truncated ({path.stat().st_size} bytes < {minimum})")

    if args.strict:
        problems.extend(w for w in warnings if w.startswith("optional"))
        warnings = [w for w in warnings if not w.startswith("optional")]

    for warning in warnings:
        print(f"  note: {warning}")
    for problem in problems:
        print(f"  FAIL: {problem}")

    if problems:
        print(f"\n{len(problems)} problem(s) found")
        return 1

    print("\nOK: every required asset is present and the engine binaries are valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
