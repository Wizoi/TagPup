"""One Python environment per lock file, shared by every version whose lock is the same bytes
(docs/plans/server-install-and-updates.md, U3).

No program inside the folder being built is ever run: the installer is elevated and the service's account may write
there, so uv is given the base interpreter (`uv python find`) and installs with `--prefix` (the entry-point launchers
in its `Scripts` therefore start the base Python: run a package as `-m`).

`envs/<sha256 of the lock's bytes>/` is built with `uv venv` and `uv pip sync --require-hashes --no-build` from a copy
of the lock taken in the same read the name was computed from: the name is never taken from a manifest, and a lock
changed while it is read cannot be installed under another's name. Those bytes are built only when their SHA-256 is the
one the caller was given, the checked release.json's (a lock changed in the version's folder after `take` checked the
zip builds nothing), and only from wheels: no package's own code runs at an install, and a lock naming a package that
has no wheel here is refused by uv (tools/lock_packages.py locks with --no-build too). The index the packages come from is the lock's own
(`--index-url` lines, written by tools/lock_packages.py). A `ready` mark holding the name is written last: a version
uses an environment only when it is there, and a folder without it, an interrupted build's or one a full disk
stopped, is removed and built again. Two builds of one lock take turns on `<sha256>.lock` (tagpup.core.byte_lock,
let go when its process ends however it ends): the second finds the first's ready and uses it. `room` says, before a
download or an unpack, whether the disk holds what an install needs; `remove_unused` removes the environments no kept
version's lock names, each under its `<sha256>.lock`, so a build that is not the install's (an update's) is never
removed under it. Both are asked by tagpup.deploy.install, the one install of a release, `remove_unused` under the
installer's lock.
"""
import hashlib
import os
import shutil
import subprocess

from tagpup.core import byte_lock, processes
from tagpup.core.result import Refused
from tagpup.deploy import folder_of, program, python_of  # noqa: F401 -- callers use environments.python_of

#: The Python every environment is made with: the one GitHub tests with (.github/workflows/tests.yml), which
#: `uv python install` put on this machine (U6).
PYTHON = "3.11.9"
READY = "ready"
#: The lock as it was installed, inside the environment.
LOCK_COPY = "lock.txt"
#: The longest one uv step may take (torch's CUDA build, downloaded when uv's cache lacks it).
BUILD_SECONDS = 3600
#: How long a second build of one lock waits for the first.
WAIT = BUILD_SECONDS
#: The disk one environment takes, at most: an estimate. A virtualenv of the cu121 lock held 5.3 GB on 2026-12-27; uv
#: unpacks beside what it installs.
ENVIRONMENT_BYTES = 8 << 30
#: A version's zip and its unpacked code together, at most: an estimate (the code was 11 MB on 2026-12-27).
VERSION_BYTES = 200 << 20


class EnvironmentRefused(Refused):
    """An environment could not be built; the sentence says why. Its folder is left without its mark."""


def _is_ready(folder, digest):
    """Is the environment at `folder` built: its mark there and naming it. Only a mark that is not there says not built;
    one there that cannot be read (a scanner's sharing violation, a permission) refuses, and nothing is removed: a
    running version may be using that environment."""
    try:
        with open(os.path.join(folder, READY), encoding="ascii") as handle:
            return handle.read().strip() == digest
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as e:
        raise EnvironmentRefused("the environment %s has a ready mark that cannot be read (%s); nothing was removed"
                                 % (os.path.basename(folder), type(e).__name__)) from None


def build_lock(folder):
    """The lock a build of the environment at `folder` holds, and a removal of it takes."""
    return byte_lock.Lock(folder + ".lock")


def free_bytes(folder):
    """The bytes free on the disk `folder` is on (or would be made on: its nearest folder there)."""
    while not os.path.isdir(folder) and os.path.dirname(folder) != folder:   # unbounded: the installed copy's own disk
        folder = os.path.dirname(folder)
    return shutil.disk_usage(folder).free


def room(envs, code_bytes, lock=None, cache=None):
    """Refused unless the disk of `envs` has room for `code_bytes` (a version's zip and code) and an environment, when
    the bytes of the lock (`lock`) name none ready there; and then the disk of `cache` (uv's, UV_CACHE_DIR) room for
    that environment's packages too: on another disk than the environments (an installer's run, its cache in the tools
    folder on the system disk) uv copies them where it would link them. `lock` None, before a download, when the lock
    is not known yet: the code alone, and the install checks again with the lock before it unpacks (the plan's U3: "an
    environment if the lock is new")."""
    folder = None if lock is None else folder_of(envs, lock)
    new = folder is not None and not _is_ready(folder, os.path.basename(folder))
    needed = code_bytes + (ENVIRONMENT_BYTES if new else 0)
    free = free_bytes(envs)
    if free < needed:
        raise EnvironmentRefused("the disk of %s has %.1f GB free and the install needs about %.1f GB%s; nothing was "
                                 "installed" % (envs, free / 2**30, needed / 2**30,
                                                ", a new environment among it" if needed > code_bytes else ""))
    free = free_bytes(cache) if new and cache else ENVIRONMENT_BYTES
    if free < ENVIRONMENT_BYTES:
        raise EnvironmentRefused("the disk of %s, where uv keeps the packages it downloads, has %.1f GB free and a new "
                                 "environment needs about %.1f GB there; nothing was installed"
                                 % (cache, free / 2**30, ENVIRONMENT_BYTES / 2**30))


