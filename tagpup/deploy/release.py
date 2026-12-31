"""A release of TagPup, as .github/workflows/release.yml publishes it (scripts/build_release.py makes it): found, fetched,
checked and unpacked into a version's folder (docs/plans/server-install-and-updates.md, U3).

A release is four assets: `TagPup-<version>.zip` (the code, with its own release.json and VERSION.txt inside),
`release.json` beside it, `SHA256SUMS` over both, and its attestation's bundle (BUNDLE, which release.yml writes once it
has attested the others). `take` installs one, refusing it at the first check it fails:

1. the zip's SHA-256 is the one SHA256SUMS names for it;
2. its attestation, through the `verify` the caller passes: `attested_by(repo)` runs `gh attestation verify --bundle`
   with the bundle beside the zip, which proves this repository's release workflow, on main, on GitHub's own runners,
   built the zip. It needs no token nor sign-in (a service's account cannot sign in to gh). A zip with no bundle
   beside it is refused, never looked up another way; gh missing, offline or past its time refuses: it never skips.
   A zip built here has no attestation and is refused unless the caller says it is a local build (LOCAL_BUILD says
   what is then proven);
3. every member unpacks under the version's folder (no `..`, drive, UNC, absolute name or link);
4. the release.json and VERSION.txt INSIDE the verified zip name one version, named as the workflow names one and
   equal to the release's tag (the copies beside the zip only choose what to download);
5. every library of the home opens with the release's schema, or is brought forward by it (`schema.opens`);

then unpacks it to `versions/<version>.partial`, writes the zip's SHA-256 in it (MARK), and renames it to
`versions/<version>` only when whole. A version already there is used only when its mark is this zip's hash and every
member of the zip is there at its size: a local build, or a folder cut short since, never answers for another zip. A
`.partial` an
interrupted unpack left is removed by the next `take`. Its one caller, tagpup.deploy.install, holds the installer's
lock (tagpup.deploy.INSTALL_LOCK) around it, as every write to the versions folder is, so two installs, a checkout's and
a release's among them, never unpack or prune over each other; `take` refuses to run without it. current.txt is written
by install's callers once the version's environment is ready and its --check passed, so it never names a partial
version.

The API and the downloads go through tagpup.services.https_json (https only, a redirect followed only to GitHub's
asset hosts, an answer read within a size and a time); its Unavailable is "try again later", never a refusal.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import urllib.parse
import zipfile
from collections import namedtuple

from tagpup import config
from tagpup.core import byte_lock, library, processes
from tagpup.core.result import Refused, Unavailable
from tagpup.deploy import (INSTALL_LOCK, MACHINE_FILE, PARTIAL, VERSION_NAME, ZIP, MachineError, is_loopback, newer,
                           program)
from tagpup.services import https_json
from tagpup.store import schema

#: The newest release.json format this reads (scripts/build_release.py FORMAT); a newer one is refused.
FORMAT = 1
MANIFEST, SUMS = "release.json", "SHA256SUMS"
#: The attestation's Sigstore bundle, an asset of every release by this name (release.yml copies the attest step's file
#: to it; scripts/Install-TagPup.ps1 spells it too: the tests hold both equal), and kept beside the zip it attests.
BUNDLE = "attestation.jsonl"
#: The verdicts of schema.opens a release is taken with: every library opens, or is brought forward (MIGRATES, let
#: through for the updater's idle rule). Any other refuses it: `take`'s and the updater's one rule (refusing).
TAKEN = (schema.OPENS, schema.MIGRATES)
#: A page of GitHub's list of releases (its most), and how many pages `listed` reads at most: a prerelease is kept 30 days;
#: when every push published one there were about 420 in 30 days (counted 2026-12-27). Now only a green run of every
#: tier of main does (release.yml), so ten pages reach far past a month of them.
PAGE, MOST_PAGES = 100, 10
SIGNER_WORKFLOW = ".github/workflows/release.yml"
SOURCE_REF = "refs/heads/main"
GH_SECONDS = 120
#: Inside a version's folder: the SHA-256 of the zip it was unpacked from, written before the folder takes its name.
MARK = "release.sha256"
#: The most of an API answer read, and of an asset downloaded. The bundle (about 11 KB, measured 2026-12-29) is at most
#: an answer's: `attested_by` refuses a larger one before gh reads it, however it came beside the zip (fetch's download,
#: the installer's, a zip given by hand); fetch stops downloading one there only to save the bytes.
MOST_ANSWER, MOST_ASSET = 4 << 20, 1 << 30

LOCAL_BUILD = ("a zip given by hand has no attestation: its SHA256SUMS proves only that the zip is the one they were "
               "written for, not who built it nor from which commit. It is installed only when the caller says it is a "
               "local build")

Release = namedtuple("Release", "tag assets")   # assets: {name: download address}


class ReleaseRefused(Refused):
    """A release that failed a check: nothing of it was unpacked. The sentence says which check."""


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# --- finding and fetching -----------------------------------------------------------------------------------------

def _asset_host(machine):
    """Is a host one a release's asset may be downloaded from: GitHub's, or the test's own server of `api_base`?"""
    own = urllib.parse.urlsplit(machine.api_base).hostname if is_loopback(machine.api_base) else None
    return lambda host: host == "github.com" or host.endswith(".githubusercontent.com") or host == own


