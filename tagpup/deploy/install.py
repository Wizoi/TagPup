"""A release installed into an installed folder: the one way it is done (docs/plans/server-install-and-updates.md, "The
service installs itself"). `install` is called by the update (tagpup.deploy.updater, a release it downloaded) and by
`install_app.py --release` (the host's first start from the drop, a desktop sandbox); nothing else installs a release.

In order, each step refusing with none of the later ones done:

1. room: the disk of the environments holds the version's code, and an environment when the lock's is not ready there,
   and the disk of uv's cache (UV_CACHE_DIR) that environment's packages (environments.room);
2. `release.take` under INSTALL_LOCK: the zip checked (its hash, its attestation, its members, the manifest inside it,
   each library of the home) and unpacked into `versions/<version>`; then, in the same hold, the zip and its bundle kept
   beside the version (`keep`: `releases/<version>`, attestation.kept_zip), which a container's host checks the version
   against at every start;
3. the environment of the version's lock of `variant`, from wheels alone and only from the bytes the checked
   release.json names (environments.environment), outside the lock: a build may take an hour, and the lock held over it
   would keep a by-hand install (600 s) and the switch waiting for it. In a container (host.IN_A_CONTAINER) none: the
   image owns the Python environment, so a release whose lock is not the image's is refused, "needs a newer image",
   before anything is checked or written. There, and on Windows under a host whose tools folder holds the installer's
   trust folder (`trust`), its attestation is verified as the host's start verifies it, offline against that trust
   root and by the repository and signer its signer file names (tagpup.deploy.attestation), a zip given by hand (a
   local build) among them; with no trust folder there yet, as the caller's `verify` says (online);
4. the version's own `--check`, on that environment (launcher.starts);
5. under INSTALL_LOCK again, the version's folder still there (another install may have pruned it during the build):
   the prune: the versions but the newest KEEP, never the new one, the one current.txt names,
   the host's `previous` (what it rolls back to while an update has not come up) and `rolled_back.to` (what it rolled
   back to), one a server's record names or a running Python has open; then the kept zips of the versions gone, and
   the environments no kept version's lock names (environments.remove_unused). Another install holding the lock longer than this one waits leaves the prune to
   the next install. Then, in the same hold, the caller's `then`.

It never writes current.txt itself: `install_app.py --release` does as its `then`, and the switch at an update's end
(serving.write_current), so current.txt never names a version that is gone, whose environment is not ready or whose
--check failed.
A stop anywhere leaves current.txt as it was: the next install takes the same version again (`take` finds it whole) and
builds an environment cut short again; a version being removed is renamed `<name>.partial` first, so one a stop cut
short is no version (`versions`) and the next removal or `take` removes it. The standard library and TagPup's own modules alone: it
runs on the base Python before any environment exists, and imports no job's module.

Before any of it, and before `install_app.py --release` reads the home, the account is asked (`refusal`): the installed
folder is the service's account's, which may plant a link there that steers whoever writes, removes or opens by path,
so an install runs as that account (the host's first start, an update) or from a window that is not elevated (a desktop
sandbox, a -NoService rehearsal), and an elevated administrator or a system account running a drop's install_app.py
by hand is refused, nothing opened; off Windows, so is an install as root or able to gain a privilege. The judge is
the host's (tagpup.deploy.account, which start.py asks too).
"""
import contextlib
import os
import shutil
import zipfile
from collections import namedtuple

from tagpup import config, launcher
from tagpup.core import byte_lock, paths, processes, serving
from tagpup.core.result import Unavailable
from tagpup.deploy import (ENVS, INSTALL_LOCK, LOCKS, PARTIAL, TOOLS_VARIABLE, VERSIONS, MachineError, account,
                           attestation, environments, host, lock_name, lock_names, release)

#: Versions kept by a prune: the newest three (and those `to_remove` never removes).
KEEP = 3

#: What `install` did: the version's name, its folder, its environment's Python, the versions the prune removed.
Installed = namedtuple("Installed", "name folder python removed")


class Busy(Unavailable):
    """Another install held INSTALL_LOCK as long as this one waits: this step did nothing (try again later)."""


@contextlib.contextmanager
def held(installed, wait):
    """INSTALL_LOCK of `installed` held, waiting for another install as long as `wait` seconds; Busy when it did not
    finish."""
    lock = byte_lock.Lock(os.path.join(installed, INSTALL_LOCK))
    if not lock.acquire(wait=wait):
        raise Busy("another install has not finished in %d s" % wait)
    try:
        yield
    finally:
        lock.release()


