---
description: Local model (Ollama) - status, on/off/auto and delegate simple tasks through the aagy-local MCP server.
---

# aagy-local

Modelo local con Ollama mediante el servidor MCP `aagy-local`, que el plugin registra en `.mcp.json`.

## Cuándo usarlo

Para ver o cambiar el modo del modelo local, medirlo o revisar su uso.

## Uso

```text
/aagy-local            # estado: modo pedido, modo efectivo, modelo
/aagy-local on|off|auto
/aagy-local bench      # mide precisión y tokens/s de los modelos configurados
/aagy-local usage      # resumen del registro de uso (sin contenido)
/aagy-local setup --tool <m> --only <m> --fim <m> [--pull]   # configura la máquina
```

## Qué hacer

Script: `"${CLAUDE_PLUGIN_ROOT}/scripts/py/local_model.py"` (en el repo aagy también
vale `scripts/py/local_model.py`). Usa `python3`, o `python` si no existe. Ejecuta
desde la carpeta del repo en el que trabajas.

1. Sin argumentos: `local_model.py status` y resume en una línea.
2. `on`, `off`, `auto`, `bench`, `usage`: `local_model.py <subcomando>`. Los modos se guardan como `local_model.mode` en
   `.governance/aagy.json`. Di que el cambio de herramientas MCP se ve en la próxima sesión.
3. `setup`: `local_model.py setup --no-agy` con los argumentos del usuario (Antigravity se registra desde su
   skill). Los modelos los elige el usuario; no los inventes.

## Reglas

1. Los modelos y la URL se leen con `aagy_config` (`local_model.*`); el plugin no trae nombres de modelo.
2. Al modelo local solo van tareas sencillas del catálogo (`local_run`). Lo que requiere pensar se queda en Claude; ante error o `truncated=true` insuficiente, aplica fallback en el modelo principal.
3. En `auto`/`tool`/`only`, `local_status` siempre está visible (pasa `root` si el MCP arrancó fuera del repo). En `off` queda vacío.
4. Con ficheros privados, usa `local_run` con `paths`: su contenido no entra en el contexto y la telemetría `.json` lo redacta (`log_redact_private=true`). La guarda `local_private_guard.py` protege `Read`/`Edit`/`MultiEdit`/`Write`/`NotebookEdit`, `Grep` y los comandos de shell que nombran ficheros privados según `private_policy`.
5. Gobernanza y diagnóstico completo: `doc/00-governance/LOCAL_LLM_GOVERNANCE.md` y DOC-16.

## Paridad

Antigravity: skill `aagy-local` de `aagy`. Mismo script y mismo servidor MCP.
