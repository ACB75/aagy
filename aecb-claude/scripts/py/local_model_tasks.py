#!/usr/bin/env python3
"""
Catálogo de tareas, lectura de entradas y registro de uso de aecb-local (local_model_tasks.py).

Sale de local_model.py para mantener cada módulo en <=400 líneas (RF-10). No
habla con ningún proveedor LLM: solo prepara la instrucción y el contenido, y
anota el uso sin contenido. local_model.py reexporta lo público.

Se espeja en aecb-claude/scripts/py/ mediante sync_harness.py.
"""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ENCODING = "utf-8"
SERVER_NAME = "aecb-local"
DEFAULT_MAX_CHARS = 24000

K_INSTRUCTION = "instruction"
K_PARAMS = "params"
K_DEFAULTS = "defaults"
K_FORMAT = "format"
K_MAX_CHARS = "max_chars"
K_NUM_CTX = "num_ctx"
K_CONTENT = "content"
K_MESSAGE = "message"
K_DURATION = "duration_ms"
K_MODEL_ROLE = "model_role"
K_ALLOW_EMPTY_SOURCE = "allow_empty_source"
K_CONSTRAINTS = "constraints"

ROLE_TOOL = "tool"
ROLE_CODE = "code"
ROLE_AUTO = "auto"
EMPTY_SOURCE_PLACEHOLDER = "(sin contexto adicional)"

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
POLICY_ASK = "ask"
POLICY_BLOCK = "block"
JSON_RETRY_SUFFIX = " Responde únicamente con un objeto JSON válido, sin texto adicional."

# Catálogo por defecto (P-04): solo tareas sencillas y de una llamada. Son datos, no
# código; cada proyecto las amplía o quita en local_model.tasks (null quita una).
DEFAULT_TASKS: Dict[str, Dict[str, Any]] = {
    "classify": {
        K_INSTRUCTION: "Clasifica el texto en una sola de estas etiquetas: {labels}. Responde solo con la etiqueta.",
        K_PARAMS: ["labels"],
        K_FORMAT: FORMAT_TEXT,
        K_MAX_CHARS: 8000,
    },
    "summarize": {
        K_INSTRUCTION: "Resume el texto en español en {max_words} palabras como máximo. Sin preámbulos.",
        K_PARAMS: ["max_words"],
        K_DEFAULTS: {"max_words": "120"},
        K_FORMAT: FORMAT_TEXT,
        K_MAX_CHARS: DEFAULT_MAX_CHARS,
    },
    "extract": {
        K_INSTRUCTION: "Extrae del texto estos campos: {fields}. Responde solo con un objeto JSON con esas claves; usa null si falta un dato.",
        K_PARAMS: ["fields"],
        K_FORMAT: FORMAT_JSON,
        K_MAX_CHARS: DEFAULT_MAX_CHARS,
    },
    "translate": {
        K_INSTRUCTION: "Traduce el texto a {target_lang}. Mantén el formato Markdown y el código sin traducir. Responde solo con la traducción.",
        K_PARAMS: ["target_lang"],
        K_DEFAULTS: {"target_lang": "español"},
        K_FORMAT: FORMAT_TEXT,
        K_MAX_CHARS: 16000,
    },
    "complete": {
        K_INSTRUCTION: "Continúa el texto o el código de forma natural. Responde solo con la continuación.",
        K_PARAMS: [],
        K_FORMAT: FORMAT_TEXT,
        K_MAX_CHARS: 8000,
    },
    "code_gen": {
        K_INSTRUCTION: "Genera código limpio en {language} que cumpla exactamente esta instrucción: {prompt}. Restricciones: {constraints}. Devuelve solo el código (y una nota breve solo si falta algún dato).",
        K_PARAMS: ["prompt"],
        K_DEFAULTS: {"language": "auto", K_CONSTRAINTS: "código limpio, tipado y conciso"},
        K_FORMAT: FORMAT_TEXT,
        K_MAX_CHARS: DEFAULT_MAX_CHARS,
        K_MODEL_ROLE: ROLE_CODE,
        K_ALLOW_EMPTY_SOURCE: True,
    },
    "code_refactor": {
        K_INSTRUCTION: "Refactoriza el código proporcionado siguiendo esta instrucción: {prompt}. Restricciones: {constraints}. Devuelve el código refactorizado completo o un diff unificado.",
        K_PARAMS: ["prompt"],
        K_DEFAULTS: {K_CONSTRAINTS: "mantener comportamiento externo"},
        K_FORMAT: FORMAT_TEXT,
        K_MAX_CHARS: DEFAULT_MAX_CHARS,
        K_MODEL_ROLE: ROLE_CODE,
        K_ALLOW_EMPTY_SOURCE: False,
    },
    "code_test": {
        K_INSTRUCTION: "Escribe tests unitarios en {framework} para el código proporcionado cubriendo: {prompt}. Incluye casos límite y errores.",
        K_PARAMS: ["prompt"],
        K_DEFAULTS: {"framework": "pytest"},
        K_FORMAT: FORMAT_TEXT,
        K_MAX_CHARS: DEFAULT_MAX_CHARS,
        K_MODEL_ROLE: ROLE_CODE,
        K_ALLOW_EMPTY_SOURCE: False,
    },
    "code_prompt": {
        K_INSTRUCTION: "Eres un asistente de codificación básica. Responde de forma concisa y precisa a: {prompt}. Restricciones: {constraints}. Si hay código adjunto, úsalo como única fuente de verdad.",
        K_PARAMS: ["prompt"],
        K_DEFAULTS: {K_CONSTRAINTS: "solo codificación básica; sin cambios fuera de alcance"},
        K_FORMAT: FORMAT_TEXT,
        K_MAX_CHARS: DEFAULT_MAX_CHARS,
        K_MODEL_ROLE: ROLE_CODE,
        K_ALLOW_EMPTY_SOURCE: True,
    },
}


