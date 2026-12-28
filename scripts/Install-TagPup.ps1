<#
.SYNOPSIS
TagPup's one-time installer on a server, and its repair mode (docs/plans/server-install-and-updates.md, U6).

.DESCRIPTION
Attached to each release (scripts/build_release.py) and attested with it: check it before running it
(docs/DEVELOPMENT.md, "The server's installer"). Run once, in an administrator's PowerShell, it

  1. reads the home: machine.json (copied from the private repository: the repo and channel releases come from) and
     machine_roots.json (where this machine keeps each root); a home without either is refused, and so is a
     machine.json whose repo is not the one -Repo names: the service's account may write the home, and whose
     signature an elevated run accepts is the administrator's to say;
  2. finds gh, GitHub's CLI, signed in: it checks each release's attestation (install it first: it is not installed here);
  3. downloads uv, pinned, on every run: its release zip, refused unless its SHA-256 is the one below; never a script
     piped from the network, and never a uv.exe found on the disk. This run uses the one it downloaded; a copy goes
     to <Tools> (default Program Files\TagPup), a folder only administrators write, for the service's updates;
  4. has uv install Python 3.11.9 into <Tools>\python (tagpup.deploy.environments.PYTHON), the one each version's
     environment is made with and the host runs on: the service's account reads it and cannot change it;
  5. downloads the newest release of machine.json's channel with gh (or takes the zip -Release names, SHA256SUMS
     beside it), and checks its SHA-256 and its attestation (this repository's release workflow, on main) before
     anything in it runs;
  6. asks the release's own code whether ffmpeg runs (tagpup.config.ffmpeg_problem), and stops saying what to install
     when it does not;
  7. hands over to the release's own scripts/install_app.py: --release (the version, its environment from its lock,
     the CLI's launcher), then --service (the host's files, WinSW's exe and XML). It installs no service and makes no
     account: that is an administrator's, by hand, once (install_app.py says how);
  8. when a server of this install answers on -Port (its host under the service, in a window or from a logon task),
     hands it over as an install does (tagpup.launcher.make_way): it waits, saying for what, until the server has
     finished its work, then ends it, and the host starts the version current.txt now names. Ctrl+C leaves it
     running; the host starts the new version when it next ends.

Run again, it repairs: uv, Python, the newest release and the service's files again. The home's data folder and its
two json files are never written; the installed folder (-To) is <home>\app unless named. Every program it runs is its
own download, verified, or in <Tools>: none is taken from a folder the service's account may write, nor from the
folder it was started in. Two runs at once each download uv into a folder of their own and take turns on
install_app's install lock. -WhatIf prints each step and changes nothing: it runs no program and downloads nothing.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\Install-TagPup.ps1 -TagPupHome D:\TagPup -Repo <owner>/<repo> -WhatIf
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    # The home: a data folder holding machine.json and machine_roots.json, never a checkout.
    [Parameter(Mandatory = $true)][string]$TagPupHome,
    # The repository releases come from, <owner>/<name>, as the administrator types it: machine.json's must say it.
    [Parameter(Mandatory = $true)][string]$Repo,
    # The installed folder (the versions, their environments, the host, the service's files); default <home>\app.
    [string]$To,
    # uv and the base Python, in a folder only administrators may write; default Program Files\TagPup.
    [string]$Tools,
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
# What tagpup.deploy.release spells, here because nothing of the release runs before it is verified
# (tests/test_the_server_installer_runs_once_and_repairs.py holds them equal): attestation_command's workflow and
# ref, and a version's name (VERSION_NAME), the tags _of_channel keeps.
$SignerWorkflow = '.github/workflows/release.yml'
$SourceRef = 'refs/heads/main'
$VersionName = '^[0-9]{8}-[0-9]{6}-[0-9a-f]{12}$'
$FfmpegAsk = 'import sys; sys.path.insert(0, sys.argv[1]); from tagpup import config; ' +
             'problem = config.ffmpeg_problem(); print(problem or ''ffmpeg runs''); sys.exit(1 if problem else 0)'
# Step 8, in the release's own code: the launcher's wait for a server to finish, its drain and its end.
$HandOver = @'
import sys
sys.path.insert(0, sys.argv[1])
from tagpup import launcher
from tagpup.core import serving
port, new = int(sys.argv[2]), sys.argv[3]
say = lambda line: print(line, flush=True)
if serving.answering(port):
    way, _ = launcher.make_way(port, new, say=say, open_page=lambda: None, answering=serving.answering, page=False)
    status = None if way == launcher.SERVE else serving.ask(port, timeout=5)
    if way == launcher.SERVE:
        say('TagPup %s is what current.txt names: the host starts it now that the server before has ended.' % new)
    elif status is None:
        say('Port %d is held by a program that is not a server of this install: the server of the service waits '
            'until it is free. Run this again with -Port naming a free one.' % port)
    elif status.get('version') == new:
        say('TagPup %s answers on port %d: nothing to hand over.' % (new, port))
    else:
        say('TagPup %s is installed; the host starts it when TagPup %s, on port %d, ends.'
            % (new, status.get('version'), port))
'@
# Windows PowerShell passes an argument's double quotes to a program unescaped: $HandOver and $FfmpegAsk hold none.

function Say([string]$line) { Write-Host $line }
function Get-Key($object, [string]$name) {
    $property = $object.PSObject.Properties[$name]
    if ($property) { return "$($property.Value)" } else { return '' }
}
# What this run wrote before it stopped: Stop-Install says so.
$wrote = $false
function Stop-Install([string]$why) {
    if ($script:wrote) {
        Say "No version was installed: $why. uv $UvVersion and Python $PythonVersion are in $Tools, for the next run."
    } else {
        Say "Nothing was installed: $why."
    }
    exit 1
}
# Whether to take a step that writes or runs something: -WhatIf prints it instead.
function Step([string]$target, [string]$action) {
    if ($dry) { Say "What if: $action  ($target)" }
    return -not $dry
}
# A path as PowerShell's location reads it (where `cd` went), not the process's folder [IO.Path]::GetFullPath reads.
function Resolve-Here([string]$path) { return $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($path) }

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

$TagPupHome = Resolve-Here $TagPupHome
$To = if ($To) { Resolve-Here $To } else { Join-Path $TagPupHome 'app' }
$Tools = if ($Tools) { Resolve-Here $Tools } else { Join-Path $env:ProgramFiles 'TagPup' }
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
# (PowerShell's names ignore case: machine.json's repo is $listed, the administrator's $Repo.)
$listed, $channel = (Get-Key $machine 'repo'), (Get-Key $machine 'channel')
if ($listed -notmatch '^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$') { Stop-Install "${machinePath}: repo is not <owner>/<name>" }
if ($listed -ne $Repo) {
    Stop-Install ("${machinePath} says releases come from $listed, not $Repo (-Repo): whose releases this machine " +
                  "runs is the administrator's to say, and the service's account may write the home. Put back the " +
                  "private repository's machine.json, or name the repository it says")
}
if ($channel -notin @('latest', 'prerelease')) { Stop-Install "${machinePath}: channel is not latest or prerelease" }
if ($Release) {
    $Release = Resolve-Here $Release
    if (-not (Test-Path -LiteralPath $Release -PathType Leaf)) { Stop-Install "there is no release zip at $Release" }
    if (-not (Test-Path -LiteralPath (Join-Path (Split-Path $Release) 'SHA256SUMS') -PathType Leaf)) {
        Stop-Install "$Release has no SHA256SUMS beside it, as the release publishes them"
    }
}
Say "home         $TagPupHome  (machine.json: $repo, channel $channel)"
Say "install      $To"
Say "tools        $Tools  (uv and Python: only administrators may write it)"

# Every child runs in a folder of this run's own: never the one the installer was started in, whose programs Windows
# would otherwise find before PATH's and whose modules a `python -c` would import.
$staging = Join-Path ([IO.Path]::GetTempPath()) ('TagPup-installer-' + [guid]::NewGuid().ToString('N'))
$env:NoDefaultCurrentDirectoryInExePath = '1'
New-Item -ItemType Directory -Force -Path $staging | Out-Null
Push-Location -LiteralPath $staging
try {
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

    # 3. uv, pinned: downloaded and checked on every run, run from this run's folder, copied into <Tools>.
    $uv = Join-Path $staging 'uv\uv.exe'
    $kept = Join-Path $Tools 'uv.exe'
    if ((Step $kept "download uv $UvVersion ($UvZip), check its SHA-256 and put uv.exe")) {
        $zip = Join-Path $staging 'uv.zip'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        try { Invoke-WebRequest -UseBasicParsing -Uri $UvZip -OutFile $zip }
        catch { Stop-Install "uv $UvVersion could not be downloaded ($UvZip): $($_.Exception.Message)" }
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $UvSha256) {
            Stop-Install "the uv zip downloaded is not uv $UvVersion's: its SHA-256 is not the one pinned"
        }
        Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $staging 'uv')
        if (-not (Test-Uv $uv)) { Stop-Install "the uv in uv $UvVersion's zip does not run as uv $UvVersion" }
        $hash = (Get-FileHash -LiteralPath $uv -Algorithm SHA256).Hash
        if (-not (Test-Path -LiteralPath $kept -PathType Leaf) -or (Get-FileHash -LiteralPath $kept -Algorithm SHA256).Hash -ne $hash) {
            # A name of this run's own, then one move: two runs never write one file.
            $new = "$kept.$([guid]::NewGuid().ToString('N')).new"
            try {
                New-Item -ItemType Directory -Force -Path $Tools | Out-Null
                Copy-Item -LiteralPath $uv -Destination $new -Force
                Move-Item -LiteralPath $new -Destination $kept -Force
                $wrote = $true
                Say "uv           $kept  ($UvVersion, put there now)"
            } catch {
                Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue
                Say ("uv           $kept was not replaced ($($_.Exception.Message)): the service's update may be " +
                     "running it. This run uses the uv it downloaded; run this again to put it.")
            }
        } else {
            Say "uv           $kept  ($UvVersion, the same bytes as the zip's)"
        }
    }

    # What this run's children find: uv and gh by these folders first (install_app.py runs them by name), and uv's
    # Python and cache in <Tools>, which the service's account reads and cannot write.
    $env:PATH = "$(Split-Path $uv);$(Split-Path $gh);$env:PATH"
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Tools 'python'
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:UV_CACHE_DIR = Join-Path $Tools 'cache\uv'

    # 4. Python, through uv.
    $python = "the Python $PythonVersion uv installs into $env:UV_PYTHON_INSTALL_DIR"
    if ((Step $env:UV_PYTHON_INSTALL_DIR "uv python install $PythonVersion")) {
        $wrote = $wrote -or -not (Test-Path -LiteralPath $env:UV_PYTHON_INSTALL_DIR)
        $done = Invoke-Program $uv @('python', 'install', $PythonVersion)
        if ($done.Code -ne 0) { Stop-Install "uv could not install Python ${PythonVersion}: $($done.Out | Select-Object -Last 1)" }
        $done = Invoke-Program $uv @('python', 'find', $PythonVersion)
        $python = "$($done.Out | Select-Object -Last 1)".Trim()
        if ($done.Code -ne 0 -or -not $python.StartsWith($env:UV_PYTHON_INSTALL_DIR + '\', [StringComparison]::OrdinalIgnoreCase) -or
                -not (Test-Path -LiteralPath $python -PathType Leaf)) {
            Stop-Install "uv installed Python $PythonVersion but does not find it in $env:UV_PYTHON_INSTALL_DIR"
        }
        Say "python       $python"
    }

    # 5. The release: downloaded or given, verified before anything in it runs.
    $zip = 'the release downloaded'
    if ($Release) {
        $zip = $Release
    } elseif ((Step $staging "download the newest release of $repo's $channel channel with gh")) {
        # tagpup.deploy.release.find's rule: GitHub's latest, or of the 30 newest the greatest tag named as a version.
        $asked = if ($channel -eq 'latest') { @('release', 'view', '--repo', $repo, '--json', 'tagName', '--jq', '.tagName') }
                 else { @('release', 'list', '--repo', $repo, '--exclude-drafts', '--limit', '30', '--json', 'tagName', '--jq', '.[].tagName') }
        $done = Invoke-Program $gh $asked
        [string[]]$tags = @($done.Out | ForEach-Object { "$_".Trim() } | Where-Object { $_ -cmatch $VersionName })
        [Array]::Sort($tags, [StringComparer]::Ordinal)
        if ($done.Code -ne 0 -or $tags.Count -eq 0) {
            Stop-Install "gh found no release named as a version on $repo's $channel channel: $($done.Out | Select-Object -Last 1)"
        }
        $tag = $tags[-1]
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

        # 6. ffmpeg, as the release's own code says it: isolated (-I), so no module of the folder it runs in is read.
        $done = Invoke-Program $python @('-I', '-c', $FfmpegAsk, $code)
        if ($done.Code -ne 0) { $why = ($done.Out -join ' ').TrimEnd('.'); Stop-Install $why }
        Say "ffmpeg       runs"
    }

    # 7. The release's own install_app.py: the version, then the service's files.
    $installApp = if ($dry) { "the release's scripts\install_app.py" } else { Join-Path $code 'scripts\install_app.py' }
    $releaseArgs = @('--release', $zip, '--to', $To, '--home', $TagPupHome, '--apply')
    $serviceArgs = @('--service', '--to', $To, '--home', $TagPupHome, '--port', "$Port", '--host-python', $python, '--apply')
    if ($WinSW) { $serviceArgs += @('--winsw', (Resolve-Here $WinSW)) }
    foreach ($step in @($releaseArgs, $serviceArgs)) {
        if ((Step $To "$installApp $($step -join ' ')")) {
            if ((Invoke-Shown $python (@('-I', $installApp) + $step)) -ne 0) { exit 1 }
        }
    }

    # 8. A server of this install on -Port (its record in <To>\servers, where the host has its servers keep them):
    # handed over as an install does, never ended while it works.
    if ((Step "port $Port" ("hand over: a server of this install answering there finishes what it is doing and " +
                            "ends; its host starts the version installed"))) {
        $env:TAGPUP_SERVERS = Join-Path $To 'servers'
        $new = "$(Get-Content -LiteralPath (Join-Path $To 'current.txt') -TotalCount 1)".Trim()
        Invoke-Shown $python @('-I', '-c', $HandOver, $code, "$Port", $new) | Out-Null
    }
    if ($dry) { Say "`nDry run (-WhatIf). Nothing was changed." }
} finally {
    Pop-Location
    Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
}
exit 0
