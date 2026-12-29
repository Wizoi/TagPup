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
  2. sets <Tools> (default Program Files\TagPup), TagPup's own, administrators-only on every run (Set-Tools: owner
     Administrators, a protected root, every file and folder beneath reset to inherit it), never asking file by file
     who may write it; a <Tools> this installer did not make that holds anything is refused, since what another account
     put there would run here. Then copies gh, GitHub's CLI (it checks each release's attestation: install it first),
     into <Tools>\gh and asks the copy whether it is signed in;
  3. downloads uv, pinned, on every run: its release zip, refused unless its SHA-256 is the one below; never a script
     piped from the network, and never a uv.exe found on the disk. This run uses the one it downloaded; a copy goes
     to <Tools>, for the service's updates;
  4. has uv install Python 3.11.9 into <Tools>\python (tagpup.deploy.environments.PYTHON), the one each version's
     environment is made with and the host runs on: the service's account reads it and cannot change it;
  5. downloads the newest release of machine.json's channel with gh (or takes the zip -Release names, SHA256SUMS
     beside it), and checks its SHA-256 and its attestation (this repository's release workflow, on main) before
     anything in it runs;
  6. copies ffmpeg and ffprobe (the folder -Ffmpeg names, else where the release's tagpup.config.locate_ffmpeg finds
     them, which runs nothing), with the DLLs beside each, into <Tools>\ffmpeg; asks the release's own code whether
     that copy runs (tagpup.config.ffmpeg_problem), and stops saying what to install when it does not; whether -Port is held by what is no server of this install (another install's TagPup, another
     program), and stops saying so before a service file names that port; and whether the disk of uv's cache has room
     for a new environment's packages (on another disk than the environments, uv copies them where it would link);
  7. hands over to the release's own scripts/install_app.py: --release (the version, its environment from its lock,
     the CLI's launcher), then --service (the host's files, WinSW's exe and XML, and the host's record of <Tools>, whose
     programs are the one PATH its server is given: tagpup.deploy.host.put_tools). It installs no service and makes no
     account: that is an administrator's, by hand, once (install_app.py says how);
  8. when a server of this install answers on -Port (its host under the service, in a window or from a logon task),
     hands it over as an install does (tagpup.launcher.make_way): it waits, saying for what, until the server has
     finished its work, then ends it, and the host starts the version current.txt now names. Ctrl+C leaves it
     running; the host starts the new version when it next ends. The process it ends is one Windows shows running a
     version of <To>: the server's record is a file the service's account writes, and names no other process to an
     administrator's run.

Run again, it repairs: uv, Python, the newest release and the service's files again. The home's data folder and its
two json files are never written; the installed folder (-To) is <home>\app unless named. Every program it runs is its
own download, verified, or in <Tools>: none is run from a folder the service's account (or any other) may write, nor
from the folder it was started in. Two runs at once each download uv into a folder of their own and take turns on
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
    # WinSW-x64.exe v2.15.0, downloaded already (install_app.py checks its SHA-256); else install_app fetches it.
    [string]$WinSW,
    # The folder holding ffmpeg.exe and ffprobe.exe to copy into <Tools>, instead of the ones the release's code finds.
    [string]$Ffmpeg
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
# Where ffmpeg and ffprobe are, as the release's code finds them (it runs neither), <Tools>' copy left out: the files.
$FfmpegFind = @'
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ['PATH'] = os.pathsep.join(each for each in os.environ.get('PATH', '').split(os.pathsep)
                                     if os.path.normcase(os.path.normpath(each or '.')) != os.path.normcase(sys.argv[2]))
from tagpup import config
found = config.locate_ffmpeg()
print(found.problem or '%s%s%s' % (os.path.realpath(found.ffmpeg), os.pathsep, os.path.realpath(found.ffprobe)))
sys.exit(1 if found.problem else 0)
'@
# <Tools>' folders, as tagpup.deploy.host spells them (PROGRAMS, UV_PYTHON; the test holds them equal).
$GhIn, $FfmpegIn, $PythonIn = 'gh', 'ffmpeg', 'python'
# What answers on -Port, in the release's own code, before step 7 and as step 8. A server of this install has its
# record in <To>\servers, written before it answers, and is a process Windows shows running a version of <To> (the
# record is a file the service's account writes: what it names is ended only when it is that). Anything else is
# never ended nor asked to drain: exit 3, said. Given the version installed (step 8), the launcher's wait for the
# server to finish, its drain and its end, on a copy of the record in this run's own folder: checked once, and not
# the service's account's to change afterwards.
$HandOver = @'
import os, sys, time
sys.path.insert(0, sys.argv[1])
from tagpup import deploy, launcher
from tagpup.core import processes, serving
port, new, to, pinned = int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
say = lambda line: print(line, flush=True)
os.environ[launcher.ENV] = os.path.join(to, 'servers')
found, status, began = launcher.record(port), None, time.monotonic()
if found is None and serving.answering(port):
    say('Port %d answers: asking what it is (a server of this install still starting is waited for, up to %d s).'
        % (port, launcher.STARTING_WAIT))
