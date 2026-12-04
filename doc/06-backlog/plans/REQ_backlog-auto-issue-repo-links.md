# Fase 1: Toma de requisitos e impacto — Enlaces automáticos a documentos del repo en GitHub Issues

> **ID de Tarea**: `feat/aecb/backlog-auto-issue-repo-links`
> **Fecha**: `2026-12-03` | **Autor/Rol**: `Antigravity (agy) / Arquitectura y Gobernanza`
> **Estado**: `APROBADO`
> **Ubicación en el repo**: `doc/06-backlog/plans/REQ_backlog-auto-issue-repo-links.md`

---

## 0. Estado actual

| Pieza | Dónde | Hoy | Problema |
| :--- | :--- | :--- | :--- |
| Parser de `TODO.md` | `scripts/py/backlog.py` (`parse_backlog`, líneas 222–257) | Solo extrae la cabecera de tarea (`task_id`, `title`, `epic`, `done_mark`, `line_no`, `issue`). | Ignora las sub-viñetas `Motivación`, `Criterios de aceptación`, `Paridad` y `Artefactos` de cada tarea y las referencias documentales de la cabecera `## Épica:`. |
| Generador de cuerpo de issue | `scripts/py/backlog.py` (`issue_body_for`, líneas 945–952) | Devuelve una plantilla fija genérica con `- <rutas>` literal en `## 4. Artefactos`. | Obliga a editar manualmente cada issue creada en GitHub para añadir su contenido real y los enlaces a documentos del repositorio. |
| Sincronización `gh-sync` | `scripts/py/backlog.py` (`_sync_create_missing`, líneas 1020–1030) | Solo crea issues faltantes y cierra completadas; nunca actualiza cuerpos con placeholder `- <rutas>`. | Si se pide sincronizar cuerpos, no existe mecanismo idempotente para poblar issues abiertas que conserven el placeholder. |
| Adjuntos del ciclo de vida | `scripts/py/new_lifecycle_task.py` (`format_lifecycle_artifacts_comment`, líneas 344–368) | Publica rutas relativas como código `` `rel` `` en comentarios de GitHub Issue. | Los documentos generados (`REQ_`, `PLAN_`, diagramas `.mmd`) no son clicables desde la interfaz web de GitHub. |

## 1. Contexto y objetivos

- **Problema**: Cuando el arnés crea issues desde `TODO.md` (`backlog.py gh-sync`) o adjunta artefactos del ciclo de vida (`new_lifecycle_task.py --attach-issue`), las rutas del repositorio quedan en un placeholder literal (`<rutas>`) o en texto no clicable, rompiendo la trazabilidad directa entre GitHub Issues y la espina dorsal documental (`/doc` v2).
- **Objetivo**: Automatizar en `stdlib` pura (`$0`) que toda futura GitHub Issue generada o sincronizada por el arnés vuelque las **4 secciones reales** definidas en `TODO.md` (`Motivación`, `Criterios de aceptación`, `Paridad` y `Artefactos`) y convierta las rutas de documentos existentes en enlaces clicables al repositorio en GitHub, dejando intacto el estado actual en curso.
- **Alcance**:
  - Módulo dedicado `scripts/py/backlog_issue_body.py` (`<= 400` líneas) para extraer las 4 secciones de cada tarea en `TODO.md`, heredar documentos declarados en su `## Épica:` (`Requisitos:`, `Plan:`, `ADR:`) y construir enlaces clicables a GitHub.
  - Integración en `scripts/py/backlog.py` al crear nuevas issues (`_create_gh_issue_for_task`) y en `gh-sync` para actualizar issues abiertas que conserven el placeholder `- <rutas>` (sin sobrescribir issues ya editadas ni tocar los cambios locales en curso).
  - Enriquecimiento de `format_lifecycle_artifacts_comment` en `scripts/py/new_lifecycle_task.py` para emitir enlaces clicables a documentos existentes del repo.
  - Espejado 1-a-1 en `aecb-claude/scripts/py/` mediante `sync_harness.py` y suite unitaria `pytest` (`>= 80 %`).
- **Fuera de alcance**:
  - Modificar los ficheros o ramas actualmente en edición local (`docs/aecb/generic-llm-lazy-connector-req` en `main` y `feat/aecb/mcp-registry-and-bm25-index` en `aecb-aecb-agy`).
  - Sobrescribir en GitHub el cuerpo de issues abiertas que ya hayan sido redactadas sin el placeholder `<rutas>`.
  - Dependencias externas fuera de la librería estándar de Python (`stdlib`).

