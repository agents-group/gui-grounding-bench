"""Assemble the unified benchmark case file."""

from __future__ import annotations

import io
import json
import re
import urllib.request
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REAL = DATA / "cases" / "real"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
)


def clean_name(instruction: str) -> str:
    text = instruction.strip().rstrip(" .")
    prefixes = [
        "click the ",
        "click ",
        "tap the ",
        "tap ",
        "open the ",
        "open ",
        "view the ",
        "view ",
        "check the ",
        "check ",
        "select the ",
        "select ",
        "switch to ",
        "choose the ",
        "choose ",
        "display ",
        "show ",
    ]
    lowered = text.lower()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            text = text[len(prefix):]
            break
    return text[:72]


def iou(box_a: list[float], box_b: list[float]) -> float:
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def dedupe_targets(targets: list[dict]) -> list[dict]:
    kept: list[dict] = []
    for target in targets:
        x, y, w, h = target["bbox"]
        if w < 3 or h < 3:
            continue
        duplicate = False
        for existing in kept:
            if iou(target["bbox"], existing["bbox"]) > 0.82:
                duplicate = True
                break
            if target["name"].lower() == existing["name"].lower() and iou(target["bbox"], existing["bbox"]) > 0.45:
                duplicate = True
                break
        if not duplicate:
            kept.append(target)
    return kept


def download(url: str, target: Path) -> tuple[int, int]:
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=120) as response:
        raw = response.read()
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    image.save(target, format="PNG")
    return image.size


def select_multi(rows: list[dict], existing: set[str], limit: int = 12) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if row["file_name"] in existing:
            continue
        groups[row["file_name"]].append(row)
    candidates = [
        (name, items)
        for name, items in groups.items()
        if 3 <= len(items) <= 5
    ]
    candidates.sort(key=lambda item: (-len(item[1]), item[0]))
    by_source: dict[str, list[tuple[str, list[dict]]]] = defaultdict(list)
    for name, items in candidates:
        by_source[items[0]["data_source"]].append((name, items))
    picked: list[tuple[str, list[dict]]] = []
    source_order = ["windows", "macos", "ios", "android", "shop", "forum", "gitlab", "tool"]
    while len(picked) < limit:
        progressed = False
        for source in source_order:
            bucket = by_source.get(source, [])
            if bucket:
                picked.append(bucket.pop(0))
                progressed = True
                if len(picked) >= limit:
                    break
        if not progressed:
            break
    return picked


def make_action(
    instruction: str,
    action_type: str,
    target_id: str,
    targets: list[dict],
    text: str | None = None,
    key: str | None = None,
    direction: str | None = None,
) -> dict:
    target = next(item for item in targets if item["id"] == target_id)
    return {
        "instruction": instruction,
        "type": action_type,
        "target_id": target_id,
        "bbox": target["bbox"],
        "text": text,
        "key": key,
        "direction": direction,
    }


