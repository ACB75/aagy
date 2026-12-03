# Autopsia Post-Incidente (Post-Mortem 5W): fix/scripts/install-dir-creation

> **Guía de Gobernanza SRE (ADR-0008):**
>
> - Esta autopsia es estrictamente **sin culpables (blameless)**. Su propósito es fortalecer los sistemas, guardrails y procesos defensivos de ingeniería.
> - Se genera automáticamente tras la resolución de ramas `fix/*`.

---

## 1. Metadatos del Incidente

- **Identificador de Rama / Incidente**: `fix/scripts/install-dir-creation`
- **Fecha y Hora de Cierre (UTC)**: `2026-11-20T20:32:32Z`
- **Ingeniero Responsable / Autor**: `mantenedor`
- **Entorno Afectado**: `LOCAL / DEV`
- **Severidad Preliminar**: `SEV-2 (Degradación Parcial)`
- **Impacto en Error Budget (SLO)**: `Agotamiento < 0.1% del presupuesto mensual`
- **Resumen de Cambios (Git Diff)**:
  `doc/INDEX.md                                       |   1 +
 doc/LOG.md                                         |  19 ++
 doc/STATUS.md                                      |   7 +-
 doc/TODO.md                                        |  95 ++++++---
 ...acklog_migrar_aecb_a_aecb_Any_20261120_213030.md |  50 +++++
 doc/manual/MANUAL_aecb_claude_parity_and_migration.md |  84 ++++++++
 .../DOCS_aecb_clean_docs_and_repo_migration.md     |  38 ++++
 .../PLAN_aecb_clean_docs_and_repo_migration.md     | 110 +++++++++++
 doc/plan/REQ_aecb_unified_self_improvement.md      |  83 ++++++++
 .../REVIEW_aecb_clean_docs_and_repo_migration.md   |  58 ++++++
 .../.claude-plugin/PLUGIN_SCHEMA_NOTES.md          |   0
 {aecb-claude => aecb}/.claude-plugin/README.md       |   0
 .../.claude-plugin/marketplace.json                |   0
 {aecb-claude => aecb}/.claude-plugin/plugin.json     |   0
 .../.claude/commands/add-language-rules.md         |   0
 .../.claude/commands/database-migration.md         |   0
 .../.claude/commands/feature-development.md        |   0
 {aecb-claude => aecb}/.claude/aecb-tools.json         |   0
 {aecb-claude => aecb}/.claude/enterprise/controls.md |   0
 .../instincts/inherited/aecb-instincts.yaml         |   0
 {aecb-claude => aecb}/.claude/identity.json          |   0
 {aecb-claude => aecb}/.claude/package-manager.json   |   0
 .../.claude/research/aecb-research-playbook.md      |   0
 .../.claude/rules/aecb-guardrails.md                |   0
 {aecb-claude => aecb}/.claude/rules/node.md          |   0
 .../.claude/team/aecb-team-config.json              |   0
 .../.claude/workflows/aecb-pro-security-roadmap.js  |   0
 {aecb-claude => aecb}/CLAUDE.md                      |   0
 {aecb-claude => aecb}/README.md                      |   0
 {aecb-claude => aecb}/SOUL.md                        |   0
 {aecb-claude => aecb}/agent.yaml                     |   0
 {aecb-claude => aecb}/commands/aside.md              |   0
 {aecb-claude => aecb}/commands/astra-review.md       |   0
 {aecb-claude => aecb}/commands/auto-update.md        |   0
 {aecb-claude => aecb}/commands/build-fix.md          |   0
 {aecb-claude => aecb}/commands/checkpoint.md         |   0
 {aecb-claude => aecb}/commands/code-review.md        |   0
 {aecb-claude => aecb}/commands/cost-report.md        |   0
 {aecb-claude => aecb}/commands/cpp-build.md          |   0
 {aecb-claude => aecb}/commands/cpp-review.md         |   0
 {aecb-claude => aecb}/commands/cpp-test.md           |   0
 {aecb-claude => aecb}/commands/aecb-guide.md          |   0
 {aecb-claude => aecb}/commands/epic-claim.md         |   0
 {aecb-claude => aecb}/commands/epic-decompose.md     |   0
 {aecb-claude => aecb}/commands/epic-publish.md       |   0
 {aecb-claude => aecb}/commands/epic-review.md        |   0
 {aecb-claude => aecb}/commands/epic-sync.md          |   0
 {aecb-claude => aecb}/commands/epic-unblock.md       |   0
 {aecb-claude => aecb}/commands/epic-validate.md      |   0
 {aecb-claude => aecb}/commands/evolve.md             |   0
 {aecb-claude => aecb}/commands/fastapi-review.md     |   0
 {aecb-claude => aecb}/commands/feature-dev.md        |   0
 {aecb-claude => aecb}/commands/flutter-build.md      |   0
 {aecb-claude => aecb}/commands/flutter-review.md     |   0
 {aecb-claude => aecb}/commands/flutter-test.md       |   0
 {aecb-claude => aecb}/commands/gan-build.md          |   0
 {aecb-claude => aecb}/commands/gan-design.md         |   0
 {aecb-claude => aecb}/commands/go-build.md           |   0
 {aecb-claude => aecb}/commands/go-review.md          |   0
 {aecb-claude => aecb}/commands/go-test.md            |   0
 {aecb-claude => aecb}/commands/gradle-build.md       |   0
 {aecb-claude => aecb}/commands/harness-audit.md      |   0
 {aecb-claude => aecb}/commands/hookify-configure.md  |   0
 {aecb-claude => aecb}/commands/hookify-help.md       |   0
 {aecb-claude => aecb}/commands/hookify-list.md       |   0
 {aecb-claude => aecb}/commands/hookify.md            |   0
 {aecb-claude => aecb}/commands/instinct-export.md    |   0
 {aecb-claude => aecb}/commands/instinct-import.md    |   0
 {aecb-claude => aecb}/commands/instinct-status.md    |   0
 {aecb-claude => aecb}/commands/jira.md               |   0
 {aecb-claude => aecb}/commands/kotlin-build.md       |   0
 {aecb-claude => aecb}/commands/kotlin-review.md      |   0
 {aecb-claude => aecb}/commands/kotlin-test.md        |   0
 {aecb-claude => aecb}/commands/learn-eval.md         |   0
 {aecb-claude => aecb}/commands/learn.md              |   0
 {aecb-claude => aecb}/commands/loop-start.md         |   0
 {aecb-claude => aecb}/commands/loop-status.md        |   0
 {aecb-claude => aecb}/commands/marketing-campaign.md |   0
 {aecb-claude => aecb}/commands/model-route.md        |   0
 {aecb-claude => aecb}/commands/multi-backend.md      |   0
 {aecb-claude => aecb}/commands/multi-execute.md      |   0
 {aecb-claude => aecb}/commands/multi-frontend.md     |   0
 {aecb-claude => aecb}/commands/multi-plan.md         |   0
 {aecb-claude => aecb}/commands/multi-workflow.md     |   0
 {aecb-claude => aecb}/commands/orch-add-feature.md   |   0
 {aecb-claude => aecb}/commands/orch-build-mvp.md     |   0
 .../commands/orch-change-feature.md                |   0
 {aecb-claude => aecb}/commands/orch-fix-defect.md    |   0
 {aecb-claude => aecb}/commands/orch-refine-code.md   |   0
 {aecb-claude => aecb}/commands/orch-review.md        |   0
 {aecb-claude => aecb}/commands/plan-canvas.md        |   0
 {aecb-claude => aecb}/commands/plan-prd.md           |   0
 {aecb-claude => aecb}/commands/plan.md               |   0
 {aecb-claude => aecb}/commands/pm2.md                |   0
 {aecb-claude => aecb}/commands/pr.md                 |   0
 {aecb-claude => aecb}/commands/project-init.md       |   0
 {aecb-claude => aecb}/commands/projects.md           |   0
 {aecb-claude => aecb}/commands/promote.md            |   0
 {aecb-claude => aecb}/commands/prp-commit.md         |   0
 {aecb-claude => aecb}/commands/prp-implement.md      |   0
 {aecb-claude => aecb}/commands/prp-plan.md           |   0
 {aecb-claude => aecb}/commands/prp-pr.md             |   0
 {aecb-claude => aecb}/commands/prp-prd.md            |   0
 {aecb-claude => aecb}/commands/prune.md              |   0
 {aecb-claude => aecb}/commands/python-review.md      |   0
 {aecb-claude => aecb}/commands/quality-gate.md       |   0
 {aecb-claude => aecb}/commands/react-build.md        |   0
 {aecb-claude => aecb}/commands/react-review.md       |   0
 {aecb-claude => aecb}/commands/react-test.md         |   0
 {aecb-claude => aecb}/commands/refactor-clean.md     |   0
 {aecb-claude => aecb}/commands/resume-session.md     |   0
 {aecb-claude => aecb}/commands/review-pr.md          |   0
 {aecb-claude => aecb}/commands/rust-build.md         |   0
 {aecb-claude => aecb}/commands/rust-review.md        |   0
 {aecb-claude => aecb}/commands/rust-test.md          |   0
 {aecb-claude => aecb}/commands/santa-loop.md         |   0
 {aecb-claude => aecb}/commands/save-session.md       |   0
 {aecb-claude => aecb}/commands/security-scan.md      |   0
 {aecb-claude => aecb}/commands/sessions.md           |   0
 {aecb-claude => aecb}/commands/setup-pm.md           |   0
 {aecb-claude => aecb}/commands/skill-create.md       |   0
 {aecb-claude => aecb}/commands/skill-health.md       |   0
 {aecb-claude => aecb}/commands/skill-host-compat.md  |   0
 {aecb-claude => aecb}/commands/test-coverage.md      |   0
 {aecb-claude => aecb}/commands/token-card.md         |   0
 {aecb-claude => aecb}/commands/update-codemaps.md    |   0
 {aecb-claude => aecb}/commands/update-docs.md        |   0
 {aecb-claude => aecb}/commands/vue-review.md         |   0
 {aecb-claude => aecb}/hooks/README.md                |   0
 {aecb-claude => aecb}/hooks/codex-hooks.json         |   0
 .../hooks/hermes/check-console-log.py              |   0
 .../hooks/hermes/config-protection.py              |   0
 {aecb-claude => aecb}/hooks/hooks.json               |   0
 {aecb-claude => aecb}/hooks/hooks.metadata.json      |   0
 .../hooks/memory-persistence/README.md             |   0
 .../hooks/memory-persistence/hooks.json            |   0
 {aecb-claude => aecb}/hooks/qoder-hooks.json         |   0
 {aecb-claude => aecb}/package.json                   |   4 +-
 .../scaffolds/cursor/aecb-agent-data.json           |   0
 {aecb-claude => aecb}/scaffolds/cursor/hooks.json    |   0
 .../scaffolds/cursor/rules/aecb-agent-data-home.mdc |   0
 install.ps1                                        |  12 +-
 install.sh                                         |  10 +-
 package.json                                       |   8 +-
 plugin.json                                        |   8 +-
 scripts/ps1/audit-plugin-parity.ps1        |  40 ++++
 scripts/sh/audit-plugin-parity.sh         |  19 ++
 scripts/ps1/complete-task-pr.ps1           |  10 +
 scripts/sh/complete-task-pr.sh            |   5 +
 scripts/py/audit_plugin_parity.py             | 213 +++++++++++++++++++++
 scripts/py/format_commit.py                   |   2 +-
 scripts/py/security_audit.py                  |   2 +-
 scripts/py/sonar_audit.py                     |   2 +-
 scripts/py/tests/test_audit_plugin_parity.py  | 103 ++++++++++
 154 files changed, 934 insertions(+), 49 deletions(-)`

