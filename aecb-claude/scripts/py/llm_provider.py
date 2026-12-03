#!/usr/bin/env python3
"""
Adaptador dual de inferencia LLM (llm_provider.py).

Contrato ``LLMProvider`` con dos drivers en stdlib pura:

- ``ollama`` (por defecto, retrocompatible): ``/api/tags``, ``/api/chat``
  (``think=False``, ``options.num_ctx``) y ``/api/pull``.
- ``openai_compat``: ``GET <url>/models`` y ``POST <url>/chat/completions``. La
  ``url`` ya incluye ``/v1`` (Ollama ``/v1``, vLLM, llama.cpp, LM Studio,
  LiteLLM o un AI Gateway).

``chat`` devuelve siempre la forma de Ollama (``message.content``,
``eval_count``, ``eval_duration`` en ns, ``prompt_eval_count``), así el resto de
local_model.py y la telemetría no distinguen el driver.

Seguridad (RF-02): el token se lee solo del entorno, por el *nombre* de la
variable (``api_key_env``), y viaja como ``Authorization: Bearer``; nunca se
guarda, ni entra en ``repr`` ni en mensajes de error. ``ca_bundle`` es la ruta
opcional a la CA raíz (corporativa o del Home-Lab). Ambas claves, como
``url``, solo se aceptan de la capa de entorno (``aecb_config.ENV_ONLY_KEYS``).

Se espeja en aecb-claude/scripts/py/ mediante sync_harness.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
import ssl
import time
from typing import Any, Dict, List, Mapping, Optional
import urllib.error
import urllib.parse
import urllib.request

ENCODING = "utf-8"
KIND_OLLAMA = "ollama"
KIND_OPENAI = "openai_compat"
KINDS = (KIND_OLLAMA, KIND_OPENAI)
DEFAULT_NUM_CTX = 8192

K_CONTENT = "content"
K_MESSAGE = "message"
K_MODEL = "model"
K_MESSAGES = "messages"
K_STREAM = "stream"

_ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ProviderError(RuntimeError):
    """Error controlado del proveedor: quien llama lo convierte en resultado estructurado."""


@dataclass(frozen=True)
class ProviderConfig:
    """Lo que necesita un driver. ``environ`` no sale en ``repr`` para no filtrar el token."""

    url: str
    kind: str = KIND_OLLAMA
    api_key_env: str = ""
    ca_bundle: str = ""
    num_ctx: int = DEFAULT_NUM_CTX
    environ: Optional[Mapping[str, str]] = field(default=None, repr=False, compare=False)


# --------------------------------------------------------------------------- transporte


def url_problem(url: str) -> str:
    """Motivo por el que ``url`` no vale como endpoint (vacío si vale): solo http/https y sin credenciales."""
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        return f"URL no válida para el proveedor LLM (solo http/https con host): {url}"
    if parsed.username or parsed.password:
        return "La URL del proveedor LLM no puede llevar credenciales (usuario:clave@); usa api_key_env."
    return ""


def auth_headers(api_key_env: str, environ: Mapping[str, str]) -> Dict[str, str]:
    """Cabecera Bearer leída de la variable ``api_key_env``. Sin nombre, sin cabecera."""
    name = (api_key_env or "").strip()
    if not name:
        return {}
    if not _ENV_NAME_RE.match(name):
        raise ProviderError("api_key_env debe ser el nombre de una variable de entorno, no el token.")
    token = (environ.get(name) or "").strip()
    if not token:
        raise ProviderError(f"Falta la variable de entorno {name} (api_key_env) con el token del proveedor LLM.")
    return {"Authorization": f"Bearer {token}"}


def ssl_context(ca_bundle: str) -> Optional[ssl.SSLContext]:
    """Contexto TLS con la CA indicada; ``None`` usa las CA del sistema."""
    path = (ca_bundle or "").strip()
    if not path:
        return None
    try:
        return ssl.create_default_context(cafile=path)
    except (OSError, ssl.SSLError, ValueError) as exc:
        raise ProviderError(f"No se puede cargar ca_bundle {path}: {type(exc).__name__}") from exc


def http_json(
    url: str,
    payload: Optional[Mapping[str, Any]],
    timeout: float,
    headers: Optional[Mapping[str, str]] = None,
    context: Optional[ssl.SSLContext] = None,
) -> Dict[str, Any]:
    """GET (sin ``payload``) o POST JSON. Los errores no incluyen cabeceras ni cuerpo."""
    problem = url_problem(url)
    if problem:
        raise ProviderError(problem)
    data = json.dumps(payload).encode(ENCODING) if payload is not None else None
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:  # noqa: S310 - URL validada
            return json.loads(response.read().decode(ENCODING))
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"El proveedor LLM en {url} respondió HTTP {exc.code}.") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ProviderError(f"El proveedor LLM no responde en {url}: {exc}") from exc


def tokens_per_second(data: Mapping[str, Any]) -> float:
    count = data.get("eval_count") or 0
    duration_ns = data.get("eval_duration") or 0
    return round(count / (duration_ns / 1e9), 1) if count and duration_ns else 0.0


# --------------------------------------------------------------------------- contrato y drivers


class LLMProvider:
    """Contrato común: ``list_models``, ``chat`` y, si el motor lo admite, ``pull``."""

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.base = config.url.rstrip("/")

    def _request(self, path: str, payload: Optional[Mapping[str, Any]], timeout: float) -> Dict[str, Any]:
        headers = auth_headers(self.config.api_key_env, self.config.environ or {})
        return http_json(f"{self.base}{path}", payload, timeout, headers, ssl_context(self.config.ca_bundle))

    def list_models(self, timeout: float) -> List[str]:
        raise NotImplementedError

    def chat(self, model: str, system: str, user: str, json_format: bool, timeout: float) -> Dict[str, Any]:
        raise NotImplementedError

    def pull(self, model: str, timeout: float) -> None:
        raise ProviderError(f"El proveedor {self.config.kind} no admite pull: descarga {model} en el motor.")


def _messages(system: str, user: str) -> List[Dict[str, str]]:
    return [{"role": "system", K_CONTENT: system}, {"role": "user", K_CONTENT: user}]


class OllamaProvider(LLMProvider):
    """API nativa de Ollama (comportamiento previo de local_model.py)."""

    def list_models(self, timeout: float) -> List[str]:
        data = self._request("/api/tags", None, timeout)
        return sorted(str(m.get("name", "")) for m in data.get("models", []) if m.get("name"))

    def chat(self, model: str, system: str, user: str, json_format: bool, timeout: float) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            K_MODEL: model,
            K_MESSAGES: _messages(system, user),
            K_STREAM: False,
            "think": False,
            "options": {"num_ctx": self.config.num_ctx},
        }
        if json_format:
            payload["format"] = "json"
        return self._request("/api/chat", payload, timeout)

    def pull(self, model: str, timeout: float) -> None:
        data = self._request("/api/pull", {K_MODEL: model, K_STREAM: False}, timeout)
        if data.get("status") != "success":
            raise ProviderError(f"No se pudo descargar {model}: {data.get('error') or data}")


class OpenAICompatProvider(LLMProvider):
    """API compatible con OpenAI ``/v1`` (motores Home-Lab y AI Gateways)."""

    def list_models(self, timeout: float) -> List[str]:
        data = self._request("/models", None, timeout).get("data")
        if not isinstance(data, list):
            return []
        return [str(m.get("id")) for m in data if isinstance(m, Mapping) and m.get("id")]

    def chat(self, model: str, system: str, user: str, json_format: bool, timeout: float) -> Dict[str, Any]:
        payload: Dict[str, Any] = {K_MODEL: model, K_MESSAGES: _messages(system, user), K_STREAM: False}
        if json_format:
            payload["response_format"] = {"type": "json_object"}
        started = time.monotonic()
        data = self._request("/chat/completions", payload, timeout)
        elapsed_ns = max(1, int((time.monotonic() - started) * 1e9))
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], Mapping):
            raise ProviderError("Respuesta del proveedor LLM sin choices.")
        message = choices[0].get(K_MESSAGE) or {}
        usage = data.get("usage") if isinstance(data.get("usage"), Mapping) else {}
        return {
            K_MESSAGE: {K_CONTENT: str(message.get(K_CONTENT) or "").strip()},
            "prompt_eval_count": int(usage.get("prompt_tokens") or 0),
            "eval_count": int(usage.get("completion_tokens") or 0),
            "eval_duration": elapsed_ns,
        }


_DRIVERS = {KIND_OLLAMA: OllamaProvider, KIND_OPENAI: OpenAICompatProvider}


def make_provider(config: ProviderConfig) -> LLMProvider:
    driver = _DRIVERS.get((config.kind or KIND_OLLAMA).strip().lower())
    if driver is None:
        raise ProviderError(f"Proveedor LLM desconocido '{config.kind}'. Usa: {', '.join(KINDS)}")
    return driver(config)
