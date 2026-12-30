#Requires -PSEdition Desktop
<#
.SYNOPSIS
TagPup's one-time installer on a server, and its repair mode (docs/plans/server-install-and-updates.md, U6).

.DESCRIPTION
Attached to each release (scripts/build_release.py) and attested with it: check it before running it
(docs/DEVELOPMENT.md, "The server's installer"). Run once, in an administrator's Windows PowerShell (5.1: it sets
rights through .NET Framework), it

  1. reads the home: machine.json (copied from the private repository: the repo and channel releases come from) and
     machine_roots.json (where this machine keeps each root of the libraries); a home without either is refused, and so is a
     machine.json whose repo is not the one -Repo names: the service's account may write the home, and whose
     signature an elevated run accepts is the administrator's to say;
  2. reads the folders above <Tools> (default Program Files\TagPup) once, and refuses one that is a link or that
     another account owns or may delete, empty or change the rights of: that account could put a folder of its own
     where <Tools> is. Then sets <Tools>, TagPup's own, administrators-only on every run (Set-Tools: owner
     Administrators, a protected root, every file and folder beneath reset to inherit it), one run at a time, never
     asking file by file who may write it; a <Tools> this installer did not make that holds anything is refused, since
     what another account put there would run here. Then puts gh (GitHub's CLI, which checks each release's
     attestation), ffmpeg and ffprobe, and uv there, each downloaded on every run at the version pinned below (or
     ffmpeg's zip downloaded already, -Ffmpeg, copied) and refused unless its zip's SHA-256 is the publisher's: gh and
     ffmpeg each unpacked into a folder made anew (<Tools>\gh, <Tools>\ffmpeg) unless the one there holds those bytes
     alone, uv.exe at <Tools>' root. Nothing is taken from where a program was found, and no script from the network;
  3. asks each by its full path: gh whether it is signed in, ffmpeg and ffprobe whether they run, uv its version;
  4. has uv install Python 3.11.9 into <Tools>\python (tagpup.deploy.environments.PYTHON), the one each version's
     environment is made with and the host runs on: the service's account reads it and cannot change it;
  5. downloads the newest release of machine.json's channel with gh (or copies the zip -Release names, SHA256SUMS
     and the attestation's bundle beside it), and checks its SHA-256 and its attestation (this repository's release
     workflow, on main) against that bundle before anything in it runs: a release without one is refused. A file
     given (-Release, -Ffmpeg) may be in a folder another account writes and be changed between two reads: each is
     copied first into this run's own folder, which only administrators may change, and only the copy is read after:
     hashed, attested, unpacked and given to install_app.py;
  6. asks the release's own code whether -Port is held by what is no server of this install (another install's
     TagPup, another program), and stops saying so before a service file names that port;
  7. hands over to the release's own scripts/install_app.py: --release (the version, installed as every release is,
     tagpup.deploy.install: the disks' room, uv's cache's among them, then its environment from its lock), then
     --service (the host's files, WinSW's exe and XML, and the host's record of <Tools>, whose
     programs are the one PATH its server is given: tagpup.deploy.host.put_tools). It installs no service and makes no
     account: that is an administrator's, by hand, once (install_app.py says how);
  8. when a server of this install answers on -Port (its host under the service, in a window or from a logon task),
     hands it over as an install does (tagpup.launcher.make_way): it waits, saying for what, until the server has
     finished its work, then ends it, and the host starts the version current.txt now names. Ctrl+C leaves it
     running; the host starts the new version when it next ends. The process it ends is one Windows shows running a
     version of <To>: the server's record is a file the service's account writes, and names no other process to an
     administrator's run.

