# Gobernanza de seguridad del repo

Plantilla del plugin. Cópiala a `doc/00-governance/security/` (clave `security_governance` de `.governance/docs-map.json`) cuando el repo adopte una política de seguridad.

## Qué hay en esta carpeta

| Fichero | Para qué sirve | Quién lo valida |
| :--- | :--- | :--- |
| `EXCEPTIONS.md` | Excepciones a controles o CVE, con caducidad, control compensatorio y aprobación separada | `supply_chain_audit.py`, `DOC-18` |
| `VERIFICATION_MATRIX.md` | Puerta `release-gate`: candidato, controles y decisión de salida | `security_governance.py release-gate` |
| `SECURITY_BACKLOG.md` | Hallazgos confirmados y su estado | revisión manual |
| `evidences/` | Evidencias sanitizadas (informes SCA, SBOM, hashes) | `security_audit.py` |

## Política (`.governance/aagy-security.json`)

```json
{
  "schema_version": 1,
  "mode": "enforce",
  "fail_closed_on_missing": true,
  "required_tools": {"python": ["pip-audit"], "node": ["npm"]},
  "allowed_registries": ["https://pypi.org/simple", "https://registry.npmjs.org"],
  "governance": {"exceptions_file": "doc/00-governance/security/EXCEPTIONS.md"}
}
```

- **Solo endurecer**: el repo puede subir `mode` (`off` < `warn` < `enforce`), activar `fail_closed_on_missing`, añadir herramientas obligatorias o reducir los registros permitidos. Lo que relaje la política se ignora y `DOC-18` lo avisa.
- **Relajar** (rollback de emergencia) solo se hace en la máquina: clave `security` de `env.json` o `AAGY_SECURITY_MODE=off`.
- **Sin red**: una herramienta SCA que no llega a su base de datos o supera `tool_timeout_s` da `DEGRADED`, nunca un `PASS` falso.

## Roles

| Rol | Responsabilidad |
| :--- | :--- |
| Desarrollo | Corrige hallazgos y propone excepciones (`owner`) |
| Plataforma/Operaciones | Mantiene herramientas y entornos de CI |
| Seguridad | Aprueba excepciones (`approver`, distinto de `owner`) |
| Responsable funcional/datos | Acepta el riesgo residual |

## Correspondencia con marcos de referencia

| Control del plugin | OWASP Top 10:2025 | IFCT122 |
| :--- | :--- | :--- |
| Lockfiles, registros, imágenes, Actions por SHA (`SC-*`) | A03 Supply Chain, A08 Integridad | M1 (cadena de suministro) |
| Herramientas obligatorias ausentes = `FAIL` | A10 Manejo de fallos | M1 1.6.5 (*fail-closed*) |
| `EXCEPTIONS.md` con caducidad y separación de funciones | — | M1 1.6.5.6, M4 4.8.6 |
| Evidencias sanitizadas | A09 Logging | M3 5.4.7, M5 4.3 |
| SAST delegado (`sast_adapters.py`): categoría `owasp_2025`, `cwe`, `vulnerability`/`hotspot` | A01–A10 | M2, M3 2.4.11 |
| `release-gate` (triplete, 4 estados, sin promedios) | — | M5 |
