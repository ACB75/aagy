# Fase 4: Commits y PR

> **ID de Tarea**: `feat/aecb/local-llm-governance-telemetry`
> **Fecha**: `2026-11-29` | **Autor/Rol**: `Antigravity / mantenedor`
> **Estado**: `LISTO PARA PR`
> **Ubicación en el repo**: `doc/06-backlog/plans/REVIEW_aecb_local_llm_governance_telemetry.md`

---

## 0. Estado actual

- **Rama objetivo**: `feat/aecb/local-llm-governance-telemetry` (`validate_branch.py` válida). **Destino**: `main`.
- **Nota de higiene del worktree**: El checkout está actualmente en `docs/aecb/audit-aecb-docs` con ficheros modificados/sin seguimiento de otra tarea (`scripts/py/aecb_config.py`, `scripts/py/backlog.py`, `scripts/py/launch_task_session.py`, `skills/shared-backlog/SKILL.md`, `.governance/aecb.json`, `doc/06-backlog/TODO.md`, `doc/06-backlog/done/TODO_Analisis_documentacion_de_aecb_al_dia_docs-governance_20261129_003455.md` y planes `*_aecb_devsecops_supply_chain_guardrails.md`), que quedan **fuera del commit** de esta PR.
- **Ficheros en alcance de esta tarea**:
  - `scripts/py/local_model_telemetry.py`, `scripts/py/local_model.py`, `scripts/py/local_model_mcp.py`, `scripts/py/local_model_ops.py`, `scripts/py/local_private_guard.py`, `scripts/py/aecb_doctor.py`, `scripts/py/sync_harness.py`
  - `scripts/py/tests/test_local_model_telemetry.py`, `scripts/py/tests/test_local_model.py`, `scripts/py/tests/test_local_model_ops.py`, `scripts/py/tests/test_aecb_claude_doctor.py`
  - `aecb-claude/scripts/py/local_model_telemetry.py`, `aecb-claude/scripts/py/local_model.py`, `aecb-claude/scripts/py/local_model_mcp.py`, `aecb-claude/scripts/py/local_model_ops.py`, `aecb-claude/scripts/py/local_private_guard.py`, `aecb-claude/scripts/py/aecb_claude_doctor.py`, `aecb-claude/scripts/hooks/session_start_rules.py`
  - `hooks.json`, `aecb-claude/hooks/hooks.json`, `install.ps1`, `install.sh`
  - `rules/AGENTS.md`, `aecb-claude/rules/AGENTS.md`, `aecb-agy/skills/aecb-local/SKILL.md`, `aecb-claude/commands/aecb-local.md`, `aecb-claude/commands/model-route.md`
  - `.governance/docs-map.json`, `README.md`, `aecb-claude/README.md`, `doc/00-governance/LOCAL_LLM_GOVERNANCE.md`, `doc/01-architecture/dgrms/DGRM_aecb_local_llm_telemetry_flow.mmd`, `doc/01-architecture/api-contracts/README.md`, `doc/04-operations/runbooks/MANUAL_local_model.md`, `doc/05-post-mortems/PM_fix_aecb_local_model_env_fallback_20261125_220641.md`, `doc/CONTEXT.md`, `doc/INDEX.md`, `doc/LOG.md`
  - `doc/06-backlog/plans/{REQ,PLAN,DOCS,REVIEW}_aecb_local_llm_governance_telemetry.md`

## 1. Contexto y objetivos

- **Problema**: `aecb-local` ocultaba `local_status` cuando `effective != "tool"`, fijaba el `cwd` del MCP al proceso padre, tenía matchers desalineados en `local_private_guard.py` (`read_file` en Antigravity, `NotebookEdit` en Claude Code), carecía de registro `.json` de prompts/respuestas/analytics y de *session sink* HTTP fail-open, y no contaba con documento normativo de gobernanza ni documentación/postmortem `#137` completos.
- **Objetivo**: Integrar la mejora integral de `aecb-local`, telemetría `.json`, gobernanza y documentación en un único commit squash reversible sobre `main`.
- **Alcance**: Todos los ficheros listados en §0 dentro de `aecb` y su espejo `aecb-claude`.
- **Fuera de alcance**: Cambios de la otra tarea presente en el worktree (`launch_task_session.py`, `backlog.py`, `devsecops_supply_chain_guardrails`) y configuraciones específicas de repositorios consumidores o de máquina (`<AECB_ENV_DIR>/aecb/env.json`).

## 2. Título y cuerpo

- **Título**: `[feat]-[aecb,aecb-claude,scripts,doc]: gobernanza, telemetría .json, session sink y mejoras MCP de aecb-local`
- **Cuerpo**:

```text
## Motivación
Consolidar el subsistema de LLM local (`aecb-local`) con activación MCP diagnosticable (`local_status` y `root`), guarda de privacidad efectiva (`read_file`, `NotebookEdit`, `private_policy`), telemetría estructurada `.json` por sesión con redacción de `private_globs` y *session sink* HTTP fail-open, gobernanza normativa y actualización completa de la documentación y del postmortem `#137`.

