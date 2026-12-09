"""Fetch ScreenSpot-v2 metadata and a stratified real-screenshot subset.

Source dataset: https://huggingface.co/datasets/HongxinLi/ScreenSpot_v2
Licence: Apache-2.0
"""

from __future__ import annotations

import io
import json
import random
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ROWS_URL = "https://datasets-server.huggingface.co/rows"
DATASET = "HongxinLi/ScreenSpot_v2"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
    )
}


def get_json(url: str, retries: int = 4) -> dict:
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response)
        except Exception as error:  # noqa: BLE001
            if attempt == retries - 1:
                raise
            print(f"retry {attempt + 1}: {error}")
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def fetch_rows() -> list[dict]:
    cache = DATA / "screenspot_rows.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))

    rows: list[dict] = []
    offset = 0
    page_size = 100
    while True:
        url = (
            f"{ROWS_URL}?dataset={urllib.parse.quote(DATASET, safe='')}"
            f"&config=default&split=test&offset={offset}&length={page_size}"
        )
        payload = get_json(url)
        batch = payload.get("rows", [])
        if not batch:
            break
        rows.extend(item["row"] for item in batch)
        print(f"fetched {len(rows)} rows")
        if len(batch) < page_size:
            break
        offset += page_size
    cache.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


def choose_rows(rows: list[dict], per_source: int = 8) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[row["data_source"]].append(row)

    rng = random.Random(20261208)
    chosen: list[dict] = []
    for source in sorted(groups):
        candidates = groups[source]
        rng.shuffle(candidates)
        by_type: dict[str, list[dict]] = defaultdict(list)
        for row in candidates:
            by_type[row["data_type"]].append(row)
        half = max(1, per_source // 2)
        picked: list[dict] = []
        for kind in ("text", "icon"):
            picked.extend(by_type.get(kind, [])[:half])
        if len(picked) < per_source:
            used = {item["file_name"] for item in picked}
            for row in candidates:
                if row["file_name"] not in used:
                    picked.append(row)
                    used.add(row["file_name"])
                if len(picked) >= per_source:
                    break
        chosen.extend(picked[:per_source])
    return chosen


def download_image(url: str, target: Path) -> tuple[int, int]:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=120) as response:
        raw = response.read()
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    image.save(target, format="PNG")
    return image.size


def main() -> None:
    rows = fetch_rows()
    print("total rows:", len(rows))
    print("sources:", Counter(row["data_source"] for row in rows))
    print("types:", Counter(row["data_type"] for row in rows))
    names = Counter(row["file_name"] for row in rows)
    print("unique screenshots:", len(names), "max annotations per screen:", max(names.values()))

    selected = choose_rows(rows)
    real_dir = DATA / "cases" / "real"
    real_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    for index, row in enumerate(selected, start=1):
        case_id = f"ss-{index:03d}"
        image_path = real_dir / f"{case_id}.png"
        if image_path.exists():
            with Image.open(image_path) as image:
                width, height = image.size
        else:
            width, height = download_image(row["image"]["src"], image_path)
        x1, y1, x2, y2 = row["bbox"]
        bbox_px = [
            round(x1 * width, 1),
            round(y1 * height, 1),
            round((x2 - x1) * width, 1),
            round((y2 - y1) * height, 1),
        ]
        manifest.append(
            {
                "id": case_id,
                "kind": "real",
                "image": f"data/cases/real/{case_id}.png",
                "width": width,
                "height": height,
                "instruction": row["instruction"],
                "data_source": row["data_source"],
                "data_type": row["data_type"],
                "file_name": row["file_name"],
                "bbox_norm": row["bbox"],
                "bbox_px": bbox_px,
            }
        )
        print(f"{case_id} {row['data_source']:8s} {row['data_type']:5s} {width}x{height} {row['instruction']}")

    (DATA / "real_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("selected:", len(manifest))


if __name__ == "__main__":
    main()
