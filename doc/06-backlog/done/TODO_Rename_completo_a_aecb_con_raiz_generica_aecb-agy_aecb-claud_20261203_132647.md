---
title: "**Rename completo a `aecb` con raíz genérica, `aecb-agy/`, `aecb-claude/` y registro de harnesses**"
status: COMPLETED
completed_at: "2026-12-03 13:26:47"
---

# TODO: **Rename completo a `aecb` con raíz genérica, `aecb-agy/`, `aecb-claude/` y registro de harnesses**

## 1. Descripción de la Tarea

- **Estado**: COMPLETED
- **Fecha de Finalización**: 2026-12-03 13:26:47

### Detalle Original

<!-- aecb-task: id=aecb-rename-estructura epic=rename-aecb issue=163 -->
- **Motivación**: Un solo nombre para todo el proyecto y una estructura que admite más harnesses sin tocar el núcleo.
- **Criterios de aceptación**: `harnesses.json`; la raíz no se instala; `sync_harness.py` y `audit_plugin_parity.py` trabajan con N harnesses; ningún resto del nombre anterior; CI local en verde.
- **Paridad**: `aecb-agy` y `aecb-claude` implementan las mismas capacidades del registro.
- **Artefactos**: `harnesses.json`, `aecb-agy/`, `aecb-claude/`, `scripts/py/{harness_registry,sync_harness,audit_plugin_parity}.py`, todo el repo.

## 2. Verificación y Criterios de Aceptación

- [x] Tarea implementada y verificada contra criterios de aceptación.

## 3. Entregables y Notas de Cierre

Fusionado en la épica rename-aecb

## 4. Metadatos de Integración y Commit

- **Rama / PR**: `feat/aecb/legacy-migration`
- **Commit SHA**: `b29e0a0`
- **Fecha**: `2026-12-03 13:26:47`
- **Gobernanza**: Quality Gate A / markdownlint OK
