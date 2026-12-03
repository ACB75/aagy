---
title: "**Confinar `root` y `url` en el MCP del modelo local y endurecer guardrails de hooks**"
status: COMPLETED
completed_at: "2026-12-03 22:38:45"
---

# TODO: **Confinar `root` y `url` en el MCP del modelo local y endurecer guardrails de hooks**

## 1. Descripción de la Tarea

- **Estado**: COMPLETED
- **Fecha de Finalización**: 2026-12-03 22:38:45

### Detalle Original

<!-- aecb-task: id=aecb-local-mcp-y-guardrails-hooks epic=auditoria-integral-2026-11-29 issue=141 -->
- **Motivación**: `_effective_root()` en `local_model_mcp.py` acepta rutas fuera de `_client_roots`, `local_model.url` puede ser sobrescrito por repositorios consumidores sin validar esquema ni host, y los guardrails `agent_worktree_guard.py`, `hook_safety.py` y `local_private_guard.py` admiten elusiones (`SEC-14`, `SEC-22`).
- **Criterios de aceptación**: `_effective_root()` confinado a `_client_roots`/`self.root`, `local_model.url` restringido a la capa externa o variable dedicada con esquema `http`/`https`, bypass por subcadena y flags destructivos bloqueados, y tests unitarios de seguridad en verde.
- **Paridad**: Mismo código y cobertura entre raíz y `aecb-claude`.
- **Artefactos**: `scripts/py/{local_model_mcp,local_model,agent_worktree_guard,hook_safety,local_private_guard}.py`, `scripts/py/tests/`, `aecb-claude/`.

## 2. Verificación y Criterios de Aceptación

- [x] Tarea implementada y verificada contra criterios de aceptación.

## 3. Entregables y Notas de Cierre

Issue cerrada en GitHub; sincronizado el 2026-12-03

## 4. Metadatos de Integración y Commit

- **Rama / PR**: `chore/doc/backlog-issue-parity`
- **Commit SHA**: `4286c65`
- **Fecha**: `2026-12-03 22:38:45`
- **Gobernanza**: Quality Gate A / markdownlint OK
