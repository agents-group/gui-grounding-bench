from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


BASE_URL = os.environ.get("MAGPIE_BASE_URL", "http://127.0.0.1:3425/v1").rstrip("/")
TOKEN = os.environ.get("MAGPIE_TOKEN", "magpie")
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
)


class ModelError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, body: str | None = None):
        super().__init__(message)
        self.status = status
        self.body = body


def _providers_path() -> Path:
    root = os.environ.get("MAGPIE_CONFIG_DIR")
    if root:
        return Path(root) / "providers.json"
    return Path.home() / ".config" / "magpie" / "providers.json"


def provider_gateway(provider_id: str) -> tuple[str, str]:
    """Read a provider's base URL and key from magpie's local config.

    Some CM models (for example gemini-3.8-flash) are present in the CM
    catalog but are not ticked in magpie's provider model list.  The CM
    provider still exposes them on its own upstream, so a model entry can
    opt into that upstream with ``"gateway": "cm-upstream"``.
    """

    override_base = os.environ.get("MAGPIE_PROVIDER_BASE_URL", "").strip()
    override_token = os.environ.get("MAGPIE_PROVIDER_TOKEN", "").strip()
    if override_base and override_token:
        return override_base.rstrip("/"), override_token

    path = _providers_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ModelError(f"cannot read magpie providers.json at {path}: {error}") from error
    except json.JSONDecodeError as error:
        raise ModelError(f"invalid magpie providers.json at {path}: {error}") from error

    for provider in payload.get("providers", []):
        if provider.get("id") != provider_id:
            continue
        base = (provider.get("chat") or provider.get("responses") or "").strip()
        key = str(provider.get("key") or "").strip()
        if base and key:
            return base.rstrip("/"), key
        break
    raise ModelError(f"provider {provider_id} has no base URL or key in {path}")


def model_gateway(model: dict) -> tuple[str, str]:
    if model.get("gateway") == "cm-upstream":
        return provider_gateway(str(model.get("provider") or "cm"))
    return BASE_URL, TOKEN


def image_data_url(path: Path) -> str:
    suffix = path.suffix.lower().lstrip(".") or "png"
    mime = "image/jpeg" if suffix in {"jpg", "jpeg"} else "image/png"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def extract_message(payload: dict) -> dict:
    choices = payload.get("choices") or []
    if not choices:
        raise ModelError(f"no choices in response: {str(payload)[:400]}")
    choice = choices[0]
    message = choice.get("message") or {}
    content = message.get("content")
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                parts.append(part.get("text", ""))
            else:
                parts.append(str(part))
        content = "".join(parts)
    reasoning = message.get("reasoning_content") or message.get("reasoning") or ""
    return {
        "content": content or "",
        "reasoning": reasoning if isinstance(reasoning, str) else json.dumps(reasoning, ensure_ascii=False),
        "finish_reason": choice.get("finish_reason"),
        "usage": payload.get("usage") or {},
    }


def call_model(
    model_id: str,
    prompt: str,
    image_path: Path,
    *,
    base_url: str | None = None,
    token: str | None = None,
    reasoning_effort: str | None = "low",
    max_tokens: int = 4096,
    timeout: int = 300,
    retries: int = 3,
) -> dict:
    payload: dict = {
        "model": model_id,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a precise GUI grounding and computer-use agent. "
                    "You always answer with one valid JSON object and no markdown."
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": image_data_url(image_path)},
                    },
                ],
            },
        ],
        "stream": False,
        "max_tokens": max_tokens,
    }
    if reasoning_effort:
        payload["reasoning"] = {"effort": reasoning_effort}

    headers = {
        "Authorization": f"Bearer {token or TOKEN}",
        "Content-Type": "application/json",
        "User-Agent": UA,
        "x-openai-actor-authorization": "magpie",
    }
    url = f"{(base_url or BASE_URL).rstrip('/')}/chat/completions"
    last_error: Exception | None = None
    for attempt in range(retries):
        started = time.perf_counter()
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = json.load(response)
            parsed = extract_message(raw)
            parsed["latency_ms"] = round((time.perf_counter() - started) * 1000)
            return parsed
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            last_error = ModelError(f"HTTP {error.code}: {body[:500]}", error.code, body)
            transient_body = any(
                token in body.lower()
                for token in (
                    "all connection attempts failed",
                    "supplier response failed",
                    "temporarily unavailable",
                    "timed out",
                    "timeout",
                )
            )
            if error.code not in {408, 409, 425, 429, 500, 502, 503, 504} and not (
                error.code == 400 and transient_body
            ):
                raise last_error from error
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            last_error = ModelError(f"{type(error).__name__}: {error}")
        if attempt < retries - 1:
            time.sleep(2.5 * (attempt + 1) ** 2)
    raise last_error or ModelError("unknown model error")
