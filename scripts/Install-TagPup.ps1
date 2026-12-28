<#
.SYNOPSIS
TagPup's one-time installer on a server, and its repair mode (docs/plans/server-install-and-updates.md, U6).

.DESCRIPTION
Attached to each release (scripts/build_release.py) and attested with it: check it before running it
(docs/DEVELOPMENT.md, "The server's installer"). Run once, in an administrator's PowerShell, it

  1. reads the home: machine.json (copied from the private repository: the repo and channel releases come from) and
     machine_roots.json (where this machine keeps each root); a home without either is refused;
  2. finds gh, GitHub's CLI, signed in: it checks each release's attestation (install it first: it is not installed here);
  3. puts uv, pinned, into <To>\tools: its release zip, refused unless its SHA-256 is the one below; never a script piped
     from the network;
  4. has uv install Python 3.11.9 into <To>\python (tagpup.deploy.environments.PYTHON), the one each version's
     environment is made with, where the service's account can read it;
  5. downloads the newest release of machine.json's channel with gh (or takes the zip -Release names, SHA256SUMS
     beside it), and checks its SHA-256 and its attestation (this repository's release workflow, on main) before
     anything in it runs;
  6. asks the release's own code whether ffmpeg runs (tagpup.config.ffmpeg_problem), and stops saying what to install
     when it does not;
  7. hands over to the release's own scripts/install_app.py: --release (the version, its environment from its lock,
     the CLI's launcher), then --service (the host's files, WinSW's exe and XML). It installs no service and makes no
     account: that is an administrator's, by hand, once (install_app.py says how);
  8. when this install's service runs, restarts it: its host asks the running server to finish what it is doing and
     starts the version just installed.

Run again, it repairs: uv, Python, the newest release and the service's files again; the home is never written.
Two runs at once take turns on install_app's install lock. -WhatIf prints each step and changes nothing: it runs no
program and downloads nothing.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\Install-TagPup.ps1 -TagPupHome D:\TagPup -WhatIf
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    # The home: a data folder holding machine.json and machine_roots.json, never a checkout.
    [Parameter(Mandatory = $true)][string]$TagPupHome,
    # The installed folder (the versions, their environments, the host, the service's files); default <home>\app.
    [string]$To,
    # A release's zip already downloaded (SHA256SUMS beside it), instead of the newest of machine.json's channel.
    [string]$Release,
    # The port the service's server answers on: tagpup_web.PORT (the test holds them equal).
    [int]$Port = 8090,
    # WinSW-x64.exe v3.0.0-alpha.11, downloaded already (install_app.py checks its SHA-256); else install_app fetches it.
    [string]$WinSW
)
Set-StrictMode -Version 3
$ErrorActionPreference = 'Stop'

# uv at the version the locks were made with (.github/workflows/tests.yml); the SHA-256 of its Windows zip, taken from
# its release on 2026-12-27 (and the .sha256 file published beside it). Other bytes are refused.
$UvVersion = '0.11.24'
$UvZip = "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip"
$UvSha256 = 'af9573a2e36f7020b18ec5fdde20117aae74bbad3f4acb3dc3fc03319f1aa083'
# tagpup.deploy.environments.PYTHON.
$PythonVersion = '3.11.9'
# What tagpup.deploy.release.attestation_command asks gh, spelled here because nothing of the release runs before it
# is verified (tests/test_the_server_installer_runs_once_and_repairs.py holds the two equal).
$SignerWorkflow = '.github/workflows/release.yml'
$SourceRef = 'refs/heads/main'
$Service = 'TagPup'
$FfmpegAsk = 'import sys; sys.path.insert(0, sys.argv[1]); from tagpup import config; ' +
             'problem = config.ffmpeg_problem(); print(problem or ''ffmpeg runs''); sys.exit(1 if problem else 0)'

