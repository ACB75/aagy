# Manual: Modelo Local con Ollama (`MANUAL_local_model.md`)

> **Motor**: [`local_model.py`](../../../scripts/py/local_model.py) | [`local_model_telemetry.py`](../../../scripts/py/local_model_telemetry.py)
> **Gobernanza**: [`LOCAL_LLM_GOVERNANCE.md`](../../00-governance/LOCAL_LLM_GOVERNANCE.md)
> **Claude Code**: `/aecb-local` | **Antigravity**: skill `aecb-local` | **Doctor**: DOC-16

---

## 1. Qué hace

El harness puede delegar tareas sencillas (clasificar, resumir, extraer, traducir,
completar) en un modelo local de Ollama y, si se pide, trabajar solo con modelos
locales. Sin Ollama todo sigue igual: el modo `auto` se queda en `off`.

| Modo | Qué pasa |
| :--- | :--- |
| `auto` (por defecto) | Expone `local_status` para diagnóstico; si Ollama responde y tiene `local_model.tool`, expone también `local_run`. |
| `off` | El servidor no expone herramientas (`tools: []`) y `call_tool` rechaza `local_run`. |
| `tool` | Como `auto`, pero forzado: DOC-16 falla si Ollama no responde y `SessionStart` avisa en Claude Code. |
| `only` | Sesión sin modelo en la nube (sección 4). |

## 2. Configuración

El plugin no trae nombres de modelo. Se leen con `aecb_config` (DOC-17):

```json
{
  "local_model": {
    "url": "http://localhost:11434",
    "tool": "<modelo de herramienta>",
    "only": "<modelo con llamadas a herramientas>",
    "fim": "<modelo de autocompletado>",
    "num_ctx": 8192
  }
}
```

- Modelos y URL: en `<AECB_ENV_DIR>/aecb/env.json` (la máquina).
- Lo del proyecto (`private_globs`, `tasks`, `mode`): en `.governance/aecb.json`.
- Atajos que mandan sobre los ficheros: `AECB_LOCAL_MODEL`, `AECB_OLLAMA_URL`,
  `AECB_LOCAL_MODEL_NAME`, `AECB_LOCAL_AGENT_MODEL`, `AECB_LOCAL_FIM_MODEL`,
  `AECB_LOCAL_NUM_CTX`, `AECB_LOCAL_TIMEOUT_S`.

La forma rápida de configurar una máquina es `setup`. Escribe solo la sección `local_model` de
`env.json` (el resto se conserva), comprueba qué modelos faltan en Ollama, los descarga con `--pull`
y registra el servidor MCP en Antigravity con el Python actual:

```text
python scripts/py/local_model.py setup --tool <modelo> --only <modelo> --fim <modelo> [--pull]
python scripts/py/local_model.py setup --env-dir <carpeta privada> ...   # si AECB_ENV_DIR no está
```

Claude Code no necesita registro: `aecb-claude` trae el servidor en su `.mcp.json`. Los dos harness
lo leen de `AECB_ENV_DIR`, así que esa variable tiene que estar en el entorno del usuario, no solo
en una terminal. Con Ollama y el modelo de herramienta descargado, el modo `auto` pasa a `tool` sin
más pasos; `local_model.py off` lo apaga.

Tareas propias: `local_model.tasks` añade una tarea (`instruction`, `params`,
`format` `text` o `json`, `max_chars`) o quita una con `null`. En `format="json"`, `run_task` valida JSON y reintenta una vez si falla.

Registro y *session sink* (`.git/aecb-local/sessions/<session_id>.json`). `session_sink`, `log_redact_private` y `url` van en `<AECB_ENV_DIR>/aecb/env.json` (o en variables `AECB_*`): si aparecen en `.governance/aecb.json` se ignoran y el doctor avisa (DOC-17), porque un repo no confiable podría redirigir datos:

```json
{
  "local_model": {
    "private_policy": "ask",
    "log_redact_private": true,
    "session_log_max_files": 50,
    "session_log_max_prompts": 200,
    "session_sink": {
      "enabled": false,
      "url": "http://127.0.0.1:8080/api/v1/sessions/import",
      "token_env": "AECB_SINK_TOKEN",
      "timeout_s": 3.0,
      "source": "aecb-local"
    }
  }
}
```

