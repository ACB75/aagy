#!/usr/bin/env python3
"""Catálogo declarativo RBAC y caché TTL de herramientas MCP (mcp_registry.py, stdlib)."""

from __future__ import annotations

from dataclasses import dataclass, field
import fnmatch, json, os, re, time, urllib.parse
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

import aecb_config
from file_lock import LockTimeout, file_lock, write_atomic

ENCODING, STATE_SUBDIR = "utf-8", "aecb-local"
REGISTRY_FILENAME, CACHE_FILENAME = "mcp-registry.json", "mcp-catalog-cache.json"
DEFAULT_ROLE_ENV, WILDCARD_ROLE = "AECB_MCP_ROLE", "*"
DEFAULT_CATALOG_TTL_S, DEFAULT_IDLE_TIMEOUT_S, CACHE_SCHEMA_VERSION = 3600, 300, 1
TRANSPORT_STDIO, TRANSPORT_HTTP = "stdio", "http"
TRANSPORTS = (TRANSPORT_STDIO, TRANSPORT_HTTP)
K_MCP_PROXY, K_SERVERS, K_SCHEMA_VER = "mcp_proxy", "servers", "schema_version"
K_DESCRIPTION, K_TRANSPORT, K_ALLOWED_TOOLS, K_DENIED_TOOLS = "description", "transport", "allowed_tools", "denied_tools"
K_INPUT_SCHEMA, K_ANNOTATIONS, K_PROPERTIES, K_FETCHED_AT = "inputSchema", "annotations", "properties", "fetched_at"

_SERVER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_ENV_NAME_RE = re.compile(r"^[A-Z_][A-Z0-9_]*$")
_ENV_PLACEHOLDER_RE = re.compile(r"\$\{([A-Z_][A-Z0-9_]*)\}")
_FORBIDDEN_INTERP_RE = re.compile(r"\$(?!\{[A-Z_][A-Z0-9_]*\})|`|\r|\n|\x00|%[A-Za-z_][A-Za-z0-9_]*%")
_SENSITIVE_KEY_RE = re.compile(r"(authorization|proxy-authorization|token|secret|password|passwd|api[_-]?key|apikey|private[_-]?key)", re.IGNORECASE)
_ANNOTATION_BOOL_KEYS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")


class RegistryError(ValueError):
    """Configuración, sintaxis o variable de entorno inválida en el registry MCP."""

class AccessDeniedError(RegistryError):
    """Acceso denegado por política RBAC de rol o herramienta (CA-05)."""

@dataclass(frozen=True)
class MCPProxyConfig:
    registry_path: Optional[Path] = None
    role_env: str = DEFAULT_ROLE_ENV
    catalog_ttl_s: int = DEFAULT_CATALOG_TTL_S
    idle_timeout_s: int = DEFAULT_IDLE_TIMEOUT_S
    ignored_project_override: bool = False

@dataclass(frozen=True)
class ResolvedTransport:
    kind: str
    command: str = ""
    args: Tuple[str, ...] = ()
    env: Dict[str, str] = field(default_factory=dict)
    url: str = ""
    headers: Dict[str, str] = field(default_factory=dict)
    ca_bundle: str = ""

    def __repr__(self) -> str:
        red_env, red_hdr = {k: "<redacted>" for k in self.env}, {k: "<redacted>" for k in self.headers}
        return f"ResolvedTransport(kind={self.kind!r}, url={self.url!r}, headers={red_hdr!r}, env={red_env!r})"

