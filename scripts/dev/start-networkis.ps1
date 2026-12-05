param([string]$ReleaseReceipt)

$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ConfigFile = Join-Path $Root "config\networkis.resources.json"
if (-not (Test-Path -LiteralPath $ConfigFile)) {
  throw "Config nicht gefunden: $ConfigFile"
}

$Config = Get-Content -LiteralPath $ConfigFile -Raw | ConvertFrom-Json
$ComposeFile = Join-Path $Root $Config.docker.compose_file
$GpuComposeFile = if ($Config.docker.gpu_compose_file) { Join-Path $Root $Config.docker.gpu_compose_file } else { $null }
$Docker = [string]$Config.paths.docker_cli
$Compose = [string]$Config.paths.docker_compose
$DockerDesktop = [string]$Config.paths.docker_desktop
$FrontendPort = [int]$Config.docker.frontend_port
$BackendPort = [int]$Config.docker.backend_port
$HostMetricsPort = if ($Config.docker.host_metrics_port) { [int]$Config.docker.host_metrics_port } else { 13502 }
$DockerDiag = Join-Path $env:TEMP "networkis-docker-info.log"

function Test-ReadablePath($Path) {
  try {
    return [bool](Test-Path -LiteralPath $Path)
  } catch {
    return $true
  }
}


if (-not (Test-ReadablePath $Docker)) {
  $Docker = (Get-Command docker -ErrorAction SilentlyContinue).Source
}
if (-not $Docker) {
  throw "Docker CLI wurde nicht gefunden."
}
$ComposePrefix = @()
if (-not (Test-ReadablePath $Compose)) {
  # Kein eigenstaendiges Compose-Plugin am konfigurierten Pfad: "docker compose" verwenden.
  $PreviousErrorAction = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  & $Docker compose version *> $null
  $ComposeProbeExitCode = $LASTEXITCODE
  $ErrorActionPreference = $PreviousErrorAction
  if ($ComposeProbeExitCode -ne 0) {
    throw "Docker Compose wurde nicht gefunden: $Compose"
  }
  $Compose = $Docker
  $ComposePrefix = @("compose")
}

$env:AI_PROVIDER = [string]$Config.ai.active_provider
$env:LOCAL_AI_BASE_URL = [string]$Config.ai.providers.ollama.base_url_docker
$env:OLLAMA_OWNERSHIP_MODE = [string]$Config.ai.providers.ollama.ownership_mode
$env:LOCAL_AI_MODEL = [string]$Config.ai.providers.ollama.model
$env:LOCAL_AI_FAST_MODEL = [string]$Config.ai.providers.ollama.fast_model
$env:LOCAL_AI_API_KEY = [string]$Config.ai.providers.ollama.api_key
$env:CLOUD_ESCALATION = [string]$Config.ai.cloud_escalation
$env:NVIDIA_AI_MODEL = [string]$Config.ai.providers.nvidia.model
$env:OLLAMA_MODELS = [string]$Config.paths.ollama_models
$env:OLLAMA_CONTEXT_LENGTH = [string]$Config.resources.ollama_context_length
$env:OLLAMA_KEEP_ALIVE = [string]$Config.resources.ollama_keep_alive
$env:OLLAMA_FAST_KEEP_ALIVE = [string]$Config.resources.ollama_fast_keep_alive
$env:NUMERIC_ACCELERATOR = [string]$Config.resources.numeric_accelerator
$env:NUMERIC_ACCELERATOR_MIN_ITEMS = [string]$Config.resources.numeric_accelerator_min_items
$env:WAITRESS_THREADS = [string]$Config.resources.waitress_threads
$env:SIMULATION_EXECUTOR = [string]$Config.resources.simulation_executor
$env:SIMULATION_WORKERS = [string]$Config.resources.simulation_workers
$env:NETWORKIS_SERVICE_RESTARTS = [string]$Config.resources.service_restarts
$NumericThreads = [string]$Config.resources.numeric_threads
$env:OMP_NUM_THREADS = $NumericThreads
$env:OPENBLAS_NUM_THREADS = $NumericThreads
$env:MKL_NUM_THREADS = $NumericThreads
$env:NUMEXPR_NUM_THREADS = $NumericThreads

