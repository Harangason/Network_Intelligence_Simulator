# NIS Starter: kleines Startfenster mit Statusanzeige je Dienst (keine Konsole, keine Rohausgaben).
# Startet start-networkis.ps1 unsichtbar im Hintergrund und prueft die Dienste ueber ihre Adressen.
#Requires -Version 7
param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$Root = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $Root 'var\launcher'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$OutLog = Join-Path $LogDir 'launcher-start.out.log'
$ErrLog = Join-Path $LogDir 'launcher-start.err.log'

# --- Ports aus config\networkis.resources.json, sonst Standardwerte ---
$frontendPort = 13500; $backendPort = 15050; $metricsPort = 13502
try {
    $config = Get-Content -Raw -LiteralPath (Join-Path $Root 'config\networkis.resources.json') | ConvertFrom-Json
    if ($config.docker.frontend_port) { $frontendPort = [int]$config.docker.frontend_port }
    if ($config.docker.backend_port) { $backendPort = [int]$config.docker.backend_port }
    if ($config.docker.host_metrics_port) { $metricsPort = [int]$config.docker.host_metrics_port }
} catch { }

$services = @(
    @{ Name = 'Docker Engine'; Kind = 'docker' }
    @{ Name = 'KI-Dienst (Ollama)'; Kind = 'http'; Target = 'http://127.0.0.1:11436/api/tags'; Optional = $true }
    @{ Name = 'Host-Metriken'; Kind = 'http'; Target = "http://127.0.0.1:$metricsPort/health"; Optional = $true }
    # Das Backend meldet sich erst bereit, wenn auch die Datenbank erreichbar ist.
    @{ Name = 'Datenbank (PostgreSQL)'; Kind = 'http'; Target = "http://127.0.0.1:$backendPort/api/ready" }
    @{ Name = 'Backend'; Kind = 'http'; Target = "http://127.0.0.1:$backendPort/api/ready" }
    @{ Name = 'Oberfläche'; Kind = 'http'; Target = "http://127.0.0.1:$frontendPort/" }
)

function Test-Service($service) {
    if ($service.Kind -eq 'docker') {
        return (Test-Path '\\.\pipe\docker_engine') -or (Test-Path '\\.\pipe\dockerDesktopLinuxEngine')
    }
    try {
        $response = Invoke-WebRequest -Uri $service.Target -UseBasicParsing -TimeoutSec 2 -MaximumRedirection 0 -SkipHttpErrorCheck
        return $response.StatusCode -ge 200 -and $response.StatusCode -lt 400
    } catch { return $false }
}

# --- Fenster im NIS-Stil ---
$primary = [System.Drawing.Color]::FromArgb(63, 113, 21)
$muted = [System.Drawing.Color]::FromArgb(100, 116, 139)
$ok = [System.Drawing.Color]::FromArgb(22, 163, 74)
$bad = [System.Drawing.Color]::FromArgb(220, 38, 38)
$font = [System.Drawing.Font]::new('Segoe UI', 9.5)

$rowsTop = 96; $rowHeight = 26
$detailTop = $rowsTop + $services.Count * $rowHeight + 4
$buttonTop = $detailTop + 48

$form = [System.Windows.Forms.Form]::new()
$form.Text = 'NIS'
$form.FormBorderStyle = 'FixedDialog'; $form.MaximizeBox = $false; $form.MinimizeBox = $true
$form.StartPosition = 'CenterScreen'; $form.ClientSize = [System.Drawing.Size]::new(440, $buttonTop + 66)
$form.BackColor = [System.Drawing.Color]::White; $form.Font = $font
try { $form.Icon = [System.Drawing.Icon]::new((Join-Path $PSScriptRoot 'nis.ico')) } catch { }

$title = [System.Windows.Forms.Label]::new()
$title.Text = 'NIS · Network Simulator'; $title.Font = [System.Drawing.Font]::new('Segoe UI Semibold', 13)
$title.SetBounds(20, 16, 400, 28); $form.Controls.Add($title)

$status = [System.Windows.Forms.Label]::new()
$status.Text = 'Wird gestartet …'; $status.ForeColor = $muted
$status.SetBounds(20, 46, 400, 20); $form.Controls.Add($status)

$progress = [System.Windows.Forms.ProgressBar]::new()
$progress.SetBounds(20, 72, 400, 8); $progress.Style = 'Continuous'; $progress.Maximum = $services.Count
$form.Controls.Add($progress)