@dataclass(frozen=True)
class TransportSpec:
    kind: str
    command: str = ""
    args: Tuple[str, ...] = ()
    env_items: Tuple[Tuple[str, str], ...] = ()
    url: str = ""
    header_items: Tuple[Tuple[str, str], ...] = ()
    ca_bundle: str = ""

    def referenced_env_vars(self) -> Tuple[str, ...]:
        values = [v for _, v in (*self.header_items, *self.env_items)] + list(self.args)
        if self.ca_bundle:
            values.append(self.ca_bundle)
        return tuple(sorted({ref for val in values for ref in extract_env_refs(val)}))

    def resolve(self, environ: Optional[Mapping[str, str]] = None) -> ResolvedTransport:
        env_map = os.environ if environ is None else environ
        headers = {k: interpolate_env(v, env_map) for k, v in self.header_items}
        proc_env = {k: interpolate_env(v, env_map) for k, v in self.env_items}
        args = tuple(interpolate_env(a, env_map) for a in self.args)
        ca = interpolate_env(self.ca_bundle, env_map) if self.ca_bundle else ""
        return ResolvedTransport(self.kind, self.command, args, proc_env, self.url, headers, ca)


@dataclass(frozen=True)
class ServerSpec:
    server_id: str
    description: str
    transport: TransportSpec
    owner: str = ""
    roles: Tuple[str, ...] = (WILDCARD_ROLE,)
    allowed_tools: Optional[Tuple[str, ...]] = None
    denied_tools: Tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return self.server_id

    def allows_role(self, role: Optional[str]) -> bool:
        clean = (role or "").strip()
        return (WILDCARD_ROLE in self.roles) or (bool(clean) and clean in self.roles)

    def allows_tool(self, tool_name: str, role: Optional[str] = WILDCARD_ROLE) -> bool:
        name = (tool_name or "").strip()
        if not name or not self.allows_role(role) or any(fnmatch.fnmatchcase(name, p) for p in self.denied_tools):
            return False
        if self.allowed_tools is None or WILDCARD_ROLE in self.allowed_tools:
            return True
        return any(fnmatch.fnmatchcase(name, p) for p in self.allowed_tools)

    def to_public_dict(self) -> Dict[str, str]:
        return {"id": self.server_id, "owner": self.owner, K_DESCRIPTION: self.description}


@dataclass(frozen=True)
class ToolMetadata:
    server: str
    name: str
    description: str = ""
    input_schema: Dict[str, Any] = field(default_factory=lambda: {"type": "object", K_PROPERTIES: {}})
    annotations: Dict[str, Any] = field(default_factory=dict)

    def parameter_names(self) -> Tuple[str, ...]:
        props = self.input_schema.get(K_PROPERTIES)
        return tuple(str(k) for k in props.keys() if str(k).strip()) if isinstance(props, Mapping) else ()

    def to_cache_dict(self) -> Dict[str, Any]:
        return {"name": self.name, K_DESCRIPTION: self.description, K_INPUT_SCHEMA: self.input_schema, K_ANNOTATIONS: self.annotations}

    def to_describe_dict(self) -> Dict[str, Any]:
        return {"server": self.server, "tool": self.name, K_DESCRIPTION: self.description, K_INPUT_SCHEMA: self.input_schema, K_ANNOTATIONS: dict(self.annotations)}

    @classmethod
    def from_mcp_dict(cls, server: str, raw: Mapping[str, Any]) -> ToolMetadata:
        name = str(raw.get("name") or "").strip()
        if not name:
            raise RegistryError(f"Tool sin nombre en servidor '{server}'.")
        desc = " ".join(str(raw.get(K_DESCRIPTION) or "").split())
        raw_schema = raw.get(K_INPUT_SCHEMA) or raw.get("input_schema")
        schema = dict(raw_schema) if isinstance(raw_schema, Mapping) else {"type": "object", K_PROPERTIES: {}}
        raw_ann = raw.get(K_ANNOTATIONS)
        ann = {str(k): v for k, v in raw_ann.items() if (k not in _ANNOTATION_BOOL_KEYS or isinstance(v, bool))} if isinstance(raw_ann, Mapping) else {}
        return cls(server=server, name=name, description=desc, input_schema=schema, annotations=ann)


