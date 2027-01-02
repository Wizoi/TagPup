"""A release's attestation, and the release a version is checked against at a start (docs/plans/linux-install.md, "The
container", L7b; docs/plans/windows-start-check.md, WA).

gh's flags are spelled here once (`command`): what an install asks of a download (tagpup.deploy.release's
`attested_by`, online: gh fetches Sigstore's trusted root), and what the host of a container asks at every start,
offline, against the trust root baked read-only in the image (--custom-trusted-root). It is one of the host's files
(host.HOST_FILES), so it imports the standard library, tagpup.core's processes and tagpup.deploy's __init__ alone.

In a container the app volume is writable by the uid the server runs as (the updater installs there), so a file
written into it by a process running as that uid would run at the next start. `refusal` is the host's check of a
version before it starts it, and before a rollback starts the version before:

1. it is no older than the release the image holds (the floor, the tag baked in `<Tools>/drop`): current.txt never
   takes a container below its image;
2. the zip it is held to: for the image's own tag the root-owned `<Tools>/drop/<tag>` zip, with no gh; else the one
   kept beside the version (`kept_zip`: tagpup.deploy.install keeps it, and its bundle, after `take`, and prunes them
   with the version), verified by gh offline against the image's trust root, the repository and signer workflow from
   the image's root-owned file (Image.signer), never machine.json, the home, an argument or a variable; on Windows the
   trust files alone (a Trust, `trust_in`: `<Tools>\\trust`, which the installer run as administrator writes);
3. that zip names the version (its VERSION.txt), and the version's folder is its unpack exactly: every member there,
   byte for byte, and no other file but the unpack's MARK and no link. Bytecode is removed before (`without_bytecode`,
   the host's): the servers the host starts write none (PYTHONDONTWRITEBYTECODE, host.environment), a Python it did
   not start on the version's code writes it (the CLI by `docker exec`, with the image's environment), and Python runs
   a .pyc in its source's place, so none is kept whoever wrote it;
4. in a container, its lock is the one the image's Python environment was built from (the image owns the Python
   packages, owner 2027-01-01): a release with another lock needs a newer image (`needs_a_newer_image`, asked at install
   too).

Each answer is a Reason, a sentence carrying its kind: DIFFERS (a file not the release's, one added or missing, a link
or junction, no zip or bundle kept, gh refusing it), BELOW (under the floor), LOCK_DIFFERS (its lock not the image's) or
UNREADABLE (gh missing or past its time, the bundle, the signer file, a zip or a version's file unreadable, a bytecode
folder that would not go): a check that cannot read refuses, never accepts, and says it could not read. The trust root
is read by gh alone, whose exit does not say why it refused: a trust root older than the release's signing, or one it
cannot read, is gh refusing (DIFFERS), said on Windows with the way out (`gh_refusal`). Neither walk
follows a link or a junction (`is_link`), and nothing beyond one is removed. It stops persistence across a restart through a version's files only: a process running as the
uid while the server runs is not stopped by it, nor a file changed between the check and the server reading it. The
model files the servers load are not a version's: in a container they are the models volume (host.MODELS, HF_HOME and
TORCH_HOME), read-only to the servers, held to their pins by the compose file's models step at each `docker compose up`
and unchanged between (tagpup.ml.models_folder; the face detectors as the admin dropped them, their SHA-256 said).
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import zipfile
from collections import namedtuple

from tagpup import deploy
from tagpup.core import processes

#: The attestation's Sigstore bundle, an asset of every release by this name (release.yml copies the attest step's file
#: to it; scripts/Install-TagPup.ps1 spells it too: the tests hold both equal), and kept beside the zip it attests.
BUNDLE = "attestation.jsonl"
SIGNER_WORKFLOW = ".github/workflows/release.yml"
SOURCE_REF = "refs/heads/main"
GH_SECONDS = 120
#: The most of a bundle gh is given (about 11 KB, measured 2026-12-29): a larger one is refused before gh reads it.
MOST_BUNDLE = 4 << 20
#: Inside a version's folder: the SHA-256 of the zip it was unpacked from, written before the folder takes its name
#: (tagpup.deploy.release's `take`): the one file of a version that is not its zip's member.
MARK = "release.sha256"
#: In the installed folder: `releases/<version>/` holds the zip the version was unpacked from and its bundle.
KEPT = "releases"
#: The zip's member naming its version (tagpup.config.VERSION_FILE; a test holds them equal).
VERSION_FILE = "VERSION.txt"
#: The trust files, by their names: the Sigstore trust root gh verifies against offline (`gh attestation
#: trusted-root`'s output), and the file naming the repository and signer workflow releases come from ({"repo": ...,
#: "signer": ...}).
TRUST_ROOT, SIGNER = "trusted_root.jsonl", "signer.json"
#: The trust files alone (Windows': `trust_in`).
Trust = namedtuple("Trust", "trust_root signer")
#: What the image holds, root-owned and read-only (docs/plans/linux-install.md, "The container"; L9 bakes them): the
#: trust files, the Python of the image's environment the servers run on, and the lock it was built from.
Image = namedtuple("Image", "trust_root signer python lock")
IMAGE = Image("/opt/tagpup/trust/" + TRUST_ROOT, "/opt/tagpup/trust/" + SIGNER, "/opt/tagpup/env/bin/python",
              "/opt/tagpup/env/lock.txt")
NEWER_IMAGE = "pull the new image"
#: The folder Python writes a module's bytecode in, beside its source.
BYTECODE = "__pycache__"
#: The kinds of a Reason (the module's doc): a version that is not its release's; one under the floor; one whose lock
#: is not the image's; a check that could not read (or remove bytecode), which is a failed try, never an acceptance.
DIFFERS, BELOW, LOCK_DIFFERS, UNREADABLE = ("differs", "below the floor", "needs a newer image",
                                            "could not read or remove")
#: How Windows' words name the way out of a trust folder missing or unreadable.
FROM_THE_INSTALLER = "run Install-TagPup.ps1 again as administrator"


class Reason(str):
    """Why a version is refused, in a sentence (a str: a caller that reads one reads it unchanged), and its `kind`."""

    def __new__(cls, text, kind=DIFFERS):
        reason = super().__new__(cls, text)
        reason.kind = kind
        return reason


def trust_in(tools):
    """The trust files the installer writes in the tools folder `tools` (deploy.TRUST), a Trust; None when that folder is
    absent (FileNotFoundError on it alone: a server set up before the installer wrote it). Any other OSError is
    raised: a folder that cannot be looked at is never taken as absent."""
    folder = os.path.join(tools, deploy.TRUST)
    try:
        os.stat(folder)   # unbounded: the tools folder, local and administrators-only
    except FileNotFoundError:
        return None
    return Trust(os.path.join(folder, TRUST_ROOT), os.path.join(folder, SIGNER))


def _whose(trust):
    """The trust files' owner, in words: the image's, or the installer's folder."""
    return "the image's" if isinstance(trust, Image) else "the installer's"


