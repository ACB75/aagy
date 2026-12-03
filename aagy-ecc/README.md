# Anything Antigravity for Everything Claude Code (`aagy-ecc`)

> **Distribución hermana de Anything Antigravity (`aagy`) para Everything Claude Code**
> Parte del ecosistema maestro [`aagy`](../README.md).

---

## 1. Visión General

`aagy-ecc` es el plugin de Claude Code equivalente al plugin raíz `aagy` de
Google Antigravity. Claude Code solo carga archivos que viven dentro de la
carpeta del plugin, por eso `aagy-ecc/` lleva su propia copia de las skills,
subagentes, reglas y motores Python, generada desde la raíz por
[`sync_aagy_ecc.py`](../scripts/py/sync_aagy_ecc.py) y vigilada por
[`audit_plugin_parity.py`](../scripts/py/audit_plugin_parity.py).

| Capacidad | `aagy` (Antigravity) | `aagy-ecc` (Claude Code) |
| :--- | :--- | :--- |
| Skills | `skills/` (166) | `skills/` (perfil `generic`) + paquetes opcionales en `packs/` |
| Subagentes | `agents/` | `agents/` (perfil `generic`) + paquetes opcionales en `packs/` |
| Reglas Tier 1 | `rules/AGENTS.md` siempre cargado | índice de `rules/AGENTS.md` (espejo) inyectado por el hook `SessionStart`, con la ruta del texto completo |
| Safety gate y guardas | `PreToolUse` `run_command` (y escrituras y lecturas) → `scripts/py/hook_pretool.py --format agy` | `PreToolUse` → `scripts/py/hook_pretool.py --format claude` (espejo; un solo proceso: `hook_safety`, guarda de worktree y `local_private_guard`) |
| Linter Markdown | `PostToolUse` `write_file`/`edit_file` → `scripts/py/hook_post_write.py --format agy` | `PostToolUse` `Write\|Edit\|MultiEdit` → `scripts/py/hook_post_write.py --format claude` (espejo) |
| Self-improve | `Stop` → `self_improve.py --capture-stop` | `Stop` → `scripts/py/self_improve.py --capture-stop` (espejo) |
| Resto de hooks | Backlog, reciclado de worktrees, UI, estado vivo y telemetría local | Los mismos motores; tabla completa en [`hooks/README.md`](hooks/README.md) |
| Comandos slash | — | `commands/` (propios de Claude Code) |

---

## 2. Estructura

- **`.claude-plugin/`**: manifiesto [`plugin.json`](.claude-plugin/plugin.json) y marketplace local [`marketplace.json`](.claude-plugin/marketplace.json).
- **`packs/<perfil>/`**: paquetes opcionales generados (plugins `aagy-ecc-<perfil>`), uno por perfil de stack de `scripts/sh/aagy-sync.sh`, `shared` con lo que comparten dos o más stacks (cada skill y agente tiene una sola copia) y `extras` con lo que no está en ningún perfil. Sus `commands/` sí se editan aquí.
- **`skills/`, `agents/`, `rules/AGENTS.md`, `scripts/py/`**: espejos generados (el núcleo lleva el perfil `generic`). **No se editan aquí**; se editan en la raíz y se ejecuta `scripts/ps1/aagy.ps1 sync-aagy-ecc` (o `scripts/sh/aagy.sh sync-aagy-ecc`).
- **`hooks/hooks.json`** y **`scripts/hooks/`**: hooks propios de Claude Code (ver [`hooks/README.md`](hooks/README.md)).
- **`commands/`**: comandos slash (`/plan`, `/code-review`, `/tdd`, `/evolve`, `/promote`, `/aagy-ecc-doctor`, `/aagy-todo`, `/epic-*`, `/aagy-worktree`, `/aagy-local`...). `/aagy-todo` y `/epic-*` comparten el backlog con Antigravity; ver [`MANUAL_shared_backlog.md`](../doc/04-operations/runbooks/MANUAL_shared_backlog.md). `/aagy-worktree` gestiona el worktree fijo de Claude (`<repo>-aagy-ecc`); ver [`MANUAL_agent_worktrees.md`](../doc/04-operations/runbooks/MANUAL_agent_worktrees.md). `/aagy-local` gestiona el modelo local (Ollama) mediante el servidor MCP `aagy-local` (`.mcp.json`), la guarda `local_private_guard.py`, la telemetría `.json` en `.git/aagy-local/sessions/` y el *session sink* opcional; ver [`LOCAL_LLM_GOVERNANCE.md`](../doc/00-governance/LOCAL_LLM_GOVERNANCE.md) y [`MANUAL_local_model.md`](../doc/04-operations/runbooks/MANUAL_local_model.md).
- **`scripts/py/aagy_ecc_doctor.py`**: motor de `/aagy-ecc-doctor` (fuente propia, no espejo). Ver [`MANUAL_aagy_doctor.md`](../doc/04-operations/runbooks/MANUAL_aagy_doctor.md).
- **`project-template/`**: [`CLAUDE.md`](project-template/CLAUDE.md) y `.claude/rules/` opcionales para copiar en un proyecto.

