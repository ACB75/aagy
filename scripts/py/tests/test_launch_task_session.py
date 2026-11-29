#!/usr/bin/env python3
"""Pruebas unitarias de launch_task_session.py (TDD)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
from unittest import mock

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts" / "py"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import aagy_config as cfg  # noqa: E402
import launch_task_session as lts  # noqa: E402


def _write_json(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_resolve_user_model_priority_and_fallbacks(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    env_root = tmp_path / "@env"
    _write_json(env_root / "aagy" / "env.json", {"session": {"default_model": "flash"}})

    # 1. Capa entorno
    model, source = lts.resolve_user_model(start=repo, environ={cfg.ENV_DIR_VAR: str(env_root)})
    assert (model, source) == ("flash", cfg.LAYER_ENV)

    # 2. Capa proyecto gana a entorno
    _write_json(repo / ".governance" / "aagy.json", {"session": {"default_model": "pro"}})
    model, source = lts.resolve_user_model(start=repo, environ={cfg.ENV_DIR_VAR: str(env_root)})
    assert (model, source) == ("pro", cfg.LAYER_PROJECT)

    # 3. Variable de entorno gana a proyecto
    model, source = lts.resolve_user_model(
        start=repo,
        environ={cfg.ENV_DIR_VAR: str(env_root), "AAGY_SESSION_DEFAULT_MODEL": "flash_lite"},
    )
    assert (model, source) == ("flash_lite", cfg.LAYER_VAR)


def test_resolve_user_model_fallback_to_current_or_default(tmp_path: Path):
    (tmp_path / ".git").mkdir()
    assert lts.resolve_user_model(start=tmp_path, environ={}, current_model="pro") == ("pro", lts.SOURCE_CURRENT)
    assert lts.resolve_user_model(start=tmp_path, environ={}) == (lts.DEFAULT_MODEL, cfg.LAYER_DEFAULT)


def test_recommend_model_heuristics():
    assert lts.recommend_model({"id": "fix-typo-readme", "title": "Fix typo in README docs"})[0] == "flash_lite"
    assert lts.recommend_model({"id": "arch-auth", "title": "Refactor security auth migration"})[0] == "pro"
    assert lts.recommend_model({"id": "add-endpoint", "title": "Add health endpoint"})[0] == "flash"
    assert lts.recommend_model({"id": "x", "title": "y", "recommended_model": "pro"})[0] == "pro"


def test_select_model_uses_user_unless_recommended_accepted():
    assert lts.select_model("pro", "flash", accept_recommended=False) == "pro"
    assert lts.select_model("pro", "flash", accept_recommended=True) == "flash"


def test_build_conversation_payload_includes_context_and_project():
    task = {"id": "task-12", "title": "Implementar login", "branch": "feat/api/task-12", "issue": 42, "epic": "auth"}
    payload = lts.build_conversation_payload(
        task,
        repo_path="c:/Workspace/projects/api",
        model="pro",
        project_id="proj-123",
        handoff_note="Falta añadir tests de integración.",
    )
    assert payload["model"] == "pro"
    assert payload["projectId"] == "proj-123"
    assert "task-12" in payload["title"]
    assert "aagy-task" in payload["tags"]
    prompt_text = payload["prompt"][0]["text"]
    assert "task-12" in prompt_text
    assert "c:/Workspace/projects/api" in prompt_text
    assert "feat/api/task-12" in prompt_text
    assert "Falta añadir tests de integración." in prompt_text


def test_create_conversation_requires_env_vars():
    with pytest.raises(lts.SessionLaunchError, match="ANTIGRAVITY_LS_ADDRESS"):
        lts.create_conversation({"model": "flash"}, environ={})
    with pytest.raises(lts.SessionLaunchError, match="ANTIGRAVITY_CSRF_TOKEN"):
        lts.create_conversation({"model": "flash"}, environ={"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:9999"})


def test_create_conversation_posts_expected_headers_and_body():
    captured = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"conversation": {"conversationId": "conv-abc"}}).encode("utf-8")

    def fake_urlopen(req, timeout=5.0):
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        captured["body"] = json.loads(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _Resp()

    res = lts.create_conversation(
        {"model": "pro", "title": "Demo"},
        environ={"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:4321", "ANTIGRAVITY_CSRF_TOKEN": "tok-xyz"},
        opener=fake_urlopen,
    )
    assert res["conversation"]["conversationId"] == "conv-abc"
    assert captured["url"] == "http://127.0.0.1:4321/product.v1.ConversationService/CreateConversation"
    assert captured["headers"]["connect-protocol-version"] == "1"
    assert captured["headers"]["x-antigravity-csrf-token"] == "tok-xyz"
    assert captured["body"]["model"] == "pro"


def test_cli_dry_run_outputs_decision_and_payload(tmp_path: Path, capsys):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    _write_json(repo / ".governance" / "aagy.json", {"session": {"default_model": "pro"}})
    task_file = tmp_path / "task.json"
    _write_json(task_file, {"id": "t-1", "title": "Fix typo in docs"})

    rc = lts.main(["--task-json", str(task_file), "--repo", str(repo), "--dry-run", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["user_model"] == "pro"
    assert out["recommended_model"] == "flash_lite"
    assert out["selected_model"] == "pro"
    assert out["payload"]["model"] == "pro"
