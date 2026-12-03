#!/usr/bin/env python3
"""
Modelo local u OpenAI-compatible para aecb-agy y aecb-claude (local_model.py).

Núcleo común del servidor MCP ``aecb-local`` (local_model_mcp.py), del comando
``/aecb-local`` y del doctor. Solo stdlib de Python. Habla con el motor por
llm_provider.py: ``ollama`` (por defecto) u ``openai_compat`` (``/v1`` de vLLM,
llama.cpp, LM Studio o un AI Gateway). Sin motor, todo sigue igual que sin este
módulo: el modo ``auto`` se queda en ``off`` sin avisos.

Modos (``local_model.mode`` o ``AECB_LOCAL_MODEL``):

- ``auto`` (por defecto): si Ollama responde y tiene el modelo de herramienta,
  se comporta como ``tool``; si no, como ``off``.
- ``off``: el servidor MCP no expone herramientas.
- ``tool``: como ``auto``, pero forzado; si Ollama no responde, el doctor falla.
- ``only``: sesión solo local (lanzadores ``claude-local`` y ``agy-local``).

Configuración (se lee con aecb_config; gana la primera capa que tenga la clave):

| Clave                      | Variable de atajo          | Por defecto              |
|----------------------------|----------------------------|--------------------------|
| ``local_model.mode``       | ``AECB_LOCAL_MODEL``       | ``auto``                 |
| ``local_model.provider``   | ``AECB_LOCAL_MODEL_PROVIDER`` | ``ollama``            |
| ``local_model.api_key_env`` | ``AECB_LOCAL_MODEL_API_KEY_ENV`` | (ninguno)          |
| ``local_model.ca_bundle``  | ``AECB_LOCAL_MODEL_CA_BUNDLE`` | (CA del sistema)     |
| ``local_model.url``        | ``AECB_OLLAMA_URL``        | ``http://localhost:11434`` |
| ``local_model.tool``       | ``AECB_LOCAL_MODEL_NAME``  | (ninguno)                |
| ``local_model.only``       | ``AECB_LOCAL_AGENT_MODEL`` | (ninguno)                |
| ``local_model.fim``        | ``AECB_LOCAL_FIM_MODEL``   | (ninguno)                |
| ``local_model.num_ctx``    | ``AECB_LOCAL_NUM_CTX``     | ``8192``                 |
| ``local_model.timeout_s``  | ``AECB_LOCAL_TIMEOUT_S``   | ``120``                  |
| ``local_model.tasks``      | —                          | catálogo del plugin      |
| ``local_model.private_globs`` | —                       | ``[]``                   |

``local_model.url``, ``api_key_env`` y ``ca_bundle`` solo se aceptan del entorno
(``env.json`` o variables), nunca de ``.governance/aecb.json``
(``aecb_config.ENV_ONLY_KEYS``). La URL debe ser ``http``/``https`` sin
credenciales; el token va en la variable que nombra ``api_key_env``.
``private_globs`` se une entre capas y ``private_policy`` toma la más
estricta: el repo solo puede endurecer.

El plugin no trae nombres de modelo: van en la capa de entorno
(``<AECB_ENV_DIR>/aecb/env.json``) o en la del proyecto.

El catálogo de tareas y el registro de uso viven en local_model_tasks.py y la
CLI (``python local_model.py <cmd>``, ver su ayuda) en local_model_cli.py
(RF-10, <=400 líneas por módulo); este módulo los reexporta.

Se espeja en aecb-claude/scripts/py/ mediante sync_harness.py.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import aecb_config  # noqa: E402
import llm_provider  # noqa: E402
import local_model_telemetry as lmt  # noqa: E402
from llm_provider import tokens_per_second, url_problem  # noqa: E402,F401 - reexportados
from local_model_tasks import (  # noqa: E402,F401 - reexportados para los consumidores de local_model
    DEFAULT_MAX_CHARS, DEFAULT_TASKS, EMPTY_SOURCE_PLACEHOLDER, ENCODING, FORMAT_JSON, FORMAT_TEXT,
    JSON_RETRY_SUFFIX, K_ALLOW_EMPTY_SOURCE, K_CONTENT, K_DEFAULTS, K_DURATION, K_FORMAT, K_INSTRUCTION,
    K_MAX_CHARS, K_MESSAGE, K_MODEL_ROLE, K_NUM_CTX, K_PARAMS, POLICY_ASK, POLICY_BLOCK, ROLE_AUTO, ROLE_CODE,
    ROLE_TOOL, SERVER_NAME, LocalModelError, build_instruction, log_usage, matches_private, merge_tasks,
    merged_private_globs, read_paths, source, strictest_policy, usage_log_path, usage_summary,
)

KEY_ROOT = "local_model"

MODE_AUTO = "auto"
MODE_OFF = "off"
MODE_TOOL = "tool"
MODE_ONLY = "only"
MODES = (MODE_AUTO, MODE_OFF, MODE_TOOL, MODE_ONLY)
PROVIDERS = llm_provider.KINDS

DEFAULT_URL = "http://localhost:11434"
DEFAULT_NUM_CTX = 8192
DEFAULT_TIMEOUT_S = 120
PROBE_TIMEOUT_S = 0.8

# Funciones de la CLI que se cargan bajo demanda (local_model_cli importa este módulo).
_CLI_EXPORTS = frozenset({
    "set_mode", "server_entry", "register_agy", "default_agy_config", "write_env_settings",
    "missing_models", "pull_model", "parse_args", "SETUP_KEYS", "PULL_TIMEOUT_S",
})

# Variables de atajo del REQ, además de las AECB_LOCAL_MODEL_<CLAVE> de aecb_config.
ALIASES: Dict[str, str] = {
    "mode": "AECB_LOCAL_MODEL",
    "url": "AECB_OLLAMA_URL",
    "tool": "AECB_LOCAL_MODEL_NAME",
    "code": "AECB_LOCAL_CODE_MODEL",
    "only": "AECB_LOCAL_AGENT_MODEL",
    "fim": "AECB_LOCAL_FIM_MODEL",
    K_NUM_CTX: "AECB_LOCAL_NUM_CTX",
    "timeout_s": "AECB_LOCAL_TIMEOUT_S",
}


@dataclass(frozen=True)
class Settings:
    mode: str
    url: str
    tool_model: str
    only_model: str
    fim_model: str
    num_ctx: int
    timeout_s: float
    tasks: Mapping[str, Mapping[str, Any]]
    private_globs: Tuple[str, ...]
    project_file: Optional[Path]
    private_policy: str = POLICY_ASK
    telemetry: Optional[lmt.TelemetryConfig] = None
    env_error: str = ""
    environ: Optional[Mapping[str, str]] = None
    code_model: str = ""
    strict_code_model: bool = False
    provider: str = llm_provider.KIND_OLLAMA
    api_key_env: str = ""
    ca_bundle: str = ""

    def provider_config(self) -> llm_provider.ProviderConfig:
        """Configuración del driver. ``environ`` no sale en ``repr``: nunca filtra el token."""
        return llm_provider.ProviderConfig(
            url=self.url, kind=self.provider, api_key_env=self.api_key_env,
            ca_bundle=self.ca_bundle, num_ctx=self.num_ctx, environ=self.environ,
        )


@dataclass
class Status:
    mode: str
    effective: str
    url: str
    reachable: bool
    tool_model: str
    tool_model_present: bool
    models: List[str] = field(default_factory=list)
    reason: str = ""
    code_model: str = ""
    code_model_present: bool = False


# --------------------------------------------------------------------------- configuración

def _value(cfg: aecb_config.Config, key: str, environ: Mapping[str, str]) -> Any:
    alias = ALIASES.get(key)
    raw = environ.get(alias, "").strip() if alias else ""
    if raw:
        return raw
    return cfg.get(f"{KEY_ROOT}.{key}")


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _env_error(cfg: aecb_config.Config, env: Mapping[str, str]) -> str:
    if cfg.env.error:
        return cfg.env.error
    env_dir = env.get(aecb_config.ENV_DIR_VAR, "").strip()
    if env_dir and not Path(env_dir).expanduser().is_dir():
        return f"{aecb_config.ENV_DIR_VAR} apunta a {env_dir}, que no existe."
    return ""


def load_settings(start: Optional[Path] = None, environ: Optional[Mapping[str, str]] = None) -> Settings:
    cfg = aecb_config.load(start, environ)
    env = cfg.environ
    mode = str(_value(cfg, "mode", env) or MODE_AUTO).lower()
    globs = merged_private_globs(cfg)
    policy = strictest_policy(cfg)
    return Settings(
        mode=mode if mode in MODES else MODE_AUTO,
        url=str(_value(cfg, "url", env) or DEFAULT_URL).rstrip("/"),
        tool_model=str(_value(cfg, "tool", env) or ""),
        only_model=str(_value(cfg, "only", env) or ""),
        fim_model=str(_value(cfg, "fim", env) or ""),
        num_ctx=_as_int(_value(cfg, K_NUM_CTX, env), DEFAULT_NUM_CTX),
        timeout_s=float(_as_int(_value(cfg, "timeout_s", env), DEFAULT_TIMEOUT_S)),
        tasks=merge_tasks(_value(cfg, "tasks", env)),
        private_globs=globs,
        project_file=cfg.project.path,
        private_policy=policy,
        telemetry=lmt.load_telemetry_config(cfg),
        env_error=_env_error(cfg, env),
        environ=dict(env),
        code_model=str(_value(cfg, "code", env) or ""),
        strict_code_model=lmt._as_bool(_value(cfg, "strict_code_model", env), False),
        provider=str(_value(cfg, "provider", env) or llm_provider.KIND_OLLAMA).strip().lower(),
        api_key_env=str(_value(cfg, "api_key_env", env) or "").strip(),
        ca_bundle=str(_value(cfg, "ca_bundle", env) or "").strip(),
    )


# --------------------------------------------------------------------------- proveedor LLM

@contextmanager
def provider_errors() -> Iterator[None]:
    """Convierte los errores del driver en LocalModelError (resultado estructurado)."""
    try:
        yield
    except llm_provider.ProviderError as exc:
        raise LocalModelError(str(exc)) from None


def provider_for(settings: Settings) -> llm_provider.LLMProvider:
    with provider_errors():
        return llm_provider.make_provider(settings.provider_config())


def list_models(settings: Settings, timeout: float = PROBE_TIMEOUT_S) -> List[str]:
    with provider_errors():
        return provider_for(settings).list_models(timeout)


def _model_present(model: str, models: Sequence[str]) -> bool:
    if not model:
        return False
    return model in models or f"{model}:latest" in models


def get_status(settings: Settings) -> Status:
    """Modo pedido y modo efectivo. La sonda dura menos de 1 s y no se hace en ``off``."""
    status = Status(
        settings.mode, MODE_OFF, settings.url, False, settings.tool_model, False,
        code_model=settings.code_model, code_model_present=False,
    )
    if settings.mode == MODE_OFF:
        status.reason = "Modo off."
        return status
    try:
        status.models = list_models(settings)
        status.reachable = True
    except LocalModelError as exc:
        status.reason = str(exc)
        return status
    status.tool_model_present = _model_present(settings.tool_model, status.models)
    status.code_model_present = _model_present(settings.code_model, status.models)
    if not settings.tool_model:
        status.reason = settings.env_error or "Sin modelo de herramienta (local_model.tool)."
    elif not status.tool_model_present:
        status.reason = f"El modelo {settings.tool_model} no está descargado (ollama pull {settings.tool_model})."
    else:
        status.effective = MODE_TOOL
    return status


def chat_raw(settings: Settings, system: str, user: str, json_format: bool, model: str = "") -> Dict[str, Any]:
    with provider_errors():
        return provider_for(settings).chat(model or settings.tool_model, system, user, json_format, settings.timeout_s)


def chat(settings: Settings, system: str, user: str, json_format: bool) -> str:
    data = chat_raw(settings, system, user, json_format)
    return str(data.get(K_MESSAGE, {}).get(K_CONTENT, "")).strip()


# --------------------------------------------------------------------------- tareas

def _paths_are_private(paths: Any, settings: Settings, root: Path) -> bool:
    if not isinstance(paths, Sequence) or isinstance(paths, (str, bytes)):
        return False
    return any(is_private(str(p), settings, root) for p in paths)


def resolve_task_model(
    settings: Settings,
    spec: Mapping[str, Any],
    args: Mapping[str, Any],
) -> Tuple[str, bool, str]:
    """Resuelve (modelo, fallback_used, fallback_reason) según rol de tarea y override."""
    override = str(args.get(K_MODEL_ROLE) or "").strip().lower()
    role = override if override in (ROLE_TOOL, ROLE_CODE) else str(spec.get(K_MODEL_ROLE) or ROLE_TOOL).lower()
    if role == ROLE_CODE:
        if settings.code_model:
            return settings.code_model, False, ""
        if settings.strict_code_model:
            raise LocalModelError("Sin modelo de código (local_model.code) con strict_code_model=true.")
        if settings.only_model:
            return settings.only_model, True, "fallback:only"
        if settings.tool_model:
            return settings.tool_model, True, "fallback:tool"
        raise LocalModelError(settings.env_error or "Sin modelo de código ni respaldo (local_model.code/tool).")
    if not settings.tool_model:
        raise LocalModelError(settings.env_error or "Sin modelo de herramienta (local_model.tool).")
    return settings.tool_model, False, ""


def _execute_chat(
    settings: Settings,
    instruction: str,
    content: str,
    json_format: bool,
    model: str = "",
) -> Tuple[str, Dict[str, Any]]:
    raw = chat_raw(settings, instruction, content, json_format, model)
    text = str(raw.get(K_MESSAGE, {}).get(K_CONTENT, "")).strip()
    if not json_format:
        return text, raw
    try:
        json.loads(text)
        return text, raw
    except ValueError:
        retry_raw = chat_raw(settings, instruction + JSON_RETRY_SUFFIX, content, True, model)
        retry_text = str(retry_raw.get(K_MESSAGE, {}).get(K_CONTENT, "")).strip()
        try:
            json.loads(retry_text)
            return retry_text, retry_raw
        except ValueError as exc:
            raise LocalModelError(f"La respuesta del modelo local no es JSON válido: {exc}") from exc


def run_task(settings: Settings, args: Mapping[str, Any], root: Optional[Path] = None) -> Dict[str, Any]:
    """Ejecuta una tarea del catálogo. Siempre devuelve un dict; ``error`` si algo falla."""
    started = time.monotonic()
    base = (root or Path.cwd()).resolve()
    name = str(args.get("task", ""))
    result: Dict[str, Any] = {"model": settings.tool_model, K_DURATION: 0, "truncated": False, "fallback_used": False}
    raw_data: Dict[str, Any] = {}
    content = ""
    telemetry_prompt = ""
    private_redacted = _paths_are_private(args.get("paths"), settings, base)
    try:
        if settings.mode == MODE_OFF:
            raise LocalModelError("Modelo local desactivado (mode=off).")
        spec = settings.tasks.get(name)
        if spec is None:
            raise LocalModelError(f"Tarea desconocida '{name}'. Disponibles: {', '.join(sorted(settings.tasks))}")
        chosen_model, fallback_used, fallback_reason = resolve_task_model(settings, spec, args)
        result["model"] = chosen_model
        result["fallback_used"] = fallback_used
        if fallback_reason:
            result["fallback_reason"] = fallback_reason
        instruction = build_instruction(spec, args.get(K_PARAMS) or {})
        content, truncated = source(
            args,
            base,
            int(spec.get(K_MAX_CHARS, DEFAULT_MAX_CHARS)),
            allow_empty=bool(spec.get(K_ALLOW_EMPTY_SOURCE, False)),
        )
        telemetry_prompt = instruction if content == EMPTY_SOURCE_PLACEHOLDER else content
        result["truncated"] = truncated
        text, raw_data = _execute_chat(settings, instruction, content, spec.get(K_FORMAT) == FORMAT_JSON, model=chosen_model)
        result["result"] = text
    except LocalModelError as exc:
        result["error"] = str(exc)
    result[K_DURATION] = int((time.monotonic() - started) * 1000)
    log_usage(result, name, base)
    lmt.record_from_run(settings, base, name, telemetry_prompt or content, result, raw_data, private_redacted)
    return result


def is_private(path: str, settings: Settings, root: Optional[Path] = None) -> bool:
    """True si ``path`` casa con ``local_model.private_globs`` (rutas relativas al proyecto)."""
    return matches_private(path, settings.private_globs, root)


def _repo_root(start: Optional[Path] = None) -> Path:
    current = (start or Path.cwd()).resolve()
    for folder in (current, *current.parents):
        if (folder / ".git").exists():
            return folder
    return current


# --------------------------------------------------------------------------- CLI (bajo demanda)

def __getattr__(name: str) -> Any:
    if name in _CLI_EXPORTS:
        import local_model_cli  # noqa: PLC0415 - evita la importación circular

        return getattr(local_model_cli, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    import local_model_cli  # noqa: PLC0415 - evita la importación circular

    return local_model_cli.main(argv)


if __name__ == "__main__":
    sys.exit(main())