## Módulos y cambios clave
- `scripts/py/local_model_telemetry.py` (espejado en `aecb-claude/`): sesiones atómicas `.git/aecb-local/sessions/<session_id>.json` con prompts, respuestas y `analytics`, redacción `[REDACTED: private_glob]`, rotación y `POST` fail-open compatible con `SessionImportRequest` (auth por `token_env`).
- `scripts/py/local_model.py` y `local_model_mcp.py`: `local_status` visible en `auto|tool|only` (`[]` en `off`), `root`/`roots/list`, `listChanged`, bloqueo `mode=off` en `run_task`/`call_tool`, reintento JSON x1, globs `**` y `register-agy` con `sys.executable`.
- `scripts/py/local_private_guard.py`, `hooks.json`, `aecb-claude/hooks/hooks.json`, `aecb_doctor.py`, `aecb_claude_doctor.py`, `session_start_rules.py`, `install.ps1`, `install.sh`: matchers `read_file`/`NotebookEdit`, `private_policy=block`, respaldo `Stop` de telemetría, `DOC-16` ampliado y registro automático en Antigravity.
- Gobernanza y docs: `doc/00-governance/LOCAL_LLM_GOVERNANCE.md`, `DGRM_aecb_local_llm_telemetry_flow.mmd`, `README.md`, `aecb-claude/README.md`, `MANUAL_local_model.md`, `api-contracts/README.md`, `PM_fix_aecb_local_model_env_fallback_20261125_220641.md`.

## Verificación
- `pytest` (8 suites de la tarea, 143 tests recogidos): `142 passed, 1 skipped` (exit 0).
- `sync_harness.py --check --json`: `IN_SYNC`.
- `audit_plugin_parity.py`: `[PASS]`.
- `sonar_audit.py`: `0 CRITICAL`, `0 MAJOR`, `0` hallazgos en los módulos tocados.
- `consumer_refs.py` + validación en ficheros nuevos: `0` apariciones.
- `lint-markdown.ps1 -Fix`: `[OK]` en los `.md` tocados/creados.
- `ci_local.py run`: `OK` en `workspace_audit`, `sonar`, `security`, `templates`, `mirror` e `parity`; `pytest` global `506 passed, 11 failed, 1 skipped` (los 11 fallos son preexistentes de entorno Windows en `test_aecb_ui.py`, `test_agent_worktree.py` y tests `bash`).
- `complete_task_pr.py --review-only --skip-gate`: exit `0`.

## Rollback y gobernanza
- Rollback (< 2 min): `git revert <sha-del-squash>` o desactivar `local_model.session_sink.enabled=false` / `local_model.mode="off"`.
- Sin auto-merge: la PR la fusiona una persona.
```

## 3. Revisión previa (pre-flight)

- [x] Tests en verde (`142 passed, 1 skipped` en las 8 suites afectadas) y cobertura de todos los `RF`/`CA` en `test_local_model_telemetry.py`, `test_local_model.py` y `test_local_model_ops.py`.
- [x] Linters (`markdownlint`), `sonar_audit.py` (`0` hallazgos en módulos tocados), `consumer_refs.py` (`0` apariciones) y `audit_plugin_parity.py` (`[PASS]`).
- [x] `python scripts/py/ci_local.py run` ejecutado en pre-flight (`workspace_audit`, `sonar`, `security`, `templates`, `mirror`, `parity` en `OK`; `pytest` global con 11 fallos preexistentes de entorno Windows ajenos a esta tarea).
- [x] Documentación de la fase 3 completada en [`DOCS_aecb_local_llm_governance_telemetry.md`](DOCS_aecb_local_llm_governance_telemetry.md).

## 4. Criterios de aceptación

- [ ] **CA-01**: La PR se abre desde la rama limpia `feat/aecb/local-llm-governance-telemetry` hacia `main` tras confirmación explícita del usuario y se fusiona manualmente (sin auto-merge).

## 5. Paridad aecb-agy ↔ aecb-claude

- `complete_task_pr.py --review-only` valida ambos plugins con un único flujo y el espejo `aecb-claude/` está verificado en `IN_SYNC` mediante `sync_harness.py --check`.

## 6. Preguntas abiertas

- Ninguna técnica; queda pendiente únicamente que el usuario confirme el aislamiento de los ficheros de esta tarea en la rama `feat/aecb/local-llm-governance-telemetry` desde `main` antes de ejecutar `complete_task_pr.py --yes`.

## 7. Referencias

- [`REQ_aecb_local_llm_governance_telemetry.md`](REQ_aecb_local_llm_governance_telemetry.md)
- [`PLAN_aecb_local_llm_governance_telemetry.md`](PLAN_aecb_local_llm_governance_telemetry.md)
- [`DOCS_aecb_local_llm_governance_telemetry.md`](DOCS_aecb_local_llm_governance_telemetry.md)
