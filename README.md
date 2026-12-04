# Anything Everything Can Believe (`aecb`)

> **Arnés multi-harness: una raíz genérica y una implementación por harness (`aecb-agy`, `aecb-claude`), con paridad entre hermanos**  
> Repositorio Canónico: [`ACB75/aecb`](https://github.com/ACB75/aecb) | Versión: `6.0.0`

---

## 1. Visión y Arquitectura

**Anything Everything Can Believe (`aecb`)** es el arnés de ingeniería de software, gobernanza autónoma y optimización de presupuesto de contexto para agentes de código. La **raíz** del repositorio es **genérica** (reglas, skills, agentes, motores Python, plantillas y documentación) y **no se instala**. Cada harness tiene su **implementación** en `aecb-<harness>/`, con paridad con sus hermanos:

| Harness | Carpeta | Plugin | Destino |
| :--- | :--- | :--- | :--- |
| Google Antigravity & Gemini | [`aecb-agy/`](aecb-agy/) | `aecb-agy` | `~/.gemini/config/plugins/aecb-agy` |
| Anthropic Claude Code | [`aecb-claude/`](aecb-claude/README.md) | `aecb-claude@aecb` | marketplace local `aecb` |

Los harnesses se declaran en [`harnesses.json`](harnesses.json) (carpeta, manifiesto, hooks y qué implementa cada capacidad común). Añadir uno nuevo (`aecb-chatgpt`, `aecb-grok`…) es añadir una entrada y su carpeta, sin tocar el núcleo; [`audit_plugin_parity.py`](scripts/py/audit_plugin_parity.py) exige que todos implementen las mismas capacidades o declaren la asimetría.

```mermaid
flowchart TD
    subgraph Core["Raíz genérica (no instalable)"]
        Root["rules/AGENTS.md, skills/, agents/, templates/"]
        Scripts["scripts/{py,ps1,sh}/ (motores, sync_harness.py, paridad)"]
        Registry["harnesses.json (registro de harnesses)"]
        Docs["doc/ v2 + .governance/"]
    end

    subgraph Impl["Implementaciones aecb-&lt;harness&gt;"]
        Agy["aecb-agy/<br/>(plugin.json, hooks.json, skills del adaptador)"]
        Claude["aecb-claude/<br/>(.claude-plugin, hooks, commands + espejo generado)"]
    end

    subgraph Targets["Entornos de Despliegue"]
        AGY["Google Antigravity & Gemini<br/>(~/.gemini/config/plugins/aecb-agy)"]
        CC["Anthropic Claude Code CLI"]
        Projects["Repos consumidores<br/>(.agents/ + Lifecycle 4 Fases)"]
    end

    Registry --> Agy
    Registry --> Claude
    Root --> Agy
    Root --> Claude
    Scripts --> Claude
    Agy --> AGY
    Claude --> CC
    Docs --> Projects
```

---

## 2. Raíz genérica e implementaciones

| Pieza | Qué contiene | Cómo llega al harness |
| :--- | :--- | :--- |
| **Raíz** | [`rules/AGENTS.md`](rules/AGENTS.md), perfil `generic` (15 skills y 12 subagentes) y, en Tier 2, todo el catálogo de skills y subagentes por perfil de stack; motores Python en `scripts/py/`. | No se instala por sí sola. |
| **[`aecb-agy`](aecb-agy/)** | Adaptador de Antigravity: [`plugin.json`](aecb-agy/plugin.json), [`hooks.json`](aecb-agy/hooks.json) (`SessionStart`, `PreToolUse`, `PostToolUse`, `Stop`) y sus skills propias (`aecb-doctor`, `aecb-ui`). | `aecb-sync` compone adaptador + raíz en la carpeta de Antigravity. |
| **[`aecb-claude`](aecb-claude/README.md)** | Adaptador de Claude Code (`.claude-plugin/`, `hooks/`, `commands/`, [`project-template/`](aecb-claude/project-template/CLAUDE.md)) y el espejo generado de skills, agentes, reglas y motores ([`sync_harness.py`](scripts/py/sync_harness.py)). | Marketplace local `aecb`; paquetes opcionales `aecb-claude-<perfil>`. |
| **[`aecb-llm`](aecb-llm/)** | Addon opcional de conector LLM y proxy MCP: servidor único [`aecb_llm_mcp.py`](aecb-llm/scripts/py/aecb_llm_mcp.py), conector HTTP remoto y telemetría. | Se instala aparte (`install.sh aecb-llm` / `install.ps1 -Target aecb-llm`); los harness funcionan sin él. |

Descripciones ≤ 200 caracteres; topes comprobados en CI ([`MANUAL_scripts_and_token_optimization.md`](doc/04-operations/runbooks/MANUAL_scripts_and_token_optimization.md)).

---

## 3. Conector LLM Opcional (`aecb-llm`): Funcionamiento y Uso

`aecb-llm` ([`MANUAL_aecb_llm.md`](doc/04-operations/runbooks/MANUAL_aecb_llm.md), [`ADR-0008`](doc/02-adr/ADR_aecb_0008_aecb_llm_connector.md)) desacopla las tareas ligeras (`classify`, `summarize`, `extract`, `translate`, `complete`, `code_*`) hacia cualquier endpoint compatible con OpenAI (`/v1`: Ollama, llama.cpp, vLLM, LM Studio o gateway). Si no está instalado o el endpoint no responde, los harness operan normalmente sin él (`effective: "off"` en modo `auto`).

### Arquitectura y Flujo de Datos

```mermaid
flowchart TD
    subgraph Config["Configuración en 3 capas (sin secretos en ficheros)"]
        EnvVar["1. Variables AECB_LLM_*"]
        ProjCfg["2. .governance/aecb.json (solo modo, tareas, private_globs)"]
        EnvLayer["3. AECB_ENV_DIR/aecb/env.json (url, token_env, server, mcp_proxy)"]
    end

    subgraph Harness["Antigravity / Claude Code"]
        Agent["Agente principal"]
        Guard["PreToolUse: aecb_llm_private_guard.py"]
    end

    subgraph Plugin["Addon aecb-llm (servidor MCP único)"]
        MCP["aecb_llm_mcp.py (stdio local) / aecb_llm_server_http.py (HTTP remoto)"]
        Core["aecb_llm.py: llm_status + llm_run (budget + untrusted: true)"]
        Proxy["Proxy MCP opcional (apagado por defecto: BM25 + RBAC)"]
        Tel["aecb_llm_telemetry.py (redacción private_globs)"]
    end

    subgraph Targets["Destinos Externos"]
        V1["Endpoint /v1 (Ollama / Gateway)"]
        DownstreamMCP["MCPs externos (mcp-registry.json)"]
        Sessions[".git/aecb-llm/sessions/*.json + Sink HTTP fail-open"]
    end

    EnvVar --> Core
    ProjCfg --> Core
    EnvLayer --> Core
    Agent -->|"tools/call"| MCP
    Guard -->|"private_globs: ask / block"| Agent
    MCP --> Core
    MCP -->|"si hay registry"| Proxy
    Core -->|"GET /models, POST /chat/completions"| V1
    Proxy -->|"list_servers, search_tools, describe_tool, call_tool"| DownstreamMCP
    Core --> Tel
    Tel --> Sessions
```

### Secuencia de Uso en Sesión

```mermaid
sequenceDiagram
    participant Agente as "Agente (AGY / Claude)"
    participant Guard as "PreToolUse Guard"
    participant MCP as "aecb-llm (MCP)"
    participant V1 as "Endpoint /v1"

    Agente->>MCP: "llm_status(root)"
    MCP->>V1: "GET /models (timeout 0.8s)"
    alt "Endpoint responde y existe llm.tool"
        V1-->>MCP: "200 OK (lista de modelos)"
        MCP-->>Agente: "effective: tool, private_allowed: local|remote"
    else "Sin endpoint o mode=off"
        MCP-->>Agente: "effective: off (degradación limpia)"
    end

    Note over Agente,Guard: "Lectura de fichero sensible (private_globs)"
    Agente->>Guard: "read_file / Read(secrets/app.env)"
    Guard-->>Agente: "ask/block -> propone llm_run(paths=[...]) si private_allowed"

    Agente->>MCP: "llm_run(task='summarize', paths/text)"
    MCP->>V1: "POST /chat/completions (response_format, max_output_chars)"
    V1-->>MCP: "Respuesta + usage"
    MCP-->>Agente: "{result, untrusted: true, analytics}"
```

### Comandos Rápidos de `aecb-llm`

```bash
# Instalar addon y registrar MCP en Antigravity (+ Claude Code si está disponible)
./install.sh aecb-llm                  # Linux/macOS (Windows: .\install.ps1 -Target aecb-llm)

# Configurar endpoint /v1 y modelos de rol en <AECB_ENV_DIR>/aecb/env.json
python3 ~/.gemini/config/plugins/aecb-llm/scripts/py/aecb_llm.py setup --url http://localhost:11434/v1 --tool <modelo>

# Comprobar estado, diagnóstico DOC-16 y ejecutar una tarea o benchmark
python3 ~/.gemini/config/plugins/aecb-llm/scripts/py/aecb_llm.py status
python3 ~/.gemini/config/plugins/aecb-llm/scripts/py/aecb_llm.py doctor
python3 ~/.gemini/config/plugins/aecb-llm/scripts/py/aecb_llm.py run summarize --path README.md
python3 ~/.gemini/config/plugins/aecb-llm/scripts/py/aecb_llm.py bench
```

---

## 4. Instalación y Sincronización (`install.ps1` / `install.sh`)

### Windows 11 (PowerShell 7+)

```powershell
# 1. Instalar / actualizar el plugin global aecb en Google Antigravity (Tier 1 recomendado)
pwsh -NoProfile -File install.ps1 -Target agy -Profile minimal

# 2. Instalar el catálogo completo de skills en Antigravity
pwsh -NoProfile -File install.ps1 -Target agy -Profile full

# 3. Sincronizar e instalar la distribución hermana aecb-claude como plugin de Claude Code
#    (-Destination opcional: copia además la plantilla CLAUDE.md + .claude/ al proyecto)
pwsh -NoProfile -File install.ps1 -Target aecb-claude -Destination C:\Ruta\A\MiProyecto

# 4. Instalar en un repo consumidor los perfiles de stack que declara en .governance/aecb-profiles.json
#    (network-infra, java-spring, angular, go, python; ADR-0004)
pwsh -NoProfile -File scripts/ps1/aecb-sync.ps1 -Repo C:\Ruta\A\MiRepo
#    Sin declaración: -Auto instala los perfiles que detecta por sus ficheros (stack_detect.py)
pwsh -NoProfile -File scripts/ps1/aecb-sync.ps1 -Repo C:\Ruta\A\MiRepo -Auto
```

### Linux / WSL / macOS (POSIX LF `\n`)

```bash
# 1. Instalar plugin global aecb (Tier 1)
./install.sh agy

# 2. Sincronizar e instalar aecb-claude (Claude Code); el destino opcional recibe la plantilla de proyecto
./install.sh aecb-claude /ruta/a/mi-proyecto

# 3. Instalar en un repo consumidor sus perfiles de stack (ADR-0004)
bash scripts/sh/aecb-sync.sh --repo /ruta/a/mi-repo
bash scripts/sh/aecb-sync.sh --repo /ruta/a/mi-repo --auto   # sin declaración: perfiles detectados
```

---

## 4. Estructura Consolidada de Scripts (`scripts/{py,ps1,sh}/tests/`)

Toda la automatización del ecosistema reside en tres motores multi-runtime con suites `pytest` dedicadas (`602` tests en `scripts/py/tests/`) y **paridad manual 1-a-1** (cualquier flujo es ejecutable desde terminal sin depender del plugin):

- **[`scripts/py/`](scripts/py/)**: Motores Python 3 stdlib pura (`docs_map.py`, `new_lifecycle_task.py`, `self_improve.py`, `instinct_manager.py`, `workspace_audit.py`, `sonar_audit.py`, `security_audit.py`, `audit_plugin_parity.py`, `map_docs.py`, `archive_todo.py`, `sync_ideas_todo.py`, `format_commit.py`, `validate_branch.py`, `generate_postmortem.py`, `aecb_config.py`, `aecb_private.py`, `aecb_llm_locate.py`, `aecb_llm_private_guard.py`) y pruebas en `scripts/py/tests/`. El conector LLM vive en el addon opcional [`aecb-llm/`](aecb-llm/) y pruebas en `scripts/py/tests/`.
- **[`scripts/ps1/`](scripts/ps1/)**: Wrappers nativos para Windows PowerShell 7 (`aecb complete-task-pr`, `aecb new-lifecycle-task`, `aecb workspace-audit`, `aecb self-improve`, `aecb-sync.ps1`, `lint-markdown.ps1`, `aecb map-docs`, etc.) y pruebas en `scripts/ps1/tests/`.
- **[`scripts/sh/`](scripts/sh/)**: Wrappers POSIX con finales de línea `LF (\n)` estrictos para Linux/WSL y pruebas en `scripts/sh/tests/`.

### Comandos Frecuentes de Verificación y Ciclo de Vida

```powershell
# Ejecutar suite completa de tests multi-runtime (Python, PowerShell y Shell)
python -m pytest scripts/py/tests scripts/ps1/tests scripts/sh/tests -q

# Auditoría integral de higiene, presupuesto de tokens, SonarQube Rating A y AgentShield
pwsh -NoProfile -File scripts/ps1/aecb.ps1 workspace-audit --clean

# Auditoría de paridad multi-harness (aecb-agy <-> aecb-claude)
pwsh -NoProfile -File scripts/ps1/aecb.ps1 audit-plugin-parity

# Diagnóstico de la instalación (mismos checks DOC-01..19 en todos los harnesses; --harness agy|claude|all; -Fix con confirmación)
pwsh -NoProfile -File scripts/ps1/aecb.ps1 aecb-doctor --harness agy     # Antigravity / Gemini
pwsh -NoProfile -File scripts/ps1/aecb.ps1 aecb-doctor --harness claude  # Claude Code (o /aecb-doctor en la sesión)
pwsh -NoProfile -File scripts/ps1/aecb.ps1 aecb-doctor --harness all     # todos los harnesses

# Validación de enlaces relativos y contrato .governance/docs-map.json
pwsh -NoProfile -File scripts/ps1/aecb.ps1 map-docs

# Linter de Markdown (DavidAnson markdownlint)
pwsh -NoProfile -File scripts/ps1/lint-markdown.ps1 -CheckOnly

# Motor unificado de autodescubrimiento, instintos a doble nivel y automejora con budget gate
pwsh -NoProfile -File scripts/ps1/aecb.ps1 self-improve --discover --scope all
```

---

## 6. Arquitectura Documental `/doc` v2 y Gobernanza

La documentación sigue el estándar **`/doc` v2** gobernado por [`.governance/docs-map.json`](.governance/docs-map.json) (con *fallback* retrocompatible automático para proyectos con la estructura clásica v1):

- 📑 **[`doc/INDEX.md`](doc/INDEX.md)**: Índice maestro navegable de toda la documentación.
- 🧭 **[`doc/CONTEXT.md`](doc/CONTEXT.md)**: Vocabulario canónico y fronteras del ecosistema `aecb` / `aecb-claude`.
- 🚦 **[`doc/STATUS.md`](doc/STATUS.md)**: Estado operativo actual, métricas de presupuesto de tokens y SonarQube Quality Gate `A`.
- 📜 **[`doc/LOG.md`](doc/LOG.md)**: Registro histórico *append-only* de hitos y decisiones arquitectónicas.
- 📏 **[`doc/00-governance/DOC_STANDARDS.md`](doc/00-governance/DOC_STANDARDS.md)**: Norma `/doc` v2, convención `<folder>/dgrms/` (`.mmd`, `.puml`, `.bpmn`) y reglas `markdownlint`.
- 🦙 **[`doc/00-governance/LLM_GOVERNANCE.md`](doc/00-governance/LLM_GOVERNANCE.md)**: Gobernanza del conector LLM (endpoint compatible con OpenAI, addon opcional [`aecb-llm`](aecb-llm/) con MCP `aecb-llm`, privacidad `private_globs`, sesiones `.json` y *session sink* HTTP fail-open).
- 🛠️ **[`doc/00-governance/MANUAL_WORKFLOW.md`](doc/00-governance/MANUAL_WORKFLOW.md)**: Guía de paridad manual 1-a-1 CLI $\leftrightarrow$ Plugin y puntos de entrada flexibles (`IDEAS` $\rightarrow$ `REQ` $\rightarrow$ `PLAN` $\rightarrow$ `TODO`).
- 🏗️ **[`doc/01-architecture/`](doc/01-architecture/GUIA_ARQUITECTURA_HARNESS_Y_ENTORNO_AGY.md)**: Arquitectura del harness Antigravity y manual de paridad [`MANUAL_aecb_claude_parity_and_migration.md`](doc/01-architecture/MANUAL_aecb_claude_parity_and_migration.md).
- 🏛️ **[`doc/02-adr/README.md`](doc/02-adr/README.md)**: Índice de Architecture Decision Records (`ADR-0001`..`ADR-0008`).
- 🔄 **[`doc/03-domain-and-flows/`](doc/03-domain-and-flows/)**: Flujos de dominio y diagramas PlantUML / BPMN2.
- ⚙️ **[`doc/04-operations/`](doc/04-operations/runbooks/MANUAL_unified_self_improvement.md)**: Runbooks operativos (incluyendo [`MANUAL_aecb_llm.md`](doc/04-operations/runbooks/MANUAL_aecb_llm.md)) y guías de configuración.
- 🩺 **[`doc/05-post-mortems/`](doc/05-post-mortems/PM_fix_aecb_sync_repo_default_install_20261203_215415.md)**: Autopsias SRE 5-Whys (*blameless*).
- 📋 **[`doc/06-backlog/TODO.md`](doc/06-backlog/TODO.md)**: Backlog activo, [`IDEAS.md`](doc/06-backlog/IDEAS.md), planes `REQ_*.md` y archivo histórico `doc/06-backlog/done/`.
