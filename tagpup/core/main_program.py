"""What this process's own main program is: a test run, or not.

Asked by tagpup.config.home, which refuses a test run with no home of its own, and by tagpup.ml.under_test.
"""
import os
import pathlib
import sys

#: The program this process was started as, spelled whole when this is imported: `python test_x.py` names it from the
#: current folder, which a test may change.
_STARTED = pathlib.PurePath(os.path.abspath(sys.argv[0]))


def is_a_tool():
    """Is this process's own main program a file in a tools/ folder: the programs that import the tests' helpers and are no
    test (tools/run_tests.py, tools/metadata_check.py)."""
    return bool(_STARTED.match("tools/*.py"))


def is_a_test_run():
    """Is this process's own main program a test run: unittest, or a file in a tests/ folder? True in the test's process
    alone: never in a server or a CLI a test starts, nor in a tool that runs the tests (tools/run_tests.py)."""
    spec = getattr(sys.modules.get("__main__"), "__spec__", None)
    if spec is not None and (spec.name or "").startswith("unittest"):
        return True
    return _STARTED.match("tests/*.py")   # ignoring case, as Windows does