- Cada fichero de sesión guarda como mucho `session_log_max_prompts` prompts (200 por defecto; se conservan los más recientes) y se escribe bajo un lock entre procesos (`<sesión>.json.lock`, `file_lock.py`), porque el servidor MCP y el hook `Stop` escriben a la vez.
- Con `log_redact_private: true` (por defecto), los prompts/respuestas procedentes de `private_globs` se redactan como `[REDACTED: private_glob]` conservando las métricas `analytics`.
- `token_env` debe empezar por `AECB_`; con otro nombre se envía sin cabecera `Authorization`. La URL del sink y la de Ollama solo admiten `http`/`https` sin credenciales (`usuario:clave@`).
- `private_globs` se une entre capas y `private_policy` toma la más estricta: el repo solo puede endurecer.
- El *session sink* envía `POST` fail-open (`{"sessionId", "title", "source", "rawJson"}`) tras cada `local_run` y como respaldo en el hook `Stop` (`local_model_telemetry.py --flush --quiet`).

## 3. Uso diario

```text
python scripts/py/local_model.py status        # modo pedido y efectivo
python scripts/py/local_model.py on|off|auto   # guarda local_model.mode
python scripts/py/local_model.py bench         # precisión y tokens/s
python scripts/py/local_model.py usage         # resumen de usage.jsonl y sesiones .json
python scripts/py/local_model.py register-agy  # registra el servidor en Antigravity (usa sys.executable)
python scripts/py/local_model.py setup ...     # configura la máquina (sección 2)
```

En Antigravity, `install.ps1` / `install.sh` (`-Target agy`) registran `aecb-local` automáticamente de forma idempotente (salvo `-NoRegisterMcp` / `AECB_NO_REGISTER_MCP=1`). Tanto `local_status` como `local_run` admiten el parámetro opcional `root` (y `roots/list`) para resolver `.governance/aecb.json` y `paths` del repositorio activo.
En Claude Code, `aecb-claude` registra el servidor en su `.mcp.json`. Los ficheros de
`local_model.private_globs` (incluidos globs `**`) pasan por la guarda `local_private_guard.py`: Claude Code
pregunta antes de leerlos (`ask` sobre `Read|Edit|MultiEdit|Write|NotebookEdit`, `Grep` sobre una carpeta que los contiene y comandos `Bash`/`PowerShell` que los nombran) y Antigravity también (`force_ask` sobre `read_file|view_file|edit_file|write_file|grep_search` y `run_command`), o bloquea con `deny` si `private_policy="block"`. En los dos casos el motivo propone `local_run` con `paths`. La detección en shell es heurística (rutas que aparecen en el comando): es defensa en profundidad, no una frontera.

## 4. Modo solo local

```text
python scripts/py/local_model.py only --harness claude [-- <argumentos de claude>]
python scripts/py/local_model.py only --harness agy
```

- **Claude Code**: fija `ANTHROPIC_BASE_URL` (la URL de Ollama), `ANTHROPIC_AUTH_TOKEN=ollama`,
  `ANTHROPIC_API_KEY=""` y `AECB_LOCAL_MODEL=only` solo para ese proceso y lanza
  `claude --model <local_model.only>`. El SessionStart lo anuncia e inyecta reglas reducidas.
  Ollama recomienda 64k de contexto (`OLLAMA_CONTEXT_LENGTH`); por debajo de 32k avisa.
- **Antigravity**: el editor no admite Ollama como modelo principal, así que usa el
  SDK (`pip install google-antigravity`) con `LocalOpenAIAgentConfig` contra
  `<url>/v1`, en un bucle de terminal. Sin el SDK, lo dice y no hace nada más.

## 5. Autocompletado (Tab) en VS Code y Antigravity

1. Instala la extensión Continue en el editor.
2. `ollama pull <modelo-fim>` (el de `local_model.fim`).
3. Copia [`continue-config.yaml`](../../../aecb-agy/skills/aecb-local/templates/continue-config.yaml)
   a `~/.continue/config.yaml` y cambia `<modelo-fim>`. Los dos editores comparten ese fichero.
4. Desactiva en Continue el chat y el agente: solo se usa el rol `autocomplete`.
   El chat sigue en Claude Code o Antigravity con sus suscripciones.

DOC-16 avisa si `local_model.fim` está configurado y el modelo no está descargado.