def bundle_of(zip_path):
    """The attestation's bundle a release's zip is verified against: BUNDLE beside it, as SHA256SUMS is."""
    return os.path.join(os.path.dirname(zip_path), BUNDLE)


def kept_zip(installed, name):
    """The zip version `name` of `installed` was unpacked from, kept beside it (its bundle beside that)."""
    return os.path.join(installed, KEPT, name, deploy.ZIP % name)


def command(zip_path, repo, signer=None, trusted_root=None, environ=None):
    """`gh attestation verify` of the zip: built by `repo`'s release workflow (`signer`, else the repository's
    SIGNER_WORKFLOW), from main, on GitHub's own runners, proven by the bundle beside it (never by GitHub's API, which
    would need a token); against `trusted_root` when given (offline: the image's), else Sigstore's, fetched. gh by its
    full path on `environ`'s PATH (deploy.program: FileNotFoundError when no folder of it holds gh)."""
    return ([deploy.program("gh", environ), "attestation", "verify", zip_path, "--repo", repo,
             "--signer-workflow", signer or "%s/%s" % (repo, SIGNER_WORKFLOW), "--source-ref", SOURCE_REF,
             "--deny-self-hosted-runners", "--bundle", bundle_of(zip_path)]
            + (["--custom-trusted-root", trusted_root] if trusted_root else []))


def gh_refusal(zip_path, repo, signer=None, trust=None, run=processes.run, environ=None):
    """Why gh does not prove the zip (`command`), or None: a zip with no bundle beside it, or one larger than any
    (MOST_BUNDLE), is refused before gh runs (nothing is looked up another way), and gh missing, failing or past
    GH_SECONDS refuses: never a skip. `trust`: the trust files gh verifies against offline (an Image, a Trust), or None
    (online); gh refusing against a Trust names the installer's way out, since a trust root older than the release's
    signing is refused as a zip not the release's is."""
    trusted_root = trust.trust_root if trust else None
    bundle = bundle_of(zip_path)
    try:
        size = os.path.getsize(bundle)   # unbounded: the download's own folder, the kept one, or a zip given here
    except FileNotFoundError:
        return Reason("%s has no %s beside it, the attestation's bundle its release publishes: it is not verified any "
                      "other way" % (os.path.basename(zip_path), BUNDLE))
    except OSError as e:
        return Reason("its %s could not be read (%s)" % (BUNDLE, type(e).__name__), UNREADABLE)
    if size > MOST_BUNDLE:
        return Reason("%s is larger than any attestation's bundle (%d bytes): gh is not given it" % (BUNDLE, MOST_BUNDLE))
    try:
        done = run(command(zip_path, repo, signer, trusted_root, environ), capture_output=True, text=True,
                   timeout=GH_SECONDS)
    except FileNotFoundError:
        return Reason("gh is not installed, so the release's attestation cannot be checked", UNREADABLE)
    except (OSError, subprocess.SubprocessError) as e:
        return Reason("gh could not check the release's attestation (%s)" % type(e).__name__, UNREADABLE)
    if done.returncode:
        said = (done.stderr or done.stdout or "").strip().splitlines()
        fix = ("; if it was signed after %s was written, %s" % (trusted_root, FROM_THE_INSTALLER)
               if isinstance(trust, Trust) else "")
        return Reason("gh refused the release's attestation%s%s" % (": " + said[-1] if said else "", fix))
    return None


