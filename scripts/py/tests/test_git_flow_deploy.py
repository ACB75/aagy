#!/usr/bin/env python3
"""Suite de pruebas unitarias para el despliegue automatizado por etiquetas en git-flow-helper."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

# Asegurar import de modulos aagy
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_PS_SCRIPT = _REPO_ROOT / "scripts" / "ps1" / "git-flow-helper.ps1"
_SH_SCRIPT = _REPO_ROOT / "scripts" / "sh" / "git-flow-helper.sh"
sys.path.insert(0, str(_REPO_ROOT / "scripts" / "py"))
import doctor_core  # noqa: E402

# sh POSIX real: en Windows, el de Git (no está en el PATH por defecto ni vale el de WSL) (#122, CA-04).
_SH = doctor_core.posix_shell("sh")
requires_sh = pytest.mark.skipif(_SH is None, reason="necesita sh POSIX (en Windows, Git Bash)")
# Sin pwsh (contenedores Linux) estos casos salen SKIP, no FAIL: en Windows el recuento de SKIP
# debe bajar (#122, CA-04).
requires_pwsh = pytest.mark.skipif(shutil.which("pwsh") is None, reason="necesita pwsh")
_HOSTS = {"AAGY_HOSTS_SANDBOX": "host-sandbox", "AAGY_HOSTS_LIVE": "host-live"}


def _env(with_hosts: bool = True) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("AAGY_HOSTS")}
    env.pop("AAGY_ENV_DIR", None)
    if with_hosts:
        env.update(_HOSTS)
    return env


@requires_pwsh
def test_dry_run_sandbox_promotion() -> None:
    """Verifica ejecucion en modo -DryRun para promocion a entorno sandbox."""
    proc = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-File",
            str(_PS_SCRIPT),
            "-Action",
            "promote",
            "-Tag",
            "v9.9.9-sandbox",
            "-Deploy",
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
        env=_env(),
    )
    assert proc.returncode == 0
    assert "[DRY-RUN]" in proc.stdout
    assert "sandbox" in proc.stdout.lower()
    assert "v9.9.9-sandbox" in proc.stdout
    assert "host-sandbox" in proc.stdout


@requires_pwsh
def test_dry_run_live_promotion() -> None:
    """Verifica ejecucion en modo -DryRun para promocion a entorno live."""
    proc = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-File",
            str(_PS_SCRIPT),
            "-Action",
            "promote",
            "-Tag",
            "v9.9.9",
            "-Deploy",
            "-Environment",
            "live",
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
        env=_env(),
    )
    assert proc.returncode == 0
    assert "[DRY-RUN]" in proc.stdout
    assert "live" in proc.stdout.lower()
    assert "host-live" in proc.stdout


@requires_pwsh
def test_deploy_without_tag_throws() -> None:
    """Verifica que la promocion con -Deploy sin -Tag arroje error."""
    proc = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-File",
            str(_PS_SCRIPT),
            "-Action",
            "promote",
            "-Deploy",
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
        env=_env(),
    )
    assert proc.returncode != 0


@requires_sh
def test_deploy_without_declared_host_stops_and_explains() -> None:
    """Sin hosts.sandbox en la configuración no hay valor por defecto: para y dice qué falta."""
    cmds = [[_SH, _SH_SCRIPT.as_posix()]]
    if shutil.which("pwsh"):
        cmds.insert(0, ["pwsh", "-NoProfile", "-File", str(_PS_SCRIPT)])
    for cmd in cmds:
        proc = subprocess.run([*cmd, "-Action", "promote", "-Tag", "v9.9.9-sandbox", "-Deploy", "-DryRun"],
                              capture_output=True, text=True, check=False, env=_env(with_hosts=False))
        assert proc.returncode != 0
        assert "hosts.sandbox" in proc.stdout + proc.stderr


@requires_sh
def test_sh_dry_run_uses_declared_host() -> None:
    proc = subprocess.run([_SH, _SH_SCRIPT.as_posix(), "-Action", "promote", "-Tag", "v9.9.9", "-Deploy",
                           "-Environment", "live", "-DryRun"], capture_output=True, text=True, check=False, env=_env())
    assert proc.returncode == 0 and "host-live" in proc.stdout
