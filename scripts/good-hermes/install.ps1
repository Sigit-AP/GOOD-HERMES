[CmdletBinding()]
param(
    [ValidatePattern('^(latest|good-hermes-v[0-9]+\.[0-9]+\.[0-9]+)$')][string]$Version = 'latest',
    [string]$Archive,
    [switch]$NoPath
)
$ErrorActionPreference = 'Stop'
$cpu = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
$architecture = switch ($cpu) {
    'AMD64' { 'x64' }
    'ARM64' { 'arm64' }
    default { throw "Unsupported processor architecture $cpu" }
}
$root = Join-Path $env:LOCALAPPDATA 'GOOD-HERMES'
$releases = Join-Path $root 'releases'
$bin = Join-Path $root 'bin'
New-Item -ItemType Directory -Force -Path $releases, $bin | Out-Null
$stage = Join-Path $root ('.install-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
$stage = (Resolve-Path -LiteralPath $stage).Path
if (![string]::Equals((Split-Path -Parent $stage), (Resolve-Path -LiteralPath $root).Path, 'OrdinalIgnoreCase')) {
    throw 'Invalid installer staging directory'
}
try {
    $name = "good-hermes-win32-$architecture.tar.gz"
    $download = Join-Path $stage $name
    if (!$Archive) {
        $releaseApi = 'https://api.github.com/repos/Sigit-AP/GOOD-HERMES/releases'
        $endpoint = if ($Version -eq 'latest') { "$releaseApi/latest" } else { "$releaseApi/tags/$Version" }
        $published = Invoke-RestMethod -UseBasicParsing -Uri $endpoint -TimeoutSec 30
        if ($published.tag_name -cnotmatch '\Agood-hermes-v[0-9]+\.[0-9]+\.[0-9]+\z') {
            throw 'Could not resolve a portable GOOD-HERMES release'
        }
        $base = "https://github.com/Sigit-AP/GOOD-HERMES/releases/download/$($published.tag_name)"
        $curl = (Get-Command curl.exe -CommandType Application -ErrorAction Stop).Source
    }
    function Copy-ReleaseAsset([string]$Suffix, [string]$Destination) {
        if ($Archive) {
            Copy-Item -LiteralPath ($Archive + $Suffix) -Destination $Destination
            return
        }
        $assetName = "$name$Suffix"
        $matchesAsset = @($published.assets | Where-Object { $_.name -ceq $assetName -and $_.state -eq 'uploaded' })
        if ($matchesAsset.Count -ne 1 -or [long]$matchesAsset[0].size -le 0) {
            throw "Missing release asset $assetName"
        }
        $expectedSize = [long]$matchesAsset[0].size
        $expectedDigest = [string]$matchesAsset[0].digest
        $partial = "$Destination.download"
        for ($attempt = 1; $attempt -le 3; $attempt++) {
            $options = @('--fail', '--location', '--silent', '--show-error', '--connect-timeout', '25',
                         '--speed-limit', '1024', '--speed-time', '45', '--output', $partial)
            if ((Test-Path -LiteralPath $partial -PathType Leaf) -and
                (Get-Item -LiteralPath $partial).Length -lt $expectedSize) {
                $options += @('--continue-at', '-')
            }
            & $curl @options "$base/$assetName"
            $status = $LASTEXITCODE
            if (Test-Path -LiteralPath $partial -PathType Leaf) {
                $size = (Get-Item -LiteralPath $partial).Length
                if ($status -eq 0 -and $size -eq $expectedSize) {
                    $hash = (Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash
                    if (!$expectedDigest -or "sha256:$hash" -eq $expectedDigest) {
                        Move-Item -LiteralPath $partial -Destination $Destination
                        return
                    }
                }
                if ($size -ge $expectedSize -or $status -in @(22, 33, 36)) {
                    Remove-Item -LiteralPath $partial -Force
                }
            }
            Write-Warning "Download verification failed for $assetName (attempt $attempt/3, curl exit $status)."
        }
        throw "Could not download a verified copy of $assetName ($expectedSize bytes)."
    }
    Copy-ReleaseAsset '.sha256' ($download + '.sha256')
    $parts = '0'
    if (!$Archive -or (Test-Path -LiteralPath ($Archive + '.parts') -PathType Leaf)) {
        $partsFile = Join-Path $stage 'parts'
        Copy-ReleaseAsset '.parts' $partsFile
        $parts = (Get-Content -LiteralPath $partsFile -Raw).Trim()
    }
    if ($parts -cnotmatch '\A(0|[1-9][0-9]?)\z' -or [int]$parts -gt 64) { throw 'Invalid release parts file' }
    if ($parts -eq '0') {
        Copy-ReleaseAsset '' $download
    } else {
        $destination = [IO.File]::Create($download)
        try {
            for ($part = 1; $part -le [int]$parts; $part++) {
                $suffix = '.part{0:000}' -f $part
                $partFile = "$download$suffix"
                Copy-ReleaseAsset $suffix $partFile
                $source = [IO.File]::OpenRead($partFile)
                try { $source.CopyTo($destination) } finally { $source.Dispose() }
                Remove-Item -LiteralPath $partFile
            }
        } finally {
            $destination.Dispose()
        }
    }
    $digest = (Get-Content -LiteralPath ($download + '.sha256') -Raw).Trim().ToLowerInvariant()
    if ($digest -cnotmatch '\A[0-9a-f]{64}\z') { throw 'Invalid SHA-256 sidecar' }
    $actualDigest = (Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualDigest -cne $digest) {
        $receivedBytes = (Get-Item -LiteralPath $download).Length
        throw "Archive SHA-256 mismatch. Received $receivedBytes bytes. Expected $digest, got $actualDigest."
    }

    $payload = Join-Path $stage 'payload'
    New-Item -ItemType Directory -Path $payload | Out-Null
    & (Join-Path $env:SystemRoot 'System32\tar.exe') -xzf $download -C $payload
    if ($LASTEXITCODE -ne 0) { throw 'Could not extract the portable package' }
    $release = Join-Path $releases $digest
    foreach ($relativePath in @('bin\hermes.exe', 'hermes-agent\hermes_cli\tui_dist\entry.js')) {
        if (!(Test-Path -LiteralPath (Join-Path $payload $relativePath) -PathType Leaf)) { throw "Incomplete payload. Missing $relativePath" }
    }
    if (!(Test-Path -LiteralPath $release)) { Move-Item -LiteralPath $payload -Destination $release }
    foreach ($relativePath in @('bin\hermes.exe', 'hermes-agent\hermes_cli\tui_dist\entry.js')) {
        if (!(Test-Path -LiteralPath (Join-Path $release $relativePath) -PathType Leaf)) { throw "Existing release is incomplete. Missing $relativePath" }
    }
    $launcher = Join-Path $bin 'hermes.cmd'
    $newLauncher = Join-Path $stage 'hermes.cmd'
    @(
        '@echo off'
        'setlocal'
        'set "HERMES_HOME=%~dp0..\profiles\default"'
        'if exist "%~dp0..\profile\folder-permissions.json" set "HERMES_HOME=%~dp0..\profile"'
        'set "HERMES_TUI_DIR="'
        ('"%~dp0..\releases\' + $digest + '\bin\hermes.exe" %*')
        'exit /b %errorlevel%'
    ) | Set-Content -LiteralPath $newLauncher -Encoding ascii
    if ([IO.File]::Exists($launcher)) {
        [IO.File]::Replace($newLauncher, $launcher, (Join-Path $stage 'previous.cmd'))
    } else {
        [IO.File]::Move($newLauncher, $launcher)
    }
    $legacyLauncher = Join-Path $bin 'good-hermes.cmd'
    if (Test-Path -LiteralPath $legacyLauncher -PathType Leaf) {
        Remove-Item -LiteralPath $legacyLauncher -Force
    }
    if (!$NoPath) {
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (($userPath -split ';') -notcontains $bin) {
            [Environment]::SetEnvironmentVariable('Path', (($userPath, $bin | Where-Object { $_ }) -join ';'), 'User')
        }
        if (($env:Path -split ';') -notcontains $bin) { $env:Path = "$bin;$env:Path" }
    }
    Write-Output "Installed $launcher"
    Write-Output 'First run: hermes setup'
} finally {
    if (Test-Path -LiteralPath $stage -PathType Container) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