while found is None and status is None and serving.answering(port) and time.monotonic() - began < launcher.STARTING_WAIT:
    status = serving.ask(port, timeout=5)
    found = launcher.record(port)
    time.sleep(0 if found or status else 1)
if found is None and serving.answering(port):
    what = 'TagPup %s' % serving.name_of(status.get('version')) if status else 'A program that is not a TagPup server'
    say('%s answers on port %d, and no record in %s names it: it is not a server of this install.'
        % (what, port, launcher.folder()))
    sys.exit(3)
if found is not None:
    line = os.path.normcase((processes.command_lines() or {}).get(found['pid'], ''))
    if os.path.normcase(os.path.join(to, deploy.VERSIONS) + os.sep) not in line or 'tagpup_web.py' not in line:
        say('The record of port %d in %s names process %s, which Windows does not show running a version of %s: '
            'this run does not end it.' % (port, launcher.folder(), found['pid'], to))
        sys.exit(3)
if found is None or new == '-':
    sys.exit(0)
os.environ[launcher.ENV] = pinned
launcher.write_json(launcher.record_path(port), found)
way, _ = launcher.make_way(port, new, say=say, open_page=lambda: None, answering=serving.answering, page=False)
status = serving.ask(port, timeout=5) if way == launcher.OPEN else None
if way == launcher.SERVE:
    say('TagPup %s is what current.txt names: the host starts it now that the server before has ended.' % new)
elif status and status.get('version') == new:
    say('TagPup %s answers on port %d: nothing to hand over.' % (new, port))
else:
    say('TagPup %s is installed; the host starts it when the server on port %d ends.' % (new, port))
'@
# Before step 7: uv's cache is in <Tools>, and on another disk than the environments uv copies an environment's
# packages where it would link them, so that disk needs the room too (install_app.py checks the environments' own).
$RoomAsk = @'
import os, sys
sys.path[:0] = [sys.argv[1], os.path.join(sys.argv[1], 'scripts')]
import install_app
from tagpup import deploy
from tagpup.deploy import environments
zip_path, home, to, cache = sys.argv[2:6]
lock = install_app.zip_holds(zip_path, install_app.variant_of(home))[2]
built = os.path.isfile(os.path.join(deploy.folder_of(os.path.join(to, deploy.ENVS), lock), environments.READY))
free = environments.free_bytes(cache)
if not built and free < environments.ENVIRONMENT_BYTES:
    print('the disk of %s, where uv keeps the packages it downloads, has %.1f GB free and a new environment needs '
          'about %.1f GB there: free some, or name a folder only administrators write on a larger disk (-Tools)'
          % (cache, free / 2**30, environments.ENVIRONMENT_BYTES / 2**30))
    sys.exit(1)
'@
# Windows PowerShell passes an argument's double quotes to a program unescaped: these hold none.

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

