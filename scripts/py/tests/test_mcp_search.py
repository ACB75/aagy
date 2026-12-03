#!/usr/bin/env python3
"""Pruebas unitarias y de rendimiento de mcp_search.py (RF-04, RF-06, CA-04, CA-05)."""

from __future__ import annotations

from pathlib import Path
import sys
import time

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts" / "py"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import mcp_registry as mr  # noqa: E402
import mcp_search as ms  # noqa: E402


def _catalog_tools() -> list[mr.ToolMetadata]:
    return [
        mr.ToolMetadata(
            server="jira",
            name="create_issue",
            description="Create a new bug or incident issue in a project board",
            input_schema={
                "type": "object",
                "properties": {
                    "project_key": {"type": "string"},
                    "summary": {"type": "string"},
                    "authentication_component": {"type": "string"},
                },
            },
            annotations={"readOnlyHint": False, "destructiveHint": False},
        ),
        mr.ToolMetadata(
            server="github",
            name="createPullRequest",
            description="Open a pull request between two branches in a repository",
            input_schema={
                "type": "object",
                "properties": {"head": {"type": "string"}, "base": {"type": "string"}, "title": {"type": "string"}},
            },
            annotations={"readOnlyHint": False, "destructiveHint": False},
        ),
        mr.ToolMetadata(
            server="github",
            name="delete_branch",
            description="Delete a remote git branch permanently",
            input_schema={"type": "object", "properties": {"branch": {"type": "string"}}},
            annotations={"readOnlyHint": False, "destructiveHint": True},
        ),
        mr.ToolMetadata(
            server="grafana",
            name="query_service_logs",
            description="Query application log streams and error traces from Loki",
            input_schema={"type": "object", "properties": {"service": {"type": "string"}, "limit": {"type": "integer"}}},
            annotations={"readOnlyHint": True, "destructiveHint": False},
        ),
        mr.ToolMetadata(
            server="ops-cluster",
            name="destroy_namespace",
            description="Delete an entire Kubernetes namespace in production",
            input_schema={"type": "object", "properties": {"namespace": {"type": "string"}}},
            annotations={"readOnlyHint": False, "destructiveHint": True},
        ),
    ]


def test_ca04_bilingual_synonyms_ticket_to_issue_and_no_schema_leak():
    """CA-04: 'abrir un ticket por fallo de login' resuelve ticket->issue y devuelve Top-5 sin inputSchema."""
    idx = ms.BM25ToolIndex(_catalog_tools())
    assert isinstance(idx, ms.ToolIndex)
    assert idx.size == 5

    hits = idx.search("abrir un ticket por fallo de login", limit=5)
    assert hits, "Debe encontrar coincidencias por sinónimos ES/EN"
    top_names = [(h.server, h.tool) for h in hits[:3]]
    assert ("jira", "create_issue") in top_names
    assert hits[0].tool == "create_issue"

    serialized = hits[0].to_dict()
    assert serialized["server"] == "jira"
    assert serialized["tool"] == "create_issue"
    assert "annotations" in serialized
    assert "inputSchema" not in serialized
    assert "input_schema" not in serialized


def test_synonyms_pr_delete_and_traza_bidirectional():
    idx = ms.BM25ToolIndex(_catalog_tools())

    pr_hits = idx.search("crear una pr nueva en el repo", limit=3)
    assert pr_hits and pr_hits[0].tool == "createPullRequest"

    del_hits = idx.search("borrar una rama remota", limit=3)
    assert del_hits and del_hits[0].tool == "delete_branch"
    assert del_hits[0].annotations.get("destructiveHint") is True

    log_hits = idx.search("buscar trazas del servicio", limit=3)
    assert log_hits and log_hits[0].tool == "query_service_logs"


def test_extensible_custom_synonyms_and_deterministic_ordering():
    tools = [
        mr.ToolMetadata(server="alpha", name="ping_node", description="Check host status"),
        mr.ToolMetadata(server="beta", name="ping_node", description="Check host status"),
        mr.ToolMetadata(server="billing", name="emit_invoice", description="Generate customer invoice"),
    ]
    idx = ms.BM25ToolIndex(tools, synonyms=[("factura", "albaran", "invoice")])

    inv_hits = idx.search("emitir factura", limit=5)
    assert inv_hits and inv_hits[0].tool == "emit_invoice"

    # Empate exacto entre alpha y beta -> orden determinista por (server, tool)
    tie_hits = idx.search("ping node", limit=5)
    assert [(h.server, h.tool) for h in tie_hits[:2]] == [("alpha", "ping_node"), ("beta", "ping_node")]


