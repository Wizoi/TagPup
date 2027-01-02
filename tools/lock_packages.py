"""Lock the package lists into locks/, so what GitHub tests is what a server installs.

requirements.txt is the runtime list (what tagpup/ imports), requirements-test.txt the test list (the runtime list and
what only tests/, tools/ and scripts/ import). uv locks them, every file with its hashes, for Python 3.11.9 (the Python
tests.yml sets up) on Windows x64 or Linux x86_64, whatever machine runs this:

    locks/cpu.txt         the runtime list, torch from PyTorch's CPU index: what GitHub's runs install
    locks/cu121.txt       the runtime list, torch from PyTorch's CUDA 12.1 index: what a server installs (always the
                          CUDA build, plan server-install-and-updates, Q4)
    locks/test.txt        the test list over locks/cpu.txt's pins: GitHub's runs install it after locks/cpu.txt
    locks/linux-cpu.txt   the runtime list for Linux, at locks/cpu.txt's versions but APART_ON_LINUX's
    locks/linux-test.txt  the test list for Linux, over locks/linux-cpu.txt's pins and at locks/test.txt's versions but
                          APART_ON_LINUX's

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
import re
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
#: What a Linux lock does not keep of the Windows locks' pins, each held to its version here instead ("": the one torch
#: asks for). torch past 2.5.1, the last release with CVE-2025-32434 (a weights_only=True load runs code; fixed in
#: 2.6.0), which Windows cannot leave: PyTorch's CUDA 12.1 index ends at 2.5.1. torchvision is torch's pair, sympy what
#: torch drags (2.15.0 asks for a newer one than 2.5.1's pin).
#: A torch named here is proven first against 2.5.1's, CPU, on one fixed picture: the photo model's photo and text
#: vectors and the face models' boxes, landmarks and vectors (2.15.0, 2027-01-01: each cosine 1 - 1e-11 or nearer, the
#: boxes and landmarks equal, the token ids equal). A torch that changes the vectors changes every photo's. 2.16.0 fails
#: it: it has no torch.jit.load, which loads the face detector (tagpup.ml.scrfd_adaface).
APART_ON_LINUX = {"torch": "==2.15.0", "torchvision": "==0.29.2", "sympy": ""}
#: A pinned line of a lock uv wrote: its name and version.
PINNED = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._\-]*)==(\S+)")


def compile_command(uv, lock, extra=()):
    """The `uv pip compile` that writes `lock`, from the repository's root. A kept lock of another platform's pins come
    on its standard input (constraints_in)."""
    source, index, keeps, platform = LOCKS[lock]
    command = [uv, "pip", "compile", source, "-o", lock, "--generate-hashes", "--emit-index-url", "--no-build",
               "--extra-index-url", index, *INDEX_STRATEGY, *platform,
               "--custom-compile-command", ".venv/Scripts/python.exe tools/lock_packages.py"]
    for kept in keeps:
        if LOCKS[kept][3] == platform:
            command += ["-c", kept]
    if constraints_in(lock) is not None:
        command += ["-c", "-"]
    return command + list(extra)


def constraints_in(lock):
    """The constraints `lock` takes on uv's standard input, or None: a Linux lock keeps each pin of a Windows lock it
    keeps but APART_ON_LINUX's, and those held to APART_ON_LINUX's versions. Through the input, not a file: uv names a
    constraints file in the lock it writes, and one this made would name a folder of the machine that ran it."""
    _, _, keeps, platform = LOCKS[lock]
    other = [kept for kept in keeps if LOCKS[kept][3] != platform]
    if not other:
        return None
    lines = []
    for kept in other:
        with open(os.path.join(ROOT, kept), encoding="utf-8") as handle:
            pins = [PINNED.match(line) for line in handle]
        lines += ["%s==%s" % pin.groups() for pin in pins if pin and pin.group(1) not in APART_ON_LINUX]
    return "\n".join(lines + [name + version for name, version in APART_ON_LINUX.items() if version]) + "\n"


def main(argv):
    uv = os.environ.get("UV") or shutil.which("uv")
    if not uv:
        print("uv is not on PATH: install it (https://docs.astral.sh/uv/) or name it in UV")
        return 2
    os.makedirs(os.path.join(ROOT, "locks"), exist_ok=True)
    for lock in LOCKS:
        print("locking", lock)
        if processes.run(compile_command(uv, lock, argv), cwd=ROOT, input=constraints_in(lock), text=True).returncode:
            print("uv could not lock", lock, "- the locks before it are written, this one and those after are not")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
