#!/usr/bin/env pwsh
$ErrorActionPreference = "Stop"
$ScriptPath = Join-Path $PSScriptRoot "install.py"

# Preserve unquoted comma-lists like `--agents agy,codex` that PowerShell parses as arrays
$ForwardedArgs = @()
foreach ($arg in $args) {
    if ($arg -is [System.Array]) {
        $ForwardedArgs += ($arg -join ",")
    } else {
        $ForwardedArgs += [string]$arg
    }
}

function Test-RealPython {
    param([string]$Exe, [string[]]$PrefixArgs = @())
    $cmd = Get-Command $Exe -ErrorAction SilentlyContinue
    if (-not $cmd) { return $false }
    if ($cmd.Source -and $cmd.Source -like "*\WindowsApps\python*.exe") { return $false }
    try {
        & $Exe @PrefixArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

if (Test-RealPython "python") {
    & python -B $ScriptPath @ForwardedArgs
    exit $LASTEXITCODE
}
if (Test-RealPython "py" @("-3")) {
    & py -3 -B $ScriptPath @ForwardedArgs
    exit $LASTEXITCODE
}
if (Get-Command uv -ErrorAction SilentlyContinue) {
    & uv run python -B $ScriptPath @ForwardedArgs
    exit $LASTEXITCODE
}

Write-Error "Python 3.9+ not found on PATH (tried: python, py -3, uv). Install Python or run install.py directly."
exit 1
