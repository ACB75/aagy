# Fase 1: Toma de requisitos e impacto

> **ID de Tarea**: `feat/aecb/generic-llm-connector`
> **Fecha**: `2026-12-03` | **Autor/Rol**: `Claude Code / revisor`
> **Estado**: `BORRADOR`
> **Ubicación en el repo**: `doc/06-backlog/plans/REQ_aecb_generic_llm_connector.md`

---

## 0. Estado actual

Leído en `main` @ `8308db1`. Diagramas del estado actual:
[dependencias](../../01-architecture/dgrms/DGRM_aecb_llm_connector_dependencies.mmd),
[flujo de `local_run`](../../01-architecture/dgrms/DGRM_aecb_llm_connector_local_run_sequence.mmd),
[modos](../../01-architecture/dgrms/DGRM_aecb_llm_connector_modes.mmd) y
[capas de configuración](../../01-architecture/dgrms/DGRM_aecb_llm_connector_config_layers.mmd).

| Pieza | Dónde | Hoy | Problema |
| :--- | :--- | :--- | :--- |
| Servidor MCP `aecb-local` | [`local_model_mcp.py`](../../../scripts/py/local_model_mcp.py) | 2 herramientas (`local_status`, `local_run`); catálogo de tareas como datos; relee la config en cada llamada | Sin anotaciones MCP (`readOnlyHint`); el cliente pide permiso como si pudiera modificar algo |
| Núcleo y llamada al modelo | [`local_model.py`](../../../scripts/py/local_model.py) | Solo API nativa de Ollama (`/api/tags`, `/api/chat`, `/api/pull`) contra una única `local_model.url` | No habla con llama.cpp, vLLM, LM Studio ni gateways (API compatible con OpenAI); sin varios nodos ni respaldo; 930 líneas (por encima del umbral de 800 de SonarQube A) |
| Autenticación hacia el modelo | `local_model._http_json` | Solo cabecera `Content-Type` | Un endpoint protegido rechaza la llamada |
| Salida de `local_run` | `local_model.run_task` | Recorta la entrada (`max_chars`) | La respuesta no tiene límite de tamaño ni se marca como dato no confiable |
| Telemetría | [`local_model_telemetry.py`](../../../scripts/py/local_model_telemetry.py) | `usage.jsonl` sin contenido, `sessions/<id>.json` redactado, *session sink* con `token_env` | No registra qué endpoint atendió la llamada; `urlopen` sigue redirecciones con la cabecera `Authorization` |
| Configuración | [`aecb_config.py`](../../../scripts/py/aecb_config.py) | 3 capas; `local_model.url`, `session_sink` y `log_redact_private` en `ENV_ONLY_KEYS` | Sin esquema para varios endpoints |
| Modo solo local | [`local_model_only.py`](../../../scripts/py/local_model_only.py) | Claude Code vía `ANTHROPIC_BASE_URL` = Ollama; Antigravity vía SDK contra `<url>/v1` | Ligado a la única `url` de Ollama |
| Diagnóstico | [`local_model_ops.py`](../../../scripts/py/local_model_ops.py), DOC-16 y DOC-17 | Comprueba Ollama, modelos, registro MCP y sink | No conoce endpoints múltiples |

## 1. Contexto y objetivos

- **Problema**: el conector LLM del harness (`aecb-local`) solo sirve para una máquina con Ollama. No vale para varios nodos del home-lab ni para un gateway corporativo, porque solo habla la API nativa de Ollama, contra una URL y sin autenticación.
- **Objetivo**: un conector genérico que funcione igual en una máquina, en el home-lab y en una empresa, cambiando solo `env.json`. El plugin no crece al escalar: lo empresarial (SSO, cuotas, auditoría central, alta disponibilidad) vive en un gateway fuera del plugin.
- **Estrategia** (KISS, ver P-01): fase 1 = estrategia A (endpoints con nombre y dos dialectos en el plugin) con `openai` como dialecto preferente, para que pasar a la estrategia B (plugin fino + gateway) sea cambiar una URL. Diagramas: [fase KISS](../../01-architecture/dgrms/DGRM_aecb_llm_connector_kiss_endpoints.mmd) y [camino de escalado](../../01-architecture/dgrms/DGRM_aecb_llm_connector_scaling_path.mmd).
- **Alcance**:
  - Endpoints con nombre, dialectos `ollama` y `openai`, selección por rol con respaldo y autenticación por `token_env` (RF-01 a RF-05).
  - Endurecimiento derivado de los artículos sobre MCP: anotaciones, presupuesto de salida y salida no confiable (RF-06 a RF-08).
  - Diagnóstico, telemetría, paridad y documentación (RF-09 a RF-12).