## 2. Requisitos funcionales

- **RF-01 (Extracción de las 4 secciones reales desde `TODO.md` y épicas)**:
  - Leer del bloque indentado de cada tarea en `TODO.md` las entradas `Motivación`, `Criterios de aceptación`, `Paridad` y `Artefactos` (respetando el orden canónico `WORK_ITEM_SECTIONS` de `doc_templates.py`).
  - Si alguna sección no está detallada en `TODO.md` (tareas rápidas o escuetas), aplicar *fallback* limpio al texto por defecto actual de esa sección para que `doc_templates.check_work_item()` siga dando `0` errores.
  - Extraer del bloque descriptivo (`> ...`) bajo `## Épica:` cualquier ruta documental del repositorio (ej. `doc/06-backlog/plans/REQ_*.md`, `PLAN_*.md`, `doc/02-adr/ADR_*.md`) e incluirla automáticamente en `## 4. Artefactos` junto al enlace directo a la línea de la tarea en `TODO.md#L<n>`.
- **RF-02 (Resolución determinista de URL del repositorio y rama base)**:
  - Resolver la URL base HTTPS del repositorio a partir de `git remote get-url origin` soportando formatos HTTPS (`https://github.com/<owner>/<repo>(.git)`) y SSH (`git@github.com:<owner>/<repo>(.git)`), eliminando cualquier credencial accidental en la URL.
  - Determinar la rama por defecto desde `refs/remotes/origin/HEAD` con *fallback* a `main`.
  - Si el repositorio no tiene remoto GitHub configurado, degradar sin error (*fail-open*) manteniendo las rutas en formato código `` `ruta` ``.
- **RF-03 (Formateo sin enlaces rotos: existentes como link, futuros como código)**:
  - Para cada ruta detectada en `Artefactos` o documentos heredados:
    - Si la ruta corresponde a un fichero o directorio ya versionado en el repositorio (`git ls-files` / existente en `HEAD`), renderizar enlace Markdown clicable: `[<ruta>](https://github.com/<owner>/<repo>/blob/<rama>/<ruta>)` (o `/tree/<rama>/<ruta>` si es carpeta).
    - Si la ruta aún no existe en el repositorio (entregables futuros a crear por la tarea, p. ej. `scripts/py/mcp_pool.py`, o comodines como `scripts/py/{a,b}.py`), mantenerla tal cual como código `` `ruta` `` para evitar enlaces `404`.
- **RF-04 (Generación en futuras issues y sincronización de placeholders en `gh-sync`)**:
  - Toda nueva issue creada por `backlog.py gh-sync` o `backlog.py add --gh` se publicará directamente con el cuerpo enriquecido de 4 secciones y links del repo.
  - En `backlog.py gh-sync`, detectar las issues abiertas vinculadas (`issue=<N>`) cuyo cuerpo remoto aún contenga el placeholder literal `` `<rutas>` `` y actualizarlas automáticamente mediante `gh issue edit <N> --body ...` (soportando `--dry-run` / `--check` sin mutar). Las issues cuyo cuerpo ya no tenga `` `<rutas>` `` no se tocan.
- **RF-05 (Enlaces clicables en `new_lifecycle_task.py --attach-issue`)**:
  - Reutilizar el resolutor de enlaces en `format_lifecycle_artifacts_comment()` para que los artefactos adjuntados en comentarios de GitHub Issue incluyan su link al repo cuando estén versionados y `` `ruta` `` cuando sean borradores locales aún no subidos.

## 3. Requisitos no funcionales

- **Rendimiento**: Resolución local de `origin`, rama por defecto e índice `git ls-files` cacheada una sola vez por ejecución (`< 100 ms`), sin llamadas adicionales a la API de GitHub por ruta.
- **Seguridad (`security-review`)**:
  - Sanitizar URLs procedentes de `git remote get-url origin`: descartar `userinfo` (`user:token@github.com`) antes de construir enlaces públicos y aceptar únicamente esquemas `https://` hacia el host del remoto.
  - Confinar la comprobación de rutas al interior de `repo.root` (`Path.resolve().relative_to(root)`), bloqueando cualquier *path traversal* (`../`).
- **Coste y Calidad (`sonarqube-quality-gate`)**:
  - Presupuesto `$0` (`stdlib` pura, uso de `gh` CLI ya existente).
  - Módulo nuevo `scripts/py/backlog_issue_body.py` `<= 400` líneas, complejidad cognitiva/ciclomática `<= 15` (`S3776`), anidamiento `< 4`, `<= 7` parámetros (`S107`) y cobertura `pytest >= 80 %`.

