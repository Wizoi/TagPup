"""The owner makes a folder for the library (Files, F20; docs/plans/event-gathering.md, Create folder): one level, beside
the folders it holds, made once however many times it is asked, never where the library holds nothing, and a share
that does not answer is said, never taken as gone (tagpup.services.photos.make_folder over tagpup.files.shares
.make_folder). In a home of its own; fictional names.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.core.result import CONFLICT, SHARE_AWAY  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import libraries, photos  # noqa: E402
from tagpup.services import settings as settings_service  # noqa: E402


class AFolderMadeBesideTheEventFolders(unittest.TestCase):
    """The library `harbour` holding `Harbour Day` alone, added by itself as event folders are: its parent, Pictures,
    is not held."""

    def setUp(self):
        self.vl = ViewLibrary(self, "harbour")
        self.event = os.path.join(self.vl.pictures, "Harbour Day")
        os.makedirs(self.event)
        photo_rows.hold(self.vl.conn, self.event)
        self.vl.conn.commit()

    def make(self, parent, name):
        return photos.make_folder(self.vl.library, parent, name)

    def listed(self):
        return sorted(os.listdir(self.vl.pictures))

    def test_two_asks_make_one_folder_and_the_second_names_it(self):
        made = self.make(self.vl.pictures, "2026-11-22")
        self.assertEqual((1, None, paths.stored(os.path.join(self.vl.pictures, "2026-11-22"))),
                         (made.changed, made.refused, made.details["folder"]))
        again = self.make(self.vl.pictures, "2026-11-22")
        self.assertEqual((0, CONFLICT), (again.changed, again.refused_kind))
        self.assertEqual(photos.FOLDER_TAKEN % ("2026-11-22", paths.stored(self.vl.pictures)), again.refused)
        self.assertEqual(made.details["folder"], again.details["folder"], "the page may import into the one there")
        self.assertEqual(["2026-11-22", "Harbour Day"], self.listed())
        self.assertEqual(CONFLICT, self.make(self.vl.pictures, "harbour day").refused_kind, "Windows's names fold case")

    def test_a_name_windows_would_change_and_no_name_are_refused_and_nothing_is_made(self):
        self.assertEqual(photos.NOT_A_FOLDER_NAME % ("Nov 22: pier", "Nov 22_ pier"),
                         self.make(self.vl.pictures, "Nov 22: pier").refused)
        for device in ("CON", "COM¹", "LPT0", "CONIN$", "CONOUT$"):
            self.assertTrue(self.make(self.vl.pictures, device).refused, "a device's name: " + device)
        self.assertTrue(self.make(self.vl.pictures, "Pier.").refused, "a trailing dot")
        self.assertEqual(photos.NO_FOLDER_NAME, self.make(self.vl.pictures, "  ").refused)
        self.assertEqual(["Harbour Day"], self.listed())

    def test_a_parent_the_library_holds_nothing_under_is_refused(self):
        elsewhere = os.path.join(self.vl.home.root, "elsewhere")
        os.makedirs(elsewhere)
        self.assertEqual(photos.NOT_THE_LIBRARYS, self.make(elsewhere, "2026-11-22").refused)
        self.assertEqual([], os.listdir(elsewhere))
        self.assertEqual(photos.PARENT_IS_A_GALLERY % paths.stored(self.event),
                         self.make(self.event, "Afternoon").refused, "a gallery holds no new folder")
        made = self.make(self.vl.pictures, "Afternoon")
        self.assertEqual(1, made.changed, "a folder holding the library's folders may hold a new one")

    def test_a_parent_the_owner_ignored_is_refused_and_the_ignore_stays(self):
        scans = os.path.join(self.vl.pictures, "Scans")
        os.makedirs(scans)
        ignored = settings_service.ignore_folder(self.vl.library, scans)
        self.assertEqual((1, None), (ignored.changed, ignored.refused))
        os.makedirs(os.path.join(scans, "Old"))
        libraries.record_added(self.vl.library, [os.path.join(scans, "Old")])   # held under it, as photo_index has
        refused = self.make(scans, "2026-11-22")
        self.assertEqual((0, photos.PARENT_IGNORED % paths.stored(scans)), (refused.changed, refused.refused))
        self.assertEqual(["Old"], os.listdir(scans), "nothing made")
        self.assertEqual([paths.stored(scans)], settings_service.of(self.vl.library).ignored, "the ignore was kept")
        self.assertEqual(1, self.make(self.vl.pictures, "Dusk").changed)

    def test_a_parent_gone_and_a_share_that_does_not_answer_make_nothing_and_say_which(self):
        inner = os.path.join(self.vl.pictures, "Gone", "Inner")
        photo_rows.hold(self.vl.conn, inner)
        self.vl.conn.commit()
        gone = os.path.join(self.vl.pictures, "Gone")
        self.assertEqual(photos.PARENT_GONE % paths.stored(gone), self.make(gone, "2026-11-22").refused)
        with mock.patch.object(shares, "_look", return_value=("away", None)):
            away = self.make(self.vl.pictures, "2026-11-22")
        self.assertEqual(SHARE_AWAY, away.refused_kind, "the share named, to try again; not a folder gone")
        self.assertEqual(["Harbour Day"], self.listed())


if __name__ == "__main__":
    unittest.main()
