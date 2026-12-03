# PROTOCOLO DE EJECUCIÓN Y BACKLOG MAESTRO | AECB ECOSYSTEM

> **Directiva de Agente Autónomo:**
>
> 1. **Orden Topológico:** Resuelve las tareas en el orden de este fichero y respeta `deps=` (números de issue que tienen que estar cerrados antes). Las épicas #103, #80 y #91 están cerradas, igual que #122 y la auditoría #141-#143.
> 2. **Flujo Git:** Una rama `<type>/<project>/<name>` y un PR por tarea, con tests unitarios/e2e en verde. Sin `auto-merge` por defecto: el merge lo hace una persona. Única excepción: el modo `auto` opcional (#175), con todos los gates en verde.
> 3. **Tarea Final Obligatoria:** Cada ronda de épicas termina con una tarea que revisa toda la documentación y borra lo desfasado (como #97). Depende de todas las demás: cualquier épica o tarea nueva se añade a su `deps=`.
> 4. **Paridad issues ↔ TODO:** Toda issue abierta tiene aquí su tarea con `issue=<N>`, y toda tarea con `issue=` apunta a una issue abierta. Las ideas en `Draft` de `IDEAS.md` no necesitan issue. Lo comprueba `python scripts/py/backlog.py gh-sync --check`; issues, PR y tareas comparten secciones (Motivación, Criterios de aceptación, Paridad, Artefactos).

---

## 1. Backlog Activo

## Épica: Rename del proyecto a `aecb` (raíz genérica + `aecb-<harness>`) (cerrada 2026-12-03 por claude)

> El proyecto pasa a llamarse `aecb` (*Anything Everything Can Believe*). La raíz es genérica y cada harness tiene su implementación en `aecb-<harness>/` (`aecb-agy`, `aecb-claude`), declarada en `harnesses.json`. Rename completo, sin compatibilidad con los nombres anteriores.

## Épica: UI de Claude Code y Antigravity (#116) (cerrada 2026-12-03 por claude)

> Status line, avisos de escritorio, `ccusage` opcional y extensiones de VS Code (#116, PR #119), con paridad hasta donde Antigravity lo permite. Runbook: doc/04-operations/runbooks/MANUAL_ui.md

## Épica: Plugin autónomo, automejora coste/rendimiento y modos de operación

> Evolución del plugin agnóstico para auto-detectar el stack del repo, optimizar tareas según historial de sesiones (coste/rendimiento) y soportar modo `auto` vs `manual`.

- [ ] **Auto-escaneo de stack del repositorio en el plugin (`aecb-sync --auto` / `SessionStart`)**
  <!-- aecb-task: id=auto-repo-scan epic=plugin-autonomo-y-modos issue=173 -->
  - **Motivación**: Que al incorporar el plugin en cualquier repo sin configuración previa, detecte automáticamente el stack (`pom.xml`/`build.gradle`, `angular.json`, `go.mod`, `pyproject.toml`, `Dockerfile`/K8s, etc.) y active solo las skills y agentes necesarios.
  - **Criterios de aceptación**: Detección determinista en `repo_profiles.py`, respeto a `.governance/aecb-profiles.json` cuando exista, 0 escritura no autorizada en el repo, tests unitarios en verde.
  - **Paridad**: Mismo motor Python compartido en `aecb` y `aecb-claude`.
  - **Artefactos**: `scripts/py/repo_profiles.py`, `scripts/py/tests/test_repo_profiles.py`, `doc/02-adr/`.

- [ ] **Automejora y autodescubrimiento orientado a balance coste/rendimiento desde historial de sesiones**
  <!-- aecb-task: id=self-improve-cost-perf epic=plugin-autonomo-y-modos issue=174 -->
  - **Motivación**: Analizar el historial de sesiones y observaciones para proponer e implementar nuevas skills, agentes o hooks optimizando el balance coste (tokens en catálogo/contexto) vs rendimiento (ahorro de tiempo/pasos repetidos).
  - **Criterios de aceptación**: Scoring coste/rendimiento en `self_improve.py --discover`, filtro automático de `consumer_refs` y rutas absolutas locales, síntesis de artefactos pasando los 4 gates (`AgentShield`, `Budget Gate`, `Smoke-Test`, confirmación según modo).
  - **Paridad**: Mismo motor Python en `aecb` y `aecb-claude`.
  - **Artefactos**: `scripts/py/self_improve.py`, `scripts/py/tests/test_self_improve.py`, `skills/agent-self-evaluation/SKILL.md`.

- [ ] **Integrar dos modos de operación: `auto` (commit + PR + auto-merge en verde) y `manual` (guardrails por acción)**
  <!-- aecb-task: id=operation-modes-auto-manual epic=plugin-autonomo-y-modos issue=175 -->
  - **Motivación**: Permitir alternar por configuración (`aecb_config.py`: `workflow.mode` / `AECB_WORKFLOW_MODE`) entre flujo totalmente autónomo y flujo supervisado.
  - **Criterios de aceptación**:
    - **Modo `auto`**: los flujos de TODO/issues ejecutan commit, creación de PR y auto-merge automáticamente **solo** si todos los tests y quality gates pasan en verde (`exit 0`).
    - **Modo `manual`** (por defecto): salta un guardrail explícito de confirmación ante cada commit, PR, push o acción destructiva.
  - **Paridad**: Misma configuración y hooks en `aecb` y `aecb-claude`.
  - **Artefactos**: `scripts/py/aecb_config.py`, `scripts/py/complete_task_pr.py`, `scripts/py/hook_safety.py`, `rules/AGENTS.md`, tests unitarios. Al implementarlo, alinear los textos que aún dicen "sin auto-merge" sin matizar (`skills/engineering-lifecycle/SKILL.md`, `agents/lifecycle-coordinator.md`, plantilla y `REVIEW` de fase 4, `MANUAL_WORKFLOW.md`, `complete_task_pr.py`).

## Épica: Auditoría integral 2026-11-29 (seguridad, DOC-17, paridad y calidad) (cerrada 2026-12-03 por claude)

> Remediación derivada de la auditoría integral sobre el plugin, manteniendo agnosticismo estricto (`DOC-17`) y paridad entre ambos harnesses.

## Épica: Flujo GitHub Issues y Projects v2 (cerrada 2026-11-21 por agy)

## Épica: Plugin aislado aecb-llm: conector LLM genérico

> Plugin opcional aecb-llm (opción C) con un solo servidor MCP para los dos harness: núcleo /v1 compatible con OpenAI, conector local y remoto, y proxy MCP opcional apagado por defecto. REQ: doc/06-backlog/plans/REQ_aecb_generic_llm_connector.md

- [ ] **Catálogo RBAC y BM25 del proxy MCP opcional**
  <!-- aecb-task: id=mcp-catalog-bm25 epic=plugin-aislado-aecb-llm-conector-llm-generico issue=177 -->

- [ ] **Pool perezoso stdio/http del proxy MCP opcional**
  <!-- aecb-task: id=mcp-pool epic=plugin-aislado-aecb-llm-conector-llm-generico issue=178 deps=177 -->

- [ ] **Meta-tools del proxy MCP opcional, activadas solo con registry**
  <!-- aecb-task: id=mcp-meta-tools epic=plugin-aislado-aecb-llm-conector-llm-generico issue=179 deps=178 -->

- [ ] **Plugin aislado aecb-llm, renombrado y migración desde aecb-local**
  <!-- aecb-task: id=aecb-llm-plugin epic=plugin-aislado-aecb-llm-conector-llm-generico issue=185 -->

- [ ] **Modo conector remoto HTTP stateless de aecb-llm**
  <!-- aecb-task: id=aecb-llm-remote epic=plugin-aislado-aecb-llm-conector-llm-generico issue=186 deps=185 -->

- [ ] **Diagnóstico DOC-16/DOC-17, telemetría y auditoría sin PII de aecb-llm**
  <!-- aecb-task: id=aecb-llm-diagnostics epic=plugin-aislado-aecb-llm-conector-llm-generico issue=180 deps=185 -->

- [ ] **ADR, manual, gobernanza y cierre de paridad de la épica aecb-llm**
  <!-- aecb-task: id=aecb-llm-docs epic=plugin-aislado-aecb-llm-conector-llm-generico issue=181 deps=177,178,179,180,185,186 -->
