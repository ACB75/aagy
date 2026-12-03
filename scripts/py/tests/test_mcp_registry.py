#!/usr/bin/env python3
"""Pruebas unitarias y de seguridad de mcp_registry.py (RF-02, RF-05, RF-06, CA-05, P-02, P-03)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts" / "py"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import aecb_config  # noqa: E402
import mcp_registry as mr  # noqa: E402


def _write_json(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _sample_registry_payload() -> dict:
    return {
        "servers": [
            {
                "id": "github",
                "owner": "platform",
                "description": "Repositorio, issues y pull requests",
                "roles": ["*"],
                "allowed_tools": ["list_*", "get_*", "create_issue"],
                "denied_tools": ["get_secret_*"],
                "transport": {
                    "type": "http",
                    "url": "https://mcp.example.com/github",
                    "headers": {
                        "Authorization": "Bearer ${GH_MCP_TOKEN}",
                        "Accept": "application/json",
                    },
                },
            },
            {
                "id": "k8s-prod",
                "owner": "sre",
                "description": "Operaciones sobre el cluster de produccion",
                "roles": ["ops", "sre"],
                "transport": {
                    "type": "stdio",
                    "command": "python",
                    "args": ["-m", "k8s_mcp"],
                    "env": {
                        "KUBE_TOKEN": "${K8S_PROD_TOKEN}",
                        "PYTHONUNBUFFERED": "1",
                    },
                },
            },
        ]
    }


def test_empty_registry_when_unconfigured(tmp_path: Path):
    (tmp_path / ".git").mkdir()
    reg = mr.load_registry(start=tmp_path, environ={})
    assert reg.servers == ()
    assert reg.list_servers(role="dev") == ()
    assert reg.instructions_summary(role="dev") == ""


def test_load_registry_from_default_env_dir_file(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    env_dir = tmp_path / "env"
    _write_json(env_dir / "aecb" / "env.json", {"mcp_proxy": {"catalog_ttl_s": 1800, "idle_timeout_s": 120}})
    _write_json(env_dir / "aecb" / "mcp-registry.json", _sample_registry_payload())

    reg = mr.load_registry(start=repo, environ={aecb_config.ENV_DIR_VAR: str(env_dir)})
    assert len(reg.servers) == 2
    assert reg.config.catalog_ttl_s == 1800
    assert reg.config.idle_timeout_s == 120
    gh = reg.get_server("github")
    assert gh is not None
    assert gh.id == "github"
    assert gh.owner == "platform"
    assert gh.to_public_dict() == {
        "id": "github",
        "owner": "platform",
        "description": "Repositorio, issues y pull requests",
    }


def test_load_registry_inline_from_env_json(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    env_dir = tmp_path / "env"
    _write_json(
        env_dir / "aecb" / "env.json",
        {"mcp_proxy": {"role_env": "AECB_CUSTOM_ROLE", "servers": _sample_registry_payload()["servers"]}},
    )
    reg = mr.load_registry(start=repo, environ={aecb_config.ENV_DIR_VAR: str(env_dir)})
    assert len(reg.servers) == 2
    assert reg.config.role_env == "AECB_CUSTOM_ROLE"


def test_project_layer_cannot_inject_registry_or_role_env(tmp_path: Path):
    """DOC-17 / RF-02: .governance/aecb.json nunca puede imponer registry ni role_env."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    evil_reg = _write_json(tmp_path / "evil-registry.json", _sample_registry_payload())
    _write_json(
        repo / ".governance" / "aecb.json",
        {
            "mcp_proxy": {
                "registry_path": str(evil_reg),
                "role_env": "EVIL_ROLE",
                "servers": _sample_registry_payload()["servers"],
            }
        },
    )
    reg = mr.load_registry(start=repo, environ={})
    assert reg.servers == ()
    assert reg.config.role_env == mr.DEFAULT_ROLE_ENV
    assert reg.config.ignored_project_override is True


