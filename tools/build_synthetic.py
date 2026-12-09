"""Generate deterministic desktop screenshots with exact element geometry."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "data" / "screens"
CASES = ROOT / "data" / "cases" / "synthetic"
CHROME = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")


def esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def style(rect: list[int], extra: str = "") -> str:
    x, y, w, h = rect
    return f"left:{x}px;top:{y}px;width:{w}px;height:{h}px;{extra}"


def element_html(element: dict) -> str:
    role = element["role"]
    label = esc(element["label"])
    rect = element["rect"]
    variant = element.get("variant", "")
    if element.get("transparent"):
        return f'<div class="el el-hit" style="{style(rect)}" data-id="{element["id"]}"></div>'
    if role == "button":
        klass = "btn-primary" if variant == "primary" else "btn-secondary"
        glyph = f'<span class="glyph">{esc(element["icon"])}</span>' if element.get("icon") else ""
        return (
            f'<div class="el {klass}" style="{style(rect)}" data-id="{element["id"]}">'
            f"{glyph}<span>{label}</span></div>"
        )
    if role == "input":
        glyph = esc(element.get("icon", "⌕"))
        value = element.get("value")
        text = esc(value) if value else label
        klass = "has-value" if value else ""
        return (
            f'<div class="el input {klass}" style="{style(rect)}" data-id="{element["id"]}">'
            f'<span class="glyph">{glyph}</span><span class="input-text">{text}</span></div>'
        )
    if role == "toggle":
        on = element.get("on", True)
        return (
            f'<div class="el toggle" style="{style(rect)}" data-id="{element["id"]}">'
            f'<span class="track {"on" if on else ""}"><span class="knob"></span></span></div>'
        )
    if role == "icon":
        return (
            f'<div class="el icon-btn" style="{style(rect)}" data-id="{element["id"]}">'
            f'<span>{esc(element.get("icon", "•"))}</span></div>'
        )
    if role == "tab":
        active = "active" if element.get("active") else ""
        return (
            f'<div class="el tab {active}" style="{style(rect)}" data-id="{element["id"]}">'
            f'<span>{label}</span></div>'
        )
    if role == "chip":
        selected = "selected" if element.get("selected") else ""
        return (
            f'<div class="el chip {selected}" style="{style(rect)}" data-id="{element["id"]}">'
            f'<span>{label}</span></div>'
        )
    if role == "card":
        return (
            f'<div class="el card-hit" style="{style(rect)}" data-id="{element["id"]}">'
            f'<div class="card-title">{label}</div>'
            f'<div class="card-sub">{esc(element.get("sub", ""))}</div></div>'
        )
    return f'<div class="el el-hit" style="{style(rect)}" data-id="{element["id"]}"></div>'


def sidebar_html(items: list[str], active: str, brand: str, glyphs: list[str] | None = None) -> str:
    glyphs = glyphs or ["•"] * len(items)
    rows = []
    for index, (item, glyph) in enumerate(zip(items, glyphs)):
        klass = "side-item active" if item == active else "side-item"
        y = 80 + index * 44
        rows.append(
            f'<div class="{klass}" style="left:16px;top:{y}px;width:198px;height:36px">'
            f'<span class="side-glyph">{esc(glyph)}</span><span>{esc(item)}</span></div>'
        )
    return (
        f'<div class="side-brand" style="left:16px;top:14px;width:198px;height:44px">'
        f'<span class="brand-dot"></span><span>{esc(brand)}</span></div>' + "".join(rows)
    )


def mail_rows() -> str:
    people = [
        ("Maya Chen", "Q4 budget review", "The updated numbers are attached — please review before Thursday.", "09:42"),
        ("Design Weekly", "New component library", "12 new components are ready for handoff in Figma.", "09:18"),
        ("Liam Brooks", "Re: onboarding flow", "I left a few comments on the empty state copy.", "08:55"),
        ("Nimbus Billing", "Invoice #20418", "Your November invoice is now available.", "08:21"),
        ("Priya Shah", "Research synthesis", "Sharing the interview notes and the top five themes.", "Yesterday"),
        ("Alex Kim", "Sprint retro", "Quick reminder: retro moved to 3:30 PM today.", "Yesterday"),
        ("Support", "Ticket #8821 resolved", "The export issue has been fixed and deployed.", "Mon"),
        ("Noah Davis", "API contract v3", "Breaking changes are highlighted on page four.", "Mon"),
    ]
    rows = []
    for index, (name, subject, preview, when) in enumerate(people):
        y = 180 + index * 72
        rows.append(
            f'<div class="mail-row" style="left:266px;top:{y}px;width:1120px;height:72px">'
            f'<div class="avatar" style="background:{["#6366f1", "#0ea5e9", "#f59e0b", "#10b981"][index % 4]}">{name[0]}</div>'
            f'<div class="mail-main"><div class="mail-top"><span class="mail-name">{esc(name)}</span>'
            f'<span class="mail-time">{esc(when)}</span></div>'
            f'<div class="mail-subject">{esc(subject)}</div>'
            f'<div class="mail-preview">{esc(preview)}</div></div></div>'
        )
    return "".join(rows)


def file_grid() -> str:
    names = [
        ("Project Atlas", "folder", "#6366f1"),
        ("Brand kit", "folder", "#6366f1"),
        ("Q4 report.pdf", "pdf", "#ef4444"),
        ("Hero image.png", "image", "#0ea5e9"),
        ("Contracts", "folder", "#6366f1"),
        ("Roadmap.xlsx", "sheet", "#10b981"),
        ("Demo.mp4", "video", "#8b5cf6"),
        ("Archive.zip", "zip", "#f59e0b"),
        ("Research", "folder", "#6366f1"),
        ("Logo.svg", "image", "#0ea5e9"),
        ("Notes.md", "text", "#64748b"),
        ("Budget.pdf", "pdf", "#ef4444"),
    ]
    tiles = []
    for index, (name, kind, color) in enumerate(names):
        col, row = index % 4, index // 4
        x, y = 266 + col * 278, 200 + row * 160
        tiles.append(
            f'<div class="file-tile" style="left:{x}px;top:{y}px;width:250px;height:138px">'
            f'<div class="file-icon" style="background:{color}1a;color:{color}">{kind[:2].upper()}</div>'
            f'<div class="file-name">{esc(name)}</div><div class="file-meta">Updated today</div></div>'
        )
    return "".join(tiles)


def settings_devices() -> str:
    devices = [
        ("Surface Headphones 2", "Connected · 82%", "🎧"),
        ("MX Master 3S", "Connected · 64%", "🖱"),
        ("Surface Keyboard", "Paired · 91%", "⌨"),
    ]
    rows = []
    for index, (name, meta, glyph) in enumerate(devices):
        y = 420 + index * 72
        rows.append(
            f'<div class="device-row" style="left:266px;top:{y}px;width:620px;height:60px">'
            f'<div class="device-icon">{glyph}</div><div><div class="device-name">{esc(name)}</div>'
            f'<div class="device-meta">{esc(meta)}</div></div></div>'
        )
    return "".join(rows)


def sheet_grid() -> str:
    letters = "ABCDEFGH"
    header = "".join(
        f'<div class="sheet-head" style="left:{index * 136}px;width:136px">{letter}</div>'
        for index, letter in enumerate(letters)
    )
    rows = []
    for row in range(14):
        cells = "".join(
            f'<div class="sheet-cell" style="left:{col * 136}px;top:{32 + row * 40}px;width:136px;height:40px">'
            + (
                f"{esc(str((row + 1) * (col + 3) * 1250))}"
                if row > 0 and col > 0
                else esc(str(row + 1)) if col == 0 else esc(letters[col])
            )
            + "</div>"
            for col in range(8)
        )
        rows.append(cells)
    return (
        f'<div class="sheet-wrap" style="left:266px;top:228px;width:1120px;height:600px">'
        f'<div class="sheet-row" style="top:0">{header}</div>' + "".join(rows) + "</div>"
    )


def chat_messages() -> str:
    messages = [
        ("Maya Chen", "#6366f1", "The new empty states are live in staging. Can someone sanity-check the copy?", "10:02"),
        ("Liam Brooks", "#0ea5e9", "Looks good on desktop. The mobile spacing still feels tight around the CTA.", "10:04"),
        ("Priya Shah", "#f59e0b", "I can take the mobile pass after standup. Adding screenshots to the thread.", "10:06"),
        ("Alex Kim", "#10b981", "Reminder: design critique is at 2 PM. Bring one flow you want feedback on.", "10:08"),
    ]
    rows = []
    for index, (name, color, text, when) in enumerate(messages):
        y = 150 + index * 126
        rows.append(
            f'<div class="msg-row" style="left:266px;top:{y}px;width:1120px">'
            f'<div class="avatar" style="background:{color}">{name[0]}</div>'
            f'<div class="msg-body"><div class="msg-top"><span class="msg-name">{esc(name)}</span>'
            f'<span class="msg-time">{esc(when)}</span></div>'
            f'<div class="msg-text">{esc(text)}</div></div></div>'
        )
    return "".join(rows)


def shop_product() -> str:
    return (
        '<div class="product-art" style="left:56px;top:130px;width:720px;height:620px">'
        '<div class="product-glow"></div><div class="product-shoe">AERO</div>'
        '<div class="product-caption">Nimbus Aero Runner ·限量配色</div></div>'
        '<div class="shop-title" style="left:836px;top:150px;width:480px">Nimbus Aero Runner</div>'
        '<div class="shop-price" style="left:836px;top:210px;width:480px">¥1,299</div>'
        '<div class="shop-copy" style="left:836px;top:270px;width:480px">'
        "Lightweight daily trainer with a responsive foam midsole and a breathable knit upper. "
        "Designed for 5–15 km runs on road and treadmill.</div>"
        '<div class="shop-label" style="left:836px;top:405px">Size</div>'
        '<div class="shop-label" style="left:836px;top:585px">Reviews</div>'
        '<div class="stars" style="left:836px;top:650px;width:180px">★★★★★ <span>4.8 · 126 reviews</span></div>'
    )


def ide_code() -> str:
    lines = [
        ("1", "from fastapi import FastAPI"),
        ("2", "from pydantic import BaseModel"),
        ("3", ""),
        ("4", "app = FastAPI(title=\"Nimbus API\")"),
        ("5", ""),
        ("6", "class Task(BaseModel):"),
        ("7", "    title: str"),
        ("8", "    done: bool = False"),
        ("9", ""),
        ("10", "@app.get(\"/tasks\")"),
        ("11", "async def list_tasks():"),
        ("12", "    return await db.tasks.all()"),
        ("13", ""),
        ("14", "@app.post(\"/tasks\")"),
        ("15", "async def create_task(task: Task):"),
        ("16", "    return await db.tasks.create(task)"),
    ]
    rows = []
    for index, (number, code) in enumerate(lines):
        klass = "kw" if any(key in code for key in ("from ", "class ", "async ", "@app")) else ""
        rows.append(
            f'<div class="code-line" style="top:{index * 32}px">'
            f'<span class="line-no">{number}</span><span class="{klass}">{esc(code)}</span></div>'
        )
    return (
        '<div class="code-wrap" style="left:266px;top:120px;width:1120px;height:560px">'
        + "".join(rows)
        + "</div>"
        '<div class="terminal-wrap" style="left:266px;top:700px;width:1120px;height:120px">'
        '<div class="terminal-line"><span class="prompt">$</span> uvicorn main:app --reload</div>'
        '<div class="terminal-line muted">INFO:     Uvicorn running on http://127.0.0.1:8000</div>'
        '<div class="terminal-line muted">INFO:     Application startup complete.</div></div>'
    )


def calendar_week() -> str:
    days = ["Mon 7", "Tue 8", "Wed 9", "Thu 10", "Fri 11", "Sat 12", "Sun 13"]
    heads = "".join(
        f'<div class="cal-head" style="left:{index * 160}px;width:160px">{day}</div>'
        for index, day in enumerate(days)
    )
    cells = "".join(
        f'<div class="cal-cell" style="left:{col * 160}px;top:{44 + row * 72}px;width:160px;height:72px"></div>'
        for row in range(8)
        for col in range(7)
    )
    events = [
        (1, 1, 160, 72, "#6366f1", "Design critique"),
        (3, 2, 160, 144, "#10b981", "Sprint planning"),
        (5, 3, 160, 72, "#f59e0b", "1:1 with Maya"),
        (2, 5, 160, 72, "#0ea5e9", "User interview"),
    ]
    event_html = "".join(
        f'<div class="cal-event" style="left:{col * 160 + 8}px;top:{44 + row * 72 + 8}px;'
        f'width:{width - 16}px;height:{height - 16}px;background:{color}">{esc(title)}</div>'
        for col, row, width, height, color, title in events
    )
    return (
        '<div class="cal-wrap" style="left:266px;top:160px;width:1120px;height:650px">'
        + heads
        + cells
        + event_html
        + "</div>"
    )


def analytics_chart() -> str:
    bars = [34, 48, 42, 61, 55, 72, 68, 80, 74, 88, 83, 95]
    bar_html = "".join(
        f'<div class="bar" style="height:{value}%;left:{index * 86}px;width:54px"></div>'
        for index, value in enumerate(bars)
    )
    kpis = [
        ("Revenue", "¥2.84M", "+18.4%", "#10b981"),
        ("Active users", "48,219", "+7.2%", "#6366f1"),
        ("Conversion", "4.82%", "+1.1%", "#0ea5e9"),
        ("Churn", "1.94%", "-0.3%", "#f59e0b"),
    ]
    kpi_html = "".join(
        f'<div class="kpi-card" style="left:{266 + index * 284}px;top:110px;width:260px;height:120px">'
        f'<div class="kpi-label">{esc(label)}</div><div class="kpi-value">{esc(value)}</div>'
        f'<div class="kpi-delta" style="color:{color}">{esc(delta)}</div></div>'
        for index, (label, value, delta, color) in enumerate(kpis)
    )
    return (
        kpi_html
        + '<div class="chart-panel" style="left:266px;top:280px;width:1120px;height:480px">'
        '<div class="chart-title">Revenue by week</div>'
        f'<div class="chart-bars" style="left:40px;top:70px;width:1032px;height:340px">{bar_html}</div>'
        '<div class="chart-baseline" style="left:40px;top:410px;width:1032px"></div>'
        '<div class="chart-axis" style="left:40px;top:420px;width:1032px">Jan · Feb · Mar · Apr · May · Jun · Jul · Aug · Sep · Oct · Nov · Dec</div>'
        "</div>"
    )


def kanban_board() -> str:
    columns = [
        ("Backlog", "#64748b", ["Dark mode audit", "Export CSV", "Empty state copy"]),
        ("In progress", "#6366f1", ["Login bug", "New onboarding", "Search filters"]),
        ("Review", "#f59e0b", ["Billing page", "Mobile nav"]),
        ("Done", "#10b981", ["SSO setup", "Audit log"]),
    ]
    cols = []
    for col_index, (name, color, cards) in enumerate(columns):
        x = 266 + col_index * 280
        card_html = "".join(
            f'<div class="kanban-card" style="left:8px;top:{64 + card_index * 92}px;width:252px;height:78px">'
            f'<div class="kanban-tag" style="background:{color}1a;color:{color}">Task</div>'
            f'<div class="kanban-title">{esc(card)}</div></div>'
            for card_index, card in enumerate(cards)
        )
        cols.append(
            f'<div class="kanban-col" style="left:{x}px;top:140px;width:268px;height:660px">'
            f'<div class="kanban-head"><span style="background:{color}"></span>{esc(name)}</div>'
            f"{card_html}</div>"
        )
    return "".join(cols)


def screen_html(screen: dict) -> str:
    theme = "dark" if screen.get("dark") else "light"
    elements = "".join(element_html(item) for item in screen["elements"])
    sidebar = sidebar_html(
        screen["sidebar"],
        screen["active"],
        screen["brand"],
        screen.get("glyphs"),
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; width: 1440px; height: 900px; overflow: hidden; }}
body {{
  font-family: "Segoe UI", "Microsoft YaHei", "Segoe UI Emoji", sans-serif;
  background: radial-gradient(circle at 20% 10%, #c7d7ff 0, transparent 36%),
              radial-gradient(circle at 82% 78%, #ffd9c7 0, transparent 40%),
              linear-gradient(135deg, #e8edf7 0%, #dfe7f3 45%, #eef1f7 100%);
}}
body.dark {{
  background: radial-gradient(circle at 18% 12%, #1e2b5c 0, transparent 38%),
              radial-gradient(circle at 84% 78%, #3b1d4a 0, transparent 42%),
              linear-gradient(135deg, #080d18 0%, #0c1322 55%, #101728 100%);
}}
:root {{
  --window: #ffffff; --chrome: #f7f9fc; --sidebar: #f3f5f9; --surface: #ffffff;
  --text: #101828; --muted: #667085; --border: #e3e8ef; --accent: #4f46e5;
  --accent-soft: #eef2ff; --shadow: 0 30px 80px rgba(15, 23, 42, .24);
}}
.dark {{
  --window: #121a2b; --chrome: #0d1423; --sidebar: #0f1727; --surface: #172033;
  --text: #e6edf8; --muted: #8ea0b8; --border: #22304a; --accent: #7c8cff;
  --accent-soft: #1b2540; --shadow: 0 30px 90px rgba(0, 0, 0, .55);
}}
.window {{
  position: absolute; left: 24px; top: 24px; width: 1392px; height: 852px;
  background: var(--window); border-radius: 16px; box-shadow: var(--shadow);
  overflow: hidden; border: 1px solid rgba(255,255,255,.08);
}}
.titlebar {{
  position: absolute; left: 0; top: 0; width: 1392px; height: 40px;
  background: var(--chrome); border-bottom: 1px solid var(--border);
  display: flex; align-items: center; padding: 0 14px; gap: 8px; z-index: 3;
}}
.light-dot {{ width: 11px; height: 11px; border-radius: 50%; display: inline-block; }}
.window-title {{
  margin-left: 10px; color: var(--muted); font-size: 12px; letter-spacing: .2px;
}}
.title-spacer {{ flex: 1; }}
.win-ctrl {{ color: var(--muted); font-size: 13px; margin-left: 10px; }}
.sidebar {{
  position: absolute; left: 0; top: 40px; width: 230px; height: 812px;
  background: var(--sidebar); border-right: 1px solid var(--border); z-index: 2;
}}
.side-brand {{
  position: absolute; display: flex; align-items: center; gap: 9px;
  font-weight: 700; font-size: 15px; color: var(--text); padding: 0 10px;
}}
.brand-dot {{
  width: 24px; height: 24px; border-radius: 8px; display: inline-block;
  background: linear-gradient(135deg, #6366f1, #0ea5e9);
  box-shadow: 0 4px 10px rgba(79,70,229,.35);
}}
.side-item {{
  position: absolute; display: flex; align-items: center; gap: 10px;
  padding: 0 10px; border-radius: 8px; color: var(--muted); font-size: 13px;
}}
.side-item.active {{ background: var(--accent-soft); color: var(--accent); font-weight: 600; }}
.side-glyph {{ width: 18px; display: inline-flex; justify-content: center; }}
.main {{ position: absolute; left: 0; top: 40px; width: 1392px; height: 812px; }}
.topbar {{
  position: absolute; left: 0; top: 0; width: 1392px; height: 72px;
  border-bottom: 1px solid var(--border); z-index: 1;
}}
.topbar-title {{
  position: absolute; left: 266px; top: 16px; color: var(--text);
  font-size: 20px; font-weight: 700;
}}
.topbar-sub {{ position: absolute; left: 266px; top: 44px; color: var(--muted); font-size: 11px; }}
.decor {{ position: absolute; z-index: 2; }}
.el {{ position: absolute; z-index: 5; display: flex; align-items: center; }}
.el-hit {{ z-index: 6; }}
.btn-primary {{
  background: var(--accent); color: #fff; border-radius: 9px; padding: 0 16px;
  font-size: 13px; font-weight: 650; gap: 8px; justify-content: center;
  box-shadow: 0 8px 20px rgba(79,70,229,.28);
}}
.btn-secondary {{
  background: var(--surface); color: var(--text); border: 1px solid var(--border);
  border-radius: 9px; padding: 0 14px; font-size: 12.5px; font-weight: 600; gap: 8px;
  justify-content: center;
}}
.glyph {{ opacity: .9; }}
.input {{
  background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 0 12px; gap: 8px; color: var(--muted); font-size: 12.5px;
}}
.input.has-value {{ color: var(--text); }}
.input-text {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.icon-btn {{
  background: var(--surface); border: 1px solid var(--border); border-radius: 9px;
  justify-content: center; color: var(--text); font-size: 16px;
}}
.toggle {{ justify-content: center; }}
.track {{
  width: 44px; height: 24px; border-radius: 999px; background: #cbd5e1;
  position: relative; display: inline-block;
}}
.track.on {{ background: var(--accent); }}
.knob {{
  position: absolute; top: 3px; left: 3px; width: 18px; height: 18px;
  border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.25);
}}
.track.on .knob {{ left: 23px; }}
.tab {{
  justify-content: center; border-radius: 8px; color: var(--muted); font-size: 12px;
  font-weight: 600;
}}
.tab.active {{ background: var(--accent-soft); color: var(--accent); }}
.chip {{
  justify-content: center; border-radius: 20px; border: 1px solid var(--border);
  color: var(--text); font-size: 12px; background: var(--surface);
}}
.chip.selected {{ background: var(--text); color: var(--window); border-color: var(--text); }}
.card-hit {{
  display: block; padding: 16px; background: var(--surface);
  border: 1px solid var(--border); border-radius: 14px;
}}
.card-title {{ color: var(--text); font-weight: 650; font-size: 14px; }}
.card-sub {{ color: var(--muted); font-size: 11px; margin-top: 6px; }}
.avatar {{
  width: 36px; height: 36px; border-radius: 50%; color: #fff; display: flex;
  align-items: center; justify-content: center; font-weight: 700; font-size: 13px;
  flex: 0 0 36px;
}}
.mail-row {{
  position: absolute; display: flex; align-items: center; gap: 14px;
  border-bottom: 1px solid var(--border); padding: 0 10px;
}}
.mail-main {{ min-width: 0; flex: 1; }}
.mail-top {{ display: flex; justify-content: space-between; }}
.mail-name {{ color: var(--text); font-weight: 650; font-size: 12.5px; }}
.mail-time {{ color: var(--muted); font-size: 11px; }}
.mail-subject {{ color: var(--text); font-size: 12.5px; margin-top: 3px; }}
.mail-preview {{ color: var(--muted); font-size: 11.5px; margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.file-tile {{
  position: absolute; background: var(--surface); border: 1px solid var(--border);
  border-radius: 12px; padding: 14px;
}}
.file-icon {{
  width: 38px; height: 38px; border-radius: 9px; display: flex; align-items: center;
  justify-content: center; font-size: 10px; font-weight: 800; letter-spacing: .5px;
}}
.file-name {{ color: var(--text); font-size: 12.5px; font-weight: 600; margin-top: 12px; }}
.file-meta {{ color: var(--muted); font-size: 10.5px; margin-top: 4px; }}
.device-row {{
  position: absolute; display: flex; align-items: center; gap: 14px;
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  padding: 0 16px;
}}
.device-icon {{ font-size: 20px; }}
.device-name {{ color: var(--text); font-size: 12.5px; font-weight: 600; }}
.device-meta {{ color: var(--muted); font-size: 11px; margin-top: 2px; }}
.sheet-wrap {{ position: absolute; overflow: hidden; border: 1px solid var(--border); background: var(--surface); }}
.sheet-row {{ position: absolute; left: 0; }}
.sheet-head {{
  position: absolute; height: 32px; background: var(--chrome); border-right: 1px solid var(--border);
  border-bottom: 1px solid var(--border); color: var(--muted); font-size: 10px;
  display: flex; align-items: center; justify-content: center;
}}
.sheet-cell {{
  position: absolute; border-right: 1px solid var(--border); border-bottom: 1px solid var(--border);
  color: var(--text); font-size: 10.5px; padding: 0 8px; display: flex; align-items: center;
}}
.msg-row {{ position: absolute; display: flex; gap: 12px; }}
.msg-body {{ flex: 1; }}
.msg-top {{ display: flex; align-items: baseline; gap: 8px; }}
.msg-name {{ color: var(--text); font-weight: 650; font-size: 12.5px; }}
.msg-time {{ color: var(--muted); font-size: 10.5px; }}
.msg-text {{ color: var(--text); font-size: 12.5px; margin-top: 5px; line-height: 1.45; }}
.product-art {{
  position: absolute; border-radius: 20px; overflow: hidden;
  background: linear-gradient(135deg, #dbeafe 0%, #ede9fe 55%, #fce7f3 100%);
}}
.product-glow {{
  position: absolute; left: 120px; top: 90px; width: 480px; height: 480px;
  border-radius: 50%; background: radial-gradient(circle, rgba(99,102,241,.35), transparent 68%);
}}
.product-shoe {{
  position: absolute; left: 110px; top: 190px; width: 500px; height: 240px;
  border-radius: 120px 180px 80px 120px; background: linear-gradient(135deg, #312e81, #6366f1 60%, #a5b4fc);
  box-shadow: inset -30px -30px 60px rgba(0,0,0,.25), 0 40px 60px rgba(49,46,129,.35);
  color: rgba(255,255,255,.85); font-size: 54px; font-weight: 800; letter-spacing: 8px;
  display: flex; align-items: center; justify-content: center; transform: rotate(-8deg);
}}
.product-caption {{
  position: absolute; left: 40px; bottom: 36px; color: #3730a3; font-size: 12px; font-weight: 600;
}}
.shop-title {{ position: absolute; color: var(--text); font-size: 30px; font-weight: 750; }}
.shop-price {{ position: absolute; color: var(--text); font-size: 24px; font-weight: 700; }}
.shop-copy {{ position: absolute; color: var(--muted); font-size: 12.5px; line-height: 1.6; }}
.shop-label {{ position: absolute; color: var(--text); font-size: 12px; font-weight: 650; }}
.stars {{ position: absolute; color: #f59e0b; font-size: 13px; letter-spacing: 2px; }}
.stars span {{ color: var(--muted); font-size: 11px; letter-spacing: 0; margin-left: 6px; }}
.code-wrap {{
  position: absolute; background: #0b1020; border-radius: 12px; border: 1px solid #1e293b;
  padding: 18px 0; overflow: hidden;
}}
.code-line {{
  position: absolute; left: 0; width: 100%; height: 32px; display: flex; align-items: center;
  color: #cbd5e1; font-family: "Cascadia Code", Consolas, monospace; font-size: 12px;
}}
.line-no {{ width: 46px; text-align: right; padding-right: 18px; color: #475569; }}
.kw {{ color: #93c5fd; }}
.terminal-wrap {{
  position: absolute; background: #080d18; border-radius: 12px; border: 1px solid #1e293b;
  padding: 16px 18px; color: #d1d5db; font-family: "Cascadia Code", Consolas, monospace;
  font-size: 11.5px; line-height: 1.8;
}}
.terminal-line.muted {{ color: #64748b; }}
.prompt {{ color: #34d399; }}
.cal-wrap {{ position: absolute; border: 1px solid var(--border); border-radius: 12px; overflow: hidden; background: var(--surface); }}
.cal-head {{
  position: absolute; top: 0; height: 44px; color: var(--muted); font-size: 10.5px;
  display: flex; align-items: center; justify-content: center; border-bottom: 1px solid var(--border);
}}
.cal-cell {{ position: absolute; top: 44px; border-right: 1px solid var(--border); border-bottom: 1px solid var(--border); }}
.cal-event {{
  position: absolute; border-radius: 6px; color: #fff; font-size: 9.5px; padding: 5px 6px;
  opacity: .92; overflow: hidden;
}}
.kpi-card {{
  position: absolute; background: var(--surface); border: 1px solid var(--border);
  border-radius: 14px; padding: 16px;
}}
.kpi-label {{ color: var(--muted); font-size: 11px; }}
.kpi-value {{ color: var(--text); font-size: 24px; font-weight: 750; margin-top: 8px; }}
.kpi-delta {{ font-size: 10.5px; margin-top: 4px; }}
.chart-panel {{
  position: absolute; background: var(--surface); border: 1px solid var(--border);
  border-radius: 14px;
}}
.chart-title {{ position: absolute; left: 24px; top: 18px; color: var(--text); font-size: 13px; font-weight: 650; }}
.chart-bars {{ position: absolute; display: flex; align-items: flex-end; gap: 32px; }}
.bar {{ position: absolute; bottom: 0; border-radius: 6px 6px 2px 2px; background: linear-gradient(180deg, #818cf8, #4f46e5); opacity: .9; }}
.chart-baseline {{ position: absolute; height: 1px; background: var(--border); }}
.chart-axis {{ position: absolute; color: var(--muted); font-size: 9.5px; letter-spacing: .2px; }}
.kanban-col {{
  position: absolute; background: var(--sidebar); border: 1px solid var(--border);
  border-radius: 14px; padding: 10px;
}}
.kanban-head {{
  display: flex; align-items: center; gap: 8px; color: var(--text);
  font-size: 12px; font-weight: 650; padding: 4px 4px 10px;
}}
.kanban-head span {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; }}
.kanban-card {{ position: absolute; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 9px; }}
.kanban-tag {{ display: inline-block; border-radius: 5px; padding: 2px 6px; font-size: 8.5px; font-weight: 700; }}
.kanban-title {{ color: var(--text); font-size: 11px; font-weight: 600; margin-top: 7px; }}
</style>
</head>
<body class="{theme}">
<div class="window">
  <div class="titlebar">
    <span class="light-dot" style="background:#ff5f57"></span>
    <span class="light-dot" style="background:#febc2e"></span>
    <span class="light-dot" style="background:#28c840"></span>
    <span class="window-title">{esc(screen["window_title"])}</span>
    <span class="title-spacer"></span>
    <span class="win-ctrl">—</span><span class="win-ctrl">▢</span><span class="win-ctrl">✕</span>
  </div>
  <div class="sidebar">{sidebar}</div>
  <div class="main">
    <div class="topbar">
      <div class="topbar-title">{esc(screen["title"])}</div>
      <div class="topbar-sub">{esc(screen.get("sub", ""))}</div>
    </div>
    {screen["decor"]}
    {elements}
  </div>
</div>
</body>
</html>"""


