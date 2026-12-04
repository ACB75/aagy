# Fase 2: Plan de acción, diseño y TDD — Enlaces automáticos a documentos del repo en GitHub Issues

> **ID de Tarea**: `feat/aecb/backlog-issue-repo-links`
> **Fecha**: `2026-12-04` | **Autor/Rol**: `Antigravity (agy) / Arquitectura y Gobernanza`
> **Estado**: `COMPLETO`
> **Ubicación en el repo**: `doc/06-backlog/plans/PLAN_backlog-auto-issue-repo-links.md` (requisitos en `REQ_backlog-auto-issue-repo-links.md`)

---

## 0. Estado actual

Se reutilizan `scripts/py/backlog.py` (`run_git`, `run_gh`, `parse_backlog`, `op_gh_sync`), `scripts/py/new_lifecycle_task.py` (`format_lifecycle_artifacts_comment`), `scripts/py/doc_templates.py` (`WORK_ITEM_SECTIONS`, `check_work_item`) y `scripts/py/sync_harness.py` (`MIRRORED_PY_MODULES`). Falta únicamente extraer la lógica de parseo de sub-secciones de `TODO.md`, resolución de URLs GitHub y formateo sin enlaces `404` en un módulo dedicado `scripts/py/backlog_issue_body.py` (`<= 400` líneas) para no engordar `backlog.py`.

## 1. Contexto y objetivos

- **Problema**: `backlog.py` genera issues con plantilla fija (`- <rutas>`) y `new_lifecycle_task.py` lista rutas en texto plano sin enlaces clicables al repositorio.
- **Objetivo**: Extraer automáticamente las 4 secciones reales de cada tarea en `TODO.md`, heredar documentos de su `## Épica:` y renderizar rutas versionadas como enlaces clicables `https://github.com/<owner>/<repo>/blob/<branch>/<ruta>`, manteniendo como código `` `ruta` `` los ficheros futuros aún no creados.
- **Alcance**: `scripts/py/backlog_issue_body.py`, integración mínima en `backlog.py`, `new_lifecycle_task.py` y `sync_harness.py`, tests en `scripts/py/tests/test_backlog_issue_body.py` (verificados junto a `test_backlog.py` y `test_new_lifecycle_task.py`), espejo en `claude/scripts/py/`, y actualización documental (`doc/LOG.md`, `MANUAL_shared_backlog.md`, `shared-backlog`, `aecb-todo`).
- **Fuera de alcance**: Reescribir issues ya editadas manualmente sin línea placeholder `- <rutas>`, modificar el checkout principal, añadir dependencias de terceros.

## 2. Diseño

```mermaid
flowchart LR
    Todo["TODO.md + Épica"] --> Parser["backlog_issue_body.py (extract_task_details)"]
    Git["git remote + HEAD + ls-files"] --> Ctx["RepoLinkContext (inmutable)"]
    Parser --> Builder["build_issue_body / format_repo_path"]
    Ctx --> Builder
    Builder --> Backlog["backlog.py (create + gh-sync placeholder edit)"]
    Ctx --> Lifecycle["new_lifecycle_task.py (attach_lifecycle_artifacts)"]
```

- **Patrones**:
  - *Value Objects inmutables* (`@dataclass(frozen=True)` para `RepoLinkContext` y `TaskDetails`).
  - *Single Source of Truth* para sanitización de remoto GitHub y resolución de rutas, compartido entre `backlog.py` y `new_lifecycle_task.py`.
  - *Fail-Open* sin remoto GitHub o sin git: degrada a código `` `ruta` `` sin lanzar excepciones.
- **Tipado e inmutabilidad**: Anotaciones de tipo estrictas (`Optional`, `Tuple`, `FrozenSet`, `Sequence`) sin `Any` innecesario y sin mutación de estructuras compartidas.

## 3. Pasos (TDD)