function Wait-DockerEngine {
  # Docker schreibt bei gestoppter Engine nach stderr; das darf in Windows PowerShell 5.1 nicht abbrechen.
  $ErrorActionPreference = "Continue"
  & $Docker info *> $DockerDiag
  if ($LASTEXITCODE -eq 0) {
    return
  }

  if (Test-ReadablePath $DockerDesktop) {
    Write-Host "Docker Desktop wird gestartet..."
    Start-Process -FilePath $DockerDesktop -WindowStyle Hidden
  } else {
    throw "Docker laeuft nicht und Docker Desktop wurde nicht gefunden: $DockerDesktop"
  }

  Write-Host "Warte auf Docker Engine..."
  $ready = $false
  for ($i = 0; $i -lt 60; $i++) {
    & $Docker info *> $DockerDiag
    if ($LASTEXITCODE -eq 0) {
      $ready = $true
      break
    }
    Start-Sleep -Seconds 2
  }
  if (-not $ready) {
    Get-Content -LiteralPath $DockerDiag -ErrorAction SilentlyContinue
    throw "Docker Engine wurde nicht rechtzeitig bereit."
  }
}

Write-Host "Pruefe Docker Engine..."
Wait-DockerEngine
Write-Host "Docker Engine ist bereit."

$HostMetricsScript = Join-Path $Root "host_metrics_bridge.py"
$HostMetricsHealthUrl = "http://127.0.0.1:$HostMetricsPort/health"
$HostMetricsReady = $false
try {
  $HostMetricsReady = (Invoke-RestMethod -Uri $HostMetricsHealthUrl -TimeoutSec 1).ok -eq $true
} catch {}
if (-not $HostMetricsReady) {
  $HostPython = Join-Path $Root "backend\.venv\Scripts\python.exe"
  if (-not (Test-ReadablePath $HostPython)) {
    $HostPython = (Get-Command python -ErrorAction SilentlyContinue).Source
  }
  if (-not $HostPython) {
    throw "Python fuer die Windows-Hosttelemetrie wurde nicht gefunden."
  }
  Write-Host "Starte Windows-Hosttelemetrie..."
  $HostMetricsLog = Join-Path $env:TEMP "networkis-host-metrics.log"
  $HostMetricsErr = Join-Path $env:TEMP "networkis-host-metrics.err.log"
  Start-Process -FilePath $HostPython -ArgumentList @("`"$HostMetricsScript`"", "--port", $HostMetricsPort) -WorkingDirectory $Root -WindowStyle Hidden -RedirectStandardOutput $HostMetricsLog -RedirectStandardError $HostMetricsErr
  for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 250
    try {
      if ((Invoke-RestMethod -Uri $HostMetricsHealthUrl -TimeoutSec 1).ok -eq $true) {
        $HostMetricsReady = $true
        break
      }
    } catch {}
  }
}
if (-not $HostMetricsReady) {
  if ($HostMetricsErr -and (Test-Path -LiteralPath $HostMetricsErr)) {
    Write-Warning "Letzte Fehlerausgabe der Hosttelemetrie ($HostMetricsErr):"
    Get-Content -LiteralPath $HostMetricsErr -Tail 15 -ErrorAction SilentlyContinue | ForEach-Object { Write-Warning $_ }
  }
  throw "Windows-Hosttelemetrie ist auf Port $HostMetricsPort nicht erreichbar."
}
$env:NETWORKIS_HOST_METRICS_URL = "http://host.docker.internal:$HostMetricsPort/metrics"
Write-Host "Windows-Hosttelemetrie ist bereit."

$OllamaOwnershipMode = [string]$Config.ai.providers.ollama.ownership_mode
if ($OllamaOwnershipMode -cne "shared_external") { throw "NIS Ollama muss als shared_external konfiguriert sein." }
if ([string]$Config.ai.providers.ollama.base_url_windows -cne 'http://127.0.0.1:11436/v1' -or [string]$Config.ai.providers.ollama.base_url_docker -cne 'http://host.docker.internal:11436/v1') { throw 'NIS Ollama-Endpunkte muessen auf Port 11436 zeigen.' }
$OllamaDualPortScript = [string]$Config.paths.ollama_dual_port_script
if (-not (Test-Path -LiteralPath $OllamaDualPortScript -PathType Leaf)) { throw "EIP Ollama Dual-Port Startskript fehlt: $OllamaDualPortScript" }
$AdapterHost = (Get-Command pwsh.exe -ErrorAction SilentlyContinue).Source
if (-not $AdapterHost) { throw 'PowerShell 7 fuer den EIP Ollama Dual-Port Adapter fehlt.' }
Write-Host "Pruefe EIP Ollama Dual-Port Adapter..."
$AdapterOutput = @(& $AdapterHost -NoProfile -ExecutionPolicy Bypass -File $OllamaDualPortScript -Action Ensure)
$AdapterExitCode = $LASTEXITCODE
if ($AdapterExitCode -ne 0) { throw "EIP Ollama Dual-Port Adapter schlug fehl (Exit $AdapterExitCode)." }
if ($AdapterOutput.Count -ne 1) { throw 'EIP Ollama Dual-Port Adapter lieferte keine eindeutige Statuszeile.' }
$AdapterStatus = [string]$AdapterOutput[0] | ConvertFrom-Json
function Test-NisOllamaAdapterStatus {
  param($Status)
  if ($null -eq $Status -or $Status.schema -isnot [string] -or
      $Status.schema -cne 'EIP_OLLAMA_DUAL_PORT_STATUS_V1' -or
      $Status.healthy -isnot [bool] -or $Status.healthy -ne $true -or
      $Status.upstream -isnot [string] -or
      ($null -ne $Status.mode -and $Status.mode -isnot [string]) -or
      $null -eq $Status.processId -or
      $Status.processId.GetType().FullName -cnotin @('System.Byte','System.SByte','System.Int16','System.UInt16','System.Int32','System.UInt32','System.Int64','System.UInt64') -or
      $Status.listeners -isnot [array]) { return $false }
  foreach ($listener in $Status.listeners) {
    if ($listener -isnot [string]) { return $false }
  }
  $mode = [string]$Status.mode
  if ($mode -ceq 'ai-core') {
    return ($Status.upstream -ceq 'ai-core-ai-gateway-1' -and $Status.processId -eq 0 -and
      $Status.listeners.Count -eq 1 -and $Status.listeners[0] -ceq '127.0.0.1:11436')
  }
  if ($mode -cne '') { return $false }
  $required = @('127.0.0.1:11435', '127.0.0.1:11436')
  return ($Status.upstream -ceq '127.0.0.1:11434' -and $Status.processId -gt 0 -and
    @($required | Where-Object { $_ -cnotin $Status.listeners }).Count -eq 0)
}
if (-not (Test-NisOllamaAdapterStatus $AdapterStatus)) { throw 'EIP Ollama Dual-Port Adapter ist nicht nachweislich bereit.' }
Write-Host "EIP Ollama Adapter ist fuer NIS bereit."


$networkisRunning = (& $Docker ps --filter "name=^/NetworkIS$" --format "{{.Names}}") -contains "NetworkIS"
if (-not $networkisRunning) {
  foreach ($Port in @($FrontendPort, $BackendPort)) {
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
      throw "Port $Port ist bereits belegt. NetworkIS wird nicht gestartet."
    }
  }
}

Write-Host "Starte NetworkIS inklusive Engineering-Datenbank..."
# Steuerordner fuer den Aus-Schalter der Oberflaeche; ein alter Auftrag darf den neuen Start nicht beenden.
$ControlDir = Join-Path $Root "var\control"
$null = New-Item -ItemType Directory -Force -Path $ControlDir
Remove-Item -LiteralPath (Join-Path $ControlDir "shutdown-request.json") -Force -ErrorAction SilentlyContinue
Push-Location $Root
try {
  $ComposeArguments = @("-f", $ComposeFile)
  $PreviousErrorAction = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $GpuRuntimeAvailable = ((& $Docker info --format "{{json .Runtimes}}" 2>$null) -match '"nvidia"')
  $ErrorActionPreference = $PreviousErrorAction
  if ($GpuRuntimeAvailable -and $GpuComposeFile -and (Test-ReadablePath $GpuComposeFile)) {
    $ComposeArguments += @("-f", $GpuComposeFile)
    Write-Host "CUDA-Rechenpfad wird für NetworkIS aktiviert."
  } else {
    $env:NUMERIC_ACCELERATOR = "cpu"
    Write-Host "Keine Docker-CUDA-Runtime verfügbar; CPU-Fallback bleibt aktiv."
  }
  if ($ReleaseReceipt) {
    $ReleasePython = Join-Path $Root "backend\.venv\Scripts\python.exe"
    if (-not (Test-ReadablePath $ReleasePython)) {
      $ReleasePython = (Get-Command python -ErrorAction SilentlyContinue).Source
    }
    if (-not $ReleasePython) { throw "Python fuer die Release-Pruefung wurde nicht gefunden." }
    $DeployArguments = @((Join-Path $Root "scripts\deploy-verified-release.py"), $ReleaseReceipt)
    foreach ($ComposePath in @($ComposeFile, $(if ($GpuRuntimeAvailable) { $GpuComposeFile }))) {
      if ($ComposePath -and (Test-ReadablePath $ComposePath)) { $DeployArguments += @("--compose", $ComposePath) }
    }
    & $ReleasePython @DeployArguments
  } else {
    # A restart reuses the exact installed artifact. Source edits enter production
    # only through a successful disposable release gate and its image receipt.
    $PreviousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $InstalledImage = (& $Docker inspect NetworkIS --format "{{.Image}}" 2>$null)
    $InspectExitCode = $LASTEXITCODE
    $ErrorActionPreference = $PreviousErrorAction
    if ($InspectExitCode -ne 0 -or -not $InstalledImage -or $InstalledImage -notmatch '^sha256:[a-f0-9]{64}$') {
      throw "Kein installiertes NetworkIS-Image gefunden. Zuerst scripts/run-release-gate.py ausfuehren, danach start-networkis.ps1 -ReleaseReceipt <receipt.json>."
    }
    $env:NETWORKIS_RELEASE_IMAGE = $InstalledImage
    & $Compose @ComposePrefix @ComposeArguments up -d --no-build
  }
  if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
  }
} finally {
  Pop-Location
}

# Waechter fuer den Aus-Schalter der Oberflaeche (laeuft hoechstens einmal, endet mit NetworkIS).
$ShutdownWatcher = Join-Path $PSScriptRoot "nis-runtime-control.ps1"
Start-Process -FilePath (Get-Process -Id $PID).Path -WindowStyle Hidden -WorkingDirectory $Root -ArgumentList @(
  "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", ('"{0}"' -f $ShutdownWatcher), "-Action", "watch") | Out-Null

Write-Host ""
Write-Host "NetworkIS laeuft unter:"
Write-Host "  http://127.0.0.1:$FrontendPort"
Write-Host "  http://192.168.178.10:$FrontendPort"
Write-Host ""
Write-Host "Logs:"
Write-Host "  docker logs -f NetworkIS"