def versions(installed):
    """The versions in `installed`, by name: a release's unpack under way, or cut short, or a version being removed
    (`<name>.partial`) is none."""
    folder = os.path.join(installed, VERSIONS)
    if not os.path.isdir(folder):   # unbounded: the installed copy's own folder
        return []
    return sorted(name for name in os.listdir(folder)   # unbounded: the installed copy's own versions folder
                  if os.path.isdir(os.path.join(folder, name)) and not name.endswith(PARTIAL))   # unbounded: own


def to_remove(existing, new, current, in_use=(), kept=()):
    """The versions to delete: all but the newest KEEP, never the new one, the `current` one (current.txt's), one a
    running server runs from (`in_use`), nor one of `kept` (the host's rollback's, `kept_for_a_rollback`)."""
    ordered = sorted(set(existing) | {new})
    keep = {new, current} | set(in_use) | set(kept)
    return [name for name in ordered[:-KEEP] if name not in keep]


def kept_for_a_rollback(installed):
    """The versions the host of `installed` may start again: its state's `previous` (an update that has not come up yet
    rolls back to it) and `rolled_back.to` (the one it rolled back to)."""
    state = host.Host(installed, None, None).state()
    return {name for name in (state.get("previous"), (state.get("rolled_back") or {}).get("to"))
            if isinstance(name, str)}


def open_by_running_pythons(installed, names, lines):
    """The versions among `names` that a running python has open: the version's folder is in the command line of a
    python process (`lines`, processes.python_command_lines), however it was started. A server that began before
    records existed, or by hand, has none to be found by (docs/findings.md, #756)."""
    text = [paths.name_key(line) for line in lines]
    return {name for name in names
            if any(paths.key(os.path.join(installed, VERSIONS, name)) + os.sep in line for line in text)}


def leave_what_is_open(installed, removing, say):
    """`removing` without the versions a running python has open. When the running programs cannot be
    listed nothing can be shown not to be open, and no old version is removed this time."""
    if not removing:
        return removing
    lines = processes.python_command_lines()
    if lines is None:
        say("keeping      %s (the running programs could not be listed to see whether one has them open)"
            % ", ".join(removing))
        return []
    found = open_by_running_pythons(installed, removing, lines)
    for name in removing:
        if name in found:
            say("keeping      %s (a running program has it open)" % os.path.join(installed, VERSIONS, name))
    return [name for name in removing if name not in found]


def remove_versions(installed, names, say):
    """Remove the versions `names` of `installed`, and every `.partial` an earlier removal or unpack left: the names of
    `names` that are gone. Each is renamed `<name>.partial` first, so one a stop cuts short is no version; one that will
    not be renamed (a program holds a file of it) is kept, and a `.partial` that will not go is left, each said. A link
    is left alone. The caller holds INSTALL_LOCK."""
    folder = os.path.join(installed, VERSIONS)
    renamed = []
    for name in names:
        path = os.path.join(folder, name)
        if attestation.is_link(path):
            say("left alone   %s (a link, not a version this made)" % path)
            continue
        try:
            os.rename(path, path + PARTIAL)
        except OSError:
            say("could not remove %s; a program started from it may still be running" % path)
            continue
        renamed.append(name)
    left = release.remove_partials(folder)
    for name in left:
        say("could not remove %s; a later install tries again" % os.path.join(folder, name))
    return [name for name in renamed if name + PARTIAL not in left]


def _removing(installed, new, say):
    """The versions a prune after installing `new` removes (to_remove, then leave_what_is_open)."""
    return leave_what_is_open(installed, to_remove(versions(installed), new, serving.read_current(installed),
                                                   launcher.versions_running(), kept_for_a_rollback(installed)), say)


def prune(installed, new, say=print):
    """Remove the versions `_removing`
    names, then the environments no kept version's locks name, every variant's (machine.json's variant changed since
    leaves a kept version, a running server's among them, on the environment it was installed with). The versions
    removed. The caller holds INSTALL_LOCK."""
    envs = os.path.join(installed, ENVS)
    removed = remove_versions(installed, _removing(installed, new, say), say)
    for name in removed:
        say("removed      %s" % os.path.join(installed, VERSIONS, name))
    kept, there = os.path.join(installed, attestation.KEPT), set(versions(installed))
    for name in sorted(os.listdir(kept)) if os.path.isdir(kept) else ():   # unbounded: the installed copy's own
        if name not in there and not attestation.is_link(os.path.join(kept, name)):   # a version gone, or one an unpack cut short
            shutil.rmtree(os.path.join(kept, name), ignore_errors=True)
    kept = [os.path.join(installed, VERSIONS, name, LOCKS, each) for name in versions(installed)
            for each in lock_names()]
    for gone in environments.remove_unused(envs, kept):
        say("removed      %s (no version kept uses it)" % os.path.join(envs, gone))
    return removed


