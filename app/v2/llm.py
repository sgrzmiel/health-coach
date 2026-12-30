"""LLM providers for the coach chat: Anthropic, DeepSeek, Ollama.

`auto` means Anthropic when a key is set, otherwise Ollama. DeepSeek is used only when
explicitly selected, because it sends health data to a third party.
Every provider returns the same structured object (ChatOutput).
"""

from __future__ import annotations

import json
from typing import Literal, Optional

import httpx
from pydantic import BaseModel, ValidationError

from .. import db, profiles
from .i18n import tr

PROVIDERS = ("auto", "anthropic", "deepseek", "ollama")
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-6"
DEFAULT_DEEPSEEK_MODEL = "deepseek-flash"
DEFAULT_OLLAMA_MODEL = "qwen2.5:14b"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
MAX_TOKENS = 16000
# Models that accept server-side refusal fallbacks.
_FALLBACK_MODELS = ("claude-sonnet-5-5", "claude-sonnet-5-6", "claude-opus-5", "claude-fable-5-1", "claude-fable-5-2")


class LLMError(Exception):
    def __init__(self, detail: str, status: int = 502):
        super().__init__(detail)
        self.detail = detail
        self.status = status


class MealOp(BaseModel):
    op: Literal["add", "update", "delete", "check"]
    meal_id: Optional[int] = None
    date: Optional[str] = None
    time: Optional[str] = None
    name: Optional[str] = None
    kcal: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    confidence: Optional[Literal["low", "medium", "high"]] = None


class MemoryOp(BaseModel):
    id: Optional[int] = None
    category: str
    text: str


class ChatOutput(BaseModel):
    intent: Literal["log", "question", "correction", "other"] = "other"
    reply: str
    meals: list[MealOp] = []
    memory: list[MemoryOp] = []


