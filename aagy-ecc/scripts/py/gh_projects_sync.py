#!/usr/bin/env python3
"""
Sincronización local de GitHub Projects v2 (gh_projects_sync.py).

Mantiene actualizados los tableros de proyecto y el tablero global de portfolio
sin consumir minutos de GitHub Actions (presupuesto $0):
- Autodescubre proyectos abiertos cuyo título contenga ``portfolio`` /
  ``mission control`` más el proyecto específico del repositorio actual (o los
  números declarados en ``github.projects`` mediante ``aagy_config``).
- Actualiza el campo ``Status`` al abrir/publicar PR (``in_review``), fusionar
  o cerrar (``done``) y asegura que toda issue abierta esté presente y sin
  estado ``Done``.

Siempre fail-open cuando se invoca desde hooks o ``complete_task_pr.py``.
Solo stdlib. Se espeja en aagy-ecc/scripts/py/ mediante sync_aagy_ecc.py.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import aagy_config  # noqa: E402

ENCODING = "utf-8"
KEY_GH_PROJECTS = "github.projects"
PORTFOLIO_MARKERS = ("portfolio", "mission control", "overview", "general")
STATUS_SYNONYMS: Dict[str, Tuple[str, ...]] = {
    "backlog": ("backlog",),
    "ready": ("ready", "todo"),
    "in_progress": ("in progress",),
    "in_review": ("in review",),
    "blocked": ("blocked",),
    "done": ("done",),
}
_REMOTE_RE = re.compile(r"[:/]([^/:]+)/([^/]+?)(?:\.git)?$")
_GRAPHQL_UPDATE_FIELD = (
    "mutation($projectId:ID!,$itemId:ID!,$fieldId:ID!,$optionId:String!){"
    "updateProjectV2ItemFieldValue(input:{projectId:$projectId,itemId:$itemId,"
    "fieldId:$fieldId,value:{singleSelectOptionId:$optionId}}){projectV2Item{id}}}"
)

Runner = Callable[[Sequence[str], Path], Tuple[int, str]]


def default_runner(argv: Sequence[str], cwd: Path) -> Tuple[int, str]:
    """Ejecuta un subproceso devolviendo (returncode, stdout) sin lanzar excepción."""
    try:
        proc = subprocess.run(
            list(argv),
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding=ENCODING,
            errors="replace",
            check=False,
        )
    except OSError as exc:
        return 127, str(exc)
    return proc.returncode, (proc.stdout or "").strip()


def resolve_repo_slug(repo_root: Path, run: Runner = default_runner) -> Tuple[str, str]:
    """Devuelve (owner, repo) desde origin o el nombre del directorio."""
    code, remote = run(["git", "remote", "get-url", "origin"], repo_root)
    if code == 0 and remote:
        match = _REMOTE_RE.search(remote.strip())
        if match:
            return match.group(1), match.group(2)
    return "", repo_root.resolve().name


def _parse_configured_numbers(raw: Any) -> List[int]:
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, str):
        items = [part.strip() for part in raw.replace(",", " ").split() if part.strip()]
    else:
        return []
    numbers: List[int] = []
    for item in items:
        try:
            num = int(item)
        except (TypeError, ValueError):
            continue
        if num > 0 and num not in numbers:
            numbers.append(num)
    return numbers


def discover_projects(
    owner: str,
    repo_name: str,
    repo_root: Path,
    run: Runner = default_runner,
) -> List[Dict[str, Any]]:
    """Lista los proyectos objetivo (configurados en github.projects o autodescubiertos)."""
    if not owner:
        return []
    code, raw = run(["gh", "project", "list", "--owner", owner, "--format", "json"], repo_root)
    if code != 0 or not raw:
        return []
    try:
        projects = json.loads(raw).get("projects") or []
    except (ValueError, AttributeError):
        return []

    configured = _parse_configured_numbers(aagy_config.get(KEY_GH_PROJECTS, start=repo_root))
    repo_token = repo_name.lower()
    selected: List[Dict[str, Any]] = []
    for proj in projects:
        if proj.get("closed"):
            continue
        num = int(proj.get("number") or 0)
        title = str(proj.get("title") or "").lower()
        if configured:
            if num in configured:
                selected.append(proj)
            continue
        is_portfolio = any(marker in title for marker in PORTFOLIO_MARKERS) or "projects" in title.split()
        is_repo = bool(repo_token) and repo_token in title
        if is_portfolio or is_repo:
            selected.append(proj)
    return selected


def match_status_option(options: Sequence[Dict[str, Any]], status_key: str) -> Optional[str]:
    """Encuentra el ID de opción en Status admitiendo prefijos emoji o nombres planos."""
    synonyms = STATUS_SYNONYMS.get(status_key.lower(), (status_key.lower(),))
    for opt in options:
        name = str(opt.get("name") or "").lower()
        for syn in synonyms:
            if syn in name:
                return str(opt.get("id") or "") or None
    return None


def _status_field(owner: str, number: int, repo_root: Path, run: Runner) -> Optional[Dict[str, Any]]:
    code, raw = run(["gh", "project", "field-list", str(number), "--owner", owner, "--format", "json"], repo_root)
    if code != 0 or not raw:
        return None
    try:
        fields = json.loads(raw).get("fields") or []
    except (ValueError, AttributeError):
        return None
    return next((f for f in fields if f.get("name") == "Status"), None)


def _list_items(owner: str, number: int, repo_root: Path, run: Runner) -> List[Dict[str, Any]]:
    code, raw = run(
        ["gh", "project", "item-list", str(number), "--owner", owner, "--limit", "100", "--format", "json"],
        repo_root,
    )
    if code != 0 or not raw:
        return []
    try:
        return list(json.loads(raw).get("items") or [])
    except (ValueError, AttributeError):
        return []


def _update_status_value(
    project_id: str,
    item_id: str,
    field_id: str,
    option_id: str,
    repo_root: Path,
    run: Runner,
) -> bool:
    code, _ = run(
        [
            "gh",
            "api",
            "graphql",
            "-f",
            f"query={_GRAPHQL_UPDATE_FIELD}",
            "-f",
            f"projectId={project_id}",
            "-f",
            f"itemId={item_id}",
            "-f",
            f"fieldId={field_id}",
            "-f",
            f"optionId={option_id}",
        ],
        repo_root,
    )
    return code == 0


def sync_item_status(
    item_url: str,
    status_key: str,
    repo_root: Path,
    owner: Optional[str] = None,
    project_numbers: Optional[Sequence[int]] = None,
    run: Runner = default_runner,
) -> Dict[str, Any]:
    """Añade una issue/PR a los Projects objetivo y actualiza su Status (fail-open)."""
    resolved_owner, repo_name = resolve_repo_slug(repo_root, run)
    eff_owner = owner or resolved_owner
    if not item_url or not eff_owner:
        return {"ok": False, "updated": [], "reason": "missing_owner_or_url"}

    projects = discover_projects(eff_owner, repo_name, repo_root, run)
    if project_numbers:
        wanted = set(project_numbers)
        projects = [p for p in projects if int(p.get("number") or 0) in wanted]

    updated: List[int] = []
    for proj in projects:
        num = int(proj.get("number") or 0)
        proj_id = str(proj.get("id") or "")
        if not num or not proj_id:
            continue
        code, add_out = run(
            ["gh", "project", "item-add", str(num), "--owner", eff_owner, "--url", item_url, "--format", "json"],
            repo_root,
        )
        item_id = ""
        if code == 0 and add_out:
            try:
                item_id = str(json.loads(add_out).get("id") or "")
            except (ValueError, AttributeError):
                item_id = ""
        if not item_id:
            items = _list_items(eff_owner, num, repo_root, run)
            match = next((it for it in items if (it.get("content") or {}).get("url") == item_url), None)
            item_id = str(match.get("id") or "") if match else ""
        field = _status_field(eff_owner, num, repo_root, run)
        if not item_id or not field:
            continue
        option_id = match_status_option(field.get("options") or [], status_key)
        if option_id and _update_status_value(proj_id, item_id, str(field["id"]), option_id, repo_root, run):
            updated.append(num)
    return {"ok": True, "url": item_url, "status": status_key, "updated": updated}


def _open_urls(owner: str, repo_name: str, repo_root: Path, run: Runner) -> Dict[str, str]:
    urls: Dict[str, str] = {}
    for kind in ("issue", "pr"):
        code, raw = run(
            ["gh", kind, "list", "--repo", f"{owner}/{repo_name}", "--state", "open", "--limit", "100", "--json", "url"],
            repo_root,
        )
        if code != 0 or not raw:
            continue
        try:
            for entry in json.loads(raw):
                if entry.get("url"):
                    urls[str(entry["url"])] = kind
        except (ValueError, AttributeError):
            continue
    return urls


def sync_repo(
    repo_root: Path,
    owner: Optional[str] = None,
    project_numbers: Optional[Sequence[int]] = None,
    dry_run: bool = False,
    run: Runner = default_runner,
) -> Dict[str, Any]:
    """Sincroniza todas las issues abiertas y corrige el estado de ítems cerrados."""
    resolved_owner, repo_name = resolve_repo_slug(repo_root, run)
    eff_owner = owner or resolved_owner
    if not eff_owner:
        return {"ok": False, "reason": "missing_owner", "projects": {}}

    projects = discover_projects(eff_owner, repo_name, repo_root, run)
    if project_numbers:
        wanted = set(project_numbers)
        projects = [p for p in projects if int(p.get("number") or 0) in wanted]

    open_map = _open_urls(eff_owner, repo_name, repo_root, run)
    open_issue_urls = [url for url, kind in open_map.items() if kind == "issue"]
    summary: Dict[int, Dict[str, int]] = {}

    for proj in projects:
        num = int(proj.get("number") or 0)
        proj_id = str(proj.get("id") or "")
        stats = {"added": 0, "marked_ready": 0, "marked_done": 0}
        summary[num] = stats

        field = _status_field(eff_owner, num, repo_root, run)
        if not field:
            continue
        ready_id = match_status_option(field.get("options") or [], "ready")
        done_id = match_status_option(field.get("options") or [], "done")
        items = _list_items(eff_owner, num, repo_root, run)
        existing_urls = {str((it.get("content") or {}).get("url") or "") for it in items}

        for url in open_issue_urls:
            if url not in existing_urls:
                stats["added"] += 1
                if not dry_run:
                    sync_item_status(url, "ready", repo_root, eff_owner, [num], run)

        repo_prefix = f"/{eff_owner}/{repo_name}/"
        for it in items:
            url = str((it.get("content") or {}).get("url") or "")
            if repo_prefix not in url:
                continue
            cur_status = str(it.get("status") or "")
            is_open = url in open_map
            is_done = "done" in cur_status.lower()
            if not is_open and not is_done and done_id:
                stats["marked_done"] += 1
                if not dry_run:
                    _update_status_value(proj_id, str(it["id"]), str(field["id"]), done_id, repo_root, run)
            elif is_open and (not cur_status or is_done) and ready_id:
                stats["marked_ready"] += 1
                if not dry_run:
                    _update_status_value(proj_id, str(it["id"]), str(field["id"]), ready_id, repo_root, run)
    return {"ok": True, "repo": f"{eff_owner}/{repo_name}", "dry_run": dry_run, "projects": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Sincronización local de GitHub Projects v2 ($0).")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Raíz del repositorio.")
    parser.add_argument("--owner", default=None, help="Propietario GitHub (por defecto desde origin).")
    parser.add_argument("--project", type=int, action="append", default=None, help="Número de Project concreto.")
    parser.add_argument("--url", default="", help="URL de issue o PR concreta a sincronizar.")
    parser.add_argument(
        "--status",
        default="ready",
        choices=tuple(STATUS_SYNONYMS.keys()),
        help="Estado objetivo para --url.",
    )
    parser.add_argument("--all", action="store_true", help="Sincroniza todas las issues abiertas y estados cerrados.")
    parser.add_argument("--dry-run", action="store_true", help="Muestra cambios sin escribir en GitHub.")
    parser.add_argument("--json", action="store_true", help="Salida en formato JSON.")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.repo.resolve()
    if args.url:
        res = sync_item_status(args.url, args.status, root, args.owner, args.project)
    else:
        res = sync_repo(root, args.owner, args.project, dry_run=args.dry_run)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"[gh-projects-sync] {'OK' if res.get('ok') else 'SKIP'}: {res}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
