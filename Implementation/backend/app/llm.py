from __future__ import annotations

import json
import re
from json import JSONDecodeError
from typing import Any

import requests

from .config import LLM_API_KEY, LLM_API_URL, LLM_ENABLE_THINKING, LLM_MAX_TOKENS, LLM_MODEL, LLM_TIMEOUT_SECONDS

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def strip_code_fences(text: str) -> str:
    t = text.strip()
    t = re.sub(r"(?is)<think>.*?</think>", "", t).strip()
    t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*```$", "", t)
    return t.strip()


def parse_json_first(text: str) -> Any:
    """Parse the first JSON value from an LLM response."""
    t = _CTRL.sub("", strip_code_fences(text))
    match = re.search(r"[\{\[]", t)
    if not match:
        raise ValueError("No JSON object or array start found.")
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(t[match.start() :])
    return obj


def chat_completion(messages: list[dict[str, str]], *, enable_thinking: bool | None = None) -> str:
    if not LLM_API_URL or not LLM_MODEL:
        raise RuntimeError(
            "LLM service is not configured. Set DCAI_LLM_API_URL and DCAI_LLM_MODEL before starting AI planning."
        )
    payload = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": LLM_MAX_TOKENS,
        "response_format": {"type": "text"},
    }
    if enable_thinking is not None:
        payload["chat_template_kwargs"] = {"enable_thinking": bool(enable_thinking)}
    elif not LLM_ENABLE_THINKING:
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    try:
        headers = {"Authorization": f"Bearer {LLM_API_KEY}"} if LLM_API_KEY else None
        response = requests.post(LLM_API_URL, json=payload, headers=headers, timeout=LLM_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        raise RuntimeError(f"LLM service is unavailable: {exc}") from exc

    try:
        data = response.json()
    except JSONDecodeError as exc:
        raise RuntimeError(f"LLM service returned non-JSON response: {response.text[:500]}") from exc

    if "choices" not in data:
        message = data.get("error", {}).get("message") or str(data)[:500]
        raise RuntimeError(f"LLM service returned an error: {message}")
    return data["choices"][0]["message"]["content"]


def _repair_prompt(bad_output: str, err: Exception) -> str:
    return (
        "Your previous answer was not valid JSON and could not be parsed.\n"
        f"Parser error: {type(err).__name__}: {err}\n"
        "Return only corrected strict JSON. Do not use Markdown fences, comments, single quotes, "
        "trailing commas, NaN, or Infinity. JSON must start immediately with { or [ and contain no explanation.\n\n"
        "Previous output:\n"
        f"{bad_output}"
    )


def llm_json_with_auto_repair(prompt: str, max_rounds: int = 3, *, enable_thinking: bool | None = None) -> Any:
    messages = [
        {
            "role": "system",
            "content": "You output strict JSON only. Do not output explanations or Markdown code fences.",
        },
        {"role": "user", "content": prompt},
    ]
    last_raw = ""
    for _ in range(max_rounds):
        raw = chat_completion(messages, enable_thinking=enable_thinking)
        last_raw = raw
        try:
            return parse_json_first(raw)
        except Exception as exc:
            messages.append({"role": "user", "content": _repair_prompt(raw, exc)})
    raise ValueError("The LLM did not return valid JSON after repair attempts.\n" + last_raw)
