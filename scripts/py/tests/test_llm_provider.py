#!/usr/bin/env python3
"""Pruebas de llm_provider.py: drivers ``ollama`` y ``openai_compat`` contra servidores simulados."""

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

import llm_provider as lp  # noqa: E402

SECRET = "sk-test-NO-LOG-1234"
KEY_ENV = "TEST_LLM_KEY"
MODEL = "m:1b"


class _Fake(BaseHTTPRequestHandler):
    """Responde como Ollama (/api/*) o como OpenAI (/v1/*) y guarda cada petición."""

    seen: List[Dict[str, Any]] = []
    status = 200

    def log_message(self, *_args: Any) -> None:
        return

    def _send(self, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(_Fake.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _record(self, payload: Any) -> None:
        _Fake.seen.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": payload})

    def do_GET(self) -> None:  # noqa: N802
        self._record(None)
        if self.path == "/v1/models":
            self._send({"object": "list", "data": [{"id": "b"}, {"id": MODEL}]})
        else:
            self._send({"models": [{"name": MODEL}, {"name": ""}]})

    def do_POST(self) -> None:  # noqa: N802
        payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        self._record(payload)
        if self.path == "/v1/chat/completions":
            self._send({
                "choices": [{"message": {"role": "assistant", "content": " hola "}}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 3},
            })
        elif self.path == "/api/pull":
            self._send({"status": "success"})
        else:
            self._send({"message": {"content": "ok"}, "eval_count": 4, "eval_duration": 2_000_000_000})


@pytest.fixture()
def server() -> Iterator[str]:
    _Fake.seen = []
    _Fake.status = 200
    httpd = HTTPServer(("127.0.0.1", 0), _Fake)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def _cfg(url: str, kind: str = lp.KIND_OLLAMA, **extra: Any) -> lp.ProviderConfig:
    return lp.ProviderConfig(kind=kind, url=url, **extra)


# --------------------------------------------------------------------------- fábrica y validación


def test_default_kind_is_ollama() -> None:
    assert lp.ProviderConfig(url="http://x:1").kind == lp.KIND_OLLAMA
    assert isinstance(lp.make_provider(lp.ProviderConfig(url="http://x:1")), lp.OllamaProvider)


def test_make_provider_openai_and_unknown() -> None:
    assert isinstance(lp.make_provider(_cfg("http://x:1/v1", lp.KIND_OPENAI)), lp.OpenAICompatProvider)
    with pytest.raises(lp.ProviderError, match="desconocido"):
        lp.make_provider(_cfg("http://x:1", "grpc"))


@pytest.mark.parametrize("url", ["ftp://h", "file:///etc/passwd", "http://user:pw@h:1", "nada", ""])
def test_url_problem_rejects_unsafe(url: str) -> None:
    assert lp.url_problem(url)


def test_url_problem_accepts_http_and_https() -> None:
    assert lp.url_problem("http://localhost:11434") == ""
    assert lp.url_problem("https://llm.example.com/v1") == ""


def test_http_json_rejects_bad_url_without_network() -> None:
    with pytest.raises(lp.ProviderError):
        lp.http_json("file:///etc/passwd", None, 0.1)


# --------------------------------------------------------------------------- autenticación y TLS (RF-02)


def test_auth_headers_reads_only_from_environment() -> None:
    assert lp.auth_headers("", {KEY_ENV: SECRET}) == {}
    assert lp.auth_headers(KEY_ENV, {KEY_ENV: SECRET}) == {"Authorization": f"Bearer {SECRET}"}
    with pytest.raises(lp.ProviderError) as exc:
        lp.auth_headers(KEY_ENV, {})
    assert KEY_ENV in str(exc.value)


def test_auth_headers_rejects_invalid_variable_name() -> None:
    with pytest.raises(lp.ProviderError, match="variable"):
        lp.auth_headers("sk-literal-key value", {})


def test_ssl_context_default_and_missing_bundle(tmp_path: Path) -> None:
    assert lp.ssl_context("") is None
    with pytest.raises(lp.ProviderError, match="ca_bundle"):
        lp.ssl_context(str(tmp_path / "nope.pem"))


def test_ssl_context_loads_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pem = tmp_path / "ca.pem"
    pem.write_text("x", encoding="utf-8")
    seen: Dict[str, str] = {}
    monkeypatch.setattr(lp.ssl, "create_default_context", lambda cafile=None: seen.setdefault("cafile", cafile))
    assert lp.ssl_context(str(pem)) == str(pem)
    assert seen["cafile"] == str(pem)


# --------------------------------------------------------------------------- driver ollama (retrocompatible)


def test_ollama_list_models_chat_and_pull(server: str) -> None:
    prov = lp.make_provider(_cfg(server, num_ctx=4096))
    assert prov.list_models(1.0) == [MODEL]
    data = prov.chat(MODEL, "sys", "user", True, 5.0)
    assert data["message"]["content"] == "ok"
    body = _Fake.seen[-1]["body"]
    assert _Fake.seen[-1]["path"] == "/api/chat"
    assert body["think"] is False and body["stream"] is False
    assert body["options"] == {"num_ctx": 4096} and body["format"] == "json"
    prov.pull(MODEL, 5.0)
    assert _Fake.seen[-1]["path"] == "/api/pull"
    assert _Fake.seen[-1]["auth"] is None


def test_ollama_chat_without_json_omits_format(server: str) -> None:
    lp.make_provider(_cfg(server)).chat(MODEL, "s", "u", False, 5.0)
    assert "format" not in _Fake.seen[-1]["body"]


def test_ollama_pull_failure_is_structured(server: str, monkeypatch: pytest.MonkeyPatch) -> None:
    prov = lp.make_provider(_cfg(server))
    monkeypatch.setattr(lp, "http_json", lambda *_a, **_k: {"status": "error", "error": "no space"})
    with pytest.raises(lp.ProviderError, match="no space"):
        prov.pull(MODEL, 1.0)


# --------------------------------------------------------------------------- driver openai_compat (CA-01)


def test_openai_sends_bearer_to_models_and_chat(server: str) -> None:
    cfg = _cfg(f"{server}/v1", lp.KIND_OPENAI, api_key_env=KEY_ENV, environ={KEY_ENV: SECRET})
    prov = lp.make_provider(cfg)
    assert prov.list_models(1.0) == ["b", MODEL]
    data = prov.chat(MODEL, "sys", "user", True, 5.0)
    assert [s["path"] for s in _Fake.seen] == ["/v1/models", "/v1/chat/completions"]
    assert all(s["auth"] == f"Bearer {SECRET}" for s in _Fake.seen)
    body = _Fake.seen[-1]["body"]
    assert body["model"] == MODEL and body["stream"] is False
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][0] == {"role": "system", "content": "sys"}
    assert data["message"]["content"] == "hola"
    assert data["prompt_eval_count"] == 7 and data["eval_count"] == 3
    assert data["eval_duration"] > 0


def test_openai_chat_text_has_no_response_format(server: str) -> None:
    lp.make_provider(_cfg(f"{server}/v1", lp.KIND_OPENAI)).chat(MODEL, "s", "u", False, 5.0)
    assert "response_format" not in _Fake.seen[-1]["body"]
    assert _Fake.seen[-1]["auth"] is None


def test_openai_pull_is_not_supported() -> None:
    with pytest.raises(lp.ProviderError, match="pull"):
        lp.make_provider(_cfg("http://x:1/v1", lp.KIND_OPENAI)).pull(MODEL, 1.0)


def test_openai_malformed_reply_is_structured(server: str, monkeypatch: pytest.MonkeyPatch) -> None:
    prov = lp.make_provider(_cfg(f"{server}/v1", lp.KIND_OPENAI))
    monkeypatch.setattr(lp, "http_json", lambda *_a, **_k: {"choices": []})
    with pytest.raises(lp.ProviderError, match="choices"):
        prov.chat(MODEL, "s", "u", False, 1.0)
    monkeypatch.setattr(lp, "http_json", lambda *_a, **_k: {"data": "x"})
    assert prov.list_models(1.0) == []


def test_errors_never_leak_the_token(server: str) -> None:
    _Fake.status = 500
    cfg = _cfg(f"{server}/v1", lp.KIND_OPENAI, api_key_env=KEY_ENV, environ={KEY_ENV: SECRET})
    with pytest.raises(lp.ProviderError) as exc:
        lp.make_provider(cfg).list_models(1.0)
    assert SECRET not in str(exc.value) and SECRET not in repr(cfg)


def test_dead_endpoint_is_structured() -> None:
    with pytest.raises(lp.ProviderError, match="no responde"):
        lp.make_provider(_cfg("http://127.0.0.1:9")).list_models(0.5)


def test_tokens_per_second() -> None:
    assert lp.tokens_per_second({"eval_count": 4, "eval_duration": 2_000_000_000}) == 2.0
    assert lp.tokens_per_second({}) == 0.0