def _answer(url, machine, get):
    """(status, the JSON GitHub answered at `url`, or None when not 200)."""
    api = urllib.parse.urlsplit(machine.api_base).hostname
    status, body = get(url, lambda stream: stream.read(MOST_ANSWER + 1), hosts=lambda host: host == api)
    if status != 200:
        return status, None
    try:
        if len(body) > MOST_ANSWER:
            raise ValueError("too long")
        return status, json.loads(body)
    except ValueError:
        raise Unavailable("GitHub's answer about the releases could not be read") from None


def refusing(verdicts):
    """{library: verdict} of libraries_judged's `verdicts` that keep a release from being taken (any but TAKEN)."""
    return {name: why for name, why in verdicts.items() if why not in TAKEN}


def _answered(machine, path, get):
    """What GitHub answers at `path` under the repository's, every release as answered; None when it answers 404."""
    status, answer = _answer("%s/repos/%s/releases%s" % (machine.api_base, machine.repo, path), machine, get)
    if status == 404:
        return None
    if status != 200:
        raise Unavailable("GitHub answered %d about the releases" % status)
    return [r for r in ([answer] if isinstance(answer, dict) else answer if isinstance(answer, list) else [])
            if isinstance(r, dict)]


def _of_channel(machine, answered):
    """The releases of `answered` in `machine`'s channel (never a draft; for "latest" never a prerelease), newest
    first."""
    latest = machine.channel == "latest"
    named = [r for r in answered if VERSION_NAME.match(str(r.get("tag_name", ""))) and not r.get("draft")
             and not (latest and r.get("prerelease"))]
    return [Release(r["tag_name"], {a.get("name"): a.get("browser_download_url")
                                    for a in r.get("assets") or [] if isinstance(a, dict)})
            for r in sorted(named, key=lambda r: r["tag_name"], reverse=True)]


def _releases(machine, path, get):
    """_of_channel of what GitHub answers at `path`; None when it answers 404."""
    answered = _answered(machine, path, get)
    return None if answered is None else _of_channel(machine, answered)


def _no_repository(machine):
    return MachineError("GitHub shows no repository %s: is the repo in %s spelt right, and public?"
                        % (machine.repo, MACHINE_FILE))


def find(machine, get=https_json.download):
    """The newest release of `machine`'s channel (tagpup.deploy.machine): the latest the owner promoted (never a
    prerelease nor a draft), or for "prerelease" the newest published; None when the repository has none yet.
    MachineError when GitHub shows no such repository (machine.json's `repo` misspelt, or private): GitHub answers 404
    at /releases/latest for both, so the list, which a repository with none answers [], tells them apart.
    Unavailable when GitHub does not answer."""
    found = _releases(machine, "/latest" if machine.channel == "latest" else "?per_page=30", get)
    if found is None and machine.channel == "latest" and _releases(machine, "?per_page=1", get) is not None:
        return None
    if found is None:
        raise _no_repository(machine)
    return found[0] if found else None


def listed(machine, since, get=https_json.download):
    """Every release of `machine`'s channel newer than the version `since`, newest first: where the updater looks for a
    required stop and asks whether the release it staged is still published (tagpup.deploy.updater). GitHub lists
    newest first a page at a time; pages are read until one reaches `since` or ends, at most MOST_PAGES: on "latest",
    where a push's prereleases fill the newest pages, a release promoted months ago is still found. MachineError and
    Unavailable as find's."""
    found = []
    for page in range(1, MOST_PAGES + 1):
        answered = _answered(machine, "?per_page=%d&page=%d" % (PAGE, page), get)
        if answered is None:
            raise _no_repository(machine)
        found += [each for each in _of_channel(machine, answered) if newer(each.tag, since)]
        if len(answered) < PAGE or any(VERSION_NAME.match(str(r.get("tag_name", "")))
                                       and not newer(r["tag_name"], since) for r in answered):
            break
    # A release published between two pages moves one from the first to the second: listed once.
    return sorted({each.tag: each for each in found}.values(), key=lambda each: each.tag, reverse=True)