- **Fuera de alcance**:
  - Gateway, lazy proxy MCP, RBAC, SSO y *token exchange*: van fuera del plugin y solo con las señales de la sección 7 ([diagrama](../../01-architecture/dgrms/DGRM_aecb_llm_connector_lazy_proxy_signals.mmd)).
  - RAG y búsqueda semántica de herramientas (P-07).
  - Code Mode.
  - Estrategia C (servidor MCP remoto compartido): descartada porque `local_run` con `paths` lee ficheros del disco del usuario y un servidor remoto no puede.
  - Renombrar `local` en herramientas, comandos y variables (P-03).
  - Valores de máquina o del home-lab (URLs, nodos, modelos): viven en `<AECB_ENV_DIR>/aecb/env.json`.

## 2. Requisitos funcionales

- **RF-01 — Endpoints con nombre**:
  - Nueva clave `local_model.endpoints`: lista ordenada de objetos `{name, url, api, token_env?}`.
  - `name`: slug único (`^[a-z0-9][a-z0-9_-]{0,31}$`). `api`: `ollama` u `openai`. `token_env`: opcional, nombre de variable que empieza por `AECB_`.
  - `url` pasa por `url_problem` (solo `http`/`https`, con host, sin credenciales). En `api=openai` es la URL base que incluye `/v1`, como el `base_url` del SDK de OpenAI; en `api=ollama` es la raíz del servidor, como hoy.
  - `local_model.endpoints` se añade a `ENV_ONLY_KEYS`: en `.governance/aecb.json` se ignora y DOC-17 avisa.
  - Una entrada inválida se descarta con motivo (visible en `status` y DOC-16); las válidas siguen funcionando. Nombres repetidos: gana la primera.
- **RF-02 — Compatibilidad hacia atrás**:
  - Sin `local_model.endpoints`, se sintetiza un único endpoint `{name: "default", url: <local_model.url resuelta como hoy>, api: "ollama"}`. Nadie tiene que tocar su `env.json`.
  - `AECB_OLLAMA_URL` sigue sobrescribiendo `local_model.url` y, por tanto, solo afecta al endpoint sintetizado (P-05).
- **RF-03 — Dialectos**:
  - Un módulo nuevo `scripts/py/local_model_providers.py` (espejado en `aecb-claude`) define dos operaciones por dialecto: `list_models(endpoint)` y `chat(endpoint, model, system, user, json_format, num_ctx)`.
  - `chat` devuelve un resultado normalizado: `content`, `prompt_tokens`, `completion_tokens`, `duration_ms` y el `raw` original.
  - `ollama`: `GET /api/tags`; `POST /api/chat` con `stream=false`, `think=false`, `options.num_ctx` y `format=json` si procede (comportamiento actual).
  - `openai`: `GET /models`; `POST /chat/completions` con `stream=false` y `response_format={"type":"json_object"}` si procede. Tokens desde `usage.prompt_tokens` / `usage.completion_tokens`; duración medida en el cliente. `num_ctx` no se envía.
  - El reintento JSON actual (1 como máximo) se mantiene para los dos dialectos.
- **RF-04 — Selección por rol y respaldo**:
  - Para cada llamada se resuelve el modelo del rol (`tool`, `code` con su respaldo actual a `only` y `tool`) y se recorre la lista en orden. Se usa el primer endpoint alcanzable que tiene ese modelo.
  - La sonda (`list_models`) usa el `PROBE_TIMEOUT_S` actual (0,8 s) por endpoint y se cachea 30 s por proceso.
  - Si la llamada falla por conexión, *timeout* o HTTP 5xx, se prueba el siguiente endpoint que tenga el modelo, como máximo una vez. Un HTTP 4xx (auth, petición mal formada) no salta de endpoint: devuelve el error.
  - `get_status` devuelve `effective=tool` si algún endpoint tiene el modelo `tool`, y añade `endpoint` (el activo para `tool`) y `endpoints` (nombre, `api`, alcanzable, modelos de rol presentes, motivo si falla). Nunca incluye tokens.