Run again, it repairs: gh, ffmpeg, uv, Python, the newest release and the service's files again. The home's data folder and its
two json files are never written; the installed folder (-To) is <home>\app unless named. Every program it runs is its
own download, verified, in <Tools>: none is run from a folder the service's account (or any other) may write, nor
from the folder it was started in, and its children find programs in <Tools>' folders and System32 alone. Two
runs at once take turns on <Tools> (the second waits, said) and on install_app's install lock. -WhatIf prints each step and changes nothing: it runs no program and downloads nothing.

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
    # uv, the base Python, gh and ffmpeg, in a folder only administrators may change; default Program Files\TagPup.
    [string]$Tools,
    # A release's zip already downloaded (SHA256SUMS and attestation.jsonl beside it, as the release publishes them),
    # instead of the newest of machine.json's channel. Not an install with no network: gh reads GitHub's and
    # Sigstore's trusted roots (their TUF hosts) to check the bundle, as it does for every release.
    [string]$Release,
    # The port the service's server answers on: tagpup_web.PORT (the test holds them equal).
    [int]$Port = 8090,
    # WinSW-x64.exe v2.15.0, downloaded already (install_app.py checks its SHA-256); else install_app fetches it.
    [string]$WinSW,
    # ffmpeg's pinned zip (below), downloaded already: checked against the same pin, instead of downloading it.
    [string]$Ffmpeg
)
Set-StrictMode -Version 3
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Windows PowerShell's progress bar slows a download many times over
Add-Type -AssemblyName System.IO.Compression.FileSystem

# uv at the version the locks were made with (.github/workflows/tests.yml); the SHA-256 of its Windows zip, taken from
# its release on 2026-12-27 (and the .sha256 file published beside it). Other bytes are refused.
$UvVersion = '0.11.24'
$UvZip = "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip"
$UvSha256 = 'af9573a2e36f7020b18ec5fdde20117aae74bbad3f4acb3dc3fc03319f1aa083'
# gh and ffmpeg alike, each by its publisher's SHA-256, checked 2026-12-29: gh's in its release's checksums.txt and
# GitHub's digest of the asset; ffmpeg's (gyan.dev's full build, which carries NVENC) GitHub's digest of the asset
# and winget's manifest of Gyan.FFmpeg 9.0.2. The files taken from each zip: their name in <Tools>' folder -> the entry.
$GhVersion = '2.102.0'
$GhZip = "https://github.com/cli/cli/releases/download/v$GhVersion/gh_${GhVersion}_windows_amd64.zip"
$GhSha256 = 'ae64e556ecc240b200f7eba60d550e4bb60d78e860e69dd88c449405b86067f4'
$GhFiles = @{ 'gh.exe' = 'bin/gh.exe' }
$FfmpegVersion = '9.0.2'
$FfmpegZip = "https://github.com/GyanD/codexffmpeg/releases/download/$FfmpegVersion/ffmpeg-$FfmpegVersion-full_build.zip"
$FfmpegSha256 = '759d0a9831c436a0eb331ad36f236c06cb04aaa0005da46571f0e9d3d9206f6b'
$FfmpegFiles = @{ 'ffmpeg.exe' = "ffmpeg-$FfmpegVersion-full_build/bin/ffmpeg.exe";
                  'ffprobe.exe' = "ffmpeg-$FfmpegVersion-full_build/bin/ffprobe.exe" }
# tagpup.deploy.environments.PYTHON.
$PythonVersion = '3.11.9'
# What tagpup.deploy.release spells, here because nothing of the release runs before it is verified
# (tests/test_the_server_installer_runs_once_and_repairs.py holds them equal): attestation_command's workflow, ref
# and bundle (BUNDLE, the asset beside the zip) with the most of it gh is given (MOST_ANSWER), and a version's name
# (VERSION_NAME), the tags _of_channel keeps.
$SignerWorkflow = '.github/workflows/release.yml'
$SourceRef = 'refs/heads/main'
$Bundle = 'attestation.jsonl'
$MostBundle = 4194304
$VersionName = '^[0-9]{8}-[0-9]{6}-[0-9a-f]{12}$'
# <Tools>' folders, as tagpup.deploy.host spells them (PROGRAMS, UV_PYTHON; the test holds them equal).
$UvIn, $GhIn, $FfmpegIn, $PythonIn = '', 'gh', 'ffmpeg', 'python'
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
# Windows PowerShell passes an argument's double quotes to a program unescaped: these hold none.

