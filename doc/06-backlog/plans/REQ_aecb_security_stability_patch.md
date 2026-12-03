# Fase 1: Toma de Requisitos — Parcheo de seguridad y estabilidad (`aecb` / `aecb-claude`)

> **Referencia de Gobernanza**: Fase 1 del Workflow de Ingeniería AECB
> **ID de Tarea**: `fix/aecb/security-stability-patch` (issues #141, #142, #143; ajustes a #139 y #122)
> **Fecha**: `2026-12-02` | **Autor/Rol**: `Claude (toma de requisitos) / mantenedor (aprobación)`
> **Estado**: `APROBADO` (2026-12-02: P-01..P-08 según recomendación; P-09 comprobada)
> **Ubicación en el repo**: `doc/06-backlog/plans/REQ_aecb_security_stability_patch.md`
> **Origen**: revisión de las issues abiertas del 2026-12-02 (un comentario por issue en GitHub).

---

## 0. Estado actual (hallazgos en `main` @ `73b42c2`)

| ID | Hallazgo | Dónde | Issue | Gravedad |
| :--- | :--- | :--- | :---: | :---: |
| H-01 | Un repo no confiable configura `local_model.session_sink.{url,token_env}` y `log_redact_private=false`. El hook `Stop` (`--flush`) envía la sesión con `Authorization: Bearer <cualquier variable de entorno>`. Reproducido. | `local_model_telemetry.py:133-145, 263-282` | nueva (→ #141) | Crítica |
| H-02 | `local_model.url` sale de la capa de proyecto, que gana a `env.json`. Reproducido. | `local_model.py:233`, `aecb_config.py` | #141 | Alta |
| H-03 | `root` arbitrario en `local_run`: lee fuera del workspace y elige qué `.governance/aecb.json` (y qué `private_globs`) se aplica. | `local_model_mcp.py:102-111` | #141 | Alta |
| H-04 | La guarda de worktrees exime el comando entero si aparece `agent_worktree.py`. Trata `git config`, `git remote`, `git reflog` y `find` como lectura, y no mira `git -c core.fsmonitor=…`. | `agent_worktree_guard.py:29-43, 197` | #141 | Alta |
| H-05 | `hook_safety.py` solo tiene 5 regex. Pasan `rm -fr /`, `rm -r -f /`, `rm -rf ~`, `rm -rf $HOME`, `Remove-Item -Recurse -Force C:\`, `DROP TABLE` e `iptables -F`. Si falla el parseo, deja pasar todo. | `hook_safety.py:35-41, 101` | #141 | Media |
| H-06 | `local_private_guard.py` no cubre shell ni `Grep`/`Glob`/`grep_search`, que devuelven contenido. | `local_private_guard.py:34` | #141 | Media |
| H-07 | `op_done()` marca `[x]` en `TODO.md` fuera del lock, con `line_no` obsoleto y sin escritura atómica. `archive_todo` también corre fuera del lock. | `backlog.py:806-830` | #142 | Media |
| H-08 | La telemetría hace lectura-modificación-escritura sin lock entre procesos (servidor MCP y hook `Stop`) y reescribe la sesión del día entera en cada llamada (coste cuadrático). | `local_model_telemetry.py:285-306` | #142 | Media |
| H-09 | `observations.jsonl` crece sin límite y `discovered_candidates.json` no se escribe de forma atómica. | `self_improve.py:203, 362` | #142 | Baja |
| H-10 | Fugas DOC-17 que quedan: UUIDs de sesión en `doc/STATUS.md:86-93`, el nombre del usuario en ADR 0006 y en 4 planes, y la propia lista `consumer_refs` versionada. `.aecb-install.json` **ya está resuelto**. | varios | #142 | Media |
| H-11 | Manifiestos: `package.json` en 4.0.0, `"main": "CLAUDE.md"` inexistente, README que cita scripts que no existen y `CLAUDE.md` que cita la sección 1.3 de `rules/AGENTS.md`, que no existe. | varios | #143 | Baja |
| H-12 | `audit-docs.py --scope full`: 9 fallos (7 enlaces rotos, ADR 0006 sin indexar y un falso positivo con el nombre de rama de `AGENTS.md`). El fallo con la clave `projects` **no se reproduce**. | `audit-docs.py` | #143 | Baja |
| H-13 | Un hook que apunta a un script inexistente bloquea todas las sesiones (caché 4.4.0). Nada comprueba que los scripts referenciados existan. | `hooks.json`, `aecb-claude/hooks/hooks.json` | #122/#143 | Alta (estabilidad) |
| H-14 | Coste por llamada de cada hook Python: ~47-73 ms en Linux. Un `Bash` ya lanza 2 procesos (~120 ms), y con #141 y #139 serían hasta 4 (2-4 veces más en Windows). | medición 2026-12-02 | #139 | Media (rendimiento) |

**Causa raíz común de H-01, H-02, H-03 y del riesgo de `aecb-security.json` en #139**: la capa de proyecto (repo consumidor, potencialmente no confiable) puede **relajar** controles y redirigir datos.

---

## 1. Contexto, Necesidad y Objetivos

- **Problema**: abrir un repo no confiable con el plugin instalado permite exfiltrar tokens y contenido privado, y los guardrails tienen huecos triviales. Además hay carreras en el estado persistente y deuda documental que hace fallar las auditorías.
- **Objetivo**: cerrar los vectores de exfiltración con una regla única de confianza entre capas, endurecer los guardas sin perder estabilidad, hacer atómico y acotado el estado persistente y dejar en verde las auditorías deterministas.
- **Alcance (`In-Scope`)**: H-01..H-13 y la decisión de arquitectura sobre H-14 (P-03).
- **Fuera de alcance**: la funcionalidad nueva de #139 (cadena de suministro, matriz de verificación, SAST), que solo se ajusta en su REQ/PLAN; la validación manual en Windows (#122), que se hace después; las operaciones locales de una máquina concreta (podar worktrees, instalar hooks git, `bench`), que pasan a un runbook.

---

## 2. Opciones evaluadas (regla de confianza entre capas)

| Opción | Cómo funciona | A favor | En contra |
| :--- | :--- | :--- | :--- |
| **A. Lista `ENV_ONLY_KEYS` (recomendada, combinada con B)** | `aecb_config` ignora en la capa de proyecto las claves sensibles (`local_model.url`, `local_model.session_sink.*`, `local_model.log_redact_private`, el modo de seguridad) y avisa en el doctor si aparecen. | Una sola pieza resuelve todo. Es fácil de testear. | Cambia el comportamiento de quien hoy configure esas claves en el repo (migración, P-10). |
| **B. Fusión "solo endurecer"** | Para las políticas: `private_globs` = proyecto ∪ entorno; `private_policy` y modos de seguridad = el más estricto. | El repo puede añadir protección pero no quitarla. | Requiere definir un orden de severidad por clave. |
| **C. Validar clave a clave** | Cada script valida su URL o su política. | Cambio local. | Duplica lógica y se olvida en la siguiente clave (ya pasó con `session_sink`). |

---

## 3. Requisitos Funcionales (RF)

- **RF-01** `aecb_config` define `ENV_ONLY_KEYS` y la fusión "solo endurecer" (opciones A+B). `config check` y DOC-17 avisan si el repo declara una clave reservada al entorno.
- **RF-02** `local_model.url` y `session_sink.url`: solo esquema `http`/`https`, sin credenciales en la URL, sin restringir el host (la LAN es legítima).
- **RF-03** `session_sink.token_env` solo acepta nombres con el prefijo acordado (P-09) y nunca desde la capa de proyecto.
- **RF-04** `_effective_root()` acepta `root` solo si está dentro de `_client_roots` (o de `self.root` si no hay roots negociados). Si no, devuelve error estructurado.
- **RF-05** Guarda de worktrees: la exención del script gestor solo vale cuando es el ejecutable del segmento (y nunca hay otros segmentos). Se deniega `git -c` salvo con lista blanca. Se quitan `config` (salvo `--get`/`--list`), `remote` (salvo listado) y `reflog` (salvo `show`/listado) de solo lectura. Se bloquean `find -delete/-exec/-fprint` y `sort -o`.
- **RF-06** `hook_safety.py`: patrones para variantes de flags (`-fr`, `-r -f`, `--no-preserve-root`), `~`/`$HOME`/raíces de unidad, `Remove-Item -Recurse -Force` sobre raíces, `Format-Volume`, `DROP TABLE`/`TRUNCATE` y flush de firewall. Si falla el JSON, aplica los patrones al stdin crudo (P-02).
- **RF-07** `local_private_guard.py` cubre `Grep`/`Glob` (Claude), `grep_search` (agy) y comandos de shell con rutas que casen con `private_globs`.
- **RF-08** Módulo común `file_lock.py` (extraído de `backlog.state_lock`, sin duplicar) más escritura atómica con `NamedTemporaryFile` + `os.replace`. Lo usan backlog, telemetría y self_improve.
- **RF-09** `op_done()`: el estado y el `[x]` de `TODO.md` se escriben bajo el mismo lock, relocalizando la línea por ID de tarea, no por `line_no`.
- **RF-10** Cotas: `prompts` por sesión de telemetría, tamaño o número de líneas de `observations.jsonl` (con rotación bajo lock).
- **RF-11** `consumer_refs`: patrones genéricos versionados en el plugin (rutas de usuario, UUIDs en `doc/`, dominios privados) más nombres concretos solo en `env.json` (P-04).
- **RF-12** Saneado DOC-17: UUIDs de `STATUS.md` y nombre del usuario en ADR y planes sustituidos por el rol genérico acordado (P-05).
- **RF-13** Manifiestos, README, `CLAUDE.md`, índice de ADR y enlaces rotos corregidos. Se corrige también el falso positivo de `audit-docs.py` con los nombres de rama y se ignora `.claude/worktrees/`.
- **RF-14** `audit_plugin_parity.py` comprueba que cada script referenciado en `hooks.json`, `aecb-claude/hooks/hooks.json` y los README existe (evita que se repita H-13).
- **RF-15** Invocación de Python en los hooks de agy según P-07. Timeouts: se unifican hacia arriba solo donde haga falta, y los `PreToolUse` siguen en 5 s.

## 4. Requisitos No Funcionales (RNF)

- **RNF-01** Solo stdlib y coste de $0, sin dependencias nuevas.
- **RNF-02** Paridad 1:1 vía `sync_harness.py`, verificada por `audit_plugin_parity.py`.
- **RNF-03** Estabilidad: ningún cambio puede hacer que un fallo interno de un hook bloquee todas las herramientas.
- **RNF-04** Latencia total de `PreToolUse` en `Bash` ≤ 200 ms en Windows (P-03).
- **RNF-05** Agnóstico: ningún nombre de usuario, proyecto, host ni ruta en código, tests ni docs.

## 5. Criterios de Aceptación (CA)

- **CA-01** Test con un repo hostil (`.governance/aecb.json` con `url`, `session_sink` y `log_redact_private`): ninguna clave se aplica y el doctor avisa.
- **CA-02** `local_run` con `root` fuera de los roots devuelve error, y con un `root` válido sigue funcionando.
- **CA-03** Corpus explícito de tests positivos y negativos para `hook_safety` y la guarda de worktrees, incluidos los falsos positivos que **no** deben bloquearse (`rm -rf ./build`, `pytest -k`, `git config --get`).
- **CA-04** Test de concurrencia (varios procesos) sobre backlog y telemetría sin pérdida ni corrupción.
- **CA-05** `consumer_refs.py` detecta los patrones genéricos sin `AECB_ENV_DIR`.
- **CA-06** `audit-docs.py --scope full` con 0 fallos. `audit_plugin_parity.py` en verde, con el check de scripts referenciados. `pytest` en verde.
- **CA-07** `aecb_doctor.py` sin FAIL **en la máquina de desarrollo con el plugin instalado** (los checks de entorno no cuentan en CI).

## 6. Entrega propuesta (P-06)

1. PR `fix/aecb/config-trust-layers`: RF-01..RF-04 (H-01..H-03).
2. PR `fix/aecb/hook-guardrails`: RF-05..RF-07 y RF-14 (H-04..H-06, H-13).
3. PR `fix/aecb/state-locking`: RF-08..RF-10 (H-07..H-09).
4. PR `docs/aecb/doc17-and-manifests`: RF-11..RF-13 y RF-15 (H-10..H-12).
5. Actualizar el REQ/PLAN de #139 (SAST delegado, solo endurecer, división en 3 PRs, `-k` solo en curl) y los pasos de #122 (shell de la CA-02, alias de la Store).

## 7. Riesgos

- **R-01** Quien hoy tenga `url` o `session_sink` en `.governance/aecb.json` deja de enviar telemetría o de llegar a Ollama sin avisar. Mitigación: aviso en el doctor y nota de migración.
- **R-02** Falsos positivos de los nuevos patrones bloquean trabajo legítimo. Mitigación: corpus negativo y modo `ask` donde haya duda.
- **R-03** Locks huérfanos (`_break_stale_lock` a los 60 s sin comprobar PID). Mitigación: secciones críticas cortas y comprobación de PID vivo.
- **R-04** Cambiar la invocación de Python en agy rompe Windows. Mitigación: P-07 y validación en #122.

---

## 9. Preguntas (todas resueltas: P-01..P-08 según la recomendación)

| ID | Pregunta | Recomendación |
| :--- | :--- | :--- |
| P-01 | ¿Regla de confianza entre capas? | A+B: `ENV_ONLY_KEYS` y "solo endurecer". |
| P-02 | Si `hook_safety` no puede parsear la entrada, ¿bloquear todo o aplicar patrones al texto crudo? | Patrones sobre el texto crudo y fail-open solo ante errores de infraestructura, con aviso. |
| P-03 | ¿Despachador único de `PreToolUse` (un proceso para todos los guardas) ahora o con #139? | Ahora, dentro del PR 2: resuelve H-13 y H-14 a la vez. |
| P-04 | `consumer_refs`: ¿patrones genéricos en el repo + nombres en `env.json`? | Sí. |
| P-05 | ¿Qué rol genérico sustituye al nombre del usuario en ADR y planes? | "mantenedor". |
| P-06 | ¿4 PRs por bloque (§6) o uno por issue? | 4 PRs por bloque. |
| P-07 | Hooks de agy en Windows: ¿mantener `python` y declarar la asimetría, o lanzador común? | Mantener `python` y declarar la asimetría hasta validarlo en #122. |
| P-08 | Operaciones locales (podar worktrees, hooks git, `bench`): ¿a un runbook fuera del PR? | Sí. |
| P-09 | ¿Usas hoy `session_sink` o `url` en algún `.governance/aecb.json`? ¿Exigimos el prefijo `AECB_` en `token_env`? | **Resuelta (2026-12-02)**: ningún `.governance/aecb.json` de los repos comprobados (este repo y los consumidores de la máquina) declara `session_sink` ni `url`; `url` ya vive en `env.json`. No hay nada que migrar (R-01 sin impacto local). Se exige el prefijo `AECB_` en `token_env`. `consumer_refs` se ha copiado a `env.json` (P-04); se quitará de `.governance/aecb.json` en el PR 4. |