def beside(release, machine, get=https_json.download):
    """The release.json beside the release's zip: it only chooses what to download (the one inside the verified zip is
    what `take` acts on). ReleaseRefused when it is missing or names no schema; Unavailable when it cannot be fetched."""
    address = release.assets.get(MANIFEST)
    if not address:
        raise ReleaseRefused("release %s has no %s" % (release.tag, MANIFEST))
    status, body = get(address, lambda stream: stream.read(MOST_ANSWER + 1), hosts=_asset_host(machine))
    if status != 200:
        raise Unavailable("GitHub answered %d for %s" % (status, MANIFEST))
    try:
        manifest = json.loads(body) if len(body) <= MOST_ANSWER else None
    except ValueError:
        manifest = None
    numbers = manifest.get("schema") if isinstance(manifest, dict) else None
    if not (isinstance(numbers, dict) and all(isinstance(numbers.get(k), int) for k in ("latest", "baseline"))):
        raise ReleaseRefused("the %s beside release %s names no schema" % (MANIFEST, release.tag))
    return manifest


def fetch(release, folder, machine, get=https_json.download):
    """Download the release's zip, release.json, SHA256SUMS and BUNDLE into `folder`: {name: path}. Each is written as
    `<name>.part` and renamed whole. ReleaseRefused, nothing downloaded, for a release without one of them (a
    prerelease published before release.yml attached the bundle: never verified another way); ReleaseRefused for an
    asset larger than any (the bundle: MOST_ANSWER). Unavailable when a download stops part way (try again at the next
    check)."""
    names = (ZIP % release.tag, MANIFEST, SUMS, BUNDLE)
    missing = [name for name in names if not release.assets.get(name)]
    if missing:
        raise ReleaseRefused("release %s has no %s" % (release.tag, ", ".join(missing)))
    os.makedirs(folder, exist_ok=True)
    paths = {}
    for name in names:
        path = os.path.join(folder, name)

        def write(stream, part=path + ".part", name=name):
            written, most = 0, MOST_ANSWER if name == BUNDLE else MOST_ASSET
            with open(part, "wb") as handle:
                for block in iter(lambda: stream.read(1 << 20), b""):
                    written += len(block)
                    if written > most:
                        raise ReleaseRefused("%s is larger than any %s" % (
                            name, "attestation's bundle" if name == BUNDLE else "release"))
                    handle.write(block)
            return part

        status, part = get(release.assets[name], write, hosts=_asset_host(machine))
        if status != 200:
            raise Unavailable("GitHub answered %d for %s" % (status, name))
        os.replace(part, path)
        paths[name] = path
    return paths


# --- the checks ---------------------------------------------------------------------------------------------------

def check_hash(zip_path, sums_path):
    """The zip's SHA-256, refused unless it is the one SHA256SUMS names for its file name."""
    name = os.path.basename(zip_path)
    try:
        with open(sums_path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, ValueError) as e:
        raise ReleaseRefused("%s could not be read: %s" % (SUMS, e)) from None
    listed = {}
    for line in lines:   # "<sha256>  <name>", as build_release writes them
        digest, _, file_name = line.partition(" ")
        listed[file_name.strip()] = digest
    expected = listed.get(name)
    if expected is None:
        raise ReleaseRefused("%s names no %s" % (SUMS, name))
    digest = sha256(zip_path)
    if digest != expected.lower():
        raise ReleaseRefused("%s is not the file its %s names: a download cut short, or changed" % (name, SUMS))
    return digest


def bundle_of(zip_path):
    """The attestation's bundle a release's zip is verified against: BUNDLE beside it, as SHA256SUMS is."""
    return os.path.join(os.path.dirname(zip_path), BUNDLE)


def attestation_command(zip_path, repo):
    """What `attested_by` runs: the zip built by `repo`'s release workflow, from main, on GitHub's own runners, proven
    by the bundle beside it (never by GitHub's API, which would need a token, nor against a trusted root of anyone
    else's: no --custom-trusted-root); gh by its full path (tagpup.deploy.program: FileNotFoundError when no folder of
    PATH holds it)."""
    return [program("gh"), "attestation", "verify", zip_path, "--repo", repo,
            "--signer-workflow", "%s/%s" % (repo, SIGNER_WORKFLOW), "--source-ref", SOURCE_REF,
            "--deny-self-hosted-runners", "--bundle", bundle_of(zip_path)]


