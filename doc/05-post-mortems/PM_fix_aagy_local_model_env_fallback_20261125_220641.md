# Postmortem 5W: fix/aagy/local-model-env-fallback

> **ID de Tarea**: `fix/aagy/local-model-env-fallback`
> **Fecha**: `2026-11-25T22:06:41Z` | **Autor/Rol**: `mantenedor`
> **Estado**: `REVISADO`
> **Ubicación en el repo**: `doc/05-post-mortems/PM_fix_aagy_local_model_env_fallback_20261125_220641.md`

Sin culpables: el objetivo es reforzar sistemas, guardrails y procesos.

---

## 0. Estado actual

- **Entorno afectado**: `LOCAL / DEV` (Windows 11)
- **Severidad**: `SEV-2`
- **Cambios (git diff `#137`, commit `7ce3470`)**:
  - `scripts/py/local_model.py` y `aagy-ecc/scripts/py/local_model.py`: pasar `environ` sin materializar a `aagy_config.load(start, environ)` en `load_settings`.
  - `scripts/py/aagy_statusline.py` y `aagy-ecc/scripts/py/aagy_statusline.py`: pasar `environ` sin materializar a `aagy_config.load(start, environ)` en `load_ui`.
  - `.gitignore`: ignorar `.governance/local-model-bench.json`.
  - `scripts/py/tests/test_aagy_config.py`: test de regresión `test_windows_user_env_dir_fallback`.

## 1. Contexto y objetivos

- **Problema**: Tras introducir el fallback de lectura de `AAGY_ENV_DIR` desde `HKCU\Environment` en `aagy_config.load(start, environ)` (cuando `environ is None`), `local_model.load_settings` y `aagy_statusline.load_ui` seguían construyendo `env = dict(os.environ)` o `env = os.environ` antes de llamar a `aagy_config.load`, anulando el fallback en sesiones hijas que no heredaban la variable.
- **Objetivo**: Garantizar que `load_settings` y `load_ui` propaguen `environ` directamente (`None` por defecto) a `aagy_config.load` y evitar regresiones mediante test unitario dedicado.
- **Alcance**: `local_model.py`, `aagy_statusline.py`, espejos en `aagy-ecc/`, `.gitignore` y `test_aagy_config.py`.
- **Fuera de alcance**: Validación en tiempo de arranque de rutas rotas dentro de `HKCU\Environment\AAGY_ENV_DIR` (cubierta en `feat/aagy/local-llm-governance-telemetry`).

## 2. Las 5W

- **Who**: Subsistema `aagy_config.py`, `local_model.py`, `aagy_statusline.py` y sus espejos en `aagy-ecc/`.
- **What**: En procesos sin `AAGY_ENV_DIR` en `os.environ`, `local_model.load_settings()` y `aagy_statusline.load_ui()` ignoraban el registro `HKCU\Environment`, dejando `local_model.tool` y `ui` vacíos (`mode=auto` caía a `off`).
- **When**: Detectado y corregido el `2026-11-25` (resuelto en commit `7ce3470`, `2026-11-25T22:07:07Z` / `23:07:07+01:00`).
- **Where**: `local_model.load_settings()` y `aagy_statusline.load_ui()`.
- **Why / How**: Ambos llamadores sustituían `environ=None` por `os.environ` antes de invocar `aagy_config.load(start, environ)`, impidiendo entrar en la rama `if environ is None` que consulta `_user_env_dir()`.

## 3. Causa raíz (5 porqués)

1. ¿Por qué falló? -> `local_model.load_settings` y `aagy_statusline.load_ui` no leían `AAGY_ENV_DIR` desde `HKCU\Environment`.
2. ¿Por qué ocurrió esa condición? -> Pasaban `os.environ` no nulo a `aagy_config.load`, desactivando la condición `if environ is None`.
3. ¿Por qué no lo detectaron los tests? -> Los tests originales inyectaban `environ` explícito o usaban `monkeypatch.setenv` en `os.environ`.
4. ¿Por qué no había un guardrail? -> Faltaba un test unitario que comprobara `local_model.load_settings()` con `AAGY_ENV_DIR` ausente y `_user_env_dir` simulado.
5. ¿Por qué el diseño permitió que se propagara? -> El contrato de `environ=None` vs `os.environ` en `aagy_config.load` no tenía pruebas de extremo a extremo desde sus consumidores (`local_model`, `aagy_statusline`).

## 4. Acciones

| Tipo | Acción | Responsable | Prioridad | Estado |
| :--- | :--- | :--- | :--- | :--- |
| Mitigación | Propagar `environ` directo en `load_settings` y `load_ui` (`#137`, `7ce3470`) | `mantenedor` | P0 | Resuelto |
| Prevención | Test de regresión `test_windows_user_env_dir_fallback` en `test_aagy_config.py` | `mantenedor` | P1 | Resuelto |
| Prevención | Aviso en `SessionStart`/`status` y `local_status` visible cuando `AAGY_ENV_DIR` apunta a ruta inexistente | `Antigravity / mantenedor` | P1 | En progreso (`feat/aagy/local-llm-governance-telemetry`) |

## 5. Criterios de aceptación

- [x] **CA-01**: `test_windows_user_env_dir_fallback` falla sin la corrección y pasa con ella (`local_model.load_settings(tmp_path).tool_model == "demo:1b"`).
- [x] **CA-02**: `sync_aagy_ecc.py --check` confirma paridad entre `scripts/py/` y `aagy-ecc/scripts/py/`.

## 6. Paridad aagy ↔ aagy-ecc

Resuelto en ambos plugins en el mismo commit `7ce3470` (`scripts/py/` y `aagy-ecc/scripts/py/`).

## 7. Preguntas abiertas

- **P-01**: ¿Emitir aviso explícito en sesión cuando `HKCU\Environment\AAGY_ENV_DIR` apunta a un directorio inexistente? **Resuelta**: sí, mediante `local_status` visible en `auto` y `SessionStart` (`local_model_notice`) en `feat/aagy/local-llm-governance-telemetry`.

## 8. Referencias

- Commit `7ce3470` (`#137`) y [`scripts/py/tests/test_aagy_config.py`](../../scripts/py/tests/test_aagy_config.py)
- [`REQ_aagy_local_llm_governance_telemetry.md`](../06-backlog/plans/REQ_aagy_local_llm_governance_telemetry.md)