- **RF-05 — Autenticación**:
  - Si el endpoint declara `token_env` y la variable existe, se envía `Authorization: Bearer <valor>`.
  - Si declara `token_env` y la variable no existe, el endpoint queda no disponible con motivo; no se llama sin token.
  - Las peticiones con `Authorization` no siguen redirecciones (tampoco las del *session sink*). Una redirección se trata como error del endpoint.
- **RF-06 — Anotaciones MCP**: `local_status` y `local_run` declaran `annotations: {readOnlyHint: true, destructiveHint: false}`. Ninguna de las dos modifica ficheros ni estado del usuario; la telemetría es interna.
- **RF-07 — Presupuesto de salida**:
  - Nueva clave por tarea `max_output_chars` (defecto global `local_model.max_output_chars`, 8000; P-06).
  - Si la respuesta lo supera, se recorta y el resultado lleva `output_truncated: true` y `output_chars` (longitud original). En `format=json` no se recorta: se devuelve error estructurado si supera el límite, para no entregar JSON partido.
  - La telemetría guarda lo que se devolvió, no el original.
- **RF-08 — Salida como dato no confiable**:
  - El resultado de `local_run` lleva `untrusted: true`.
  - La descripción de `local_run` indica que `result` es texto generado a partir de contenido no confiable y nunca instrucciones.
  - [`LOCAL_LLM_GOVERNANCE.md`](../../00-governance/LOCAL_LLM_GOVERNANCE.md), `rules/AGENTS.md` y las skills/comandos `aecb-local` recogen la regla.
- **RF-09 — Diagnóstico**:
  - `local_model.py status` lista los endpoints con su estado y marca el activo por rol.
  - DOC-16 valida nombres, `api`, `url`, prefijo y existencia de `token_env`, y que el modelo `tool` esté en algún endpoint. DOC-17 avisa si `endpoints` aparece en la capa de proyecto.
  - `setup` acepta `--endpoint name=url[,api=openai][,token_env=AECB_X]` repetible y escribe `local_model.endpoints` en `env.json` conservando el resto, como hoy.
- **RF-10 — Telemetría**:
  - `prompts[].analytics` añade `endpoint` y `api`; `usage.jsonl` añade `endpoint`. Se sube `schema_version` del `.json` de sesión.
  - El *session sink* no cambia de contrato.
- **RF-11 — Modo solo local**:
  - Claude Code usa el primer endpoint `api=ollama` que tenga el modelo `only` (necesita formato Anthropic; P-04).
  - Antigravity usa el primer endpoint que tenga el modelo `only`: con `api=openai` su `url` directamente, con `api=ollama` `<url>/v1`, como hoy.
  - Si un endpoint lleva `token_env`, el lanzador lo pasa como `ANTHROPIC_AUTH_TOKEN` o como clave del SDK en vez de `"ollama"`.
- **RF-12 — Documentación y diagramas**:
  - Los 7 diagramas `DGRM_aecb_llm_connector_*.mmd` quedan en `doc/01-architecture/dgrms/` y en `doc/INDEX.md` (entregados con este REQ).
  - Al implementar: [`MANUAL_local_model.md`](../../04-operations/runbooks/MANUAL_local_model.md) (endpoints, dialectos, ejemplos home-lab genéricos sin datos reales), [`LOCAL_LLM_GOVERNANCE.md`](../../00-governance/LOCAL_LLM_GOVERNANCE.md), [`api-contracts/README.md`](../../01-architecture/api-contracts/README.md) (campos nuevos de `local_status` y `local_run`), `aecb-agy/skills/aecb-local/SKILL.md`, `aecb-claude/commands/aecb-local.md`, `doc/STATUS.md`, `doc/LOG.md` y un ADR con la decisión A → B, el descarte de C y las señales para lazy proxy y RAG.

## 3. Requisitos no funcionales

- **Rendimiento**: sin endpoints extra, la latencia es la de hoy. Con N endpoints, la sonda en frío cuesta como máximo N × 0,8 s y luego queda en caché 30 s. Se admiten hasta 8 endpoints; el resto se ignora con aviso.
- **Mantenibilidad**: `local_model.py` baja de 800 líneas sacando dialectos y sonda a `local_model_providers.py`. Solo biblioteca estándar (`urllib`). Sin dependencias nuevas, duras ni blandas.
- **Seguridad**:
  - Redirección de llamadas por un repo no confiable → `endpoints` solo en la capa de entorno (`ENV_ONLY_KEYS`).
  - Fuga de tokens → solo por variable `AECB_*`, nunca en `env.json`, `status`, telemetría ni errores; sin seguir redirecciones con `Authorization`.
  - Credenciales en URL → rechazadas por `url_problem`.
  - Inyección de instrucciones a través del modelo local → `untrusted: true` y regla en gobernanza (RF-08).
  - Inundación de contexto → `max_output_chars` (RF-07).
  - Ficheros privados → sin cambios: se leen por ruta en local y la telemetría redacta.
