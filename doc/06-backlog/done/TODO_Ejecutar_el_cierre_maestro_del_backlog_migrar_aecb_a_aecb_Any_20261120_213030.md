---
title: "**Ejecutar el cierre maestro del backlog: migrar `/aecb` a `/aecb` (*Anything Everything Can Believe*) conservando el historial Git, aplicando *full rename* a `aecb` y sincronizando el plugin `aecb` para Claude Code en `aecb/aecb/`**"
status: COMPLETED
completed_at: "2026-11-20 21:30:30"
---

# TODO: **Ejecutar el cierre maestro del backlog: migrar `/aecb` a `/aecb` (*Anything Everything Can Believe*) conservando el historial Git, aplicando *full rename* a `aecb` y sincronizando el plugin `aecb` para Claude Code en `aecb/aecb/`**

## 1. Descripción de la Tarea

- **Estado**: COMPLETED
- **Fecha de Finalización**: 2026-11-20 21:30:30

### Detalle Original

- **01 - ROLE:** Principal Release & Repository Migration Architect (experto en rebranding estructural de monorepos, migración segura de git remotes/workspaces y publicación de plugins multiagente).
- **02 - CONTEXT:** `[Sector: Repository Lifecycle & Brand Migration]` `[Data Type: Git repo /aecb -> /aecb (preservando historial), plugin aecb + plugin Claude Code aecb/aecb/ sincronizado]` `[Objective: Migrar el repositorio actual /aecb a /aecb ("Anything Everything Can Believe") conservando el historial Git, renombrando el remoto en GitHub (gh repo rename aecb), aplicando full rename a aecb (incluido ~/.gemini/config/plugins/antigravity) y manteniendo dentro de aecb/aecb/ el plugin para Claude Code llamado aecb siempre sincronizado con aecb para paridad multiagente]` `[Restrictions: Ejecutar EXCLUSIVAMENTE como última tarea del TODO.md tras completar y verificar todas las prioridades anteriores; conservar el historial Git completo; NO regenerar ni purgar la documentación en esta tarea (se ajustará a posteriori); prohibido ejecutar rm/delete destructivo sin verificación previa en /aecb y confirmación explícita del usuario; mantener 0 enlaces rotos y 100% cumplimiento de budget hard gate + paridad aecb<->aecb]`.
- **03 - PHASE 1 (ANALYSIS):**
  - El directorio/nombre raíz `/aecb` ya no refleja la identidad nativa de *Anything Everything Can Believe* (`/aecb`), y es necesario unificar el ecosistema manteniendo el plugin de Claude Code (`aecb`) sincronizado dentro de `aecb/aecb/`.
  - La documentación se actualizará a posteriori, por lo que esta tarea se centra exclusivamente en la migración limpia de repositorio, remoto, plugin instalado y paridad `aecb` $\leftrightarrow$ `aecb` sin duplicar trabajo documental.
- **04 - PHASE 2 (STRATEGY):**
  - *Enfoque A (In-Place Rename)*: Renombrar carpeta y editar archivos en sitio, arriesgando romper rutas activas antes de validar.
  - *Enfoque B (History-Preserving Cutover & Dual-Plugin Parity - Recomendado)*:
      1. Verificar que todas las tareas previas (`2.3` a `4.4`) estén archivadas en `TODO_DONE/` y en verde (`audit-workspace.ps1` + `pytest`).
      2. Migrar `<padre>\aecb` hacia `<padre>\aecb` (*Anything Everything Can Believe*) **conservando el historial Git completo** y renombrar el remoto (`gh repo rename aecb`), aplicando *full rename* a `aecb` (`plugin.json`, `package.json`, rutas y `~/.gemini/config/plugins/antigravity`).
      3. Estructurar y sincronizar dentro de `aecb/aecb/` el plugin para Claude Code llamado **`aecb`** (con chequeo de paridad automatizado `aecb` $\leftrightarrow$ `aecb` para operar de forma idéntica en multiagentes).
      4. Validar integridad completa en `/aecb` (`pytest`, `audit-workspace.ps1`, `lint-markdown.ps1`, smoke-test de ambos plugins) y, solo tras confirmación explícita del usuario, eliminar el antiguo directorio `/aecb`.
- **05 - PHASE 3 (EXECUTION):**
    1. Gate previo: confirmar backlog previo (`2.3`–`4.4`) completado al 100%.
    2. Crear `/aecb` preservando el historial Git (`git log` íntegro), renombrar remoto en GitHub (`gh repo rename aecb`) y ejecutar *full rename* de identidad a `aecb` / *Anything Everything Can Believe*.
    3. Consolidar dentro de `aecb/aecb/` el plugin de Claude Code **`aecb`** y su mecanismo/script de sincronización y paridad continua con `aecb`.
    4. Validar `pytest`, `audit-workspace.ps1` y `lint-markdown.ps1` con código de salida `0`.
    5. Actualizar el plugin instalado a `~/.gemini/config/plugins/antigravity`, obtener confirmación final del usuario y retirar `/aecb`.
- **06 - PHASE 4 (CRITIC):**
  - *Auditoría*: Riesgo crítico de pérdida irreversible si se borra `/aecb` antes de validar el 100% de tests, git remote y enlaces en `app` o `~/.gemini/`. Mitigación: cutover en dos pasos con verificación integral en `/aecb` y confirmación explícita antes de borrar `/aecb`.
- **07 - PHASE 5 (FORMAT):**
  - Repositorio `/aecb` operativo con historial íntegro, remoto renombrado, `aecb/aecb/` sincronizado, tests y `audit-workspace.ps1` en verde (exit `0`).
- **MODELO & AGENTE ASIGNADO:** **Argon ($Ar_{18}$) / Gemini 3.8 Pro Thinking** (~6.000 tokens) para la auditoría de cutover y paridad; **Carbon ($C_6$)** para *full rename* y validación.
- **COMPACT TRIGGER:** Al completar el cutover final en `/aecb`.

## 2. Verificación y Criterios de Aceptación

- [x] Tarea implementada y verificada contra criterios de aceptación.

## 4. Metadatos de Integración y Commit

- **Rama / PR**: `chore/aecb/repo-migration-cutover`
- **Commit SHA**: `90facff`
- **Fecha**: `2026-11-20 21:30:30`
- **Gobernanza**: Quality Gate A / markdownlint OK
