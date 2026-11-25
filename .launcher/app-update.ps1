# Versions- und Update-Schritt fuer den Starter (gemeinsam fuer EIP und NIS).
# Ruft scripts\app_update.py unsichtbar auf, zeigt den Fortschritt im Startfenster und startet
# danach den eigentlichen Start ($OnDone). Lokale Arbeit wird nie verworfen: eingespielt wird nur,
# wenn GitHub eine hoehere VERSION hat und der Arbeitsordner sauber und nicht voraus ist.

function Get-AppVersionText([string]$Root) {
    try { $text = (Get-Content -Raw -LiteralPath (Join-Path $Root 'VERSION') -ErrorAction Stop).Trim() } catch { $text = '' }
    if ($text -match '^\d+\.\d+\.\d+') { return $text } else { return 'unbekannt' }
}

function Get-AppUpdatePython([string]$Root) {
    $venv = Join-Path $Root '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $venv) { return @{ Path = $venv; Args = @() } }
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) { return @{ Path = $py.Source; Args = @('-3') } }
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python -and $python.Source -notmatch 'WindowsApps') { return @{ Path = $python.Source; Args = @() } }
    return $null
}

function Start-AppUpdatePhase {
    param(
        [Parameter(Mandatory)][string]$Root,
        [Parameter(Mandatory)][System.Windows.Forms.Label]$VersionLabel,
        [Parameter(Mandatory)][System.Windows.Forms.Label]$StatusLabel,
        [Parameter(Mandatory)][scriptblock]$OnDone,
        [string[]]$DeployArgs = @(),      # Bereitstellung nach einem Update (relativ zum Projekt, mit Python ausgefuehrt)
        [string]$DeployLabel = 'Update wird bereitgestellt',
        [int]$CheckTimeoutSeconds = 90
    )
    $script:AppUpdateRoot = $Root
    $script:AppUpdateDone = $OnDone
    $script:AppUpdateVersionLabel = $VersionLabel
    $script:AppUpdateStatusLabel = $StatusLabel
    $script:AppUpdateDeployLabel = $DeployLabel
    $script:AppUpdateTimeout = $CheckTimeoutSeconds
    $script:AppUpdateDir = Join-Path $Root 'var\update'
    New-Item -ItemType Directory -Force -Path $script:AppUpdateDir | Out-Null
    $script:AppUpdateOut = Join-Path $script:AppUpdateDir 'launcher-check.json'
    Remove-Item -LiteralPath $script:AppUpdateOut -ErrorAction SilentlyContinue
    $VersionLabel.Text = "Version $(Get-AppVersionText $Root)"

    $python = Get-AppUpdatePython $Root
    if (-not $python -or -not (Test-Path -LiteralPath (Join-Path $Root 'scripts\app_update.py'))) {
        $VersionLabel.Text += ' · ohne Update-Prüfung'
        & $OnDone
        return
    }
    $arguments = @($python.Args) + @('"scripts\app_update.py"', 'launch', '--state-dir', 'var/update')
    if ($DeployArgs.Count) { $arguments += @('--deploy', ('"{0}"' -f $python.Path)) + @($python.Args) + $DeployArgs }
    $StatusLabel.Text = 'Auf neue Version prüfen …'
    $script:AppUpdateStarted = Get-Date
    $script:AppUpdateProcess = Start-Process -FilePath $python.Path -ArgumentList $arguments -WorkingDirectory $Root `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $script:AppUpdateOut -RedirectStandardError (Join-Path $script:AppUpdateDir 'launcher-check.err.log')
    $null = $script:AppUpdateProcess.Handle
    $script:AppUpdateTimer = [System.Windows.Forms.Timer]::new(); $script:AppUpdateTimer.Interval = 1000
    $script:AppUpdateTimer.Add_Tick({ Step-AppUpdatePhase })
    $script:AppUpdateTimer.Start()
}

function Step-AppUpdatePhase {
    $elapsed = [int]((Get-Date) - $script:AppUpdateStarted).TotalSeconds
    $deployLog = Join-Path $script:AppUpdateDir 'update-deploy.log'
    $deploying = (Test-Path -LiteralPath $deployLog) -and ((Get-Item -LiteralPath $deployLog).LastWriteTime -gt $script:AppUpdateStarted)
    if (-not $script:AppUpdateProcess.HasExited) {
        if ($deploying) {
            $script:AppUpdateStatusLabel.Text = "$($script:AppUpdateDeployLabel) … $([int]($elapsed / 60)) min $($elapsed % 60) s"
        } elseif ($elapsed -gt $script:AppUpdateTimeout) {
            # Pruefung haengt (z. B. Netz): abbrechen, solange noch nichts eingespielt wird.
            try { $script:AppUpdateProcess.Kill() } catch { }
            Complete-AppUpdatePhase -Short 'Prüfung abgebrochen (Zeitlimit)'
        } else {
            $script:AppUpdateStatusLabel.Text = "Auf neue Version prüfen … $elapsed s"
        }
        return
    }
    $state = $null
    try { $state = Get-Content -Raw -LiteralPath $script:AppUpdateOut -Encoding utf8 | ConvertFrom-Json } catch { }
    if (-not $state) { Complete-AppUpdatePhase -Short 'Prüfung fehlgeschlagen'; return }
    Complete-AppUpdatePhase -Short ([string]$state.short) -Reason ([string]$state.reason)
}

function Complete-AppUpdatePhase([string]$Short, [string]$Reason = '') {
    if ($script:AppUpdateTimer) { $script:AppUpdateTimer.Stop() }
    $text = "Version $(Get-AppVersionText $script:AppUpdateRoot)"
    if ($Short) { $text += " · $Short" }
    $script:AppUpdateVersionLabel.Text = $text
    if ($Reason -and $Reason -ne $Short) {
        try {
            $tip = [System.Windows.Forms.ToolTip]::new()
            $tip.SetToolTip($script:AppUpdateVersionLabel, $Reason)
        } catch { }
    }
    $done = $script:AppUpdateDone
    $script:AppUpdateDone = $null
    if ($done) { & $done }
}
