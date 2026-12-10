#!/usr/bin/env python3
"""Copy the three Apify actors into the API wrapper as a self-contained package.

The wrapper must run on Render / Fly.io without the sibling actor repositories, so
the cores are vendored (copied) here instead of imported across directories.

    python3 tools/vendor_actors.py            # refresh vendor/ from ../<actor>/
    python3 tools/vendor_actors.py --check    # verify vendor/ matches the sources

Only three textual patches are applied, all of them import/path plumbing:
  1. MFDS entry point: `from inci import ...`  -> `from .inci import ...`
  2. MFDS entry point: `from mfds import ...`   -> `from .core import ...`
  3. MFDS table path:  parents[1] / "data"      -> parent / "data"
Every patch is asserted; if an upstream file changes shape the script fails loudly
instead of silently shipping a broken copy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # b2b-api-mcp-wrapper/
MARKET = ROOT.parent                                 # work/b2b-market/
VENDOR = ROOT / "app" / "vendor"

MFDS = MARKET / "mfds-compliance-actor"
FDA = MARKET / "fda-aesthetic-device-maude-radar"
SEC = MARKET / "sec-edgar-form-d-radar"

# (source file, target path, list of (old, new) patches)
MFDS_FILES = [
    (MFDS / "src" / "mfds.py", VENDOR / "mfds" / "core.py", [
        ('DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "mfds_master.json"',
         'DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "mfds_master.json"'),
    ]),
    (MFDS / "src" / "inci.py", VENDOR / "mfds" / "inci.py", []),
    (MFDS / "src" / "main.py", VENDOR / "mfds" / "check.py", [
        ("sys.path.insert(0, str(Path(__file__).resolve().parent))", "pass  # vendored: no sys.path juggling"),
        ("from inci import parse_inci  # noqa: E402", "from .inci import parse_inci"),
        ("from mfds import MfdsIndex  # noqa: E402", "from .core import MfdsIndex"),
    ]),
    (MFDS / "data" / "mfds_master.json", VENDOR / "mfds" / "data" / "mfds_master.json", []),
    (MFDS / "data" / "inci_alias_ko_en.json", VENDOR / "mfds" / "data" / "inci_alias_ko_en.json", []),
]

FDA_SKIP = {"main.py", "cli.py", "__main__.py", "__init__.py"}
FDA_FILES = [
    (p, VENDOR / "fda" / p.name, [])
    for p in sorted((FDA / "src").glob("*.py"))
    if p.name not in FDA_SKIP
]

SEC_FILES = [
    (SEC / "src" / "edgar.py", VENDOR / "sec" / "edgar.py", []),
    (SEC / "src" / "main.py", VENDOR / "sec" / "core.py", []),
]

PACKAGE_INITS = {
    "mfds": '"""Vendored MFDS compliance core (from work/b2b-market/mfds-compliance-actor)."""\n',
    "fda": '"""Vendored openFDA aesthetic-device radar core (from fda-aesthetic-device-maude-radar)."""\n',
    "sec": '"""Vendored SEC EDGAR Form D core (from sec-edgar-form-d-radar)."""\n',
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def build() -> dict:
    manifest: dict[str, dict] = {}
    for name, init in PACKAGE_INITS.items():
        pkg = VENDOR / name
        if pkg.exists():
            shutil.rmtree(pkg)
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text(init, encoding="utf-8")

    for src, dst, patches in MFDS_FILES + FDA_FILES + SEC_FILES:
        if not src.exists():
            sys.exit(f"[fail] source missing: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        text = src.read_text(encoding="utf-8")
        for old, new in patches:
            if old not in text:
                sys.exit(f"[fail] patch anchor not found in {src.name}: {old[:70]!r}")
            text = text.replace(old, new)
        dst.write_text(text, encoding="utf-8")
        manifest[str(dst.relative_to(ROOT))] = {
            "source": str(src.relative_to(MARKET)),
            "sha256_16": sha(src),
            "patches": len(patches),
        }

    (VENDOR / "MANIFEST.json").write_text(
        json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "files": manifest}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    return manifest


def check() -> int:
    path = VENDOR / "MANIFEST.json"
    if not path.exists():
        print("[fail] no MANIFEST.json - run without --check first")
        return 1
    manifest = json.loads(path.read_text(encoding="utf-8"))["files"]
    stale = []
    for rel, info in manifest.items():
        src = MARKET / info["source"]
        dst = ROOT / rel
        if not dst.exists() or not src.exists() or sha(src) != info["sha256_16"]:
            stale.append(rel)
    if stale:
        print("[stale] vendor does not match sources:\n  " + "\n  ".join(stale))
        return 1
    print(f"[ok] {len(manifest)} vendored files match their sources")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify vendor/ against the actor sources")
    args = ap.parse_args()
    if args.check:
        raise SystemExit(check())
    files = build()
    print(f"[ok] vendored {len(files)} files into {VENDOR.relative_to(ROOT.parent)}/")
    for rel, info in files.items():
        print(f"   {rel:<48} <- {info['source']} ({info['patches']} patch)")