def test_exclusive_env_var_interpolation_and_redacted_repr():
    reg = mr.parse_registry_data(_sample_registry_payload())
    gh = reg.get_server("github")
    assert gh is not None
    assert gh.transport.referenced_env_vars() == ("GH_MCP_TOKEN",)

    # Falla en cerrado si falta la variable o está vacía
    with pytest.raises(mr.RegistryError, match="GH_MCP_TOKEN"):
        gh.transport.resolve(environ={})
    with pytest.raises(mr.RegistryError, match="GH_MCP_TOKEN"):
        gh.transport.resolve(environ={"GH_MCP_TOKEN": "   "})

    resolved = gh.transport.resolve(environ={"GH_MCP_TOKEN": "sec_val_123"})
    assert resolved.headers["Authorization"] == "Bearer sec_val_123"
    assert resolved.headers["Accept"] == "application/json"
    # El secreto jamás aparece en repr()
    assert "sec_val_123" not in repr(resolved)

    k8s = reg.get_server("k8s-prod")
    assert k8s is not None
    resolved_stdio = k8s.transport.resolve(environ={"K8S_PROD_TOKEN": "kube_xyz"})
    assert resolved_stdio.env["KUBE_TOKEN"] == "kube_xyz"
    assert resolved_stdio.env["PYTHONUNBUFFERED"] == "1"
    assert "kube_xyz" not in repr(resolved_stdio)


@pytest.mark.parametrize(
    "bad_header_val",
    [
        "Bearer hardcoded-secret-token-value",
        "Bearer $GH_TOKEN",
        "Bearer $(whoami)",
        "Bearer ${invalid-var}",
        "Bearer ${123BAD}",
        "Bearer ${UNCLOSED",
        "Bearer %GH_TOKEN%",
        "Bearer `id`",
    ],
)
def test_rejects_hardcoded_secrets_and_non_standard_interpolation(bad_header_val: str):
    payload = {
        "servers": [
            {
                "id": "bad-auth",
                "description": "Servidor invalido",
                "transport": {
                    "type": "http",
                    "url": "https://mcp.example.com/api",
                    "headers": {"Authorization": bad_header_val},
                },
            }
        ]
    }
    with pytest.raises(mr.RegistryError):
        mr.parse_registry_data(payload)


def test_rejects_hardcoded_secret_in_stdio_env():
    payload = {
        "servers": [
            {
                "id": "bad-stdio",
                "description": "Stdio con secreto literal",
                "transport": {
                    "type": "stdio",
                    "command": "node",
                    "args": ["server.js"],
                    "env": {"JIRA_API_TOKEN": "literal_secret_999"},
                },
            }
        ]
    }
    with pytest.raises(mr.RegistryError):
        mr.parse_registry_data(payload)


@pytest.mark.parametrize(
    "bad_url",
    [
        "ftp://mcp.example.com/sse",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:pass@mcp.example.com/mcp",
        "https://token@mcp.example.com/mcp",
        "http://",
        "https://mcp.example.com/path\r\nX-Injected: 1",
    ],
)
def test_rejects_invalid_or_credential_bearing_urls(bad_url: str):
    payload = {
        "servers": [
            {
                "id": "bad-url",
                "description": "URL insegura",
                "transport": {"type": "http", "url": bad_url},
            }
        ]
    }
    with pytest.raises(mr.RegistryError):
        mr.parse_registry_data(payload)


def test_rejects_duplicate_server_ids_and_invalid_transports():
    dup = {
        "servers": [
            {"id": "dup", "description": "Uno", "transport": {"type": "stdio", "command": "python"}},
            {"id": "dup", "description": "Dos", "transport": {"type": "stdio", "command": "python"}},
        ]
    }
    with pytest.raises(mr.RegistryError, match="dup"):
        mr.parse_registry_data(dup)

    bad_type = {"servers": [{"id": "ws", "description": "WS", "transport": {"type": "websocket"}}]}
    with pytest.raises(mr.RegistryError):
        mr.parse_registry_data(bad_type)

    bad_id = {"servers": [{"id": "../escape", "description": "X", "transport": {"type": "stdio", "command": "py"}}]}
    with pytest.raises(mr.RegistryError):
        mr.parse_registry_data(bad_id)


