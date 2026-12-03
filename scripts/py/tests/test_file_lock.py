#!/usr/bin/env python3
"""Pruebas unitarias y de concurrencia para file_lock.py (hilos y procesos)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from typing import List

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts" / "py"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import file_lock as flock  # noqa: E402


def test_file_lock_serializes_threads(tmp_path: Path) -> None:
    lock = tmp_path / "shared.lock"
    counter = tmp_path / "counter.txt"
    counter.write_text("0", encoding="utf-8")
    errors: List[BaseException] = []

    def worker() -> None:
        try:
            for _ in range(5):
                with flock.file_lock(lock):
                    val = int(counter.read_text(encoding="utf-8"))
                    time.sleep(0.002)
                    counter.write_text(str(val + 1), encoding="utf-8")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert int(counter.read_text(encoding="utf-8")) == 40
    assert not lock.exists()


def test_file_lock_serializes_subprocesses(tmp_path: Path) -> None:
    lock = tmp_path / "proc.lock"
    counter = tmp_path / "counter.txt"
    counter.write_text("0", encoding="utf-8")
    code = (
        "import sys, time; from pathlib import Path; "
        f"sys.path.insert(0, {str(_SCRIPTS_DIR)!r}); "
        "import file_lock as flock; "
        f"lock = Path({str(lock)!r}); counter = Path({str(counter)!r}); "
        "\nfor _ in range(5):\n"
        "    with flock.file_lock(lock):\n"
        "        val = int(counter.read_text(encoding='utf-8'))\n"
        "        time.sleep(0.005)\n"
        "        counter.write_text(str(val + 1), encoding='utf-8')\n"
    )
    procs = [subprocess.Popen([sys.executable, "-c", code]) for _ in range(4)]
    codes = [p.wait(timeout=30) for p in procs]
    assert codes == [0, 0, 0, 0]
    assert int(counter.read_text(encoding="utf-8")) == 20
    assert not lock.exists()


def test_file_lock_breaks_stale_and_times_out_active(tmp_path: Path) -> None:
    lock = tmp_path / "stale.lock"
    lock.write_text("99999 stale", encoding="utf-8")
    old = time.time() - 120
    os.utime(lock, (old, old))

    with flock.file_lock(lock, wait_seconds=1.0, stale_seconds=10.0):
        assert lock.is_file()
    assert not lock.exists()

    lock.write_text("99999 fresh", encoding="utf-8")
    with pytest.raises(RuntimeError, match="custom"):
        with flock.file_lock(
            lock,
            wait_seconds=0.15,
            stale_seconds=60.0,
            on_timeout=lambda p: RuntimeError(f"custom: {p.name}"),
        ):
            pass


def test_write_text_atomic_concurrent_threads_no_leftovers(tmp_path: Path) -> None:
    target = tmp_path / "data.json"
    errors: List[BaseException] = []

    def writer(idx: int) -> None:
        try:
            for step in range(8):
                flock.write_text_atomic(target, json.dumps({"writer": idx, "step": step}) + "\n")
                raw = flock.read_text_retry(target, encoding="utf-8")
                parsed = json.loads(raw)
                assert "writer" in parsed and "step" in parsed
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert [p.name for p in tmp_path.iterdir()] == ["data.json"]


def test_append_jsonl_locked_concurrent_and_rotates(tmp_path: Path) -> None:
    log = tmp_path / "events.jsonl"
    errors: List[BaseException] = []

    def writer(tid: int) -> None:
        try:
            for seq in range(6):
                flock.append_jsonl_locked(log, {"tid": tid, "seq": seq}, max_lines=15, keep_lines=10)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    lines = log.read_text(encoding="utf-8").splitlines()
    assert 1 <= len(lines) <= 15
    parsed = [json.loads(line) for line in lines]
    assert all("tid" in row and "seq" in row for row in parsed)
    assert [p.name for p in tmp_path.iterdir()] == ["events.jsonl"]