function Say([string]$line) { Write-Host $line }
function Get-Key($object, [string]$name) {
    $property = $object.PSObject.Properties[$name]
    if ($property) { return "$($property.Value)" } else { return '' }
}
# Who <Tools> (and this run's own folder) trusts, granted full control, the one owner it may have: the owner this
# PowerShell gives what it makes ($Owner: Administrators when run as administrator, else the account), Administrators
# and SYSTEM. The folders above <Tools> may also be TrustedInstaller's (Program Files'); never the account by name in an
# elevated run, since a process of that account not elevated could change what it owns.
$Owner = [Security.Principal.WindowsIdentity]::GetCurrent().Owner
$Trusted = @(@('S-1-5-32-544', 'S-1-5-18', $Owner.Value) | Select-Object -Unique)
$TrustedInstaller = 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'
function Get-Name($sid) {
    try { return "$($sid.Translate([Security.Principal.NTAccount])) ($sid)" } catch { return "$sid" }   # an account deleted
}
# What <Tools> grants, said as it is: an unelevated run gives the account itself full control.
$Granted = if ($Owner.Value -eq 'S-1-5-32-544') { 'administrators-only' } else {
    "administrators and $(Get-Name $Owner) only: this PowerShell is not run as administrator" }
# What this run put in <Tools> before it stopped: Stop-Install names it.
$put = @()
function Stop-Install([string]$why) {
    if ($script:put) {
        Say "No version was installed: $why. Put in $Tools for the next run: $($script:put -join ', ')."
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

# A program's files from its pinned zip (Get-Pinned): unpacked into a folder of this run's own beside <Tools>\<folder>,
# each read back against its entry; kept when the folder there holds those bytes alone, else that folder moved aside and
# this one moved in whole, so nothing else stays (a file put beside them, a half folder a run ended part way left). A
# failure stops the install, saying it; a line says "put there now" only for the bytes read back.
function Put-Pinned([string]$name, [string]$version, [string]$zip, [hashtable]$files, [string]$folder) {
    $id = [guid]::NewGuid().ToString('N')
    $new, $old, $same = "$folder.$id.new", "$folder.$id.old", $false
    try {
        [IO.Directory]::CreateDirectory($new) | Out-Null
        Save-Entries $zip $files $new
        $same = Test-Same $folder $new
        if (-not $same) {
            if (Test-Path -LiteralPath $folder) { Rename-Item -LiteralPath $folder -NewName (Split-Path $old -Leaf) }
            Rename-Item -LiteralPath $new -NewName (Split-Path $folder -Leaf)
        }
    } catch {
        Remove-Item -LiteralPath $new -Recurse -Force -ErrorAction SilentlyContinue
        Stop-Install "$folder could not be put ($name $version): $($_.Exception.Message)"
    }
    Remove-Item -LiteralPath $(if ($same) { $new } else { $old }) -Recurse -Force -ErrorAction SilentlyContinue
    if ($same) { $said = 'kept' } else { $said = 'put there now'; $script:put += "$name $version" }
    Say "$($name.PadRight(13))$folder  ($name $version, the bytes of the zip whose SHA-256 is pinned: $said)"
}

# uv.exe from its pinned zip into <Tools>' root, as Put-Pinned puts a folder: the one there moved aside, never
# overwritten (the service's update may be running it: a program running can be moved), when it is not those bytes.
function Put-File([string]$zip, [string]$entry, [string]$to) {
    $id = [guid]::NewGuid().ToString('N')
    $new, $old, $same = "$to.$id.new", "$to.$id.old", $false
    try {
        Save-Entries $zip @{ (Split-Path $new -Leaf) = $entry } (Split-Path $to)
        $same = (Test-Path -LiteralPath $to -PathType Leaf) -and (Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash -eq
                (Get-FileHash -LiteralPath $new -Algorithm SHA256).Hash
        if (-not $same) {
            if (Test-Path -LiteralPath $to) { Move-Item -LiteralPath $to -Destination $old }
            Move-Item -LiteralPath $new -Destination $to
        }
    } catch {
        Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue
        Stop-Install "$to could not be put (uv $UvVersion): $($_.Exception.Message)"
    }
    Remove-Item -LiteralPath $(if ($same) { $new } else { $old }) -Force -ErrorAction SilentlyContinue
    if ($same) { $said = 'kept' } else { $said = 'put there now'; $script:put += "uv $UvVersion" }
    Say "uv           $to  (uv $UvVersion, the bytes of the zip whose SHA-256 is pinned: $said)"
}

# A file the administrator gives (-Ffmpeg's zip, -Release's, its SHA256SUMS and its bundle), copied to `to` in this run's own
# folder: only the copy is read after, as install_app.py takes a WinSW given. One that cannot be read is said.
function Copy-Given([string]$path, [string]$to) {
    try {
        [IO.Directory]::CreateDirectory((Split-Path $to)) | Out-Null
        Copy-Item -LiteralPath $path -Destination $to
    } catch { Stop-Install "$path could not be read: $($_.Exception.Message)" }
    return $to
}

# The bundle beside a release's zip, refused (`missing` said) when it is not there and when it is larger than any, as
# release.attested_by refuses it: asked of the one given before it is copied, and of the copy or download before gh.
function Assert-Bundle([string]$path, [string]$missing) {
    $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    if (-not $item -or $item.PSIsContainer) { Stop-Install $missing }
    if ($item.Length -gt $MostBundle) {
        Stop-Install "$path is larger than any attestation's bundle ($MostBundle bytes): gh is not given it"
    }
}

# A pinned zip in this run's folder, the one given (-Ffmpeg) copied there, else downloaded; refused unless its SHA-256
# is the pin.
function Get-Pinned([string]$name, [string]$version, [string]$url, [string]$sha256, [string]$given) {
    $zip = Join-Path $staging "$name.zip"
    if ($given) {
        Copy-Given $given $zip | Out-Null
    } else {
        try { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip }
        catch { Stop-Install "$name $version could not be downloaded ($url): $($_.Exception.Message)" }
    }
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $sha256) {
        $which = if ($given) { "$given (-Ffmpeg)" } else { 'downloaded' }
        Stop-Install "the $name zip $which is not $name ${version}'s: its SHA-256 is not the one pinned"
    }
    return $zip
}

# The entries `files` names (its name in `into` -> the entry), each read back: its file's SHA-256 the entry's.
function Save-Entries([string]$zip, [hashtable]$files, [string]$into) {
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        foreach ($leaf in $files.Keys) {
            $entry, $to = $archive.GetEntry($files[$leaf]), (Join-Path $into $leaf)
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $to)
            $stream = $entry.Open()
            try { $sha = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($stream)).Replace('-', '') }
            finally { $stream.Dispose() }
            if ((Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash -ne $sha) { throw "$to, read back, is not the zip's $($files[$leaf])" }
        }
    } finally { $archive.Dispose() }
}

