"""A test file makes a temporary folder and does not delete it (#5649). The runner (tools/run_tests.py) runs each file in a
home of its own and removes that home; what the file made through `tempfile` must go with it, not stay in the user's
%TEMP% (a folder holding a gather.db from 2026-12-18, a repo from 2026-12-21, five data folders: eleven left)."""
import contextlib
import inspect
import io
import ntpath
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import own_home  # noqa: E402
import run_tests  # noqa: E402
from tagpup.files import recycle_bin  # noqa: E402
from test_a_test_run_takes_its_turn_and_leaves_nothing import AFictionalCheckout  # noqa: E402

#: The temporary folder of GitHub's Windows runner, as its logs spell it (36 characters, three more than this PC's).
GITHUB_TEMP = ntpath.join("C:\\", "Users", "RUNNER~1", "AppData", "Local", "Temp")
#: The deepest photo a test deletes through this PC, under its home (test_delete_a_photo's share, its second copy's name).
DEEPEST_PHOTO = ("nas", "Pictures", "2019 Regatta", "IMG_0001 (2).jpg")

LEAVES_A_FOLDER = '''
import os
import tempfile
import unittest


class Leaves(unittest.TestCase):
    def test_it_makes_a_folder_and_a_file_and_never_deletes_them(self):
        folder = tempfile.mkdtemp()
        handle = open(os.path.join(folder, "gather.db"), "w")   # still open when its process ends
        handle.write("x")
        print("LEFT=" + folder)
        print("TEMP=" + tempfile.gettempdir())
'''


def said(output, key):
    return next(line.split("=", 1)[1].strip() for line in output.splitlines() if line.startswith(key + "="))


class ATestLeavesAFolderBehind(unittest.TestCase):
    def test_it_goes_with_the_files_home_and_nothing_stays_in_the_users_temp_folder(self):
        checkout = AFictionalCheckout(self, {"test_fictional_leaves_a_folder.py": LEAVES_A_FOLDER})
        checkout.patch_runner(self)
        users_temp = os.path.normcase(os.path.realpath(tempfile.gettempdir()))
        with contextlib.redirect_stdout(io.StringIO()):
            (_module, passed, _ran, _seconds, output), = run_tests.run(["test_fictional_leaves_a_folder"], 1)
        self.assertTrue(passed, output)
        left, its_temp = said(output, "LEFT"), said(output, "TEMP")
        self.assertNotEqual(users_temp, os.path.normcase(os.path.realpath(its_temp)), "the file made its folder in %TEMP%")
        self.assertFalse(os.path.exists(left), "the folder the file left is still there: " + left)
        self.assertFalse(os.path.exists(its_temp), "the file's temporary folder is still there")

    def test_on_githubs_temp_folder_the_deepest_copy_a_delete_makes_is_under_max_path(self):
        """A test home inside the file's temporary folder is named twice in a delete's copy (a share in the home, mirrored
        under its Downloads): the nesting #5649 added took the delete tests to 256 characters on GitHub (2026-12-23)."""
        checkout = AFictionalCheckout(self, {"test_fictional_leaves_a_folder.py": LEAVES_A_FOLDER})
        checkout.patch_runner(self)
        users_temp = os.path.realpath(tempfile.gettempdir())
        with contextlib.redirect_stdout(io.StringIO()):
            (_module, passed, _ran, _seconds, output), = run_tests.run(["test_fictional_leaves_a_folder"], 1)
        self.assertTrue(passed, output)
        nesting = os.path.relpath(os.path.realpath(said(output, "TEMP")), users_temp)
        home_name = inspect.signature(own_home.for_test).parameters["prefix"].default + "x" * 8   # mkdtemp's eight
        home = ntpath.join(GITHUB_TEMP, nesting, home_name)
        copy = recycle_bin.mirror_of(ntpath.join(home, *DEEPEST_PHOTO), root=ntpath.join(home, "Downloads", recycle_bin.MIRROR_FOLDER))
        self.assertIsNone(recycle_bin.too_long(copy), copy)


if __name__ == "__main__":
    unittest.main()
