"""Thin wrapper around the local Ollama server: timeout + bounded concurrency."""

import threading

from app.core.config import LLM_CONCURRENCY, LLM_MODEL, LLM_NUM_CTX, LLM_TIMEOUT, OLLAMA_HOST


class LLMError(RuntimeError):
    """The model is unreachable, too slow, or returned something unusable."""


try:
    import ollama
    _client = ollama.Client(host=OLLAMA_HOST, timeout=LLM_TIMEOUT)
except ImportError:
    ollama = None
    _client = None


_slots = threading.BoundedSemaphore(LLM_CONCURRENCY)


def generate(
    prompt: str,
    system: str | None = None,
    schema: dict | None = None,
    temperature: float = 0.0,
    num_ctx: int = 4096,
    num_predict: int = 600,
) -> str:
    kwargs = {"format": schema} if schema else {}
    if system:
        kwargs["system"] = system
    options = {"temperature": temperature, "num_ctx": max(num_ctx, LLM_NUM_CTX)}
    if num_predict:
        options["num_predict"] = num_predict

    with _slots:
        try:
            response = _client.generate(
                model=LLM_MODEL,
                prompt=prompt,
                options=options,
                keep_alive="30m",
                **kwargs,
            )
        except Exception as exc:  # connection refused, timeout, model missing...
            raise LLMError(f"Ollama injoignable sur {OLLAMA_HOST} avec le modèle {LLM_MODEL}: {exc}") from exc

    return response["response"].strip()



def chat(
    messages: list[dict],
    system: str | None = None,
    temperature: float = 0.0,
    num_ctx: int = 4096,
    num_predict: int = 600,
) -> str:
    """Chat completion with the conversation history as real chat messages."""
    conversation = list(messages)
    if system:
        conversation = [{"role": "system", "content": system}, *conversation]

    options = {"temperature": temperature, "num_ctx": max(num_ctx, LLM_NUM_CTX)}
    if num_predict:
        options["num_predict"] = num_predict

    with _slots:
        try:
            response = _client.chat(
                model=LLM_MODEL,
                messages=conversation,
                options=options,
                keep_alive="30m",
            )
        except Exception as exc:
            raise LLMError(f"Ollama injoignable sur {OLLAMA_HOST} avec le modèle {LLM_MODEL}: {exc}") from exc

    return (response["message"]["content"] or "").strip()


def generate_stream(
    prompt: str,
    system: str | None = None,
    temperature: float = 0.0,
    num_ctx: int = 3072,
    num_predict: int = 320,
):
    """Stream tokens from Ollama generate endpoint."""
    kwargs = {"system": system} if system else {}
    options = {"temperature": temperature, "num_ctx": max(num_ctx, LLM_NUM_CTX)}
    if num_predict:
        options["num_predict"] = num_predict

    with _slots:
        try:
            stream = _client.generate(
                model=LLM_MODEL,
                prompt=prompt,
                options=options,
                keep_alive="30m",
                stream=True,
                **kwargs,
            )
            for chunk in stream:
                piece = chunk.get("response") or ""
                if piece:
                    yield piece
        except Exception as exc:
            raise LLMError(f"Ollama injoignable sur {OLLAMA_HOST} avec le modèle {LLM_MODEL}: {exc}") from exc


def chat_stream(
    messages: list[dict],
    system: str | None = None,
    temperature: float = 0.0,
    num_ctx: int = 3072,
    num_predict: int = 320,
):
    """Stream tokens from Ollama chat endpoint with conversation history."""
    conversation = list(messages)
    if system:
        conversation = [{"role": "system", "content": system}, *conversation]

    options = {"temperature": temperature, "num_ctx": max(num_ctx, LLM_NUM_CTX)}
    if num_predict:
        options["num_predict"] = num_predict

    with _slots:
        try:
            stream = _client.chat(
                model=LLM_MODEL,
                messages=conversation,
                options=options,
                keep_alive="30m",
                stream=True,
            )
            for chunk in stream:
                piece = (chunk.get("message") or {}).get("content") or ""
                if piece:
                    yield piece
        except Exception as exc:
            raise LLMError(f"Ollama injoignable sur {OLLAMA_HOST} avec le modèle {LLM_MODEL}: {exc}") from exc


def status() -> dict:
    """Best-effort check used by /health, with a short timeout."""
    probe = ollama.Client(host=OLLAMA_HOST, timeout=3)
    try:
        models = [m["model"] for m in probe.list()["models"]]
    except Exception as exc:
        return {"ollama": False, "error": str(exc), "model_ok": False, "embed_model_ok": False}

    from app.core.config import EMBED_MODEL

    def known(name: str) -> bool:
        # Ollama accepts "mistral" for "mistral:latest".
        tag = name if ":" in name else f"{name}:latest"
        return tag in models

    return {
        "ollama": True,
        "model_ok": known(LLM_MODEL),
        "embed_model_ok": known(EMBED_MODEL),
        "models": models,
    }