function Say([string]$line) { Write-Host $line }
function Get-Key($object, [string]$name) {
    $property = $object.PSObject.Properties[$name]
    if ($property) { return "$($property.Value)" } else { return '' }
}
function Stop-Install([string]$why) { Say "Nothing was installed: $why."; exit 1 }
# Whether to take a step that writes or runs something: -WhatIf prints it instead.
function Step([string]$target, [string]$action) {
    if ($dry) { Say "What if: $action  ($target)" }
    return -not $dry
}

# A program, by its full path: (its exit code, its output's lines). Its errors are its output, not PowerShell's.
function Invoke-Program([string]$program, [string[]]$arguments) {
    $saved = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = @(& $program @arguments 2>&1 | ForEach-Object { "$_" })
        return @{ Code = $LASTEXITCODE; Out = $out }
    } finally { $ErrorActionPreference = $saved }
}

# A program whose lines the owner reads as it runs (install_app.py): its exit code.
function Invoke-Shown([string]$program, [string[]]$arguments) {
    $saved = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $program @arguments | Out-Host
        return $LASTEXITCODE
    } finally { $ErrorActionPreference = $saved }
}

function Test-Uv([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    $said = Invoke-Program $path @('--version')
    return ($said.Code -eq 0) -and ("$($said.Out)" -match ('^uv ' + [regex]::Escape($UvVersion) + '\b'))
}

$TagPupHome = [IO.Path]::GetFullPath($TagPupHome)
if (-not $To) { $To = Join-Path $TagPupHome 'app' }
$To = [IO.Path]::GetFullPath($To)
# -WhatIf is this script's alone (Step): the modules a cmdlet loads would otherwise each print the aliases they set.
$dry = [bool]$WhatIfPreference
$WhatIfPreference = $false

# 1. The home: read, never written.
if (-not (Test-Path -LiteralPath (Join-Path $TagPupHome 'machine_roots.json') -PathType Leaf)) {
    Stop-Install ("$TagPupHome holds no machine_roots.json, which says where this machine keeps each root of the " +
                  "libraries: write it first, or name the home that holds it (-TagPupHome)")
}
$machinePath = Join-Path $TagPupHome 'machine.json'
if (-not (Test-Path -LiteralPath $machinePath -PathType Leaf)) {
    Stop-Install "$TagPupHome holds no machine.json: copy this machine's from the private repository"
}
try { $machine = Get-Content -LiteralPath $machinePath -Raw -Encoding UTF8 | ConvertFrom-Json }
catch { Stop-Install "$machinePath could not be read: $($_.Exception.Message)" }
# Only what this script uses; install_app.py reads the whole file (tagpup.deploy.machine) and refuses what is wrong.
$repo, $channel = (Get-Key $machine 'repo'), (Get-Key $machine 'channel')
if ($repo -notmatch '^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$') { Stop-Install "${machinePath}: repo is not <owner>/<name>" }
if ($channel -notin @('latest', 'prerelease')) { Stop-Install "${machinePath}: channel is not latest or prerelease" }
if ($Release) {
    $Release = [IO.Path]::GetFullPath($Release)
    if (-not (Test-Path -LiteralPath $Release -PathType Leaf)) { Stop-Install "there is no release zip at $Release" }
    if (-not (Test-Path -LiteralPath (Join-Path (Split-Path $Release) 'SHA256SUMS') -PathType Leaf)) {
        Stop-Install "$Release has no SHA256SUMS beside it, as the release publishes them"
    }
}
Say "home         $TagPupHome  (machine.json: $repo, channel $channel)"
Say "install      $To"

# 2. gh, by its full path, signed in.
$found = Get-Command gh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $found) {
    Stop-Install ("gh, GitHub's CLI, is not on PATH, and it is what checks each release's attestation: install it " +
                  "(winget install --id GitHub.cli), open a new PowerShell, sign in (gh auth login) and run this again")
}
$gh = $found.Source
Say "gh           $gh"
if (-not $dry -and (Invoke-Program $gh @('auth', 'status')).Code -ne 0) {
    Stop-Install "gh is not signed in: run gh auth login, then this again"
}