# A program's bytes into <Tools>, when they are not there already: a name of this run's own, then one move, so two
# runs never write one file. Not replaced while it runs (the service's update may be running it): said, and the run
# goes on with the copy there.
function Put-Program([string]$from, [string]$to, [string]$label) {
    if ((Test-Path -LiteralPath $to -PathType Leaf) -and
            (Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash -eq (Get-FileHash -LiteralPath $from -Algorithm SHA256).Hash) {
        return
    }
    $new = "$to.$([guid]::NewGuid().ToString('N')).new"
    try {
        New-Item -ItemType Directory -Force -Path (Split-Path $to) | Out-Null
        Copy-Item -LiteralPath $from -Destination $new -Force
        Move-Item -LiteralPath $new -Destination $to -Force
        $script:wrote = $true
        Say "$label$to  (put there now)"
    } catch {
        Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue
        Say "$label$to was not replaced ($($_.Exception.Message)): it may be running. Run this again to put it."
    }
}

# <Tools> is TagPup's own: set on every run, never asked file by file. Its owner is the one an administrator's
# PowerShell gives what it makes (Administrators); its root protected, granting Administrators, SYSTEM and that owner
# full control and Users read and run; everything beneath reset to inherit it alone. icacls /T follows a junction, so the
# tree is reset only when the root was this installer's: then only an administrator ever wrote beneath it (uv's own
# link to its Python). A <Tools> made otherwise is made again when empty (a folder made by hand for it), refused when
# not: what another account put there would run here, and setting its rights would not take that out.
$Owner = [Security.Principal.WindowsIdentity]::GetCurrent().Owner
function New-ToolsSecurity {
    $set = New-Object Security.AccessControl.DirectorySecurity
    $set.SetOwner($Owner)
    $set.SetAccessRuleProtection($true, $false)
    $all = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    foreach ($each in @(@('S-1-5-32-544', 'FullControl'), @('S-1-5-18', 'FullControl'), @($Owner.Value, 'FullControl'),
                        @('S-1-5-32-545', 'ReadAndExecute'))) {
        $set.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule(
            (New-Object Security.Principal.SecurityIdentifier($each[0])), $each[1], $all, 'None', 'Allow')))
    }
    return $set
}
function Test-Ours {
    $acl = Get-Acl -LiteralPath $Tools
    $owner = (New-Object Security.Principal.NTAccount($acl.Owner)).Translate([Security.Principal.SecurityIdentifier])
    return ($owner -eq $Owner -or $owner.Value -eq 'S-1-5-32-544') -and
           $acl.GetSecurityDescriptorSddlForm('Access') -eq (New-ToolsSecurity).GetSecurityDescriptorSddlForm('Access')
}
function Set-Tools {
    $item = Get-Item -LiteralPath $Tools -Force -ErrorAction SilentlyContinue
    if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Stop-Install "$Tools is a junction or a link: name the folder it leads to (-Tools)"
    }
    if ($item -and -not (Test-Ours)) {
        try { [IO.Directory]::Delete($Tools, $false) }
        catch {
            Stop-Install ("$Tools holds files and was not made by this installer: what another account put there would " +
                          "run as the administrator. Name a new folder (-Tools), or remove it")
        }
        $item = $null
    }
    if (-not $item) {   # made with its rights, never a moment with its parent's (which it would give a folder made on the way)
        New-Item -ItemType Directory -Force -Path (Split-Path $Tools) | Out-Null
        [IO.Directory]::CreateDirectory($Tools, (New-ToolsSecurity)) | Out-Null
        if (-not (Test-Ours)) { Stop-Install "$Tools was made by another account as this run made it: run this again" }
        Say "tools        $Tools  (made now, administrators-only)"
        return
    }
    if (Get-ChildItem -LiteralPath $Tools -Force | Select-Object -First 1) {
        foreach ($set in @(@('/setowner', "*$($Owner.Value)"), @('/reset'))) {
            $done = Invoke-Program "$env:SystemRoot\System32\icacls.exe" (@("$Tools\*") + $set + @('/T', '/Q'))
            if ($done.Code -ne 0) { Stop-Install "the rights of $Tools could not be set: $($done.Out | Select-Object -Last 1)" }
        }
    }
    Say "tools        $Tools  (set again, administrators-only)"
}

function Test-Uv([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    $said = Invoke-Program $path @('--version')
    return ($said.Code -eq 0) -and ("$($said.Out)" -match ('^uv ' + [regex]::Escape($UvVersion) + '\b'))
}

$TagPupHome = Resolve-Here $TagPupHome
$To = if ($To) { Resolve-Here $To } else { Join-Path $TagPupHome 'app' }
$Tools = if ($Tools) { Resolve-Here $Tools } else { Join-Path $env:ProgramFiles 'TagPup' }
$Tools = $Tools.TrimEnd('\')
# The service's account must reach <Tools> by this path: a drive of this machine's own disks, not one subst or a
# mapped share gives this session alone.
$substs = @(& "$env:SystemRoot\System32\subst.exe" | ForEach-Object { "$_".Substring(0, 2).ToUpper() })
if ($Tools -notmatch '^[A-Za-z]:\\' -or "$(([IO.DriveInfo]$Tools.Substring(0, 2)).DriveType)" -ne 'Fixed' -or
        $substs -contains $Tools.Substring(0, 2).ToUpper()) {
    Stop-Install "$Tools (-Tools) is not on a disk of this machine's own, which the service's account reaches by that path"
}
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
if ($Ffmpeg) {
    $Ffmpeg = Resolve-Here $Ffmpeg
    foreach ($name in @('ffmpeg.exe', 'ffprobe.exe')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Ffmpeg $name) -PathType Leaf)) { Stop-Install "there is no $name in $Ffmpeg (-Ffmpeg)" }
    }
}
Say "tools        $Tools  (uv, Python, gh and ffmpeg: only administrators may write it)"

