"""Small Groq client: JSON answers that match a schema, retries, and token counting."""
import asyncio
import json
import os
from contextvars import ContextVar

import aiohttp
from pydantic import BaseModel, ValidationError

from . import config  # noqa: F401  loads .env

URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "qwen/qwen3.8-27b")
MAX_WAIT = 65  # Groq's per-minute limits clear within a minute

usage: ContextVar[dict | None] = ContextVar("usage", default=None)


class LLMError(Exception):
    """Message is safe to show to the user."""


class DailyLimitError(LLMError):
    pass


def strict_schema(model: type[BaseModel]) -> dict:
    """Groq's strict mode needs every field required and no extra fields."""
    def fix(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}))
            node.pop("default", None)
            for value in node.values():
                fix(value)
        elif isinstance(node, list):
            for value in node:
                fix(value)
        return node
    return fix(model.model_json_schema())


async def _post(body: dict) -> dict:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise LLMError("No Groq API key found. Add GROQ_API_KEY to the .env file and restart the backend.")
    timeout = aiohttp.ClientTimeout(total=90)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for attempt in range(4):
            try:
                async with session.post(URL, json=body, headers={"Authorization": f"Bearer {key}"}) as r:
                    data = await r.json(content_type=None)
                    if r.status == 200:
                        return data
                    message = (data.get("error") or {}).get("message", "") if isinstance(data, dict) else ""
                    if r.status == 401:
                        raise LLMError("Groq rejected the API key. Create a new one and update the .env file.")
                    if r.status == 429:
                        wait = float(r.headers.get("retry-after") or 10)
                        if wait > MAX_WAIT or "per day" in message:
                            raise DailyLimitError("Groq's free daily limit is used up. Try again later.")
                        await asyncio.sleep(wait + 0.5)
                        continue
                    if r.status < 500 and not any(w in message.lower() for w in ("json", "failed_generation")):
                        print(f"Groq HTTP {r.status}: {message}")
                        raise LLMError("The AI model could not process this request.")
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                print(f"Groq connection problem: {type(e).__name__}")
            await asyncio.sleep(1 + attempt)
    raise LLMError("The AI model is not responding. Please try again.")


async def ask(system: str, user: str, schema: type[BaseModel], *, model: str = MODEL,
              effort: str = "low", max_tokens: int = 3000):
    strict = model.startswith("openai/gpt-oss")
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "max_completion_tokens": max_tokens,
    }
    if strict:
        body["reasoning_effort"] = effort
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": schema.__name__, "strict": True, "schema": strict_schema(schema)}}
    else:
        body["messages"][0]["content"] += "\nReply with JSON matching this schema:\n" + json.dumps(strict_schema(schema))
        body["response_format"] = {"type": "json_object"}

    for _ in range(2):
        data = await _post(body)
        counter = usage.get()
        if counter is not None:
            counter["calls"] += 1
            counter["tokens"] += (data.get("usage") or {}).get("total_tokens", 0)
        try:
            return schema.model_validate_json(data["choices"][0]["message"]["content"] or "")
        except (ValidationError, KeyError, IndexError):
            continue
    raise LLMError("The AI model returned an answer that could not be read. Please try again.")
