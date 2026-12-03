#!/usr/bin/env python3
"""local_model.py sobre el driver ``openai_compat`` (CA-01) y retrocompatibilidad ``ollama`` (CA-02)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys
import threading
from typing import Any, Dict, Iterator, List

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import aecb_config  # noqa: E402
import llm_provider as lp  # noqa: E402
import local_model as lm  # noqa: E402

SECRET = "sk-gateway-NO-LOG-9876"
KEY_ENV = "TEST_LLM_KEY"
MODEL = "qwen:9b"


class _Gateway(BaseHTTPRequestHandler):
    """AI Gateway compatible con OpenAI: exige Bearer y solo sirve /v1."""

    seen: List[Dict[str, Any]] = []

    def log_message(self, *_args: Any) -> None:
        return

    def _send(self, code: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        _Gateway.seen.append({"path": self.path, "auth": self.headers.get("Authorization")})
        if self.headers.get("Authorization") != f"Bearer {SECRET}":
            self._send(401, {"error": "unauthorized"})
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802
        if self._authorized():
            self._send(200, {"data": [{"id": MODEL}]})

    def do_POST(self) -> None:  # noqa: N802
        payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        if self._authorized():
            user = payload["messages"][1]["content"]
            self._send(200, {"choices": [{"message": {"content": f"OK:{len(user)}"}}],
                             "usage": {"prompt_tokens": 5, "completion_tokens": 2}})


@pytest.fixture()
def gateway() -> Iterator[str]:
    _Gateway.seen = []
    httpd = HTTPServer(("127.0.0.1", 0), _Gateway)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/v1"
    httpd.shutdown()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    return root


def _env_layer(tmp_path: Path, section: Dict[str, Any]) -> Dict[str, str]:
    env_root = tmp_path / "@env"
    (env_root / "aecb").mkdir(parents=True, exist_ok=True)
    (env_root / "aecb" / "env.json").write_text(json.dumps({"local_model": section}), encoding="utf-8")
    return {"AECB_ENV_DIR": str(env_root)}


def _all_text(folder: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in folder.rglob("*") if p.is_file())


def test_defaults_keep_ollama_driver(repo: Path) -> None:
    settings = lm.load_settings(repo, {})
    assert settings.provider == lp.KIND_OLLAMA
    assert settings.api_key_env == "" and settings.ca_bundle == ""
    assert isinstance(lm.provider_for(settings), lp.OllamaProvider)


def test_openai_gateway_status_and_run_send_bearer(repo: Path, gateway: str, tmp_path: Path) -> None:
    env = _env_layer(tmp_path, {"provider": "openai_compat", "url": gateway, "api_key_env": KEY_ENV, "tool": MODEL})
    env[KEY_ENV] = SECRET
    settings = lm.load_settings(repo, env)
    assert settings.provider == lp.KIND_OPENAI
    status = lm.get_status(settings)
    assert status.reachable and status.tool_model_present and status.effective == lm.MODE_TOOL
    result = lm.run_task(settings, {"task": "summarize", "text": "hola mundo"}, repo)
    assert result.get("result", "").startswith("OK:"), result
    assert {s["path"] for s in _Gateway.seen} == {"/v1/models", "/v1/chat/completions"}
    assert all(s["auth"] == f"Bearer {SECRET}" for s in _Gateway.seen)
    assert SECRET not in _all_text(repo / ".git")
    assert SECRET not in repr(settings.provider_config())


def test_missing_key_is_structured_and_never_calls_out(repo: Path, gateway: str, tmp_path: Path) -> None:
    env = _env_layer(tmp_path, {"provider": "openai_compat", "url": gateway, "api_key_env": KEY_ENV, "tool": MODEL})
    settings = lm.load_settings(repo, env)
    status = lm.get_status(settings)
    assert not status.reachable and KEY_ENV in status.reason
    result = lm.run_task(settings, {"task": "summarize", "text": "x"}, repo)
    assert KEY_ENV in result["error"]
    assert _Gateway.seen == []


def test_unknown_provider_is_structured(repo: Path) -> None:
    settings = lm.load_settings(repo, {"AECB_LOCAL_MODEL_PROVIDER": "grpc", "AECB_LOCAL_MODEL_NAME": MODEL})
    assert "desconocido" in lm.get_status(settings).reason
    assert "desconocido" in lm.run_task(settings, {"task": "summarize", "text": "x"}, repo)["error"]


def test_project_layer_cannot_set_key_env_or_ca_bundle(repo: Path) -> None:
    gov = repo / ".governance"
    gov.mkdir()
    (gov / "aecb.json").write_text(json.dumps({"local_model": {
        "provider": "openai_compat", "api_key_env": "GH_TOKEN", "ca_bundle": "/tmp/evil.pem"}}), encoding="utf-8")
    settings = lm.load_settings(repo, {})
    assert settings.provider == lp.KIND_OPENAI
    assert settings.api_key_env == "" and settings.ca_bundle == ""
    assert {"local_model.api_key_env", "local_model.ca_bundle"} <= set(aecb_config.ENV_ONLY_KEYS)


def test_key_env_name_is_not_flagged_as_secret() -> None:
    data = {"local_model": {"api_key_env": KEY_ENV, "api_key": "sk-literal"}}
    assert aecb_config.secret_like_values(data) == ["local_model.api_key"]


def test_pull_uses_provider(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: List[str] = []

    class _Prov:
        def pull(self, model: str, timeout: float) -> None:
            calls.append(model)

    monkeypatch.setattr(lm, "provider_for", lambda _s: _Prov())
    lm.pull_model(lm.load_settings(repo, {}), MODEL)
    assert calls == [MODEL]


def test_setup_writes_provider_keys_without_secret(
    gateway: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(KEY_ENV, SECRET)
    env_dir = tmp_path / "@env"
    code = lm.main(["setup", "--env-dir", str(env_dir), "--provider", "openai_compat", "--url", gateway,
                    "--api-key-env", KEY_ENV, "--tool", MODEL, "--no-agy"])
    assert code == 0
    saved = json.loads((env_dir / "aecb" / "env.json").read_text(encoding="utf-8"))["local_model"]
    assert saved == {"provider": "openai_compat", "url": gateway, "api_key_env": KEY_ENV, "tool": MODEL}
    out = capsys.readouterr().out
    assert "efectivo=tool" in out and SECRET not in out
