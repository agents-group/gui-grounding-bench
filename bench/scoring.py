from __future__ import annotations

import json
import math
import re
import statistics
from difflib import SequenceMatcher
from typing import Any


STOPWORDS = {
    "the", "a", "an", "to", "of", "in", "on", "for", "this", "that", "with",
    "click", "tap", "open", "view", "check", "select", "switch", "choose",
}


def parse_json_content(content: str) -> tuple[dict | None, bool]:
    if not content or not content.strip():
        return None, False
    text = content.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidate = text[start : end + 1]
        try:
            return json.loads(candidate), True
        except json.JSONDecodeError:
            pass
    try:
        value, _ = json.JSONDecoder().raw_decode(text[text.find("{") :])
        return value, isinstance(value, dict)
    except Exception:  # noqa: BLE001
        return None, False


def normalize_label(value: str) -> str:
    text = (value or "").lower()
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", text)
    tokens = [token for token in text.split() if token and token not in STOPWORDS]
    return " ".join(tokens)


def label_similarity(left: str, right: str) -> float:
    a, b = normalize_label(left), normalize_label(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.9
    sequence = SequenceMatcher(None, a, b).ratio()
    set_a, set_b = set(a.split()), set(b.split())
    jaccard = len(set_a & set_b) / max(1, len(set_a | set_b))
    return max(sequence, jaccard)


def as_bbox(value: Any, width: int, height: int) -> list[float] | None:
    if isinstance(value, dict):
        if {"x", "y", "width", "height"} <= set(value):
            box = [value["x"], value["y"], value["width"], value["height"]]
        elif {"x1", "y1", "x2", "y2"} <= set(value):
            box = [
                value["x1"],
                value["y1"],
                float(value["x2"]) - float(value["x1"]),
                float(value["y2"]) - float(value["y1"]),
            ]
        else:
            return None
    elif isinstance(value, (list, tuple)) and len(value) >= 4:
        box = [value[0], value[1], value[2], value[3]]
    else:
        return None
    try:
        x, y, w, h = (float(item) for item in box)
    except (TypeError, ValueError):
        return None
    if max(abs(x), abs(y), abs(w), abs(h)) <= 1.5:
        x, y, w, h = x * width, y * height, w * width, h * height
    if w < 0:
        x, w = x + w, -w
    if h < 0:
        y, h = y + h, -h
    if w < 1 or h < 1:
        return None
    x = max(0.0, min(x, width - 1))
    y = max(0.0, min(y, height - 1))
    w = min(w, width - x)
    h = min(h, height - y)
    return [round(x, 2), round(y, 2), round(w, 2), round(h, 2)]


def normalize_prediction(
    payload: dict | None,
    width: int,
    height: int,
    coordinate_space: list[int] | tuple[int, int] | None = None,
) -> dict:
    payload = payload if isinstance(payload, dict) else {}
    source_width, source_height = (
        (int(coordinate_space[0]), int(coordinate_space[1]))
        if coordinate_space
        else (width, height)
    )
    scale_x = width / source_width if source_width else 1.0
    scale_y = height / source_height if source_height else 1.0

    def to_target(box: list[float]) -> list[float]:
        if not coordinate_space:
            return box
        if (
            box[0] + box[2] <= source_width * 1.05
            and box[1] + box[3] <= source_height * 1.05
        ):
            return [
                round(box[0] * scale_x, 2),
                round(box[1] * scale_y, 2),
                round(box[2] * scale_x, 2),
                round(box[3] * scale_y, 2),
            ]
        return box

    raw_elements = payload.get("elements") or payload.get("key_elements") or []
    if isinstance(raw_elements, dict):
        raw_elements = [raw_elements]
    elements = []
    if isinstance(raw_elements, list):
        for item in raw_elements[:40]:
            if not isinstance(item, dict):
                continue
            bbox = None
            for key in ("bbox", "box", "bounds", "rect", "rectangle"):
                if key in item:
                    bbox = as_bbox(item[key], source_width, source_height)
                    if bbox:
                        break
            if bbox is None:
                continue
            bbox = to_target(bbox)
            name = str(item.get("name") or item.get("label") or item.get("text") or "")
            role = str(item.get("role") or item.get("type") or "other")
            elements.append({"name": name, "role": role, "bbox": bbox})

    raw_action = payload.get("action") or payload.get("next_action") or {}
    if not isinstance(raw_action, dict):
        raw_action = {}
    action_type = str(raw_action.get("type") or raw_action.get("action") or "none").lower()
    action_type = {
        "left_click": "click",
        "tap": "click",
        "double_click": "click",
        "right_click": "click",
        "input": "type",
        "text_input": "type",
        "typing": "type",
        "key": "press_key",
        "keypress": "press_key",
        "hotkey": "press_key",
    }.get(action_type, action_type)
    x = raw_action.get("x", raw_action.get("click_x"))
    y = raw_action.get("y", raw_action.get("click_y"))
    try:
        x = float(x) if x is not None else None
        y = float(y) if y is not None else None
    except (TypeError, ValueError):
        x = y = None
    if x is not None and x <= 1.5 and y is not None and y <= 1.5:
        x, y = x * source_width, y * source_height
    if (
        coordinate_space
        and x is not None
        and y is not None
        and x <= source_width * 1.05
        and y <= source_height * 1.05
    ):
        x, y = x * scale_x, y * scale_y
    action = {
        "type": action_type,
        "x": round(x, 2) if x is not None else None,
        "y": round(y, 2) if y is not None else None,
        "text": str(raw_action.get("text") or raw_action.get("value") or ""),
        "key": str(raw_action.get("key") or ""),
        "direction": str(raw_action.get("direction") or "").lower(),
        "reason": str(raw_action.get("reason") or raw_action.get("explanation") or ""),
    }
    return {"elements": elements, "action": action}


def iou(a: list[float], b: list[float]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def center(box: list[float]) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


def center_inside(inner: list[float], outer: list[float], tolerant: bool = False) -> bool:
    cx, cy = center(inner)
    margin = min(8.0, max(2.0, 0.08 * max(outer[2], outer[3]))) if tolerant else 0.0
    return (
        outer[0] - margin <= cx <= outer[0] + outer[2] + margin
        and outer[1] - margin <= cy <= outer[1] + outer[3] + margin
    )


def point_inside(point: tuple[float, float], box: list[float]) -> bool:
    x, y = point
    return box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]


def distance_to_box(point: tuple[float, float], box: list[float]) -> float:
    x, y = point
    dx = max(box[0] - x, 0.0, x - (box[0] + box[2]))
    dy = max(box[1] - y, 0.0, y - (box[1] + box[3]))
    return math.hypot(dx, dy)


def area_ratio(pred: list[float], gt: list[float]) -> float:
    pred_area = pred[2] * pred[3]
    gt_area = gt[2] * gt[3]
    if pred_area <= 0 or gt_area <= 0:
        return 999.0
    return pred_area / gt_area


def geometry_score(pred: list[float], gt: list[float]) -> tuple[float, bool]:
    overlap = iou(pred, gt)
    ratio = area_ratio(pred, gt)
    pred_center = center_inside(pred, gt, tolerant=True) and 0.03 <= ratio <= 30
    gt_center = center_inside(gt, pred, tolerant=True) and 0.03 <= ratio <= 30
    accepted = overlap >= 0.35 or pred_center or gt_center
    score = max(overlap, 0.72 if pred_center else 0.0, 0.62 if gt_center else 0.0)
    return score, accepted


def match_elements(gt: list[dict], pred: list[dict]) -> dict:
    candidates = []
    for gt_index, gt_item in enumerate(gt):
        for pred_index, pred_item in enumerate(pred):
            geom, accepted = geometry_score(pred_item["bbox"], gt_item["bbox"])
            if not accepted:
                continue
            similarity = label_similarity(gt_item["name"], pred_item["name"])
            if similarity < 0.30 and iou(pred_item["bbox"], gt_item["bbox"]) < 0.55:
                continue
            combined = 0.66 * geom + 0.34 * similarity
            candidates.append((combined, gt_index, pred_index, geom, similarity, accepted))
    candidates.sort(reverse=True)
    used_gt, used_pred = set(), set()
    matches = []
    for combined, gt_index, pred_index, geom, similarity, _ in candidates:
        if gt_index in used_gt or pred_index in used_pred:
            continue
        used_gt.add(gt_index)
        used_pred.add(pred_index)
        matches.append(
            {
                "gt_index": gt_index,
                "pred_index": pred_index,
                "iou": round(iou(pred[pred_index]["bbox"], gt[gt_index]["bbox"]), 4),
                "label_similarity": round(similarity, 4),
                "center_hit": center_inside(pred[pred_index]["bbox"], gt[gt_index]["bbox"], tolerant=True),
                "combined": round(combined, 4),
            }
        )
    matched_gt = {item["gt_index"] for item in matches}
    matched_pred = {item["pred_index"] for item in matches}
    return {
        "matches": matches,
        "unmatched_gt": [index for index in range(len(gt)) if index not in matched_gt],
        "extra_pred": [index for index in range(len(pred)) if index not in matched_pred],
    }


def element_score(metrics: dict) -> float:
    return round(
        100
        * (
            0.40 * metrics["f1"]
            + 0.30 * metrics["mean_iou"]
            + 0.15 * metrics["center_hit_rate"]
            + 0.15 * metrics["label_accuracy"]
        ),
        2,
    )


def action_type_match(expected: str, predicted: str) -> float:
    expected = "click" if expected in {"click", "tap"} else expected
    predicted = "click" if predicted in {"click", "tap"} else predicted
    if expected == predicted:
        return 1.0
    if expected in {"type", "press_key"} and predicted == "click":
        return 0.5
    if expected == "click" and predicted in {"type", "press_key"}:
        return 0.5
    return 0.0


def action_metrics(gt_action: dict, pred_action: dict, width: int, height: int) -> dict:
    expected_type = "click" if gt_action["type"] in {"click", "tap"} else gt_action["type"]
    predicted_type = pred_action.get("type", "none")
    type_score = action_type_match(expected_type, predicted_type)
    point_score = 0.0
    has_point = pred_action.get("x") is not None and pred_action.get("y") is not None
    if has_point:
        point = (pred_action["x"], pred_action["y"])
        if point_inside(point, gt_action["bbox"]):
            point_score = 1.0
        else:
            diagonal = math.hypot(width, height)
            distance = distance_to_box(point, gt_action["bbox"])
            point_score = max(0.0, 1.0 - distance / (0.12 * diagonal))
    elif expected_type == "press_key":
        point_score = 0.85

    parameter_score = 1.0
    if expected_type == "type" and gt_action.get("text"):
        predicted_text = pred_action.get("text", "")
        parameter_score = label_similarity(gt_action["text"], predicted_text)
    elif expected_type == "press_key" and gt_action.get("key"):
        parameter_score = 1.0 if gt_action["key"].lower() == pred_action.get("key", "").lower() else 0.0
    elif expected_type == "scroll" and gt_action.get("direction"):
        parameter_score = 1.0 if gt_action["direction"] == pred_action.get("direction", "") else 0.0

    score = 100 * (0.40 * type_score + 0.45 * point_score + 0.15 * parameter_score)
    return {
        "score": round(score, 2),
        "type_score": type_score,
        "point_score": round(point_score, 4),
        "parameter_score": round(parameter_score, 4),
        "type_correct": expected_type == predicted_type,
        "click_hit": point_score == 1.0 if expected_type == "click" else None,
    }


def score_case(case: dict, response: dict, coordinate_space: list[int] | None = None) -> dict:
    payload, parse_ok = parse_json_content(response.get("content", ""))
    prediction = normalize_prediction(payload, case["width"], case["height"], coordinate_space)
    gt = case["targets"]
    pred_elements = prediction["elements"]
    match = match_elements(gt, pred_elements)
    matched = len(match["matches"])
    precision = matched / len(pred_elements) if pred_elements else 0.0
    recall = matched / len(gt) if gt else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    ious = [item["iou"] for item in match["matches"]]
    center_hits = [1.0 if item["center_hit"] else 0.0 for item in match["matches"]]
    label_hits = [1.0 if item["label_similarity"] >= 0.60 else 0.0 for item in match["matches"]]
    element_metrics = {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "mean_iou": round(sum(ious) / len(ious), 4) if ious else 0.0,
        "center_hit_rate": round(sum(center_hits) / len(gt), 4) if gt else 0.0,
        "label_accuracy": round(sum(label_hits) / len(gt), 4) if gt else 0.0,
        "matched": matched,
        "gt_count": len(gt),
        "pred_count": len(pred_elements),
        "extra_boxes": len(match["extra_pred"]),
    }
    element_total = element_score(element_metrics)
    action = action_metrics(case["action"], prediction["action"], case["width"], case["height"])
    has_elements = bool(pred_elements)
    has_action = prediction["action"].get("type") not in {None, "", "none"}
    if parse_ok and has_elements and has_action:
        validity = 100.0
    elif parse_ok and (has_elements or has_action):
        validity = 60.0
    elif parse_ok:
        validity = 30.0
    else:
        validity = 0.0
    overall = 0.45 * element_total + 0.45 * action["score"] + 0.10 * validity
    return {
        "case_id": case["id"],
        "kind": case["kind"],
        "task": case["task"],
        "source": case["source"],
        "expected_action": case["action"]["type"],
        "parse_ok": parse_ok,
        "validity": validity,
        "element_score": element_total,
        "action_score": action["score"],
        "overall": round(overall, 2),
        "pass": overall >= 70,
        "element_metrics": element_metrics,
        "action_metrics": action,
        "prediction": prediction,
        "matches": match["matches"],
        "unmatched_gt": match["unmatched_gt"],
        "extra_pred": match["extra_pred"],
        "coordinate_space": list(coordinate_space) if coordinate_space else None,
        "response": {
            "content": response.get("content", ""),
            "reasoning": response.get("reasoning", ""),
            "finish_reason": response.get("finish_reason"),
            "usage": response.get("usage", {}),
            "latency_ms": response.get("latency_ms"),
        },
    }


def aggregate(model: dict, results: list[dict]) -> dict:
    valid = [item for item in results if "overall" in item and not item.get("error")]
    if not valid:
        return {
            "model_id": model["id"],
            "label": model["label"],
            "vendor": model.get("vendor"),
            "color": model.get("color"),
            "cases": 0,
            "attempted": len(results),
            "error": "all attempts failed",
        }
    def mean(key: str) -> float:
        values = [item[key] for item in valid if item.get(key) is not None]
        return round(statistics.fmean(values), 2) if values else 0.0

    def mean_nested(section: str, key: str) -> float:
        values = [
            item[section][key]
            for item in valid
            if item.get(section, {}).get(key) is not None
        ]
        return round(statistics.fmean(values), 4) if values else 0.0

    latencies = sorted(
        item["response"]["latency_ms"]
        for item in valid
        if item.get("response", {}).get("latency_ms")
    )
    prompt_tokens = sum(
        int(item.get("response", {}).get("usage", {}).get("prompt_tokens") or 0)
        for item in valid
    )
    completion_tokens = sum(
        int(item.get("response", {}).get("usage", {}).get("completion_tokens") or 0)
        for item in valid
    )
    pricing = model.get("pricing", {})
    cost = (
        prompt_tokens / 1_000_000 * float(pricing.get("prompt", 0))
        + completion_tokens / 1_000_000 * float(pricing.get("completion", 0))
    )
    click_cases = [
        item for item in valid
        if item["action_metrics"].get("click_hit") is not None
    ]
    click_hits = [1.0 for item in click_cases if item["action_metrics"]["click_hit"]]
    by_kind: dict[str, list[dict]] = {}
    by_source: dict[str, list[dict]] = {}
    by_task: dict[str, list[dict]] = {}
    by_action: dict[str, list[dict]] = {}
    for item in valid:
        by_kind.setdefault(item["kind"], []).append(item)
        by_source.setdefault(item["source"], []).append(item)
        by_task.setdefault(item["task"], []).append(item)
        by_action.setdefault(item.get("expected_action", "click"), []).append(item)

    def group_mean(group: list[dict], key: str) -> float:
        return round(statistics.fmean(item[key] for item in group), 2) if group else 0.0

    def optional_mean(items: list[dict], key: str) -> float | None:
        values = [item[key] for item in items if item.get(key) is not None]
        return round(statistics.fmean(values), 2) if values else None

    summary = {
        "model_id": model["id"],
        "label": model["label"],
        "vendor": model.get("vendor"),
        "color": model.get("color"),
        "cases": len(valid),
        "avg_overall": mean("overall"),
        "median_overall": round(statistics.median(item["overall"] for item in valid), 2),
        "element_score": mean("element_score"),
        "action_score": mean("action_score"),
        "validity": mean("validity"),
        "element_f1": mean_nested("element_metrics", "f1"),
        "element_iou": mean_nested("element_metrics", "mean_iou"),
        "center_hit_rate": mean_nested("element_metrics", "center_hit_rate"),
        "label_accuracy": mean_nested("element_metrics", "label_accuracy"),
        "action_type_accuracy": round(
            sum(1 for item in valid if item["action_metrics"]["type_correct"]) / len(valid),
            4,
        ),
        "click_hit_rate": round(len(click_hits) / len(click_cases), 4) if click_cases else 0.0,
        "json_rate": round(sum(1 for item in valid if item["parse_ok"]) / len(valid), 4),
        "pass_rate": round(sum(1 for item in valid if item["pass"]) / len(valid), 4),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cost_usd": round(cost, 4),
        "latency_p50_ms": latencies[len(latencies) // 2] if latencies else 0,
        "latency_p95_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0,
        "by_kind": {
            kind: {"cases": len(group), "avg_overall": group_mean(group, "overall")}
            for kind, group in sorted(by_kind.items())
        },
        "by_source": {
            source: {"cases": len(group), "avg_overall": group_mean(group, "overall")}
            for source, group in sorted(by_source.items())
        },
        "by_task": {
            task: {"cases": len(group), "avg_overall": group_mean(group, "overall")}
            for task, group in sorted(by_task.items())
        },
        "by_action": {
            action: {
                "cases": len(group),
                "avg_overall": group_mean(group, "overall"),
                "avg_action": group_mean(group, "action_score"),
            }
            for action, group in sorted(by_action.items())
        },
    }
    if model.get("coordinate_space"):
        summary["coordinate_space"] = model["coordinate_space"]
        raw_overall = optional_mean(valid, "raw_overall")
        if raw_overall is not None:
            summary["raw_overall"] = raw_overall
            summary["raw_element_score"] = optional_mean(valid, "raw_element_score")
            summary["raw_action_score"] = optional_mean(valid, "raw_action_score")
            summary["raw_pass_rate"] = optional_mean(valid, "raw_pass_rate")
    return summary