---

## 2. Resumen Ejecutivo (Blameless Summary)

Breve resumen descriptivo del fallo observado, cómo fue detectado por las sondas o tests, y la estrategia aplicada para mitigar y solventar la anomalía.

---

## 3. Análisis Exhaustivo de las 5W

### 3.1. Who (Quién / Qué Componentes)

- **Microservicios afectados**: Componentes o módulos involucrados en la degradación.
- **Actores y dependencias**: Clientes, proxies Ingress, colas o bases de datos que interactuaron con el fallo.

### 3.2. What (Qué Ocurrió)

- **Síntomas observables**: Códigos de error HTTP 5xx, timeouts, memory leaks o excepciones no controladas.
- **Impacto**: Número de peticiones degradadas o impacto en la experiencia de usuario.

### 3.3. When (Cronología de Eventos UTC)

- `HH:MM:SS UTC` - **Detección**: Activación de alarma o fallo en tests de integración.
- `HH:MM:SS UTC` - **Diagnóstico**: Aislamiento del componente causante y reproducción del error.
- `HH:MM:SS UTC` - **Mitigación / Fix**: Commit correctivo en rama `fix/*` y validación de tests.
- `HH:MM:SS UTC` - **Resolución**: Fusión en `main` y verificación verde del Ingress.

