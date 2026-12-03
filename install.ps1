<#
.SYNOPSIS
    Instalador Multi-Distribución del Ecosistema Anything Everything Can Believe (aecb-agy / aecb-claude).
.DESCRIPTION
    Permite desplegar de forma interactiva o parametrizada cualquiera de las distribuciones:
      - agy      : Distribución nativa para Google Antigravity & Gemini (~/.gemini/config/plugins/aecb-agy).
      - claude   : Distribución hermana aecb-claude para Claude Code: sincroniza el espejo y la instala
                   como plugin (marketplace local). Con -Destination copia además la plantilla
                   de proyecto (CLAUDE.md + .claude/).
      - aecb-claude : Alias explícito de 'claude'.
.PARAMETER Target
    agy | claude | aecb-claude
.PARAMETER Profile
    minimal (por defecto: Nivel 1 Global con 16 core skills universales) |
    full    (despliegue del catálogo completo optimizado a <=140c)
.PARAMETER Destination
    agy: directorio de destino (por defecto ~/.gemini/config/plugins/aecb-agy).
    claude / aecb-claude: proyecto opcional donde copiar la plantilla CLAUDE.md + .claude/.
.PARAMETER NoPlugin
    claude / aecb-claude: solo sincroniza (y copia la plantilla), sin instalar el plugin en Claude Code.
.EXAMPLE
    pwsh -File install.ps1 -Target agy -Profile minimal
    pwsh -File install.ps1 -Target aecb-claude
    pwsh -File install.ps1 -Target aecb-claude -Destination <ruta-del-repo>
#>
param(
    [ValidateSet("claude", "aecb-claude", "agy")]
    [string]$Target = "agy",

    [ValidateSet("minimal", "full")]
    [string]$Profile = "minimal",

    [string]$Destination,

    [switch]$NoPlugin,

    [switch]$NoRegisterMcp
)

$ErrorActionPreference = "Stop"
$ScriptRoot = $PSScriptRoot

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "         ANYTHING EVERYTHING CAN BELIEVE (AECB-AGY / AECB-CLAUDE) INSTALLER        " -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "Distribución seleccionada: $Target | Perfil: $Profile" -ForegroundColor Yellow

if ($Target -eq "aecb-claude") {
    $Target = "claude"
}

# 0. Restos de la instalación anterior: aecb_migrate.py enseña el plan y pide confirmación
#    antes de tocar nada (sin restos no pregunta). Si no se confirma, no se instala.
python (Join-Path $ScriptRoot "scripts\py\aecb_migrate.py")
if ($LASTEXITCODE -ne 0) {
    throw "Migración no completada (código $LASTEXITCODE). Revisa el plan y repite: python scripts/py/aecb_migrate.py"
}

switch ($Target) {
    "claude" {
        $sourceDir = Join-Path $ScriptRoot "aecb-claude"

        # 1. Regenerar el espejo (skills, agentes, reglas y motores Python) dentro de aecb-claude/
        Write-Host "[+] Sincronizando aecb-claude desde la raíz del repositorio..." -ForegroundColor Green
        python (Join-Path $ScriptRoot "scripts\py\sync_harness.py") --repo-root $ScriptRoot
        if ($LASTEXITCODE -ne 0) { throw "Falló la sincronización de aecb-claude." }

        # 1b. Manifiesto de instalación para /aecb-doctor (viaja con el plugin a la caché de Claude Code)
        python (Join-Path $ScriptRoot "scripts\py\install_manifest.py") write --dest $sourceDir --harness claude --profile full --repo-root $ScriptRoot

        # 2. Instalar como plugin de Claude Code (marketplace local + plugin)
        $runtimeAgentsDir = Join-Path $sourceDir ".agents"
        if (Test-Path $runtimeAgentsDir) {
            Remove-Item -Path $runtimeAgentsDir -Recurse -Force -ErrorAction SilentlyContinue
        }
        if ($NoPlugin) {
            Write-Host "[i] -NoPlugin: se omite la instalación del plugin en Claude Code." -ForegroundColor Yellow
        } elseif (Get-Command claude -ErrorAction SilentlyContinue) {
            Write-Host "[+] Registrando marketplace local e instalando aecb-claude en Claude Code..." -ForegroundColor Green
            claude plugin marketplace add $sourceDir
            claude plugin install aecb-claude@aecb
        } else {
            Write-Host "[!] No se encontró el CLI 'claude'. Instala el plugin manualmente con:" -ForegroundColor Yellow
            Write-Host "    claude plugin marketplace add `"$sourceDir`"" -ForegroundColor Yellow
            Write-Host "    claude plugin install aecb-claude@aecb" -ForegroundColor Yellow
        }

        # 3. Opcional: plantilla de proyecto (CLAUDE.md + .claude/) en un proyecto destino
        if ($Destination) {
            $templateDir = Join-Path $sourceDir "project-template"
            Write-Host "[+] Copiando plantilla de proyecto (CLAUDE.md + .claude/) a: $Destination" -ForegroundColor Green
            if (-not (Test-Path $Destination)) {
                New-Item -ItemType Directory -Force -Path $Destination | Out-Null
            }
            Copy-Item -Path (Join-Path $templateDir "CLAUDE.md") -Destination $Destination -Force
            Copy-Item -Path (Join-Path $templateDir ".claude") -Destination $Destination -Recurse -Force
        }
        Write-Host "[✓] Distribución aecb-claude lista." -ForegroundColor Green
    }
    "agy" {
        if (-not $Destination) {
            $Destination = Join-Path $env:USERPROFILE ".gemini\config\plugins\aecb-agy"
        }
        Write-Host "[+] Desplegando plugin Anything Everything Can Believe (aecb) en: $Destination" -ForegroundColor Green

        $syncScript = Join-Path $ScriptRoot "scripts\ps1\aecb-sync.ps1"
        $phase = if ($Profile -eq "full") { "all" } else { "generic" }
        pwsh -NoProfile -File $syncScript -Phase $phase -Clean
        if (-not $NoRegisterMcp) {
            $localScript = Join-Path $Destination "scripts\py\local_model.py"
            if (Test-Path $localScript) {
                python $localScript register-agy
                if ($LASTEXITCODE -ne 0) { Write-Warning "No se pudo registrar aecb-local en mcp_config.json." }
            }
        }
        Write-Host "[✓] Plugin aecb instalado en Antigravity bajo perfil '$Profile'." -ForegroundColor Green
    }
}

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "Operación completada exitosamente." -ForegroundColor Cyan