# Whether the folder `there` holds exactly the files of the folder `new`, byte for byte.
function Test-Same([string]$there, [string]$new) {
    if (-not (Test-Path -LiteralPath $there -PathType Container)) { return $false }
    $names = @(Get-ChildItem -LiteralPath $new -Force | ForEach-Object { $_.Name } | Sort-Object)
    $held = @(Get-ChildItem -LiteralPath $there -Force -Recurse | ForEach-Object { $_.FullName.Substring($there.Length + 1) } | Sort-Object)
    if (($names -join '|') -ne ($held -join '|')) { return $false }
    foreach ($leaf in $names) {
        if ((Get-FileHash -LiteralPath (Join-Path $there $leaf) -Algorithm SHA256).Hash -ne
                (Get-FileHash -LiteralPath (Join-Path $new $leaf) -Algorithm SHA256).Hash) { return $false }
    }
    return $true
}

# One run at a time sets <Tools> and puts its programs (steps 2-4): a lock named for the folder, which a second run
# waits for, said, and which Windows lets go of when a run holding it ends part way.
$lock = $null
function Lock-Tools {
    $digest = [Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($Tools.ToLowerInvariant()))
    $name = 'Global\TagPup-installer-' + [BitConverter]::ToString($digest, 0, 8).Replace('-', '')
    # Any process may make the name first: the lock only keeps two runs from taking turns wrong, never what is put.
    try { $script:lock = New-Object Threading.Mutex($false, $name) }
    catch {
        $reason = if ($_.Exception.InnerException) { $_.Exception.InnerException.Message } else { $_.Exception.Message }
        Stop-Install "the lock $name, which keeps two runs from setting $Tools at once, is another process's: $reason"
    }
    $began, $said = [Diagnostics.Stopwatch]::StartNew(), $false
    try {
        while (-not $script:lock.WaitOne(1000)) {
            if (-not $said) { Say "tools        $Tools  (another process holds the lock a run takes to set it: waiting for it)"; $said = $true }
            if ($began.Elapsed.TotalMinutes -ge 60) {
                Stop-Install ("another process has held the lock a run takes to set $Tools for an hour: if it is another " +
                              "run of this installer, let it finish, or end it, and run this again")
            }
        }
    } catch [Threading.AbandonedMutexException] { }   # a run ended part way: this one holds it; what it left is swept
}

