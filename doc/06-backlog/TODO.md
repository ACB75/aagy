# PROTOCOLO DE EJECUCIÓN Y BACKLOG MAESTRO | AECB ECOSYSTEM

> **Directiva de Agente Autónomo:**
>
> 1. **Orden Topológico:** Resuelve las tareas en el orden de este fichero y respeta `deps=` (números de issue que tienen que estar cerrados antes). Las épicas #103, #80 y #91 están cerradas; queda la validación de la UI en Windows (#122).
> 2. **Flujo Git:** Una rama `<type>/<project>/<name>` y un PR por tarea, con tests unitarios/e2e en verde. Sin `auto-merge`: el merge lo hace una persona.
> 3. **Tarea Final Obligatoria:** Cada ronda de épicas termina con una tarea que revisa toda la documentación y borra lo desfasado (como #97). Depende de todas las demás: cualquier épica o tarea nueva se añade a su `deps=`.
> 4. **Paridad issues ↔ TODO:** Toda issue abierta tiene aquí su tarea con `issue=<N>`, y toda tarea con `issue=` apunta a una issue abierta. Las ideas en `Draft` de `IDEAS.md` no necesitan issue. Lo comprueba `python scripts/py/backlog.py gh-sync --check`; issues, PR y tareas comparten secciones (Motivación, Criterios de aceptación, Paridad, Artefactos).

---

## 1. Backlog Activo

## Épica: Rename del proyecto a `aecb` (raíz genérica + `aecb-<harness>`)

> El proyecto pasa a llamarse `aecb` (*Anything Everything Can Believe*). La raíz es genérica y cada harness tiene su implementación en `aecb-<harness>/` (`aecb-agy`, `aecb-claude`), declarada en `harnesses.json`. Rename completo, sin compatibilidad con los nombres anteriores.

- [ ] **Rename completo a `aecb` con raíz genérica, `aecb-agy/`, `aecb-claude/` y registro de harnesses**
  <!-- aecb-task: id=aecb-rename-estructura epic=rename-aecb issue=163 -->
  - **Motivación**: Un solo nombre para todo el proyecto y una estructura que admite más harnesses sin tocar el núcleo.
  - **Criterios de aceptación**: `harnesses.json`; la raíz no se instala; `sync_harness.py` y `audit_plugin_parity.py` trabajan con N harnesses; ningún resto del nombre anterior; CI local en verde.
  - **Paridad**: `aecb-agy` y `aecb-claude` implementan las mismas capacidades del registro.
  - **Artefactos**: `harnesses.json`, `aecb-agy/`, `aecb-claude/`, `scripts/py/{harness_registry,sync_harness,audit_plugin_parity}.py`, todo el repo.

- [ ] **Migración sin legado al reinstalar, `/aecb-doctor --harness` y versión 6.0.0**
  <!-- aecb-task: id=aecb-migracion-doctor epic=rename-aecb issue=164 deps=163 -->
  - **Motivación**: Las instalaciones anteriores se migran por completo al reinstalar, avisando y pidiendo confirmación antes; no se toleran nombres viejos.
  - **Criterios de aceptación**: `aecb_migrate.py` (plan → confirmación → aplicar → informe, `--dry-run`, idempotente); un único doctor con `--harness <id>|all`; guardián de CI contra el nombre anterior; 6.0.0 en todos los manifiestos.
  - **Paridad**: La misma migración y el mismo doctor para todos los harnesses del registro.
  - **Artefactos**: `scripts/py/{aecb_migrate,aecb_doctor}.py`, `install.*`, `scripts/{ps1,sh}/aecb-sync.*`, `doc/02-adr/`.

## Épica: UI de Claude Code y Antigravity (#116)

> Status line, avisos de escritorio, `ccusage` opcional y extensiones de VS Code (#116, PR #119), con paridad hasta donde Antigravity lo permite. Runbook: doc/04-operations/runbooks/MANUAL_ui.md

- [ ] **Validar la UI en Windows 11 (status line, toast y CI local)**
  <!-- aecb-task: id=ui-windows-validation epic=ui-de-claude-code-y-antigravity-116 issue=122 deps=116 -->
  - Pendiente, no se hace todavía: cerrar las sesiones de Claude, `git pull --ff-only origin main`,
    `aecb-sync.ps1 generic -Hard`, reinstalar aecb-claude (sale de la caché 4.4.0), abrir una sesión nueva y
    pasar `/aecb-doctor` y `/aecb-claude-doctor` antes de revisar los criterios.

## Épica: Plugin autónomo, automejora coste/rendimiento y modos de operación

> Evolución del plugin agnóstico para auto-detectar el stack del repo, optimizar tareas según historial de sesiones (coste/rendimiento) y soportar modo `auto` vs `manual`.

- [ ] **Auto-escaneo de stack del repositorio en el plugin (`aecb-sync --auto` / `SessionStart`)**
  <!-- aecb-task: id=auto-repo-scan epic=plugin-autonomo-y-modos -->
  - **Motivación**: Que al incorporar el plugin en cualquier repo sin configuración previa, detecte automáticamente el stack (`pom.xml`/`build.gradle`, `angular.json`, `go.mod`, `pyproject.toml`, `Dockerfile`/K8s, etc.) y active solo las skills y agentes necesarios.
  - **Criterios de aceptación**: Detección determinista en `repo_profiles.py`, respeto a `.governance/aecb-profiles.json` cuando exista, 0 escritura no autorizada en el repo, tests unitarios en verde.
  - **Paridad**: Mismo motor Python compartido en `aecb` y `aecb-claude`.
  - **Artefactos**: `scripts/py/repo_profiles.py`, `scripts/py/tests/test_repo_profiles.py`, `doc/02-adr/`.

- [ ] **Automejora y autodescubrimiento orientado a balance coste/rendimiento desde historial de sesiones**
  <!-- aecb-task: id=self-improve-cost-perf epic=plugin-autonomo-y-modos -->
  - **Motivación**: Analizar el historial de sesiones y observaciones para proponer e implementar nuevas skills, agentes o hooks optimizando el balance coste (tokens en catálogo/contexto) vs rendimiento (ahorro de tiempo/pasos repetidos).
  - **Criterios de aceptación**: Scoring coste/rendimiento en `self_improve.py --discover`, filtro automático de `consumer_refs` y rutas absolutas locales, síntesis de artefactos pasando los 4 gates (`AgentShield`, `Budget Gate`, `Smoke-Test`, confirmación según modo).
  - **Paridad**: Mismo motor Python en `aecb` y `aecb-claude`.
  - **Artefactos**: `scripts/py/self_improve.py`, `scripts/py/tests/test_self_improve.py`, `skills/agent-self-evaluation/SKILL.md`.

- [ ] **Integrar dos modos de operación: `auto` (commit + PR + auto-merge en verde) y `manual` (guardrails por acción)**
  <!-- aecb-task: id=operation-modes-auto-manual epic=plugin-autonomo-y-modos -->
  - **Motivación**: Permitir alternar por configuración (`aecb_config.py`: `workflow.mode` / `AECB_WORKFLOW_MODE`) entre flujo totalmente autónomo y flujo supervisado.
  - **Criterios de aceptación**:
    - **Modo `auto`**: los flujos de TODO/issues ejecutan commit, creación de PR y auto-merge automáticamente **solo** si todos los tests y quality gates pasan en verde (`exit 0`).
    - **Modo `manual`** (por defecto): salta un guardrail explícito de confirmación ante cada commit, PR, push o acción destructiva.
  - **Paridad**: Misma configuración y hooks en `aecb` y `aecb-claude`.
  - **Artefactos**: `scripts/py/aecb_config.py`, `scripts/py/complete_task_pr.py`, `scripts/py/hook_safety.py`, `rules/AGENTS.md`, tests unitarios.

## Épica: Auditoría integral 2026-11-29 (seguridad, DOC-17, paridad y calidad)

> Remediación derivada de la auditoría integral sobre el plugin, manteniendo agnosticismo estricto (`DOC-17`) y paridad entre ambos harnesses.

- [ ] **Confinar `root` y `url` en el MCP del modelo local y endurecer guardrails de hooks**
  <!-- aecb-task: id=aecb-local-mcp-y-guardrails-hooks epic=auditoria-integral-2026-11-29 issue=141 -->
  - **Motivación**: `_effective_root()` en `local_model_mcp.py` acepta rutas fuera de `_client_roots`, `local_model.url` puede ser sobrescrito por repositorios consumidores sin validar esquema ni host, y los guardrails `agent_worktree_guard.py`, `hook_safety.py` y `local_private_guard.py` admiten elusiones (`SEC-14`, `SEC-22`).
  - **Criterios de aceptación**: `_effective_root()` confinado a `_client_roots`/`self.root`, `local_model.url` restringido a la capa externa o variable dedicada con esquema `http`/`https`, bypass por subcadena y flags destructivos bloqueados, y tests unitarios de seguridad en verde.
  - **Paridad**: Mismo código y cobertura entre raíz y `aecb-claude`.
  - **Artefactos**: `scripts/py/{local_model_mcp,local_model,agent_worktree_guard,hook_safety,local_private_guard}.py`, `scripts/py/tests/`, `aecb-claude/`.

- [ ] **Purgar fugas DOC-17 de datos locales y añadir locking y rotación al estado persistente**
  <!-- aecb-task: id=aecb-purga-doc-17-y-locking-estado epic=auditoria-integral-2026-11-29 issue=142 -->
  - **Motivación**: `.governance/aecb.json`, `aecb-claude/.aecb-install.json`, ADRs, diagramas, runbooks, post-mortems, tests y `doc/STATUS.md` contienen referencias a proyectos consumidores, rutas absolutas locales, dominios privados, usuario del sistema o UUIDs de sesión; además `local_model_telemetry.py`, `backlog.py` y `self_improve.py` escriben ficheros de estado sin lock o sin rotación (`DOC-02`, `ARCH-16`, `DB-25`).
  - **Criterios de aceptación**: `consumer_refs` trasladado a la capa de entorno externa, `.aecb-install.json` retirado del control de versiones e ignorado, documentación y tests saneados sin referencias consumidoras/locales, locking + temporales únicos en telemetría/backlog y rotación con cota para `observations.jsonl`.
  - **Paridad**: Mismos scripts, reglas, `.gitignore` y documentación entre raíz y `aecb-claude`.
  - **Artefactos**: `.governance/aecb.json`, `.gitignore`, `aecb-claude/.aecb-install.json`, `doc/**`, `scripts/py/tests/test_agent_worktree.py`, `scripts/py/{local_model_telemetry,backlog,self_improve}.py`.

- [ ] **Reparar paridad `package.json`, `audit-docs.py`, índice ADR, docs de hooks y worktrees huérfanos**
  <!-- aecb-task: id=aecb-paridad-manifiestos-audit-docs-y-limpieza epic=auditoria-integral-2026-11-29 issue=143 deps=aecb-local-mcp-y-guardrails-hooks,aecb-purga-doc-17-y-locking-estado -->
  - **Motivación**: `package.json` sigue en `4.0.0` frente a `5.2.0`, `aecb-claude/package.json` apunta a un `main` inexistente, `audit-docs.py` falla con la clave `projects` de `docs-map.json` v2 y escanea `.claude/worktrees/`, falta `ADR_aecb_0006` en el índice, `aecb-claude/README.md` y `hooks/README.md` documentan scripts obsoletos u omiten hooks activos, hay 3 enlaces rotos en `done/`, 4 post-mortems plantilla vacíos, diferencias en `hooks.json`, worktrees huérfanos, hooks git sin instalar y modelos sin benchmark (`DOC-08`, `DOC-09`, `DOC-12`, `ARCH-16`, `ARCH-19`, `DOC-14`/`DOC-16`).
  - **Criterios de aceptación**: Manifiestos y `hooks.json` alineados en `5.2.0`, `audit-docs.py` compatible con `projects` e ignorando `.claude/worktrees/`, `ADR_aecb_0006` indexado, docs y enlaces reparados, post-mortems saneados, worktrees podados, hooks git instalados, benchmark de modelos completado y chequeos en verde.
  - **Paridad**: Paridad verificada entre raíz y `aecb-claude` mediante `audit_plugin_parity.py`.
  - **Artefactos**: `package.json`, `aecb-claude/package.json`, `hooks.json`, `aecb-claude/hooks/hooks.json`, `skills/docs-governance/scripts/audit-docs.py`, `scripts/py/workspace_audit.py`, `README.md`, `CLAUDE.md`, `aecb-claude/README.md`, `aecb-claude/hooks/README.md`, `doc/**`.

## Épica: Flujo GitHub Issues y Projects v2 (cerrada 2026-11-21 por agy)
