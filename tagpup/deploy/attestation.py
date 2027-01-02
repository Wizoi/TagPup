"""A release's attestation, and in a container the release checked at every start (docs/plans/linux-install.md, "The
container", L7b).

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
   the image's root-owned file (Image.signer), never machine.json, the home, an argument or a variable;
3. that zip names the version (its VERSION.txt), and the version's folder is its unpack exactly: every member there,
   byte for byte, and no other file but the unpack's MARK and no link. Bytecode is removed before (`without_bytecode`,
   the host's): the servers the host starts write none (PYTHONDONTWRITEBYTECODE, host.environment), a Python it did
   not start on the version's code writes it (the CLI by `docker exec`, with the image's environment), and Python runs
   a .pyc in its source's place, so none is kept whoever wrote it;
4. its lock is the one the image's Python environment was built from (the image owns the Python packages, owner
   2027-01-01): a release with another lock needs a newer image (`needs_a_newer_image`, asked at install too).

A check that cannot read (gh missing or past its time, the bundle, the image's files or a version's file unreadable)
refuses, never accepts. It stops persistence across a restart through a version's files only: a process running as the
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
#: What the image holds, root-owned and read-only (docs/plans/linux-install.md, "The container"; L9 bakes them): the
#: Sigstore trust root gh verifies against offline, the file naming the repository and signer workflow releases come
#: from ({"repo": ..., "signer": ...}), the Python of the image's environment the servers run on, and the lock it was
#: built from.
Image = namedtuple("Image", "trust_root signer python lock")
IMAGE = Image("/opt/tagpup/trust/trusted_root.jsonl", "/opt/tagpup/trust/signer.json", "/opt/tagpup/env/bin/python",
              "/opt/tagpup/env/lock.txt")
NEWER_IMAGE = "pull the new image"
#: The folder Python writes a module's bytecode in, beside its source.
BYTECODE = "__pycache__"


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


def gh_refusal(zip_path, repo, signer=None, trusted_root=None, run=processes.run, environ=None):
    """Why gh does not prove the zip (`command`), or None: a zip with no bundle beside it, or one larger than any
    (MOST_BUNDLE), is refused before gh runs (nothing is looked up another way), and gh missing, failing or past
    GH_SECONDS refuses: never a skip."""
    bundle = bundle_of(zip_path)
    if not os.path.isfile(bundle):   # unbounded: the download's own folder, the kept one, or a zip given here
        return "%s has no %s beside it, the attestation's bundle its release publishes: it is not verified any other " \
               "way" % (os.path.basename(zip_path), BUNDLE)
    if os.path.getsize(bundle) > MOST_BUNDLE:   # unbounded: as above
        return "%s is larger than any attestation's bundle (%d bytes): gh is not given it" % (BUNDLE, MOST_BUNDLE)
    try:
        done = run(command(zip_path, repo, signer, trusted_root, environ), capture_output=True, text=True,
                   timeout=GH_SECONDS)
    except FileNotFoundError:
        return "gh is not installed, so the release's attestation cannot be checked"
    except (OSError, subprocess.SubprocessError) as e:
        return "gh could not check the release's attestation (%s)" % type(e).__name__
    if done.returncode:
        said = (done.stderr or done.stdout or "").strip().splitlines()
        return "gh refused the release's attestation%s" % (": " + said[-1] if said else "")
    return None


def signer_of(image):
    """(the repository, the signer workflow) the image's root-owned file names. ValueError when it cannot be read or
    names neither."""
    try:
        with open(image.signer, encoding="utf-8") as handle:
            named = json.load(handle)
    except (OSError, ValueError) as e:
        raise ValueError("the image's %s, naming the repository releases come from, could not be read (%s)"
                         % (image.signer, type(e).__name__)) from None
    if not (isinstance(named, dict) and all(isinstance(named.get(key), str) and named[key] for key in ("repo", "signer"))):
        raise ValueError("the image's %s names no repository and signer" % image.signer)
    return named["repo"], named["signer"]


def needs_a_newer_image(lock, image, hashed=False):
    """Why a release whose lock of the variant is the bytes `lock` cannot run on the image's environment, or None.
    `hashed`: `lock` is the lock's SHA-256 in hex, as the release.json beside a release's zip names it (the updater asks
    before it downloads the zip; the install asks again of the lock inside it)."""
    try:
        with open(image.lock, "rb") as handle:
            held = handle.read()
    except OSError as e:
        return "the lock of the image's Python environment (%s) could not be read (%s)" % (image.lock, type(e).__name__)
    if (hashlib.sha256(held).hexdigest() if hashed else held) == lock:
        return None
    return "it needs a newer image: its lock is not the one the image's Python environment was built from (%s)" % (
        NEWER_IMAGE)


def _digest(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1 << 20), b""):
        digest.update(block)
    return digest.digest()


def _linked(info):
    """A link, as the container's Linux has them (the check runs in a container alone)."""
    return stat.S_ISLNK(info.st_mode)


