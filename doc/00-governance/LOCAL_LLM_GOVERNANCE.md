# Gobernanza y Uso de Modelos Locales (`LOCAL_LLM_GOVERNANCE.md`)

> **Versión**: `1.0.0` | **Ámbito**: `aecb` (Antigravity) ↔ `aecb-claude` (Claude Code)
> **Motores**: [`local_model.py`](../../scripts/py/local_model.py), [`local_model_mcp.py`](../../scripts/py/local_model_mcp.py), [`local_model_telemetry.py`](../../scripts/py/local_model_telemetry.py), [`local_private_guard.py`](../../scripts/py/local_private_guard.py)
> **Diagrama**: [`DGRM_aecb_local_llm_telemetry_flow.mmd`](../01-architecture/dgrms/DGRM_aecb_local_llm_telemetry_flow.mmd)

---

## 1. Principios e invariantes

1. **Plugin 100 % agnóstico (`consumer_refs`)**: El plugin no incluye nombres de modelos, URLs concretas de máquina ni referencias a proyectos consumidores. Toda parametrización entra por las 3 capas de [`aecb_config.py`](../../scripts/py/aecb_config.py) (`AECB_*` > `.governance/aecb.json` > `<AECB_ENV_DIR>/aecb/env.json`).
2. **Presupuesto `$0` por defecto (`AECB_BUDGET=0`)**: La ejecución local con Ollama tiene prioridad frente a cualquier API cloud de pago; nunca se habilitan servicios de pago sin `budget > 0`.
3. **Cero secretos en configuración**: Ni `env.json` ni `.governance/aecb.json` almacenan tokens ni claves. Cualquier credencial (por ejemplo, para el *session sink* HTTP) se referencia exclusivamente mediante el nombre de variable de entorno (`token_env` / `secrets_env`).
4. **Paridad multi-harness**: Un único código fuente en `scripts/py/`, espejado a `aecb-claude/scripts/py/` mediante [`sync_harness.py`](../../scripts/py/sync_harness.py) y verificado por `DOC-16` / `DOC-17`.

---

## 2. Modos de operación y activación MCP

| Modo (`local_model.mode`) | `local_status` en MCP | `local_run` en MCP | Comportamiento |
| :--- | :--- | :--- | :--- |
| `auto` (defecto) | Expuesto | Expuesto solo si Ollama responde y `local_model.tool` existe | Autodiagnóstico sin shell; `effective=tool` si hay modelo, `off` en caso contrario |
| `off` | Oculto (`tools: []`) | Oculto y rechazado en `call_tool` | Cero tokens en reposo; bloqueo estricto de ejecución |
| `tool` | Expuesto | Expuesto (si falla Ollama/modelo, `DOC-16` falla y `SessionStart` avisa) | Uso forzado como herramienta delegada |
| `only` | Expuesto | Según disponibilidad de `local_model.tool` | Sesión completa sin modelo en la nube (`only --harness claude\|agy`) |

- **Resolución de workspace**: El servidor MCP [`local_model_mcp.py`](../../scripts/py/local_model_mcp.py) acepta el parámetro opcional `root` en `local_status`/`local_run` y soporta `roots/list`, permitiendo que una instancia registrada globalmente resuelva `.governance/aecb.json` y `paths` del repositorio activo.
- **Refresco dinámico**: `initialize` anuncia `capabilities.tools.listChanged = true` y emite `notifications/tools/list_changed` cuando cambia el conjunto efectivo de herramientas.

---

## 3. Política de routing y fallback

1. **Qué va al modelo local (`local_run`)**:
   - Tareas declarativas de texto (`model_role="tool"`): `classify`, `summarize`, `extract`, `translate`, `complete` y las extensiones declaradas en `local_model.tasks`.
   - Tareas de codificación básica con `params.prompt` (`model_role="code"` usando `local_model.code`, con cadena de fallback `code → only → tool` salvo `strict_code_model=true`): `code_gen`, `code_refactor`, `code_test` y `code_prompt`. Nunca escriben en disco ni ejecutan comandos: devuelven borrador para revisión y verificación del modelo principal.
   - Análisis preliminar de ficheros privados declarados en `local_model.private_globs` mediante `paths` (el contenido no entra al contexto del modelo principal).