def remove_unused(envs, locks):
    """Remove each environment under `envs` that none of `locks` (the lock files of the versions kept) is the bytes of:
    the names removed. A lock that cannot be read removes nothing. One a build holds (`<sha256>.lock`: an update's,
    beside the install) is kept, and tried again at the next install. An environment's ready mark goes first, so one
    only partly removed (a file held, a crash) is never used: the next build of its lock removes it and builds it
    again."""
    try:
        keep = set()
        for path in locks:
            with open(path, "rb") as handle:
                keep.add(hashlib.sha256(handle.read()).hexdigest())
        names = os.listdir(envs)   # unbounded: the installed copy's own environments
    except OSError:
        return []
    removed = []
    for name in sorted(set(names) - keep):
        folder = os.path.join(envs, name)
        if not os.path.isdir(folder):   # unbounded: the installed copy's own; a build's lock file is no folder
            continue
        build = build_lock(folder)
        if not build.acquire(0):   # being built: kept
            continue
        try:
            try:
                os.remove(os.path.join(folder, READY))
            except FileNotFoundError:   # a build cut short (its lock let go): removed all the same
                pass
            except OSError:   # held just now: kept, and tried again at the next install
                continue
            shutil.rmtree(folder, ignore_errors=True)
            removed.append(name)
        finally:
            build.release()
    return removed


def _uv(run, args):
    """uv, by its full path (tagpup.deploy.program), run with `args`."""
    try:
        done = run([program("uv")] + args, capture_output=True, text=True, timeout=BUILD_SECONDS)
    except FileNotFoundError:
        raise EnvironmentRefused("uv is not installed, so no environment can be built") from None
    except (OSError, subprocess.SubprocessError) as e:
        raise EnvironmentRefused("uv %s did not finish (%s)" % (args[0], type(e).__name__)) from None
    if done.returncode:
        said = (done.stderr or done.stdout or "").strip().splitlines()
        raise EnvironmentRefused("uv %s failed%s" % (" ".join(args[:2]), ": " + said[-1] if said else ""))
    return done


def environment(envs, lock_path, *, sha256, python=PYTHON, run=processes.run):
    """The folder of the ready environment of the lock at `lock_path`, under `envs`: the one there, or built now.
    EnvironmentRefused, nothing built nor used, when the lock's bytes are not `sha256`'s (the checked release.json's
    for it), and when uv fails (a full disk, no network, a hash that does not match, a package with no wheel)."""
    with open(lock_path, "rb") as handle:
        lock = handle.read()
    folder = folder_of(envs, lock)
    digest = os.path.basename(folder)
    if digest != sha256:
        raise EnvironmentRefused("the lock %s is not the one its release's release.json names: it changed after the "
                                 "release was checked, and nothing was built" % os.path.basename(lock_path))
    if _is_ready(folder, digest):
        return folder
    held = build_lock(folder)
    if not held.acquire(wait=WAIT):
        raise EnvironmentRefused("another install has been building this environment for %d s" % WAIT)
    try:
        if _is_ready(folder, digest):   # built while this one waited
            return folder
        try:
            shutil.rmtree(folder)   # an interrupted build's; one that will not go raises: never built over
        except FileNotFoundError:
            pass
        # --system: never a .venv found from the working folder.
        base = _uv(run, ["python", "find", "--system", "--no-project", python]).stdout.strip()
        _uv(run, ["venv", "--python", base, folder])
        with open(os.path.join(folder, LOCK_COPY), "wb") as handle:
            handle.write(lock)
        _uv(run, ["pip", "sync", "--python", base, "--prefix", folder, "--require-hashes", "--no-build",
                  "--index-strategy", "unsafe-best-match", os.path.join(folder, LOCK_COPY)])
        with open(os.path.join(folder, READY + ".writing"), "w", encoding="ascii") as handle:
            handle.write(digest)
        os.replace(os.path.join(folder, READY + ".writing"), os.path.join(folder, READY))
        return folder
    finally:
        held.release()
