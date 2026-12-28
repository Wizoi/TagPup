"""Build a release of one commit: what .github/workflows/release.yml publishes (docs/plans/server-install-and-updates.md,
U2), and what the tests build to see it.

    .venv/Scripts/python.exe scripts/build_release.py <commit> <empty output folder>

From the commit's tree (`git archive`: an untracked or uncommitted file never comes), the code as
`code_snapshot.copy_code` names it -- the folders, the launchers and the locks -- with `VERSION.txt` (the version's
name, `<UTC stamp>-<commit>`, which `install_app.commit_of` reads) and `release.json` (the manifest) inside, zipped;
then `release.json` again beside the zip, the commit's server installer (INSTALLER: run once on a server, and again to
repair it, before any of TagPup is there to run) and `SHA256SUMS` over the three. The stamp is the commit's committer date, never
the time of the build, and the zip's entries are sorted and dated by it: two builds of one commit are the same bytes.

The release is good only once the zip, unpacked, holds exactly the code (the launchers, each folder, each lock, nothing
else at its top) and its own `tagpup_web.py --check` passes in a home of its own: the server's launcher and what it
imports at start import under the runtime lock, and ffmpeg runs. A module only a route, a job, the CLI or a model
loader imports is not tried here (the `tests` run that preceded the build imports those). Until then nothing is
written to the output folder: a build stopped or refused leaves it empty, and the workflow publishes nothing.
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _root  # noqa: E402,F401
from code_snapshot import FOLDERS, LAUNCHERS, LOCKS, REPO_ROOT, copy_code  # noqa: E402
from sandbox import environment  # noqa: E402
from tagpup.config import VERSION_FILE  # noqa: E402  (the name config.code_version reads, spelled once)
from tagpup.core import processes  # noqa: E402
# The manifest's format and the assets' names, spelt once, by the reader every server installs a release with.
from tagpup.deploy.release import FORMAT, MANIFEST, SUMS, ZIP  # noqa: E402

#: The oldest host (U4, the process the service starts) that may run this release. U4 owns it and moves it beside the
#: host; until the host exists every release names 1.
MIN_HOST = 1
#: The one-time installer on a server (docs/plans/server-install-and-updates.md, U6), from the commit's tree: an asset
#: of its own, attested with the zip, since it runs before any release is on the machine.
INSTALLER = "scripts/Install-TagPup.ps1"
#: Characters of the commit in a version's name: fixed, so the name never depends on the clone's other objects.
SHORT = 12
#: The longest the zip's own --check may take (the server's start-up imports, on a cold runner).
CHECK_SECONDS = 600


class ReleaseRefused(RuntimeError):
    """The commit did not make a good release; the output folder was left empty."""


def git(repo, *args):
    done = processes.run(["git", "-C", repo] + list(args), capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise ReleaseRefused("git %s: %s" % (" ".join(args), done.stderr.strip()))
    return done.stdout.strip()


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def version_of(repo, commit):
    """(the full commit, its version name, its committer date in UTC)."""
    full = git(repo, "rev-parse", "--verify", commit + "^{commit}")
    when = datetime.datetime.fromtimestamp(int(git(repo, "show", "-s", "--format=%ct", full)), datetime.timezone.utc)
    return full, "%s-%s" % (when.strftime("%Y%m%d-%H%M%S"), full[:SHORT]), when


def expected_files(code):
    """What the zip must hold, relative with forward slashes: every file of the staged code."""
    found = []
    for folder, _dirs, names in os.walk(code):
        for name in names:
            found.append(os.path.relpath(os.path.join(folder, name), code).replace(os.sep, "/"))
    return sorted(found)


def schema_numbers(tree, home):
    """(LATEST, BASELINE) of the commit's own schema module (D1), asked of its code, not of this checkout's."""
    ask = ("import sys; sys.path.insert(0, sys.argv[1]); from tagpup.store import schema; "
           "print(schema.LATEST, schema.BASELINE)")
    done = processes.run([sys.executable, "-B", "-c", ask, tree], capture_output=True, text=True, timeout=120,
                         env=environment(home), cwd=tree)
    if done.returncode:
        raise ReleaseRefused("the commit's schema could not be read: %s" % done.stderr.strip()[-2000:])
    latest, baseline = (int(n) for n in done.stdout.split())
    return latest, baseline


def write_zip(code, path, when):
    stamp = when.timetuple()[:6]
    with zipfile.ZipFile(path, "w") as archive:
        for name in expected_files(code):
            entry = zipfile.ZipInfo(name, date_time=stamp)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            with open(os.path.join(code, name), "rb") as handle:
                archive.writestr(entry, handle.read())


def unpacked_problems(unpacked, expected):
    """What is wrong with an unpacked zip's file list, or []."""
    held = expected_files(unpacked)
    allowed_tops = set(FOLDERS) | set(LAUNCHERS) | {VERSION_FILE, MANIFEST}
    problems = ["%s is missing" % name for name in LAUNCHERS + (VERSION_FILE, MANIFEST) if name not in held]
    problems += ["%s/ is missing" % folder for folder in FOLDERS
                 if not any(name.startswith(folder + "/") for name in held)]
    problems += ["%s is not code" % top for top in sorted(os.listdir(unpacked)) if top not in allowed_tops]
    if held != expected:
        problems += ["the zip holds %s, not what was staged" % ", ".join(sorted(set(held) ^ set(expected))[:10])]
    return problems