def build() -> None:
    real_manifest = json.loads((DATA / "real_manifest.json").read_text(encoding="utf-8"))
    rows = json.loads((DATA / "screenspot_rows.json").read_text(encoding="utf-8"))
    synthetic = json.loads((DATA / "synthetic_screens.json").read_text(encoding="utf-8"))
    cases: list[dict] = []

    for item in real_manifest:
        target = {
            "id": "target",
            "name": item["instruction"],
            "role": item["data_type"],
            "bbox": item["bbox_px"],
            "description": item["instruction"],
        }
        cases.append(
            {
                "id": item["id"],
                "kind": "real_single",
                "task": "ground",
                "image": item["image"],
                "width": item["width"],
                "height": item["height"],
                "source": item["data_source"],
                "element_type": item["data_type"],
                "title": item["instruction"],
                "instruction": item["instruction"],
                "targets": [target],
                "action": {
                    "instruction": item["instruction"],
                    "type": "click",
                    "target_id": "target",
                    "bbox": target["bbox"],
                    "text": None,
                    "key": None,
                    "direction": None,
                },
            }
        )

    multi = select_multi(rows, {item["file_name"] for item in real_manifest})
    multi_cases = []
    for index, (file_name, annotations) in enumerate(multi, start=1):
        case_id = f"ssm-{index:02d}"
        image_path = REAL / f"{case_id}.png"
        if image_path.exists():
            with Image.open(image_path) as image:
                width, height = image.size
        else:
            width, height = download(annotations[0]["image"]["src"], image_path)
        targets = []
        for target_index, row in enumerate(annotations):
            x1, y1, x2, y2 = row["bbox"]
            bbox = [
                round(x1 * width, 1),
                round(y1 * height, 1),
                round((x2 - x1) * width, 1),
                round((y2 - y1) * height, 1),
            ]
            targets.append(
                {
                    "id": f"t{target_index + 1}",
                    "name": clean_name(row["instruction"]),
                    "role": row["data_type"],
                    "bbox": bbox,
                    "description": row["instruction"],
                }
            )
        targets = dedupe_targets(targets)
        if len(targets) < 3:
            image_path.unlink(missing_ok=True)
            continue
        action_target = targets[0]
        multi_cases.append(
            {
                "id": case_id,
                "kind": "real_multi",
                "task": "annotate",
                "image": f"data/cases/real/{case_id}.png",
                "width": width,
                "height": height,
                "source": annotations[0]["data_source"],
                "element_type": "mixed",
                "title": f"Mark {len(targets)} key elements",
                "instruction": annotations[0]["instruction"],
                "targets": targets,
                "action": {
                    "instruction": action_target["description"],
                    "type": "click",
                    "target_id": action_target["id"],
                    "bbox": action_target["bbox"],
                    "text": None,
                    "key": None,
                    "direction": None,
                },
            }
        )
    cases.extend(multi_cases)

    screen_elements = {screen["id"]: {item["id"]: item for item in screen["elements"]} for screen in synthetic}
    synthetic_specs = [
        {
            "screen": "mail",
            "annotate_ids": ["compose", "search", "inbox", "settings"],
            "annotate_action": ("Type 'quarterly report' into the search box.", "type", "search", "quarterly report", None, None),
            "ground_id": "refresh",
            "ground_action": ("Refresh the inbox.", "click", "refresh", None, None, None),
        },
        {
            "screen": "files",
            "annotate_ids": ["new_folder", "search", "sort", "details"],
            "annotate_action": ("Open the Downloads folder.", "click", "downloads", None, None, None),
            "ground_id": "upload",
            "ground_action": ("Upload a file.", "click", "upload", None, None, None),
        },
        {
            "screen": "settings",
            "annotate_ids": ["bluetooth", "wifi", "display", "privacy"],
            "annotate_action": ("Turn off Bluetooth.", "click", "bluetooth", None, None, None),
            "ground_id": "add_device",
            "ground_action": ("Add a new device.", "click", "add_device", None, None, None),
        },
        {
            "screen": "sheet",
            "annotate_ids": ["formula", "filter", "chart", "share"],
            "annotate_action": ("Scroll down to see more rows.", "scroll", "grid", None, None, "down"),
            "ground_id": "find",
            "ground_action": ("Find a value in the sheet.", "click", "find", None, None, None),
        },
        {
            "screen": "chat",
            "annotate_ids": ["search", "attach", "send", "channels"],
            "annotate_action": ("Send the current message.", "click", "send", None, None, None),
            "ground_id": "members",
            "ground_action": ("View the channel members.", "click", "members", None, None, None),
        },
        {
            "screen": "shop",
            "annotate_ids": ["search", "add_to_cart", "size_l", "reviews"],
            "annotate_action": ("Select size Large.", "click", "size_l", None, None, None),
            "ground_id": "wishlist",
            "ground_action": ("Add the product to your wishlist.", "click", "wishlist", None, None, None),
        },
        {
            "screen": "ide",
            "annotate_ids": ["run", "explorer", "terminal", "search"],
            "annotate_action": ("Press Enter to run the current file.", "press_key", "editor", None, "Enter", None),
            "ground_id": "debug",
            "ground_action": ("Start debugging the current file.", "click", "debug", None, None, None),
        },
        {
            "screen": "calendar",
            "annotate_ids": ["new_event", "today", "week", "search"],
            "annotate_action": ("Create a new event.", "click", "new_event", None, None, None),
            "ground_id": "month",
            "ground_action": ("Switch to month view.", "click", "month", None, None, None),
        },
        {
            "screen": "analytics",
            "annotate_ids": ["date_range", "export", "filter", "refresh"],
            "annotate_action": ("Change the date range to the last 30 days.", "click", "date_range", None, None, None),
            "ground_id": "segments",
            "ground_action": ("Open the Segments report.", "click", "segments", None, None, None),
        },
        {
            "screen": "kanban",
            "annotate_ids": ["new_task", "filter", "search", "assignee"],
            "annotate_action": ("Search the board for 'login bug'.", "type", "search", "login bug", None, None),
            "ground_id": "settings",
            "ground_action": ("Open board settings.", "click", "settings", None, None, None),
        },
    ]

    for spec in synthetic_specs:
        screen_id = spec["screen"]
        pool = screen_elements[screen_id]
        all_targets = []
        for element_id, element in pool.items():
            all_targets.append(
                {
                    "id": element_id,
                    "name": element["name"],
                    "role": element["role"],
                    "bbox": element["bbox"],
                    "description": element["name"],
                }
            )
        annotate_targets = [item for item in all_targets if item["id"] in spec["annotate_ids"]]
        instruction, action_type, action_target_id, text, key, direction = spec["annotate_action"]
        cases.append(
            {
                "id": f"syn-{screen_id}-annotate",
                "kind": "synthetic_annotate",
                "task": "annotate",
                "image": f"data/cases/synthetic/{screen_id}.png",
                "width": 1440,
                "height": 900,
                "source": "synthetic",
                "element_type": "mixed",
                "title": f"{screen_id}: mark {len(annotate_targets)} elements",
                "instruction": instruction,
                "targets": annotate_targets,
                "action": make_action(instruction, action_type, action_target_id, all_targets, text, key, direction),
            }
        )
        ground_id = spec["ground_id"]
        ground_targets = [item for item in all_targets if item["id"] == ground_id]
        instruction, action_type, action_target_id, text, key, direction = spec["ground_action"]
        cases.append(
            {
                "id": f"syn-{screen_id}-ground",
                "kind": "synthetic_ground",
                "task": "ground",
                "image": f"data/cases/synthetic/{screen_id}.png",
                "width": 1440,
                "height": 900,
                "source": "synthetic",
                "element_type": pool[ground_id]["role"],
                "title": f"{screen_id}: locate {pool[ground_id]['name']}",
                "instruction": instruction,
                "targets": ground_targets,
                "action": make_action(instruction, action_type, action_target_id, all_targets, text, key, direction),
            }
        )

    cases.sort(key=lambda item: (item["kind"], item["id"]))
    (DATA / "cases.json").write_text(
        json.dumps(cases, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    stats = {
        "total": len(cases),
        "by_kind": {},
        "by_task": {},
        "by_source": {},
        "targets": sum(len(item["targets"]) for item in cases),
    }
    for case in cases:
        stats["by_kind"][case["kind"]] = stats["by_kind"].get(case["kind"], 0) + 1
        stats["by_task"][case["task"]] = stats["by_task"].get(case["task"], 0) + 1
        stats["by_source"][case["source"]] = stats["by_source"].get(case["source"], 0) + 1
    (DATA / "dataset_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    picks = [case for case in cases if case["kind"] == "real_multi"]
    contact_sheet(picks)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def contact_sheet(cases: list[dict]) -> None:
    tile_w, tile_h = 480, 320
    columns = 3
    rows = (len(cases) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * tile_w, rows * tile_h), "#101418")
    draw = ImageDraw.Draw(sheet)
    font_path = Path("C:/Windows/Fonts/segoeui.ttf")
    font = ImageFont.truetype(str(font_path), 13) if font_path.exists() else ImageFont.load_default()
    for index, case in enumerate(cases):
        image = Image.open(ROOT / case["image"]).convert("RGB")
        scale = min((tile_w - 14) / image.width, (tile_h - 42) / image.height)
        preview = image.resize(
            (max(1, int(image.width * scale)), max(1, int(image.height * scale))),
            Image.LANCZOS,
        )
        ox = (index % columns) * tile_w + (tile_w - preview.width) // 2
        oy = (index // columns) * tile_h + 28
        sheet.paste(preview, (ox, oy))
        for target in case["targets"]:
            x, y, w, h = target["bbox"]
            draw.rectangle(
                [ox + x * scale, oy + y * scale, ox + (x + w) * scale, oy + (y + h) * scale],
                outline="#22d3a5",
                width=2,
            )
        draw.text(
            ((index % columns) * tile_w + 6, (index // columns) * tile_h + 6),
            f"{case['id']} · {len(case['targets'])} targets",
            fill="#e8eef5",
            font=font,
        )
    out = ROOT / "docs" / "multi_gt_check.png"
    sheet.save(out, format="PNG")


if __name__ == "__main__":
    build()