def attested_by(repo, run=processes.run):
    """A `verify` for `take`: refuses a zip with no bundle beside it, or one larger than any (MOST_ANSWER), before gh
    runs (nothing is looked up another way), a zip `gh attestation verify` does not prove `repo`'s release workflow
    built, and refuses when gh cannot answer (missing, offline, past GH_SECONDS): never a skip."""
    def verify(zip_path):
        bundle = bundle_of(zip_path)
        if not os.path.isfile(bundle):   # unbounded: the download's own folder, or a zip given here
            raise ReleaseRefused("%s has no %s beside it, the attestation's bundle its release publishes: it is not "
                                 "verified any other way" % (os.path.basename(zip_path), BUNDLE))
        if os.path.getsize(bundle) > MOST_ANSWER:   # unbounded: the download's own folder, or a zip given here
            raise ReleaseRefused("%s is larger than any attestation's bundle (%d bytes): gh is not given it"
                                 % (BUNDLE, MOST_ANSWER))
        try:
            done = run(attestation_command(zip_path, repo), capture_output=True, text=True, timeout=GH_SECONDS)
        except FileNotFoundError:
            raise ReleaseRefused("gh is not installed, so the release's attestation cannot be checked") from None
        except (OSError, subprocess.SubprocessError) as e:
            raise ReleaseRefused("gh could not check the release's attestation (%s)" % type(e).__name__) from None
        if done.returncode:
            said = (done.stderr or done.stdout or "").strip().splitlines()
            raise ReleaseRefused("gh refused the release's attestation%s" % (": " + said[-1] if said else ""))
    return verify


def _unsafe(info, partial):
    """Why a zip member would land outside `partial`, or None."""
    name = info.filename
    parts = name.rstrip("/").split("/")   # not a tag: a zip member's name, "/" its separator
    if stat.S_ISLNK(info.external_attr >> 16):
        return "a link"
    if name.startswith("/") or "\\" in name or ":" in name or ".." in parts or "" in parts or "." in parts:
        return "a name outside the version's folder"
    target = os.path.realpath(os.path.join(partial, *parts))
    if os.path.commonpath([target, os.path.realpath(partial)]) != os.path.realpath(partial):
        return "a name outside the version's folder"
    return None


def _manifest(archive, tag):
    """The release.json inside the zip, refused unless it and VERSION.txt name one version equal to `tag`."""
    try:
        manifest = json.loads(archive.read(MANIFEST))
        named = archive.read(config.VERSION_FILE).decode("utf-8").splitlines()[0].strip()
    except (KeyError, IndexError, ValueError) as e:
        raise ReleaseRefused("the zip's %s or %s is missing or unreadable (%s)"
                             % (MANIFEST, config.VERSION_FILE, type(e).__name__)) from None
    version = manifest.get("version") if isinstance(manifest, dict) else None
    if not isinstance(manifest, dict) or not isinstance(manifest.get("format"), int) or manifest["format"] > FORMAT:
        raise ReleaseRefused("the zip's %s is of a format this TagPup does not read" % MANIFEST)
    if not isinstance(version, str) or not VERSION_NAME.match(version):
        raise ReleaseRefused("the zip names no version as a release names one")
    if version != tag or named != tag:
        raise ReleaseRefused("the zip is of %s, not of the release %s" % (version if version != tag else named, tag))
    numbers = manifest.get("schema")
    if not (isinstance(numbers, dict) and all(isinstance(numbers.get(k), int) for k in ("latest", "baseline"))):
        raise ReleaseRefused("the zip's %s names no schema" % MANIFEST)
    return manifest


def libraries_judged(manifest, home):
    """{library file: schema.opens' verdict} for each library of `home`, by the release's schema numbers, as the server
    would act on it (schema.judged_to_open: a file being made is MIGRATES, not TOO_OLD). A library that cannot be read
    raises ReleaseRefused: an update is never judged on a guess. A home with no data folder yet (a server installed
    before its libraries are copied, U7) has none."""
    data = os.path.join(home, config.DATA)
    try:
        files = os.listdir(data)   # unbounded: the home's own data folder, on this machine's disk
    except FileNotFoundError:
        return {}
    verdicts = {}
    for name in library.picker_names(files, False):
        if name + ".db" not in files:
            continue
        try:
            verdicts[name + ".db"] = schema.judged_to_open(os.path.join(data, name + ".db"),
                                                           manifest["schema"]["baseline"], manifest["schema"]["latest"])[0]
        except (OSError, sqlite3.Error) as e:   # a locked, damaged or unreadable file: said, never taken as fine
            raise ReleaseRefused("the library %s could not be read to judge the release (%s)"
                                 % (name, type(e).__name__)) from None
    return verdicts