def _member(archive, name):
    """The bytes of the zip's member `name`, read before the zip is proved: refused over release.MOST_ANSWER, however
    large it says or turns out to be, or compressed as no release is (a release is deflated; others unpack without
    bound)."""
    info = archive.getinfo(name)
    if info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) and info.file_size <= release.MOST_ANSWER:
        with archive.open(info) as member:
            data = member.read(release.MOST_ANSWER + 1)
        if len(data) <= release.MOST_ANSWER:
            return data
    raise release.ReleaseRefused("the zip's %s is too large, or packed as no release's is" % name)


def _holds(zip_path, variant):
    """(the version the zip's VERSION.txt names, the bytes of its code, its lock of `variant`): what it is installed as
    and the room it needs, read once the zip is the file SHA256SUMS names, before `take` checks it whole."""
    try:
        member = "%s/%s" % (LOCKS, lock_name(variant))   # not a path: a zip member's name
    except MachineError as e:   # a variant this platform has no lock of: refused before the zip is read
        raise release.ReleaseRefused(str(e)) from None
    release.check_hash(zip_path, os.path.join(os.path.dirname(zip_path), release.SUMS))
    try:
        with zipfile.ZipFile(zip_path) as archive:
            name = _member(archive, config.VERSION_FILE).decode("utf-8").splitlines()[0].strip()
            lock = _member(archive, member)
            return name, sum(info.file_size for info in archive.infolist()), lock
    except (OSError, KeyError, IndexError, ValueError, zipfile.BadZipFile) as e:
        raise release.ReleaseRefused("%s is not a release's zip holding a %s and a %s lock (%s)" % (
            os.path.basename(zip_path), config.VERSION_FILE, variant, type(e).__name__)) from None


def refusal(facts=None, folders=()):
    """Why this process may not install a release (the module's doc), or None. `facts`: on Windows its token's (the
    user SID, whether Administrators is enabled in it), asked of Windows in-process (account.token_facts, whose OSError
    is raised), else the process's (account.PosixFacts, `folders` judged: the installed folder and the home, which
    `install` gives), unless a test gives them: GitHub's runner is an elevated administrator. The host's judge: on
    Windows whichever virtual account installs is the service's own (only the host knows which SID the XML names, and
    it refused every other before it started the install), and any account not elevated is allowed as in a -NoService
    tools folder; on a domain controller only a token the service's gMSA could be (the host judged its SID against the
    XML's; account.install_refusal_on_a_controller), never as in a -NoService tools folder; off Windows, as the host is judged
    (account.posix_refusal)."""
    if not account.WINDOWS:
        return account.posix_refusal(account.posix_facts(folders) if facts is None else facts)
    facts = account.WindowsFacts(*(account.token_facts() if facts is None else facts))
    user, administrator = facts.user, facts.administrator
    if facts.controller:
        return account.install_refusal_on_a_controller(facts)
    if account.refusal(facts, user if user.startswith(account.VIRTUAL_ACCOUNT) else None, True) is None:
        return None
    return ("this install runs as %s%s, and the installed folder is written by the service's account alone (the host "
            "installs the drop at its start) or from a window that is not elevated: an elevated run would write where "
            "that account may plant a link" % (account.REFUSED_ACCOUNTS.get(user, user),
                                                 ", elevated" if administrator else ""))


def trust(environ=None):
    """The trust files a release is verified against offline (the module's 3): the image's in a container; on Windows
    those of the tools folder the host names to its servers (TOOLS_VARIABLE, attestation.trust_in), or None: not under
    a host (a desktop install), or its tools folder holds no trust folder yet (the installer wrote none: online, the
    owner's answer of 2027-01-02). ReleaseRefused when the folder cannot be looked at."""
    if host.IN_A_CONTAINER:
        return attestation.IMAGE
    tools = (os.environ if environ is None else environ).get(TOOLS_VARIABLE)
    if not tools:
        return None
    try:
        return attestation.trust_in(tools)
    except OSError as e:
        raise release.ReleaseRefused("the trust folder of %s could not be looked at (%s): %s" % (
            tools, type(e).__name__, attestation.FROM_THE_INSTALLER)) from None


