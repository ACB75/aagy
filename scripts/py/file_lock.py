#!/usr/bin/env python3
"""
Bloqueo de ficheros portable (Windows + POSIX) y escritura atómica (file_lock.py).

Centraliza la exclusión mutua entre hilos (threading.Lock) y entre procesos
(os.O_CREAT | os.O_EXCL), la escritura atómica con temporales únicos
(NamedTemporaryFile + os.replace) y el append JSONL acotado con rotación.
Solo stdlib de Python; se espeja en aagy-ecc/scripts/py/ mediante sync_aagy_ecc.py.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import tempfile
import threading
import time
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional

logger = logging.getLogger("file-lock")

ENCODING = "utf-8"
DEFAULT_WAIT_S = 10.0
DEFAULT_STALE_S = 60.0
POLL_INTERVAL_S = 0.015
REPLACE_RETRIES = 10
REPLACE_RETRY_S = 0.01
PERM_RETRIES_NO_FILE = 4

_THREAD_LOCKS: Dict[str, threading.Lock] = {}
_ATOMIC_WRITE_LOCKS: Dict[str, threading.Lock] = {}
_REGISTRY_GUARD = threading.Lock()


def default_lock_path(path: Path) -> Path:
    """Ruta de lock hermana junto al fichero protegido."""
    return path.with_name(f"{path.name}.lock")


def _lock_key(lock_path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(lock_path)))


def _get_lock_from(registry: Dict[str, threading.Lock], path: Path) -> threading.Lock:
    key = _lock_key(path)
    with _REGISTRY_GUARD:
        lock = registry.get(key)
        if lock is None:
            lock = threading.Lock()
            registry[key] = lock
        return lock


def _thread_lock_for(lock_path: Path) -> threading.Lock:
    return _get_lock_from(_THREAD_LOCKS, lock_path)


def _atomic_lock_for(path: Path) -> threading.Lock:
    return _get_lock_from(_ATOMIC_WRITE_LOCKS, path)


def _remove_quietly(path: Path) -> None:
    """Borra un fichero ignorando errores si otro proceso ya lo retiró."""
    try:
        path.unlink()
    except OSError as exc:
        logger.debug("No se pudo borrar %s: %s", path, exc)


def _break_stale_lock(lock_path: Path, stale_seconds: float) -> bool:
    if stale_seconds <= 0:
        return False
    try:
        age = time.time() - lock_path.stat().st_mtime
    except OSError:
        return False
    if age > stale_seconds:
        _remove_quietly(lock_path)
        return True
    return False


def _timeout_exc(lock_path: Path, on_timeout: Optional[Callable[[Path], Exception]]) -> Exception:
    if on_timeout is not None:
        return on_timeout(lock_path)
    return TimeoutError(f"Tiempo de espera agotado al adquirir lock: {lock_path}")


def _acquire_excl(
    lock_path: Path,
    wait_seconds: float,
    stale_seconds: float,
    on_timeout: Optional[Callable[[Path], Exception]],
) -> None:
    deadline = time.monotonic() + max(0.05, wait_seconds)
    perm_misses = 0
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            stamp = f"{os.getpid()} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n"
            try:
                os.write(fd, stamp.encode(ENCODING))
            finally:
                os.close(fd)
            return
        except FileExistsError:
            perm_misses = 0
            _break_stale_lock(lock_path, stale_seconds)
        except PermissionError:
            if not lock_path.exists():
                perm_misses += 1
                if perm_misses >= PERM_RETRIES_NO_FILE:
                    raise
            else:
                _break_stale_lock(lock_path, stale_seconds)
        if time.monotonic() > deadline:
            raise _timeout_exc(lock_path, on_timeout)
        time.sleep(POLL_INTERVAL_S)


@contextmanager
def file_lock(
    lock_path: Path,
    wait_seconds: float = DEFAULT_WAIT_S,
    stale_seconds: float = DEFAULT_STALE_S,
    on_timeout: Optional[Callable[[Path], Exception]] = None,
) -> Iterator[None]:
    """Lock exclusivo por hilo y por proceso (O_EXCL), portable a Windows y POSIX."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    tlock = _thread_lock_for(lock_path)
    if not tlock.acquire(timeout=max(0.05, wait_seconds)):
        raise _timeout_exc(lock_path, on_timeout)
    try:
        _acquire_excl(lock_path, wait_seconds, stale_seconds, on_timeout)
        try:
            yield
        finally:
            _remove_quietly(lock_path)
    finally:
        tlock.release()


def _replace_with_retry(src: Path, dst: Path) -> None:
    for attempt in range(REPLACE_RETRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if os.name != "nt" or attempt + 1 >= REPLACE_RETRIES:
                raise
            time.sleep(REPLACE_RETRY_S * (attempt + 1))


def read_text_retry(path: Path, encoding: str = ENCODING, errors: str = "strict") -> str:
    """Lee un fichero tolerando PermissionError transitorio de Windows durante os.replace."""
    for attempt in range(REPLACE_RETRIES):
        try:
            return path.read_text(encoding=encoding, errors=errors)
        except PermissionError:
            if os.name != "nt" or attempt + 1 >= REPLACE_RETRIES:
                raise
            time.sleep(REPLACE_RETRY_S * (attempt + 1))
    return path.read_text(encoding=encoding, errors=errors)


def write_text_atomic(path: Path, text: str, encoding: str = ENCODING) -> None:
    """Escribe ``text`` en un temporal único del mismo directorio y reemplaza atómicamente."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
            newline="\n",
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(text)
            handle.flush()
        with _atomic_lock_for(path):
            _replace_with_retry(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            _remove_quietly(tmp_path)


def _rotate_jsonl_unlocked(path: Path, max_lines: int, keep_lines: int) -> None:
    lines: List[str] = [ln for ln in path.read_text(encoding=ENCODING, errors="replace").splitlines() if ln.strip()]
    if len(lines) <= max_lines:
        return
    retain = keep_lines if 0 < keep_lines <= max_lines else max(1, max_lines)
    write_text_atomic(path, "\n".join(lines[-retain:]) + "\n")


def append_jsonl_locked(
    path: Path,
    row: Mapping[str, Any],
    lock_path: Optional[Path] = None,
    max_lines: int = 0,
    keep_lines: int = 0,
    wait_seconds: float = DEFAULT_WAIT_S,
) -> None:
    """Añade una línea JSON bajo lock exclusivo y rota si supera ``max_lines``."""
    target_lock = lock_path or default_lock_path(path)
    line = json.dumps(row, ensure_ascii=False) + "\n"
    with file_lock(target_lock, wait_seconds=wait_seconds):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding=ENCODING, newline="\n") as handle:
            handle.write(line)
            handle.flush()
        if max_lines > 0:
            _rotate_jsonl_unlocked(path, max_lines, keep_lines)
