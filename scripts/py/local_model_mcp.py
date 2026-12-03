#!/usr/bin/env python3
"""
Servidor MCP genérico ``aecb-local`` (local_model_mcp.py).

Expone el modelo local (Ollama) al agente con solo dos herramientas genéricas:

- ``local_status``: modo pedido, modo efectivo y modelos disponibles.
- ``local_run(task, text | paths, params)``: ejecuta una tarea del catálogo
  declarativo (``classify``, ``summarize``, ``extract``, ``translate``,
  ``complete`` y las que añada el proyecto). Con ``paths`` el servidor lee los
  ficheros él mismo y solo devuelve el resultado.

El argumento ``root`` solo se acepta dentro de las raíces que negoció el cliente
(``roots/list``) o, sin ellas, dentro de la carpeta del servidor y de
``paths.workspace`` (capa de entorno o ``AECB_PATHS_WORKSPACE``).

Con el modo ``off``, o en ``auto`` sin Ollama, ``tools/list`` devuelve una lista
vacía: cero tokens en reposo. Protocolo MCP por stdio (JSON-RPC 2.0, un mensaje
por línea). Solo stdlib de Python. Se registra en aecb-claude (``.mcp.json`` del
plugin) y en Antigravity (``local_model.py register-agy``).
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, TextIO, Tuple
from urllib.parse import unquote, urlparse

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import aecb_config  # noqa: E402
import local_model as lm  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"
SERVER_VERSION = "1.1.0"
TOOL_STATUS = "local_status"
TOOL_RUN = "local_run"
ERR_METHOD = -32601
ERR_PARAMS = -32602
K_DESC = "description"
K_ROOT = "root"
K_WORKSPACE = "paths.workspace"
K_JSONRPC = "jsonrpc"
NOTIF_TOOLS_CHANGED = "notifications/tools/list_changed"


def _root_prop() -> Dict[str, Any]:
    return {"type": "string", K_DESC: "Ruta opcional del repositorio activo."}


def _tools(settings: lm.Settings, include_run: bool) -> List[Dict[str, Any]]:
    tasks = sorted(settings.tasks)
    tools: List[Dict[str, Any]] = [
        {
            "name": TOOL_STATUS,
            K_DESC: "Estado del modelo local (Ollama): modo, modelo y si responde.",
            "inputSchema": {"type": "object", "properties": {K_ROOT: _root_prop()}},
        }
    ]
    if include_run:
        tools.append({
            "name": TOOL_RUN,
            K_DESC: "Tarea sencilla o de codificación básica en el modelo local (classify, summarize, extract, "
                    "translate, complete, code_gen, code_refactor, code_test, code_prompt). "
                    "Usa paths para ficheros privados: su contenido no vuelve al contexto.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "task": {"type": "string", "enum": tasks},
                    "text": {"type": "string"},
                    "paths": {"type": "array", "items": {"type": "string"}},
                    "params": {"type": "object", K_DESC: "prompt, language, framework, constraints, labels, fields, target_lang, max_words..."},
                    "model_role": {"type": "string", "enum": [lm.ROLE_AUTO, lm.ROLE_TOOL, lm.ROLE_CODE], K_DESC: "Rol opcional de modelo (tool o code)."},
                    K_ROOT: _root_prop(),
                },
                "required": ["task"],
            },
        })
    return tools


def _uri_to_path(uri: str) -> Optional[Path]:
    if not uri:
        return None
    if not uri.startswith("file://"):
        candidate = Path(uri).expanduser()
        return candidate.resolve() if candidate.is_dir() else None
    parsed = urlparse(uri)
    raw_path = unquote(parsed.path)
    if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
        raw_path = raw_path[1:]
    candidate = Path(raw_path)
    return candidate.resolve() if candidate.is_dir() else None


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


class Server:
    """Estado mínimo del servidor: la configuración se relee en cada tools/list y call_tool."""

    def __init__(self, root: Optional[Path] = None, stdout: Optional[TextIO] = None) -> None:
        self.root = (root or Path.cwd()).resolve()
        self._stdout = stdout
        self._client_roots: List[Path] = []
        self._last_tools_sig: Optional[Tuple[str, ...]] = None

    def _allowed_roots(self) -> List[Path]:
        """Perímetro de lectura: las raíces que negoció el cliente; si no hay (Antigravity registra el
        servidor global), la del servidor más ``paths.workspace`` de la capa de entorno o ``AECB_PATHS_WORKSPACE``
        (el repo consumidor no puede ampliarlo: es una clave de ``ENV_ONLY_KEYS``)."""
        if self._client_roots:
            return list(self._client_roots)
        allowed = [self.root]
        workspace = str(aecb_config.load(self.root).get(K_WORKSPACE) or "").strip()
        if workspace:
            allowed.append(Path(workspace).expanduser().resolve())
        return allowed

    def _effective_root(self, args: Optional[Dict[str, Any]] = None) -> Path:
        raw = str((args or {}).get(K_ROOT) or "").strip()
        if raw:
            candidate = Path(raw).expanduser().resolve()
            if not candidate.is_dir():
                raise lm.LocalModelError(f"Raíz de proyecto inexistente: {raw}")
            if not any(_is_within(candidate, allowed) for allowed in self._allowed_roots()):
                raise lm.LocalModelError(f"Raíz fuera del workspace autorizado: {raw}")
            return candidate
        return self._allowed_roots()[0]

    def settings(self, root: Optional[Path] = None) -> lm.Settings:
        return lm.load_settings(root or self._effective_root())

    def _notify_if_changed(self, tool_names: Tuple[str, ...]) -> None:
        prev = self._last_tools_sig
        self._last_tools_sig = tool_names
        if prev is not None and prev != tool_names and self._stdout is not None:
            note = {K_JSONRPC: "2.0", "method": NOTIF_TOOLS_CHANGED}
            self._stdout.write(json.dumps(note, ensure_ascii=False) + "\n")
            self._stdout.flush()

    def list_tools(self) -> Dict[str, Any]:
        settings = self.settings()
        if settings.mode == lm.MODE_OFF:
            self._notify_if_changed(())
            return {"tools": []}
        status = lm.get_status(settings)
        tools = _tools(settings, status.effective == lm.MODE_TOOL)
        self._notify_if_changed(tuple(t["name"] for t in tools))
        return {"tools": tools}

    def call_tool(self, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("name")
        args = params.get("arguments") or {}
        if name not in (TOOL_STATUS, TOOL_RUN):
            raise KeyError(name)
        try:
            root = self._effective_root(args)
            settings = self.settings(root)
            if name == TOOL_STATUS:
                payload: Dict[str, Any] = asdict(lm.get_status(settings))
            elif settings.mode == lm.MODE_OFF:
                payload = {"error": "Modelo local desactivado (mode=off)."}
            else:
                payload = lm.run_task(settings, args, root)
        except lm.LocalModelError as exc:
            payload = {"error": str(exc)}
        is_error = "error" in payload
        return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": is_error}

    def handle(self, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = message.get("method", "")
        msg_id = message.get("id")
        if method == "notifications/roots/list_changed":
            return None
        if msg_id is None and method:
            return None  # notificación (p. ej. notifications/initialized)
        if msg_id is not None and "result" in message and method == "":
            return None
        try:
            result = self._dispatch(method, message.get("params") or {})
        except KeyError as exc:
            code = ERR_PARAMS if method == "tools/call" else ERR_METHOD
            return {K_JSONRPC: "2.0", "id": msg_id, "error": {"code": code, "message": f"No soportado: {exc}"}}
        return {K_JSONRPC: "2.0", "id": msg_id, "result": result}

    def set_roots(self, roots: List[Dict[str, Any]]) -> None:
        resolved = [_uri_to_path(str(item.get("uri") or "")) for item in roots if isinstance(item, dict)]
        self._client_roots = [p for p in resolved if p is not None]

    def _dispatch(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if method == "initialize":
            return {
                "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                "capabilities": {"tools": {"listChanged": True}},
                "serverInfo": {"name": lm.SERVER_NAME, "version": SERVER_VERSION},
            }
        if method == "ping":
            return {}
        if method == "roots/list":
            return {"roots": [{"uri": self.root.as_uri(), "name": self.root.name}]}
        if method == "tools/list":
            return self.list_tools()
        if method == "tools/call":
            return self.call_tool(params)
        raise KeyError(method)


def serve(stdin: TextIO, stdout: TextIO, server: Optional[Server] = None) -> None:
    srv = server or Server(stdout=stdout)
    if srv._stdout is None:
        srv._stdout = stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict) and "result" in message and isinstance(message["result"], dict):
            if "roots" in message["result"] and isinstance(message["result"]["roots"], list):
                srv.set_roots(message["result"]["roots"])
            continue
        response = srv.handle(message)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding=lm.ENCODING)
    serve(sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
