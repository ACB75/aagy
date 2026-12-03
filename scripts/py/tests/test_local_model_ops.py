#!/usr/bin/env python3
"""Pruebas de DOC-16, bench, registro de uso y guarda de ficheros privados del modelo local."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts" / "py"
for folder in (_SCRIPTS_DIR, Path(__file__).resolve().parent):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import local_model as lm  # noqa: E402
import local_model_ops as ops  # noqa: E402
import local_private_guard as guard  # noqa: E402
from test_local_model import MODEL, _dead_url, _env, ollama, repo  # noqa: E402,F401


def _private_repo(repo_dir: Path) -> Path:
    gov = repo_dir / ".governance"
    gov.mkdir(exist_ok=True)
    (gov / "aecb.json").write_text(json.dumps({"local_model": {"private_globs": ["secrets/**"]}}), encoding="utf-8")
    return repo_dir


def test_doctor_skip_when_off_or_auto_without_ollama(repo: Path) -> None:
    assert ops.doctor_findings(repo, None, _env(_dead_url(), AECB_LOCAL_MODEL="off"))[0] == ops.STATUS_SKIP
    assert ops.doctor_findings(repo, None, _env(_dead_url()))[0] == ops.STATUS_SKIP


def test_doctor_fail_when_forced_without_ollama(repo: Path) -> None:
    assert ops.doctor_findings(repo, None, _env(_dead_url(), AECB_LOCAL_MODEL="tool"))[0] == ops.STATUS_FAIL


def test_doctor_warns_missing_model_and_registration(repo: Path, ollama: str) -> None:
    status, message, _evidence, missing = ops.doctor_findings(repo, False, _env(ollama, AECB_LOCAL_MODEL_NAME="other"))
    assert status == ops.STATUS_WARN and missing == ["other"] and "sin descargar" in message
    assert ops.pull_argv("other") == ["ollama", "pull", "other"]


def test_doctor_warns_unmeasured_then_passes(repo: Path, ollama: str) -> None:
    status, message, _e, _m = ops.doctor_findings(repo, True, _env(ollama))
    assert status == ops.STATUS_WARN and "sin medir" in message
    (repo / "a.py").write_text("print('x')\n", encoding="utf-8")
    settings = lm.load_settings(repo, _env(ollama))
    ops.save_bench([ops.bench_model(settings, MODEL, repo)], ops.bench_path(settings, repo))
    assert ops.doctor_findings(repo, True, _env(ollama))[0] == ops.STATUS_PASS


def test_bench_file_shape(repo: Path, ollama: str) -> None:
    (repo / "b.md").write_text("# t\n", encoding="utf-8")
    row = ops.bench_model(lm.load_settings(repo, _env(ollama)), MODEL, repo)
    assert row["model"] == MODEL and row["samples"] == 1 and 0.0 <= row["accuracy"] <= 1.0


def test_usage_log_has_no_content(repo: Path, ollama: str) -> None:
    lm.run_task(lm.load_settings(repo, _env(ollama)), {"task": "complete", "text": "texto secreto"}, repo)
    log = lm.usage_log_path(repo)
    assert log is not None and log.is_file()
    row = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert row["task"] == "complete" and row["ok"] is True and "secreto" not in log.read_text(encoding="utf-8")
    assert lm.usage_summary(repo)["calls"] == 1


def _claude(path: str, cwd: Path, tool: str = "Read") -> Dict[str, Any]:
    return {"tool_name": tool, "tool_input": {"file_path": path}, "cwd": str(cwd)}


def test_guard_asks_in_claude_for_private(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AECB_OLLAMA_URL", _dead_url())
    _private_repo(repo)
    out = guard.handle(_claude("secrets/a.txt", repo), guard.FMT_CLAUDE)
    assert out["hookSpecificOutput"]["permissionDecision"] == "ask"
    assert guard.handle(_claude("src/a.py", repo), guard.FMT_CLAUDE) == {}
    assert guard.handle(_claude("secrets/a.txt", repo, "Bash"), guard.FMT_CLAUDE) == {}


def test_guard_denies_in_agy_for_private(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AECB_OLLAMA_URL", _dead_url())
    _private_repo(repo)
    payload = {"toolCall": {"args": {"AbsolutePath": str(repo / "secrets" / "a.txt")}}, "cwd": str(repo)}
    assert guard.handle(payload, guard.FMT_AGY)["decision"] == "force_ask"
    payload["toolCall"]["args"]["AbsolutePath"] = str(repo / "README.md")
    assert guard.handle(payload, guard.FMT_AGY) == {"decision": "allow"}


def test_guard_noop_without_globs(repo: Path) -> None:
    assert guard.handle(_claude("secrets/a.txt", repo), guard.FMT_CLAUDE) == {}


def test_only_env_and_argv(repo: Path) -> None:
    import local_model_only as only

    settings = lm.load_settings(repo, {"AECB_LOCAL_AGENT_MODEL": "agent:9b", "AECB_OLLAMA_URL": "http://h:1"})
    env = only.claude_env(settings, {"PATH": "x"})
    assert env["ANTHROPIC_BASE_URL"] == "http://h:1" and env["ANTHROPIC_API_KEY"] == ""
    assert env["ANTHROPIC_AUTH_TOKEN"] == "ollama" and env["AECB_LOCAL_MODEL"] == "only" and env["PATH"] == "x"
    assert only.claude_argv(settings, ["-p", "hola"]) == ["claude", "--model", "agent:9b", "-p", "hola"]


def test_only_context_warning() -> None:
    import local_model_only as only

    assert "64k" in only.context_warning({})
    assert "menor" in only.context_warning({"OLLAMA_CONTEXT_LENGTH": "8192"})
    assert only.context_warning({"OLLAMA_CONTEXT_LENGTH": "65536"}) == ""


def test_only_preflight_and_agy_without_sdk(repo: Path, ollama: str, monkeypatch: pytest.MonkeyPatch) -> None:
    import local_model_only as only

    no_model = lm.load_settings(repo, _env(ollama))
    assert "local_model.only" in only._preflight(no_model)
    assert only.run_claude(no_model, [], {}) == 1
    settings = lm.load_settings(repo, _env(ollama, AECB_LOCAL_AGENT_MODEL="nope"))
    assert "ollama pull nope" in only._preflight(settings)
    monkeypatch.setitem(sys.modules, "google.antigravity", None)
    assert only.run_agy(settings) == 1


def test_session_start_only_mode(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    hooks = _REPO_ROOT / "aecb-claude" / "scripts" / "hooks"
    if str(hooks) not in sys.path:
        sys.path.insert(0, str(hooks))
    import session_start_rules as ssr

    monkeypatch.setenv("AECB_LOCAL_MODEL", "only")
    monkeypatch.setattr(ssr, "read_hook_input", lambda: {})
    assert ssr.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert "MODO SOLO LOCAL" in out["hookSpecificOutput"]["additionalContext"]


def test_guard_covers_read_file_notebook_edit_and_block_policy(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AECB_OLLAMA_URL", _dead_url())
    _private_repo(repo)

    # read_file en Antigravity usa Path
    agy_read = {"toolCall": {"args": {"Path": str(repo / "secrets" / "a.txt")}}, "cwd": str(repo)}
    assert guard.handle(agy_read, guard.FMT_AGY)["decision"] == "force_ask"

    # NotebookEdit en Claude Code
    nb_claude = {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": "secrets/nb.ipynb"}, "cwd": str(repo)}
    assert guard.handle(nb_claude, guard.FMT_CLAUDE)["hookSpecificOutput"]["permissionDecision"] == "ask"

    # Política block -> deny en ambos formatos
    (repo / ".governance" / "aecb.json").write_text(
        json.dumps({"local_model": {"private_globs": ["secrets/**"], "private_policy": "block"}}),
        encoding="utf-8",
    )
    assert guard.handle(agy_read, guard.FMT_AGY)["decision"] == "deny"
    assert guard.handle(nb_claude, guard.FMT_CLAUDE)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_doctor_validates_session_sink_and_reports_sessions(repo: Path, ollama: str) -> None:
    (repo / "a.py").write_text("print('x')\n", encoding="utf-8")
    settings = lm.load_settings(repo, _env(ollama))
    ops.save_bench([ops.bench_model(settings, MODEL, repo)], ops.bench_path(settings, repo))

    env_json = repo.parent / "@env" / "aecb" / "env.json"
    env_json.parent.mkdir(parents=True, exist_ok=True)
    env = _env(ollama, AECB_ENV_DIR=str(env_json.parent.parent))
    env_json.write_text(
        json.dumps({"local_model": {"session_sink": {"enabled": True, "url": "ftp://bad"}}}),
        encoding="utf-8",
    )
    status, message, _e, _m = ops.doctor_findings(repo, True, env)
    assert status == ops.STATUS_WARN and "session_sink" in message

    env_json.write_text(
        json.dumps({"local_model": {"session_sink": {"enabled": True, "url": "http://127.0.0.1:8080/import"}}}),
        encoding="utf-8",
    )
    status_ok, _m_ok, evidence, _miss = ops.doctor_findings(repo, True, env)
    assert status_ok == ops.STATUS_PASS
    assert any("Sesiones .json" in line for line in evidence)


def test_session_start_warns_broken_env_dir(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hooks = _REPO_ROOT / "aecb-claude" / "scripts" / "hooks"
    if str(hooks) not in sys.path:
        sys.path.insert(0, str(hooks))
    import session_start_rules as ssr

    monkeypatch.setenv("AECB_ENV_DIR", str(tmp_path / "no-existe"))
    notice = ssr.local_model_notice(str(repo))
    assert "AECB_ENV_DIR" in notice and "\n" not in notice


def test_run_task_writes_redacted_session_json_and_usage_jsonl(repo: Path, ollama: str) -> None:
    _private_repo(repo)
    secret_file = repo / "secrets" / "cred.txt"
    secret_file.parent.mkdir(parents=True)
    secret_file.write_text("secreto-super-confidencial", encoding="utf-8")

    settings = lm.load_settings(repo, _env(ollama, AECB_LOCAL_SESSION_ID="sess-integ"))
    res = lm.run_task(settings, {"task": "summarize", "paths": ["secrets/cred.txt"]}, repo)
    assert "error" not in res
    assert lm.usage_summary(repo)["calls"] == 1
    session_file = repo / ".git" / "aecb-local" / "sessions" / "sess-integ.json"
    assert session_file.is_file()
    raw = session_file.read_text(encoding="utf-8")
    assert "secreto-super-confidencial" not in raw
    data = json.loads(raw)
    assert data["prompts"][0]["private_redacted"] is True


def test_guard_covers_grep_and_shell_reads_141(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#141: Grep sobre una carpeta con privados y comandos de shell que los nombran también preguntan."""
    monkeypatch.setenv("AECB_OLLAMA_URL", _dead_url())
    _private_repo(repo)
    (repo / "secrets").mkdir()
    (repo / "secrets" / "a.txt").write_text("clave", encoding="utf-8")
    (repo / "src").mkdir()
    grep = {"tool_name": "Grep", "tool_input": {"pattern": "clave", "path": str(repo)}, "cwd": str(repo)}
    assert guard.handle(grep, guard.FMT_CLAUDE)["hookSpecificOutput"]["permissionDecision"] == "ask"
    grep["tool_input"]["path"] = str(repo / "src")
    assert guard.handle(grep, guard.FMT_CLAUDE) == {}
    bash = {"tool_name": "Bash", "tool_input": {"command": "cat secrets/a.txt | head -1"}, "cwd": str(repo)}
    assert guard.handle(bash, guard.FMT_CLAUDE)["hookSpecificOutput"]["permissionDecision"] == "ask"
    bash["tool_input"]["command"] = "rg clave ."
    assert guard.handle(bash, guard.FMT_CLAUDE)["hookSpecificOutput"]["permissionDecision"] == "ask"
    bash["tool_input"]["command"] = "ls src && cat README.md"
    assert guard.handle(bash, guard.FMT_CLAUDE) == {}
    agy = {"toolCall": {"args": {"CommandLine": "type secrets\\a.txt"}}, "cwd": str(repo)}
    assert guard.handle(agy, guard.FMT_AGY)["decision"] == "force_ask"
    agy = {"toolCall": {"args": {"SearchPath": str(repo)}}, "cwd": str(repo)}
    assert guard.handle(agy, guard.FMT_AGY)["decision"] == "force_ask"


def test_guard_glob_without_prefix_walks_folder(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AECB_OLLAMA_URL", _dead_url())
    gov = repo / ".governance"
    gov.mkdir(exist_ok=True)
    (gov / "aecb.json").write_text(json.dumps({"local_model": {"private_globs": ["**/*.pem"]}}), encoding="utf-8")
    (repo / "keys").mkdir()
    (repo / "keys" / "k.pem").write_text("x", encoding="utf-8")
    (repo / "src").mkdir()
    grep = {"tool_name": "Grep", "tool_input": {"pattern": "x"}, "cwd": str(repo)}
    assert guard.handle(grep, guard.FMT_CLAUDE)["hookSpecificOutput"]["permissionDecision"] == "ask"
    grep["tool_input"]["path"] = str(repo / "src")
    assert guard.handle(grep, guard.FMT_CLAUDE) == {}