@dataclass(frozen=True)
class MCPRegistry:
    servers: Tuple[ServerSpec, ...] = ()
    config: MCPProxyConfig = field(default_factory=MCPProxyConfig)

    def get_server(self, server_id: str) -> Optional[ServerSpec]:
        return next((s for s in self.servers if s.server_id == server_id), None)

    def can_access_server(self, server_id: str, role: Optional[str]) -> bool:
        srv = self.get_server(server_id)
        return srv is not None and srv.allows_role(role)

    def can_access_tool(self, server_id: str, tool_name: str, role: Optional[str]) -> bool:
        srv = self.get_server(server_id)
        return srv is not None and srv.allows_tool(tool_name, role)

    def authorize_server(self, server_id: str, role: Optional[str]) -> ServerSpec:
        srv = self.get_server(server_id)
        if srv is None or not srv.allows_role(role):
            raise AccessDeniedError(f"Acceso denegado al servidor MCP '{server_id}'.")
        return srv

    def authorize_tool(self, server_id: str, tool_name: str, role: Optional[str]) -> ServerSpec:
        srv = self.authorize_server(server_id, role)
        if not srv.allows_tool(tool_name, role):
            raise AccessDeniedError(f"Acceso denegado a '{server_id}.{tool_name}'.")
        return srv

    def list_servers(self, role: Optional[str]) -> Tuple[ServerSpec, ...]:
        return tuple(s for s in self.servers if s.allows_role(role))

    def instructions_summary(self, role: Optional[str]) -> str:
        return "\n".join(f"- {s.server_id}: {s.description}" for s in self.list_servers(role))

    def filter_tools(self, tools: Sequence[ToolMetadata], role: Optional[str]) -> Tuple[ToolMetadata, ...]:
        return tuple(t for t in tools if self.can_access_tool(t.server, t.name, role))


def extract_env_refs(template: str) -> Tuple[str, ...]:
    if _FORBIDDEN_INTERP_RE.search(template):
        raise RegistryError("Interpolación o carácter prohibido: usa exclusivamente ${ENV_VAR}.")
    return tuple(_ENV_PLACEHOLDER_RE.findall(template))

def interpolate_env(template: str, environ: Optional[Mapping[str, str]] = None) -> str:
    extract_env_refs(template)
    env_map = os.environ if environ is None else environ
    def _replace(match: re.Match[str]) -> str:
        var = match.group(1)
        val = (env_map.get(var) or "").strip()
        if not val:
            raise RegistryError(f"Variable de entorno requerida no definida o vacía: {var}")
        return val
    return _ENV_PLACEHOLDER_RE.sub(_replace, template)

def _validate_kv_templates(mapping: Any, context: str) -> Tuple[Tuple[str, str], ...]:
    if mapping is None:
        return ()
    if not isinstance(mapping, Mapping):
        raise RegistryError(f"{context} debe ser un objeto clave-valor.")
    items: List[Tuple[str, str]] = []
    for raw_k, raw_v in mapping.items():
        key, val = str(raw_k).strip(), ("" if raw_v is None else str(raw_v))
        if not key or any(ch in key for ch in ("\r", "\n", "\x00")):
            raise RegistryError(f"Clave inválida en {context}.")
        refs = extract_env_refs(val)
        if _SENSITIVE_KEY_RE.search(key) and not refs:
            raise RegistryError(f"Secreto literal prohibido en '{key}' ({context}): usa ${{ENV_VAR}}.")
        items.append((key, val))
    return tuple(items)

def _validate_http_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url or any(ch in url for ch in ("\r", "\n", "\x00", " ")) or "${" in url:
        raise RegistryError("URL HTTP de servidor MCP inválida o con plantilla no permitida.")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise RegistryError(f"Esquema o host inválido en URL MCP '{url}': usa http o https.")
    if parsed.username or parsed.password:
        raise RegistryError("Credenciales embebidas prohibidas en URL MCP.")
    return url