# The folders above <Tools>, to its drive's root, read once before it is set: none a junction or a link, each owned by
# one $Trusted names or TrustedInstaller, and none granting anyone else on the folder itself the right to delete it
# (below the root), to delete what is in it, or to change its rights or owner: whoever may could put a folder of their
# own where <Tools> is, between runs or during one. "Create folders" is no such right (C:\ grants it).
function Get-AboveProblem {
    $above = $Trusted + $TrustedInstaller
    $folder = Split-Path $Tools
    if (-not (Test-Path -LiteralPath $folder -PathType Container)) {
        return "$folder, which $Tools (-Tools) is made in, is not there: make it, in a folder only administrators may change"
    }
    while ($folder) {
        if ((Get-Item -LiteralPath $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            return "$folder, above $Tools, is a junction or a link: name the folder it leads to (-Tools)"
        }
        $acl = Get-Acl -LiteralPath $folder
        $owner = $acl.GetOwner([Security.Principal.SecurityIdentifier])
        if ($owner.Value -notin $above) {
            return ("$folder, above $Tools, is owned by $(Get-Name $owner), who may change its rights and put a folder " +
                    "of their own where $Tools is: name a folder in Program Files (-Tools)")
        }
        # DeleteSubdirectoriesAndFiles, ChangePermissions, TakeOwnership, GenericAll; Delete below the root.
        $rights = 0x40 -bor 0x40000 -bor 0x80000 -bor 0x10000000 -bor $(if (Split-Path $folder) { 0x10000 } else { 0 })
        foreach ($rule in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
            if ($rule.AccessControlType -eq 'Allow' -and $rule.IdentityReference.Value -notin $above -and
                    -not ($rule.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly) -and
                    ([int]$rule.FileSystemRights -band $rights)) {
                return ("$folder, above $Tools, lets $(Get-Name $rule.IdentityReference) delete or change it " +
                        "($($rule.FileSystemRights)), and so put a folder of their own where $Tools is: take that " +
                        "right away, or name a folder in Program Files (-Tools)")
            }
        }
        $folder = Split-Path $folder
    }
}

# <Tools> is TagPup's own: set on every run, never asked file by file. Its owner is the one an administrator's
# PowerShell gives what it makes (Administrators); its root protected, granting $Trusted full control and Users read
# and run (New-Security: this run's own folder grants Users nothing); everything beneath reset to inherit it alone.
# icacls /T follows a junction, so the tree is reset only when the root was this installer's: then only an
# administrator ever wrote beneath it (uv's own link to its Python). A <Tools> made otherwise is made again when empty (a folder made by hand for it), refused when
# not: what another account put there would run here, and setting its rights would not take that out.
function New-Security([bool]$users) {
    $set = New-Object Security.AccessControl.DirectorySecurity
    $set.SetOwner($Owner)
    $set.SetAccessRuleProtection($true, $false)
    $all = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    $grants = @($Trusted | ForEach-Object { , @($_, 'FullControl') })
    if ($users) { $grants += , @('S-1-5-32-545', 'ReadAndExecute') }
    foreach ($each in $grants) {
        $set.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule(
            (New-Object Security.Principal.SecurityIdentifier($each[0])), $each[1], $all, 'None', 'Allow')))
    }
    return $set
}
function Test-Ours {
    $acl = Get-Acl -LiteralPath $Tools
    return ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -in $Trusted) -and
           $acl.GetSecurityDescriptorSddlForm('Access') -eq (New-Security $true).GetSecurityDescriptorSddlForm('Access')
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
        [IO.Directory]::CreateDirectory($Tools, (New-Security $true)) | Out-Null
        # Another account made it between the delete and the create: one may, in a folder granting "create
        # folders" (a drive's root does), which Get-AboveProblem does not refuse.
        if (-not (Test-Ours)) { Stop-Install "$Tools was made by another account as this run made it: run this again" }
        Say "tools        $Tools  (made now, $Granted)"
        return
    }
    if (Get-ChildItem -LiteralPath $Tools -Force | Select-Object -First 1) {
        foreach ($set in @(@('/setowner', "*$($Owner.Value)"), @('/reset'))) {
            $done = Invoke-Program "$env:SystemRoot\System32\icacls.exe" (@("$Tools\*") + $set + @('/T', '/Q'))
            if ($done.Code -ne 0) { Stop-Install "the rights of $Tools could not be set: $($done.Out | Select-Object -Last 1)" }
        }
    }
    # What a run ended part way left beside the programs (a folder or file it was putting, one moved aside): never
    # taken, removed; a uv.exe moved aside while the service's update runs it stays for the next run.
    Get-ChildItem -LiteralPath $Tools -Force | Where-Object { $_.Name -match '\.[0-9a-f]{32}\.(new|old)$' } |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
    Say "tools        $Tools  (set again, $Granted)"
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
$why = Get-AboveProblem
if ($why) { Stop-Install $why }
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
    Assert-Bundle (Join-Path (Split-Path $Release) $Bundle) ("$Release has no $Bundle beside it, the attestation's " +
        "bundle the release publishes: its attestation is checked against it alone (gh release download <tag> " +
        "downloads it with the zip)")
}
Say "home         $TagPupHome  (machine.json: $repo, channel $channel)"
Say "install      $To"
if ($Ffmpeg) {
    $Ffmpeg = Resolve-Here $Ffmpeg
    if (-not (Test-Path -LiteralPath $Ffmpeg -PathType Leaf)) {
        Stop-Install "there is no file at $Ffmpeg (-Ffmpeg names ffmpeg $FfmpegVersion's zip, downloaded already: $FfmpegZip)"
    }
}
Say "tools        $Tools  (uv, Python, gh and ffmpeg: $Granted)"