def signer_of(trust):
    """(the repository, the signer workflow) the trust files' signer file names (an Image's, root-owned; a Trust's, the
    installer's). ValueError when it cannot be read or names neither; on Windows the sentence names the way out."""
    fix = "" if isinstance(trust, Image) else ": %s" % FROM_THE_INSTALLER
    try:
        with open(trust.signer, encoding="utf-8") as handle:
            named = json.load(handle)
    except (OSError, ValueError) as e:
        raise ValueError("%s %s, naming the repository releases come from, could not be read (%s)%s"
                         % (_whose(trust), trust.signer, type(e).__name__, fix)) from None
    if not (isinstance(named, dict) and all(isinstance(named.get(key), str) and named[key] for key in ("repo", "signer"))):
        raise ValueError("%s %s names no repository and signer%s" % (_whose(trust), trust.signer, fix))
    return named["repo"], named["signer"]


def needs_a_newer_image(lock, image, hashed=False):
    """Why a release whose lock of the variant is the bytes `lock` cannot run on the image's environment, or None.
    `hashed`: `lock` is the lock's SHA-256 in hex, as the release.json beside a release's zip names it (the updater asks
    before it downloads the zip; the install asks again of the lock inside it)."""
    try:
        with open(image.lock, "rb") as handle:
            held = handle.read()
    except OSError as e:
        return Reason("the lock of the image's Python environment (%s) could not be read (%s)"
                      % (image.lock, type(e).__name__), UNREADABLE)
    if (hashlib.sha256(held).hexdigest() if hashed else held) == lock:
        return None
    return Reason("it needs a newer image: its lock is not the one the image's Python environment was built from (%s)"
                  % NEWER_IMAGE, LOCK_DIFFERS)


def _digest(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1 << 20), b""):
        digest.update(block)
    return digest.digest()


def linked(info):
    """Whether the `os.lstat` answer `info` is a link: a symlink, or on Windows any reparse point (an NTFS junction,
    which `os.walk` and S_ISLNK do not take for one on Python 3.11). Nothing goes through one: not a read, a removal
    or a walk."""
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def is_link(path):
    """Whether `path` is a link (`linked`); one that cannot be looked at is not."""
    try:
        info = os.lstat(path)   # unbounded: a folder of the installed copy
    except OSError:
        return False
    return linked(info)


def _raise(error):
    raise error


def _inside(path, folder):
    """`path` as a member of the version at `folder` names it (forward slashes): not a path."""
    return os.path.relpath(path, folder).replace(os.sep, "/")


def without_bytecode(folder, image=IMAGE):
    """Remove every BYTECODE folder under the version folder `folder`, before it is checked (the module's 3): (how
    many were removed, a Reason why one could not be, or None). The whole folder is walked first, following no link:
    one anywhere (DIFFERS) removes nothing. One that may not be removed (UNREADABLE) was written by another user or is
    held open: the sentence names how it is removed, as nothing else does once the host has stopped, in a container's
    words for an Image, in Windows' for a Trust (`refusal`'s `image`)."""
    if is_link(folder):
        return 0, Reason("its folder is a link")
    found = []
    try:
        for top, dirs, files in os.walk(folder, onerror=_raise):   # unbounded: the installed folder's own version
            for each in dirs + files:
                if is_link(os.path.join(top, each)):
                    return 0, Reason("%s is a link" % _inside(os.path.join(top, each), folder))
            if BYTECODE in dirs and BYTECODE not in _inside(top, folder).split("/"):
                found.append(os.path.join(top, BYTECODE))
    except OSError as e:
        return 0, Reason("it could not be read (%s)" % type(e).__name__, UNREADABLE)
    for removed, path in enumerate(found):
        try:
            shutil.rmtree(path)
        except OSError as e:
            why = "its %s could not be removed (%s)" % (_inside(path, folder), type(e).__name__)
            if isinstance(e, PermissionError) and not isinstance(image, Image):
                why += (": a program holds a file of it open, or an account other than the service's wrote it; end "
                        "that program, or remove it as administrator (Remove-Item -LiteralPath '%s' -Recurse -Force), "
                        "then start TagPup's service again" % path)
            elif isinstance(e, PermissionError):
                why += (": a Python run as another user wrote it (docker exec -u root); remove it (docker exec -u "
                        "root <TagPup's container> find %s -name %s -exec rm -rf {} +), then restart the "
                        "container" % (folder, BYTECODE))
            return removed, Reason(why, UNREADABLE)
    return len(found), None