def keep(installed, name, zip_path):
    """Keep the zip version `name` was unpacked from, and its bundle when it has one, beside it (attestation.kept_zip),
    each written whole. The caller holds INSTALL_LOCK."""
    target = attestation.kept_zip(installed, name)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    for source, kept in ((zip_path, target), (attestation.bundle_of(zip_path), attestation.bundle_of(target))):
        if os.path.abspath(source) == os.path.abspath(kept) or not os.path.isfile(source):   # unbounded: a local build
            continue
        shutil.copyfile(source, kept + PARTIAL)
        os.replace(kept + PARTIAL, kept)


def _still_there(folder, name):
    """Refused when the version this install unpacked is gone: another install's prune removed it during the build."""
    if not os.path.isdir(folder):   # unbounded: the installed copy's own versions folder
        raise release.ReleaseRefused("another install removed version %s while this one built its environment: run it "
                                     "again" % name)


def install(installed, home, zip_path, variant, tag=None, verify=None, local_build=False, apply=True, say=print,
            wait=0, run=processes.run, starts=None, go_on=None, then=None, facts=None):
    """Install the release whose zip is `zip_path` (SHA256SUMS beside it, and release.BUNDLE for `verify`) into
    `installed` for the home `home`, its
    environment of the lock of `variant` (the module's steps). `tag`: the release GitHub named, which `take` refuses a
    zip of another version for; else the version its VERSION.txt names. `verify` its attestation (release.take;
    `local_build` a zip built here, which has none). `wait`: how long INSTALL_LOCK is waited for, at each of its two
    holds. `run` runs gh and uv, `starts` the version's --check (launcher.starts), `go_on` between the steps (raising
    stops it). `then(name)`: run last, in the second hold of INSTALL_LOCK, where no other install can have removed
    the version. Not `apply`: what it would do, said, nothing written. `facts`: as `refusal`'s, which is asked first.
    An Installed; ReleaseRefused (`refusal`'s among them, nothing opened), EnvironmentRefused, Busy (at `take`, and at
    the end with a `then`) or Unavailable with `then` not run."""
    why = refusal(facts, (installed, home))
    if why:
        raise release.ReleaseRefused(why)
    named, code_bytes, lock = _holds(zip_path, variant)
    name = tag or named
    envs = os.path.join(installed, ENVS)
    python = environments.python_of(environments.folder_of(envs, lock))
    held_to = trust()
    if host.IN_A_CONTAINER:   # the image's environment (the module's 3)
        why = attestation.needs_a_newer_image(lock, held_to)
        if why:
            raise release.ReleaseRefused("TagPup %s was not installed: %s" % (name, why))
        python = held_to.python
    if held_to is not None:   # its attestation offline, as the host's start verifies it (the module's 3)
        try:
            repo, signer = attestation.signer_of(held_to)
        except ValueError as e:
            raise release.ReleaseRefused(str(e)) from None
        verify = release.attested_by(repo, run, signer, held_to.trust_root)
    say("install      %s  (release %s)" % (os.path.join(installed, VERSIONS, name), os.path.basename(zip_path)))
    say("home         %s  (data/)" % home)
    say("python       %s  (the %s lock's environment)" % (python, variant))
    if held_to is not None:
        say("attestation  offline, against %s  (releases of %s)" % (held_to.trust_root, repo))
    current = serving.read_current(installed)
    if current:
        say("replacing    %s" % current)
    if not apply:
        for old in _removing(installed, name, say):
            say("removing     %s" % os.path.join(installed, VERSIONS, old))
        say("\nDry run. Nothing was changed. Re-run with --apply to install.")
        return Installed(name, None, python, [])
    go_on = go_on or (lambda: None)
    environments.room(envs, code_bytes, None if host.IN_A_CONTAINER else lock, cache=os.environ.get("UV_CACHE_DIR"))
    with held(installed, wait):
        folder, manifest, _verdicts = release.take(zip_path, os.path.join(os.path.dirname(zip_path), release.SUMS),
                                                   name, os.path.join(installed, VERSIONS), home, verify=verify,
                                                   local_build=local_build)
        keep(installed, name, zip_path)
    go_on()
    if not host.IN_A_CONTAINER:
        python = environments.python_of(environments.environment(
            envs, os.path.join(folder, LOCKS, lock_name(variant)),
            sha256=release.lock_named(manifest, variant), run=run))
    go_on()
    why = (starts or launcher.starts)(python, folder, home)
    if why:
        _still_there(folder, name)
        raise release.ReleaseRefused("version %s does not start here: %s" % (name, why))
    go_on()
    try:
        with held(installed, wait):
            _still_there(folder, name)
            removed = prune(installed, name, say)
            if then:
                then(name)
    except Busy:
        if then:
            raise
        say("kept         every version: another install holds %s, and the next install removes what none uses"
            % INSTALL_LOCK)
        removed = []
    return Installed(name, folder, python, removed)
