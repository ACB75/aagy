# Contratos y Esquemas del Ecosistema (`01-architecture/api-contracts/`)

Esta sección centraliza los contratos estructurales y de interfaz CLI del arnés `aagy` / `aagy`.

## Contratos Vigentes

| Contrato | Archivo Fuente | Validador / Consumidor |
| :--- | :--- | :--- |
| **Mapa Documental v2 y Fallback** | [`.governance/docs-map.json`](../../../.governance/docs-map.json) | [`scripts/py/docs_map.py`](../../../scripts/py/docs_map.py) y [`map_docs.py`](../../../scripts/py/map_docs.py) |
| **Manifiesto del Plugin AGY** | [`plugin.json`](../../../plugin.json) | [`audit_plugin_parity.py`](../../../scripts/py/audit_plugin_parity.py) |
| **Hooks Nativos de Sesión** | [`hooks.json`](../../../hooks.json) | [`security_audit.py`](../../../scripts/py/security_audit.py) |
| **Reglas Markdown (DavidAnson)** | [`.markdownlint.json`](../../../.markdownlint.json) | [`lint-markdown.ps1`](../../../scripts/ps1/lint-markdown.ps1) / `.sh` |
| **Gobernanza y Telemetría LLM Local** | [`LOCAL_LLM_GOVERNANCE.md`](../../00-governance/LOCAL_LLM_GOVERNANCE.md) | [`local_model.py`](../../../scripts/py/local_model.py) y [`local_model_telemetry.py`](../../../scripts/py/local_model_telemetry.py) |

## Salidas `--json` Estandarizadas

- `python scripts/py/docs_map.py --repo-root . --validate --json`: emite `{ "valid": bool, "issues": list[str], "schema_version": 1|2 }`.
- `python scripts/py/audit_plugin_parity.py --repo-root . --json`: emite contrato `ParityAuditResult` verificando simetría `aagy` $\leftrightarrow$ `aagy`.
- `python scripts/py/format_commit.py --validate "<msg>" --strict --json`: emite `CommitValidationResult`.
- `.git/aagy-local/sessions/<session_id>.json`: registro de sesión (`schema_version`, `session_id`, `title`, `source`, `updated_at`, `prompts[]` con `prompt`/`response`/`private_redacted`/`analytics`, y resumen `analytics`).
- *Session Sink* HTTP (`POST`): payload `SessionImportRequest` (`{"sessionId": str, "title": str, "source": str, "rawJson": str}`) emitido por [`local_model_telemetry.py`](../../../scripts/py/local_model_telemetry.py) en modo fail-open.
