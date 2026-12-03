#!/usr/bin/env python3
"""
Telemetría estructurada por sesión y session sink HTTP para aagy-local.

Registra cada invocación a ``local_run`` en ``.git/aagy-local/sessions/<session_id>.json``
con prompt, respuesta y métricas (``analytics``), redactando contenido sensible
cuando procede de ``local_model.private_globs``. Opcionalmente envía el JSON al
*session sink* HTTP configurado (payload compatible con ``SessionImportRequest``)
en modo fail-open. Solo stdlib de Python; se espeja en aagy-ecc/.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import logging
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence
import urllib.error
import urllib.request

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import aagy_config  # noqa: E402
import file_lock as flock  # noqa: E402

logger = logging.getLogger("local-model-telemetry")

ENCODING = "utf-8"
SERVER_NAME = "aagy-local"
SESSIONS_SUBDIR = "sessions"
USAGE_FILENAME = "usage.jsonl"
ROTATE_LOCK_NAME = ".rotate.lock"
DEFAULT_SOURCE = "aagy-local"
REDACTED_MARKER = "[REDACTED: private_glob]"
SESSION_ENV_VAR = "AAGY_LOCAL_SESSION_ID"

DEFAULT_MAX_SESSIONS = 50
DEFAULT_MAX_PROMPTS = 200
DEFAULT_MAX_USAGE_LINES = 5000
MIN_SINK_TIMEOUT_S = 2.0
MAX_SINK_TIMEOUT_S = 5.0
DEFAULT_SINK_TIMEOUT_S = 3.0
SCHEMA_VERSION = 1

K_ANALYTICS = "analytics"
K_PROMPTS = "prompts"
K_SESSION_ID = "session_id"
K_DURATION_MS = "duration_ms"
K_PROMPT_TOKENS = "prompt_tokens"
K_COMPLETION_TOKENS = "completion_tokens"
K_TOKENS_PER_S = "tokens_per_s"
K_PRIVATE_REDACTED = "private_redacted"
K_UPDATED_AT = "updated_at"
K_SESSION_SINK = "session_sink"

_SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9._-]+")


@dataclass(frozen=True)
class SessionSinkConfig:
    enabled: bool = False
    url: str = ""
    token_env: str = ""
    timeout_s: float = DEFAULT_SINK_TIMEOUT_S
    source: str = DEFAULT_SOURCE


@dataclass(frozen=True)
class TelemetryConfig:
    redact_private: bool = True
    max_sessions: int = DEFAULT_MAX_SESSIONS
    max_prompts: int = DEFAULT_MAX_PROMPTS
    sink: SessionSinkConfig = SessionSinkConfig()


@dataclass(frozen=True)
class PromptAnalytics:
    duration_ms: int
    load_ms: int
    prompt_tokens: int
    completion_tokens: int
    tokens_per_s: float
    truncated: bool
    ok: bool


@dataclass(frozen=True)
class CallRecord:
    task: str
    model: str
    prompt: str
    response: str
    private_redacted: bool
    error: str
    analytics: PromptAnalytics


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("1", "true", "yes", "si"):
            return True
        if low in ("0", "false", "no"):
            return False
    return default


def _as_int(value: Any, default: int, minimum: int = 1) -> int:
    try:
        parsed = int(value)
        return parsed if parsed >= minimum else default
    except (TypeError, ValueError):
        return default


def _clamp_timeout(value: Any) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return DEFAULT_SINK_TIMEOUT_S
    return max(MIN_SINK_TIMEOUT_S, min(MAX_SINK_TIMEOUT_S, parsed))


def valid_sink_url(url: str) -> bool:
    low = url.strip().lower()
    return low.startswith("http://") or low.startswith("https://")


def load_telemetry_config(cfg: aagy_config.Config) -> TelemetryConfig:
    redact = _as_bool(cfg.get("local_model.log_redact_private"), True)
    max_sessions = _as_int(cfg.get("local_model.session_log_max_files"), DEFAULT_MAX_SESSIONS)
    max_prompts = _as_int(cfg.get("local_model.session_log_max_prompts"), DEFAULT_MAX_PROMPTS)
    raw_sink = cfg.get(f"local_model.{K_SESSION_SINK}")
    sink_map = raw_sink if isinstance(raw_sink, Mapping) else {}
    sink = SessionSinkConfig(
        enabled=_as_bool(sink_map.get("enabled"), False),
        url=str(sink_map.get("url") or "").strip(),
        token_env=str(sink_map.get("token_env") or "").strip(),
        timeout_s=_clamp_timeout(sink_map.get("timeout_s")),
        source=str(sink_map.get("source") or DEFAULT_SOURCE).strip() or DEFAULT_SOURCE,
    )
    return TelemetryConfig(redact_private=redact, max_sessions=max_sessions, max_prompts=max_prompts, sink=sink)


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


def sessions_dir(root: Optional[Path] = None) -> Optional[Path]:
    common = _git_common_dir((root or Path.cwd()).resolve())
    return (common / SERVER_NAME / SESSIONS_SUBDIR) if common else None


def resolve_session_id(root: Path, environ: Optional[Mapping[str, str]] = None) -> str:
    env = os.environ if environ is None else environ
    explicit = env.get(SESSION_ENV_VAR, "").strip()
    if explicit:
        return _SAFE_ID_RE.sub("_", explicit)[:80] or "session"
    repo_slug = _SAFE_ID_RE.sub("_", root.name.lower()).strip("_") or "repo"
    day = time.strftime("%Y%m%d")
    return f"{repo_slug}-{day}"


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _load_or_init_session(path: Path, session_id: str, title: str, source: str) -> Dict[str, Any]:
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding=ENCODING, errors="replace"))
            if isinstance(loaded, dict) and isinstance(loaded.get(K_PROMPTS), list):
                return loaded
        except ValueError as exc:
            logger.debug("Sesión corrupta %s, reiniciando: %s", path, exc)
    return {
        "schema_version": SCHEMA_VERSION,
        K_SESSION_ID: session_id,
        "title": title,
        "source": source,
        K_UPDATED_AT: _utc_now(),
        K_PROMPTS: [],
        K_ANALYTICS: {},
    }


def _build_entry(idx: int, record: CallRecord, redact: bool) -> Dict[str, Any]:
    should_redact = record.private_redacted and redact
    prompt_val = REDACTED_MARKER if should_redact else record.prompt
    resp_val = REDACTED_MARKER if should_redact else record.response
    metrics = {**asdict(record.analytics), "chars_in": len(record.prompt),
               "chars_out": len(record.response), "error": record.error}
    return {
        "id": idx, "timestamp": _utc_now(), "role": "user", "task": record.task,
        "model": record.model, "prompt": prompt_val, "response": resp_val,
        K_PRIVATE_REDACTED: record.private_redacted, K_ANALYTICS: metrics,
    }


def _aggregate_analytics(prompts: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    ok_count = total_ms = total_in = total_out = 0
    speeds: List[float] = []
    for row in prompts:
        item = row.get(K_ANALYTICS) if isinstance(row, Mapping) else None
        if not isinstance(item, Mapping):
            continue
        ok_count += 1 if item.get("ok") else 0
        total_ms += int(item.get(K_DURATION_MS) or 0)
        total_in += int(item.get(K_PROMPT_TOKENS) or 0)
        total_out += int(item.get(K_COMPLETION_TOKENS) or 0)
        tps = float(item.get(K_TOKENS_PER_S) or 0.0)
        if tps > 0:
            speeds.append(tps)
    avg_tps = round(sum(speeds) / len(speeds), 1) if speeds else 0.0
    return {
        "calls": len(prompts), "ok": ok_count, "errors": len(prompts) - ok_count,
        "total_duration_ms": total_ms, "total_prompt_tokens": total_in,
        "total_completion_tokens": total_out, "avg_tokens_per_s": avg_tps,
    }


def rotate_sessions(directory: Optional[Path], max_files: int) -> None:
    if directory is None or not directory.is_dir() or max_files <= 0:
        return
    try:
        with flock.file_lock(directory / ROTATE_LOCK_NAME):
            files = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime)
            excess = len(files) - max_files
            for old in files[: max(0, excess)]:
                try:
                    old.unlink()
                except OSError as exc:
                    logger.debug("No se pudo rotar %s: %s", old, exc)
    except (OSError, TimeoutError) as exc:
        logger.debug("Rotación de sesiones omitida en %s: %s", directory, exc)


def build_import_payload(record_path: Path, source_override: str = "") -> Dict[str, Any]:
    raw_text = flock.read_text_retry(record_path, encoding=ENCODING)
    data = json.loads(raw_text)
    session_id = str(data.get(K_SESSION_ID) or record_path.stem)
    title = str(data.get("title") or session_id)
    source = source_override or str(data.get("source") or DEFAULT_SOURCE)
    return {"sessionId": session_id, "title": title, "source": source, "rawJson": raw_text}


def push_session_sink(record_path: Path, sink: SessionSinkConfig, environ: Mapping[str, str]) -> bool:
    if not sink.enabled or not valid_sink_url(sink.url) or not record_path.is_file():
        return False
    try:
        body = json.dumps(build_import_payload(record_path, sink.source), ensure_ascii=False).encode(ENCODING)
    except (OSError, ValueError) as exc:
        logger.debug("Payload inválido para sink %s: %s", record_path, exc)
        return False
    headers = {"Content-Type": "application/json"}
    if sink.token_env:
        token = environ.get(sink.token_env, "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(sink.url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=sink.timeout_s) as resp:  # noqa: S310 - URL configurada en aagy_config
            return 200 <= int(getattr(resp, "status", 200)) < 300
    except (urllib.error.URLError, OSError, ValueError) as exc:
        logger.debug("Error enviando sesión al sink %s: %s", sink.url, exc)
        return False


def _next_prompt_id(prompts: Sequence[Mapping[str, Any]]) -> int:
    highest = 0
    for row in prompts:
        if isinstance(row, Mapping):
            try:
                highest = max(highest, int(row.get("id") or 0))
            except (TypeError, ValueError):
                continue
    return highest + 1


def record_call(root: Optional[Path], config: TelemetryConfig, record: CallRecord,
                environ: Optional[Mapping[str, str]] = None) -> Optional[Path]:
    base = (root or Path.cwd()).resolve()
    directory = sessions_dir(base)
    if directory is None:
        return None
    env = os.environ if environ is None else environ
    session_id = resolve_session_id(base, env)
    target = directory / f"{session_id}.json"
    try:
        with flock.file_lock(flock.default_lock_path(target)):
            session = _load_or_init_session(target, session_id, f"aagy-local: {base.name}", config.sink.source)
            prompts = list(session.get(K_PROMPTS, []))
            prompts.append(_build_entry(_next_prompt_id(prompts), record, config.redact_private))
            if config.max_prompts > 0 and len(prompts) > config.max_prompts:
                prompts = prompts[-config.max_prompts:]
            session[K_PROMPTS] = prompts
            session[K_UPDATED_AT] = _utc_now()
            session[K_ANALYTICS] = _aggregate_analytics(prompts)
            flock.write_text_atomic(target, json.dumps(session, ensure_ascii=False, indent=2) + "\n", encoding=ENCODING)
            rotate_sessions(directory, config.max_sessions)
    except (OSError, TimeoutError) as exc:
        logger.debug("Error escribiendo sesión %s: %s", target, exc)
        return None
    if config.sink.enabled:
        push_session_sink(target, config.sink, env)
    return target


def usage_log_path(root: Optional[Path] = None) -> Optional[Path]:
    common = _git_common_dir((root or Path.cwd()).resolve())
    return (common / SERVER_NAME / USAGE_FILENAME) if common else None


def record_usage(
    result: Mapping[str, Any],
    task: str,
    root: Optional[Path] = None,
    max_lines: int = DEFAULT_MAX_USAGE_LINES,
) -> Optional[Path]:
    """Registra una línea sin contenido en usage.jsonl bajo lock exclusivo y rotación acotada."""
    path = usage_log_path(root)
    if path is None:
        return None
    line = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "task": task,
        "model": result.get("model", ""),
        K_DURATION_MS: result.get(K_DURATION_MS, 0),
        "bytes_out": len(str(result.get("result", ""))),
        "ok": "error" not in result,
    }
    keep = max(1, (max_lines * 3) // 4) if max_lines >= 4 else max_lines
    try:
        flock.append_jsonl_locked(path, line, max_lines=max_lines, keep_lines=keep)
        return path
    except (OSError, TimeoutError) as exc:
        logger.debug("Error escribiendo %s: %s", path, exc)
        return None


def usage_summary(root: Optional[Path] = None) -> Dict[str, Any]:
    path = usage_log_path(root)
    calls = ok = ms = 0
    if path and path.is_file():
        try:
            with flock.file_lock(flock.default_lock_path(path)):
                raw_lines = path.read_text(encoding=ENCODING, errors="replace").splitlines()
        except (OSError, TimeoutError):
            raw_lines = []
        for raw in raw_lines:
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            calls += 1
            ok += 1 if row.get("ok") else 0
            ms += int(row.get(K_DURATION_MS, 0))
    return {"calls": calls, "ok": ok, "total_ms": ms, "path": str(path or "")}


def _ns_to_ms(value: Any) -> int:
    try:
        return int(int(value or 0) / 1_000_000)
    except (TypeError, ValueError):
        return 0


def _tokens_per_s(data: Mapping[str, Any]) -> float:
    count, duration_ns = data.get("eval_count") or 0, data.get("eval_duration") or 0
    return round(count / (duration_ns / 1e9), 1) if count and duration_ns else 0.0


def record_from_run(settings: Any, root: Path, task: str, prompt_text: str,
                    result: Mapping[str, Any], raw_data: Mapping[str, Any], private_redacted: bool) -> Optional[Path]:
    tel_cfg = getattr(settings, "telemetry", None) or TelemetryConfig()
    analytics = PromptAnalytics(
        duration_ms=int(result.get(K_DURATION_MS) or 0), load_ms=_ns_to_ms(raw_data.get("load_duration")),
        prompt_tokens=int(raw_data.get("prompt_eval_count") or 0), completion_tokens=int(raw_data.get("eval_count") or 0),
        tokens_per_s=_tokens_per_s(raw_data), truncated=bool(result.get("truncated", False)), ok="error" not in result,
    )
    record = CallRecord(
        task=task, model=str(result.get("model", "")), prompt=prompt_text,
        response=str(result.get("result", "")), private_redacted=private_redacted,
        error=str(result.get("error", "")), analytics=analytics,
    )
    return record_call(root, tel_cfg, record, getattr(settings, "environ", None))


def sync_latest_session(root: Optional[Path] = None, environ: Optional[Mapping[str, str]] = None) -> int:
    base = (root or Path.cwd()).resolve()
    cfg = aagy_config.load(base, environ)
    tel = load_telemetry_config(cfg)
    if not tel.sink.enabled:
        return 0
    directory = sessions_dir(base)
    if directory is None or not directory.is_dir():
        return 0
    files = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return 0
    push_session_sink(files[0], tel.sink, cfg.environ)
    return 0


def sessions_summary(root: Optional[Path] = None) -> Dict[str, Any]:
    directory = sessions_dir(root)
    if directory is None or not directory.is_dir():
        return {SESSIONS_SUBDIR: 0, K_PROMPTS: 0, "latest": "", "dir": str(directory or "")}
    files = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    total_prompts = 0
    for path in files:
        try:
            data = json.loads(flock.read_text_retry(path, encoding=ENCODING, errors="replace"))
            total_prompts += len(data.get(K_PROMPTS) or [])
        except (OSError, ValueError):
            continue
    return {
        SESSIONS_SUBDIR: len(files),
        K_PROMPTS: total_prompts,
        "latest": str(files[0]) if files else "",
        "dir": str(directory),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Telemetría .json y session sink de aagy-local.")
    parser.add_argument("--flush", action="store_true", help="Reenvía la última sesión al sink si está activo.")
    parser.add_argument("--root", type=Path, default=None, help="Raíz del repositorio.")
    parser.add_argument("--quiet", action="store_true", help="Silencia errores (fail-open para hooks).")
    args = parser.parse_args(argv)
    try:
        if args.flush:
            return sync_latest_session(args.root)
        print(json.dumps(sessions_summary(args.root), ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:  # noqa: BLE001 - fail-open para hooks
        if not args.quiet:
            print(f"[aagy-local] {exc}", file=sys.stderr)
        return 0 if args.quiet else 1


if __name__ == "__main__":
    sys.exit(main())