def unlike(folder, zip_path, name):
    """Why the version folder `folder` is not exactly the unpack of the zip at `zip_path` of version `name` (the
    module's 3), a Reason, or None; one that cannot be read is not (UNREADABLE). A link or junction is never followed:
    it is refused where it is found."""
    try:
        with zipfile.ZipFile(zip_path) as archive:
            named = archive.read(VERSION_FILE).decode("utf-8").splitlines()[0].strip()
            if named != name:
                return Reason("the zip it is held to is of TagPup %s" % named)
            members = {info.filename: info for info in archive.infolist() if not info.is_dir()}
            if linked(os.lstat(folder)):   # unbounded: the installed folder's own version
                return Reason("its folder is a link")
            seen = set()
            for top, dirs, files in os.walk(folder, onerror=_raise):   # unbounded: as above, no link followed
                dirs.sort()
                for each in sorted(dirs) + sorted(files):
                    path = os.path.join(top, each)
                    inside = _inside(path, folder)
                    info = os.lstat(path)   # unbounded: as above
                    if linked(info):
                        return Reason("%s is a link" % inside)
                    if each in dirs:
                        continue
                    if not stat.S_ISREG(info.st_mode) or (inside != MARK and inside not in members):
                        return Reason("%s is not a file of its release" % inside)
                    if inside == MARK:
                        continue
                    with open(path, "rb") as handle, archive.open(members[inside]) as member:
                        if info.st_size != members[inside].file_size or _digest(handle) != _digest(member):
                            return Reason("%s is not its release's" % inside)
                    seen.add(inside)
            gone = sorted(set(members) - seen)
            return Reason("%s of its release is missing" % gone[0]) if gone else None
    except (OSError, KeyError, IndexError, ValueError, zipfile.BadZipFile) as e:
        return Reason("it could not be checked against the zip it is held to, %s (%s)" % (zip_path, type(e).__name__),
                      UNREADABLE)


def below_the_image(name, baked, image=IMAGE):
    """Why version `name` is below the floor (the module's 1), a Reason (BELOW), or None. `baked`: (the tag, the folder)
    of the release the image holds, or on Windows the installer dropped (`image` a Trust), or None."""
    if isinstance(image, Image):
        if baked is None:
            return Reason("the image holds no release (%s), the one a container is never taken below" % deploy.DROP,
                          BELOW)
        holder, never = "this image holds", "a container never starts one older"
    else:
        if baked is None:
            return Reason("Install-TagPup.ps1 dropped no release (%s), the one the service is never taken below"
                          % deploy.DROP, BELOW)
        holder, never = "Install-TagPup.ps1 dropped", "the service never starts one older"
    if deploy.newer(baked[0], name):
        return Reason("it is older than TagPup %s, the release %s, and %s" % (baked[0], holder, never), BELOW)
    return None


def refusal(installed, name, variant, baked, image=IMAGE, environ=None, run=processes.run):
    """Why the host does not start version `name` of `installed` (the module's checks), a Reason, or None. `baked`: (the
    tag, the folder) of the release in `<Tools>/drop` (the floor), or None; `variant` machine.json's; `image` an Image
    in a container (its trust files and its lock), a Trust on Windows (the trust files alone); `environ` the servers'
    variables (gh on their PATH, the tools folder's)."""
    why = below_the_image(name, baked, image)
    if why:
        return why
    if name == baked[0]:
        zip_path = os.path.join(baked[1], deploy.ZIP % name)   # the drop's own: root's or the administrators', read-only
    else:
        zip_path = kept_zip(installed, name)
        try:
            repo, signer = signer_of(image)
        except ValueError as e:
            return Reason(str(e), UNREADABLE)
        if not os.path.isfile(zip_path):   # unbounded: the installed folder's own
            return Reason("no zip of its release is kept for it (%s)" % zip_path)
        why = gh_refusal(zip_path, repo, signer, image, run, environ)
        if why:
            return why
    code = os.path.join(installed, deploy.VERSIONS, name)
    why = unlike(code, zip_path, name)
    if why or not isinstance(image, Image):
        return why
    try:
        with open(os.path.join(code, deploy.LOCKS, deploy.lock_name(variant)), "rb") as handle:
            lock = handle.read()
    except (OSError, deploy.MachineError) as e:
        return Reason("its lock could not be read (%s)" % e, UNREADABLE)
    return needs_a_newer_image(lock, image)