def check(zip_path, expected, work):
    """Unpack the zip and refuse it unless it holds exactly the code and its own tagpup_web.py --check passes in a
    home of its own."""
    unpacked = os.path.join(work, "check")
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(unpacked)
    problems = unpacked_problems(unpacked, expected)
    if problems:
        raise ReleaseRefused("the zip is not the code: " + "; ".join(problems))
    done = processes.run([sys.executable, "-B", os.path.join(unpacked, "tagpup_web.py"), "--check"],
                         capture_output=True, text=True, timeout=CHECK_SECONDS,
                         env=environment(os.path.join(work, "home")), cwd=unpacked)
    if done.returncode:
        raise ReleaseRefused("the zip's tagpup_web.py --check exited %d: %s"
                             % (done.returncode, (done.stderr or done.stdout).strip()[-2000:]))


def build(commit, out, repo=REPO_ROOT, say=print):
    """Build the release of `commit` in `repo` into the empty folder `out`; returns its manifest. Raises
    ReleaseRefused, leaving `out` empty, when the commit does not make a good release."""
    if os.path.isdir(out) and os.listdir(out):
        raise ReleaseRefused("%s is not empty" % out)
    full, version, when = version_of(repo, commit)
    work = tempfile.mkdtemp(prefix="tagpup-release-")
    try:
        tree, code = os.path.join(work, "tree"), os.path.join(work, "code")
        archive = os.path.join(work, "tree.tar")
        git(repo, "archive", "--format=tar", "-o", archive, full)
        with tarfile.open(archive) as handle:
            handle.extractall(tree, filter="data")
        try:
            copy_code(code, tree, launchers=True)
        except FileNotFoundError as missing:   # a launcher the commit does not hold
            raise ReleaseRefused("%s is missing from the commit" % os.path.basename(missing.filename)) from None
        installer = os.path.join(tree, os.path.normpath(INSTALLER))
        if not os.path.isfile(installer):
            raise ReleaseRefused("%s is missing from the commit" % os.path.basename(INSTALLER))
        latest, baseline = schema_numbers(tree, os.path.join(work, "home"))
        locks = os.path.join(code, LOCKS)
        manifest = {
            "format": FORMAT,
            "version": version,
            "commit": full,
            "schema": {"latest": latest, "baseline": baseline},
            "locks": {name: sha256(os.path.join(locks, name)) for name in sorted(os.listdir(locks))},
            "min_host": MIN_HOST,
        }
        text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        with open(os.path.join(code, MANIFEST), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        with open(os.path.join(code, VERSION_FILE), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("%s\nfrom commit %s\n" % (version, full))
        zip_name = ZIP % version
        staged = os.path.join(work, "assets")
        os.makedirs(staged)
        write_zip(code, os.path.join(staged, zip_name), when)
        check(os.path.join(staged, zip_name), expected_files(code), work)
        with open(os.path.join(staged, MANIFEST), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        shutil.copyfile(installer, os.path.join(staged, os.path.basename(INSTALLER)))
        sums = "".join("%s  %s\n" % (sha256(os.path.join(staged, name)), name)
                       for name in sorted((zip_name, MANIFEST, os.path.basename(INSTALLER))))
        with open(os.path.join(staged, SUMS), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(sums)
        os.makedirs(out, exist_ok=True)
        for name in sorted(os.listdir(staged)):
            shutil.move(os.path.join(staged, name), os.path.join(out, name))
        say("release %s of %s: %s" % (version, full, ", ".join(sorted(os.listdir(out)))))
        return manifest
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("commit", help="the commit to release (a hash or a name git knows)")
    parser.add_argument("out", help="an empty folder for the zip, release.json, the installer and SHA256SUMS")
    args = parser.parse_args(argv)
    try:
        build(args.commit, args.out)
    except ReleaseRefused as refused:
        print("Not released: %s" % refused, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