### 3.4. Where (Dónde)

- **Localización técnica**: Módulos, controladores, endpoints o consultas SQL afectadas.
- **Entorno de ejecución**: Contenedores Docker, pods o servicios en red local `*.home.arpa`.

### 3.5. Why & How (Por Qué y Cómo)

- **Mecanismo de fallo**: Descripción técnica exacta de la condición de carrera, desbordamiento o excepción no capturada.
- **Propagación del blast radius**: Por qué el fallo no fue contenido por circuit breakers o bulkheads.

---

## 4. Análisis de Causa Raíz (5 Porqués / 5-Whys)

1. **¿Por qué falló el servicio?** ->
2. **¿Por qué ocurrió esa condición?** ->
3. **¿Por qué no se detectó en tests previos?** ->
4. **¿Por qué no existía un guardrail defensivo?** ->
5. **¿Por qué la arquitectura permitió la propagación?** -> *(Causa Raíz Fundamental)*

---

## 5. Acciones Preventivas y Correctivas

| Tipo | Acción Concreta | Responsable | Prioridad | Estado |
| :--- | :--- | :--- | :--- | :--- |
| **Mitigación** | Corrección aplicada en rama `fix/scripts/install-dir-creation` | `mantenedor` | P0 | Resuelto |
| **Prevención** | Test de regresión automatizado añadido | Equipo Dev | P1 | Planificado |
| **Monitoreo** | Ajuste de métricas SLI y alertas tempranas | Equipo SRE | P1 | Planificado |
