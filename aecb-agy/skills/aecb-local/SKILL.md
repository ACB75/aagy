---
name: aecb-local
description: "Local model (Ollama) switch and status: auto/off/tool, delegate simple tasks via aecb-local MCP."
metadata:
  origin: AECB
---

# aecb-local

Modelo local con Ollama en Antigravity. Es el equivalente del comando `/aecb-local`
de Claude Code: los dos usan `<PLUGIN>/scripts/py/local_model.py` y el mismo servidor MCP
`aecb-local` (`<PLUGIN>/scripts/py/local_model_mcp.py`).

## Cuándo usarla

- El usuario pide "modelo local", "Ollama", `/aecb-local`, encenderlo, apagarlo o ver su estado.
- Después de instalar `aecb`, para registrar el servidor MCP en Antigravity.

## Uso

```text
/aecb-local            # estado: modo pedido, modo efectivo, modelo
/aecb-local on|off|auto
/aecb-local bench      # mide precisión y tokens/s de los modelos configurados
/aecb-local usage      # resumen del registro de uso (sin contenido)
/aecb-local register   # registra aecb-local en mcp_config.json de Antigravity
/aecb-local setup --tool <m> --code <m> --only <m> --fim <m> [--pull]   # configura la máquina
```

## Qué hacer

Script: `<source_repo>/scripts/py/local_model.py`, con `source_repo` de
`~/.gemini/config/plugins/aecb-agy/.aecb-install.json` (en el repo aecb, `<PLUGIN>/scripts/py/local_model.py`).
Ejecuta desde la carpeta del repo en el que trabajas.

1. Sin argumentos: `local_model.py status` y resume en una línea.
2. `on`, `off`, `auto`, `bench`, `usage`: `local_model.py <subcomando>`. Los modos se guardan como `local_model.mode` en `.governance/aecb.json`.
3. `setup`: `local_model.py setup` con los argumentos del usuario. Los modelos los elige el usuario; no los inventes.
4. `register`: `local_model.py register-agy` y pide reiniciar Antigravity para que cargue el servidor.

## Reglas

1. Los modelos y la URL se leen con `aecb_config` (`local_model.*`); el plugin no trae nombres de modelo.
2. Al modelo local solo van tareas sencillas de texto (`classify`, `summarize`, `extract`, `translate`, `complete`) y codificación básica con `params.prompt` (`code_gen`, `code_refactor`, `code_test`, `code_prompt` vía `local_model.code`, con fallback `code -> only -> tool`). Lo que requiere pensar o editar múltiples archivos se queda en Gemini/Claude; si `local_run` falla o trunca (`truncated=true`) de forma insuficiente, asume el fallback en el modelo principal.
3. En `auto`/`tool`/`only`, `local_status` siempre está visible (pasa `root` si el MCP arrancó fuera del repo). En `off` queda vacío.
4. Con ficheros privados, usa `local_run` con `paths`: su contenido no entra en el contexto y la telemetría `.json` lo redacta (`log_redact_private=true`). La guarda `local_private_guard.py` protege `read_file`/`view_file`/`edit_file`/`write_file`/`grep_search` y `run_command` según `private_policy`.
5. Gobernanza y diagnóstico completo: `doc/00-governance/LOCAL_LLM_GOVERNANCE.md` y DOC-16.

## Paridad

Claude Code: comando `/aecb-local` de `aecb-claude`. Mismo script y mismo servidor MCP.
