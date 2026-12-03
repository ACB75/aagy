#!/usr/bin/env bash
# ==============================================================================
# Anything Everything Can Believe (aecb-agy / aecb-claude) Multi-Distribution Installer (Linux / WSL / macOS)
# Targets: agy | claude | aecb-claude
# Finales de línea estrictamente POSIX LF (\n).
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:-agy}"
DESTINATION="${2:-}"

echo "================================================================="
echo "         ANYTHING EVERYTHING CAN BELIEVE (AECB-AGY / AECB-CLAUDE) INSTALLER        "
echo "================================================================="
echo "Target distribution: ${TARGET}"

if [ "${TARGET}" = "aecb-claude" ]; then
  TARGET="claude"
fi

# 0. Restos de la instalación anterior: aecb_migrate.py enseña el plan y pide confirmación
#    antes de tocar nada (sin restos no pregunta). Si no se confirma, no se instala.
MIGRATE_PY="$(command -v python3 || command -v python || true)"
if [ -n "${MIGRATE_PY}" ]; then
  set +e
  "${MIGRATE_PY}" "${SCRIPT_DIR}/scripts/py/aecb_migrate.py"
  MIGRATE_CODE=$?
  set -e
  if [ "${MIGRATE_CODE}" -ne 0 ]; then
    echo "[!] Migration not completed (exit ${MIGRATE_CODE}). Review the plan above and rerun: ${MIGRATE_PY} scripts/py/aecb_migrate.py" >&2
    exit "${MIGRATE_CODE}"
  fi
fi

case "${TARGET}" in
  claude)
    SOURCE_DIR="${SCRIPT_DIR}/aecb-claude"
    PY="$(command -v python3 || command -v python)"
    echo "[+] Syncing aecb-claude mirror (skills, agents, rules, Python engines)..."
    "${PY}" "${SCRIPT_DIR}/scripts/py/sync_harness.py" --repo-root "${SCRIPT_DIR}"
    "${PY}" "${SCRIPT_DIR}/scripts/py/install_manifest.py" write --dest "${SOURCE_DIR}" --harness claude --profile full --repo-root "${SCRIPT_DIR}" || true
    if [ -d "${SOURCE_DIR}/.agents" ]; then
      rm -rf "${SOURCE_DIR}/.agents"
    fi
    if [ "${AECB_NO_PLUGIN:-0}" = "1" ]; then
      echo "[i] AECB_NO_PLUGIN=1: skipping Claude Code plugin install."
    elif command -v claude >/dev/null 2>&1; then
      echo "[+] Registering local marketplace and installing aecb-claude in Claude Code..."
      claude plugin marketplace add "${SOURCE_DIR}"
      claude plugin install aecb-claude@aecb
    else
      echo "[!] 'claude' CLI not found. Install manually with:"
      echo "    claude plugin marketplace add \"${SOURCE_DIR}\""
      echo "    claude plugin install aecb-claude@aecb"
    fi
    if [ -n "${DESTINATION}" ]; then
      echo "[+] Copying project template (CLAUDE.md + .claude/) to: ${DESTINATION}"
      mkdir -p "${DESTINATION}"
      cp -f "${SOURCE_DIR}/project-template/CLAUDE.md" "${DESTINATION}/"
      cp -rf "${SOURCE_DIR}/project-template/.claude" "${DESTINATION}/"
    fi
    echo "[✓] aecb-claude (Claude Code) ready."
    ;;
  agy)
    DEST="${DESTINATION:-${HOME}/.gemini/config/plugins/aecb-agy}"
    echo "[+] Deploying unified Anything Everything Can Believe (aecb) plugin (Tier 1) to: ${DEST}"
    if [ -f "${SCRIPT_DIR}/scripts/sh/aecb-sync.sh" ]; then
      bash "${SCRIPT_DIR}/scripts/sh/aecb-sync.sh" generic "${DEST}"
    else
      mkdir -p "${DEST}/skills" "${DEST}/agents" "${DEST}/rules"
      cp -f "${SCRIPT_DIR}/aecb-agy/plugin.json" "${DEST}/"
      cp -f "${SCRIPT_DIR}/rules/AGENTS.md" "${DEST}/rules/"
    fi
    if [ "${AECB_NO_REGISTER_MCP:-0}" != "1" ] && [ -f "${DEST}/scripts/py/local_model.py" ]; then
      PY="$(command -v python3 || command -v python || true)"
      if [ -n "${PY}" ]; then
        "${PY}" "${DEST}/scripts/py/local_model.py" register-agy || true
      fi
    fi
    echo "[✓] Unified aecb plugin installed successfully."
    ;;
  *)
    echo "Error: Unknown target '${TARGET}'. Use 'agy', 'claude' or 'aecb-claude'." >&2
    exit 1
    ;;
esac

echo "================================================================="
echo "Installation complete."
