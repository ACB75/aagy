#!/usr/bin/env python3
"""
Auditoría sin PII del proxy MCP opcional (mcp_audit.py, RF-17).

Una línea JSON por llamada a una meta-tool en ``.git/aecb-llm/mcp-audit.jsonl``:
momento, meta-tool, rol, servidor, herramienta, resultado y duración. Nunca
argumentos, consultas, resultados ni cabeceras. Escribir la auditoría nunca
rompe la llamada: si falla, se descarta la línea.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time
from typing import Optional

import aecb_llm_env

AUDIT_FILE = "mcp-audit.jsonl"
MAX_FIELD_CHARS = 128

OUTCOME_OK = "ok"
OUTCOME_DENIED = "denied"
OUTCOME_NOT_CONFIRMED = "not_confirmed"
OUTCOME_ERROR = "error"


@dataclass(frozen=True)
class AuditEvent:
    meta_tool: str
    role: str
    outcome: str
    server: str = ""
    tool: str = ""
    duration_ms: int = 0
    confirmation: str = ""


class AuditLog:
    """Registro de solo añadir. ``path=None`` lo desactiva (pruebas o sin estado)."""

    def __init__(self, path: Optional[Path]) -> None:
        self.path = path

    @classmethod
    def for_root(cls, root: Optional[Path] = None) -> "AuditLog":
        return cls(aecb_llm_env.state_dir(root) / AUDIT_FILE)

    def record(self, event: AuditEvent) -> None:
        if self.path is None:
            return
        line = {key: (value[:MAX_FIELD_CHARS] if isinstance(value, str) else value)
                for key, value in asdict(event).items()}
        line["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding=aecb_llm_env.ENCODING) as handle:
                handle.write(json.dumps(line, ensure_ascii=False) + "\n")
        except OSError:
            return