def _parse_stdio(server_id: str, raw: Mapping[str, Any], ca_bundle: str) -> TransportSpec:
    cmd = str(raw.get("command") or "").strip()
    if not cmd or any(ch in cmd for ch in ("\r", "\n", "\x00")):
        raise RegistryError(f"Servidor '{server_id}': 'command' obligatorio en stdio.")
    raw_args = raw.get("args") or []
    if not isinstance(raw_args, list) or not all(isinstance(x, str) for x in raw_args):
        raise RegistryError(f"Servidor '{server_id}': 'args' debe ser lista de strings.")
    for item in raw_args:
        extract_env_refs(item)
    return TransportSpec(TRANSPORT_STDIO, cmd, tuple(raw_args), _validate_kv_templates(raw.get("env"), f"{server_id}.env"), ca_bundle=ca_bundle)

def _parse_transport(server_id: str, raw: Any) -> TransportSpec:
    if not isinstance(raw, Mapping):
        raise RegistryError(f"Servidor '{server_id}': falta objeto {K_TRANSPORT}.")
    kind = str(raw.get("type") or "").strip().lower()
    if kind not in TRANSPORTS:
        raise RegistryError(f"Servidor '{server_id}': tipo de transporte no soportado '{kind}'.")
    ca_bundle = str(raw.get("ca_bundle") or "").strip()
    if ca_bundle:
        extract_env_refs(ca_bundle)
    if kind == TRANSPORT_HTTP:
        return TransportSpec(kind, url=_validate_http_url(str(raw.get("url") or "")), header_items=_validate_kv_templates(raw.get("headers"), f"{server_id}.headers"), ca_bundle=ca_bundle)
    return _parse_stdio(server_id, raw, ca_bundle)

def _parse_str_list(raw: Any, field_name: str, server_id: str) -> Tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(x, str) and x.strip() for x in raw):
        raise RegistryError(f"Servidor '{server_id}': '{field_name}' debe ser lista de strings no vacíos.")
    return tuple(x.strip() for x in raw)

def _parse_server(raw: Any) -> ServerSpec:
    if not isinstance(raw, Mapping):
        raise RegistryError("Cada entrada de 'servers' debe ser un objeto JSON.")
    server_id = str(raw.get("id") or "").strip()
    if not _SERVER_ID_RE.match(server_id):
        raise RegistryError(f"Identificador de servidor MCP inválido: {server_id!r}.")
    desc = " ".join(str(raw.get(K_DESCRIPTION) or "").split())
    if not desc:
        raise RegistryError(f"Servidor '{server_id}': '{K_DESCRIPTION}' es obligatorio.")
    roles = (WILDCARD_ROLE,) if "roles" not in raw else _parse_str_list(raw["roles"], "roles", server_id)
    allowed = None if raw.get(K_ALLOWED_TOOLS) is None else _parse_str_list(raw[K_ALLOWED_TOOLS], K_ALLOWED_TOOLS, server_id)
    denied = () if raw.get(K_DENIED_TOOLS) is None else _parse_str_list(raw[K_DENIED_TOOLS], K_DENIED_TOOLS, server_id)
    return ServerSpec(server_id, desc, _parse_transport(server_id, raw.get(K_TRANSPORT)), str(raw.get("owner") or "").strip(), roles, allowed, denied)

def parse_registry_data(data: Mapping[str, Any], config: Optional[MCPProxyConfig] = None, require_env: bool = False, environ: Optional[Mapping[str, str]] = None) -> MCPRegistry:
    if not isinstance(data, Mapping) or not isinstance(data.get(K_SERVERS, []), list):
        raise RegistryError("El catálogo MCP debe ser un objeto JSON con lista 'servers'.")
    servers, seen = [], set()
    for item in data.get(K_SERVERS, []):
        spec = _parse_server(item)
        if spec.server_id in seen:
            raise RegistryError(f"Identificador de servidor MCP duplicado: '{spec.server_id}'.")
        if require_env:
            spec.transport.resolve(environ)
        seen.add(spec.server_id)
        servers.append(spec)
    return MCPRegistry(servers=tuple(servers), config=config or MCPProxyConfig())

