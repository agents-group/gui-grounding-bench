from __future__ import annotations


SCHEMA = """{
  "elements": [
    {"name": "exact element name from the request", "role": "button|textbox|icon|tab|toggle|link|other", "bbox": [x, y, width, height]}
  ],
  "action": {
    "type": "click|type|scroll|press_key|none",
    "x": 0,
    "y": 0,
    "text": "",
    "key": "",
    "direction": "up|down|left|right",
    "reason": "short reason"
  }
}"""


def build_prompt(case: dict) -> str:
    width = case["width"]
    height = case["height"]
    action = case["action"]
    lines = [
        f"The screenshot is {width} x {height} pixels.",
        "Coordinates are pixels with origin at the top-left corner.",
        "A bounding box is [x, y, width, height], where x/y is the top-left corner.",
        "A click point is [x, y] at the center of the target.",
        "",
    ]
    if case["task"] == "annotate":
        lines.append("TASK 1 — Mark every requested key element.")
        lines.append("Requested key elements:")
        for index, target in enumerate(case["targets"], start=1):
            description = target.get("description") or target["name"]
            lines.append(f'{index}. name="{target["name"]}" — {description}')
        lines.append(
            "Return exactly one object in elements for each requested key element. "
            "Keep the name exactly as given."
        )
    else:
        lines.append("TASK 1 — Locate the requested UI element.")
        target = case["targets"][0]
        lines.append(f'Target: name="{target["name"]}" — {target.get("description", target["name"])}')
        lines.append("Return exactly one object in elements.")

    lines.extend(["", "TASK 2 — Return the single next computer-use action."])
    lines.append(f"Instruction: {action['instruction']}")
    if action["type"] == "type":
        lines.append(
            "This action types text. Use type=\"type\", put the text in \"text\", "
            "and put the input field center in x/y."
        )
    elif action["type"] == "scroll":
        lines.append(
            "This action scrolls. Use type=\"scroll\", set \"direction\", "
            "and put the scrollable area center in x/y."
        )
    elif action["type"] == "press_key":
        lines.append(
            "This action presses a key. Use type=\"press_key\" and set \"key\". "
            "x/y may be the focused editor center."
        )
    else:
        lines.append(
            "This action clicks. Use type=\"click\" and put the click point in x/y."
        )

    lines.extend(
        [
            "",
            "Return JSON only. Do not use markdown fences. Schema:",
            SCHEMA,
            "",
            "If an element is not visible, still return your best guess. Never omit the elements array.",
        ]
    )
    return "\n".join(lines)
