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
    if ($Archive) {
        Copy-Item -LiteralPath $Archive -Destination $download
        Copy-Item -LiteralPath ($Archive + '.sha256') -Destination ($download + '.sha256')
    } else {
        $releasesUrl = 'https://github.com/Sigit-AP/GOOD-HERMES/releases'
        $base = if ($Version -eq 'latest') { "$releasesUrl/latest/download" } else { "$releasesUrl/download/$Version" }
        Invoke-WebRequest -UseBasicParsing -Uri "$base/$name" -OutFile $download
        Invoke-WebRequest -UseBasicParsing -Uri "$base/$name.sha256" -OutFile ($download + '.sha256')
    }
    $digest = (Get-Content -LiteralPath ($download + '.sha256') -Raw).Trim().ToLowerInvariant()
    if ($digest -cnotmatch '\A[0-9a-f]{64}\z') { throw 'Invalid SHA-256 sidecar' }
    if ((Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash.ToLowerInvariant() -cne $digest) {
        throw 'Archive SHA-256 mismatch'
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
    $launcher = Join-Path $bin 'good-hermes.cmd'
    $newLauncher = Join-Path $stage 'good-hermes.cmd'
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
    if (!$NoPath) {
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (($userPath -split ';') -notcontains $bin) {
            [Environment]::SetEnvironmentVariable('Path', (($userPath, $bin | Where-Object { $_ }) -join ';'), 'User')
        }
        if (($env:Path -split ';') -notcontains $bin) { $env:Path = "$bin;$env:Path" }
    }
    Write-Output "Installed $launcher"
    Write-Output 'First run: good-hermes setup'
} finally {
    if (Test-Path -LiteralPath $stage -PathType Container) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