def test_ca05_rbac_filtering_hides_unauthorized_servers_and_tools():
    """CA-05: un servidor restringido a ['ops'] es invisible en búsquedas para el rol 'dev'."""
    reg = mr.parse_registry_data(
        {
            "servers": [
                {
                    "id": "jira",
                    "description": "Issues",
                    "roles": ["*"],
                    "transport": {"type": "http", "url": "https://mcp.example.com/jira"},
                },
                {
                    "id": "github",
                    "description": "Git",
                    "roles": ["dev", "ops"],
                    "denied_tools": ["delete_*"],
                    "transport": {"type": "http", "url": "https://mcp.example.com/gh"},
                },
                {
                    "id": "ops-cluster",
                    "description": "Cluster ops",
                    "roles": ["ops"],
                    "transport": {"type": "stdio", "command": "python"},
                },
            ]
        }
    )
    idx = ms.BM25ToolIndex(_catalog_tools())

    # Para 'dev', ni ops-cluster ni delete_branch aparecen aunque busque explícitamente 'delete namespace branch'
    dev_hits = idx.search("delete namespace branch", limit=5, registry=reg, role="dev")
    dev_pairs = {(h.server, h.tool) for h in dev_hits}
    assert ("ops-cluster", "destroy_namespace") not in dev_pairs
    assert ("github", "delete_branch") not in dev_pairs

    # Incluso filtrando server='ops-cluster' con rol 'dev', devuelve vacío
    assert idx.search("destroy namespace", limit=5, server="ops-cluster", registry=reg, role="dev") == ()

    # Para 'ops', ops-cluster sí es visible
    ops_hits = idx.search("destroy namespace", limit=5, registry=reg, role="ops")
    assert ops_hits and (ops_hits[0].server, ops_hits[0].tool) == ("ops-cluster", "destroy_namespace")


def test_empty_queries_limits_and_cached_catalog_zero_subprocess(tmp_path: Path, monkeypatch):
    import subprocess

    def _forbid_subprocess(*_args, **_kwargs):
        raise AssertionError("search_cached_catalog no debe lanzar subprocesos")

    monkeypatch.setattr(subprocess, "Popen", _forbid_subprocess)
    monkeypatch.setattr(subprocess, "run", _forbid_subprocess)

    reg = mr.parse_registry_data(
        {
            "servers": [
                {"id": "jira", "description": "Jira", "roles": ["*"], "transport": {"type": "stdio", "command": "py"}},
                {"id": "ops-cluster", "description": "Ops", "roles": ["ops"], "transport": {"type": "stdio", "command": "py"}},
            ]
        }
    )
    cache = mr.CatalogCache(tmp_path / "mcp-catalog-cache.json", ttl_s=3600)
    all_tools = _catalog_tools()
    cache.put("jira", [t for t in all_tools if t.server == "jira"], now=100.0)
    cache.put("ops-cluster", [t for t in all_tools if t.server == "ops-cluster"], now=100.0)

    idx = ms.BM25ToolIndex(all_tools)
    assert idx.search("", limit=5) == ()
    assert idx.search("   de la el un   ", limit=5) == ()
    assert idx.search("ticket", limit=0) == ()

    hits = ms.search_cached_catalog(reg, cache, "abrir ticket de login", role="dev", limit=5, now=150.0)
    assert len(hits) == 1
    assert (hits[0].server, hits[0].tool) == ("jira", "create_issue")


def test_bm25_500_tools_latency_under_5ms():
    """RNF Rendimiento / CA-04: búsqueda BM25 < 5 ms para un catálogo de 500 herramientas."""
    tools: list[mr.ToolMetadata] = []
    domains = ("jira", "github", "grafana", "slack", "postgres", "sentry", "argocd", "vault", "s3", "pagerduty")
    for i in range(499):
        dom = domains[i % len(domains)]
        tools.append(
            mr.ToolMetadata(
                server=dom,
                name=f"{dom}_operation_{i}",
                description=f"Perform synthetic catalog operation {i} on {dom} resource cluster alpha beta",
                input_schema={
                    "type": "object",
                    "properties": {f"param_{i % 7}": {"type": "string"}, "filter": {"type": "string"}},
                },
            )
        )
    tools.append(
        mr.ToolMetadata(
            server="jira",
            name="create_incident_issue",
            description="Open a new incident issue when user authentication or login fails",
            input_schema={"type": "object", "properties": {"summary": {"type": "string"}, "severity": {"type": "string"}}},
        )
    )

    idx = ms.BM25ToolIndex(tools)
    assert idx.size == 500

    # Calentamiento ligero y medición de mediana sobre 25 iteraciones para evitar jitter del SO
    idx.search("abrir un ticket por fallo de login", limit=5)
    samples_ms: list[float] = []
    hits = ()
    for _ in range(25):
        t0 = time.perf_counter()
        hits = idx.search("abrir un ticket por fallo de login", limit=5)
        samples_ms.append((time.perf_counter() - t0) * 1000.0)

    samples_ms.sort()
    median_ms = samples_ms[len(samples_ms) // 2]
    assert median_ms < 5.0, f"BM25 tardó {median_ms:.3f} ms (presupuesto < 5.0 ms)"
    assert any(h.tool == "create_incident_issue" for h in hits)