def without_bytecode(folder):
    """Remove every BYTECODE folder under the version folder `folder`, before it is checked (the module's 3): (how
    many were removed, why one could not be, or None). A link is never followed: rmtree refuses one, and so the check.
    One that may not be removed was written by another user (`docker exec -u root`): the sentence names the command that
    removes them, as nothing else in a container does once the host has stopped."""
    removed = 0
    for top, dirs, _files in os.walk(folder):   # unbounded: the installed folder's own version, no link followed
        if BYTECODE in dirs:
            dirs.remove(BYTECODE)
            try:
                shutil.rmtree(os.path.join(top, BYTECODE))
            except OSError as e:
                why = "its %s could not be removed (%s)" % (os.path.relpath(
                    os.path.join(top, BYTECODE), folder).replace(os.sep, "/"), type(e).__name__)
                if isinstance(e, PermissionError):
                    why += (": a Python run as another user wrote it (docker exec -u root); remove it (docker exec -u "
                            "root <TagPup's container> find %s -name %s -exec rm -rf {} +), then restart the "
                            "container" % (folder, BYTECODE))
                return removed, why
            removed += 1
    return removed, None


def unlike(folder, zip_path, name):
    """Why the version folder `folder` is not exactly the unpack of the zip at `zip_path` of version `name` (the
    module's 3), or None; one that cannot be read is not."""
    try:
        with zipfile.ZipFile(zip_path) as archive:
            named = archive.read(VERSION_FILE).decode("utf-8").splitlines()[0].strip()
            if named != name:
                return "the zip it is held to is of TagPup %s" % named
            members = {info.filename: info for info in archive.infolist() if not info.is_dir()}
            if _linked(os.lstat(folder)):   # unbounded: the installed folder's own version
                return "its folder is a link"
            seen = set()
            for top, dirs, files in os.walk(folder):   # unbounded: the installed folder's own version, no link followed
                dirs.sort()
                for each in sorted(dirs) + sorted(files):
                    path = os.path.join(top, each)
                    inside = os.path.relpath(path, folder).replace(os.sep, "/")   # not a path: a zip member's name
                    info = os.lstat(path)   # unbounded: as above
                    if _linked(info):
                        return "%s is a link" % inside
                    if each in dirs:
                        continue
                    if not stat.S_ISREG(info.st_mode) or (inside != MARK and inside not in members):
                        return "%s is not a file of its release" % inside
                    if inside == MARK:
                        continue
                    with open(path, "rb") as handle, archive.open(members[inside]) as member:
                        if info.st_size != members[inside].file_size or _digest(handle) != _digest(member):
                            return "%s is not its release's" % inside
                    seen.add(inside)
            gone = sorted(set(members) - seen)
            return "%s of its release is missing" % gone[0] if gone else None
    except (OSError, KeyError, IndexError, ValueError, zipfile.BadZipFile) as e:
        return "it could not be checked against the zip it is held to, %s (%s)" % (zip_path, type(e).__name__)


def below_the_image(name, baked):
    """Why version `name` is below the release the image holds (the module's 1, the floor), or None. `baked`: (the tag,
    the folder) of the image's drop, or None."""
    if baked is None:
        return "the image holds no release (%s), the one a container is never taken below" % deploy.DROP
    if deploy.newer(baked[0], name):
        return "it is older than TagPup %s, the release this image holds, and a container never starts one older" % (
            baked[0])
    return None


def refusal(installed, name, variant, baked, image=IMAGE, environ=None, run=processes.run):
    """Why the host of a container does not start version `name` of `installed` (the module's checks), or None.
    `baked`: (the tag, the folder) of the release the image holds in `<Tools>/drop`, or None; `variant` machine.json's;
    `environ` the servers' variables (gh on their PATH, the tools folder's)."""
    why = below_the_image(name, baked)
    if why:
        return why
    if name == baked[0]:
        zip_path = os.path.join(baked[1], deploy.ZIP % name)   # the image's own: root-owned, read-only
    else:
        zip_path = kept_zip(installed, name)
        try:
            repo, signer = signer_of(image)
        except ValueError as e:
            return str(e)
        if not os.path.isfile(zip_path):   # unbounded: the installed folder's own
            return "no zip of its release is kept for it (%s)" % zip_path
        why = gh_refusal(zip_path, repo, signer, image.trust_root, run, environ)
        if why:
            return why
    code = os.path.join(installed, deploy.VERSIONS, name)
    why = unlike(code, zip_path, name)
    if why:
        return why
    try:
        with open(os.path.join(code, deploy.LOCKS, deploy.lock_name(variant)), "rb") as handle:
            lock = handle.read()
    except (OSError, deploy.MachineError) as e:
        return "its lock could not be read (%s)" % e
    return needs_a_newer_image(lock, image)