2. **Qué permanece en el modelo principal (Gemini / Claude)**:
   - Diseño arquitectónico, planificación multiarchivo, depuración profunda, revisión de seguridad/código, ediciones complejas y decisiones de ciclo de vida.
3. **Resiliencia y fallback**:
   - `chat_raw` ejecuta `local_run` con `think=False` para minimizar latencia y consumo.
   - Las tareas con `format="json"` validan la salida parseando JSON y realizan como máximo **1 reintento** acotado; si persiste inválido, devuelven error estructurado.
   - Si `local_run` devuelve error o `truncated=True` insuficiente para la tarea, el agente principal asume la tarea o la divide en bloques explícitos (con confirmación si aplica `private_globs`).

---

## 4. Privacidad y `private_globs`

- La guarda [`local_private_guard.py`](../../scripts/py/local_private_guard.py) se ejecuta en `PreToolUse` sobre operaciones de lectura y edición (`read_file`, `view_file`, `edit_file`, `write_file` en Antigravity; `Read`, `Edit`, `MultiEdit`, `Write`, `NotebookRead`, `NotebookEdit` en Claude Code).
- Soporta patrones recursivos (`**`, p. ej. `secrets/**`, `**/*.env`).
- Política configurable mediante `local_model.private_policy` en `.governance/aecb.json`:
  - `ask` (defecto): `force_ask` en Antigravity / `ask` en Claude Code, proponiendo `local_run(task, paths=[...])`.
  - `block`: devuelve `deny` estricto evitando cualquier lectura en la nube.
- **Redacción obligatoria en telemetría**: Con `local_model.log_redact_private=true` (defecto), cualquier llamada `local_run` sobre `paths` privados redacta `prompt` y `response` como `"[REDACTED: private_glob]"` (`private_redacted: true`), conservando únicamente las métricas `analytics`.

---

## 5. Telemetría `.json` de sesiones y *session sink* HTTP

1. **Almacenamiento local (gitignored)**:
   - Cada llamada a `run_task` actualiza atómicamente `.git/aecb-local/sessions/<session_id>.json` (bajo lock entre procesos; rotación por defecto: `session_log_max_files = 50` y `session_log_max_prompts = 200` por sesión) manteniendo también `.git/aecb-local/usage.jsonl` sin contenido por retrocompatibilidad.
   - Cada entrada en `prompts[]` registra `id`, `timestamp`, `role`, `task`, `model`, `prompt`, `response`, `private_redacted` y `analytics` (`duration_ms`, `load_ms`, `prompt_tokens`, `completion_tokens`, `tokens_per_s`, `chars_in`, `chars_out`, `truncated`, `ok`, `error`), más agregados totales en la raíz de la sesión.
2. **Auto-actualización (*session sink* agnóstico)**:
   - Configurado opcionalmente bajo `local_model.session_sink`: `enabled` (`false` por defecto), `url`, `token_env`, `timeout_s` (acotado a `2.0..5.0`, defecto `3.0`) y `source` (`"aecb-local"` por defecto).
   - Emite `POST` con payload `{"sessionId", "title", "source", "rawJson"}` tras cada `local_run` y como respaldo en hook `Stop` (`--flush --quiet`), siempre **fail-open** (un error o timeout de red nunca bloquea al agente).

---

## 6. Compuertas de verificación

- `python scripts/py/aecb_doctor.py --only DOC-16,DOC-17` y `/aecb-claude-doctor`: validan entorno, modelos, existencia del script MCP registrado, URL del `session_sink` y conteo de sesiones `.json`.
- `python scripts/py/consumer_refs.py`: `0` referencias a proyectos consumidores o máquinas.
- `python scripts/py/sync_harness.py --check` y `audit_plugin_parity.py`: paridad `IN_SYNC`.
- `python scripts/py/ci_local.py run`: suite completa en verde (presupuesto `$0`).
