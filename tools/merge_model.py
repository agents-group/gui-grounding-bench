"""Merge a single-model retry run into a base run, then re-score."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-run", required=True)
    parser.add_argument("--extra-run", required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()

    base_dir = RESULTS / "runs" / args.base_run
    extra_dir = RESULTS / "runs" / args.extra_run
    base_manifest_path = base_dir / "manifest.json"
    extra_manifest_path = extra_dir / "manifest.json"
    if not base_manifest_path.exists() or not extra_manifest_path.exists():
        raise SystemExit("manifest missing")

    base_manifest = json.loads(base_manifest_path.read_text(encoding="utf-8"))
    extra_manifest = json.loads(extra_manifest_path.read_text(encoding="utf-8"))
    extra_model = next(
        (item for item in extra_manifest["models"] if item["id"] == args.model),
        None,
    )
    if not extra_model:
        raise SystemExit(f"{args.model} not found in extra manifest")

    if not any(item["id"] == args.model for item in base_manifest["models"]):
        base_manifest["models"].append(extra_model)
        base_manifest_path.write_text(
            json.dumps(base_manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    source = extra_dir / "raw" / args.model
    target = base_dir / "raw" / args.model
    target.mkdir(parents=True, exist_ok=True)
    copied = 0
    for path in source.glob("*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("error"):
            continue
        shutil.copy2(path, target / path.name)
        copied += 1
    print(f"copied {copied} raw files for {args.model}")

    command = [sys.executable, str(ROOT / "tools" / "rescore.py"), "--run-id", args.base_run]
    subprocess.run(command, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