- [x] **RED**: Crear `scripts/py/tests/test_backlog_issue_body.py` cubriendo RF-01..RF-05 y CA-01..CA-04 (extracción de 4 secciones, herencia de épica, sanitización HTTPS/SSH con credenciales, existentes -> link vs futuros/glob/traversal -> código, detección de placeholder `- <rutas>`, actualización selectiva en `op_gh_sync` y links en `format_lifecycle_artifacts_comment`). Ejecutar `pytest` y verificar fallo RED.
- [x] **GREEN**: Implementar `scripts/py/backlog_issue_body.py` (`<= 400` líneas), conectarlo en `scripts/py/backlog.py` y `scripts/py/new_lifecycle_task.py`, y registrar `"backlog_issue_body.py"` en `MIRRORED_PY_MODULES` de `scripts/py/sync_harness.py`. Verificar `pytest` en verde.
- [x] **REFACTOR**: Revisar complejidad cognitiva (`<= 15`), literales duplicados (`< 3`), parámetros (`<= 7`) y ejecutar `sonar-audit`.
- [x] **VERIFY**: Ejecutar `sync_harness.py`, `pytest`, `sonar_audit.py`, `security_audit.py`, `doc_templates.py check`, `audit_plugin_parity.py`, `map_docs.py` y `audit-docs.py`.

## 4. Análisis DAFO de la propuesta

| Dimensión | Evaluación de la propuesta | Vínculo con `DAFO.md` general |
| :--- | :--- | :--- |
| **Fortalezas** | Reutiliza `stdlib` (`$0`), mantiene `backlog.py` acotado y garantiza paridad 1-a-1 `antigravity` ↔ `claude`. | `F-01`, `F-02` |
| **Debilidades** | Añade un nuevo módulo que debe estar listado en `MIRRORED_PY_MODULES` de `sync_harness.py`. | `D-02` |
| **Oportunidades** | Habilita trazabilidad directa clicable entre GitHub Issues, `TODO.md#L<n>`, `REQ_`/`PLAN_` y diagramas `.mmd`. | `O-01` |
| **Amenazas** | Posible fuga de credenciales si un remoto HTTPS incluye `token@` o enlaces `404` en ficheros aún no commiteados; mitigado por sanitización estricta y comprobación contra `git ls-files`. | `A-03` |

- **Veredicto**: `GO`.

## 5. Decisiones y costes

| Decisión | Alternativa descartada | Coste visible | Coste oculto |
| :--- | :--- | :--- | :--- |
| Extraer `backlog_issue_body.py` (`<= 400` L) | Meter toda la lógica dentro de `backlog.py` (`1370` L) | Un fichero nuevo y una entrada en `sync_harness.py` | Ninguno; reduce acoplamiento y facilita TDD |
| Comprobar existencia contra `git ls-files` | Enlazar todas las rutas aunque no existan en `HEAD` | Una llamada local `git ls-files` (`< 30 ms`) | Evita `404` en entregables futuros |
| Pedir `body` en el mismo `gh issue list` | Hacer `gh issue view` por cada issue abierta | `0` llamadas extra a la API de GitHub | Ninguno |

## 6. Riesgos y rollback

- **Riesgo**: Sobrescribir una issue editada manualmente en GitHub. **Mitigación**: Solo se actualiza si el cuerpo remoto contiene literalmente el placeholder `` `<rutas>` `` y el usuario puede desactivarlo con `--no-sync-bodies`.
- **Riesgo**: Fuga de token en URL remota. **Mitigación**: `sanitize_github_remote` elimina cualquier `userinfo@` y solo emite `https://<host>/<owner>/<repo>`.
- **Rollback**: `git revert <sha-del-squash>` + `python scripts/py/sync_harness.py` (`< 2` minutos, sin migraciones de estado).

<!-- aecb-extensions -->

## 7. Criterios de aceptación

- [x] **CA-01**: Cada requisito RF-01..RF-05 y CA-01..CA-05 del `REQ_backlog-auto-issue-repo-links.md` tiene cobertura de test automatizado en `test_backlog_issue_body.py` y suites existentes.

## 8. Paridad antigravity ↔ claude

- Ficheros espejados por `sync_harness.py`: `scripts/py/backlog_issue_body.py`, `scripts/py/backlog.py`, `scripts/py/new_lifecycle_task.py`. Cero asimetrías entre `antigravity` y `claude`.

## 9. Preguntas abiertas

- **P-01**: Ninguna abierta; todas las decisiones de alcance y ejecución quedaron cerradas en `REQ_backlog-auto-issue-repo-links.md`.

## 10. Referencias

- `doc/06-backlog/plans/REQ_backlog-auto-issue-repo-links.md`
- `doc/00-governance/DAFO.md`
- `scripts/py/backlog.py`
- `scripts/py/new_lifecycle_task.py`
- `scripts/py/sync_harness.py`