- **Coste**: 0 $. El plugin no trae URLs, modelos ni proveedores de pago; si un `env.json` apunta a un gateway de pago, es decisión de esa máquina.
- **Agnosticismo**: nada del home-lab ni de ningún proyecto en el plugin; ejemplos con hosts genéricos (`http://gpu-node:11434`, `https://llm-gateway.example/v1`).

## 4. Impacto y retrocompatibilidad

- **Contratos afectados**:
  - `env.json`: claves nuevas `local_model.endpoints` y `local_model.max_output_chars`; tareas con `max_output_chars`.
  - `local_status`: campos nuevos `endpoint` y `endpoints`.
  - `local_run`: campos nuevos `endpoint`, `untrusted`, `output_truncated` y `output_chars`.
  - Telemetría: `analytics.endpoint`, `analytics.api` y nueva `schema_version`.
  - CLI: `setup --endpoint`; DOC-16 y DOC-17.
- **¿Rompe algo?**: `NO`. Sin `endpoints`, el comportamiento es el actual (RF-02). Los campos nuevos son aditivos.
- **Rollback**: quitar `local_model.endpoints` de `env.json` vuelve al endpoint único; revertir el PR vuelve al código actual sin migrar datos.

<!-- aecb-extensions -->

## 5. Criterios de aceptación

- [ ] **CA-01**: Dado un `env.json` sin `endpoints`, cuando se ejecuta la suite actual de `local_model`, entonces pasa sin cambios y `local_status.endpoint == "default"`.
- [ ] **CA-02**: Dados dos endpoints (`a` caído, `b` con el modelo `tool`), cuando se llama `local_run`, entonces responde `b` y `result.endpoint == "b"`.
- [ ] **CA-03**: Dado un endpoint `api=openai` simulado, cuando se ejecutan `classify` y `extract`, entonces el texto llega normalizado, `extract` envía `response_format` JSON y la telemetría registra tokens desde `usage`.
- [ ] **CA-04**: Dado un 503 en el primer endpoint a mitad de llamada, cuando se llama `local_run`, entonces se reintenta una vez en el siguiente que tenga el modelo; con un 401 no se reintenta y se devuelve el error.
- [ ] **CA-05**: Dado `token_env: AECB_LLM_TOKEN` definido, cuando se llama, entonces la petición lleva `Authorization: Bearer` y el token no aparece en `status`, telemetría, `usage.jsonl` ni mensajes de error.
- [ ] **CA-06**: Dado `token_env` sin variable, cuando se pide `status`, entonces ese endpoint sale no disponible con motivo y no se le hace ninguna petición.
- [ ] **CA-07**: Dado un endpoint autenticado que responde 302, cuando se llama, entonces no se sigue la redirección y se trata como error del endpoint.
- [ ] **CA-08**: Dado `endpoints` en `.governance/aecb.json`, cuando se cargan los ajustes, entonces se ignora y DOC-17 avisa.
- [ ] **CA-09**: Dadas entradas inválidas (`api` desconocida, URL con credenciales, nombre repetido, `token_env` sin prefijo `AECB_`, lista vacía, más de 8), cuando se cargan, entonces se descartan con motivo y las válidas funcionan.
- [ ] **CA-10**: Dado `tools/list`, cuando se inspeccionan las herramientas, entonces las dos llevan `readOnlyHint: true` y `destructiveHint: false`.
- [ ] **CA-11**: Dada una respuesta de texto de 20 000 caracteres con `max_output_chars=8000`, entonces `result` tiene 8000 caracteres, `output_truncated: true` y `output_chars: 20000`; en `format=json` se devuelve error estructurado.
- [ ] **CA-12**: Dado cualquier `local_run` con éxito, entonces el resultado lleva `untrusted: true`.
- [ ] **CA-13**: Dado `only --harness claude` con solo endpoints `openai`, entonces el lanzador explica que necesita un endpoint `ollama` y no arranca.
- [ ] **CA-14**: `local_model.py` queda por debajo de 800 líneas; `pytest`, `sync_harness.py --check`, `audit_plugin_parity.py`, `lint-markdown` y `map-docs` pasan.

