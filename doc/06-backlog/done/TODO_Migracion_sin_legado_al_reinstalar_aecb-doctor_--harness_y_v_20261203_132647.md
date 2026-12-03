---
title: "**Migración sin legado al reinstalar, `/aecb-doctor --harness` y versión 6.0.0**"
status: COMPLETED
completed_at: "2026-12-03 13:26:47"
---

# TODO: **Migración sin legado al reinstalar, `/aecb-doctor --harness` y versión 6.0.0**

## 1. Descripción de la Tarea

- **Estado**: COMPLETED
- **Fecha de Finalización**: 2026-12-03 13:26:47

### Detalle Original

<!-- aecb-task: id=aecb-migracion-doctor epic=rename-aecb issue=164 deps=163 -->
- **Motivación**: Las instalaciones anteriores se migran por completo al reinstalar, avisando y pidiendo confirmación antes; no se toleran nombres viejos.
- **Criterios de aceptación**: `aecb_migrate.py` (plan → confirmación → aplicar → informe, `--dry-run`, idempotente); un único doctor con `--harness <id>|all`; guardián de CI contra el nombre anterior; 6.0.0 en todos los manifiestos.
- **Paridad**: La misma migración y el mismo doctor para todos los harnesses del registro.
- **Artefactos**: `scripts/py/{aecb_migrate,aecb_doctor}.py`, `install.*`, `scripts/{ps1,sh}/aecb-sync.*`, `doc/02-adr/`.

## 2. Verificación y Criterios de Aceptación

- [x] Tarea implementada y verificada contra criterios de aceptación.

## 3. Entregables y Notas de Cierre

Fusionado en la épica rename-aecb

## 4. Metadatos de Integración y Commit

- **Rama / PR**: `feat/aecb/legacy-migration`
- **Commit SHA**: `b29e0a0`
- **Fecha**: `2026-12-03 13:26:47`
- **Gobernanza**: Quality Gate A / markdownlint OK
