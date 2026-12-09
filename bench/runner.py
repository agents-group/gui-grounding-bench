from __future__ import annotations

import argparse
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from .api import ModelError, call_model, model_gateway
from .prompts import build_prompt
from .scoring import aggregate, score_case


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
MODELS_PATH = ROOT / "config" / "models.json"
PRINT_LOCK = threading.Lock()


def load_models(selected: list[str] | None) -> list[dict]:
    models = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    if selected:
        wanted = set(selected)
        models = [
            model
            for model in models
            if model["id"] in wanted or model["model"] in wanted
        ]
    if not models:
        raise SystemExit("no models selected")
    return models


def error_result(case: dict, model: dict, message: str) -> dict:
    return {
        "case_id": case["id"],
        "kind": case["kind"],
        "task": case["task"],
        "source": case["source"],
        "parse_ok": False,
        "validity": 0,
        "element_score": 0,
        "action_score": 0,
        "overall": 0,
        "pass": False,
        "element_metrics": {
            "precision": 0, "recall": 0, "f1": 0, "mean_iou": 0,
            "center_hit_rate": 0, "label_accuracy": 0, "matched": 0,
            "gt_count": len(case["targets"]), "pred_count": 0, "extra_boxes": 0,
        },
        "action_metrics": {
            "score": 0, "type_score": 0, "point_score": 0,
            "parameter_score": 0, "type_correct": False, "click_hit": False,
        },
        "prediction": {"elements": [], "action": {"type": "none"}},
        "matches": [],
        "unmatched_gt": list(range(len(case["targets"]))),
        "extra_pred": [],
        "coordinate_space": model.get("coordinate_space"),
        "error": message,
        "response": {
            "content": "",
            "reasoning": "",
            "finish_reason": "error",
            "usage": {},
            "latency_ms": None,
        },
        "model_id": model["id"],
    }