def _obj(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _nullable(kind: str) -> dict:
    return {"anyOf": [{"type": kind}, {"type": "null"}]}


OUTPUT_SCHEMA = _obj({
    "intent": {"type": "string", "enum": ["log", "question", "correction", "other"]},
    "reply": {"type": "string"},
    "meals": {"type": "array", "items": _obj({
        "op": {"type": "string", "enum": ["add", "update", "delete", "check"]},
        "meal_id": _nullable("integer"),
        "date": _nullable("string"),
        "time": _nullable("string"),
        "name": _nullable("string"),
        "kcal": _nullable("number"),
        "protein_g": _nullable("number"),
        "carbs_g": _nullable("number"),
        "fat_g": _nullable("number"),
        "confidence": {"anyOf": [{"type": "string", "enum": ["low", "medium", "high"]}, {"type": "null"}]},
    })},
    "memory": {"type": "array", "items": _obj({
        "id": _nullable("integer"),
        "category": {"type": "string"},
        "text": {"type": "string"},
    })},
})


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def _env(key: str) -> str:
    return profiles.key(key)  # never the owner's keys for another profile


def configured_provider() -> str:
    value = db.get_config("llm_provider") or "auto"
    return value if value in PROVIDERS else "auto"


def resolve_provider() -> str:
    provider = configured_provider()
    if provider != "auto":
        return provider
    return "anthropic" if _env("ANTHROPIC_API_KEY") else "ollama"


def model_for(provider: str) -> str:
    if provider == "anthropic":
        return db.get_config("claude_model") or DEFAULT_ANTHROPIC_MODEL
    if provider == "deepseek":
        return db.get_config("deepseek_model") or DEFAULT_DEEPSEEK_MODEL
    return db.get_config("ollama_model") or DEFAULT_OLLAMA_MODEL


def _ollama_base() -> str:
    return (_env("OLLAMA_BASE_URL") or db.get_config("ollama_base_url") or "http://localhost:11434").rstrip("/")


def ollama_available() -> bool:
    try:
        return httpx.get(f"{_ollama_base()}/api/tags", timeout=1.0).status_code == 200
    except httpx.HTTPError:
        return False


def settings_view() -> dict:
    return {"llm": {
        "provider": configured_provider(),
        "anthropic_model": model_for("anthropic"),
        "deepseek_model": model_for("deepseek"),
        "ollama_model": model_for("ollama"),
        "available": {
            "anthropic": bool(_env("ANTHROPIC_API_KEY")),
            "deepseek": bool(_env("DEEPSEEK_API_KEY")),
            "ollama": ollama_available(),
        },
    }}


# ---------------------------------------------------------------------------
# Calls
# ---------------------------------------------------------------------------


def complete(system_stable: str, system_dynamic: str, history: list[dict], text: str,
             image: Optional[dict] = None) -> tuple[ChatOutput, str, str]:
    """Return (output, model, notice). `history` is [{role, content}] starting with a user turn."""
    provider = resolve_provider()
    notice = ""
    if image and provider != "anthropic":
        if provider == "deepseek" and _env("ANTHROPIC_API_KEY"):
            provider = "anthropic"
            notice = tr("Zdjęcie obsłużył Claude (DeepSeek nie dostaje tu obrazów).", "Claude handled the photo (DeepSeek gets no images here).")
        else:
            raise LLMError(tr("Ten model nie czyta zdjęć. Dodaj klucz Anthropic albo opisz posiłek tekstem.", "This model cannot read photos. Add an Anthropic key or describe the meal in text."), 400)
    model = model_for(provider)
    if provider == "anthropic":
        raw = _anthropic(model, system_stable, system_dynamic, history, text, image)
    else:
        system = (f"{system_stable}\n\n{system_dynamic}\n\n"
                  "Odpowiedz wyłącznie poprawnym obiektem JSON zgodnym z tym schematem:\n"
                  + json.dumps(OUTPUT_SCHEMA, ensure_ascii=False))
        messages = [{"role": "system", "content": system}, *history, {"role": "user", "content": text}]
        raw = _deepseek(model, messages) if provider == "deepseek" else _ollama(model, messages)
    return _parse(raw), model, notice


def _parse(raw: str) -> ChatOutput:
    stripped = (raw or "").strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        return ChatOutput.model_validate_json(stripped)
    except ValidationError:
        raise LLMError(tr("Model zwrócił niepoprawną odpowiedź. Spróbuj ponownie.", "The model returned an invalid response. Try again."))


def _anthropic(model: str, system_stable: str, system_dynamic: str, history: list[dict], text: str,
               image: Optional[dict]) -> str:
    if not _env("ANTHROPIC_API_KEY"):
        raise LLMError(tr("Brak klucza Anthropic (ANTHROPIC_API_KEY).", "Anthropic key missing (ANTHROPIC_API_KEY)."), 503)
    import anthropic

    content: list[dict] = []
    if image:
        content.append({"type": "image", "source": {
            "type": "base64", "media_type": image["media_type"], "data": image["data_base64"]}})
    content.append({"type": "text", "text": text})
    output_config: dict = {"format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}}
    if "haiku" not in model:
        output_config["effort"] = "medium"
    kwargs = dict(
        model=model,
        max_tokens=MAX_TOKENS,
        system=[  # the API rejects an empty text block
            {"type": "text", "text": system_stable, "cache_control": {"type": "ephemeral"}},
            *([{"type": "text", "text": system_dynamic}] if system_dynamic else []),
        ],
        messages=[*history, {"role": "user", "content": content}],
        output_config=output_config,
    )
    client = anthropic.Anthropic(api_key=_env("ANTHROPIC_API_KEY"), timeout=120.0)
    try:
        if model.startswith(_FALLBACK_MODELS):
            response = client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            response = client.messages.create(**kwargs)
    except anthropic.AuthenticationError:
        raise LLMError(tr("Klucz Anthropic został odrzucony.", "The Anthropic key was rejected."), 503)
    except anthropic.RateLimitError:
        raise LLMError(tr("Limit zapytań Anthropic. Spróbuj za chwilę.", "Anthropic rate limit. Try again in a moment."))
    except anthropic.APIStatusError as exc:
        raise LLMError(tr(f"Błąd Anthropic (HTTP {exc.status_code}).", f"Anthropic error (HTTP {exc.status_code})."))
    except anthropic.APIConnectionError:
        raise LLMError(tr("Brak połączenia z Anthropic.", "No connection to Anthropic."))
    if response.stop_reason != "end_turn":
        raise LLMError(tr(f"Model nie dokończył odpowiedzi ({response.stop_reason}).", f"The model did not finish its response ({response.stop_reason})."))
    texts = [b.text for b in response.content if b.type == "text"]
    if not texts:
        raise LLMError(tr("Model zwrócił pustą odpowiedź.", "The model returned an empty response."))
    return texts[-1]


def _deepseek(model: str, messages: list[dict]) -> str:
    key = _env("DEEPSEEK_API_KEY")
    if not key:
        raise LLMError(tr("Brak klucza DeepSeek (DEEPSEEK_API_KEY).", "DeepSeek key missing (DEEPSEEK_API_KEY)."), 503)
    try:
        r = httpx.post(DEEPSEEK_URL, headers={"Authorization": f"Bearer {key}"}, timeout=120.0, json={
            "model": model,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "thinking": {"type": "disabled"},
            "max_tokens": 4096,
        })
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except httpx.HTTPStatusError as exc:
        raise LLMError(tr(f"Błąd DeepSeek (HTTP {exc.response.status_code}).", f"DeepSeek error (HTTP {exc.response.status_code})."))
    except httpx.HTTPError:
        raise LLMError(tr("Brak połączenia z DeepSeek.", "No connection to DeepSeek."))
    except (KeyError, IndexError, ValueError):
        raise LLMError(tr("DeepSeek zwrócił niepoprawną odpowiedź.", "DeepSeek returned an invalid response."))


def _ollama(model: str, messages: list[dict]) -> str:
    base = _ollama_base()
    try:
        r = httpx.post(f"{base}/api/chat", timeout=300.0, json={
            "model": model,
            "messages": messages,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.3, "num_ctx": 16384, "num_predict": 4096},
        })
        r.raise_for_status()
        return (r.json().get("message") or {}).get("content", "")
    except httpx.TimeoutException:
        raise LLMError(tr(f"Ollama nie odpowiedziała na czas (model {model}).", f"Ollama timed out (model {model})."))
    except httpx.HTTPStatusError as exc:
        raise LLMError(tr(f"Błąd Ollama (HTTP {exc.response.status_code}).", f"Ollama error (HTTP {exc.response.status_code})."))
    except httpx.HTTPError:
        raise LLMError(tr(f"Ollama nie odpowiada pod {base}. Uruchom: ollama serve.", f"Ollama is not responding at {base}. Run: ollama serve."), 503)
    except ValueError:
        raise LLMError(tr("Ollama zwróciła niepoprawną odpowiedź.", "Ollama returned an invalid response."))