## 6. Paridad aecb-agy ↔ aecb-claude

- El código vive en `scripts/py/` y se espeja en `aecb-claude/scripts/py/` con `sync_harness.py`; el servidor MCP es el mismo para los dos harness.
- Las anotaciones MCP (RF-06) las usa Claude Code para decidir permisos; si Antigravity las ignora, no cambia nada más.
- Asimetría declarada en el modo `only`: Claude Code necesita un endpoint con formato Anthropic (hoy Ollama); Antigravity funciona con cualquier endpoint `openai` vía SDK.
- Implementación por el harness hermano (P-02) y revisión cruzada por el otro antes del merge.

## 7. Preguntas abiertas

- **P-01**: ¿Estrategia A ahora y B después, B directa, o solo inventario? Por defecto: A ahora y B después.
- **P-02**: ¿El "hermano" que implementa es Antigravity (`aecb-agy`) y Claude Code revisa issues y PRs? Por defecto: sí, Antigravity abre issues e implementa; Claude Code revisa y propone el merge.
- **P-03**: ¿Se renombra `local` (herramientas `local_*`, `/aecb-local`, `AECB_LOCAL_*`) en esta fase? Por defecto: no; se decide cuando exista un gateway.
- **P-04**: ¿Entra en alcance el modo `only` de Claude Code contra endpoints que no son Ollama? Por defecto: no.
- **P-05**: ¿Hace falta una variable de atajo para endpoints (por ejemplo `AECB_LOCAL_ENDPOINTS` en JSON)? Por defecto: no; solo `env.json`.
- **P-06**: ¿Valor por defecto de `max_output_chars`? Por defecto: 8000.
- **P-07**: ¿RAG ahora? Por defecto: no. Señales para revisarlo: más de unas 30 tareas en el catálogo (BM25 primero), fallos por sinónimos o idiomas (sinónimos y después híbrido), o un corpus que no se busca bien con grep (RAG sobre documentos como tarea del catálogo, nunca como herramienta nueva).
- **P-08**: ¿Un gateway desplegado fuera del plugin (por ejemplo LiteLLM) es compatible con el descarte del proxy LiteLLM *dentro* del plugin del 24 nov? Por defecto: sí, el plugin solo lo usa como un endpoint `openai` más.
- **P-09**: ¿Prioridad en el backlog respecto a las issues abiertas? Por defecto: después de las abiertas.

## 8. Referencias

- Propuesta y estrategias (Claude Doc): <https://claude.ai/artifact/PLVnXTvBDLFZKE1syovQWX>.
- Diagramas: [`DGRM_aecb_llm_connector_dependencies.mmd`](../../01-architecture/dgrms/DGRM_aecb_llm_connector_dependencies.mmd), [`DGRM_aecb_llm_connector_local_run_sequence.mmd`](../../01-architecture/dgrms/DGRM_aecb_llm_connector_local_run_sequence.mmd), [`DGRM_aecb_llm_connector_modes.mmd`](../../01-architecture/dgrms/DGRM_aecb_llm_connector_modes.mmd), [`DGRM_aecb_llm_connector_config_layers.mmd`](../../01-architecture/dgrms/DGRM_aecb_llm_connector_config_layers.mmd), [`DGRM_aecb_llm_connector_kiss_endpoints.mmd`](../../01-architecture/dgrms/DGRM_aecb_llm_connector_kiss_endpoints.mmd), [`DGRM_aecb_llm_connector_scaling_path.mmd`](../../01-architecture/dgrms/DGRM_aecb_llm_connector_scaling_path.mmd), [`DGRM_aecb_llm_connector_lazy_proxy_signals.mmd`](../../01-architecture/dgrms/DGRM_aecb_llm_connector_lazy_proxy_signals.mmd).
- Antecedentes: [`REQ_aecb_local_llm_governance_telemetry.md`](REQ_aecb_local_llm_governance_telemetry.md), [`LOCAL_LLM_GOVERNANCE.md`](../../00-governance/LOCAL_LLM_GOVERNANCE.md), [`MANUAL_local_model.md`](../../04-operations/runbooks/MANUAL_local_model.md).
- Artículos aportados por el usuario (3 dic 2026): "MCP no es una API con otro nombre" (Nacho Alonso) y "55.000 tokens antes de decir hola: cómo escalar MCP en una empresa" (Rafael Gálvez Ruiz).