$staging = Join-Path ([IO.Path]::GetTempPath()) ('TagPup-installer-' + [guid]::NewGuid().ToString('N'))
try {
    # 3. uv, pinned, in the installed folder.
    $tools = Join-Path $To 'tools'
    $uv = Join-Path $tools 'uv.exe'
    if ((Test-Path -LiteralPath $uv -PathType Leaf) -and ($dry -or (Test-Uv $uv))) {
        Say "uv           $uv  ($UvVersion$(if ($dry) { ', checked on the install' }))"
    } elseif ((Step $uv "download uv $UvVersion ($UvZip), check its SHA-256 and put uv.exe")) {
        New-Item -ItemType Directory -Force -Path $staging, $tools | Out-Null
        $zip = Join-Path $staging 'uv.zip'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri $UvZip -OutFile $zip
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $UvSha256) {
            Stop-Install "the uv zip downloaded is not uv $UvVersion's: its SHA-256 is not the one pinned"
        }
        Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $staging 'uv')
        Copy-Item -LiteralPath (Join-Path $staging 'uv\uv.exe') -Destination "$uv.new" -Force
        Move-Item -LiteralPath "$uv.new" -Destination $uv -Force
        if (-not (Test-Uv $uv)) { Stop-Install "$uv does not run as uv $UvVersion" }
        Say "uv           $uv  ($UvVersion, put there now)"
    }

    # What this run's children find: uv and gh by these folders first (install_app.py runs them by name), and uv's
    # Python and cache in the installed folder, which the service's account reads (a hard link keeps its file's rights).
    $env:PATH = "$tools;$(Split-Path $gh);$env:PATH"
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $To 'python'
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:UV_CACHE_DIR = Join-Path $To 'cache\uv'

    # 4. Python, through uv.
    $python = "the Python $PythonVersion uv installs into $env:UV_PYTHON_INSTALL_DIR"
    if ((Step $env:UV_PYTHON_INSTALL_DIR "uv python install $PythonVersion")) {
        $done = Invoke-Program $uv @('python', 'install', $PythonVersion)
        if ($done.Code -ne 0) { Stop-Install "uv could not install Python ${PythonVersion}: $($done.Out | Select-Object -Last 1)" }
        $done = Invoke-Program $uv @('python', 'find', $PythonVersion)
        $python = "$($done.Out | Select-Object -Last 1)".Trim()
        if ($done.Code -ne 0 -or -not (Test-Path -LiteralPath $python -PathType Leaf)) {
            Stop-Install "uv installed Python $PythonVersion but does not find it"
        }
        Say "python       $python"
    }

    # 5. The release: downloaded or given, verified before anything in it runs.
    $zip = 'the release downloaded'
    if ($Release) {
        $zip = $Release
    } elseif ((Step $staging "download the newest release of $repo's $channel channel with gh")) {
        New-Item -ItemType Directory -Force -Path $staging | Out-Null
        $asked = if ($channel -eq 'latest') { @('release', 'view', '--repo', $repo, '--json', 'tagName', '--jq', '.tagName') }
                 else { @('release', 'list', '--repo', $repo, '--exclude-drafts', '--limit', '1', '--json', 'tagName', '--jq', '.[0].tagName') }
        $done = Invoke-Program $gh $asked
        $tag = "$($done.Out | Select-Object -Last 1)".Trim()
        if ($done.Code -ne 0 -or -not $tag) { Stop-Install "gh found no release on $repo's $channel channel: $($done.Out | Select-Object -Last 1)" }
        $done = Invoke-Program $gh @('release', 'download', $tag, '--repo', $repo, '--dir', $staging,
                                     '--pattern', "TagPup-$tag.zip", '--pattern', 'SHA256SUMS')
        if ($done.Code -ne 0) { Stop-Install "gh could not download release ${tag}: $($done.Out | Select-Object -Last 1)" }
        $zip = Join-Path $staging "TagPup-$tag.zip"
    }
    $verify = "check its SHA-256 against SHA256SUMS and its attestation ($repo's $SignerWorkflow on $SourceRef)"
    if ($dry) {
        Step $zip $verify | Out-Null
        Step 'the release' 'ask its tagpup.config.ffmpeg_problem whether ffmpeg runs' | Out-Null
    } else {
        $name = Split-Path $zip -Leaf
        $listed = Get-Content -LiteralPath (Join-Path (Split-Path $zip) 'SHA256SUMS') |
            Where-Object { ($_ -split '\s+', 2)[1] -eq $name } | Select-Object -First 1
        if (-not $listed -or ($listed -split '\s+', 2)[0] -ne (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash) {
            Stop-Install "$name is not the file its SHA256SUMS names: a download cut short, or changed"
        }
        $done = Invoke-Program $gh @('attestation', 'verify', $zip, '--repo', $repo, '--signer-workflow',
                                     "$repo/$SignerWorkflow", '--source-ref', $SourceRef, '--deny-self-hosted-runners')
        if ($done.Code -ne 0) { Stop-Install "gh refused the release's attestation: $($done.Out | Select-Object -Last 1)" }
        Say "release      $zip  (its SHA-256 and attestation checked)"
        $code = Join-Path $staging 'code'
        Expand-Archive -LiteralPath $zip -DestinationPath $code
        # The release GitHub named, never an older attested build served under its name (as install_app's `latest`).
        $named = "$(Get-Content -LiteralPath (Join-Path $code 'VERSION.txt') -TotalCount 1 -ErrorAction SilentlyContinue)".Trim()
        if (-not $Release -and $named -ne $tag) { Stop-Install "the zip GitHub served as release $tag is version $named" }

        # 6. ffmpeg, as the release's own code says it.
        $done = Invoke-Program $python @('-E', '-s', '-c', $FfmpegAsk, $code)
        if ($done.Code -ne 0) { $why = ($done.Out -join ' ').TrimEnd('.'); Stop-Install $why }
        Say "ffmpeg       runs"
    }

    # 7. The release's own install_app.py: the version, then the service's files.
    $installApp = if ($dry) { "the release's scripts\install_app.py" } else { Join-Path $code 'scripts\install_app.py' }
    $releaseArgs = @('--release', $zip, '--to', $To, '--home', $TagPupHome, '--apply')
    $serviceArgs = @('--service', '--to', $To, '--home', $TagPupHome, '--port', "$Port", '--host-python', $python, '--apply')
    if ($WinSW) { $serviceArgs += @('--winsw', [IO.Path]::GetFullPath($WinSW)) }
    foreach ($step in @($releaseArgs, $serviceArgs)) {
        if ((Step $To "$installApp $($step -join ' ')")) {
            if ((Invoke-Shown $python (@('-E', '-s', $installApp) + $step)) -ne 0) { exit 1 }
        }
    }

    # 8. A running service of this install: restarted, its host has its server finish and starts the new version.
    $exe = Join-Path $To "service\$Service.exe"
    $running = Get-CimInstance -ClassName Win32_Service -Filter "Name='$Service'" -ErrorAction SilentlyContinue |
        Where-Object { "$($_.PathName)".Replace('"', '').StartsWith($exe, [StringComparison]::OrdinalIgnoreCase) }
    if ($running -and $running.State -eq 'Running') {
        if ((Step "service $Service" 'restart it: its host has the server finish what it is doing, then starts the version installed')) {
            try { Restart-Service -Name $Service }
            catch {
                Say "The service $Service still runs the version before ($($_.Exception.Message)): restart it as an administrator (Restart-Service $Service)."
                exit 1
            }
        }
    } else {
        $held = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($held) {
            Say ("port         $Port is held by another program (process $($held.OwningProcess)): the service's server " +
                 "waits until it is free. Run this again with -Port naming a free one.")
        }
    }
    if ($dry) { Say "`nDry run (-WhatIf). Nothing was changed." }
} finally {
    if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue }
}
exit 0
