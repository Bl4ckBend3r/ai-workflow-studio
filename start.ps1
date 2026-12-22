[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8000,
    [switch]$Check,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$venv = Join-Path $root '.venv'
$scripts = Join-Path $venv 'Scripts'
$python = Join-Path $scripts 'python.exe'

function Assert-StudioPortAvailable {
    param([int]$RequestedPort)
    $socket = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $RequestedPort)
    try {
        $socket.Server.ExclusiveAddressUse = $true
        $socket.Start()
        return
    } catch [System.Net.Sockets.SocketException] {
        $reason = $_.Exception.SocketErrorCode
    } finally {
        $socket.Stop()
    }

    $owners = @(Get-NetTCPConnection -LocalPort $RequestedPort -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique)
    $ownerInfo = if ($owners.Count) { " (PID $($owners -join ', '))" } else { '' }
    $studio = $false
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$RequestedPort/api/health" -TimeoutSec 2 -UseBasicParsing
        $studio = $health.service -eq 'ai-workflow-studio'
        if (!$studio -and $health.status -eq 'ok' -and $health.version) {
            $schema = Invoke-RestMethod -Uri "http://127.0.0.1:$RequestedPort/openapi.json" -TimeoutSec 2 -UseBasicParsing
            $studio = $schema.info.title -eq 'AI Workflow Studio'
        }
    } catch {
        # The listener may not serve HTTP.
    }
    if ($studio) {
        throw "AI Workflow Studio juz dziala na http://127.0.0.1:$RequestedPort/$ownerInfo"
    }
    throw "Nie mozna zajac portu $RequestedPort$ownerInfo ($reason). Wybierz inny port przez -Port."
}

function Assert-NoOtherStudioBackend {
    param([string]$Interpreter, [switch]$InformOnly)
    $backends = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -match '\buvicorn\b.*\bbackend\.main:app\b' -and
            ($_.ExecutablePath -ieq $Interpreter -or
                $_.CommandLine -match ('(?i)^\s*"?'+[regex]::Escape($Interpreter)+'(?:"|\s)'))
        })
    if ($backends.Count) {
        $instances = foreach ($backend in $backends) {
            $usedPort = if ($backend.CommandLine -match '--port[ =]+(\d+)') { $Matches[1] } else { '8000' }
            "port $usedPort (PID $($backend.ProcessId))"
        }
        $message = "Backend tego projektu juz dziala: $($instances -join ', ')."
        if ($InformOnly) { Write-Warning $message }
        else { throw $message }
    }
}

if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Brak .venv\Scripts\python.exe. Wymagane jest istniejace srodowisko .venv.'
}

$environment = 'PATH','VIRTUAL_ENV','PYTHONHOME','STUDIO_API_PORT','STUDIO_FFMPEG_PATH',
    'STUDIO_FFPROBE_PATH','HYPERFRAMES_BROWSER_PATH','STUDIO_NODE_PATH','STUDIO_NPM_PATH'
$previous = @{}
foreach ($key in $environment) {
    $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}

Push-Location -LiteralPath $root
try {
    Assert-StudioPortAvailable $Port
    Assert-NoOtherStudioBackend $python -InformOnly:$Check

    # Activate for this invocation without depending on Activate.ps1 or changing execution policy.
    $env:VIRTUAL_ENV = $venv
    $env:PYTHONHOME = $null
    $env:PATH = "$scripts;$env:PATH"
    $env:STUDIO_API_PORT = [string]$Port
    $toolJson = & $python -m backend.tool_resolver
    if ($LASTEXITCODE -ne 0) { throw 'Nie udalo sie odczytac sciezek narzedzi.' }
    $tools = $toolJson | ConvertFrom-Json
    foreach ($entry in $tools.PSObject.Properties) {
        if ($entry.Value) { Write-Host "$($entry.Name): $($entry.Value)" }
        else { Write-Warning "Brak: $($entry.Name)" }
    }
    if ($Check) { return }

    if (!$SkipBuild) {
        if (!$tools.npm -or !$tools.node) { throw 'Kompilacja wymaga istniejacych Node.js i npm.' }
        if (!(Test-Path -LiteralPath (Join-Path $root 'frontend\node_modules\vite'))) {
            throw 'Brak frontend/node_modules. Uzyj istniejacego builda z -SkipBuild lub uzupelnij zaleznosci osobno.'
        }
    } elseif (!(Test-Path -LiteralPath (Join-Path $root 'frontend\dist\index.html') -PathType Leaf)) {
        throw 'Brak frontend/dist/index.html wymagany przez -SkipBuild.'
    }

    $overrides = @{
        ffmpeg = 'STUDIO_FFMPEG_PATH'; ffprobe = 'STUDIO_FFPROBE_PATH'
        chrome = 'HYPERFRAMES_BROWSER_PATH'; node = 'STUDIO_NODE_PATH'; npm = 'STUDIO_NPM_PATH'
    }
    foreach ($key in $overrides.Keys) {
        if ($tools.$key) { [Environment]::SetEnvironmentVariable($overrides[$key], $tools.$key, 'Process') }
    }
    $folders = @($scripts) + @($tools.PSObject.Properties | Where-Object Value |
        ForEach-Object { Split-Path -Parent $_.Value } | Select-Object -Unique)
    $env:PATH = ($folders -join ';') + ";$env:PATH"

    if (!$SkipBuild) {
        Push-Location -LiteralPath (Join-Path $root 'frontend')
        try {
            & $tools.npm run build
            if ($LASTEXITCODE -ne 0) { throw 'Kompilacja frontendu zakonczyla sie bledem.' }
        } finally { Pop-Location }
    }

    Assert-StudioPortAvailable $Port
    Assert-NoOtherStudioBackend $python
    Write-Host "AI Workflow Studio (GUI i API): http://127.0.0.1:$Port/"
    & $python -m uvicorn backend.main:app --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) { throw "Backend zakonczyl sie kodem $LASTEXITCODE." }
} finally {
    foreach ($key in $environment) {
        [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
    }
    Pop-Location
}