def _safe_int(raw: Any, default: int, minimum: int = 0) -> int:
    try:
        val = int(raw)
        return val if val >= minimum else default
    except (TypeError, ValueError):
        return default

def load_proxy_config(start: Optional[Path] = None, environ: Optional[Mapping[str, str]] = None) -> MCPProxyConfig:
    cfg = aecb_config.load(start, environ)
    env_block = cfg.env.data.get(K_MCP_PROXY)
    proxy_map = env_block if isinstance(env_block, Mapping) else {}
    raw_path = (cfg.environ.get("AECB_MCP_PROXY_REGISTRY_PATH") or str(proxy_map.get("registry_path") or "")).strip()
    reg_path: Optional[Path] = Path(raw_path).expanduser() if raw_path else None
    if reg_path is None and cfg.env.path is not None and (cfg.env.path.parent / REGISTRY_FILENAME).is_file():
        reg_path = cfg.env.path.parent / REGISTRY_FILENAME
    role_env = (cfg.environ.get("AECB_MCP_PROXY_ROLE_ENV") or str(proxy_map.get("role_env") or DEFAULT_ROLE_ENV)).strip()
    if not _ENV_NAME_RE.match(role_env):
        raise RegistryError(f"role_env inválido: {role_env!r}")
    ttl = _safe_int(cfg.environ.get("AECB_MCP_PROXY_CATALOG_TTL_S", proxy_map.get("catalog_ttl_s", DEFAULT_CATALOG_TTL_S)), DEFAULT_CATALOG_TTL_S, 0)
    idle = _safe_int(cfg.environ.get("AECB_MCP_PROXY_IDLE_TIMEOUT_S", proxy_map.get("idle_timeout_s", DEFAULT_IDLE_TIMEOUT_S)), DEFAULT_IDLE_TIMEOUT_S, 1)
    return MCPProxyConfig(reg_path, role_env, ttl, idle, K_MCP_PROXY in cfg.project.data)

def load_registry(start: Optional[Path] = None, environ: Optional[Mapping[str, str]] = None, registry_path: Optional[Path] = None, require_env: bool = False) -> MCPRegistry:
    cfg, proxy_cfg = aecb_config.load(start, environ), load_proxy_config(start, environ)
    target = registry_path or proxy_cfg.registry_path
    if target is not None:
        if not target.is_file():
            raise RegistryError(f"No existe el fichero de registry MCP: {target}")
        try:
            payload = json.loads(target.read_text(encoding=ENCODING))
        except (OSError, ValueError) as exc:
            raise RegistryError(f"Registry MCP ilegible ({target}): {exc}") from exc
        return parse_registry_data(payload, config=proxy_cfg, require_env=require_env, environ=cfg.environ)
    env_block = cfg.env.data.get(K_MCP_PROXY)
    if isinstance(env_block, Mapping) and K_SERVERS in env_block:
        return parse_registry_data(env_block, config=proxy_cfg, require_env=require_env, environ=cfg.environ)
    return MCPRegistry(servers=(), config=proxy_cfg)

def resolve_active_role(config: Optional[MCPProxyConfig] = None, environ: Optional[Mapping[str, str]] = None, verified_role: Optional[str] = None, trusted_gateway: bool = False) -> str:
    if trusted_gateway or verified_role is not None:
        return (verified_role or "").strip()
    return ((os.environ if environ is None else environ).get((config or MCPProxyConfig()).role_env) or "").strip()

def _git_common_dir(root: Path) -> Optional[Path]:
    for folder in (root, *root.parents):
        git = folder / ".git"
        if git.is_dir():
            return git
        if git.is_file():
            text = git.read_text(encoding=ENCODING, errors="replace").strip()
            if text.startswith("gitdir:"):
                gitdir = (folder / text.split(":", 1)[1].strip()).resolve()
                common = gitdir / "commondir"
                return (gitdir / common.read_text(encoding=ENCODING).strip()).resolve() if common.is_file() else gitdir
    return None

