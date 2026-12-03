---
title: "**Purgar fugas DOC-17 de datos locales y añadir locking y rotación al estado persistente**"
status: COMPLETED
completed_at: "2026-12-03 22:38:45"
---

# TODO: **Purgar fugas DOC-17 de datos locales y añadir locking y rotación al estado persistente**

## 1. Descripción de la Tarea

- **Estado**: COMPLETED
- **Fecha de Finalización**: 2026-12-03 22:38:45

### Detalle Original

<!-- aecb-task: id=aecb-purga-doc-17-y-locking-estado epic=auditoria-integral-2026-11-29 issue=142 -->
- **Motivación**: `.governance/aecb.json`, `aecb-claude/.aecb-install.json`, ADRs, diagramas, runbooks, post-mortems, tests y `doc/STATUS.md` contienen referencias a proyectos consumidores, rutas absolutas locales, dominios privados, usuario del sistema o UUIDs de sesión; además `local_model_telemetry.py`, `backlog.py` y `self_improve.py` escriben ficheros de estado sin lock o sin rotación (`DOC-02`, `ARCH-16`, `DB-25`).
- **Criterios de aceptación**: `consumer_refs` trasladado a la capa de entorno externa, `.aecb-install.json` retirado del control de versiones e ignorado, documentación y tests saneados sin referencias consumidoras/locales, locking + temporales únicos en telemetría/backlog y rotación con cota para `observations.jsonl`.
- **Paridad**: Mismos scripts, reglas, `.gitignore` y documentación entre raíz y `aecb-claude`.
- **Artefactos**: `.governance/aecb.json`, `.gitignore`, `aecb-claude/.aecb-install.json`, `doc/**`, `scripts/py/tests/test_agent_worktree.py`, `scripts/py/{local_model_telemetry,backlog,self_improve}.py`.

## 2. Verificación y Criterios de Aceptación

- [x] Tarea implementada y verificada contra criterios de aceptación.

## 3. Entregables y Notas de Cierre

Issue cerrada en GitHub; sincronizado el 2026-12-03

## 4. Metadatos de Integración y Commit

- **Rama / PR**: `chore/doc/backlog-issue-parity`
- **Commit SHA**: `4286c65`
- **Fecha**: `2026-12-03 22:38:45`
- **Gobernanza**: Quality Gate A / markdownlint OK