---

## 3. Instalación

Requisitos: Claude Code CLI y Python 3 en el `PATH` (los hooks usan `python` o `python3`).

```powershell
# Windows 11 (PowerShell 7+): sincroniza el espejo e instala el plugin
pwsh -NoProfile -File ../install.ps1 -Target aagy-ecc

# Además, copiar la plantilla CLAUDE.md + .claude/ en un proyecto
pwsh -NoProfile -File ../install.ps1 -Target aagy-ecc -Destination C:\Ruta\A\Tu\Proyecto
```

```bash
# Linux / WSL / macOS
../install.sh aagy-ecc                       # sincroniza e instala
../install.sh aagy-ecc /ruta/a/tu/proyecto   # y copia la plantilla de proyecto
```

Instalación manual equivalente:

```bash
python scripts/py/sync_aagy_ecc.py           # desde la raíz del repositorio
claude plugin marketplace add ./aagy-ecc
claude plugin install aagy-ecc@aagy-ecc
```

### 3.1. Paquetes opcionales

Cada skill, subagente y comando añade su descripción al contexto de **todas** las sesiones, así que el núcleo solo trae el perfil `generic` y el resto se habilita por paquetes, igual que los perfiles de stack de Antigravity (ADR-0004):

| Paquete | Contenido |
| :--- | :--- |
| `aagy-ecc-go`, `aagy-ecc-python`, `aagy-ecc-java-spring`, `aagy-ecc-angular`, `aagy-ecc-network-infra` | Skills, subagentes y comandos del perfil de stack |
| `aagy-ecc-shared` | Lo común a varios stacks (Docker, Kubernetes, PostgreSQL, SRE, benchmarks); se instala junto al del stack |
| `aagy-ecc-extras` | Todo lo que no está en ningún perfil (orquestación `orch-*`, PRP, ML, ops...) |

```bash
claude plugin install aagy-ecc-go@aagy-ecc --scope user
claude plugin install aagy-ecc-shared@aagy-ecc --scope user
```

Un repositorio consumidor puede declarar los que necesita en su `.claude/settings.json` (`enabledPlugins`), sin que el plugin sepa nada de él.

Instalar `aagy-ecc` no afecta al plugin `aagy` de Antigravity: cada uno vive en su propio harness.

---

## 4. Verificación

```powershell
pwsh -NoProfile -File ../scripts/ps1/aagy.ps1 sync-aagy-ecc --check   # espejo sin deriva
pwsh -NoProfile -File ../scripts/ps1/aagy.ps1 audit-plugin-parity    # paridad aagy <-> aagy-ecc
claude plugin validate ./aagy-ecc                                # manifiesto, skills y hooks
pwsh -NoProfile -File ../scripts/ps1/aagy.ps1 aagy-ecc-doctor         # diagnóstico de la instalación (DOC-01..17)
```