## 4. Impacto y retrocompatibilidad

- **Contratos afectados**:
  - `scripts/py/backlog.py`: `issue_body_for()` mantiene su firma retrocompatible (aceptando contexto opcional de repositorio/texto de `TODO.md`) y `gh-sync` añade actualización de issues abiertas con placeholder `` `<rutas>` ``.
  - `scripts/py/new_lifecycle_task.py`: `format_lifecycle_artifacts_comment()` conserva su firma actual.
  - Sin cambios en `.governance/aecb.json` ni en esquemas JSON de `.git/aecb-backlog/state.json`.
- **¿Rompe algo?**: **`NO`**.
  - Cumple íntegramente `WORK_ITEM_SECTIONS` (`Motivación`, `Criterios de aceptación`, `Paridad`, `Artefactos`), por lo que `doc_templates.py check` y `test_work_item_parity.py` permanecen en verde.
  - En repositorios sin remoto GitHub o sin `gh` autenticado, degrada limpiamente al formato Markdown en código `` `ruta` ``.
- **Rollback (`< 2` minutos)**:
  - Reversión atómica del squash commit de la PR en `main` + `sync_harness.py`.

<!-- aecb-extensions -->

## 5. Criterios de aceptación

- [ ] **CA-01 (Vuelco de 4 secciones y herencia de épica)**: Dada una tarea en `TODO.md` con sub-viñetas `Motivación`, `Criterios de aceptación`, `Paridad` y `Artefactos` bajo una `## Épica:` que cita `doc/06-backlog/plans/REQ_x.md`, cuando se genera su cuerpo con `issue_body_for`, entonces el Markdown resultante contiene el texto real de las 4 secciones, el enlace a `TODO.md#L<n>` y la referencia a `REQ_x.md`.
- [ ] **CA-02 (Links a existentes vs código en futuros)**: Dado un repositorio con remoto `origin` en GitHub, cuando `Artefactos` contiene un documento versionado (`doc/00-governance/LOCAL_LLM_GOVERNANCE.md`) y un fichero aún inexistente (`scripts/py/nuevo.py`), entonces el primero se formatea como link `[doc/00-governance/LOCAL_LLM_GOVERNANCE.md](https://github.com/<owner>/<repo>/blob/<branch>/doc/00-governance/LOCAL_LLM_GOVERNANCE.md)` y el segundo permanece como `` `scripts/py/nuevo.py` `` sin generar enlaces `404`.
- [ ] **CA-03 (Fallback y sanitización)**: Dada una tarea mínima sin sub-viñetas o un remoto con credenciales embebidas (`https://token@github.com/org/repo.git`), cuando se genera el cuerpo, entonces usa los textos de *fallback* válidos para `check_work_item()` y nunca filtra el token en la URL generada.
- [ ] **CA-04 (Actualización selectiva en `gh-sync`)**: Dadas dos issues abiertas en GitHub —una con `- <rutas>` y otra ya editada sin `<rutas>`—, cuando se ejecuta `backlog.py gh-sync`, entonces solo se invoca `gh issue edit` sobre la que conserva `- <rutas>`, respetando intacta la otra.
- [ ] **CA-05 (Calidad y verificación)**: `python scripts/py/ci_local.py run`, `python scripts/py/doc_templates.py check` y `python scripts/py/audit_plugin_parity.py` finalizan con `exit 0` y cobertura `pytest >= 80 %` en el nuevo módulo.

## 6. Paridad aecb-agy ↔ aecb-claude

- **Comportamiento 100 % simétrico**: `backlog_issue_body.py`, `backlog.py` y `new_lifecycle_task.py` viven en `scripts/py/` y se espejan 1-a-1 en `aecb-claude/scripts/py/` mediante `python scripts/py/sync_harness.py`, garantizando idéntica generación y sincronización tanto desde Antigravity (`agy`) como desde Claude Code (`/aecb-todo`, `/epic-decompose`, `/epic-sync`).

## 7. Preguntas abiertas

- **P-01 (Resuelta)**: Ejecución en worktree paralelo aislado `C:\Workspace\projects\aecb.wt\backlog-auto-issue-repo-links` sin tocar `aecb-aecb-agy` ni `main`.

## 8. Referencias

- `scripts/py/backlog.py`
- `scripts/py/new_lifecycle_task.py`
- `scripts/py/doc_templates.py`
- `doc/06-backlog/TODO.md`
- `doc/02-adr/ADR_aecb_0005_shared_backlog_multi_harness.md`
