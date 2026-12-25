"""The tests package.

No test loads real model weights (tagpup.ml.refuse_in_tests). The flag is set here for a
run that imports the package (tools/run_tests.py, `-m unittest tests.<file>`, and the documented
`-m unittest discover -s tests -t .`, which imports each file as `tests.<file>`), and inherited by a
server such a run starts. A discover without `-t .` never imports this package: the loaders then
know the run by its main program, and the tests that start a server pass the flag themselves.

Every test process does its BLAS on one thread, set here before anything loads numpy or faiss, and inherited by every
process a test starts. OpenBLAS reserves a buffer for each of the machine's threads as it loads, twice over (numpy's copy
and faiss's): on a 16-thread machine a test file that imported the search code held 2.4 GB of commit before its first
test, `import numpy` alone 497 MB; on one thread 52 MB and 15 MB (2026-12-09). Eleven runs at once held 76 GB and Windows
ran out of commit. OMP_NUM_THREADS is faiss's OpenMP. The product sets its own OPENBLAS_NUM_THREADS first in each entry
point (tagpup.core.math_threads, also by setdefault), so a server or a CLI a test starts keeps this one. Set here for a
process that imported this package (tools/run_tests.py, `-m unittest tests.<file>`, the documented discover with
`-t .`, and what they start). setdefault: a run told otherwise keeps it.

A test run nobody gave a home (`-m unittest tests.<file>`, the documented discover) is given one here, before anything
reads one, whatever TAGPUP_HOME it inherited: the installed launchers set it to the owner's (#5842). A run that never
imports this package (a file run directly, a discover without `-t .`) is refused by tagpup.config.home, unless the test
makes a home itself. A run already given one imports neither tagpup nor own_home here.

A run that asks (TAGPUP_TEST_EXIFTOOL, set by tools/run_tests.py --replay-exiftool or --real-exiftool) is given
ExifTool's kept answers here too (tests/exiftool_replay.py): this process only, never a server it starts.
"""
import os

os.environ.setdefault("TAGPUP_NO_MODEL_WEIGHTS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
if not os.environ.get("TAGPUP_TEST_HOME"):   # tagpup.config.TEST_HOME
    from tagpup.core import main_program
    if not main_program.is_a_tool():   # a test run, whoever started it: unittest, a file, an editor's script
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import own_home   # the module every test file imports, not tests.own_home: one reaper, one list
        own_home.for_this_process()
if os.environ.get("TAGPUP_TEST_EXIFTOOL") in ("replay", "record"):
    from tests import exiftool_replay
    exiftool_replay.install()
