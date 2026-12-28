"""What the code is, for anything that copies it: the measurement sandbox, the installer and a release
(scripts/build_release.py).

Each kept its own list of folders once, and the sandbox's lacked tagpup/ when the
foundation modules moved there: its server could not start. One list here, and
tests/test_sandbox_has_all_the_code.py makes the app from a copy made with it.
"""
import os
import shutil

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: The locks a version's packages are installed from (tools/lock_packages.py): a release carries its own.
LOCKS = "locks"

#: Folders the servers import from or serve, and the locks their packages come from.
FOLDERS = ("scripts", "tagpup", "web", LOCKS)

#: The programs people start, at the top of the repository.
LAUNCHERS = ("tagpup_web.py", "tagpup_cli.py")


def copy_code(destination, code_root=REPO_ROOT, launchers=False):
    """Copy the code into `destination`: the folders, and the launchers if asked."""
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for name in FOLDERS:
        source = os.path.join(code_root, name)
        if os.path.isdir(source):
            shutil.copytree(source, os.path.join(destination, name), ignore=ignore)
    if launchers:
        for name in LAUNCHERS:
            shutil.copy2(os.path.join(code_root, name), os.path.join(destination, name))