# Every child runs in a folder of this run's own: never the one the installer was started in, whose programs Windows
# would otherwise find before PATH's and whose modules a `python -c` would import.
$staging = Join-Path ([IO.Path]::GetTempPath()) ('TagPup-installer-' + [guid]::NewGuid().ToString('N'))
$env:NoDefaultCurrentDirectoryInExePath = '1'
New-Item -ItemType Directory -Force -Path $staging | Out-Null
Push-Location -LiteralPath $staging
try {
    # 2. <Tools> set; gh copied into it, the copy run, signed in.
    $found = Get-Command gh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $found) {
        Stop-Install ("gh, GitHub's CLI, is not on PATH, and it is what checks each release's attestation: install it " +
                      "(winget install --id GitHub.cli), open a new PowerShell, sign in (gh auth login) and run this again")
    }
    $gh = Join-Path $Tools "$GhIn\gh.exe"
    if ((Step $Tools "set it administrators-only, and copy gh ($($found.Source)) into $GhIn")) {
        Set-Tools
        Put-Program $found.Source $gh 'gh           '
    }
    Say "gh           $gh  (a copy of $($found.Source))"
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
        Put-Program $uv $kept 'uv           '
        Say "uv           $kept  ($UvVersion, the bytes of the zip whose SHA-256 is pinned)"
    }

    # What this run's children find: uv, gh and ffmpeg by these folders first (install_app.py runs them by name), and
    # uv's Python and cache in <Tools>, which the service's account reads and cannot write.
    $env:PATH = "$(Split-Path $uv);$(Split-Path $gh);$(Join-Path $Tools $FfmpegIn);$env:PATH"
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Tools $PythonIn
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
        Step (Join-Path $Tools $FfmpegIn) ('copy ffmpeg and ffprobe (-Ffmpeg, else where the release finds them), ' +
                                             'and ask the release whether the copy runs') | Out-Null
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

        # 6. ffmpeg copied into <Tools>, and the copy asked, as the release's own code says it: isolated (-I), so no
        # module of the folder it runs in is read.
        $copies = Join-Path $Tools $FfmpegIn
        if ($Ffmpeg) {
            $sources = @((Join-Path $Ffmpeg 'ffmpeg.exe'), (Join-Path $Ffmpeg 'ffprobe.exe'))
        } else {
            $done = Invoke-Program $python @('-I', '-c', $FfmpegFind, $code, $copies)
            if ($done.Code -ne 0) { $why = ($done.Out -join ' ').TrimEnd('.'); Stop-Install $why }
            $sources = "$($done.Out | Select-Object -Last 1)".Trim() -split ';'
        }
        foreach ($source in $sources) {   # with the DLLs beside it: a shared build loads them from its own folder
            $beside = @(Get-ChildItem -LiteralPath (Split-Path $source) -Filter '*.dll' -File | ForEach-Object { $_.FullName })
            foreach ($each in @($source) + $beside) { Put-Program $each (Join-Path $copies (Split-Path $each -Leaf)) 'ffmpeg       ' }
        }
        Say "ffmpeg       $copies  (a copy of $(($sources | ForEach-Object { Split-Path $_ } | Select-Object -Unique) -join ', '))"
        $done = Invoke-Program $python @('-I', '-c', $FfmpegAsk, $code)
        if ($done.Code -ne 0) { $why = ($done.Out -join ' ').TrimEnd('.'); Stop-Install $why }
        Say "ffmpeg       runs"
        # Before anything is installed: what holds -Port ('-': no version to hand over to yet), and the cache's room.
        $pinned = Join-Path $staging 'servers'
        if ((Invoke-Shown $python @('-I', '-c', $HandOver, $code, "$Port", '-', $To, $pinned)) -ne 0) {
            Stop-Install ("port $Port is held by what this install does not end (above): end it, or run this again " +
                          "with -Port naming a free one")
        }
        $done = Invoke-Program $python @('-I', '-c', $RoomAsk, $code, $zip, $TagPupHome, $To, $env:UV_CACHE_DIR)
        if ($done.Code -ne 0) { Stop-Install "$($done.Out | Select-Object -Last 1)" }
    }

    # 7. The release's own install_app.py: the version, then the service's files.
    $installApp = if ($dry) { "the release's scripts\install_app.py" } else { Join-Path $code 'scripts\install_app.py' }
    $releaseArgs = @('--release', $zip, '--to', $To, '--home', $TagPupHome, '--apply')
    $serviceArgs = @('--service', '--to', $To, '--home', $TagPupHome, '--port', "$Port", '--host-python', $python,
                     '--tools', $Tools, '--apply')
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
        $new = "$(Get-Content -LiteralPath (Join-Path $To 'current.txt') -TotalCount 1)".Trim()
        if ((Invoke-Shown $python @('-I', '-c', $HandOver, $code, "$Port", $new, $To, $pinned)) -ne 0) {
            Say ("TagPup $new is installed, but port $Port has been taken since by what this install does not end " +
                 "(above): its host cannot start it there. End it, or run this again with -Port naming a free one.")
            exit 1
        }
    }
    if ($dry) { Say "`nDry run (-WhatIf). Nothing was changed." }
} finally {
    Pop-Location
    Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
}
exit 0