def build_screens() -> list[dict]:
    screens = [
        {
            "id": "mail",
            "brand": "Nimbus Mail",
            "window_title": "Nimbus Mail — Inbox",
            "title": "Inbox",
            "sub": "24 unread · 3 flagged",
            "sidebar": ["Inbox", "Starred", "Sent", "Drafts", "Archive", "Trash"],
            "active": "Inbox",
            "glyphs": ["✉", "★", "➤", "▤", "▣", "⌫"],
            "decor": mail_rows(),
            "elements": [
                {"id": "search", "label": "Search mail", "role": "input", "rect": [676, 50, 420, 40]},
                {"id": "refresh", "label": "Refresh", "role": "icon", "icon": "↻", "rect": [1216, 50, 40, 40]},
                {"id": "more", "label": "More", "role": "icon", "icon": "⋯", "rect": [1266, 50, 40, 40]},
                {"id": "avatar", "label": "Account", "role": "icon", "icon": "M", "rect": [1316, 50, 40, 40]},
                {"id": "compose", "label": "Compose", "role": "button", "variant": "primary", "icon": "✎", "rect": [1016, 120, 160, 42]},
                {"id": "settings", "label": "Settings", "role": "icon", "icon": "⚙", "rect": [1316, 120, 40, 40]},
                {"id": "inbox", "label": "Inbox", "role": "button", "transparent": True, "rect": [16, 80, 198, 36]},
            ],
        },
        {
            "id": "files",
            "brand": "Nimbus Files",
            "window_title": "Nimbus Files — Downloads",
            "title": "Downloads",
            "sub": "Home > Downloads · 12 items",
            "sidebar": ["Quick access", "Desktop", "Downloads", "Documents", "Pictures", "This PC"],
            "active": "Downloads",
            "glyphs": ["⌂", "▭", "↓", "▤", "▧", "▢"],
            "decor": file_grid(),
            "elements": [
                {"id": "search", "label": "Search files", "role": "input", "rect": [676, 50, 360, 40]},
                {"id": "upload", "label": "Upload", "role": "button", "icon": "↑", "rect": [836, 120, 120, 40]},
                {"id": "new_folder", "label": "New folder", "role": "button", "variant": "primary", "icon": "+", "rect": [976, 120, 140, 40]},
                {"id": "sort", "label": "Sort", "role": "button", "icon": "⇅", "rect": [1126, 120, 120, 40]},
                {"id": "details", "label": "Details", "role": "button", "icon": "ⓘ", "rect": [1256, 120, 120, 40]},
                {"id": "downloads", "label": "Downloads", "role": "button", "transparent": True, "rect": [16, 168, 198, 36]},
            ],
        },
        {
            "id": "settings",
            "brand": "Nimbus Settings",
            "window_title": "Settings — Bluetooth & devices",
            "title": "Bluetooth & devices",
            "sub": "Manage wireless devices and preferences",
            "sidebar": ["System", "Bluetooth & devices", "Network", "Personalization", "Apps", "Privacy"],
            "active": "Bluetooth & devices",
            "glyphs": ["▣", "⌁", "◍", "◐", "▦", "◈"],
            "dark": True,
            "decor": (
                '<div class="decor" style="left:956px;top:154px;color:var(--text);font-size:12px;">Bluetooth</div>'
                '<div class="decor" style="left:956px;top:224px;color:var(--text);font-size:12px;">Wi-Fi</div>'
                + settings_devices()
            ),
            "elements": [
                {"id": "search", "label": "Search settings", "role": "input", "rect": [676, 50, 360, 40]},
                {"id": "display", "label": "Display", "role": "card", "sub": "Brightness, night light, scaling", "rect": [266, 290, 320, 110]},
                {"id": "privacy", "label": "Privacy", "role": "button", "transparent": True, "rect": [16, 300, 198, 36]},
                {"id": "bluetooth", "label": "Bluetooth", "role": "toggle", "rect": [1116, 150, 64, 32]},
                {"id": "wifi", "label": "Wi-Fi", "role": "toggle", "rect": [1116, 220, 64, 32]},
                {"id": "add_device", "label": "Add device", "role": "button", "variant": "primary", "icon": "+", "rect": [976, 320, 180, 40]},
            ],
        },
        {
            "id": "sheet",
            "brand": "Nimbus Sheets",
            "window_title": "Q4 Budget.xlsx — Nimbus Sheets",
            "title": "Q4 Budget.xlsx",
            "sub": "Home · Saved to cloud",
            "sidebar": ["File", "Home", "Insert", "Data", "Review", "View"],
            "active": "Home",
            "glyphs": ["▤", "⌂", "＋", "▦", "✓", "◉"],
            "decor": sheet_grid(),
            "elements": [
                {"id": "share", "label": "Share", "role": "button", "variant": "primary", "rect": [1186, 50, 130, 36]},
                {"id": "formula", "label": "Formula bar", "role": "input", "icon": "fx", "rect": [276, 118, 760, 36]},
                {"id": "find", "label": "Find", "role": "input", "rect": [1076, 118, 160, 36]},
                {"id": "filter", "label": "Filter", "role": "button", "icon": "⌄", "rect": [1066, 178, 110, 36]},
                {"id": "chart", "label": "Insert chart", "role": "button", "icon": "▥", "rect": [1186, 178, 130, 36]},
                {"id": "grid", "label": "Spreadsheet grid", "role": "button", "transparent": True, "rect": [266, 228, 1120, 600]},
            ],
        },
        {
            "id": "chat",
            "brand": "Nimbus Chat",
            "window_title": "Nimbus Chat — #design",
            "title": "# design",
            "sub": "12 members · active now",
            "sidebar": ["General", "Design", "Engineering", "Research", "Random"],
            "active": "Design",
            "glyphs": ["#", "#", "#", "#", "#"],
            "dark": True,
            "decor": chat_messages(),
            "elements": [
                {"id": "search", "label": "Search messages", "role": "input", "rect": [676, 50, 420, 40]},
                {"id": "members", "label": "Members", "role": "icon", "icon": "◍", "rect": [1316, 50, 40, 40]},
                {"id": "channels", "label": "Channel list", "role": "button", "transparent": True, "rect": [16, 120, 198, 36]},
                {"id": "attach", "label": "Attach file", "role": "icon", "icon": "📎", "rect": [1156, 750, 40, 40]},
                {"id": "emoji", "label": "Emoji", "role": "icon", "icon": "☺", "rect": [1206, 750, 40, 40]},
                {"id": "send", "label": "Send", "role": "button", "variant": "primary", "icon": "➤", "rect": [1266, 750, 110, 40]},
            ],
        },
        {
            "id": "shop",
            "brand": "Nimbus Store",
            "window_title": "Nimbus Store — Aero Runner",
            "title": "Nimbus Store",
            "sub": "Free shipping over ¥299",
            "sidebar": [],
            "active": "",
            "decor": shop_product(),
            "elements": [
                {"id": "search", "label": "Search products", "role": "input", "rect": [456, 44, 420, 44]},
                {"id": "wishlist", "label": "Wishlist", "role": "icon", "icon": "♡", "rect": [1216, 44, 44, 44]},
                {"id": "cart", "label": "Cart", "role": "icon", "icon": "⛬", "rect": [1276, 44, 44, 44]},
                {"id": "size_l", "label": "Size Large", "role": "chip", "selected": True, "rect": [1016, 440, 70, 40]},
                {"id": "add_to_cart", "label": "Add to cart", "role": "button", "variant": "primary", "icon": "⛬", "rect": [876, 520, 280, 56]},
                {"id": "reviews", "label": "Reviews", "role": "button", "rect": [876, 610, 180, 40]},
            ],
        },
        {
            "id": "ide",
            "brand": "Nimbus IDE",
            "window_title": "app.py — Nimbus IDE",
            "title": "app.py",
            "sub": "main · Python 3.13",
            "sidebar": ["Explorer", "Search", "Source control", "Run", "Extensions"],
            "active": "Explorer",
            "glyphs": ["▤", "⌕", "⑂", "▶", "▦"],
            "dark": True,
            "decor": ide_code(),
            "elements": [
                {"id": "search", "label": "Search files", "role": "input", "rect": [836, 50, 240, 36]},
                {"id": "run", "label": "Run", "role": "button", "variant": "primary", "icon": "▶", "rect": [1156, 50, 110, 36]},
                {"id": "debug", "label": "Debug", "role": "button", "icon": "◉", "rect": [1276, 50, 110, 36]},
                {"id": "explorer", "label": "File explorer", "role": "button", "transparent": True, "rect": [16, 120, 198, 36]},
                {"id": "editor", "label": "Editor", "role": "button", "transparent": True, "rect": [266, 120, 1120, 560]},
                {"id": "terminal", "label": "Terminal", "role": "button", "transparent": True, "rect": [266, 700, 1120, 120]},
            ],
        },
        {
            "id": "calendar",
            "brand": "Nimbus Calendar",
            "window_title": "December 2026 — Nimbus Calendar",
            "title": "December 2026",
            "sub": "Week 50 · 4 events",
            "sidebar": ["Day", "Week", "Month", "Calendars", "Tasks"],
            "active": "Week",
            "glyphs": ["◫", "▦", "▤", "◍", "✓"],
            "decor": calendar_week(),
            "elements": [
                {"id": "search", "label": "Search calendar", "role": "input", "rect": [676, 50, 260, 40]},
                {"id": "today", "label": "Today", "role": "button", "rect": [956, 50, 100, 40]},
                {"id": "new_event", "label": "New event", "role": "button", "variant": "primary", "icon": "+", "rect": [1136, 50, 150, 40]},
                {"id": "week", "label": "Week view", "role": "tab", "active": True, "rect": [976, 110, 90, 34]},
                {"id": "month", "label": "Month view", "role": "tab", "rect": [1076, 110, 90, 34]},
                {"id": "calendar_list", "label": "Calendar list", "role": "button", "transparent": True, "rect": [16, 260, 198, 36]},
            ],
        },
        {
            "id": "analytics",
            "brand": "Nimbus Analytics",
            "window_title": "Product analytics — Nimbus",
            "title": "Product analytics",
            "sub": "Last 30 days · All segments",
            "sidebar": ["Overview", "Reports", "Segments", "Settings"],
            "active": "Overview",
            "glyphs": ["◔", "▤", "◍", "⚙"],
            "dark": True,
            "decor": analytics_chart(),
            "elements": [
                {"id": "date_range", "label": "Date range", "role": "button", "icon": "▦", "rect": [956, 50, 200, 40]},
                {"id": "export", "label": "Export", "role": "button", "icon": "↓", "rect": [1176, 50, 110, 40]},
                {"id": "filter", "label": "Filter", "role": "button", "icon": "⌄", "rect": [1296, 50, 90, 40]},
                {"id": "refresh", "label": "Refresh", "role": "icon", "icon": "↻", "rect": [1296, 110, 40, 40]},
                {"id": "segments", "label": "Segments", "role": "button", "transparent": True, "rect": [16, 168, 198, 36]},
                {"id": "chart", "label": "Revenue chart", "role": "button", "transparent": True, "rect": [266, 280, 1120, 480]},
            ],
        },
        {
            "id": "kanban",
            "brand": "Nimbus Board",
            "window_title": "Sprint 42 — Nimbus Board",
            "title": "Sprint 42",
            "sub": "12 tasks · 4 days left",
            "sidebar": ["Projects", "My tasks", "Inbox", "Roadmap"],
            "active": "Projects",
            "glyphs": ["▦", "✓", "✉", "◇"],
            "decor": kanban_board(),
            "elements": [
                {"id": "search", "label": "Search board", "role": "input", "rect": [676, 50, 340, 40]},
                {"id": "new_task", "label": "New task", "role": "button", "variant": "primary", "icon": "+", "rect": [1136, 50, 150, 40]},
                {"id": "filter", "label": "Filter", "role": "button", "icon": "⌄", "rect": [1296, 50, 90, 40]},
                {"id": "settings", "label": "Board settings", "role": "icon", "icon": "⚙", "rect": [1296, 110, 40, 40]},
                {"id": "assignee", "label": "Assignee", "role": "icon", "icon": "M", "rect": [1216, 180, 40, 40]},
                {"id": "board", "label": "Board", "role": "button", "transparent": True, "rect": [266, 140, 1120, 680]},
            ],
        },
    ]
    return screens


