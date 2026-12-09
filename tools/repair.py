"""Re-fetch errored cases for one model and rebuild the run bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.runner import build_bundle, error_result, run_case
from bench.scoring import score_case


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--cases", default="")
    args = parser.parse_args()

    run_dir = RESULTS / "runs" / args.run_id
    raw_root = run_dir / "raw"
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    cases = json.loads((DATA / "cases.json").read_text(encoding="utf-8"))
    config = json.loads((ROOT / "config" / "models.json").read_text(encoding="utf-8"))
    model = next((item for item in config if item["id"] == args.model), None)
    if not model:
        raise SystemExit(f"unknown model {args.model}")
    wanted = {item for item in args.cases.split(",") if item} if args.cases else None

    repaired = 0
    for case in cases:
        if wanted and case["id"] not in wanted:
            continue
        raw_path = raw_root / model["id"] / f"{case['id']}.json"
        needs = True
        if raw_path.exists():
            try:
                payload = json.loads(raw_path.read_text(encoding="utf-8"))
                needs = bool(payload.get("error")) or payload.get("content") is None
            except Exception:  # noqa: BLE001
                needs = True
        if not needs:
            continue
        print(f"repair {model['id']} {case['id']}")
        run_case(model, case, raw_root, resume=True)
        repaired += 1

    scored = {}
    models = [item for item in config if item["id"] in {entry["id"] for entry in manifest["models"]}]
    case_map = {case["id"]: case for case in cases}
    for item in models:
        model_raw = raw_root / item["id"]
        if not model_raw.exists():
            continue
        for raw_path in model_raw.glob("*.json"):
            case = case_map.get(raw_path.stem)
            if not case:
                continue
            payload = json.loads(raw_path.read_text(encoding="utf-8"))
            if payload.get("error"):
                result = error_result(case, item, payload["error"])
            else:
                result = score_case(case, payload)
                result["model_id"] = item["id"]
            scored[(item["id"], case["id"])] = result

    bundle = build_bundle(args.run_id, manifest["started_at"], models, cases, scored)
    (run_dir / "results.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (RESULTS / "latest.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (ROOT / "web" / "results.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"repaired={repaired} run={args.run_id}")


if __name__ == "__main__":
    main()