def refused_here(home):
    """{library file: verdict} of `home`'s libraries this code would not open (refusing, by its own BASELINE and
    LATEST): what its `tagpup_web.py --check` says, which the host asks of the version it would roll back to (U4).
    ReleaseRefused when one cannot be read."""
    return refusing(libraries_judged({"schema": {"baseline": schema.BASELINE, "latest": schema.LATEST}}, home))


def _unpacked_from(folder, archive, digest):
    """Is the version's folder this zip's unpack: its MARK names the zip's hash and every member is there at its size?
    Unavailable when the folder cannot be read just now: neither answer is guessed."""
    try:
        with open(os.path.join(folder, MARK), encoding="ascii") as handle:
            if handle.read().strip() != digest:
                return False
        for info in archive.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split("/")   # not a tag: a zip member's name, "/" its separator
            if os.path.getsize(os.path.join(folder, *parts)) != info.file_size:   # unbounded: the own versions folder
                return False
        return True
    except FileNotFoundError:
        return False
    except OSError as e:   # another program holds a file, or a permission: try again, nothing is used or removed
        raise Unavailable("versions/%s could not be read (%s)"
                          % (os.path.basename(folder), type(e).__name__)) from None


def remove_partials(versions):
    """Remove every `<name>.partial` in `versions` (an unpack or a removal a stop cut short): the names still there
    after, which will not go. The caller holds the install lock."""
    left = []
    for name in os.listdir(versions):   # unbounded: the installed copy's own versions folder
        if name.endswith(PARTIAL):
            path = os.path.join(versions, name)
            shutil.rmtree(path, ignore_errors=True)
            if os.path.isdir(path):   # unbounded: the installed copy's own versions folder
                left.append(name)
    return left


def _under_the_install_lock(versions):
    """Refused unless the installer's lock beside `versions` is held (by the caller, which is an install)."""
    fd = byte_lock.try_lock(os.path.join(os.path.dirname(os.path.normpath(versions)), INSTALL_LOCK))
    if fd is not None:
        byte_lock.unlock(fd)
        os.close(fd)
        raise ReleaseRefused("a release is unpacked only by an install holding %s, and none holds it" % INSTALL_LOCK)


def take(zip_path, sums_path, tag, versions, home, verify=None, local_build=False):
    """Check the release `tag`'s zip (the module's checks, in order) and unpack it into `versions`: (the version's
    folder, the zip's manifest, libraries_judged). ReleaseRefused, nothing unpacked, at the first check it fails;
    Unavailable when a version already there cannot be read just now. The
    caller holds the install lock (the module's docstring)."""
    os.makedirs(versions, exist_ok=True)
    _under_the_install_lock(versions)
    digest = check_hash(zip_path, sums_path)
    if verify is not None:
        verify(zip_path)
    elif not local_build:
        raise ReleaseRefused(LOCAL_BUILD)
    try:
        archive = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise ReleaseRefused("%s is not a zip that opens (%s)" % (os.path.basename(zip_path), e)) from None
    with archive:
        manifest = _manifest(archive, tag)
        partial = os.path.join(versions, manifest["version"] + PARTIAL)
        unsafe = sorted({"%s (%s)" % (info.filename, why) for info in archive.infolist()
                         for why in [_unsafe(info, partial)] if why})
        if unsafe:
            raise ReleaseRefused("the zip holds members outside the version's folder: %s" % ", ".join(unsafe[:5]))
        verdicts = libraries_judged(manifest, home)
        stopped = refusing(verdicts)
        if stopped:
            raise ReleaseRefused("release %s cannot open %s" % (
                tag, "; ".join("%s (%s)" % (name, why) for name, why in sorted(stopped.items()))))
        if os.path.basename(partial) in remove_partials(versions):   # never unpacked over
            raise Unavailable("versions/%s could not be removed: a program holds a file of it"
                              % os.path.basename(partial))
        folder = os.path.join(versions, manifest["version"])
        if os.path.isdir(folder):   # unbounded: the installed copy's own versions folder
            if not _unpacked_from(folder, archive, digest):
                raise ReleaseRefused("versions/%s is there but is not this zip's unpack (another build of the same "
                                     "name, or a folder cut short since): it is not used for this release"
                                     % manifest["version"])
        else:
            try:
                archive.extractall(partial)
                with open(os.path.join(partial, MARK), "w", encoding="ascii") as handle:
                    handle.write(digest)
            except BaseException:
                shutil.rmtree(partial, ignore_errors=True)   # what is left, the next take removes
                raise
            os.replace(partial, folder)
    return folder, manifest, verdicts
