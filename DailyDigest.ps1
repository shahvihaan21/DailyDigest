param(
    [ValidateSet("menu", "on", "off", "toggle", "status")]
    [string]$Action = "menu"
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"
$LogFile = Join-Path $Root "data\server.log"
$ErrLogFile = Join-Path $Root "data\server.err.log"
$Url = "http://127.0.0.1:8000/"
$HealthUrl = "http://127.0.0.1:8000/api/health"

function Get-ServerProcesses {
    $procs = @()
    $listening = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    foreach ($conn in $listening) {
        $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($conn.OwningProcess)" -ErrorAction SilentlyContinue
        if ($p) { $procs += $p }
    }
    $byCmd = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -match "digest_project\.asgi:application|manage\.py runserver"
    }
    foreach ($p in $byCmd) {
        if ($procs.ProcessId -notcontains $p.ProcessId) {
            $procs += $p
        }
    }
    return $procs
}

function Test-ServerRunning {
    try {
        $res = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
        return ($res.status -eq "ok")
    } catch {
        return $false
    }
}

function Start-DailyDigest {
    if (Test-ServerRunning) {
        Write-Host "Daily Digest is already ON at $Url" -ForegroundColor Green
        return
    }

    if (-not (Test-Path $PythonExe)) {
        Write-Error "Virtual environment not found at $PythonExe"
        return
    }

    $dataDir = Join-Path $Root "data"
    if (-not (Test-Path $dataDir)) {
        New-Item -ItemType Directory -Path $dataDir -Force | Out-Null
    }

    $args = "-m uvicorn digest_project.asgi:application --app-dir backend --host 127.0.0.1 --port 8000"
    Start-Process -FilePath $PythonExe `
        -ArgumentList $args `
        -WorkingDirectory $Root `
        -WindowStyle Hidden `
        -RedirectStandardOutput $LogFile `
        -RedirectStandardError $ErrLogFile

    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 400
        if (Test-ServerRunning) {
            Write-Host "Daily Digest is now ON -> $Url" -ForegroundColor Green
            return
        }
    }

    Write-Warning "Server process started, but health endpoint did not respond within 8s. Check $LogFile if needed."
}

function Stop-DailyDigest {
    $procs = Get-ServerProcesses
    if (-not $procs -or $procs.Count -eq 0) {
        Write-Host "Daily Digest is already OFF." -ForegroundColor Yellow
        return
    }

    foreach ($p in $procs) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Milliseconds 400
    Write-Host "Daily Digest is now OFF." -ForegroundColor Yellow
}

function Show-Status {
    if (Test-ServerRunning) {
        $procs = Get-ServerProcesses
        $pids = ($procs | ForEach-Object { $_.ProcessId }) -join ", "
        Write-Host "Status: ON (PID: $pids)" -ForegroundColor Green
        Write-Host "URL:    $Url"
    } else {
        Write-Host "Status: OFF" -ForegroundColor Yellow
    }
}

switch ($Action) {
    "on" { Start-DailyDigest }
    "off" { Stop-DailyDigest }
    "status" { Show-Status }
    "toggle" {
        if (Test-ServerRunning) { Stop-DailyDigest } else { Start-DailyDigest }
    }
    "menu" {
        $running = Test-ServerRunning
        Write-Host ""
        Write-Host "Daily Digest Control" -ForegroundColor Cyan
        Write-Host "--------------------"
        Show-Status
        Write-Host ""
        if ($running) {
            Write-Host "[1] Turn OFF"
            Write-Host "[2] Open in browser ($Url)"
            Write-Host "[Q] Quit"
            $choice = Read-Host "Choose an option (press Enter to Turn OFF)"
            if ($choice -eq "" -or $choice -eq "1") {
                Stop-DailyDigest
            } elseif ($choice -eq "2") {
                Start-Process $Url
            }
        } else {
            Write-Host "[1] Turn ON"
            Write-Host "[2] Turn ON and open in browser"
            Write-Host "[Q] Quit"
            $choice = Read-Host "Choose an option (press Enter to Turn ON)"
            if ($choice -eq "" -or $choice -eq "1") {
                Start-DailyDigest
            } elseif ($choice -eq "2") {
                Start-DailyDigest
                Start-Process $Url
            }
        }
    }
}
