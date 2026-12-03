"""Tests unitarios de local_model.code y tareas code_* con prompts (aagy-local)."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import local_model as lm  # noqa: E402
import local_model_mcp as mcp  # noqa: E402


def _settings(**overrides) -> lm.Settings:
    base = dict(
        mode=lm.MODE_TOOL,
        url="http://localhost:11434",
        tool_model="tool-m:latest",
        only_model="only-m:latest",
        fim_model="",
        num_ctx=8192,
        timeout_s=30.0,
        tasks=lm.merge_tasks(None),
        private_globs=("secrets/**",),
        project_file=None,
        code_model="code-m:latest",
        strict_code_model=False,
    )
    base.update(overrides)
    return lm.Settings(**base)


def test_code_gen_and_code_prompt_work_without_source_using_code_model(tmp_path, monkeypatch):
    seen = []

    def fake_chat_raw(settings, system, user, json_format, model=""):
        seen.append((model, system, user))
        return {"message": {"content": "def add(a: int, b: int) -> int:\n    return a + b"}, "eval_count": 12, "eval_duration": 1_000_000_000}

    monkeypatch.setattr(lm, "chat_raw", fake_chat_raw)
    settings = _settings()

    res_gen = lm.run_task(settings, {"task": "code_gen", "params": {"prompt": "suma dos enteros", "language": "python"}}, tmp_path)
    assert "error" not in res_gen
    assert res_gen["model"] == "code-m:latest"
    assert res_gen["fallback_used"] is False
    assert seen[0][0] == "code-m:latest"
    assert "suma dos enteros" in seen[0][1]

    res_prompt = lm.run_task(settings, {"task": "code_prompt", "params": {"prompt": "explica qué es un DTO"}}, tmp_path)
    assert "error" not in res_prompt
    assert res_prompt["model"] == "code-m:latest"


def test_code_refactor_and_code_test_require_source_and_use_code_model(tmp_path, monkeypatch):
    src = tmp_path / "helper.py"
    src.write_text("def f(x):\n    return x + 1\n", encoding="utf-8")
    monkeypatch.setattr(
        lm,
        "chat_raw",
        lambda settings, system, user, json_format, model="": {"message": {"content": "def test_f(): assert f(1) == 2"}},
    )
    settings = _settings()

    err_res = lm.run_task(settings, {"task": "code_refactor", "params": {"prompt": "añade tipos"}}, tmp_path)
    assert "error" in err_res

    ok_res = lm.run_task(settings, {"task": "code_test", "paths": ["helper.py"], "params": {"prompt": "casos límite"}}, tmp_path)
    assert "error" not in ok_res
    assert ok_res["model"] == "code-m:latest"


def test_fallback_chain_code_only_tool_and_strict_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(
        lm,
        "chat_raw",
        lambda settings, system, user, json_format, model="": {"message": {"content": "ok"}},
    )
    # code missing -> falls back to only
    s_only = _settings(code_model="", only_model="only-m:latest", tool_model="tool-m:latest")
    r_only = lm.run_task(s_only, {"task": "code_gen", "params": {"prompt": "hola"}}, tmp_path)
    assert r_only["model"] == "only-m:latest"
    assert r_only["fallback_used"] is True
    assert r_only["fallback_reason"] == "fallback:only"

    # code and only missing -> falls back to tool
    s_tool = _settings(code_model="", only_model="", tool_model="tool-m:latest")
    r_tool = lm.run_task(s_tool, {"task": "code_gen", "params": {"prompt": "hola"}}, tmp_path)
    assert r_tool["model"] == "tool-m:latest"
    assert r_tool["fallback_used"] is True
    assert r_tool["fallback_reason"] == "fallback:tool"

    # strict_code_model=True -> explicit error
    s_strict = _settings(code_model="", strict_code_model=True)
    r_strict = lm.run_task(s_strict, {"task": "code_gen", "params": {"prompt": "hola"}}, tmp_path)
    assert "error" in r_strict and "strict_code_model" in r_strict["error"]


def test_model_role_override_and_status_and_mcp_schema(tmp_path, monkeypatch):
    seen_models = []
    monkeypatch.setattr(
        lm,
        "chat_raw",
        lambda settings, system, user, json_format, model="": seen_models.append(model) or {"message": {"content": "ok"}},
    )
    monkeypatch.setattr(lm, "list_models", lambda settings: ["tool-m:latest", "code-m:latest"])

    settings = _settings()
    lm.run_task(settings, {"task": "summarize", "text": "texto de prueba", "model_role": "code"}, tmp_path)
    assert seen_models == ["code-m:latest"]

    status = lm.get_status(settings)
    assert status.code_model == "code-m:latest"
    assert status.code_model_present is True

    tools = mcp._tools(settings, include_run=True)
    run_tool = next(t for t in tools if t["name"] == mcp.TOOL_RUN)
    props = run_tool["inputSchema"]["properties"]
    assert "model_role" in props
    for task_name in ("code_gen", "code_refactor", "code_test", "code_prompt"):
        assert task_name in props["task"]["enum"]