$rows = @()
$y = $rowsTop
foreach ($service in $services) {
    $mark = [System.Windows.Forms.Label]::new(); $mark.SetBounds(20, $y, 24, 22); $mark.Font = [System.Drawing.Font]::new('Segoe UI Symbol', 10)
    $name = [System.Windows.Forms.Label]::new(); $name.SetBounds(46, $y, 230, 22); $name.Text = $service.Name
    $state = [System.Windows.Forms.Label]::new(); $state.SetBounds(280, $y, 140, 22); $state.TextAlign = 'TopRight'; $state.ForeColor = $muted
    $form.Controls.AddRange(@($mark, $name, $state)); $rows += , @($mark, $state); $y += $rowHeight
}

$detail = [System.Windows.Forms.Label]::new()
$detail.SetBounds(20, $detailTop, 400, 40); $detail.ForeColor = $bad; $form.Controls.Add($detail)

$openButton = [System.Windows.Forms.Button]::new(); $openButton.Text = 'Öffnen'; $openButton.Enabled = $false
$openButton.SetBounds(214, $buttonTop, 100, 30); $openButton.FlatStyle = 'Flat'; $openButton.BackColor = $primary; $openButton.ForeColor = [System.Drawing.Color]::White
$closeButton = [System.Windows.Forms.Button]::new(); $closeButton.Text = 'Schließen'; $closeButton.SetBounds(320, $buttonTop, 100, 30)
$logButton = [System.Windows.Forms.Button]::new(); $logButton.Text = 'Protokoll öffnen'; $logButton.SetBounds(20, $buttonTop, 130, 30); $logButton.Visible = $false
$form.Controls.AddRange(@($openButton, $closeButton, $logButton))

# Version und Update-Stand (scripts\app_update.py, siehe AGENTS.md „Versionierung und Updates“)
$versionLabel = [System.Windows.Forms.Label]::new(); $versionLabel.SetBounds(20, $buttonTop + 40, 400, 20)
$versionLabel.ForeColor = $muted; $versionLabel.Font = [System.Drawing.Font]::new('Segoe UI', 8.5); $versionLabel.AutoEllipsis = $true
$form.Controls.Add($versionLabel)
. (Join-Path $PSScriptRoot 'app-update.ps1')

$frontendUrl = "http://localhost:$frontendPort"
function Open-NisWindow {
    # Wie ein eigenes Programm: NIS im Anwendungsfenster von Edge bzw. Chrome (ohne Adressleiste und Tabs).
    $browsers = @(
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
    ) | Where-Object { $_ -and (Test-Path $_) }
    if ($browsers) { Start-Process -FilePath $browsers[0] -ArgumentList @("--app=$frontendUrl", '--window-size=1600,1000') }
    else { Start-Process $frontendUrl }
}
$openButton.Add_Click({ Open-NisWindow })
$closeButton.Add_Click({ $form.Close() })
$logButton.Add_Click({ $file = if ((Test-Path $ErrLog) -and (Get-Item $ErrLog).Length) { $ErrLog } else { $OutLog }; Start-Process notepad.exe -ArgumentList "`"$file`"" })

function Set-Row([int]$index, [string]$state) {
    $mark, $label = $rows[$index]
    switch ($state) {
        'ok' { $mark.Text = '✔'; $mark.ForeColor = $ok; $label.Text = 'bereit'; $label.ForeColor = $ok }
        'down' { $mark.Text = '○'; $mark.ForeColor = $muted; $label.Text = 'wird gestartet …'; $label.ForeColor = $muted }
        'fail' { $mark.Text = '✖'; $mark.ForeColor = $bad; $label.Text = 'nicht erreichbar'; $label.ForeColor = $bad }
        'skip' { $mark.Text = '–'; $mark.ForeColor = $muted; $label.Text = 'nicht aktiv (optional)'; $label.ForeColor = $muted }
        default { $mark.Text = '○'; $mark.ForeColor = $muted; $label.Text = 'warten …'; $label.ForeColor = $muted }
    }
}
for ($i = 0; $i -lt $services.Count; $i++) { Set-Row $i 'wait' }

# --- Start unsichtbar im Hintergrund (nach der Update-Pruefung) ---
$pwsh = (Get-Process -Id $PID).Path
$script:start = $null
$script:startedAt = Get-Date
$script:exitedAt = $null
$script:openedBrowser = $false
$graceSeconds = 180   # so lange nach Ende des Startskripts auf Container warten

function Start-NisMain {
    Remove-Item -LiteralPath $OutLog, $ErrLog -ErrorAction SilentlyContinue
    $startScript = (Join-Path $Root 'start-networkis.ps1').Replace("'", "''")
    $command = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; `$ErrorActionPreference='Continue'; " +
        "try { & '$startScript' *> '$($OutLog.Replace("'", "''"))'; exit `$LASTEXITCODE } " +
        "catch { `$_.Exception.Message | Set-Content -Encoding utf8 -LiteralPath '$($ErrLog.Replace("'", "''"))'; exit 1 }"
    $script:start = Start-Process -FilePath $pwsh -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
        -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $command)
    $null = $script:start.Handle  # Prozess-Handle halten, damit der Exitcode spaeter lesbar ist
    $script:startedAt = Get-Date
    $status.Text = 'Wird gestartet …'
    $timer.Start()
}