class LocalModelError(RuntimeError):
    """Error controlado: se devuelve como resultado estructurado, nunca como excepción al agente."""


# --------------------------------------------------------------------------- catálogo

def merge_tasks(overrides: Any) -> Dict[str, Dict[str, Any]]:
    """Catálogo del plugin más el del proyecto. ``null`` quita una tarea; un objeto la añade o la amplía."""
    tasks = {name: dict(spec) for name, spec in DEFAULT_TASKS.items()}
    if not isinstance(overrides, Mapping):
        return tasks
    for name, spec in overrides.items():
        if spec is None:
            tasks.pop(name, None)
        elif isinstance(spec, Mapping) and (name in tasks or spec.get(K_INSTRUCTION)):
            tasks[name] = {**tasks.get(name, {}), **spec}
    return tasks


# --------------------------------------------------------------------------- entradas

def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def read_paths(paths: Sequence[str], root: Path, max_chars: int) -> Tuple[str, bool]:
    """Lee los ficheros dentro de ``root``. El contenido nunca vuelve al agente, solo al modelo local."""
    parts: List[str] = []
    total = 0
    truncated = False
    for raw in paths:
        path = (root / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
        if not _within(path, root) or not path.is_file():
            raise LocalModelError(f"Ruta no válida o fuera del proyecto: {raw}")
        text = path.read_text(encoding=ENCODING, errors="replace")
        block = f"--- {path.relative_to(root).as_posix()} ---\n{text}"
        if total + len(block) > max_chars:
            block = block[: max(0, max_chars - total)]
            truncated = True
        parts.append(block)
        total += len(block)
        if truncated:
            break
    return "\n\n".join(parts), truncated


def build_instruction(spec: Mapping[str, Any], params: Mapping[str, Any]) -> str:
    values = {**spec.get(K_DEFAULTS, {}), **{k: v for k, v in params.items() if v not in (None, "")}}
    missing = [p for p in spec.get(K_PARAMS, []) if p not in values]
    if missing:
        raise LocalModelError(f"Faltan parámetros: {', '.join(missing)}")
    rendered = {k: ", ".join(map(str, v)) if isinstance(v, list) else str(v) for k, v in values.items()}
    try:
        return str(spec[K_INSTRUCTION]).format(**rendered)
    except (KeyError, IndexError) as exc:
        raise LocalModelError(f"Instrucción de tarea mal formada: {exc}") from exc


def source(args: Mapping[str, Any], root: Path, max_chars: int, allow_empty: bool = False) -> Tuple[str, bool]:
    text = args.get("text")
    paths = args.get("paths")
    if text and paths:
        raise LocalModelError("Pasa 'text' o 'paths', uno de los dos.")
    if not text and not paths:
        if allow_empty:
            return EMPTY_SOURCE_PLACEHOLDER, False
        raise LocalModelError("Pasa 'text' o 'paths', uno de los dos.")
    if paths:
        return read_paths([str(p) for p in paths], root, max_chars)
    raw = str(text)
    return raw[:max_chars], len(raw) > max_chars


# --------------------------------------------------------------------------- privacidad

def merged_private_globs(cfg: Any) -> Tuple[str, ...]:
    """Unión de ``private_globs`` de todas las capas: ninguna puede quitar lo que otra protege."""
    globs: List[str] = []
    for value, _layer in cfg.values("local_model.private_globs"):
        if isinstance(value, list):
            globs.extend(str(g) for g in value if str(g).strip())
    return tuple(dict.fromkeys(globs))


def strictest_policy(cfg: Any) -> str:
    """``block`` si alguna capa lo pide; si no, ``ask``."""
    values = (str(v or "").strip().lower() for v, _layer in cfg.values("local_model.private_policy"))
    return POLICY_BLOCK if POLICY_BLOCK in values else POLICY_ASK


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    norm = pattern.replace("\\", "/").lstrip("/")
    parts: List[str] = ["^"]
    idx = 0
    while idx < len(norm):
        if norm[idx : idx + 3] == "**/":
            parts.append("(?:.+/)?")
            idx += 3
        elif norm[idx : idx + 2] == "**":
            parts.append(".*")
            idx += 2
        elif norm[idx] == "*":
            parts.append("[^/]*")
            idx += 1
        elif norm[idx] == "?":
            parts.append("[^/]")
            idx += 1
        else:
            parts.append(re.escape(norm[idx]))
            idx += 1
    parts.append("$")
    return re.compile("".join(parts))


def matches_private(path: str, globs: Sequence[str], root: Optional[Path] = None) -> bool:
    """True si ``path`` casa con algún glob de ``private_globs`` (rutas relativas al proyecto)."""
    if not globs:
        return False
    base = (root or Path.cwd()).resolve()
    candidate = Path(path)
    resolved = candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()
    rel = resolved.relative_to(base).as_posix() if _within(resolved, base) else resolved.as_posix()
    return any(_glob_to_regex(pattern).match(rel) or fnmatch.fnmatch(rel, pattern) for pattern in globs)


# --------------------------------------------------------------------------- registro de uso (RF-14)

def _git_common_dir(root: Path) -> Optional[Path]:
    for folder in (root, *root.parents):
        git = folder / ".git"
        if git.is_dir():
            return git
        if git.is_file():
            text = git.read_text(encoding=ENCODING, errors="replace").strip()
            if text.startswith("gitdir:"):
                gitdir = (folder / text.split(":", 1)[1].strip()).resolve()
                common = gitdir / "commondir"
                return (gitdir / common.read_text(encoding=ENCODING).strip()).resolve() if common.is_file() else gitdir
    return None


def usage_log_path(root: Optional[Path] = None) -> Optional[Path]:
    common = _git_common_dir((root or Path.cwd()).resolve())
    return common / SERVER_NAME / "usage.jsonl" if common else None


def log_usage(result: Mapping[str, Any], task: str, root: Optional[Path] = None) -> None:
    """Una línea por llamada, sin contenido: tarea, modelo, duración, bytes y si hubo error."""
    path = usage_log_path(root)
    if path is None:
        return
    line = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "task": task,
        "model": result.get("model", ""),
        K_DURATION: result.get(K_DURATION, 0),
        "bytes_out": len(str(result.get("result", ""))),
        "ok": "error" not in result,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding=ENCODING) as handle:
            handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        return


def usage_summary(root: Optional[Path] = None) -> Dict[str, Any]:
    path = usage_log_path(root)
    calls = ok = 0
    ms = 0
    if path and path.is_file():
        for raw in path.read_text(encoding=ENCODING, errors="replace").splitlines():
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            calls += 1
            ok += 1 if row.get("ok") else 0
            ms += int(row.get(K_DURATION, 0))
    return {"calls": calls, "ok": ok, "total_ms": ms, "path": str(path or "")}