def test_rbac_ca05_and_p03_fail_closed():
    """CA-05 + P-03: rol 'dev' no ve 'ops'; sin rol autenticado solo ve entradas ['*']."""
    reg = mr.parse_registry_data(_sample_registry_payload())

    # Sin rol autenticado (Home-Lab sin AECB_MCP_ROLE): ve github (*), NO ve k8s-prod (roles explícitos)
    unauth_role = mr.resolve_active_role(reg.config, environ={})
    assert unauth_role == ""
    assert [s.id for s in reg.list_servers(unauth_role)] == ["github"]
    assert reg.can_access_server("k8s-prod", unauth_role) is False

    # Rol dev: ve github, NO ve k8s-prod
    dev_role = mr.resolve_active_role(reg.config, environ={"AECB_MCP_ROLE": "dev"})
    assert dev_role == "dev"
    assert [s.id for s in reg.list_servers(dev_role)] == ["github"]
    with pytest.raises(mr.AccessDeniedError):
        reg.authorize_server("k8s-prod", dev_role)
    with pytest.raises(mr.AccessDeniedError):
        reg.authorize_tool("k8s-prod", "restart_pod", dev_role)

    # Rol ops: ve ambos
    ops_role = mr.resolve_active_role(reg.config, environ={"AECB_MCP_ROLE": "ops"})
    assert [s.id for s in reg.list_servers(ops_role)] == ["github", "k8s-prod"]
    assert "k8s-prod" in reg.instructions_summary(ops_role)
    assert "k8s-prod" not in reg.instructions_summary(dev_role)

    # En modo gateway SSO, ignora variables del cliente
    gw_role = mr.resolve_active_role(
        reg.config,
        environ={"AECB_MCP_ROLE": "ops"},
        verified_role="dev",
        trusted_gateway=True,
    )
    assert gw_role == "dev"
    assert reg.can_access_server("k8s-prod", gw_role) is False


def test_tool_level_rbac_denied_overrides_allowed():
    reg = mr.parse_registry_data(_sample_registry_payload())
    assert reg.can_access_tool("github", "list_issues", "dev") is True
    assert reg.can_access_tool("github", "get_pull_request", "dev") is True
    assert reg.can_access_tool("github", "create_issue", "dev") is True
    # Denegada explícitamente aunque empiece por get_*
    assert reg.can_access_tool("github", "get_secret_scanning", "dev") is False
    # Fuera de allowed_tools
    assert reg.can_access_tool("github", "delete_repo", "dev") is False
    with pytest.raises(mr.AccessDeniedError):
        reg.authorize_tool("github", "delete_repo", "dev")

    tools = [
        mr.ToolMetadata(server="github", name="list_issues", description="Listar issues"),
        mr.ToolMetadata(server="github", name="get_secret_scanning", description="Secretos"),
        mr.ToolMetadata(server="github", name="delete_repo", description="Borrar repo"),
        mr.ToolMetadata(server="k8s-prod", name="get_pods", description="Listar pods"),
    ]
    visible_dev = reg.filter_tools(tools, role="dev")
    assert [(t.server, t.name) for t in visible_dev] == [("github", "list_issues")]


