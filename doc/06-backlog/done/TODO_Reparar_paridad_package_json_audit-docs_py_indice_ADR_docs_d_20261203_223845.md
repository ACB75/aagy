---
title: "**Reparar paridad `package.json`, `audit-docs.py`, índice ADR, docs de hooks y worktrees huérfanos**"
status: COMPLETED
completed_at: "2026-12-03 22:38:45"
---

# TODO: **Reparar paridad `package.json`, `audit-docs.py`, índice ADR, docs de hooks y worktrees huérfanos**

## 1. Descripción de la Tarea

- **Estado**: COMPLETED
- **Fecha de Finalización**: 2026-12-03 22:38:45

### Detalle Original

<!-- aecb-task: id=aecb-paridad-manifiestos-audit-docs-y-limpieza epic=auditoria-integral-2026-11-29 issue=143 deps=aecb-local-mcp-y-guardrails-hooks,aecb-purga-doc-17-y-locking-estado -->
- **Motivación**: `package.json` sigue en `4.0.0` frente a `5.2.0`, `aecb-claude/package.json` apunta a un `main` inexistente, `audit-docs.py` falla con la clave `projects` de `docs-map.json` v2 y escanea `.claude/worktrees/`, falta `ADR_aecb_0006` en el índice, `aecb-claude/README.md` y `hooks/README.md` documentan scripts obsoletos u omiten hooks activos, hay 3 enlaces rotos en `done/`, 4 post-mortems plantilla vacíos, diferencias en `hooks.json`, worktrees huérfanos, hooks git sin instalar y modelos sin benchmark (`DOC-08`, `DOC-09`, `DOC-12`, `ARCH-16`, `ARCH-19`, `DOC-14`/`DOC-16`).
- **Criterios de aceptación**: Manifiestos y `hooks.json` alineados en `5.2.0`, `audit-docs.py` compatible con `projects` e ignorando `.claude/worktrees/`, `ADR_aecb_0006` indexado, docs y enlaces reparados, post-mortems saneados, worktrees podados, hooks git instalados, benchmark de modelos completado y chequeos en verde.
- **Paridad**: Paridad verificada entre raíz y `aecb-claude` mediante `audit_plugin_parity.py`.
- **Artefactos**: `package.json`, `aecb-claude/package.json`, `hooks.json`, `aecb-claude/hooks/hooks.json`, `skills/docs-governance/scripts/audit-docs.py`, `scripts/py/workspace_audit.py`, `README.md`, `CLAUDE.md`, `aecb-claude/README.md`, `aecb-claude/hooks/README.md`, `doc/**`.

## 2. Verificación y Criterios de Aceptación

- [x] Tarea implementada y verificada contra criterios de aceptación.

## 3. Entregables y Notas de Cierre

Issue cerrada en GitHub; sincronizado el 2026-12-03

## 4. Metadatos de Integración y Commit

- **Rama / PR**: `chore/doc/backlog-issue-parity`
- **Commit SHA**: `4286c65`
- **Fecha**: `2026-12-03 22:38:45`
- **Gobernanza**: Quality Gate A / markdownlint OK