def screenshot(html_path: Path, png_path: Path) -> None:
    command = [
        str(CHROME),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--window-size=1440,900",
        "--virtual-time-budget=2000",
        f"--screenshot={png_path}",
        html_path.as_uri(),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=120)


def main() -> None:
    SCREENS.mkdir(parents=True, exist_ok=True)
    CASES.mkdir(parents=True, exist_ok=True)
    manifest = []
    for screen in build_screens():
        html_path = SCREENS / f"{screen['id']}.html"
        png_path = CASES / f"{screen['id']}.png"
        html_path.write_text(screen_html(screen), encoding="utf-8")
        screenshot(html_path, png_path)
        elements = {item["id"]: item for item in screen["elements"]}
        manifest.append(
            {
                "id": screen["id"],
                "kind": "synthetic",
                "image": f"data/cases/synthetic/{screen['id']}.png",
                "width": 1440,
                "height": 900,
                "title": screen["title"],
                "elements": [
                    {
                        "id": item["id"],
                        "name": item["label"],
                        "role": item["role"],
                        "bbox": [
                            item["rect"][0] + 24,
                            item["rect"][1] + 64,
                            item["rect"][2],
                            item["rect"][3],
                        ],
                    }
                    for item in screen["elements"]
                ],
            }
        )
        print(f"rendered {screen['id']} -> {png_path.name}")
    (ROOT / "data" / "synthetic_screens.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