# Every child runs in a folder of this run's own: never the one the installer was started in, whose programs Windows
# would otherwise find before PATH's and whose modules a `python -c` would import. Made with <Tools>' rights, less
# Users' read (never a moment with %TEMP%'s): what is downloaded or copied there is read after it is checked.
$staging = Join-Path ([IO.Path]::GetTempPath()) ('TagPup-installer-' + [guid]::NewGuid().ToString('N'))
$env:NoDefaultCurrentDirectoryInExePath = '1'
[IO.Directory]::CreateDirectory($staging, (New-Security $false)) | Out-Null
Push-Location -LiteralPath $staging
try {
    # 2. <Tools> set, one run at a time; gh, ffmpeg and uv put there from their pinned zips before any of them runs.
    $gh = Join-Path $Tools "$GhIn\gh.exe"
    $ffmpegFolder = Join-Path $Tools $FfmpegIn
    $kept = [IO.Path]::Combine($Tools, $UvIn, 'uv.exe')
    if ((Step $Tools 'set it administrators-only, one run at a time')) {
        Lock-Tools
        Set-Tools
    }
    if ((Step (Split-Path $gh) "download gh $GhVersion ($GhZip), check its SHA-256 and unpack gh.exe into a folder made anew")) {
        Put-Pinned 'gh' $GhVersion (Get-Pinned 'gh' $GhVersion $GhZip $GhSha256 '') $GhFiles (Split-Path $gh)
    }
    $from = if ($Ffmpeg) { "take ffmpeg $FfmpegVersion's zip $Ffmpeg (-Ffmpeg)" } else { "download ffmpeg $FfmpegVersion ($FfmpegZip)" }
    if ((Step $ffmpegFolder "$from, check its SHA-256 and unpack ffmpeg.exe and ffprobe.exe into a folder made anew")) {
        Put-Pinned 'ffmpeg' $FfmpegVersion (Get-Pinned 'ffmpeg' $FfmpegVersion $FfmpegZip $FfmpegSha256 $Ffmpeg) $FfmpegFiles $ffmpegFolder
    }
    if ((Step $kept "download uv $UvVersion ($UvZip), check its SHA-256 and put uv.exe")) {
        Put-File (Get-Pinned 'uv' $UvVersion $UvZip $UvSha256 '') 'uv.exe' $kept
    }

    # 3. Each asked by its full path, never found by name: gh signed in, ffmpeg and ffprobe run, uv says its version.
    if ((Step $Tools 'ask gh whether it is signed in, ffmpeg and ffprobe whether they run and uv its version')) {
        if ((Invoke-Program $gh @('auth', 'status')).Code -ne 0) {
            Stop-Install "gh is not signed in: run `"$gh`" auth login, then this again"
        }
        foreach ($name in @('ffmpeg', 'ffprobe')) {
            $done = Invoke-Program (Join-Path $ffmpegFolder "$name.exe") @('-version')
            if ($done.Code -ne 0) { Stop-Install "$ffmpegFolder\$name.exe does not run (exit $($done.Code)): $($done.Out | Select-Object -Last 1)" }
        }
        if (-not (Test-Uv $kept)) { Stop-Install "the uv in uv $UvVersion's zip does not run as uv $UvVersion" }
    }

    # What this run's children find by name (install_app.py runs uv and gh so): <Tools>' programs and Windows' own,
    # never a folder of the PATH this run was started with; uv's Python and cache in <Tools>, which the service's
    # account reads and cannot write.
    $env:PATH = "$(Split-Path $kept);$(Split-Path $gh);$ffmpegFolder;$env:SystemRoot\System32;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Tools $PythonIn
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:UV_CACHE_DIR = Join-Path $Tools 'cache\uv'

    # 4. Python, through uv.
    $python = "the Python $PythonVersion uv installs into $env:UV_PYTHON_INSTALL_DIR"
    if ((Step $env:UV_PYTHON_INSTALL_DIR "uv python install $PythonVersion --no-bin")) {
        $fresh = -not (Test-Path -LiteralPath $env:UV_PYTHON_INSTALL_DIR)
        # --no-bin: no python3.11.exe in the administrator's own %USERPROFILE%\.local\bin.
        $done = Invoke-Program $kept @('python', 'install', $PythonVersion, '--no-bin')
        if ($done.Code -ne 0) { Stop-Install "uv could not install Python ${PythonVersion}: $($done.Out | Select-Object -Last 1)" }
        $done = Invoke-Program $kept @('python', 'find', $PythonVersion)
        $python = "$($done.Out | Select-Object -Last 1)".Trim()
        if ($done.Code -ne 0 -or -not $python.StartsWith($env:UV_PYTHON_INSTALL_DIR + '\', [StringComparison]::OrdinalIgnoreCase) -or
                -not (Test-Path -LiteralPath $python -PathType Leaf)) {
            Stop-Install "uv installed Python $PythonVersion but does not find it in $env:UV_PYTHON_INSTALL_DIR"
        }
        if ($fresh) { $put += "Python $PythonVersion" }
        Say "python       $python"
    }
    if ($lock) { $lock.ReleaseMutex() }   # <Tools> is set and its programs put: another run may take its turn

    # 5. The release: downloaded or given, verified before anything in it runs.
    $zip = 'the release downloaded'
    if ($Release) {
        $zip = $Release
        if ((Step $staging "copy $Release, its SHA256SUMS and its $Bundle into this run's own folder, and read only the copies")) {
            $zip = Copy-Given $Release (Join-Path $staging "release\$(Split-Path $Release -Leaf)")
            foreach ($name in @('SHA256SUMS', $Bundle)) {
                Copy-Given (Join-Path (Split-Path $Release) $name) (Join-Path $staging "release\$name") | Out-Null
            }
        }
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
                                     '--pattern', "TagPup-$tag.zip", '--pattern', 'SHA256SUMS', '--pattern', $Bundle)
        if ($done.Code -ne 0) { Stop-Install "gh could not download release ${tag}: $($done.Out | Select-Object -Last 1)" }
        $zip = Join-Path $staging "TagPup-$tag.zip"
    }
    $verify = "check its SHA-256 against SHA256SUMS and its attestation ($repo's $SignerWorkflow on $SourceRef) against its $Bundle"
    if ($dry) {
        Step $zip $verify | Out-Null
    } else {
        $name = Split-Path $zip -Leaf
        $listed = Get-Content -LiteralPath (Join-Path (Split-Path $zip) 'SHA256SUMS') |
            Where-Object { ($_ -split '\s+', 2)[1] -eq $name } | Select-Object -First 1
        if (-not $listed -or ($listed -split '\s+', 2)[0] -ne (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash) {
            Stop-Install "$name is not the file its SHA256SUMS names: a download cut short, or changed"
        }
        # Against the bundle published beside the zip alone, never GitHub's API: a release without one is refused.
        $bundled = Join-Path (Split-Path $zip) $Bundle
        Assert-Bundle $bundled "release $name has no $Bundle, the attestation's bundle a release publishes: it is not verified any other way"
        $done = Invoke-Program $gh @('attestation', 'verify', $zip, '--repo', $repo, '--signer-workflow',
                                     "$repo/$SignerWorkflow", '--source-ref', $SourceRef, '--deny-self-hosted-runners',
                                     '--bundle', $bundled)
        if ($done.Code -ne 0) { Stop-Install "gh refused the release's attestation: $($done.Out | Select-Object -Last 1)" }
        $checked = if ($Release) { "$Release  (copied: the copy's" } else { "$zip  (its" }
        Say "release      $checked SHA-256 and attestation checked)"
        $code = Join-Path $staging 'code'
        Expand-Archive -LiteralPath $zip -DestinationPath $code
        # The release GitHub named, never an older attested build served under its name (as install_app's `latest`).
        $named = "$(Get-Content -LiteralPath (Join-Path $code 'VERSION.txt') -TotalCount 1 -ErrorAction SilentlyContinue)".Trim()
        if (-not $Release -and $named -ne $tag) { Stop-Install "the zip GitHub served as release $tag is version $named" }

        # 6. Before anything is installed: what holds -Port ('-': no version to hand over to yet).
        $pinned = Join-Path $staging 'servers'
        if ((Invoke-Shown $python @('-I', '-c', $HandOver, $code, "$Port", '-', $To, $pinned)) -ne 0) {
            Stop-Install ("port $Port is held by what this install does not end (above): end it, or run this again " +
                          "with -Port naming a free one")
        }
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
