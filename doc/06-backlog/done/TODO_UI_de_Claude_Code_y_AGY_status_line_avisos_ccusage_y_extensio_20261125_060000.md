---
title: "**UI de Claude Code y AGY: status line, avisos de escritorio, ccusage y extensiones de VS Code**"
status: COMPLETED
completed_at: "2026-11-25 06:00:00"
---

# TODO: **UI de Claude Code y AGY: status line, avisos de escritorio, ccusage y extensiones de VS Code**

## 1. Descripción de la Tarea

- **Estado**: COMPLETED
- **Fecha de Finalización**: 2026-11-25 06:00:00

### Detalle Original

  <!-- aecb-task: id=ui-statusline-notify epic=ui-de-claude-code-y-agy-116 issue=116 -->

## 2. Verificación y Criterios de Aceptación

- [x] Tarea implementada y verificada contra criterios de aceptación (CA-01..CA-06 de #116, `test_aecb_ui.py`).

## 3. Entregables y Notas de Cierre

`aecb_statusline.py`, `aecb_notify.py` y `aecb_ui.py` (espejados en aecb-claude), comando `/aecb-ui`, skill `aecb-ui`,
hooks `SessionStart`/`Stop`/`Notification` en aecb-claude y `Stop` en aecb, clave `ui` en `aecb_config`,
REQ/PLAN en `doc/06-backlog/plans/` y runbook `MANUAL_ui.md`.

## 4. Metadatos de Integración y Commit

- **Rama / PR**: `feat/aecb/ui-statusline-notify`
- **Commit SHA**: `pendiente del squash`
- **Fecha**: `2026-11-25 06:00:00`
- **Gobernanza**: Quality Gate A / markdownlint OK