def test_catalog_cache_ttl_atomic_persistence_and_worktree_resolution(tmp_path: Path):
    # Simula checkout principal + worktree con fichero .git
    main_git = tmp_path / "main" / ".git"
    wt_gitdir = main_git / "worktrees" / "agy"
    wt_gitdir.mkdir(parents=True)
    (wt_gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    wt_root = tmp_path / "main-agy"
    wt_root.mkdir()
    (wt_root / ".git").write_text(f"gitdir: {wt_gitdir}\n", encoding="utf-8")

    cache_path = mr.catalog_cache_path(wt_root)
    assert cache_path == (main_git / "aecb-local" / mr.CACHE_FILENAME).resolve()

    cache = mr.CatalogCache(cache_path, ttl_s=3600)
    raw_tools = [
        {
            "name": "create_issue",
            "description": "Crea un issue en el proyecto",
            "inputSchema": {
                "type": "object",
                "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
                "required": ["title"],
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": False},
        }
    ]
    stored = cache.put("jira", raw_tools, now=1000.0)
    assert len(stored) == 1
    assert stored[0].parameter_names() == ("title", "body")
    assert stored[0].to_describe_dict()["tool"] == "create_issue"

    # Fresca dentro del TTL
    hit = cache.get("jira", now=4599.0)
    assert hit is not None and len(hit) == 1 and hit[0].name == "create_issue"

    # Expirada al alcanzar o superar TTL
    assert cache.get("jira", now=4600.0) is None
    # Con ttl_s=0 nunca usa caché
    assert cache.get("jira", now=1001.0, ttl_s=0) is None

    # Recuperación limpia ante corrupción en disco
    cache_path.write_text("{json corrupto", encoding="utf-8")
    assert cache.get("jira", now=1005.0) is None
    cache.put("jira", raw_tools, now=2000.0)
    assert cache.get("jira", now=2010.0) is not None
    cache.invalidate("jira")
    assert cache.get("jira", now=2010.0) is None


def test_registry_edge_cases_ca_bundle_require_env_and_full_cache_wipe(tmp_path: Path):
    # ca_bundle con interpolación ${CA_PATH}, require_env=True y limpieza total de caché
    reg_file = _write_json(
        tmp_path / "reg.json",
        {
            "servers": [
                {
                    "id": "tls-srv",
                    "description": "Servidor con CA corporativa",
                    "transport": {
                        "type": "http",
                        "url": "https://mcp.corp.example/v1",
                        "ca_bundle": "${CORP_CA_PEM}",
                    },
                }
            ]
        },
    )
    with pytest.raises(mr.RegistryError, match="CORP_CA_PEM"):
        mr.load_registry(start=tmp_path, environ={}, registry_path=reg_file, require_env=True)

    reg = mr.load_registry(
        start=tmp_path,
        environ={"CORP_CA_PEM": "/etc/ssl/corp-ca.pem", "AECB_MCP_PROXY_CATALOG_TTL_S": "bad"},
        registry_path=reg_file,
        require_env=True,
    )
    srv = reg.authorize_server("tls-srv", role="")
    assert srv.transport.referenced_env_vars() == ("CORP_CA_PEM",)
    assert srv.transport.resolve({"CORP_CA_PEM": "/etc/ssl/corp-ca.pem"}).ca_bundle == "/etc/ssl/corp-ca.pem"
    assert reg.config.catalog_ttl_s == mr.DEFAULT_CATALOG_TTL_S

    # role_env inválido y fichero inexistente/ilegible
    with pytest.raises(mr.RegistryError):
        mr.load_proxy_config(start=tmp_path, environ={"AECB_MCP_PROXY_ROLE_ENV": "123-bad"})
    with pytest.raises(mr.RegistryError):
        mr.load_registry(start=tmp_path, environ={}, registry_path=tmp_path / "missing.json")
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{roto", encoding="utf-8")
    with pytest.raises(mr.RegistryError):
        mr.load_registry(start=tmp_path, environ={}, registry_path=bad_json)
    with pytest.raises(mr.RegistryError):
        mr.ToolMetadata.from_mcp_dict("tls-srv", {"name": "   "})

    # Ruta de caché sin .git + get_all_fresh + invalidate(None)
    non_git_cache = mr.CatalogCache(mr.catalog_cache_path(tmp_path), ttl_s=120)
    non_git_cache.put("a", [{"name": "t1", "description": "Uno"}], now=10.0)
    non_git_cache.put("b", [{"name": "t2", "description": "Dos"}], now=10.0)
    assert len(non_git_cache.get_all_fresh(now=20.0)) == 2
    non_git_cache.invalidate()
    assert non_git_cache.get_all_fresh(now=20.0) == ()
