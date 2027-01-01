"""Lock the package lists into locks/, so what GitHub tests is what a server installs.

requirements.txt is the runtime list (what tagpup/ imports), requirements-test.txt the test list (the runtime list and
what only tests/, tools/ and scripts/ import). uv locks them, every file with its hashes, for Python 3.11.9 (the Python
tests.yml sets up) on Windows x64 or Linux x86_64, whatever machine runs this:

    locks/cpu.txt         the runtime list, torch from PyTorch's CPU index: what GitHub's runs install
    locks/cu121.txt       the runtime list, torch from PyTorch's CUDA 12.1 index: what a server installs (always the
                          CUDA build, plan server-install-and-updates, Q4)
    locks/test.txt        the test list over locks/cpu.txt's pins: GitHub's runs install it after locks/cpu.txt
    locks/linux-cpu.txt   the runtime list for Linux, at locks/cpu.txt's versions
    locks/linux-test.txt  the test list for Linux, over locks/linux-cpu.txt's pins and at locks/test.txt's versions

A Linux lock holds no package that only Windows needs (pywin32, colorama): uv leaves out what the platform's markers
exclude. There is no Linux CUDA lock: no server installs one.

Every lock is of wheels alone (--no-build): a server builds an environment with `uv pip sync --no-build`, so a package
with no wheel for the lock's platform and Python 3.11.9 fails here, at the lock, never at a server's install.

A lock keeps the versions it holds: uv prefers the pins of the file it rewrites, so a run after a name is added locks
only that name. To take a newer version of a package, pass `--upgrade-package NAME` (each lock takes it); anything else
after the command goes to every `uv pip compile` too. Then run tests/test_github_tests_what_a_server_installs.py.

    .venv/Scripts/python.exe tools/lock_packages.py [--upgrade-package NAME ...]

uv is the one on PATH, or the one the UV variable names. The machine's .venv is not touched.
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tagpup.core import processes  # noqa: E402

PLATFORM = ("--python-platform", "x86_64-pc-windows-msvc", "--python-version", "3.11.9")
LINUX = ("--python-platform", "x86_64-unknown-linux-gnu", "--python-version", "3.11.9")
#: torch and torchvision are on PyTorch's index, everything else on PyPI; a pinned version is taken from whichever
#: holds it (PyTorch's index also carries older copies of some PyPI packages, which `first-index` would stop at).
#: An install from a lock passes the same strategy (tests.yml).
INDEX_STRATEGY = ("--index-strategy", "unsafe-best-match")
CPU_INDEX = "https://download.pytorch.org/whl/cpu"
CUDA_INDEX = "https://download.pytorch.org/whl/cu121"
#: lock -> (the list it locks, PyTorch's index, the locks whose pins it keeps, the platform). In this order: a lock
#: comes after those whose pins it keeps.
LOCKS = {
    "locks/cpu.txt": ("requirements.txt", CPU_INDEX, (), PLATFORM),
    "locks/cu121.txt": ("requirements.txt", CUDA_INDEX, (), PLATFORM),
    "locks/test.txt": ("requirements-test.txt", CPU_INDEX, ("locks/cpu.txt",), PLATFORM),
    "locks/linux-cpu.txt": ("requirements.txt", CPU_INDEX, ("locks/cpu.txt",), LINUX),
    "locks/linux-test.txt": ("requirements-test.txt", CPU_INDEX, ("locks/linux-cpu.txt", "locks/test.txt"), LINUX),
}


def compile_command(uv, lock, extra=()):
    """The `uv pip compile` that writes `lock`, from the repository's root."""
    source, index, keeps, platform = LOCKS[lock]
    command = [uv, "pip", "compile", source, "-o", lock, "--generate-hashes", "--emit-index-url", "--no-build",
               "--extra-index-url", index, *INDEX_STRATEGY, *platform,
               "--custom-compile-command", ".venv/Scripts/python.exe tools/lock_packages.py"]
    for kept in keeps:
        command += ["-c", kept]
    return command + list(extra)


def main(argv):
    uv = os.environ.get("UV") or shutil.which("uv")
    if not uv:
        print("uv is not on PATH: install it (https://docs.astral.sh/uv/) or name it in UV")
        return 2
    os.makedirs(os.path.join(ROOT, "locks"), exist_ok=True)
    for lock in LOCKS:
        print("locking", lock)
        if processes.run(compile_command(uv, lock, argv), cwd=ROOT).returncode:
            print("uv could not lock", lock, "- the locks before it are written, this one and those after are not")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
