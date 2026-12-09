import base64
import io
import json
import sys
import urllib.request

from PIL import Image, ImageDraw


GATEWAY = "http://127.0.0.1:3425/v1/chat/completions"
TOKEN = "magpie"


def make_image() -> bytes:
    image = Image.new("RGB", (800, 500), "#f4f5f7")
    draw = ImageDraw.Draw(image)
    draw.rectangle((40, 30, 760, 470), fill="#ffffff", outline="#d0d5dd")
    draw.text((80, 80), "Account settings", fill="#101828")
    draw.rectangle((80, 150, 420, 200), fill="#ffffff", outline="#98a2b3")
    draw.text((96, 166), "Display name", fill="#475467")
    draw.rectangle((560, 400, 720, 450), fill="#d92d20")
    draw.text((610, 416), "Submit", fill="#ffffff")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def call(model: str, protocol: str = "chat", actor_header: bool = True) -> dict:
    image_b64 = base64.b64encode(make_image()).decode()
    prompt = (
        "You are evaluating a computer-use agent. The screenshot is 800x500 pixels. "
        "Locate the red Submit button and the Display name input. "
        "Return JSON only, no markdown: "
        '{"elements":[{"name":"Submit","bbox":[x,y,w,h]},'
        '{"name":"Display name","bbox":[x,y,w,h]}],'
        '"action":{"type":"click","x":0,"y":0,"reason":"..."}}'
    )
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_b64}"},
                    },
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": 4000,
        "reasoning": {"effort": "low"},
    }
    url = GATEWAY if protocol == "chat" else GATEWAY.replace("/chat/completions", "/responses")
    if protocol == "responses":
        payload = {
            "model": model,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": payload["messages"][0]["content"][0]["text"]},
                        {
                            "type": "input_image",
                            "image_url": payload["messages"][0]["content"][1]["image_url"]["url"],
                        },
                    ],
                }
            ],
            "max_output_tokens": 4000,
        }
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
        ),
    }
    if actor_header:
        headers["x-openai-actor-authorization"] = "magpie"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {error.code}: {body}") from error


def main() -> None:
    model = sys.argv[1] if len(sys.argv) > 1 else "dp/agy-cli/gemini-3.8-flash"
    protocol = sys.argv[2] if len(sys.argv) > 2 else "chat"
    result = call(model, protocol=protocol)
    if protocol == "responses":
        print(json.dumps(result, ensure_ascii=False)[:4000])
        return
    message = result["choices"][0]["message"]
    print("MODEL:", model)
    print("CONTENT:")
    print(message.get("content"))
    if message.get("reasoning_content"):
        print("REASONING:", message["reasoning_content"][:500])
    print("USAGE:", result.get("usage"))


if __name__ == "__main__":
    main()
