#!/usr/bin/env python3
"""
CLI y escritura de configuración de aecb-local (local_model_cli.py).

Sale de local_model.py para mantener cada módulo en <=400 líneas (RF-10):
``set_mode``, ``register_agy``, ``setup`` y los subcomandos. local_model.py lo
carga bajo demanda (``python local_model.py <cmd>`` sigue igual). Llama a las
funciones del núcleo como ``lm.<función>`` para que los tests puedan simularlas.

Uso::

    python local_model.py status [--json]
    python local_model.py on | off | auto
    python local_model.py run summarize --path build.log
    python local_model.py only --harness claude|agy   # sesión solo local
    python local_model.py bench [--models a,b]   # precisión y tokens/s
    python local_model.py usage                  # resumen del registro de uso
    python local_model.py register-agy [--config <mcp_config.json>]
    python local_model.py setup --tool <m> --only <m> --fim <m> [--pull]  # configura la máquina

Se espeja en aecb-claude/scripts/py/ mediante sync_harness.py.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import aecb_config  # noqa: E402
import local_model as lm  # noqa: E402
import local_model_telemetry as lmt  # noqa: E402
from local_model import (  # noqa: E402
    ALIASES, ENCODING, K_MODEL_ROLE, K_NUM_CTX, K_PARAMS, KEY_ROOT, MODE_AUTO, MODE_OFF, MODE_TOOL, MODES,
    ROLE_AUTO, ROLE_CODE, ROLE_TOOL, SERVER_NAME, LocalModelError, Settings,
)


# --------------------------------------------------------------------------- escritura de configuración

def set_mode(mode: str, settings: Settings, start: Optional[Path] = None) -> Path:
    """Guarda ``local_model.mode`` en .governance/aecb.json (idempotente)."""
    if mode not in MODES:
        raise LocalModelError(f"Modo inválido '{mode}'. Usa: {', '.join(MODES)}")
    path = settings.project_file or (lm._repo_root(start) / aecb_config.PROJECT_FILE)
    data: Dict[str, Any] = {}
    if path.is_file():
        data = json.loads(path.read_text(encoding=ENCODING))
    section = data.setdefault(KEY_ROOT, {})
    if section.get("mode") != mode:
        section["mode"] = mode
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding=ENCODING)
    return path


def server_entry(python: str = "python") -> Dict[str, Any]:
    return {"command": python, "args": [str(_HERE / "local_model_mcp.py")]}


def register_agy(config_path: Path, python: str = "python") -> bool:
    """Añade aecb-local al mcp_config.json de Antigravity. Devuelve True si cambió algo."""
    data: Dict[str, Any] = {}
    if config_path.is_file():
        data = json.loads(config_path.read_text(encoding=ENCODING) or "{}")
    servers = data.setdefault("mcpServers", {})
    entry = server_entry(python)
    if servers.get(SERVER_NAME) == entry:
        return False
    servers[SERVER_NAME] = entry
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding=ENCODING)
    return True


def default_agy_config() -> Path:
    return Path.home() / ".gemini" / "antigravity" / "mcp_config.json"


# --------------------------------------------------------------------------- setup de la máquina

SETUP_KEYS = ("provider", "url", "api_key_env", "ca_bundle", "tool", "code", "only", "fim", K_NUM_CTX)
PULL_TIMEOUT_S = 3600


def write_env_settings(env_path: Path, values: Mapping[str, Any]) -> bool:
    """Funde ``values`` en ``local_model`` de env.json sin tocar el resto. True si cambió algo."""
    data: Dict[str, Any] = {}
    if env_path.is_file():
        data = json.loads(env_path.read_text(encoding=ENCODING) or "{}")
    section = data.setdefault(KEY_ROOT, {})
    wanted = {k: v for k, v in values.items() if v not in (None, "")}
    if all(section.get(k) == v for k, v in wanted.items()):
        return False
    section.update(wanted)
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding=ENCODING)
    return True


def missing_models(settings: Settings, models: Sequence[str]) -> List[str]:
    """Modelos configurados (tool, code, only, fim) que el motor no tiene descargados."""
    wanted = [m for m in (settings.tool_model, settings.code_model, settings.only_model, settings.fim_model) if m]
    return [m for m in dict.fromkeys(wanted) if not lm._model_present(m, models)]


def pull_model(settings: Settings, model: str) -> None:
    """Descarga ``model`` en el motor (solo ``ollama``). Lanza LocalModelError si falla."""
    with lm.provider_errors():
        lm.provider_for(settings).pull(model, PULL_TIMEOUT_S)


def _setup_env_path(args: argparse.Namespace) -> Path:
    if args.env_dir:
        return Path(args.env_dir).expanduser() / aecb_config.ENV_FILE
    path = aecb_config.env_file()
    if path is None:
        raise LocalModelError(
            f"Falta {aecb_config.ENV_DIR_VAR}: define la carpeta privada de la máquina o pasa --env-dir."
        )
    return path


def _cmd_setup(args: argparse.Namespace, _settings: Settings) -> int:
    env_path = _setup_env_path(args)
    values = {k: getattr(args, k) for k in SETUP_KEYS}
    changed = write_env_settings(env_path, values)
    print(f"[aecb-local] {'actualizado' if changed else 'sin cambios'}: {env_path}")
    if args.env_dir and aecb_config.env_file() != env_path:
        print(f"  Aviso: define {aecb_config.ENV_DIR_VAR}={Path(args.env_dir).expanduser()} para que el plugin lo lea.")
    environ = {**os.environ, aecb_config.ENV_DIR_VAR: str(env_path.parent.parent)}
    settings = lm.load_settings(environ=environ)
    try:
        missing = missing_models(settings, lm.list_models(settings))
    except LocalModelError as exc:
        print(f"  {exc}. Sin proveedor LLM, el modo auto se queda en off.")
        missing = []
    for model in missing:
        if not args.pull:
            print(f"  Falta {model}: ollama pull {model} (o repite con --pull).")
            continue
        print(f"  Descargando {model}...")
        pull_model(settings, model)
    if not args.no_agy:
        config = args.agy_config or default_agy_config()
        reg = register_agy(config, args.python)
        print(f"  Antigravity: {'registrado' if reg else 'ya estaba registrado'} en {config} (reinicia Antigravity).")
    return _cmd_status(argparse.Namespace(json=False), lm.load_settings(environ=environ))


# --------------------------------------------------------------------------- CLI

def _cmd_status(args: argparse.Namespace, settings: Settings) -> int:
    status = lm.get_status(settings)
    if args.json:
        print(json.dumps(asdict(status), ensure_ascii=False, indent=2))
        return 0
    print(f"[aecb-local] modo={status.mode} efectivo={status.effective} url={status.url}")
    print(f"  modelo de herramienta: {status.tool_model or '(sin configurar)'}"
          f" ({'descargado' if status.tool_model_present else 'no disponible'})")
    if status.code_model:
        print(f"  modelo de código: {status.code_model}"
              f" ({'descargado' if status.code_model_present else 'no disponible'})")
    if status.reason:
        print(f"  {status.reason}")
    return 0


def _cmd_set(args: argparse.Namespace, settings: Settings) -> int:
    path = set_mode(args.command, settings)
    print(f"[aecb-local] local_model.mode={args.command} en {path}")
    if ALIASES["mode"] in os.environ:
        print(f"  Aviso: {ALIASES['mode']}={os.environ[ALIASES['mode']]} manda sobre el fichero en esta sesión.")
    return 0


def _cmd_run(args: argparse.Namespace, settings: Settings) -> int:
    params = dict(p.split("=", 1) for p in args.param or [] if "=" in p)
    payload: Dict[str, Any] = {"task": args.task, K_PARAMS: params}
    if getattr(args, "model_role", ""):
        payload[K_MODEL_ROLE] = args.model_role
    if args.path:
        payload["paths"] = args.path
    elif getattr(args, "text", None) is not None:
        payload["text"] = args.text
    elif not sys.stdin.isatty():
        stdin_text = sys.stdin.read()
        if stdin_text:
            payload["text"] = stdin_text
    result = lm.run_task(settings, payload)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if "error" in result else 0


def _cmd_bench(args: argparse.Namespace, settings: Settings) -> int:
    models = [m for m in (args.models.split(",") if args.models else [settings.tool_model, settings.only_model]) if m]
    if not models:
        print("[aecb-local] Sin modelos que medir (local_model.tool / --models).", file=sys.stderr)
        return 1
    import local_model_ops as ops  # noqa: PLC0415 - evita la importación circular

    root = lm._repo_root()
    results = [ops.bench_model(settings, model, root) for model in models]
    path = ops.bench_path(settings)
    ops.save_bench(results, path)
    for row in results:
        print(f"[aecb-local] {row['model']}: precisión {row['accuracy']} · {row['tokens_per_s']} tokens/s ({row['samples']} muestras)")
    print(f"  Guardado en {path}")
    return 0


def _cmd_only(args: argparse.Namespace, settings: Settings) -> int:
    import local_model_only as only  # noqa: PLC0415 - solo se carga en este modo

    if args.harness == "agy":
        return only.run_agy(settings)
    extra = [a for a in args.extra if a != "--"]
    return only.run_claude(settings, extra)


def _cmd_usage(_args: argparse.Namespace, _settings: Settings) -> int:
    summary = lm.usage_summary()
    sess = lmt.sessions_summary()
    print(f"[aecb-local] {summary['calls']} llamadas ({summary['ok']} sin error), {summary['total_ms']} ms en total. {summary['path']}")
    print(f"  Sesiones .json: {sess['sessions']} ({sess['prompts']} prompts). {sess['dir']}")
    return 0


def _cmd_register(args: argparse.Namespace, _settings: Settings) -> int:
    path = args.config or default_agy_config()
    changed = register_agy(path, args.python)
    print(f"[aecb-local] {'registrado' if changed else 'ya estaba registrado'} en {path}")
    return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Modelo local u OpenAI-compatible (aecb-local).")
    sub = parser.add_subparsers(dest="command", required=True)
    p_status = sub.add_parser("status", help="Modo pedido, modo efectivo y modelos.")
    p_status.add_argument("--json", action="store_true")
    for mode in (MODE_AUTO, MODE_OFF, MODE_TOOL):
        sub.add_parser(mode, help=f"Guarda local_model.mode={mode} en .governance/aecb.json.")
    sub.add_parser("on", help="Igual que 'tool'.")
    p_run = sub.add_parser("run", help="Ejecuta una tarea del catálogo (texto por stdin/--text o --path).")
    p_run.add_argument("task")
    p_run.add_argument("--path", action="append")
    p_run.add_argument("--text", default=None, help="Texto de entrada directo (alternativa a stdin/--path).")
    p_run.add_argument("--param", action="append", help="clave=valor")
    p_run.add_argument("--model-role", choices=(ROLE_AUTO, ROLE_TOOL, ROLE_CODE), default="", help="Fuerza rol de modelo.")
    p_only = sub.add_parser("only", help="Sesión solo local: --harness claude (Claude Code) o agy (SDK de Antigravity).")
    p_only.add_argument("--harness", choices=("claude", "agy"), default="claude")
    p_only.add_argument("extra", nargs=argparse.REMAINDER, help="Argumentos para claude, tras --.")
    p_bench = sub.add_parser("bench", help="Mide precisión y tokens/s de los modelos con ficheros del repo.")
    p_bench.add_argument("--models", default="", help="Lista separada por comas (por defecto, los configurados).")
    sub.add_parser("usage", help="Resumen del registro de uso local (sin contenido).")
    p_reg = sub.add_parser("register-agy", help="Registra aecb-local en el mcp_config.json de Antigravity.")
    p_reg.add_argument("--config", type=Path, default=None)
    p_reg.add_argument("--python", default=sys.executable or "python")
    p_setup = sub.add_parser("setup", help="Guarda los modelos en env.json de la máquina, comprueba el proveedor LLM y registra Antigravity.")
    p_setup.add_argument("--env-dir", default="", help=f"Carpeta privada de la máquina (por defecto, {aecb_config.ENV_DIR_VAR}).")
    p_setup.add_argument("--provider", choices=("", *lm.PROVIDERS), default="", help="Driver LLM (por defecto, ollama).")
    p_setup.add_argument("--url", default="", help="Endpoint; con openai_compat, incluye /v1.")
    p_setup.add_argument("--api-key-env", dest="api_key_env", default="", help="Nombre de la variable con el token Bearer.")
    p_setup.add_argument("--ca-bundle", dest="ca_bundle", default="", help="Ruta a la CA raíz (TLS interno).")
    p_setup.add_argument("--tool", default="", help="Modelo para tareas sencillas (local_run).")
    p_setup.add_argument("--code", default="", help="Modelo para tareas de codificación básica (code_*).")
    p_setup.add_argument("--only", default="", help="Modelo con llamadas a herramientas para el modo solo local.")
    p_setup.add_argument("--fim", default="", help="Modelo de autocompletado (Tab).")
    p_setup.add_argument("--num-ctx", dest="num_ctx", type=int, default=None)
    p_setup.add_argument("--pull", action="store_true", help="Descarga con Ollama los modelos que falten.")
    p_setup.add_argument("--no-agy", action="store_true", help="No registra el servidor en Antigravity.")
    p_setup.add_argument("--agy-config", type=Path, default=None)
    p_setup.add_argument("--python", default=sys.executable or "python", help="Intérprete para el servidor MCP (por defecto, el actual).")
    args = parser.parse_args(argv)
    if args.command == "on":
        args.command = MODE_TOOL
    return args


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding=ENCODING)
    args = parse_args(argv)
    settings = lm.load_settings()
    handlers = {"status": _cmd_status, "run": _cmd_run, "bench": _cmd_bench, "only": _cmd_only, "usage": _cmd_usage, "register-agy": _cmd_register, "setup": _cmd_setup}
    try:
        return handlers.get(args.command, _cmd_set)(args, settings)
    except (LocalModelError, ValueError, OSError) as exc:
        print(f"[aecb-local] {exc}", file=sys.stderr)
        return 2

