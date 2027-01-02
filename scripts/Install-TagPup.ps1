#Requires -PSEdition Desktop
<#
.SYNOPSIS
TagPup's one-time installer on a server, and its repair mode (docs/plans/server-install-and-updates.md, U6 and "The
service installs itself").

.DESCRIPTION
Attached to each release (scripts/build_release.py) and attested with it: check it before running it
(docs/DEVELOPMENT.md, "The server's installer"). Run in an administrator's Windows PowerShell (5.1: it sets rights
through .NET Framework), it works in <Tools> (default Program Files\TagPup) and in a folder of this run's own alone.
It makes the home (-TagPupHome) and the app folder (<home>\app) once, empty, with their rights, and nothing under either
is read, written, removed or opened: the service's account writes both, and a link it put there would steer an
administrator's run. That account installs the release itself, at the host's start (tagpup.deploy.host), as it installs
every update. The run

  1. reads the folders above <Tools> once, and refuses one that is a link or that another account owns or may delete,
     empty or change the rights of: that account could put a folder of its own where <Tools> is. Then sets <Tools>,
     TagPup's own, administrators-only on every run (Set-Tools: owner Administrators, a protected root, every file and
     folder beneath reset to inherit it), one run at a time, never asking file by file who may write it; a <Tools> this
     installer did not make that holds anything is refused, since what another account put there would run here. Then,
     but with -NoService, makes the home and <home>\app (Set-Home), the home apart from <Tools> (neither in the
     other), on an NTFS disk of this machine's own as <Tools> is, the folders above the home read as <Tools>' are:
     each made once, empty, its rights given in the call that makes it and never set after: protected, Administrators
     and SYSTEM full control, NT SERVICE\TagPup Modify (on the folder itself without Delete, so that account can
     neither remove nor rename it), no one else. One it made is left as it is, said; one that is a link is refused (on
     every run: that account may empty <home>\app and make the folder itself a junction); one it did not make is made
     again when empty and refused when it holds anything, nothing granted; one it made whose owner or inheritance was
     changed since, holding files, is refused, what differs said with the command that puts it back. Then puts gh (GitHub's CLI, which checks each release's attestation), ffmpeg and ffprobe, and uv there, each downloaded
     on every run at the version pinned below (or ffmpeg's zip downloaded already, -Ffmpeg, copied) and refused unless
     its zip's SHA-256 is the publisher's: gh and ffmpeg each unpacked into a folder made anew (<Tools>\gh,
     <Tools>\ffmpeg) unless the one there holds those bytes alone, uv.exe at <Tools>' root. Nothing is taken from where
     a program was found, and no script from the network. <Tools>\key, the folder of the key TagPup seals its secrets
     by (tagpup.core.sealing), is made once with rights of its own: protected, Administrators and SYSTEM full control,
     NT SERVICE\TagPup read (with -NoService the account running this, whose window the host runs in), no one else
     (not Users, whom <Tools> grants read and run); given again on every run, the key in it reset to inherit them
     alone, never removed;
  2. asks each by its full path: gh whether it is signed in, ffmpeg and ffprobe whether they run, uv its version;
  3. has uv install Python 3.11.9 into <Tools>\python (tagpup.deploy.environments.PYTHON), the one each version's
     environment is made with and the host runs on: the service's account reads it and cannot change it;
  4. downloads the newest release of -Repo's -Channel with gh (or copies the zip -Release names, SHA256SUMS and the
     attestation's bundle beside it), and checks its SHA-256 and its attestation (this repository's release workflow,
     on main) against that bundle before anything in it runs: a release without one is refused. A file given
     (-Release, -Ffmpeg) may be in a folder another account writes and be changed between two reads: each is copied
     first into this run's own folder, which only administrators may change, and only the copy is read after;
  5. drops it for the host: <Tools>\drop\<tag> (tagpup.deploy.DROP) holds the zip, its SHA256SUMS, its bundle and the
     code it unpacked (Expand-Drop: .NET's zip reader, a zip with an entry outside that folder refused whole), made anew as a program's folder is (kept when it holds those bytes alone); every other drop, and
     what a run ended part way left there, is removed. The service only reads it;
  6. hands over to the dropped release's own scripts/install_app.py --service, which writes in <Tools> alone: the
     host's start.py and files, WinSW's exe and XML naming -Repo, -Channel, -Port, the home and the app folder (named
     only), the key in <Tools>\key when none is there (32 random bytes; one there is kept, since every secret
     sealed by it would no longer open), and at every run <Tools>\trust (tagpup.deploy.TRUST): the Sigstore trust root
     <Tools>\gh gives, so the hand-over needs Sigstore reached, and signer.json naming -Repo's release workflow, what
     the service verifies a release against offline. A run whose gh gives no trust root stops there, said, the trust
     folder as it was (none made where there was none: updates verified online, as before). With -NoService (a desktop rehearsal) it also marks <Tools> so and writes the host's command for a window
     that is not elevated beside the XML; a service install removes both. It registers no service and grants no right.
     Then, but with -NoService, the service is registered through the service manager (Register-TheService, sc.exe;
     WinSW is never run elevated, it would write its log in <app>): as NT SERVICE\TagPup, never LocalSystem, WinSW's
     exe quoted its program, on demand until its privilege, SeChangeNotifyPrivilege alone, is set and the account,
     the program and the privilege are read back; only then automatic, and its restart on failure set last. Every run
     reads them first, before <Tools> is set, and stops when they are not as set, nothing written; one a run ended part
     way (without its restart on failure) is completed; one set otherwise since (disabled, or on demand) is left as it
     is, said, and not started. One left automatic is started (Start-TheService) and its state read back until the
     service manager says RUNNING; one that does not reach it stops the run, naming `sc.exe query TagPup` and WinSW's
     log, said as an install in place whose service is not running. A home holding no machine.json (the run that made
     it, or any run before the owner copies it in) would have its host stop at once: that service is not started,
     said, and the owner starts it (or runs this again) once the home holds machine.json, a name looked at, nothing
     opened. The port then asked of a service started now is said as its first start;
  7. asks over loopback whether a server answers on -Port (/api/server, Get-Answering): what answers decides nothing,
     and only the version it names as one is printed. The host takes the drop at its next start, when it is newer than
     the version the app folder's current.txt names, or mends that version when the drop is of it and its folder or
     environment is missing; a running server's own update check takes a newer release of the channel as it comes.

On a domain controller (its role read from the registry, ProductOptions' ProductType LanmanNT), where a virtual
account reaches the network as the controller's own computer account and Administrators is the domain's (owner, Q2:
"A"), the service runs as the group-managed service account -ServiceAccount names, which the owner made once
(docs/SERVER_SECURITY.md, "On a domain controller", gives the two commands, the KDS root key's among them). The domain
is asked of it before anything is written (Read-ServiceAccount): one that is not a gMSA, has a service principal name,
any delegation, is a member of any group, or that this computer may not use is refused, each reason with the command
that puts it right; -NoService and a run naming no -ServiceAccount are refused there, and -ServiceAccount off one. Its
name and SID then stand for NT SERVICE\TagPup above: the home's rights, the XML's account (install_app.py --account,
--account-sid) and the service's (sc create obj=, no password: the domain keeps it). A run naming another account than
the service was registered with stops before anything is written. Every run there says the one step it cannot take:
the account's 'Log on as a service' right, in the Default Domain Controllers Policy.

Run again, it repairs: gh, ffmpeg, uv, Python, the newest release's drop (kept when it is the same) and the service's
files again, the home, the app folder and the service read and left as they are, the service started when it is not
running, the server left running when it is. Every program it runs is its own download, verified, in <Tools>: none is run from
a folder the service's account (or any other) may write, nor from the folder it was started in, and its children find
programs in <Tools>' folders and System32 alone. Two runs at once take turns on <Tools> (the second waits, said).
-WhatIf prints each step and changes nothing: it runs no program and downloads nothing.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\Install-TagPup.ps1 -TagPupHome D:\TagPup -Repo <owner>/<repo> -WhatIf
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    # The home: a data folder, made here once, empty, with its rights, and nothing in it read or written after. The
    # owner copies machine.json, machine_roots.json and the libraries in after this first run, then starts the service
    # or runs this again (docs/DEVELOPMENT.md); only whether machine.json is there is looked at, by its name.
    [Parameter(Mandatory = $true)][string]$TagPupHome,
    # The repository releases come from, <owner>/<name>, as the administrator types it; the host stops when the home's
    # machine.json names another.
    [Parameter(Mandatory = $true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+\z')][string]$Repo,
    # The channel the release is taken from, and the host's updates: GitHub's latest, or the newest prerelease.
    [ValidateSet('latest', 'prerelease')][string]$Channel = 'latest',
    # The app folder of a -NoService rehearsal; a service's is <home>\app, always (refused here otherwise).
    [string]$To,
    # uv, the base Python, gh and ffmpeg, in a folder only administrators may change; default Program Files\TagPup.
    [string]$Tools,
    # A release's zip already downloaded (SHA256SUMS and attestation.jsonl beside it, as the release publishes them),
    # instead of the newest of -Channel. Not an install with no network: gh reads GitHub's and Sigstore's trusted roots
    # (their TUF hosts) to check the bundle, as it does for every release.
    [string]$Release,
    # The port the service's server answers on: tagpup_web.PORT (the test holds them equal).
    [int]$Port = 8090,
    # WinSW-x64.exe v2.15.0, downloaded already (install_app.py checks its SHA-256); else install_app fetches it.
    [string]$WinSW,
    # ffmpeg's pinned zip (below), downloaded already: checked against the same pin, instead of downloading it.
    [string]$Ffmpeg,
    # A desktop rehearsal: <Tools> marked -NoService, so the host runs in a window that is not elevated, its command
    # written beside the service's XML. It makes no home and registers nothing; the one right it grants is the key's
    # read, to the account running it (Get-KeyReader).
    [switch]$NoService,
    # On a domain controller alone, and required there: the group-managed service account the service runs as, as
    # Get-ADServiceAccount -Identity takes it (docs/SERVER_SECURITY.md, "On a domain controller").
    [string]$ServiceAccount
)
# TLS 1.2 alone, before anything is asked of the network: Windows PowerShell 5.1 on Windows Server 2016's .NET Framework
# 4.6.2 offers SSL 3 and TLS 1.0 alone unless told, which GitHub refuses. Assigned, never OR-ed with what the machine
# offers; no certificate is judged here (no validation callback): Windows' own check stands.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Set-StrictMode -Version 3
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Windows PowerShell's progress bar slows a download many times over
Add-Type -AssemblyName System.IO.Compression.FileSystem

# uv at the version the locks were made with (.github/workflows/tests.yml); the SHA-256 of its Windows zip, taken from
# its release on 2026-12-27 (and the .sha256 file published beside it). Other bytes are refused.
$UvVersion = '0.11.24'
$UvZip = "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip"
$UvSha256 = 'af9573a2e36f7020b18ec5fdde20117aae74bbad3f4acb3dc3fc03319f1aa083'
# gh and ffmpeg alike, each by its publisher's SHA-256: gh's, checked 2026-12-29, in its release's checksums.txt and
# GitHub's digest of the asset; ffmpeg's the one build locks/ffmpeg.json pins (BtbN's win64-gpl month-end autobuild,
# which carries NVENC), checked 2027-01-01 in its release's checksums.sha256 and GitHub's digest of the asset, and
# downloaded from the release $FfmpegMirror of -Repo that mirrors it (a BtbN autobuild is not kept for ever). These are
# the file's values as literals, since nothing of a release runs before it is verified
# (tests/test_github_tests_what_a_server_installs.py holds them equal). The files taken from each zip: their name in
# <Tools>' folder -> the entry.
$GhVersion = '2.102.0'
$GhZip = "https://github.com/cli/cli/releases/download/v$GhVersion/gh_${GhVersion}_windows_amd64.zip"
$GhSha256 = 'ae64e556ecc240b200f7eba60d550e4bb60d78e860e69dd88c449405b86067f4'
$GhFiles = @{ 'gh.exe' = 'bin/gh.exe' }
$FfmpegVersion = 'n9.1-70-g8012bd6348'
$FfmpegMirror = 'ffmpeg-autobuild-2026-12-31-12-43'
$FfmpegZip = "https://github.com/$Repo/releases/download/$FfmpegMirror/ffmpeg-n9.1-70-g8012bd6348-win64-gpl-9.1.zip"
$FfmpegSha256 = 'ba936c68e91db64e31774f1f01d91d205dbeb9f9832efd32d587ff6d71af009c'
$FfmpegFiles = @{ 'ffmpeg.exe' = 'ffmpeg-n9.1-70-g8012bd6348-win64-gpl-9.1/bin/ffmpeg.exe';
                  'ffprobe.exe' = 'ffmpeg-n9.1-70-g8012bd6348-win64-gpl-9.1/bin/ffprobe.exe' }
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
# tagpup.deploy's DROP, DROP_CODE and ZIP (the test holds them equal): where in <Tools> the release this run verified is
# dropped for the host, the folder of the code it unpacked there, and the zip's name.
$DropIn, $DropCode, $ZipName = 'drop', 'code', 'TagPup-{0}.zip'
# The service as install_app.py spells it (SERVICE_ID, SERVICE; the test holds them equal): its name, whose virtual
# account (NT SERVICE\TagPup) it runs as, and WinSW's folder in <Tools>; the service manager that registers it, by its
# full path; and the one privilege its account keeps (SeImpersonatePrivilege, a service's by default, is no boundary
# from SYSTEM).
$ServiceName, $ServiceIn = 'TagPup', 'service'
$Sc = "$env:SystemRoot\System32\sc.exe"
$Privilege = 'SeChangeNotifyPrivilege'
# <Tools>' folders, as tagpup.deploy.host spells them (PROGRAMS, UV_PYTHON; the test holds them equal).
$UvIn, $GhIn, $FfmpegIn, $PythonIn = '', 'gh', 'ffmpeg', 'python'
# tagpup.deploy's KEY_FOLDER and KEY_NAME (tests/test_the_key_file_on_windows.py holds them equal): the folder in <Tools>
# of the key the service seals its secrets by, which the host names to its server (TAGPUP_KEY), and the key's file.
$KeyIn, $KeyName = 'key', 'tagpup-key'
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
# The SID of the service's virtual account, as Windows derives it (tagpup.deploy.host.service_sid, which the test holds
# equal): known before the service is registered, which the home is made before.
$Account = "NT SERVICE\$ServiceName"
$AccountSid = & {
    $digest = [Security.Cryptography.SHA1]::Create().ComputeHash([Text.Encoding]::Unicode.GetBytes($ServiceName.ToUpperInvariant()))
    'S-1-5-80-' + ((0..4 | ForEach-Object { [BitConverter]::ToUInt32($digest, 4 * $_) }) -join '-')
}
# Whether this machine is a domain controller (ProductType LanmanNT: WinNT a workstation, ServerNT a member server),
# read from the registry, no module loaded. On one the service runs as the gMSA -ServiceAccount names, whose name and
# SID replace $Account's and $AccountSid's once the domain is asked of it (Read-ServiceAccount).
$Controller = (Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\ProductOptions').ProductType -eq 'LanmanNT'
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

# A folder of <Tools> made anew (a program's from its pinned zip, the release's drop): `fill` puts its files into a
# folder of this run's own beside it, each read back; kept when the folder there holds those bytes alone, else that
# folder moved aside and this one moved in whole, so nothing else stays (a file put beside them, a half folder a run
# ended part way left). A failure stops the install, saying it; 'put there now' is said only of the bytes put.
function Put-Folder([string]$what, [string]$folder, [scriptblock]$fill) {
    $id = [guid]::NewGuid().ToString('N')
    $new, $old, $same = "$folder.$id.new", "$folder.$id.old", $false
    try {
        [IO.Directory]::CreateDirectory($new) | Out-Null
        & $fill $new | Out-Null
        $same = Test-Same $folder $new
        if (-not $same) {
            if (Test-Path -LiteralPath $folder) { Rename-Item -LiteralPath $folder -NewName (Split-Path $old -Leaf) }
            Rename-Item -LiteralPath $new -NewName (Split-Path $folder -Leaf)
        }
    } catch {
        Remove-Item -LiteralPath $new -Recurse -Force -ErrorAction SilentlyContinue
        Stop-Install "$folder could not be put ($what): $($_.Exception.Message)"
    }
    Remove-Item -LiteralPath $(if ($same) { $new } else { $old }) -Recurse -Force -ErrorAction SilentlyContinue
    if ($same) { return 'kept' }
    $script:put += $what
    return 'put there now'
}

# A program's files from its pinned zip (Get-Pinned), in a folder made anew (Put-Folder).
function Put-Pinned([string]$name, [string]$version, [string]$zip, [hashtable]$files, [string]$folder) {
    $said = Put-Folder "$name $version" $folder { param($into) Save-Entries $zip $files $into }
    Say "$($name.PadRight(13))$folder  ($name $version, the bytes of the zip whose SHA-256 is pinned: $said)"
}

# The release this run verified, dropped for the host in <Tools>\drop\<tag> (Put-Folder): the zip under its version's
# name, its SHA256SUMS and its bundle, and the code unpacked from it. Every other drop, and what a run ended part way
# left beside it, is removed: the host takes the newest drop, and only this run's is one. Its folder.
function Put-Drop([string]$zip, [string]$tag) {
    $drops = Join-Path $Tools $DropIn
    [IO.Directory]::CreateDirectory($drops) | Out-Null
    $folder, $leaf = (Join-Path $drops $tag), ($ZipName -f $tag)
    $said = Put-Folder "release $tag" $folder {
        param($into)
        Copy-Item -LiteralPath $zip -Destination (Join-Path $into $leaf)
        foreach ($name in @('SHA256SUMS', $Bundle)) {
            Copy-Item -LiteralPath (Join-Path (Split-Path $zip) $name) -Destination (Join-Path $into $name)
        }
        Expand-Drop (Join-Path $into $leaf) (Join-Path $into $DropCode)
    }
    Get-ChildItem -LiteralPath $drops -Force | Where-Object { $_.Name -cne $tag } |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
    $left = @(Get-ChildItem -LiteralPath $drops -Force | Where-Object { $_.Name -cne $tag } | ForEach-Object { $_.Name })
    Say "drop         $folder  (release $tag, its SHA256SUMS and $Bundle, and the code it unpacked: $said)"
    if ($left) { Say "             could not remove $($left -join ', ') from ${drops}: in use; the next run removes it" }
    return $folder
}

# A verified release's zip unpacked into `into` by .NET's zip reader (never Expand-Archive): every entry's name judged
# before anything is written, and the zip refused whole, nothing written, when one names a stream (`:`, which NTFS reads
# as a file's alternate data stream) or resolves to a full path outside `into`, as tagpup.deploy.release refuses a
# member when the host takes the drop.
function Expand-Drop([string]$zip, [string]$into) {
    $root = [IO.Path]::GetFullPath($into).TrimEnd('\') + '\'
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        $refused, $files = @(), @()
        foreach ($entry in $archive.Entries) {
            $to = $null
            if (-not $entry.FullName.Contains(':')) {
                try { $to = [IO.Path]::GetFullPath([IO.Path]::Combine($root, $entry.FullName)) } catch { }   # a name no path holds
            }
            if ($to -and $to.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { $files += , @($entry, $to) }
            else { $refused += $entry.FullName }
        }
        if ($refused) {
            throw "its zip holds entries outside the folder it is unpacked into, so none of it is: $(@($refused | Select-Object -First 5) -join ', ')"
        }
        foreach ($pair in $files) {
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($pair[1])) | Out-Null
            if (-not $pair[1].EndsWith('\')) { [IO.Compression.ZipFileExtensions]::ExtractToFile($pair[0], $pair[1]) }   # else a folder's entry
        }
    } finally { $archive.Dispose() }
}

# The first line of a verified zip's VERSION.txt, read from the zip: the version it is ('' when it has none).
function Get-ZipVersion([string]$zip) {
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        $entry = $archive.GetEntry('VERSION.txt')
        if (-not $entry) { return '' }
        $reader = New-Object IO.StreamReader($entry.Open())
        try { return "$($reader.ReadLine())".Trim() } finally { $reader.Dispose() }
    } finally { $archive.Dispose() }
}

# Whether the entry `entry` of a verified zip holds `text` (false when it has no such entry).
function Test-ZipHolds([string]$zip, [string]$entry, [string]$text) {
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        $found = $archive.GetEntry($entry)
        if (-not $found) { return $false }
        $reader = New-Object IO.StreamReader($found.Open())
        try { return $reader.ReadToEnd().Contains($text) } finally { $reader.Dispose() }
    } finally { $archive.Dispose() }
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
        catch {
            $why = $_.Exception.Message
            if ($_.Exception -is [Net.WebException] -and $_.Exception.Status -eq [Net.WebExceptionStatus]::SecureChannelFailure) {
                $why = ("no TLS 1.2 connection could be made, and TLS 1.2 is the one protocol this installer speaks: it may " +
                        "be turned off for this machine's client (HKLM\SYSTEM\CurrentControlSet\Control\" +
                        "SecurityProviders\SCHANNEL\Protocols\TLS 1.2\Client), or refused by a proxy on the way")
            }
            Stop-Install "$name $version could not be downloaded ($url): $why"
        }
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

# Whether the folder `there` holds exactly the files and folders of the folder `new`, each file byte for byte.
function Test-Same([string]$there, [string]$new) {
    if (-not (Test-Path -LiteralPath $there -PathType Container)) { return $false }
    $names = @(Get-ChildItem -LiteralPath $new -Force -Recurse | ForEach-Object { $_.FullName.Substring($new.Length + 1) } | Sort-Object)
    $held = @(Get-ChildItem -LiteralPath $there -Force -Recurse | ForEach-Object { $_.FullName.Substring($there.Length + 1) } | Sort-Object)
    if (($names -join '|') -ne ($held -join '|')) { return $false }
    foreach ($path in $names) {
        $mine, $theirs = (Join-Path $new $path), (Join-Path $there $path)
        if ((Test-Path -LiteralPath $mine -PathType Container) -ne (Test-Path -LiteralPath $theirs -PathType Container)) { return $false }
        if ((Test-Path -LiteralPath $mine -PathType Leaf) -and (Get-FileHash -LiteralPath $theirs -Algorithm SHA256).Hash -ne
                (Get-FileHash -LiteralPath $mine -Algorithm SHA256).Hash) { return $false }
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

# The folders above <Tools> (and above the home), to its drive's root, read once before it is set: none a junction or a
# link, each owned by one $Trusted names or TrustedInstaller, and none granting anyone else on the folder itself the
# right to delete it (below the root), to delete what is in it, or to change its rights or owner: whoever may could put
# a folder of their own where `path` is, between runs or during one. "Create folders" is no such right (C:\ grants it).
function Get-AboveProblem([string]$path, [string]$flag, [string]$instead) {
    $above = $Trusted + $TrustedInstaller
    $folder = Split-Path $path
    if (-not (Test-Path -LiteralPath $folder -PathType Container)) {
        return "$folder, which $path ($flag) is made in, is not there: make it, in a folder only administrators may change"
    }
    while ($folder) {
        if ((Get-Item -LiteralPath $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            return "$folder, above $path, is a junction or a link: name the folder it leads to ($flag)"
        }
        $acl = Get-Acl -LiteralPath $folder
        $owner = $acl.GetOwner([Security.Principal.SecurityIdentifier])
        if ($owner.Value -notin $above) {
            return ("$folder, above $path, is owned by $(Get-Name $owner), who may change its rights and put a folder " +
                    "of their own where $path is: $instead")
        }
        # DeleteSubdirectoriesAndFiles, ChangePermissions, TakeOwnership, GenericAll; Delete below the root.
        $rights = 0x40 -bor 0x40000 -bor 0x80000 -bor 0x10000000 -bor $(if (Split-Path $folder) { 0x10000 } else { 0 })
        foreach ($rule in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
            if ($rule.AccessControlType -eq 'Allow' -and $rule.IdentityReference.Value -notin $above -and
                    -not ($rule.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly) -and
                    ([int]$rule.FileSystemRights -band $rights)) {
                return ("$folder, above $path, lets $(Get-Name $rule.IdentityReference) delete or change it " +
                        "($($rule.FileSystemRights)), and so put a folder of their own where $path is: take that " +
                        "right away, or $instead")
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
    # Each thing in it but the key's folder, whose rights are its own (Set-KeyFolder): reset, it would inherit Users'
    # read for a moment.
    foreach ($each in @(Get-ChildItem -LiteralPath $Tools -Force | Where-Object { $_.Name -ne $KeyIn })) {
        foreach ($set in @(@('/setowner', "*$($Owner.Value)"), @('/reset'))) {
            $done = Invoke-Program "$env:SystemRoot\System32\icacls.exe" (@($each.FullName) + $set + @('/T', '/Q'))
            if ($done.Code -ne 0) { Stop-Install "the rights of $Tools could not be set: $($done.Out | Select-Object -Last 1)" }
        }
    }
    # What a run ended part way left beside the programs (a folder or file it was putting, one moved aside): never
    # taken, removed; a uv.exe moved aside while the service's update runs it stays for the next run.
    Get-ChildItem -LiteralPath $Tools -Force | Where-Object { $_.Name -match '\.[0-9a-f]{32}\.(new|old)$' } |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
    Say "tools        $Tools  (set again, $Granted)"
}

# Who reads the key, the account its server runs as: the service's; with -NoService (a rehearsal, no service) the
# account running this, whose window the host is started in, not elevated (tagpup.deploy.account), its server that
# account too. Its SID and its name said. Read at each use: a domain controller's gMSA replaces $AccountSid.
function Get-KeyReader {
    if ($NoService) {
        $me = [Security.Principal.WindowsIdentity]::GetCurrent().User
        return @($me.Value, (Get-Name $me))
    }
    return @($AccountSid, $Account)
}
# <Tools>\key: the folder of the key the service seals its secrets by (tagpup.core.sealing), which install_app.py
# --service makes in it (step 6) and which inherits these rights: protected, $Trusted full control, the key's reader
# (Get-KeyReader) read, no one else (Users, whom <Tools> grants read and run, not: the key opens every connected account's
# token). Made once; on every run after, its rights given again and what is in it reset to inherit them alone (only an
# administrator writes <Tools>, so what is in it is this installer's and install_app.py's); Set-Tools' reset of <Tools>
# passes it by. Nothing in it is ever removed here: the connected accounts sealed by the key would each sign in again.
function New-KeySecurity {
    $set = New-Object Security.AccessControl.DirectorySecurity
    $set.SetOwner($Owner)
    $set.SetAccessRuleProtection($true, $false)
    $all = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    $reader = (Get-KeyReader)[0]
    $grants = @($Trusted | ForEach-Object { , @($_, 'FullControl') })
    if ($Trusted -notcontains $reader) { $grants += , @($reader, 'Read') }   # an unelevated rehearsal's: its $Owner
    foreach ($each in $grants) {
        $set.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule(
            (New-Object Security.Principal.SecurityIdentifier($each[0])), $each[1], $all, 'None', 'Allow')))
    }
    return $set
}
function Set-KeyFolder {
    $folder = Join-Path $Tools $KeyIn
    $said = "$Granted, and $((Get-KeyReader)[1]) may read it; no Users"
    if (-not (Test-Path -LiteralPath $folder)) {   # made with its rights, never a moment with <Tools>'
        [IO.Directory]::CreateDirectory($folder, (New-KeySecurity)) | Out-Null
        Say "key          $folder  (made now, ${said}: install_app.py makes $KeyName in it)"
        return
    }
    [IO.Directory]::SetAccessControl($folder, (New-KeySecurity))
    foreach ($each in @(Get-ChildItem -LiteralPath $folder -Force)) {
        $done = Invoke-Program "$env:SystemRoot\System32\icacls.exe" @($each.FullName, '/reset', '/Q')
        if ($done.Code -ne 0) { Stop-Install "the rights of $($each.FullName) could not be set: $($done.Out | Select-Object -Last 1)" }
    }
    Say "key          $folder  (set again, $said)"
}

# The rights the home and the app folder are made with (Set-Home): protected; $Trusted full control; the service's
# account Modify, on the folder itself without Delete, so it may neither remove nor rename it, and inherit-only on
# everything beneath. That account keeps WriteData and WriteAttributes on the folder itself, all NTFS asks to make an
# empty folder a junction, and may empty <home>\app (what is in it inherits Delete): what holds is Set-Home's look on
# every run, which refuses either folder as a link before anything is read or written. No one else: not Users, not the
# owner's own sign-in (owner, 2026-12-30, "No other account").
function New-HomeSecurity {
    $set = New-Object Security.AccessControl.DirectorySecurity
    $set.SetOwner($Owner)
    $set.SetAccessRuleProtection($true, $false)
    $all = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    foreach ($sid in $Trusted) {
        $set.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule(
            (New-Object Security.Principal.SecurityIdentifier($sid)), 'FullControl', $all, 'None', 'Allow')))
    }
    $account = New-Object Security.Principal.SecurityIdentifier($AccountSid)
    $modify = [Security.AccessControl.FileSystemRights]::Modify
    $root = [Security.AccessControl.FileSystemRights]([int]$modify -band -bnot [int][Security.AccessControl.FileSystemRights]::Delete)
    $set.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($account, $root, 'None', 'None', 'Allow')))
    $set.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($account, $modify, $all, 'InheritOnly', 'Allow')))
    return $set
}

# A folder's rights against those Set-Home makes one with. Differs: what is not as made (its owner, its protection, an
# entry it lacks), each said with the command that puts it back, on the folder itself alone; Extra: the ACEs it grants
# beyond them, as SDDL (Explorer's "Continue" adds one for the account that opens the folder, for good); Ours: whether it
# carries an entry of the service's account, which only this installer grants, or is protected with every other entry
# Set-Home gives (the account's taken away since). It reads the folder's own rights alone.
function Read-Home([string]$folder) {
    $acl = Get-Acl -LiteralPath $folder
    $sddl = $acl.GetSecurityDescriptorSddlForm('Access')
    $held = @([regex]::Matches($sddl, '\([^)]*\)') | ForEach-Object { $_.Value })
    $made = @([regex]::Matches((New-HomeSecurity).GetSecurityDescriptorSddlForm('Access'), '\([^)]*\)') | ForEach-Object { $_.Value })
    $owner, $differs = $acl.GetOwner([Security.Principal.SecurityIdentifier]), @()
    if ($owner.Value -notin $Trusted) {
        $differs += "its owner is $(Get-Name $owner) (icacls `"$folder`" /setowner *$($Owner.Value) puts it back)"
    }
    if ($sddl -notmatch '^D:P') { $differs += "it inherits the folder above's rights (icacls `"$folder`" /inheritance:r puts it back)" }
    $lacks = @($made | Where-Object { $_ -notin $held })
    if ($lacks.Count) {
        $grants = @($lacks | ForEach-Object {   # an entry Set-Home gives, as icacls /grant spells it
            $ace = (New-Object Security.AccessControl.RawSecurityDescriptor("D:$_")).DiscretionaryAcl[0]
            $reach = if ([int]$ace.AceFlags -band 2) { '(OI)(CI)' } else { '' }
            if ([int]$ace.AceFlags -band 8) { $reach += '(IO)' }
            $right = switch ($ace.AccessMask) { 0x1f01ff { 'F' } 0x1301bf { 'M' } default { '(RX,W)' } }
            "`"*$($ace.SecurityIdentifier):$reach$right`""
        })
        $differs += "it no longer grants $($lacks -join ' ') (icacls `"$folder`" /grant $($grants -join ' ') puts it back)"
    }
    $granted = @($held | Where-Object { $_.EndsWith(";$AccountSid)") }).Count
    $others = @($lacks | Where-Object { -not $_.EndsWith(";$AccountSid)") }).Count
    return @{ Differs = $differs; Extra = @($held | Where-Object { $_ -notin $made })
              Ours = [bool]($granted -or ($sddl -match '^D:P' -and -not $others)) }
}

# The home, then <home>\app: made by this installer once, empty, its rights (New-HomeSecurity) given in the call that
# makes it, never set on a folder that is there, so no grant reaches through a link to another folder, nor into what the
# service's account put in it. One it made, carrying them, is left as it is, said, a right given since named with the
# one command that takes it away (on the folder itself, never /T, whose walk would follow a link); one that is a link
# is refused; one that differs (another's, or this installer's with its owner or inheritance changed since) is made
# again when empty, and refused when it holds anything, nothing granted, what differs said: what is in it keeps the
# rights it has (a data drive's Authenticated Users Modify, inherited). Nothing in either is opened.
function Set-Home([string]$folder, [string]$what) {
    $item = Get-Item -LiteralPath $folder -Force -ErrorAction SilentlyContinue
    if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Stop-Install "$folder ($what) is a junction or a link: name the folder itself (-TagPupHome)"
    }
    if ($item -and -not $item.PSIsContainer) { Stop-Install "$folder ($what) is a file: name a folder (-TagPupHome)" }
    if ($item) {
        $held = Read-Home $folder
        if (-not $held.Differs.Count) {
            $also = ''
            if ($held.Extra.Count) {   # explicit, each: the folder is protected, inheriting nothing
                $sids = @($held.Extra | ForEach-Object {
                    "*$((New-Object Security.AccessControl.RawSecurityDescriptor("D:$_")).DiscretionaryAcl[0].SecurityIdentifier)" } |
                    Select-Object -Unique)
                $also = ("; it also grants $($held.Extra -join ' '), given since, as Explorer's Continue gives the account " +
                         "that opens it: icacls `"$folder`" /remove:g $($sids -join ' ') takes it away, on the folder itself " +
                         "alone, never /T")
            }
            Say "$($what.PadRight(13))$folder  (made by this installer, its rights as it made them: left as it is$also)"
            return
        }
        try { [IO.Directory]::Delete($folder, $false) }
        catch {
            if ($_.Exception.GetBaseException().HResult -ne -2147024751) {   # not ERROR_DIR_NOT_EMPTY
                Stop-Install ("$folder ($what) is not as this installer makes it ($($held.Differs -join '; ')) and could " +
                              "not be removed to be made again: $($_.Exception.GetBaseException().Message)")
            }
            if ($held.Ours) {
                Stop-Install ("$folder ($what) was made by this installer and holds files, but $($held.Differs -join '; '): " +
                              "nothing is granted or changed on it here. Put that back on the folder itself alone (never " +
                              "/T), then run this again")
            }
            Stop-Install ("$folder ($what) holds files and was not made by this installer ($($held.Differs -join '; ')): " +
                          "no right is granted on it, since what is in it would keep the rights it has. Name a new " +
                          "folder (-TagPupHome), or empty it and copy what it held in after this run")
        }
    }
    [IO.Directory]::CreateDirectory($folder, (New-HomeSecurity)) | Out-Null
    # Another account made it, or a link, between the look and the make: CreateDirectory takes a folder there as made.
    $item = Get-Item -LiteralPath $folder -Force
    $held = if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { $null } else { Read-Home $folder }
    if (-not $held -or $held.Differs.Count -or $held.Extra.Count) { Stop-Install "$folder was made by another account as this run made it: run this again" }
    Say "$($what.PadRight(13))$folder  (made now, empty: $HomeGranted)"
}

# The gMSA `name` as the domain has it (the ActiveDirectory module, a domain controller's own): its name as the service
# manager spells it (DOMAIN\name$), its SID, its object class, its service principal names, each kind of delegation
# (unconstrained, protocol transition, the services it may delegate to, the accounts that may act for others to it), the
# groups it is a member of (MemberOf: its primary group is not among them) and its primary group's RID, the accounts
# that may read its password (PrincipalsAllowedToRetrieveManagedPassword, as distinguished names) and this computer's
# own distinguished name, and whether this computer may use it (Test-ADServiceAccount). One the domain does not answer
# stops the run.
function Get-ServiceAccountFacts([string]$name) {
    try {
        Import-Module ActiveDirectory -ErrorAction Stop
        $found = Get-ADServiceAccount -Identity $name -ErrorAction Stop -Properties ServicePrincipalNames,
            TrustedForDelegation, TrustedToAuthForDelegation, 'msDS-AllowedToDelegateTo',
            'msDS-AllowedToActOnBehalfOfOtherIdentity', MemberOf, PrimaryGroupID, PrincipalsAllowedToRetrieveManagedPassword
        $usable = [bool](Test-ADServiceAccount -Identity $name -ErrorAction Stop)
        $said = $found.SID.Translate([Security.Principal.NTAccount]).Value
        $computer = (Get-ADComputer -Identity $env:COMPUTERNAME -ErrorAction Stop).DistinguishedName
    } catch {
        Stop-Install "the domain did not say what $name (-ServiceAccount) is (Get-ADServiceAccount -Identity $name): $($_.Exception.Message)"
    }
    return [pscustomobject]@{ Name = $said; Sid = "$($found.SID)"; Class = "$($found.ObjectClass)"
        Spns = @($found.ServicePrincipalNames); Unconstrained = [bool]$found.TrustedForDelegation
        Transition = [bool]$found.TrustedToAuthForDelegation; DelegatesTo = @($found.'msDS-AllowedToDelegateTo')
        ActedFor = [bool]$found.'msDS-AllowedToActOnBehalfOfOtherIdentity'; Groups = @($found.MemberOf)
        PrimaryGroup = [int]$found.PrimaryGroupID; Retrievers = @($found.PrincipalsAllowedToRetrieveManagedPassword)
        Computer = "$computer"; Usable = $usable }
}
# On a domain controller, the gMSA -ServiceAccount names, judged before anything is written: a group-managed service
# account, no service principal name (anyone in the domain could ask a ticket for it), no delegation of any kind, in no
# group (what a group grants is the domain's to widen) and its primary group Domain Computers (515), its password read
# by this computer alone (another that reads it acts as the account), usable by this computer. Refused, each reason with
# its command;
# else $Account and $AccountSid become its name and SID, which the home's rights, the XML and the service take.
function Read-ServiceAccount([string]$name) {
    $facts = Get-ServiceAccountFacts $name
    $why = @()
    if ($facts.Class -ne 'msDS-GroupManagedServiceAccount') {
        $why += "it is a $($facts.Class), not a group-managed service account: make one as docs/SERVER_SECURITY.md, 'On a domain controller', says (New-ADServiceAccount)"
    }
    if (@($facts.Spns).Count) {
        $why += "it has service principal names ($(@($facts.Spns) -join ', ')), which let any account of the domain ask a ticket for it: Set-ADServiceAccount -Identity $name -Clear servicePrincipalName"
    }
    if ($facts.Unconstrained) { $why += "it is trusted for delegation to any service: Set-ADAccountControl -Identity $name -TrustedForDelegation `$false" }
    if ($facts.Transition) { $why += "it may act for any user (protocol transition): Set-ADAccountControl -Identity $name -TrustedToAuthForDelegation `$false" }
    if (@($facts.DelegatesTo).Count) { $why += "it may delegate to $(@($facts.DelegatesTo) -join ', '): Set-ADServiceAccount -Identity $name -Clear msDS-AllowedToDelegateTo" }
    if ($facts.ActedFor) { $why += "other accounts may act for users to it: Set-ADServiceAccount -Identity $name -PrincipalsAllowedToDelegateToAccount `$null" }
    foreach ($group in @($facts.Groups)) { $why += "it is a member of $group`: Remove-ADGroupMember -Identity '$group' -Members '$($facts.Sid)'" }
    if ($facts.PrimaryGroup -ne 515) {
        $why += "its primary group is not Domain Computers (primaryGroupID $($facts.PrimaryGroup)): Add-ADGroupMember -Identity 'Domain Computers' -Members '$($facts.Sid)'; Set-ADServiceAccount -Identity $name -Replace @{primaryGroupID=515}"
    }
    $others = @(@($facts.Retrievers) | Where-Object { $_ -ne $facts.Computer })
    if ($others.Count) {
        $why += "accounts other than this computer may read its password, and so act as it ($($others -join '; ')): Set-ADServiceAccount -Identity $name -PrincipalsAllowedToRetrieveManagedPassword '$env:COMPUTERNAME$'"
    }
    if (-not $facts.Usable) {
        $why += "this computer may not use it (Test-ADServiceAccount): Set-ADServiceAccount -Identity $name -PrincipalsAllowedToRetrieveManagedPassword '$env:COMPUTERNAME$'"
    }
    if ($why) { Stop-Install "the service account $name (-ServiceAccount) is refused: $($why -join '; ')" }
    $script:Account, $script:AccountSid = $facts.Name, $facts.Sid
}

# sc.exe, given `arguments`: (its exit code, its output's lines). Its command line is spelled as a C program reads it,
# each argument quoted when it holds a blank or a quote (a quote in one escaped): PowerShell 5.1 passes a quote inside an
# argument as it is, which would cut the service's quoted program in two.
function Invoke-Sc([string[]]$arguments) {
    $line = ($arguments | ForEach-Object {
        if ($_ -notmatch '[\s"]') { $_ } else { '"' + (($_ -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"' }
    }) -join ' '
    $start = New-Object Diagnostics.ProcessStartInfo($Sc, $line)
    $start.UseShellExecute, $start.CreateNoWindow = $false, $true
    $start.RedirectStandardOutput, $start.RedirectStandardError = $true, $true
    $process = [Diagnostics.Process]::Start($start)
    $errors = $process.StandardError.ReadToEndAsync()
    $out = $process.StandardOutput.ReadToEnd()
    $process.WaitForExit()
    return @{ Code = $process.ExitCode; Out = @("$out`n$($errors.Result)" -split "`r?`n" | Where-Object { $_.Trim() }) }
}

# The service as the service manager has it (sc qc, sc qprivs): its account, its program, its start type (2 automatic,
# 3 on demand, 4 disabled; Said as sc says it), its required privileges and whether it is restarted when it ends
# failing (sc qfailure); $null when there is none. One it cannot say stops the run.
function Read-TheService {
    $done = Invoke-Sc @('qc', $ServiceName)
    if ($done.Code -eq 1060) { return $null }   # ERROR_SERVICE_DOES_NOT_EXIST
    if ($done.Code -ne 0) {
        Stop-Install "the service manager did not say how $ServiceName is set (sc qc, exit $($done.Code)): $($done.Out | Select-Object -Last 1)"
    }
    $restarts = Invoke-Sc @('qfailure', $ServiceName)
    if ($restarts.Code -ne 0) {
        Stop-Install "the service manager did not say $ServiceName's failure actions (sc qfailure, exit $($restarts.Code)): $($restarts.Out | Select-Object -Last 1)"
    }
    $fields = @{}
    foreach ($each in $done.Out) { if ($each -match '^\s*([A-Z_]+)\s*:\s*(.*)$') { $fields[$Matches[1]] = $Matches[2].Trim() } }
    $asked = Invoke-Sc @('qprivs', $ServiceName)
    if ($asked.Code -ne 0) {
        Stop-Install "the service manager did not say $ServiceName's privileges (sc qprivs, exit $($asked.Code)): $($asked.Out | Select-Object -Last 1)"
    }
    return @{ Restarts = [bool]($restarts.Out -match 'RESTART --'); Account = "$($fields['SERVICE_START_NAME'])"; Image = "$($fields['BINARY_PATH_NAME'])"
              Start = "$($fields['START_TYPE'])".Split(' ')[0]; Said = "$($fields['START_TYPE'])" -replace '\s+', ' '
              Privileges = (@([regex]::Matches(($asked.Out -join "`n"), '\bSe[A-Za-z]+Privilege\b') | ForEach-Object { $_.Value }) -join ', ') }
}

# Why the service is not as this installer registers it: its account or its program another (someone changed it, or
# registered another service under its name), or, `automatic`, its privileges more than $Privilege. '' when it is.
function Get-ServiceProblem($service, [bool]$automatic) {
    if ($service.Account -ne $Account) { return "runs as $($service.Account), not $Account" }
    if ($service.Image -ne $Image) { return "runs $($service.Image), not $Image" }
    if ($automatic -and $service.Privileges -ne $Privilege) {
        return "starts automatically holding $(if ($service.Privileges) { $service.Privileges } else { "an account's default privileges" }), not $Privilege alone"
    }
    return ''
}
# The run stops when the service is not as this installer registers it (Get-ServiceProblem), changing nothing of it:
# read before <Tools> is set, so nothing is written for a service someone changed, and again as it is registered.
function Assert-TheService($service) {
    $why = Get-ServiceProblem $service ($service.Start -eq '2')
    if ($why) {
        Stop-Install ("the service $ServiceName $why`: this run changes nothing of it. Stop and remove it (`"$Sc`" stop " +
                      "$ServiceName, then `"$Sc`" delete $ServiceName), then run this again")
    }
}

# The service, through the service manager alone: registered as $Account, never LocalSystem, on demand; its privilege
# set; the account, the program and the privilege read back; only then automatic (delayed); and last, started again by
# the service manager when WinSW ends failing (install_app.py's XML says the same delays: the test holds them equal).
# That restart, set last, is what says a run finished: one without it, on demand or automatic, was ended part way and is
# completed. A finished one that is automatic is read back and left as it is; one set otherwise since (disabled, or on
# demand, as an administrator sets it to keep the server shut) left as it is, said, never set automatic here, and not
# started. Whether it is automatic: the one Start-TheService starts.
function Register-TheService {
    $service, $did = (Read-TheService), 'completed now: left unfinished by a run that ended part way'
    if (-not $service) {
        $done = Invoke-Sc @('create', $ServiceName, 'binPath=', $Image, 'obj=', $Account, 'start=', 'demand', 'DisplayName=', 'TagPup')
        if ($done.Code -ne 0) {
            Stop-Install "the service manager did not register $ServiceName (sc create, exit $($done.Code)): $($done.Out | Select-Object -Last 1)"
        }
        $service, $did = (Read-TheService), 'registered now'
        if (-not $service) { Stop-Install "the service manager registered $ServiceName, then did not know it" }
    }
    Assert-TheService $service
    if ($service.Start -ne '2' -and ($service.Start -ne '3' -or $service.Restarts)) {
        Say ("service      $ServiceName  ($Account, its program $Image, START_TYPE $($service.Said) as it was set: left " +
             "as it is, never set automatic here, nor started; `"$Sc`" config $ServiceName start= delayed-auto makes it automatic)")
        return $false
    }
    if ($service.Start -eq '3') {
        $done = Invoke-Sc @('privs', $ServiceName, $Privilege)
        if ($done.Code -ne 0) {
            Stop-Install "the service manager did not set $ServiceName's privs (exit $($done.Code)), left on demand: $($done.Out | Select-Object -Last 1)"
        }
        $service = Read-TheService
        $why = if ($service) { Get-ServiceProblem $service $true } else { 'is gone' }
        if ($why) { Stop-Install "the service $ServiceName, read back before it is set automatic, $why`: left on demand" }
        $done = Invoke-Sc @('config', $ServiceName, 'start=', 'delayed-auto')
        $service = Read-TheService
        if ($done.Code -ne 0 -or -not $service -or $service.Start -ne '2' -or (Get-ServiceProblem $service $true)) {
            Stop-Install "the service manager did not set $ServiceName automatic (sc config, exit $($done.Code)), left on demand: $($done.Out | Select-Object -Last 1)"
        }
    } elseif ($service.Restarts) { $did = 'read back, left as it is' }
    if (-not $service.Restarts) {
        $done = Invoke-Sc @('failure', $ServiceName, 'reset=', '3600', 'actions=', 'restart/10000')
        $service = Read-TheService
        if ($done.Code -ne 0 -or -not $service -or -not $service.Restarts) {
            Stop-Install ("the service manager did not set $ServiceName's restart on failure (sc failure, exit " +
                          "$($done.Code)), automatic without it: run this again: $($done.Out | Select-Object -Last 1)")
        }
    }
    Say "service      $ServiceName  ($Account, its program $Image, $Privilege alone, automatic: $did)"
    return $true
}

# The service started (sc start; one running already, a repair, left running) and its state read back (sc query) while
# the service manager says START_PENDING, 60 s at most: one that does not reach RUNNING (its account refused the log on,
# WinSW would not run, its host ended at once) stops the run, naming where to look. RUNNING is the service manager's
# word for WinSW up: what its host then does, WinSW's log in <app>\service says (install_app.py's logpath).
function Start-TheService {
    $look = "`"$Sc`" query $ServiceName says its state, and WinSW's log in $(Join-Path $To $ServiceIn) says why"
    if ($Controller) { $look += "; a service whose account may not log on as a service does not start: $LogOnRight" }
    $done = Invoke-Sc @('start', $ServiceName)
    $already = $done.Code -eq 1056   # ERROR_SERVICE_ALREADY_RUNNING
    $why = $null
    if ($done.Code -ne 0 -and -not $already) {
        $why = "the service manager did not start $ServiceName (sc start, exit $($done.Code)): $("$($done.Out | Select-Object -Last 1)".TrimEnd('.')). $look"
    } else {
        $began = [Diagnostics.Stopwatch]::StartNew()
        while ($true) {
            $asked = Invoke-Sc @('query', $ServiceName)
            $state = "$(@($asked.Out | Where-Object { $_ -match '^\s*STATE\s*:' }) | Select-Object -First 1)" -replace '^\s*STATE\s*:\s*', '' -replace '\s+', ' '
            if ($asked.Code -ne 0 -or $state -notmatch '^2\b' -or $began.Elapsed.TotalSeconds -ge 60) { break }   # 2 START_PENDING
            Start-Sleep -Milliseconds 500
        }
        if ($asked.Code -ne 0 -or $state -notmatch '^4\b') {   # 4 RUNNING
            $said = if ($asked.Code -ne 0) { "sc query, exit $($asked.Code): $($asked.Out | Select-Object -Last 1)" } elseif ($state) { "STATE $state" } else { 'no state' }
            $why = "the service $ServiceName was started and did not reach RUNNING ($said): $look"
        }
    }
    if ($why) {   # the tools, the drop, the service's files and the service, automatic, are in place: only the start failed
        Say ("Installed, not running: $why. Every file is in place and $ServiceName is registered automatic: mend that, " +
             "then `"$Sc`" start $ServiceName, or run this again.")
        exit 1
    }
    $script:startedNow = -not $already
    Say "started      $ServiceName  (STATE $state, read back from the service manager$(if ($already) { ': running already, left running' }))"
}

# What answers on -Port over loopback (/api/server), for a printed line alone: nothing it says decides anything. A
# request of its own (no redirect followed, no proxy, no credentials, 5 s, at most 4 KB read), since any program may hold
# the port: the version it names, when named as one ($VersionName); '' when what holds the port names none (a
# connection taken and nothing said in 5 s among them); $null when no program takes the connection. None of what it
# sends is printed but that version.
function Get-Answering([int]$port) {
    $request = [Net.HttpWebRequest]::Create("http://127.0.0.1:$port/api/server")
    $request.AllowAutoRedirect, $request.Proxy, $request.UseDefaultCredentials, $request.Credentials = $false, $null, $false, $null
    $request.Timeout, $request.ReadWriteTimeout, $request.KeepAlive = 5000, 5000, $false
    $began = [Diagnostics.Stopwatch]::StartNew()
    try {
        try { $response = $request.GetResponse() }
        catch [Net.WebException] {
            if ($_.Exception.Status -eq [Net.WebExceptionStatus]::ConnectFailure) { return $null } else { return '' }
        }
        if ([int]$response.StatusCode -ne 200) { return '' }
        $stream, $buffer, $read = $response.GetResponseStream(), (New-Object byte[] 4097), 0
        while ($read -lt $buffer.Length -and $began.Elapsed.TotalSeconds -lt 10) {
            $more = $stream.Read($buffer, $read, $buffer.Length - $read)
            if ($more -le 0) { break }
            $read += $more
        }
        if ($read -ge $buffer.Length) { return '' }   # more than a server's answer
        $version = Get-Key ([Text.Encoding]::UTF8.GetString($buffer, 0, $read) | ConvertFrom-Json) 'version'
        if ($version -cmatch $VersionName) { return $version } else { return '' }
    } catch { return '' }
    finally { $request.Abort() }
}

function Test-Uv([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    $said = Invoke-Program $path @('--version')
    return ($said.Code -eq 0) -and ("$($said.Out)" -match ('^uv ' + [regex]::Escape($UvVersion) + '\b'))
}

$TagPupHome = Resolve-Here $TagPupHome
$Channel = $Channel.ToLowerInvariant()   # ValidateSet takes any case; install_app.py and the host, these
# A service's app folder is the home's, whose rights cover it; another only for a rehearsal, which grants none.
if ($To -and -not $NoService) {
    Stop-Install ("-To names a -NoService rehearsal's app folder alone: a service's is $(Join-Path $TagPupHome 'app'), " +
                  "always")
}
$To = if ($To) { Resolve-Here $To } else { Join-Path $TagPupHome 'app' }
$Tools = if ($Tools) { Resolve-Here $Tools } else { Join-Path $env:ProgramFiles 'TagPup' }
$Tools = $Tools.TrimEnd('\')
$Image = '"' + [IO.Path]::Combine($Tools, $ServiceIn, "$ServiceName.exe") + '"'
# The home and <Tools> apart: every run resets <Tools>' rights through all that is beneath it (Set-Tools), which would
# give a home in it <Tools>' rights (Users' read) and follow a link the service's account put there; a <Tools> in the
# home is the service's account's to change.
$apart = $TagPupHome.TrimEnd('\')
$within = { param($inner, $outer) $inner.StartsWith("$outer\", [StringComparison]::OrdinalIgnoreCase) }
if ($apart -eq $Tools -or (& $within $apart $Tools) -or (& $within $Tools $apart)) {   # -eq: ignoring case
    Stop-Install ("the home $TagPupHome (-TagPupHome) and $Tools (-Tools) are one in the other: every run sets <Tools>' " +
                  "rights through all that is beneath it. Name two folders apart")
}
# The service's account must reach <Tools> and the home by these paths, and each keep the rights it is given: a drive of
# this machine's own disks (not one subst or a mapped share gives this session alone), formatted to keep rights.
$substs = @(& "$env:SystemRoot\System32\subst.exe" | ForEach-Object { "$_".Substring(0, 2).ToUpper() })
function Get-DiskProblem([string]$path, [string]$flag) {
    if ($path -notmatch '^[A-Za-z]:\\' -or "$(([IO.DriveInfo]$path.Substring(0, 2)).DriveType)" -ne 'Fixed' -or
            $substs -contains $path.Substring(0, 2).ToUpper()) {
        return "$path ($flag) is not on a disk of this machine's own, which the service's account reaches by that path"
    }
    $format = ([IO.DriveInfo]$path.Substring(0, 2)).DriveFormat
    if ($format -notin @('NTFS', 'ReFS')) { return "$path ($flag) is on a $format volume, which keeps no rights: name a folder on an NTFS disk" }
}
$why = Get-DiskProblem $Tools '-Tools'
if (-not $why -and -not $NoService) { $why = Get-DiskProblem $TagPupHome '-TagPupHome' }
if (-not $why) { $why = Get-AboveProblem $Tools '-Tools' 'name a folder in Program Files (-Tools)' }
if (-not $why -and -not $NoService) {
    $why = Get-AboveProblem $TagPupHome '-TagPupHome' "name a folder at a drive's root (-TagPupHome)"
}
if ($why) { Stop-Install $why }
# -WhatIf is this script's alone (Step): the modules a cmdlet loads would otherwise each print the aliases they set.
$dry = [bool]$WhatIfPreference
$WhatIfPreference = $false
# A domain controller's service account, judged before anything is written (Read-ServiceAccount).
if ($Controller) {
    if ($NoService) {
        Stop-Install "this machine is a domain controller, where the host never runs in a window (-NoService): run this without -NoService, with -ServiceAccount"
    }
    if (-not $ServiceAccount) {
        Stop-Install ("this machine is a domain controller, where $Account would reach the network as the controller's own " +
                      "computer account: name the group-managed service account the service runs as, -ServiceAccount " +
                      "(docs/SERVER_SECURITY.md, 'On a domain controller', makes one)")
    }
    Read-ServiceAccount $ServiceAccount
} elseif ($ServiceAccount) {
    Stop-Install "-ServiceAccount names a domain controller's group-managed service account, and this machine is not one: its service runs as $Account"
}
# The step a domain controller's run cannot take, said on every one: its policy is the domain's.
$LogOnRight = ("$Account needs 'Log on as a service' in the Default Domain Controllers Policy (Group Policy Management: " +
               "Computer Configuration > Policies > Windows Settings > Security Settings > Local Policies > User Rights " +
               "Assignment > Log on as a service). The policy's list replaces this controller's own: when the policy " +
               "defines the right, add $Account to it; when not, first read who holds it here (secedit /export /areas " +
               "USER_RIGHTS /cfg <a file>, its SeServiceLogonRight line) and define it with each of them kept, " +
               "NT SERVICE\ALL SERVICES among them, and $Account added, or every service running as one of them no " +
               "longer starts; then gpupdate /force")
# What the home grants, said as it is: an unelevated run gives the account itself full control.
$HomeGranted = if ($Owner.Value -eq 'S-1-5-32-544') { "Administrators, SYSTEM and $Account alone" } else {
    "Administrators, SYSTEM, $(Get-Name $Owner) and $Account alone: this PowerShell is not run as administrator" }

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
if ($NoService) {
    Say "home         $TagPupHome  (named in the service's XML: this run makes, reads and writes nothing there)"
} else {
    Say "home         $TagPupHome  (made once, empty, with its rights and $To in it: nothing in either is read or written here)"
}
Say "install      $To  (the service's account installs the release there at the host's start)"
if ($Controller) { Say "account      $Account ($AccountSid)  (the group-managed service account, on this domain controller: $LogOnRight)" }
Say "releases     $Repo, channel $Channel"
if ($Ffmpeg) {
    $Ffmpeg = Resolve-Here $Ffmpeg
    if (-not (Test-Path -LiteralPath $Ffmpeg -PathType Leaf)) {
        Stop-Install "there is no file at $Ffmpeg (-Ffmpeg names ffmpeg $FfmpegVersion's zip, downloaded already: $FfmpegZip)"
    }
}
Say "tools        $Tools  (uv, Python, gh and ffmpeg: $Granted)"
# The service read first: one someone changed stops the run before <Tools> is set. Not in a dry run, which runs nothing.
if (-not $NoService -and -not $dry) {
    $service = Read-TheService
    if ($service) { Assert-TheService $service }
}

# Every child runs in a folder of this run's own: never the one the installer was started in, whose programs Windows
# would otherwise find before PATH's and whose modules a `python -c` would import. Made with <Tools>' rights, less
# Users' read (never a moment with %TEMP%'s): what is downloaded or copied there is read after it is checked.
$staging = Join-Path ([IO.Path]::GetTempPath()) ('TagPup-installer-' + [guid]::NewGuid().ToString('N'))
$env:NoDefaultCurrentDirectoryInExePath = '1'
[IO.Directory]::CreateDirectory($staging, (New-Security $false)) | Out-Null
Push-Location -LiteralPath $staging
try {
    # 1. <Tools> set, one run at a time (until the drop and the service's files are put); gh, ffmpeg and uv put there
    # from their pinned zips before any of them runs.
    $gh = Join-Path $Tools "$GhIn\gh.exe"
    $automatic, $startedNow = $false, $false
    $ffmpegFolder = Join-Path $Tools $FfmpegIn
    $kept = [IO.Path]::Combine($Tools, $UvIn, 'uv.exe')
    if ((Step $Tools 'set it administrators-only, one run at a time')) {
        Lock-Tools
        Set-Tools
    }
    if ((Step (Join-Path $Tools $KeyIn) "make it once, granting $((Get-KeyReader)[1]) read, Administrators and SYSTEM, no one else; install_app.py makes $KeyName in it")) {
        Set-KeyFolder
    }
    if (-not $NoService -and (Step $TagPupHome "make it and $To, each once, empty, granting $Account Modify, Administrators and SYSTEM, no one else")) {
        Set-Home $TagPupHome 'home'
        Set-Home $To 'app folder'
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

    # 2. Each asked by its full path, never found by name: gh signed in, ffmpeg and ffprobe run, uv says its version.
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

    # What this run's children find by name: <Tools>' programs and Windows' own, never a folder of the PATH this run
    # was started with; uv's Python and cache in <Tools>, which the service's account reads and cannot write.
    $env:PATH = "$(Split-Path $kept);$(Split-Path $gh);$ffmpegFolder;$env:SystemRoot\System32;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Tools $PythonIn
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:UV_CACHE_DIR = Join-Path $Tools 'cache\uv'

    # 3. Python, through uv.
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

    # 4. The release: downloaded or given, verified before anything in it runs.
    $zip, $tag = 'the release downloaded', '<tag>'
    if ($Release) {
        $zip = $Release
        if ((Step $staging "copy $Release, its SHA256SUMS and its $Bundle into this run's own folder, and read only the copies")) {
            $zip = Copy-Given $Release (Join-Path $staging "release\$(Split-Path $Release -Leaf)")
            foreach ($name in @('SHA256SUMS', $Bundle)) {
                Copy-Given (Join-Path (Split-Path $Release) $name) (Join-Path $staging "release\$name") | Out-Null
            }
        }
    } elseif ((Step $staging "download the newest release of $Repo's $Channel channel with gh")) {
        # tagpup.deploy.release.find's rule: GitHub's latest, or of the 30 newest the greatest tag named as a version.
        $asked = if ($Channel -eq 'latest') { @('release', 'view', '--repo', $Repo, '--json', 'tagName', '--jq', '.tagName') }
                 else { @('release', 'list', '--repo', $Repo, '--exclude-drafts', '--limit', '30', '--json', 'tagName', '--jq', '.[].tagName') }
        $done = Invoke-Program $gh $asked
        [string[]]$tags = @($done.Out | ForEach-Object { "$_".Trim() } | Where-Object { $_ -cmatch $VersionName })
        [Array]::Sort($tags, [StringComparer]::Ordinal)
        if ($done.Code -ne 0 -or $tags.Count -eq 0) {
            Stop-Install "gh found no release named as a version on $Repo's $Channel channel: $($done.Out | Select-Object -Last 1)"
        }
        $tag = $tags[-1]
        $done = Invoke-Program $gh @('release', 'download', $tag, '--repo', $Repo, '--dir', $staging,
                                     '--pattern', ($ZipName -f $tag), '--pattern', 'SHA256SUMS', '--pattern', $Bundle)
        if ($done.Code -ne 0) { Stop-Install "gh could not download release ${tag}: $($done.Out | Select-Object -Last 1)" }
        $zip = Join-Path $staging ($ZipName -f $tag)
    }
    $verify = "check its SHA-256 against SHA256SUMS and its attestation ($Repo's $SignerWorkflow on $SourceRef) against its $Bundle"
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
        $done = Invoke-Program $gh @('attestation', 'verify', $zip, '--repo', $Repo, '--signer-workflow',
                                     "$Repo/$SignerWorkflow", '--source-ref', $SourceRef, '--deny-self-hosted-runners',
                                     '--bundle', $bundled)
        if ($done.Code -ne 0) { Stop-Install "gh refused the release's attestation: $($done.Out | Select-Object -Last 1)" }
        $checked = if ($Release) { "$Release  (copied: the copy's" } else { "$zip  (its" }
        Say "release      $checked SHA-256 and attestation checked)"
        # The release GitHub named, never an older attested build served under its name (as install_app's `latest`);
        # a zip given is the version it names, under that version's name (SHA256SUMS names it so for the host).
        $named = Get-ZipVersion $zip
        if ($named -cnotmatch $VersionName) { Stop-Install "$name names no version in its VERSION.txt" }
        if (-not $Release -and $named -ne $tag) { Stop-Install "the zip GitHub served as release $tag is version $named" }
        $tag = $named
        if ($name -cne ($ZipName -f $tag)) {
            Stop-Install "$name is version $tag's zip under another name: give it as $($ZipName -f $tag), as the release publishes it"
        }
        # Its install_app.py names the gMSA in the service's XML (step 6): a release made before that cannot, on a
        # domain controller, and is said so before it is dropped.
        if ($Controller -and -not (Test-ZipHolds $zip 'scripts/install_app.py' '"--account-sid"')) {
            Stop-Install ("release $tag is older than a domain controller's install: its install_app.py cannot name the " +
                          "group-managed service account in the service's XML (--account): give a newer release, " +
                          "-Channel prerelease while none is GitHub's latest, or -Release <its zip>")
        }
    }

    # 5. The drop, which the host installs at its start.
    $drop = Join-Path $Tools "$DropIn\$tag"
    if ((Step $drop "put the release, its SHA256SUMS, its $Bundle and the code it unpacks into a folder made anew, and remove every other drop")) {
        $drop = Put-Drop $zip $tag
    }

    # 6. The dropped release's own install_app.py: the service's files, in <Tools> alone.
    $installApp = Join-Path $drop "$DropCode\scripts\install_app.py"
    $serviceArgs = @('--service', '--to', $To, '--home', $TagPupHome, '--port', "$Port", '--host-python', $python,
                     '--tools', $Tools, '--repo', $Repo, '--channel', $Channel, '--apply')
    if ($NoService) { $serviceArgs += '--no-service' }
    if ($Controller) { $serviceArgs += @('--account', $Account, '--account-sid', $AccountSid) }
    if ($WinSW) { $serviceArgs += @('--winsw', (Resolve-Here $WinSW)) }
    if ((Step $Tools "$installApp $($serviceArgs -join ' ')")) {
        # -B: no bytecode written beside the code dropped, which stays the release's bytes alone.
        if ((Invoke-Shown $python (@('-I', '-B', $installApp) + $serviceArgs)) -ne 0) { exit 1 }
    }
    # ... and the service, registered with the service manager, never by WinSW.
    if (-not $NoService -and (Step $ServiceName "register it as $Account, its program $Image, on demand; set $Privilege alone and read both back; then automatic")) {
        $automatic = Register-TheService
    }
    if ($lock) { $lock.ReleaseMutex() }   # <Tools> is set, the home made, its programs, the drop, the service's files put
    # ... and started, its state read back, when it is automatic and its home holds machine.json, as its host asks
    # (deploy.machine): the name looked at, nothing opened.
    if (-not $NoService -and ($dry -or $automatic) -and
            (Step $ServiceName "start it and read its state back until the service manager says RUNNING, once $TagPupHome holds machine.json")) {
        if (-not [IO.File]::Exists((Join-Path $TagPupHome 'machine.json'))) {
            Say ("started      $ServiceName  (not: $TagPupHome holds no machine.json, and its host would stop at once for " +
                 "want of it. Copy machine_roots.json and the libraries into $TagPupHome and machine.json the last, " +
                 "then `"$Sc`" start $ServiceName, or run this again)")
        } else {
            Start-TheService
        }
    }

    # 7. What answers on -Port, said: nothing here decides anything by it.
    if ((Step "port $Port" "ask over loopback whether a server answers (/api/server), and say when the host takes the drop")) {
        $answering = Get-Answering $Port
        # This run reads no current.txt (the service's account's): the host's condition is said, not judged.
        $when = if ($startedNow) { 'as it starts now (this run started it)' } else { 'at its next start' }
        $takes = ("the host takes $tag from the drop $when only when it is newer than the version " +
                  "current.txt names, or mends it when it is that version and its folder or environment is " +
                  "missing, and says in WinSW's log when it leaves it")
        if ($null -eq $answering) {
            Say "port         $Port  (nothing answers$(if ($startedNow) { ' yet' }): $takes)"
        } elseif ($answering) {
            Say ("port         $Port  (TagPup $answering answers: $takes; the server's update check takes a " +
                 "newer release of the channel as it comes)")
        } else {
            Say ("port         $Port  (held by what names no TagPup version: the host's server cannot answer there " +
                 "until it is free, or until this is run again with -Port naming a free one)")
        }
    }
    if ($dry) { Say "`nDry run (-WhatIf). Nothing was changed." }
} finally {
    Pop-Location
    Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
}
exit 0