function Get-ReadableError {
    # Letzte verstaendliche Fehlermeldung aus dem Protokoll, ohne JSON-, Pfad- oder Stack-Zeilen.
    $lines = @()
    foreach ($file in @($OutLog, $ErrLog)) { if (Test-Path $file) { $lines += Get-Content -LiteralPath $file -Tail 80 -Encoding utf8 -ErrorAction SilentlyContinue } }
    $candidate = $lines | Select-Object -Last 80 | Where-Object { $_ -and $_.Trim() -and $_ -notmatch '^\s*[\{\[]' -and $_ -notmatch '^\s*(At |In |\+|CategoryInfo|FullyQualifiedErrorId|~)' } |
        Where-Object { $_ -match '(nicht|fehl|Fehler|error|exception|timeout|kein)' } | Select-Object -Last 1
    if (-not $candidate -and (Test-Path $ErrLog)) { $candidate = Get-Content -LiteralPath $ErrLog -Encoding utf8 -ErrorAction SilentlyContinue | Where-Object { $_.Trim() } | Select-Object -Last 1 }
    if (-not $candidate) { return 'Der Start wurde abgebrochen. Details stehen im Protokoll.' }
    $text = ($candidate -replace '^\s*(Write-Error:|Exception:|ERROR:?)\s*', '' -replace "\uFFFD", '').Trim()
    if ($text.Length -gt 160) { $text = $text.Substring(0, 157) + '…' }
    return $text
}

$timer = [System.Windows.Forms.Timer]::new(); $timer.Interval = 1000
$timer.Add_Tick({
    $start = $script:start; $startedAt = $script:startedAt
    if ($start.HasExited -and -not $script:exitedAt) { $script:exitedAt = Get-Date }
    $failed = $start.HasExited -and $start.ExitCode -ne 0
    $timedOut = $script:exitedAt -and ((Get-Date) - $script:exitedAt).TotalSeconds -gt $graceSeconds

    $readyCount = 0; $requiredMissing = 0
    for ($i = 0; $i -lt $services.Count; $i++) {
        $service = $services[$i]
        if (Test-Service $service) { $state = 'ok'; $readyCount++ }
        elseif ($service.Optional -and $start.HasExited) { $state = 'skip'; $readyCount++ }
        elseif ($service.Optional) { $state = 'down' }
        elseif ($failed -or $timedOut) { $state = 'fail'; $requiredMissing++ }
        else { $state = 'down'; $requiredMissing++ }
        Set-Row $i $state
    }
    $progress.Value = [Math]::Min($progress.Maximum, $readyCount)
    $elapsed = [int]((Get-Date) - $startedAt).TotalSeconds

    if ($requiredMissing -eq 0) {
        $timer.Stop(); $status.Text = "NIS ist bereit · gestartet in $elapsed s"; $status.ForeColor = $ok
        $openButton.Enabled = $true; $form.AcceptButton = $openButton
        if (-not $NoBrowser -and -not $script:openedBrowser) {
            $script:openedBrowser = $true; Open-NisWindow
            # Startfenster schliesst sich kurz nach dem Oeffnen von selbst, wie ein Begruessungsbildschirm.
            $script:closer = [System.Windows.Forms.Timer]::new(); $script:closer.Interval = 2500
            $script:closer.Add_Tick({ $script:closer.Stop(); $form.Close() }); $script:closer.Start()
        }
        return
    }
    if ($failed -or $timedOut) {
        $timer.Stop(); $logButton.Visible = $true
        $status.Text = 'Start fehlgeschlagen'; $status.ForeColor = $bad
        $detail.Text = if ($failed) { Get-ReadableError } else { 'NIS antwortet nicht. Details stehen im Protokoll.' }
        return
    }
    $status.Text = "Dienste werden gestartet … $readyCount von $($services.Count) bereit · $elapsed s"
})
# Erst Version pruefen und ggf. Update einspielen (Release-Gate und Bereitstellung wie in AGENTS.md), dann starten.
$form.Add_Shown({
    Start-AppUpdatePhase -Root $Root -VersionLabel $versionLabel -StatusLabel $status -OnDone { Start-NisMain } `
        -DeployArgs @('"scripts\release-and-deploy.py"') -DeployLabel 'Update wird geprüft und bereitgestellt (Release-Gate)'
})
$form.Add_FormClosing({ $timer.Stop(); if ($script:AppUpdateTimer) { $script:AppUpdateTimer.Stop() } })
[void]$form.ShowDialog()
