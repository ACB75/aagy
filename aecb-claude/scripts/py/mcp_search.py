#!/usr/bin/env python3
"""
Índice desacoplado ``ToolIndex`` y buscador ``BM25ToolIndex`` en stdlib (mcp_search.py).

Implementa búsqueda determinista ``BM25`` sobre metadatos locales de herramientas
MCP (``server``, nombre, ``description`` y nombres de parámetros) con expansión
bidireccional de sinónimos bilingües ES/EN y filtrado RBAC sin volcar los
``inputSchema`` completos (RF-04, RF-06, CA-04, CA-05). Diseñado para mantener
``< 5 ms`` en catálogos de 500 herramientas y evolucionar a ``HybridToolIndex``
en Fase 2 sin romper contratos. Solo stdlib; espejado en ``aecb-claude/``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple
import unicodedata

from mcp_registry import CatalogCache, MCPRegistry, ToolMetadata

K_DESCRIPTION = "description"
K_ANNOTATIONS = "annotations"

SYNONYM_WEIGHT = 0.75
MAX_SUMMARY_CHARS = 200

_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")
_TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS: frozenset[str] = frozenset(
    {
        "de", "del", "la", "las", "el", "los", "un", "una", "unos", "unas",
        "en", "por", "para", "con", "sin", "sobre", "al", "lo", "se", "que",
        "the", "a", "an", "of", "for", "to", "in", "on", "by", "with", "from", "at",
    }
)

DEFAULT_SYNONYM_GROUPS: Tuple[Tuple[str, ...], ...] = (
    ("ticket", "tickets", "issue", "issues", "incidencia", "incidencias", "bug", "bugs", "incident"),
    ("abrir", "crear", "nuevo", "nueva", "alta", "emitir", "create", "open", "new", "add", "emit"),
    ("pr", "prs", "pull request", "pull requests", "merge request", "mr"),
    ("borrar", "eliminar", "quitar", "suprimir", "destruir", "delete", "remove", "drop", "destroy"),
    ("log", "logs", "traza", "trazas", "registro", "registros", "trace", "traces"),
    ("buscar", "consultar", "listar", "ver", "obtener", "search", "find", "list", "get", "query", "fetch"),
    ("actualizar", "editar", "modificar", "cambiar", "update", "edit", "modify", "patch"),
    ("desplegar", "despliegue", "publicar", "deploy", "deployment", "release"),
    ("alerta", "alertas", "alarma", "alarmas", "alert", "alerts", "alarm"),
    ("metrica", "metricas", "panel", "dashboard", "metric", "metrics", "dashboards"),
    ("login", "autenticacion", "sesion", "usuario", "usuarios", "auth", "authentication", "session", "user", "users"),
    ("fallo", "fallos", "error", "errores", "caida", "failure", "fault", "crash"),
    ("rama", "ramas", "branch", "branches"),
    ("repositorio", "repo", "repos", "repository", "repositories"),
    ("fichero", "ficheros", "archivo", "archivos", "file", "files"),
)


@dataclass(frozen=True)
class ToolSearchHit:
    server: str
    tool: str
    description: str
    annotations: Dict[str, Any]
    score: float

    def to_dict(self) -> Dict[str, Any]:
        summary = self.description[:MAX_SUMMARY_CHARS]
        return {
            "server": self.server,
            "tool": self.tool,
            K_DESCRIPTION: summary,
            K_ANNOTATIONS: dict(self.annotations),
            "score": round(self.score, 4),
        }


class ToolIndex(ABC):
    """Contrato desacoplado de indexación de herramientas (Fase 1: BM25; Fase 2: Hybrid)."""

    @abstractmethod
    def index(self, tools: Sequence[ToolMetadata]) -> None:
        """Reconstruye el índice en memoria a partir del catálogo de metadatos."""

    @abstractmethod
    def search(
        self,
        query: str,
        limit: int = 5,
        server: Optional[str] = None,
        registry: Optional[MCPRegistry] = None,
        role: Optional[str] = None,
    ) -> Tuple[ToolSearchHit, ...]:
        """Devuelve las mejores coincidencias autorizadas sin exponer ``inputSchema``."""


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def tokenize(text: str, drop_stopwords: bool = True) -> List[str]:
    if not text:
        return []
    spaced = _CAMEL_RE.sub(r"\1 \2", text)
    normalized = _strip_accents(spaced).lower()
    tokens = _TOKEN_RE.findall(normalized)
    if not drop_stopwords:
        return tokens
    return [tok for tok in tokens if tok not in STOPWORDS]


def build_synonym_map(
    extra_groups: Optional[Sequence[Sequence[str]]] = None,
) -> Dict[str, Tuple[str, ...]]:
    groups: List[Sequence[str]] = list(DEFAULT_SYNONYM_GROUPS)
    if extra_groups:
        groups.extend(extra_groups)
    mapping: Dict[str, Set[str]] = {}
    for group in groups:
        expanded_tokens: List[str] = []
        phrases: List[str] = []
        for phrase in group:
            toks = tokenize(phrase, drop_stopwords=True)
            if toks:
                expanded_tokens.extend(toks)
                phrases.append(" ".join(toks))
        token_set = set(expanded_tokens)
        for key in set(expanded_tokens) | set(phrases):
            bucket = mapping.setdefault(key, set())
            bucket.update(t for t in token_set if t != key)
    return {k: tuple(sorted(v)) for k, v in mapping.items() if v}


def expand_query_tokens(
    query: str, synonym_map: Mapping[str, Tuple[str, ...]]
) -> List[Tuple[str, float]]:
    base_tokens = tokenize(query, drop_stopwords=True)
    if not base_tokens:
        return []
    weights: Dict[str, float] = {}
    for tok in base_tokens:
        weights[tok] = 1.0
    joined = f" {' '.join(base_tokens)} "
    for key, targets in synonym_map.items():
        matched = (key in weights) if " " not in key else (f" {key} " in joined)
        if not matched:
            continue
        for syn in targets:
            if syn not in weights:
                weights[syn] = SYNONYM_WEIGHT
    return list(weights.items())


def _document_tokens(tool: ToolMetadata) -> List[str]:
    server_toks = tokenize(tool.server, drop_stopwords=False)
    name_toks = tokenize(tool.name, drop_stopwords=False)
    param_toks: List[str] = []
    for pname in tool.parameter_names():
        param_toks.extend(tokenize(pname, drop_stopwords=True))
    desc_toks = tokenize(tool.description, drop_stopwords=True)
    # Ponderación por campo: nombre de tool (3x), servidor y parámetros (2x), descripción (1x)
    return (name_toks * 3) + (server_toks * 2) + (param_toks * 2) + desc_toks


class BM25ToolIndex(ToolIndex):
    """Índice invertido BM25 Okapi determinista con sinónimos ES/EN en memoria."""

    def __init__(
        self,
        tools: Sequence[ToolMetadata] = (),
        synonyms: Optional[Sequence[Sequence[str]]] = None,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self._k1 = k1
        self._b = b
        self._synonyms = build_synonym_map(synonyms)
        self._docs: Tuple[ToolMetadata, ...] = ()
        self._doc_lens: Tuple[int, ...] = ()
        self._avgdl: float = 1.0
        self._idf: Dict[str, float] = {}
        self._postings: Dict[str, Tuple[Tuple[int, int], ...]] = {}
        if tools:
            self.index(tools)

    @property
    def size(self) -> int:
        return len(self._docs)

    def index(self, tools: Sequence[ToolMetadata]) -> None:
        docs = tuple(tools)
        self._docs = docs
        if not docs:
            self._doc_lens = ()
            self._avgdl = 1.0
            self._idf = {}
            self._postings = {}
            return
        postings_tmp: Dict[str, List[Tuple[int, int]]] = {}
        lengths: List[int] = []
        for idx, tool in enumerate(docs):
            tokens = _document_tokens(tool)
            lengths.append(max(1, len(tokens)))
            for term, tf in Counter(tokens).items():
                postings_tmp.setdefault(term, []).append((idx, tf))
        n_docs = len(docs)
        self._doc_lens = tuple(lengths)
        self._avgdl = sum(lengths) / n_docs
        self._postings = {term: tuple(plist) for term, plist in postings_tmp.items()}
        self._idf = {
            term: math.log(1.0 + ((n_docs - len(plist) + 0.5) / (len(plist) + 0.5)))
            for term, plist in postings_tmp.items()
        }

    def _is_candidate_allowed(
        self,
        doc: ToolMetadata,
        server_filter: Optional[str],
        registry: Optional[MCPRegistry],
        role: Optional[str],
    ) -> bool:
        if server_filter and doc.server != server_filter:
            return False
        if registry is not None and not registry.can_access_tool(doc.server, doc.name, role):
            return False
        return True

    def search(
        self,
        query: str,
        limit: int = 5,
        server: Optional[str] = None,
        registry: Optional[MCPRegistry] = None,
        role: Optional[str] = None,
    ) -> Tuple[ToolSearchHit, ...]:
        if limit <= 0 or not self._docs:
            return ()
        server_clean = server.strip() if server else None
        if server_clean and registry is not None and not registry.can_access_server(server_clean, role):
            return ()
        expanded = expand_query_tokens(query, self._synonyms)
        if not expanded:
            return ()
        scores = self._score_postings(expanded)
        hits: List[ToolSearchHit] = []
        for doc_idx, score in scores.items():
            doc = self._docs[doc_idx]
            if self._is_candidate_allowed(doc, server_clean, registry, role):
                hits.append(
                    ToolSearchHit(
                        server=doc.server,
                        tool=doc.name,
                        description=doc.description,
                        annotations=dict(doc.annotations),
                        score=score,
                    )
                )
        hits.sort(key=lambda h: (-round(h.score, 6), h.server, h.tool))
        return tuple(hits[:limit])

    def _score_postings(self, expanded: Sequence[Tuple[str, float]]) -> Dict[int, float]:
        scores: Dict[int, float] = {}
        k1 = self._k1
        b = self._b
        avgdl = self._avgdl
        doc_lens = self._doc_lens
        for term, q_weight in expanded:
            plist = self._postings.get(term)
            if not plist:
                continue
            idf = self._idf[term] * q_weight
            for doc_idx, tf in plist:
                denom = tf + k1 * (1.0 - b + b * (doc_lens[doc_idx] / avgdl))
                scores[doc_idx] = scores.get(doc_idx, 0.0) + idf * ((tf * (k1 + 1.0)) / denom)
        return scores


def search_cached_catalog(
    registry: MCPRegistry,
    cache: CatalogCache,
    query: str,
    role: Optional[str] = None,
    limit: int = 5,
    server: Optional[str] = None,
    now: Optional[float] = None,
) -> Tuple[ToolSearchHit, ...]:
    """Busca en la caché local de ``tools/list`` filtrando estrictamente por RBAC."""
    allowed_ids = [s.server_id for s in registry.list_servers(role)]
    if not allowed_ids:
        return ()
    tools = registry.filter_tools(cache.get_all_fresh(allowed_ids, now=now, ttl_s=registry.config.catalog_ttl_s), role)
    if not tools:
        return ()
    return BM25ToolIndex(tools).search(query, limit=limit, server=server, registry=registry, role=role)
