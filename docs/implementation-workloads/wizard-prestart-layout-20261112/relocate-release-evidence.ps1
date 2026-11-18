$ErrorActionPreference = 'Stop'
$WorkspaceRoot = 'I:\PycharmProjects\My_first_Network_Simulator'
$SourcePath = [IO.Path]::GetFullPath((Join-Path $WorkspaceRoot 'backend\test-output\release-gates'))
$ArchivePath = [IO.Path]::GetFullPath('F:\CodexOrdner\NIS-Archive\release-gates')
$StagingPath = [IO.Path]::GetFullPath((Join-Path $WorkspaceRoot 'backend\test-output\release-gates-migration-20261112'))
$EvidencePath = Join-Path $WorkspaceRoot 'docs\implementation-workloads\wizard-prestart-layout-20261112'
if ($SourcePath -ne 'I:\PycharmProjects\My_first_Network_Simulator\backend\test-output\release-gates' -or
    $StagingPath -ne 'I:\PycharmProjects\My_first_Network_Simulator\backend\test-output\release-gates-migration-20261112' -or
    $ArchivePath -ne 'F:\CodexOrdner\NIS-Archive\release-gates') { throw 'Unexpected absolute target.' }
if ((Test-Path -LiteralPath $StagingPath) -or ((Test-Path -LiteralPath $ArchivePath) -and @(Get-ChildItem -LiteralPath $ArchivePath -Force).Count)) { throw 'Nonempty destination already exists; inspect before resuming.' }
if ((Get-Item -LiteralPath $SourcePath).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Source already links elsewhere.' }
New-Item -ItemType Directory -Path $ArchivePath -Force | Out-Null
$GateLockStream = [IO.File]::Open((Join-Path $SourcePath '.gate.lock'), 'Open', 'ReadWrite', 'ReadWrite')
$GateLockStream.Lock(0, 1)
try {
    $Items = @(Get-ChildItem -LiteralPath $SourcePath -Recurse -Force)
    $Links = @($Items | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint })
    foreach ($Link in $Links) {
        if ($Link.LinkType -ne 'Junction' -or -not ([string]$Link.Target).StartsWith('F:\CodexOrdner\visualizations\') -or -not (Test-Path -LiteralPath $Link.Target)) { throw 'Unreviewed nested link.' }
    }
    $Links | Select-Object FullName, Target, LinkType | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $EvidencePath 'release-evidence-existing-junctions.json') -Encoding utf8
    $Files = @($Items | Where-Object { -not $_.PSIsContainer -and $_.Name -ne '.gate.lock' })
    $ManifestPath = Join-Path $EvidencePath 'release-evidence-file-manifest.json'
    if (Test-Path -LiteralPath $ManifestPath) {
        $Manifest = @(Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json)
        if ($Manifest.Count -ne $Files.Count) { throw 'Source file set changed since hashing.' }
    } else {
        $Manifest = @($Files | ForEach-Object {
            [PSCustomObject]@{ path = $_.FullName.Substring($SourcePath.Length + 1); bytes = $_.Length; sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash }
        })
        $Manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $ManifestPath -Encoding utf8
    }
    $CopyLogPath = Join-Path $EvidencePath 'release-evidence-copy.log'
    & robocopy $SourcePath $ArchivePath /E /COPY:DAT /DCOPY:DAT /R:1 /W:1 /XJ /XF .gate.lock /NFL /NDL /NP "/LOG:$CopyLogPath"
    if ($LASTEXITCODE -gt 7) { throw "Robocopy failed: $LASTEXITCODE" }
    foreach ($Link in $Links) {
        $CopiedLink = Join-Path $ArchivePath $Link.FullName.Substring($SourcePath.Length + 1)
        New-Item -ItemType Junction -Path $CopiedLink -Target $Link.Target | Out-Null
        if ((Get-Item -LiteralPath $CopiedLink).Target -ne $Link.Target) { throw 'Nested link changed.' }
    }
    foreach ($Entry in $Manifest) {
        $OriginalFile = Join-Path $SourcePath $Entry.path
        $CopiedFile = Join-Path $ArchivePath $Entry.path
        if ((Get-FileHash -LiteralPath $OriginalFile -Algorithm SHA256).Hash -ne $Entry.sha256 -or
            (Get-FileHash -LiteralPath $CopiedFile -Algorithm SHA256).Hash -ne $Entry.sha256 -or
            (Get-Item -LiteralPath $CopiedFile).Length -ne $Entry.bytes) { throw "Copy/source verification failed: $($Entry.path)" }
    }
    if (@(Get-ChildItem -LiteralPath $ArchivePath -Recurse -Force -File).Count -ne $Manifest.Count) { throw 'Archive file count differs.' }
} finally {
    $GateLockStream.Unlock(0, 1)
    $GateLockStream.Dispose()
}
Copy-Item -LiteralPath (Join-Path $SourcePath '.gate.lock') -Destination (Join-Path $ArchivePath '.gate.lock')
Move-Item -LiteralPath $SourcePath -Destination $StagingPath
try {
    New-Item -ItemType Junction -Path $SourcePath -Target $ArchivePath | Out-Null
    if ((Get-Item -LiteralPath $SourcePath).Target -ne $ArchivePath) { throw 'Junction target differs.' }
} catch {
    if (-not (Test-Path -LiteralPath $SourcePath)) { Move-Item -LiteralPath $StagingPath -Destination $SourcePath }
    throw
}
# The exact source duplicate is removed only after byte/hash verification and
# installation of the preserved canonical path. No image/container is removed.
if ([IO.Path]::GetFullPath($StagingPath) -ne 'I:\PycharmProjects\My_first_Network_Simulator\backend\test-output\release-gates-migration-20261112') { throw 'Deletion target changed.' }
foreach ($Link in $Links) {
    $StagedLink = Join-Path $StagingPath $Link.FullName.Substring($SourcePath.Length + 1)
    if ((Get-Item -LiteralPath $StagedLink).LinkType -ne 'Junction') { throw 'Staged link changed.' }
    Remove-Item -LiteralPath $StagedLink -Force
}
Remove-Item -LiteralPath $StagingPath -Recurse -Force
[PSCustomObject]@{ status = 'RELOCATED_VERIFIED'; source = $SourcePath; archive = $ArchivePath; files = $Manifest.Count; bytes = ($Manifest | Measure-Object bytes -Sum).Sum; source_free_bytes = (Get-PSDrive I).Free; authorization = 'User explicitly approved this exact archive relocation on 2026-11-12' } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $EvidencePath 'release-evidence-relocation.json') -Encoding utf8
Get-Content -LiteralPath (Join-Path $EvidencePath 'release-evidence-relocation.json')
