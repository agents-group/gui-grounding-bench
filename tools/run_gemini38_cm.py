"""Run Gemini 3.8 Flash through the local CM upstream and merge it into a run."""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-run", default="main-01")
    parser.add_argument("--run-id", default="")
    parser.add_argument("--concurrency", type=int, default=8)
    args = parser.parse_args()

    run_id = args.run_id or datetime.now().strftime("gemini38-cm-%Y%m%d-%H%M%S")
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "run_benchmark.py"),
            "--models",
            "gemini-3.8-flash",
            "--run-id",
            run_id,
            "--concurrency",
            str(args.concurrency),
            "--no-resume",
        ],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools" / "merge_model.py"),
            "--base-run",
            args.base_run,
            "--extra-run",
            run_id,
            "--model",
            "gemini-3.8-flash",
        ],
        cwd=ROOT,
        check=True,
    )


if __name__ == "__main__":
    main()
