#!/usr/bin/env python3
"""Pruebas unitarias de local_model_telemetry.py: sesiones .json, redacción, rotación y sink HTTP."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from typing import Any, Dict, Iterator, List, Tuple

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts" / "py"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import aagy_config  # noqa: E402
import local_model_telemetry as lmt  # noqa: E402


class _SinkHandler(BaseHTTPRequestHandler):
    received: List[Tuple[Dict[str, str], Dict[str, Any]]] = []
    status_code: int = 201
    delay_s: float = 0.0

    def log_message(self, *_args: Any) -> None:
        return

    def do_POST(self) -> None:  # noqa: N802
        if _SinkHandler.delay_s > 0:
            time.sleep(_SinkHandler.delay_s)
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        headers = {k.lower(): v for k, v in self.headers.items()}
        _SinkHandler.received.append((headers, body))
        self.send_response(_SinkHandler.status_code)
        self.send_header("Content-Type", "application/json")
        resp = b'{"ok":true}'
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)


@pytest.fixture()
def sink_server() -> Iterator[str]:
    _SinkHandler.received = []
    _SinkHandler.status_code = 201
    _SinkHandler.delay_s = 0.0
    server = HTTPServer(("127.0.0.1", 0), _SinkHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/api/v1/sessions/import"
    server.shutdown()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    return root


def _record(prompt: str = "resume esto", response: str = "resumen", private_redacted: bool = False) -> lmt.CallRecord:
    analytics = lmt.PromptAnalytics(
        duration_ms=420,
        load_ms=20,
        prompt_tokens=150,
        completion_tokens=45,
        tokens_per_s=112.5,
        truncated=False,
        ok=True,
    )
    return lmt.CallRecord(
        task="summarize",
        model="demo:12b",
        prompt=prompt,
        response=response,
        private_redacted=private_redacted,
        error="",
        analytics=analytics,
    )


def test_record_call_creates_and_accumulates_session_json(repo: Path) -> None:
    cfg = lmt.TelemetryConfig(redact_private=True, max_sessions=10)
    env = {"AAGY_LOCAL_SESSION_ID": "sess-001"}

    path = lmt.record_call(repo, cfg, _record("prompt 1", "resp 1"), env)
    assert path is not None and path.is_file()
    assert path.parent == repo / ".git" / "aagy-local" / "sessions"

    path2 = lmt.record_call(repo, cfg, _record("prompt 2", "resp 2"), env)
    assert path2 == path

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["session_id"] == "sess-001"
    assert data["source"] == "aagy-local"
    assert len(data["prompts"]) == 2
    assert data["prompts"][0]["prompt"] == "prompt 1"
    assert data["prompts"][0]["response"] == "resp 1"
    assert data["prompts"][0]["analytics"]["prompt_tokens"] == 150
    assert data["analytics"]["calls"] == 2
    assert data["analytics"]["ok"] == 2
    assert data["analytics"]["total_prompt_tokens"] == 300
    assert data["analytics"]["total_completion_tokens"] == 90


def test_record_call_redacts_private_content_and_preserves_analytics(repo: Path) -> None:
    cfg = lmt.TelemetryConfig(redact_private=True, max_sessions=10)
    path = lmt.record_call(
        repo,
        cfg,
        _record("API_KEY=supersecreto", "contiene secreto", private_redacted=True),
        {"AAGY_LOCAL_SESSION_ID": "sess-priv"},
    )
    assert path is not None
    raw = path.read_text(encoding="utf-8")
    assert "supersecreto" not in raw
    assert "contiene secreto" not in raw
    data = json.loads(raw)
    entry = data["prompts"][0]
    assert entry["private_redacted"] is True
    assert entry["prompt"] == lmt.REDACTED_MARKER
    assert entry["response"] == lmt.REDACTED_MARKER
    assert entry["analytics"]["prompt_tokens"] == 150
    assert entry["analytics"]["completion_tokens"] == 45


def test_rotate_sessions_limits_files(repo: Path) -> None:
    cfg = lmt.TelemetryConfig(redact_private=True, max_sessions=2)
    for idx in range(4):
        p = lmt.record_call(repo, cfg, _record(), {"AAGY_LOCAL_SESSION_ID": f"s-{idx}"})
        assert p is not None
        os.utime(p, (1000 + idx * 10, 1000 + idx * 10))
    lmt.rotate_sessions(lmt.sessions_dir(repo), 2)
    remaining = sorted(p.name for p in lmt.sessions_dir(repo).glob("*.json"))
    assert remaining == ["s-2.json", "s-3.json"]


def test_session_sink_pushes_import_payload_with_bearer_token(repo: Path, sink_server: str) -> None:
    sink = lmt.SessionSinkConfig(enabled=True, url=sink_server, token_env="SINK_TOKEN", timeout_s=3.0, source="aagy-local")
    cfg = lmt.TelemetryConfig(redact_private=True, max_sessions=10, sink=sink)
    env = {"AAGY_LOCAL_SESSION_ID": "sess-sink", "SINK_TOKEN": "tok-123"}

    path = lmt.record_call(repo, cfg, _record("hola", "mundo"), env)
    assert path is not None and len(_SinkHandler.received) == 1
    headers, payload = _SinkHandler.received[0]
    assert headers.get("authorization") == "Bearer tok-123"
    assert payload["sessionId"] == "sess-sink"
    assert payload["source"] == "aagy-local"
    raw_inner = json.loads(payload["rawJson"])
    assert raw_inner["prompts"][0]["response"] == "mundo"


def test_session_sink_is_fail_open_on_error_and_unreachable(repo: Path, sink_server: str) -> None:
    _SinkHandler.status_code = 500
    sink_err = lmt.SessionSinkConfig(enabled=True, url=sink_server, timeout_s=2.0)
    path = lmt.record_call(
        repo,
        lmt.TelemetryConfig(sink=sink_err),
        _record(),
        {"AAGY_LOCAL_SESSION_ID": "sess-fail"},
    )
    assert path is not None and path.is_file()
    assert lmt.push_session_sink(path, sink_err, {}) is False

    dead = lmt.SessionSinkConfig(enabled=True, url="http://127.0.0.1:9/import", timeout_s=2.0)
    assert lmt.push_session_sink(path, dead, {}) is False

    gov = repo / ".governance"
    gov.mkdir()
    (gov / "aagy.json").write_text(
        json.dumps({"local_model": {"session_sink": {"enabled": True, "url": "http://127.0.0.1:9/import"}}}),
        encoding="utf-8",
    )
    assert lmt.main(["--flush", "--root", str(repo), "--quiet"]) == 0


def test_load_telemetry_config_clamps_timeout(repo: Path) -> None:
    gov = repo / ".governance"
    gov.mkdir()
    (gov / "aagy.json").write_text(
        json.dumps({
            "local_model": {
                "log_redact_private": False,
                "session_log_max_files": 12,
                "session_sink": {"enabled": True, "url": "http://localhost:8080/import", "timeout_s": 99},
            }
        }),
        encoding="utf-8",
    )
    cfg = aagy_config.load(repo, {})
    tel = lmt.load_telemetry_config(cfg)
    assert tel.redact_private is False
    assert tel.max_sessions == 12
    assert tel.sink.enabled is True
    assert tel.sink.timeout_s == lmt.MAX_SINK_TIMEOUT_S


def test_record_call_concurrent_threads_no_lost_prompts(repo: Path) -> None:
    cfg = lmt.TelemetryConfig(redact_private=True, max_sessions=10)
    env = {"AAGY_LOCAL_SESSION_ID": "sess-threads"}
    errors: List[BaseException] = []

    def worker(tid: int) -> None:
        try:
            for step in range(4):
                lmt.record_call(repo, cfg, _record(f"p-{tid}-{step}", f"r-{tid}-{step}"), env)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    sess_file = lmt.sessions_dir(repo) / "sess-threads.json"
    data = json.loads(sess_file.read_text(encoding="utf-8"))
    assert len(data["prompts"]) == 32
    assert data["analytics"]["calls"] == 32
    assert [p["id"] for p in data["prompts"]] == list(range(1, 33))
    assert [p.name for p in sess_file.parent.iterdir()] == ["sess-threads.json"]


def test_record_call_concurrent_processes_and_usage_jsonl(repo: Path) -> None:
    worker_code = (
        "import os, sys; from pathlib import Path; "
        f"sys.path.insert(0, {str(_SCRIPTS_DIR)!r}); "
        "import local_model_telemetry as lmt; "
        f"repo = Path({str(repo)!r}); "
        "cfg = lmt.TelemetryConfig(redact_private=True, max_sessions=10); "
        "env = {'AAGY_LOCAL_SESSION_ID': 'sess-procs'}; "
        "a = lmt.PromptAnalytics(100, 10, 20, 5, 50.0, False, True); "
        "pid = os.getpid(); "
        "\nfor idx in range(5):\n"
        "    rec = lmt.CallRecord('summarize', 'demo:9b', f'p-{pid}-{idx}', f'r-{pid}-{idx}', False, '', a)\n"
        "    assert lmt.record_call(repo, cfg, rec, env) is not None\n"
        "    lmt.record_usage({'model': 'demo:9b', 'duration_ms': 100, 'result': 'ok'}, 'summarize', repo)\n"
    )
    procs = [subprocess.Popen([sys.executable, "-c", worker_code]) for _ in range(4)]
    assert [p.wait(timeout=30) for p in procs] == [0, 0, 0, 0]

    sess_file = lmt.sessions_dir(repo) / "sess-procs.json"
    data = json.loads(sess_file.read_text(encoding="utf-8"))
    assert len(data["prompts"]) == 20
    assert data["analytics"]["calls"] == 20
    assert lmt.usage_summary(repo)["calls"] == 20
    assert [p.name for p in sess_file.parent.iterdir()] == ["sess-procs.json"]


def test_record_call_caps_prompts_per_session(repo: Path) -> None:
    cfg = lmt.TelemetryConfig(redact_private=True, max_sessions=10, max_prompts=5)
    env = {"AAGY_LOCAL_SESSION_ID": "sess-cap"}
    for idx in range(8):
        path = lmt.record_call(repo, cfg, _record(f"prompt-{idx}", f"resp-{idx}"), env)
        assert path is not None

    data = json.loads((lmt.sessions_dir(repo) / "sess-cap.json").read_text(encoding="utf-8"))
    assert len(data["prompts"]) == 5
    assert [p["id"] for p in data["prompts"]] == [4, 5, 6, 7, 8]
    assert [p["prompt"] for p in data["prompts"]] == [f"prompt-{i}" for i in range(3, 8)]
    assert data["analytics"]["calls"] == 5


def test_usage_jsonl_concurrent_and_rotation(repo: Path) -> None:
    errors: List[BaseException] = []

    def worker(tid: int) -> None:
        try:
            for idx in range(6):
                lmt.record_usage(
                    {"model": f"m-{tid}", "duration_ms": 50 + idx, "result": "ok"},
                    "summarize",
                    repo,
                    max_lines=12,
                )
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    log = lmt.usage_log_path(repo)
    assert log is not None and log.is_file()
    lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert 1 <= len(lines) <= 12
    assert lmt.usage_summary(repo)["calls"] == len(lines)