def catalog_cache_path(root: Optional[Path] = None) -> Path:
    base = (root or Path.cwd()).resolve()
    common = _git_common_dir(base)
    return (((common / STATE_SUBDIR) if common is not None else (base / f".{STATE_SUBDIR}")) / CACHE_FILENAME).resolve()


class CatalogCache:
    """Caché atómica en disco de metadatos ``tools/list`` con TTL configurable."""

    def __init__(self, cache_path: Path, ttl_s: int = DEFAULT_CATALOG_TTL_S) -> None:
        self.cache_path, self.ttl_s = cache_path, max(0, ttl_s)
        self._lock_path = cache_path.with_suffix(cache_path.suffix + ".lock")

    def _read_store(self) -> Dict[str, Any]:
        empty = {K_SCHEMA_VER: CACHE_SCHEMA_VERSION, K_SERVERS: {}}
        if not self.cache_path.is_file():
            return empty
        try:
            raw = json.loads(self.cache_path.read_text(encoding=ENCODING, errors="replace"))
        except (OSError, ValueError):
            return empty
        return raw if isinstance(raw, dict) and isinstance(raw.get(K_SERVERS), dict) else empty

    def get(self, server_id: str, now: Optional[float] = None, ttl_s: Optional[int] = None) -> Optional[Tuple[ToolMetadata, ...]]:
        effective_ttl = self.ttl_s if ttl_s is None else ttl_s
        entry = self._read_store()[K_SERVERS].get(server_id) if effective_ttl > 0 else None
        if not isinstance(entry, Mapping):
            return None
        try:
            age = (time.time() if now is None else now) - float(entry.get(K_FETCHED_AT, -1.0))
            raw_tools = entry.get("tools")
            if age < 0 or age >= effective_ttl or not isinstance(raw_tools, list):
                return None
            return tuple(ToolMetadata.from_mcp_dict(server_id, item) for item in raw_tools if isinstance(item, Mapping))
        except (TypeError, ValueError, RegistryError):
            return None

    def put(self, server_id: str, tools: Sequence[Union[ToolMetadata, Mapping[str, Any]]], now: Optional[float] = None) -> Tuple[ToolMetadata, ...]:
        normalized = tuple(t if isinstance(t, ToolMetadata) else ToolMetadata.from_mcp_dict(server_id, t) for t in tools)
        ts = time.time() if now is None else float(now)
        try:
            with file_lock(self._lock_path, wait_seconds=5.0, stale_seconds=30.0):
                store = self._read_store()
                store[K_SERVERS][server_id] = {K_FETCHED_AT: ts, "tools": [t.to_cache_dict() for t in normalized]}
                write_atomic(self.cache_path, json.dumps(store, ensure_ascii=False, indent=2) + "\n")
        except LockTimeout as exc:
            raise RegistryError(f"Timeout bloqueando caché de catálogo MCP: {self.cache_path}") from exc
        return normalized

    def get_all_fresh(self, server_ids: Optional[Iterable[str]] = None, now: Optional[float] = None, ttl_s: Optional[int] = None) -> Tuple[ToolMetadata, ...]:
        ids = list(self._read_store()[K_SERVERS].keys()) if server_ids is None else list(server_ids)
        return tuple(tool for sid in ids for tool in (self.get(sid, now=now, ttl_s=ttl_s) or ()))

    def invalidate(self, server_id: Optional[str] = None) -> None:
        with file_lock(self._lock_path, wait_seconds=5.0, stale_seconds=30.0):
            store = {K_SCHEMA_VER: CACHE_SCHEMA_VERSION, K_SERVERS: {}} if server_id is None else self._read_store()
            if server_id is not None:
                store[K_SERVERS].pop(server_id, None)
            write_atomic(self.cache_path, json.dumps(store, ensure_ascii=False, indent=2) + "\n")
