"""Re-score an existing run from cached raw responses."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.runner import build_bundle, error_result, raw_evaluated_at
from bench.scoring import score_case


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()

    run_dir = RESULTS / "runs" / args.run_id
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    cases = json.loads((DATA / "cases.json").read_text(encoding="utf-8"))
    case_map = {case["id"]: case for case in cases}
    all_models = json.loads((ROOT / "config" / "models.json").read_text(encoding="utf-8"))
    manifest_ids = {item["id"] for item in manifest["models"]}
    models = [model for model in all_models if model["id"] in manifest_ids]

    scored = {}
    for model in models:
        raw_dir = run_dir / "raw" / model["id"]
        if not raw_dir.exists():
            continue
        for raw_path in raw_dir.glob("*.json"):
            case = case_map.get(raw_path.stem)
            if not case:
                continue
            payload = json.loads(raw_path.read_text(encoding="utf-8"))
            if payload.get("error"):
                result = error_result(case, model, payload["error"])
            else:
                result = score_case(case, payload, coordinate_space=model.get("coordinate_space"))
                if model.get("coordinate_space"):
                    raw = score_case(case, payload)
                    result["raw_overall"] = raw["overall"]
                    result["raw_element_score"] = raw["element_score"]
                    result["raw_action_score"] = raw["action_score"]
                    result["raw_pass_rate"] = 1.0 if raw["pass"] else 0.0
                result["model_id"] = model["id"]
            scored[(model["id"], case["id"])] = result

    evaluated_at = raw_evaluated_at(run_dir / "raw", models)
    bundle = build_bundle(
        args.run_id,
        manifest["started_at"],
        models,
        cases,
        scored,
        evaluated_at=evaluated_at,
        rescored_at=datetime.now(timezone.utc).isoformat(),
    )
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
    print(f"rescored run={args.run_id} models={len(models)} cases={len(cases)}")
    for summary in sorted(bundle["models"], key=lambda item: item.get("avg_overall", 0), reverse=True):
        print(
            f"{summary['label']:<22} overall={summary.get('avg_overall', 0):>6.2f} "
            f"element={summary.get('element_score', 0):>6.2f} "
            f"action={summary.get('action_score', 0):>6.2f} "
            f"pass={summary.get('pass_rate', 0) * 100:>5.1f}%"
        )


if __name__ == "__main__":
    main()
