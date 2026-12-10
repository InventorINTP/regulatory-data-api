#!/usr/bin/env python3
"""Write openapi.json for import into RapidAPI / any gateway.

    python3 scripts/export_openapi.py --base-url https://api.example.com

RapidAPI needs a spec whose `servers` point at the address it will route to, so
pass the public base URL (or set PUBLIC_BASE_URL) rather than editing the file.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("API_SECRET_KEY", "export-only-key-0123456789")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=os.environ.get("PUBLIC_BASE_URL", ""),
                    help="Public base URL written into servers[] (RapidAPI puts its own in front)")
    ap.add_argument("--out", default=str(ROOT / "openapi.json"))
    args = ap.parse_args()

    from app.config import Settings
    from app.main import create_app

    settings = Settings(api_keys=("export-only-key-0123456789",), env="test",
                        public_base_url=args.base_url or None, version=os.environ.get("APP_VERSION", "1.0.0"))
    spec = create_app(settings).openapi()
    if args.base_url:
        spec["servers"] = [{"url": args.base_url}]
    Path(args.out).write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths = ", ".join(sorted(spec["paths"]))
    print(f"[ok] {args.out}: openapi {spec['openapi']}, {len(spec['paths'])} paths")
    print(f"     {paths}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
