"""Generate a Markdown report from the latest benchmark bundle."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LATEST = ROOT / "results" / "latest.json"
OUT = ROOT / "docs" / "report.md"
CN = timezone(timedelta(hours=8))


def load_i18n() -> dict:
    node = shutil.which("node")
    if not node:
        return {"sources": {}, "kinds": {}, "actions": {}, "cases": {}}
    script = (
        "global.window={};require('./web/i18n_zh.js');"
        "process.stdout.write(JSON.stringify(window.I18N_ZH));"
    )
    try:
        output = subprocess.check_output(
            [node, "-e", script], cwd=ROOT, text=True, encoding="utf-8"
        )
        return json.loads(output)
    except Exception:  # noqa: BLE001
        return {"sources": {}, "kinds": {}, "actions": {}, "cases": {}}


def fmt(value: float | int | None, digits: int = 2) -> str:
    return f"{float(value or 0):.{digits}f}"


def cn_time(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).astimezone(CN).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return value


def main() -> None:
    if not LATEST.exists():
        raise SystemExit("results/latest.json missing; run the benchmark first")
    data = json.loads(LATEST.read_text(encoding="utf-8"))
    i18n = load_i18n()
    models = sorted(data["models"], key=lambda item: item.get("avg_overall", 0), reverse=True)
    cases = data["cases"]
    dataset = data["dataset"]
    lines = [
        "# Interface Bench 评测报告",
        "",
        f"- 运行：`{data['run_id']}`",
        f"- 评测窗口：`{cn_time(data['started_at'])} → {cn_time(data['finished_at'])}`（UTC+8）",
        f"- 评分更新：`{cn_time(data.get('rescored_at'))}`（UTC+8）",
        f"- 用例：**{dataset['total']}** · GT 目标：**{dataset['targets']}**",
        f"- 有效结果模型：**{len([m for m in models if m.get('cases')])}**",
        "",
        "## 总榜",
        "",
        "| # | 模型 | 测试完成 | 总分 | 元素 | 动作 | 通过率 | F1 | IoU | 点中率 | P50 | 成本 |",
        "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for index, model in enumerate(models, start=1):
        if not model.get("cases"):
            continue
        lines.append(
            f"| {index} | {model['label']} | {cn_time(model.get('evaluated_at'))} | **{fmt(model.get('avg_overall'))}** | "
            f"{fmt(model.get('element_score'))} | {fmt(model.get('action_score'))} | "
            f"{fmt(model.get('pass_rate', 0) * 100, 0)}% | {fmt(model.get('element_f1'))} | "
            f"{fmt(model.get('element_iou'))} | {fmt(model.get('click_hit_rate', 0) * 100, 0)}% | "
            f"{fmt(model.get('latency_p50_ms', 0) / 1000, 1)}s | ${fmt(model.get('cost_usd'), 4)} |"
        )

    model_ids = {model["model_id"] for model in models if model.get("cases")}
    gemini38 = next((model for model in models if model["model_id"] == "gemini-3.8-flash"), None)
    if gemini38 and gemini38.get("raw_overall") is not None:
        lines.extend(
            [
                "",
                f"> **坐标口径**：Gemini 3.8 Flash 经本机 CM 上游测试；该通道返回 "
                f"{gemini38.get('coordinate_space', [1024, 1024])[0]}×"
                f"{gemini38.get('coordinate_space', [1024, 1024])[1]} 方形坐标，"
                f"总榜分数已按比例映射回原图。未映射的原始坐标分为 "
                f"{fmt(gemini38.get('raw_overall'))} / {fmt(gemini38.get('raw_element_score'))} / "
                f"{fmt(gemini38.get('raw_action_score'))}，通过率 "
                f"{fmt((gemini38.get('raw_pass_rate') or 0) * 100, 0)}%。",
            ]
        )

    common_cases = max((model.get("common_cases", 0) for model in models), default=0)
    if 0 < common_cases < dataset["total"]:
        lines.extend(
            [
                "",
                f"> **共同子集复核**：仅统计所有模型都成功返回的 {common_cases} 个 case。",
                "",
                "| 模型 | 共同子集总分 | 共同元素 | 共同动作 |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for model in models:
            if not model.get("cases"):
                continue
            lines.append(
                f"| {model['label']} | {fmt(model.get('common_overall'))} | "
                f"{fmt(model.get('common_element'))} | {fmt(model.get('common_action'))} |"
            )

    lines.extend(
        [
            "",
            "## 按来源",
            "",
            "| 场景 | " + " | ".join(model["label"] for model in models if model.get("cases")) + " |",
            "| --- | " + " | ".join("---:" for model in models if model.get("cases")) + " |",
        ]
    )
    sources = sorted({case["source"] for case in cases})
    for source in sources:
        cells = []
        for model in models:
            if not model.get("cases"):
                continue
            cells.append(fmt(model.get("by_source", {}).get(source, {}).get("avg_overall")))
        label = i18n.get("sources", {}).get(source, source)
        lines.append(f"| {label} | " + " | ".join(cells) + " |")

    lines.extend(
        [
            "",
            "## 按用例类型",
            "",
            "| 类型 | 模型 | 总分 | 用例数 |",
            "| --- | --- | ---: | ---: |",
        ]
    )

    for model in models:
        if not model.get("cases"):
            continue
        for kind, stats in sorted(model.get("by_kind", {}).items()):
            label = i18n.get("kinds", {}).get(kind, kind)
            lines.append(
                f"| {label} | {model['label']} | {fmt(stats['avg_overall'])} | {stats['cases']} |"
            )

    lines.extend(
        [
            "",
            "## 按动作类型",
            "",
            "| 动作 | 模型 | 用例数 | 动作分 | 总分 |",
            "| --- | --- | ---: | ---: | ---: |",
        ]
    )
    for model in models:
        if not model.get("cases"):
            continue
        for action, stats in sorted(model.get("by_action", {}).items()):
            label = i18n.get("actions", {}).get(action, action)
            lines.append(
                f"| {label} | {model['label']} | {stats['cases']} | "
                f"{fmt(stats.get('avg_action'))} | {fmt(stats.get('avg_overall'))} |"
            )

    valid_models = [model for model in models if model.get("cases")]
    if valid_models:
        best = valid_models[0]
        fastest = min(valid_models, key=lambda item: item.get("latency_p50_ms", 10**9))
        cheapest = min(valid_models, key=lambda item: item.get("cost_usd", 10**9))
        best_element = max(valid_models, key=lambda item: item.get("element_score", 0))
        best_action = max(valid_models, key=lambda item: item.get("action_score", 0))
        lines.extend(
            [
                "",
                "## 关键发现",
                "",
                f"- **总分最高**：{best['label']}，{fmt(best.get('avg_overall'))}。",
                f"- **元素标注最强**：{best_element['label']}，{fmt(best_element.get('element_score'))}。",
                f"- **动作返回最强**：{best_action['label']}，{fmt(best_action.get('action_score'))}。",
                f"- **最低 P50 延迟**：{fastest['label']}，{fmt(fastest.get('latency_p50_ms', 0) / 1000, 1)}s。",
                f"- **最低成本**：{cheapest['label']}，${fmt(cheapest.get('cost_usd'), 4)}。",
            ]
        )
        action_values = [model.get("action_score", 0) for model in valid_models]
        if max(action_values) - min(action_values) < 3:
            lines.append(
                "- **动作维度接近饱和**：点击类 case 的落点普遍准确，模型差异主要来自元素框质量；"
                "`type / scroll / press_key` 子集仍能拉开少量差距。"
            )

    low_cases = []
    for case in cases:
        results = list(case.get("results", {}).values())
        if not results:
            continue
        mean = sum(item["overall"] for item in results) / len(results)
        low_cases.append((mean, case["id"], case["title"], case["kind"]))
    low_cases.sort()
    lines.extend(["", "## 最难用例", "", "| 用例 | 平均分 | 类型 | 中文场景 |", "| --- | ---: | --- | --- |"])
    for mean, case_id, title, kind in low_cases[:10]:
        zh = i18n.get("cases", {}).get(case_id, {})
        label = zh.get("title") or title
        kind_label = i18n.get("kinds", {}).get(kind, kind)
        lines.append(f"| `{case_id}` | {fmt(mean)} | {kind_label} | {label[:90]} |")

    lines.extend(
        [
            "",
            "## 口径与限制",
            "",
            "- 元素分：`40% F1 + 30% 平均 IoU + 15% 中心命中 + 15% 标签准确率`。",
            "- 动作分：`40% 类型 + 45% 落点 + 15% 参数`。",
            "- 总分：`45% 元素 + 45% 动作 + 10% 有效性`。",
            "- 坐标：默认使用原图像素；Gemini 3.8 Flash 的 CM 通道使用 1024×1024 方形坐标，评分时映射回原图并保留原始分。",
            "- 真实样本来自 ScreenSpot-v2（Apache-2.0），合成样本为 HTML 渲染并逐像素对齐。",
            "- 若某模型返回 503/不可用，原始错误会落盘并从有效均分中排除。",
            "",
            f"完整逐用例结果：`results/runs/{data['run_id']}/results.json`",
        ]
    )
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
