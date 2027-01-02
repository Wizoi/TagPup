"""The image's bake (deploy/container/Dockerfile's fetch stage, as root, on the tools folder's Python): one release
verified as an install verifies a download and baked into the tools folder, with what a container's host reads from the
image (tagpup.deploy.attestation.IMAGE) and the entry the image starts (docs/plans/linux-install.md, "The container").

- The release `--tag` of `--repo`, its zip, SHA256SUMS and attestation bundle downloaded into `--release`, is checked by
  `release.take` (its hash, its attestation by gh online against Sigstore's trust root, the repository's release
  workflow on main, its zip's members), in a scratch folder with an empty home, and its unpack becomes
  `<Tools>/drop/<tag>/code` beside the three files: the first start of an empty app volume installs it through the
  host's `_take_drop`, unchanged, and every later start holds the version to that root-owned zip (attestation.refusal).
- The Python environment of that release's cpu lock is built by the one builder (environments.environment) into
  `/opt/tagpup/envs/<its SHA-256>`, and IMAGE's environment is a link to it, holding the lock it was built from: the
  servers run on it, and a release with another lock needs a newer image. Its bytecode is compiled here, as the servers
  write none (PYTHONDONTWRITEBYTECODE).
- The host the entry runs is put where an installer puts it (host.put_bootstrap, into `<Tools>/host`).
- The trust root gh verifies a kept release against offline (`gh attestation trusted-root`), and the file naming the
  repository and signer workflow: the image's, never the compose file's, the home's or a variable's.
- The entry: `/opt/tagpup/entry`, the host's command with the repository a literal, taking one argument, the channel
  (the compose file's `command:`), so nothing outside the image gives the host a repository or a tools folder.
- The fill's entry: compose.FILL_ENTRY, the compose file's models step (docs/plans/model-files-read-only.md): the image's
  Python environment, isolated, running the baked release's tagpup.ml.models_folder (its code first on sys.path, as
  host.FILES_ASK puts a version's) on the models volume and the drop folder, taking no argument: never a version of the
  app volume, which TagPup's uid writes.

What it writes is made read-only by the Dockerfile's step after it. A check that fails ends the build: nothing is
pushed, nothing published.
"""
import argparse
import ast
import compileall
import json
import os
import posixpath
import shlex
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), HERE]

import compose  # noqa: E402
from tagpup import deploy  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.deploy import attestation, environments, host, install, release  # noqa: E402

ROOT = "/opt/tagpup"
TOOLS, ENVS, ENTRY = ROOT + "/tools", ROOT + "/envs", ROOT + "/entry"
#: The image's variant: Linux has the cpu lock alone (deploy.LINUX_VARIANTS); the sample machine.json says it.
VARIANT = "cpu"
#: What the fill's entry runs with `-I -c` (no PYTHON* variable, no user site, no current folder on sys.path): the
#: models step of the release code its first argument names, on the folder and the drop folder after it.
FILL_ASK = ("import sys; sys.path.insert(0, sys.argv[1]); from tagpup.ml import models_folder; "
            "sys.exit(models_folder.main(sys.argv[2:]))")


def _write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.chmod(path, mode)