def run_case(model: dict, case: dict, raw_dir: Path, resume: bool) -> dict:
    raw_path = raw_dir / model["id"] / f"{case['id']}.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    response = None
    if resume and raw_path.exists():
        try:
            cached = json.loads(raw_path.read_text(encoding="utf-8"))
            if "error" not in cached and cached.get("content") is not None:
                response = cached
        except Exception:  # noqa: BLE001
            response = None
    if response is None:
        prompt = build_prompt(case)
        try:
            base_url, token = model_gateway(model)
            response = call_model(
                model["model"],
                prompt,
                ROOT / case["image"],
                base_url=base_url,
                token=token,
                reasoning_effort=model.get("effort") if model.get("reasoning", True) else None,
                max_tokens=model.get("max_tokens", 4096),
            )
        except ModelError as error:
            message = str(error)
            raw_path.write_text(
                json.dumps({"error": message, "model": model["model"], "case": case["id"]}, indent=2),
                encoding="utf-8",
            )
            return error_result(case, model, message)
        except Exception as error:  # noqa: BLE001
            message = f"{type(error).__name__}: {error}"
            raw_path.write_text(
                json.dumps({"error": message, "model": model["model"], "case": case["id"]}, indent=2),
                encoding="utf-8",
            )
            return error_result(case, model, message)
        raw_path.write_text(
            json.dumps(
                {
                    "model": model["model"],
                    "model_id": model["id"],
                    "case_id": case["id"],
                    **response,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    scored = score_case(case, response, coordinate_space=model.get("coordinate_space"))
    if model.get("coordinate_space"):
        raw = score_case(case, response)
        scored["raw_overall"] = raw["overall"]
        scored["raw_element_score"] = raw["element_score"]
        scored["raw_action_score"] = raw["action_score"]
        scored["raw_pass_rate"] = 1.0 if raw["pass"] else 0.0
    scored["model_id"] = model["id"]
    return scored


def build_bundle(
    run_id: str,
    started_at: str,
    models: list[dict],
    cases: list[dict],
    scored: dict[tuple[str, str], dict],
    *,
    evaluated_at: dict[str, str] | None = None,
    rescored_at: str | None = None,
) -> dict:
    model_summaries = []
    for model in models:
        model_results = [
            scored[(model["id"], case["id"])]
            for case in cases
            if (model["id"], case["id"]) in scored
        ]
        summary = aggregate(model, model_results)
        if evaluated_at and evaluated_at.get(model["id"]):
            summary["evaluated_at"] = evaluated_at[model["id"]]
        model_summaries.append(summary)

    valid_case_sets = {}
    for model in models:
        valid_case_sets[model["id"]] = {
            case["id"]
            for case in cases
            if (model["id"], case["id"]) in scored
            and not scored[(model["id"], case["id"])].get("error")
        }
    non_empty = [values for values in valid_case_sets.values() if values]
    common = set.intersection(*non_empty) if non_empty else set()
    for summary in model_summaries:
        if not summary.get("cases"):
            continue
        common_values = [
            scored[(summary["model_id"], case_id)]
            for case_id in common
            if (summary["model_id"], case_id) in scored
        ]
        summary["common_cases"] = len(common_values)
        summary["common_overall"] = (
            round(sum(item["overall"] for item in common_values) / len(common_values), 2)
            if common_values
            else 0
        )
        summary["common_element"] = (
            round(sum(item["element_score"] for item in common_values) / len(common_values), 2)
            if common_values
            else 0
        )
        summary["common_action"] = (
            round(sum(item["action_score"] for item in common_values) / len(common_values), 2)
            if common_values
            else 0
        )

    case_payloads = []
    for case in cases:
        model_results = {}
        for model in models:
            item = scored.get((model["id"], case["id"]))
            if item:
                model_results[model["id"]] = {
                    "overall": item["overall"],
                    "element_score": item["element_score"],
                    "action_score": item["action_score"],
                    "validity": item["validity"],
                    "parse_ok": item["parse_ok"],
                    "pass": item["pass"],
                    "element_metrics": item["element_metrics"],
                    "action_metrics": item["action_metrics"],
                    "prediction": item["prediction"],
                    "matches": item["matches"],
                    "unmatched_gt": item["unmatched_gt"],
                    "extra_pred": item["extra_pred"],
                    "coordinate_space": item.get("coordinate_space"),
                    "raw_overall": item.get("raw_overall"),
                    "error": item.get("error"),
                    "response": {
                        "finish_reason": item["response"].get("finish_reason"),
                        "latency_ms": item["response"].get("latency_ms"),
                        "usage": item["response"].get("usage"),
                    },
                }
        case_payloads.append({**case, "results": model_results})

    dataset = json.loads((DATA / "dataset_stats.json").read_text(encoding="utf-8"))
    stamps = []
    for value in (evaluated_at or {}).values():
        try:
            stamps.append(datetime.fromisoformat(value))
        except ValueError:
            continue
    finished_at = max(stamps).isoformat() if stamps else datetime.now(timezone.utc).isoformat()
    bundle = {
        "run_id": run_id,
        "started_at": started_at,
        "finished_at": finished_at,
        "models": model_summaries,
        "cases": case_payloads,
        "dataset": dataset,
        "methodology": {
            "element_score": "40% F1 + 30% mean IoU + 15% center hit + 15% label accuracy",
            "action_score": "40% type + 45% point accuracy + 15% parameter accuracy",
            "overall": "45% element + 45% action + 10% JSON/schema validity",
        },
    }
    if rescored_at:
        bundle["rescored_at"] = rescored_at
    return bundle


def raw_evaluated_at(raw_dir: Path, models: list[dict]) -> dict[str, str]:
    values: dict[str, str] = {}
    for model in models:
        paths = list((raw_dir / model["id"]).glob("*.json"))
        if not paths:
            continue
        latest = max(path.stat().st_mtime for path in paths)
        values[model["id"]] = datetime.fromtimestamp(latest, timezone.utc).isoformat()
    return values


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", default="", help="comma separated model ids")
    parser.add_argument("--cases", default="", help="comma separated case ids")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--run-id", default="")
    parser.add_argument("--no-resume", action="store_true")
    args = parser.parse_args()

    selected_models = [item for item in args.models.split(",") if item] or None
    models = load_models(selected_models)
    cases = json.loads((DATA / "cases.json").read_text(encoding="utf-8"))
    if args.cases:
        wanted = {item for item in args.cases.split(",") if item}
        cases = [case for case in cases if case["id"] in wanted]
    if args.limit:
        cases = cases[: args.limit]
    if not cases:
        raise SystemExit("no cases selected")

    run_id = args.run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    started_at = datetime.now(timezone.utc).isoformat()
    run_dir = RESULTS / "runs" / run_id
    raw_dir = run_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": run_id,
        "started_at": started_at,
        "models": [{"id": item["id"], "model": item["model"], "label": item["label"]} for item in models],
        "case_count": len(cases),
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"run={run_id} models={len(models)} cases={len(cases)} calls={len(models) * len(cases)}", flush=True)

    jobs = [(model, case) for model in models for case in cases]
    scored: dict[tuple[str, str], dict] = {}
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = {
            pool.submit(run_case, model, case, raw_dir, not args.no_resume): (model, case)
            for model, case in jobs
        }
        for index, future in enumerate(as_completed(futures), start=1):
            model, case = futures[future]
            result = future.result()
            scored[(model["id"], case["id"])] = result
            with PRINT_LOCK:
                elapsed = time.perf_counter() - started
                print(
                    f"[{index:>3}/{len(jobs)}] {model['id']:<16} {case['id']:<24} "
                    f"overall={result['overall']:>5.1f} elem={result['element_score']:>5.1f} "
                    f"act={result['action_score']:>5.1f} parse={int(result['parse_ok'])} "
                    f"elapsed={elapsed:>6.1f}s",
                    flush=True,
                )

    evaluated_at = raw_evaluated_at(raw_dir, models)
    bundle = build_bundle(run_id, started_at, models, cases, scored, evaluated_at=evaluated_at)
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
    print("\n===== LEADERBOARD =====", flush=True)
    for item in sorted(bundle["models"], key=lambda row: row.get("avg_overall", 0), reverse=True):
        print(
            f"{item['label']:<22} overall={item.get('avg_overall', 0):>6.2f} "
            f"element={item.get('element_score', 0):>6.2f} "
            f"action={item.get('action_score', 0):>6.2f} "
            f"pass={item.get('pass_rate', 0) * 100:>5.1f}% "
            f"cost=${item.get('cost_usd', 0):.4f}",
            flush=True,
        )


if __name__ == "__main__":
    main()
