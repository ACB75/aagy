---
title: "**Consolidar `scripts/` (eliminando `bin/` y `aecb/`), purgar `.js`/`lib/` muertos, deduplicar `AGENTS.md` raíz, ordenar scripts raíz y actualizar `aecb-claude` al mismo nivel que `aecb`**"
status: COMPLETED
completed_at: "2026-11-20 22:56:37"
---

# TODO: **Consolidar `scripts/` (eliminando `bin/` y `aecb/`), purgar `.js`/`lib/` muertos, deduplicar `AGENTS.md` raíz, ordenar scripts raíz y actualizar `aecb-claude` al mismo nivel que `aecb`**

## 1. Descripción de la Tarea

- **Estado**: COMPLETED
- **Fecha de Finalización**: 2026-11-20 22:56:37

### Detalle Original

- **01 - ROLE:** Principal Repository Hygiene & Multi-Agent Packaging Engineer.
- **02 - CONTEXT:** `[Sector: Repo Hygiene & Dual-Plugin Parity]` `[Data Type: manifests/, schemas/, templates/, scripts/*.js, scripts/lib/, rules/AGENTS.md, pr-automerge-lifecycle.md, ~/.gemini/config/plugins/aecb-agy, plugin.json, VERSION, package-lock.json, .vscode/, .gemini/GEMINI.md, root AGENTS.md, install.ps1/.sh, aecb-sync.ps1/.sh, aecb-claude/]` `[Objective: (1) Eliminar scripts/bin/ y scripts/aecb/ si queda algún remanente frente a scripts/{py,ps1,sh}/tests/; (2) Purgar manifests/, schemas/, templates/ (raíz), plugin.json, VERSION, package-lock.json, .vscode/aecb.code-workspace y scripts/*.js + scripts/lib/ del instalador Node.js antiguo (unificando instalación de aecb-agy y aecb-claude vía install.ps1/.sh), además de revisar/podar .gemini/GEMINI.md y actualizar package.json (workspaces: aecb-claude); (3) Compactar rules/AGENTS.md de 21.4 KB a < 12 KB delegando tutoriales/detalles a skills lazy-loaded, fusionar pr-automerge-lifecycle.md en AGENTS.md y retirar la copia duplicada ~/.gemini/config/plugins/aecb-agy dejando solo aecb; (4) Dejar root AGENTS.md ultra-corto (~10-15 líneas), mantener install.ps1/.sh en raíz y mover aecb-sync a scripts/{pwsh,sh}/]` `[Restrictions: Zero-Breaking en hooks.json y flujo de instalación; pytest y tests pwsh/sh en verde]`.
- **03 - PHASE 1 (ANALYSIS):**
  - `scripts/*.js` (`10`) y `scripts/lib/` (`53`) contienen código heredado de Cursor/Codex/OpenCode sin uso en `aecb`.
  - `AGENTS.md` en raíz duplica `rules/AGENTS.md` y `aecb-sync` en raíz duplica lógica que pertenece a `scripts/{pwsh,sh}/`.
- **04 - PHASE 2 (STRATEGY):**
  - Purga selectiva + actualización de `aecb-claude` (paridad total con `aecb`) + adelgazamiento de raíz.
- **05 - PHASE 3 (EXECUTION):**
    1. Purgar remanentes de `bin/`, `aecb/` y módulos `.js`/`lib/` de Cursor/Codex/OpenCode; conservar/mover a `scripts/js/tests/` (o `aecb-claude/`) lo activo de Claude Code.
    2. Actualizar y renombrar `aecb` $\rightarrow$ `aecb-claude` funcionando igual que `aecb`.
    3. Reducir `AGENTS.md` raíz a ~10-15 líneas locales; mantener `install.ps1/.sh` en raíz y mover `aecb-sync` a `scripts/{pwsh,sh}/`.
    4. Verificar `pytest`, `audit-workspace.ps1` y `lint-markdown.ps1` (exit `0`).
- **06 - PHASE 4 (CRITIC):**
  - *Auditoría*: Confirmar que `install.ps1` / `.sh` instala tanto `aecb` como `aecb-claude` sin rutas rotas.
- **07 - PHASE 5 (FORMAT):**
  - Raíz limpia, `scripts/{py,pwsh,sh,js}/tests/` ordenado y `aecb-claude` operativo.
- **MODELO & AGENTE ASIGNADO:** **Carbon ($C_6$) / Gemini 3.8 Flash** (~1.500 tokens).
- **COMPACT TRIGGER:** Tras squash-automerge de PR en `main`.

## 2. Verificación y Criterios de Aceptación

- [x] Tarea implementada y verificada contra criterios de aceptación.

## 4. Metadatos de Integración y Commit

- **Rama / PR**: `refactor/aecb/root-cleanup-and-aecb-aecb-parity`
- **Commit SHA**: `72adabc`
- **Fecha**: `2026-11-20 22:56:37`
- **Gobernanza**: Quality Gate A / markdownlint OK