def local_port(code):
    """The local door's port of the release at `code`: its tagpup_web.PORT, the ports' one owner, read from its source
    (tagpup_web imports the whole app, which the tools folder's Python has not). The container's loopback alone, with no
    sign-in: never a serve or Funnel target (serve.json and funnel.json name the remote and the public door)."""
    with open(os.path.join(code, "tagpup_web.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == ["PORT"]:
            return int(ast.literal_eval(node.value))
    raise SystemExit("the release's tagpup_web.py names no PORT")


def entry(python, repo, port):
    """The entry's text: the host's start on the tools folder's Python, the image's paths, the local door's `port` and
    the repository literal, the channel its one argument (argparse refuses one that is no channel)."""
    return ("#!/bin/sh\n# TagPup's host, as the image starts it (deploy/container/bake.py): its channel is the one "
            "argument.\nexec %s -E -s %s --installed %s --home %s --port %d --tools %s --repo %s --channel \"$1\"\n"
            % (shlex.quote(python), posixpath.join(TOOLS, host.HOST, host.START), compose.APP, compose.HOME,
               port, TOOLS, shlex.quote(repo)))


def fill_entry(python, code):
    """The fill's entry's text: `python` (the image's environment's) isolated, the baked release's code at `code`, the
    models volume's mount point and the drop folder's; an argument given to it is not read."""
    return ("#!/bin/sh\n# The models step, as the compose file runs it (deploy/container/bake.py): the models volume "
            "filled from the drop folder.\nexec %s -I -c %s %s %s %s\n"
            % (shlex.quote(python), shlex.quote(FILL_ASK), shlex.quote(code), host.MODELS, compose.DROP))


def bake(repo, tag, downloads):
    if not os.path.realpath(sys.executable).startswith(os.path.join(TOOLS, host.UV_PYTHON) + os.sep):
        raise SystemExit("the bake runs on the tools folder's Python, not %s" % sys.executable)
    scratch = tempfile.mkdtemp()
    home = os.path.join(scratch, "home")
    os.makedirs(home)
    with install.held(scratch, 0):
        folder, manifest, _judged = release.take(os.path.join(downloads, deploy.ZIP % tag),
                                                 os.path.join(downloads, release.SUMS), tag,
                                                 os.path.join(scratch, deploy.VERSIONS), home,
                                                 verify=release.attested_by(repo))
    drop = os.path.join(TOOLS, deploy.DROP, tag)
    os.makedirs(drop)
    for name in (deploy.ZIP % tag, release.SUMS, attestation.BUNDLE):
        shutil.copyfile(os.path.join(downloads, name), os.path.join(drop, name))
    os.remove(os.path.join(folder, attestation.MARK))
    code = os.path.join(drop, deploy.DROP_CODE)
    shutil.move(folder, code)
    shutil.rmtree(scratch)

    lock = deploy.lock_name(VARIANT)
    built = environments.environment(ENVS, os.path.join(code, deploy.LOCKS, lock),
                                     sha256=(manifest.get("locks") or {}).get(lock))
    env = os.path.dirname(os.path.dirname(attestation.IMAGE.python))
    os.symlink(os.path.relpath(built, os.path.dirname(env)), env)
    if os.path.realpath(attestation.IMAGE.lock) != os.path.realpath(os.path.join(built, environments.LOCK_COPY)):
        raise SystemExit("the image's lock is not the environment's: %s" % attestation.IMAGE.lock)

    host.put_bootstrap(code, TOOLS, tag)
    done = processes.run([deploy.program("gh"), "attestation", "trusted-root"], capture_output=True, text=True,
                         timeout=attestation.GH_SECONDS)
    if done.returncode or not done.stdout.strip():
        raise SystemExit("gh gave no trust root: %s" % (done.stderr or "").strip())
    _write(attestation.IMAGE.trust_root, done.stdout)
    _write(attestation.IMAGE.signer, json.dumps({"repo": repo, "signer": "%s/%s" % (repo, attestation.SIGNER_WORKFLOW)}))
    _write(ENTRY, entry(sys.executable, repo, local_port(code)), 0o755)
    _write(compose.FILL_ENTRY, fill_entry(attestation.IMAGE.python, code), 0o755)
    for each in (built, os.path.join(TOOLS, host.HOST), code):   # a file that is no Python 3 is left uncompiled
        compileall.compile_dir(each, quiet=2, workers=0)
    print("Baked TagPup %s of %s, its environment %s." % (tag, repo, os.path.basename(built)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--release", required=True, help="the folder the release's three assets were downloaded to")
    args = parser.parse_args(argv)
    try:
        bake(args.repo, args.tag, args.release)
    except (release.ReleaseRefused, environments.EnvironmentRefused, install.Busy, deploy.MachineError) as e:
        raise SystemExit("The release was not baked: %s" % e) from None
    return 0


if __name__ == "__main__":
    sys.exit(main())
