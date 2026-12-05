<#
  NIS lokal beenden (Aus-Schalter der Oberflaeche).
  Die Oberflaeche legt var\control\shutdown-request.json ab; dieser Waechter auf dem Windows-Rechner stoppt dann.

  -Action watch    Laeuft unsichtbar neben NIS (von start-networkis.ps1 gestartet) und wartet auf einen Auftrag
  -Action stop     NetworkIS (Oberflaeche, Backend) und Windows-Hosttelemetrie stoppen; Datenbank laeuft weiter
  -Action stopall  Zusaetzlich die Datenbank NetworkIS-db; die KI-Schicht ai-core nur, wenn EIP nicht laeuft
  Daten (Volumes) bleiben in allen Faellen unveraendert.
#>
param([ValidateSet('watch','stop','stopall')][string]$Action = 'watch')

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Config = Get-Content -LiteralPath (Join-Path $Root 'config\networkis.resources.json') -Raw | ConvertFrom-Json
$Docker = [string]$Config.paths.docker_cli
if (-not $Docker -or -not (Test-Path -LiteralPath $Docker -ErrorAction SilentlyContinue)) {
  $Docker = (Get-Command docker -ErrorAction SilentlyContinue).Source
}
if (-not $Docker) { throw 'Docker CLI wurde nicht gefunden.' }

$Control = Join-Path $Root 'var\control'
$Request = Join-Path $Control 'shutdown-request.json'
$LogDir = Join-Path $Root 'var\launcher'
$LogFile = Join-Path $LogDir 'nis-shutdown.log'
$AppContainer = 'NetworkIS'
$DbContainer = 'NetworkIS-db'
$AiContainers = @('ai-core-ollama-1', 'ai-core-ollama-decision-1', 'ai-core-ai-gateway-1')
$null = New-Item -ItemType Directory -Force -Path $Control, $LogDir

function Write-Log([string]$Text) {
  $line = '{0} {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Text
  Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8
  Write-Host $Text
}

# Docker schreibt Hinweise nach stderr; das darf (auch in Windows PowerShell 5.1) nicht abbrechen.
function Invoke-DockerQuiet([string[]]$Arguments) {
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $output = & $Docker @Arguments 2>$null
    return [pscustomobject]@{ Code = $LASTEXITCODE; Output = @($output) }
  } finally {
    $ErrorActionPreference = $previous
  }
}

function Test-ContainerRunning([string]$Name) {
  $result = Invoke-DockerQuiet @('ps', '-q', '--filter', "name=^/$Name$")
  return ($result.Code -eq 0 -and @($result.Output | Where-Object { $_ }).Count -gt 0)
}

function Test-EipRunning {
  $result = Invoke-DockerQuiet @('ps', '-q', '--filter', 'label=com.docker.compose.project=eip')
  return ($result.Code -eq 0 -and @($result.Output | Where-Object { $_ }).Count -gt 0)
}

function Stop-NamedContainer([string]$Name, [int]$Seconds) {
  $state = Invoke-DockerQuiet @('inspect', '-f', '{{.State.Status}}', $Name)
  if ($state.Code -ne 0) { Write-Log "$Name fehlt - uebersprungen."; return }
  $status = [string]($state.Output | Select-Object -First 1)
  if ($status -ne 'running' -and $status -ne 'restarting') { return }
  Write-Log "Stoppe $Name"
  $stop = Invoke-DockerQuiet @('stop', '-t', [string]$Seconds, $Name)
  if ($stop.Code -ne 0) { Write-Log "Stoppen von $Name fehlgeschlagen (Exit $($stop.Code))." }
}

function Stop-HostMetrics {
  $processes = @(Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like '*host_metrics_bridge.py*' })
  foreach ($process in $processes) {
    Write-Log "Stoppe Windows-Hosttelemetrie (PID $($process.ProcessId))"
    Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
  }
}

switch ($Action) {
  'stop' {
    Write-Log 'Beende NIS (Datenbank und KI-Schicht laufen weiter) ...'
    Stop-NamedContainer $AppContainer 30
    Stop-HostMetrics
    Write-Log 'NIS ist beendet.'
  }
  'stopall' {
    Write-Log 'Beende NIS vollstaendig (Anwendung und Datenbank) ...'
    Stop-NamedContainer $AppContainer 30
    Stop-HostMetrics
    Stop-NamedContainer $DbContainer 60
    # ai-core wird mit EIP geteilt: nur stoppen, wenn EIP nicht mehr laeuft.
    if (Test-EipRunning) {
      Write-Log 'KI-Schicht (ai-core) laeuft weiter, weil EIP sie nutzt.'
    } else {
      foreach ($name in $AiContainers) { Stop-NamedContainer $name 30 }
    }
    Write-Log 'NIS ist vollstaendig beendet.'
  }
  'watch' {
    $mutex = New-Object System.Threading.Mutex($false, 'Local\NIS-Local-Shutdown-Watcher')
    if (-not $mutex.WaitOne(0)) { return }
    try {
      Start-Sleep -Seconds 5
      while ($true) {
        if (Test-Path -LiteralPath $Request) {
          $info = $null
          try { $info = Get-Content -LiteralPath $Request -Raw | ConvertFrom-Json } catch { $info = $null }
          Remove-Item -LiteralPath $Request -Force -ErrorAction SilentlyContinue
          $full = [bool]($info -and $info.mode -ceq 'full')
          if ($full) { Write-Log 'Vollstaendiges Beenden ueber die Oberflaeche angefordert.' } else { Write-Log 'Beenden ueber die Oberflaeche angefordert.' }
          Start-Sleep -Seconds 2
          if ($full) { & $PSCommandPath -Action stopall } else { & $PSCommandPath -Action stop }
          return
        }
        if (-not (Test-ContainerRunning $AppContainer)) { return }
        Start-Sleep -Seconds 3
      }
    } finally {
      $mutex.ReleaseMutex()
      $mutex.Dispose()
    }
  }
}
