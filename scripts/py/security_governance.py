#!/usr/bin/env python3
"""
Gobernanza de seguridad del repo (security_governance.py).

- ``EXCEPTIONS.md``: excepciones a controles o CVE. Una entrada no vale si está
  caducada, no tiene ``compensating_control`` o ``owner == approver`` (con
  ``require_separation_of_duties``, activo por defecto).
- ``doctor_findings``: el check DOC-18 de los dos doctores (política cargada con
  la regla "solo endurecer" de security_policy.py más las excepciones).

Uso::

    python security_governance.py check [--repo <raíz>]

Solo stdlib. Se espeja en aagy-ecc/scripts/py/ mediante sync_aagy_ecc.py.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import datetime as dt
from pathlib import Path
import re
import sys
from typing import List, Mapping, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import security_policy as sp  # noqa: E402

ENCODING = "utf-8"
COL_CONTROL = "control_or_cve"
COL_COMPENSATING = "compensating_control"
EXCEPTION_COLUMNS: Tuple[str, ...] = (
    "id", COL_CONTROL, "justification", "risk", COL_COMPENSATING,
    "owner", "approver", "review_date", "expiry_date", "remediation_plan",
)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class ExceptionEntry:
    """Una fila de EXCEPTIONS.md."""
    values: Tuple[Tuple[str, str], ...]
    line: int

    def get(self, key: str) -> str:
        return dict(self.values).get(key, "")


def _cells(line: str) -> List[str]:
    return [c.strip().strip("`").strip() for c in line.strip().strip("|").split("|")]


def parse_exceptions(text: str) -> Tuple[List[ExceptionEntry], List[str]]:
    """Lee la primera tabla con columna ``id`` y ``control_or_cve``."""
    entries: List[ExceptionEntry] = []
    header: List[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.lstrip().startswith("|"):
            if header and entries:
                break
            continue
        cells = _cells(line)
        if not header:
            lowered = [c.lower() for c in cells]
            if "id" in lowered and COL_CONTROL in lowered:
                header = lowered
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        entries.append(ExceptionEntry(tuple(zip(header, cells)), number))
    if not header:
        return [], []
    missing = [c for c in EXCEPTION_COLUMNS if c not in header]
    return entries, ([f"faltan columnas: {', '.join(missing)}"] if missing else [])


def _parse_date(raw: str) -> Optional[dt.date]:
    if not _DATE_RE.match(raw):
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        return None


def entry_problems(entry: ExceptionEntry, today: dt.date, policy: sp.SecurityPolicy) -> List[str]:
    ref = f"{entry.get('id') or '?'} (línea {entry.line})"
    problems = []
    expiry = _parse_date(entry.get("expiry_date"))
    if expiry is None:
        problems.append(f"{ref}: expiry_date ausente o no es AAAA-MM-DD")
    elif expiry < today:
        problems.append(f"{ref}: caducada el {expiry.isoformat()}")
    if not entry.get(COL_COMPENSATING) or entry.get(COL_COMPENSATING) in ("-", "—"):
        problems.append(f"{ref}: sin control compensatorio")
    owner, approver = entry.get("owner").lower(), entry.get("approver").lower()
    if policy.require_separation_of_duties and owner and owner == approver:
        problems.append(f"{ref}: owner y approver son la misma persona")
    if not entry.get(COL_CONTROL):
        problems.append(f"{ref}: sin control_or_cve")
    return problems


def exceptions_report(root: Path, policy: sp.SecurityPolicy,
                      today: Optional[dt.date] = None) -> Tuple[List[ExceptionEntry], List[str], frozenset]:
    """(entradas, problemas, controles exceptuados con una excepción válida)."""
    path = root / policy.exceptions_file
    if not path.is_file():
        return [], [], frozenset()
    entries, problems = parse_exceptions(path.read_text(encoding=ENCODING, errors="replace"))
    day = today or dt.date.today()
    waived = set()
    for entry in entries:
        found = entry_problems(entry, day, policy)
        problems.extend(found)
        if not found:
            waived.add(entry.get(COL_CONTROL))
    return entries, problems, frozenset(waived)


# --------------------------------------------------------------------------- doctor (DOC-18)


def doctor_findings(start: Optional[Path] = None,
                    environ: Optional[Mapping[str, str]] = None) -> Tuple[str, str, List[str]]:
    """(estado, mensaje, evidencias) para DOC-18."""
    root_dir = sp._git_root(start or Path.cwd())
    loaded = sp.load_policy(root_dir, environ)
    if not loaded.declared:
        return sp.STATUS_SKIP, "Sin política de seguridad declarada (modo warn por defecto).", []
    policy = loaded.policy
    _entries, problems, _waived = exceptions_report(root_dir, policy)
    evidence = [f"error: {e}" for e in loaded.errors]
    evidence += [f"ignorado (solo endurecer): {i}" for i in loaded.ignored]
    evidence += [f"excepción: {p}" for p in problems]
    summary = f"modo {policy.mode}, fail-closed {'sí' if policy.fail_closed else 'no'}"
    if loaded.errors or (problems and policy.enforcing):
        return sp.STATUS_FAIL, f"Política de seguridad con errores ({summary}).", evidence
    if evidence:
        return sp.STATUS_WARN, f"Política de seguridad con avisos ({summary}).", evidence
    return sp.STATUS_PASS, f"Política de seguridad válida ({summary}).", evidence


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding=ENCODING)
    parser = argparse.ArgumentParser(description="Política y excepciones de seguridad (DOC-18).")
    parser.add_argument("command", choices=("check",))
    parser.add_argument("--repo", type=Path, default=None)
    args = parser.parse_args(argv)
    status, message, evidence = doctor_findings(args.repo or Path.cwd())
    print(f"[security] {status} {message}")
    for line in evidence:
        print(f"  - {line}")
    return 1 if status == sp.STATUS_FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
