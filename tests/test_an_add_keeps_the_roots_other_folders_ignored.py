"""An Add under a root keeps the root's other folders ignored (scenario D7; owner, DECISIONS 2026-12-04, #3690). The
owner sets a root over folders of photos none of which is indexed: the root itself goes on the ignored list ("any folders
not added assume excluded", 2026-09-26). Manage folders adds one folder under it: the root comes off the list and each of
its other folders holding photos goes on in its place, so nothing is offered for review that was not offered before.

How it fails, each a test: the next Add takes its own folder off alone; two Adds made at once under one root build on
each other's list; an Add interrupted after the list is edited leaves its folder offered for review, which the next
Add settles; a share that does not answer the walk refuses the Add, nothing written; a folder under no ignored entry
walks nothing and changes nothing; photos in the root itself cannot be ignored without the added folder and are left to
review, the note saying so -- and there Ignore of the root is refused, nothing written, and not offered, while Ignore of
a folder beside the added one still works. No writer of the list may hide an added folder: History's undo of the
Add's change, the Settings dialog's edit of the list, and an Ignore whose folder an Add records under it between its
read and its write are each refused, nothing written; and an Add whose folder an Ignore puts under the list between
the Add's edit of the list and its record is refused, nothing recorded. A home of the test's own; fictional folder
names.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import photo_rows  # noqa: E402
import roots_library as rl  # noqa: E402

from tagpup import runtime  # noqa: E402
from tagpup.core import paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import images, shares  # noqa: E402
from tagpup.services import activity  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import settings  # noqa: E402
from tagpup.services import sync  # noqa: E402
from tagpup.store import added_folders, db  # noqa: E402
from tagpup.store import photos as store_photos  # noqa: E402


def queued(folders):
    return Result(details={"queued": folders})


class AnAddUnderARoot(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.db_path = self.home.library("harbour.db")
        library_actions.create(self.db_path)
        self.library = Library(self.db_path)
        self.photos = os.path.join(self.home.root, "Harbour Photos")
        self.regatta = os.path.join(self.photos, "2025 Regatta")
        self.coast = os.path.join(self.photos, "2025 Coast")
        self.sailing = os.path.join(self.photos, "2024 Sailing")
        rl.make_jpeg(os.path.join(self.regatta, "IMG_0001.jpg"))
        rl.make_jpeg(os.path.join(self.coast, "IMG_0002.jpg"))
        rl.make_jpeg(os.path.join(self.sailing, "Day 1", "IMG_0003.jpg"))
        settings.of(self.library)
        set_root = settings.change(self.library, {settings.ROOTS: self.photos})
        self.assertTrue(set_root.ok, set_root.message())
        self.assertEqual([self.photos], self.ignored(), "a new root holding no indexed photo is ignored whole")

    def ignored(self):
        return sorted(settings.of(self.library).ignored, key=paths.key)

    def added(self):
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            return sorted((folder for folder, _subfolders in added_folders.every(conn)), key=paths.key)
        finally:
            conn.close()

    def to_review(self):
        found = settings.of(self.library)
        return [entry["path"] for entry in sync.review(self.library, found.roots, found.ignored)["folders"]]

    def add(self, *folders):
        return library_actions.add(self.library, list(folders), queued)

    # ---- the owner's flow --------------------------------------------------------------------------------------------

    def test_the_first_add_under_a_root_keeps_its_other_folders_ignored(self):
        result = self.add(self.regatta)
        self.assertIsNone(result.refused, result.refused)
        self.assertEqual([self.photos], result.details["unignored"])
        self.assertEqual([self.sailing, self.coast], sorted(result.details["ignored_instead"], key=paths.key))
        self.assertEqual([self.sailing, self.coast], self.ignored())
        self.assertEqual([self.regatta], self.added())
        self.assertEqual([], self.to_review(), "nothing is offered for review that was not offered before the Add")
        self.assertIn("Ignored in its place, the other folders holding photos: ", result.details["note"])
        self.assertIn(self.coast, result.details["note"])

    def test_the_next_add_takes_its_own_folder_off_alone(self):
        self.add(self.regatta)
        result = self.add(self.coast)
        self.assertIsNone(result.refused, result.refused)
        self.assertEqual(([self.coast], []), (result.details["unignored"], result.details["ignored_instead"]))
        self.assertEqual([self.sailing], self.ignored())
        self.assertEqual([self.coast, self.regatta], self.added())

    # ---- how it fails ------------------------------------------------------------------------------------------------

    def test_two_adds_made_at_once_under_one_root_build_on_each_others_list(self):
        # Both walk before either edits: the second's edit reads the list the first left, and takes its folder off it.
        first = settings.Unignoring(self.library, [self.regatta])
        second = settings.Unignoring(self.library, [self.coast])
        self.assertTrue(first.apply().ok)
        changed = second.apply()
        self.assertTrue(changed.ok, changed.message())
        self.assertEqual(([self.coast], []), (second.taken, second.put))
        self.assertEqual([self.sailing], self.ignored())

    def test_an_entry_put_on_above_the_folder_after_the_walk_refuses_the_edit_and_a_retry_builds_on_it(self):
        # The Add of Sailing/Day 1 walks the root; the Add of Regatta then takes the root off and puts 2024 Sailing on.
        day = os.path.join(self.sailing, "Day 1")
        late = settings.Unignoring(self.library, [day])
        self.assertIsNone(self.add(self.regatta).refused)
        refused = late.apply()
        self.assertIn("%s was put on the ignored list meanwhile: add the folder again." % self.sailing,
                      refused.refused or "")
        self.assertEqual([self.sailing, self.coast], self.ignored(), "nothing written")
        again = self.add(day)
        self.assertIsNone(again.refused, again.refused)
        self.assertEqual(([self.sailing], []), (again.details["unignored"], again.details["ignored_instead"]))
        self.assertEqual([self.coast], self.ignored())
        self.assertEqual([day, self.regatta], self.added())

    def test_a_folder_found_under_an_entry_put_on_after_the_walk_is_not_put_on_again(self):
        # A library holding rows under its ignored root, as one ignored before the rule (settings.ignores_refusal)
        # refused it: photo_index holds 19 photos in 4 folders under its ignored folders (counted 2026-12-04). 2025
        # Coast holds an indexed photo, so the walk finds its Day 2 (the topmost holding none); an Ignore of 2025 Coast
        # is saved before the Add's edit (nothing under it held while the root is ignored).
        other = Library(self.home.library("legacy.db"))
        library_actions.create(other.path)
        settings.of(other)
        library_actions.record_added(other, [self.coast], subfolders=False)
        conn = db.connect(other.path)
        try:
            photo_rows.add_read(conn, os.path.join(self.coast, "IMG_0002.jpg"), {})
            conn.commit()
        finally:
            conn.close()
        with mock.patch.object(settings, "ignores_refusal", return_value=None):
            self.assertTrue(settings.change(other, {settings.IGNORED: self.photos}).ok)
        day = os.path.join(self.coast, "Day 2")
        rl.make_jpeg(os.path.join(day, "IMG_0005.jpg"))
        unignoring = settings.Unignoring(other, [self.regatta])
        ignored = settings.ignore_folder(other, self.coast)
        self.assertEqual((None, 1), (ignored.refused, ignored.changed))
        changed = unignoring.apply()
        self.assertTrue(changed.ok, changed.message())
        self.assertEqual(([self.photos], [self.sailing]), (unignoring.taken, unignoring.put),
                         "Day 2 put on beneath 2025 Coast, which ignores it already")
        self.assertEqual([self.sailing, self.coast], sorted(settings.of(other).ignored, key=paths.key))

    def test_an_add_interrupted_after_the_list_is_edited_is_settled_by_the_next_add(self):
        with mock.patch.object(library_actions, "_record_held", side_effect=RuntimeError("the process ended here")):
            with self.assertRaises(RuntimeError):
                self.add(self.regatta)
        self.assertEqual([self.sailing, self.coast], self.ignored())
        self.assertEqual([], self.added())
        # Its photos neither added nor ignored: offered for review under the topmost folder holding no indexed photo.
        self.assertEqual([self.photos], self.to_review())
        result = self.add(self.regatta)
        self.assertEqual(([], 1), (result.details["unignored"], result.changed))
        self.assertEqual([], self.to_review())

    def test_a_share_that_does_not_answer_the_walk_refuses_the_add(self):
        listed = images.stamps_under

        def coast_unlisted(folder, unlisted=None, listed_to=None, passed_over=()):
            found = listed(folder, unlisted, listed_to, passed_over)
            unlisted.append(self.coast)
            return {key: stamp for key, stamp in found.items() if not paths.is_under(stamp[0], self.coast)}
        # Its share taken as away (shares.away_since): one that answers and will not list is the next test's.
        with mock.patch.object(sync.images, "stamps_under", side_effect=coast_unlisted), \
                mock.patch.object(settings.shares, "away_since", return_value="2026-12-04 08:33:15"):
            result = self.add(self.regatta)
        self.assertIn("Not added: %s is on the ignored list and could not be taken off it: " % self.photos,
                      result.refused or "")
        self.assertIn("did not answer", result.refused)
        self.assertEqual([], result.details["unignored"], "a refused Add claims nothing taken off")
        self.assertEqual(([self.photos], []), (self.ignored(), self.added()), "nothing written")

    def test_the_add_walks_the_ignored_entry_alone_and_finds_what_the_whole_walk_finds_there(self):
        # The library holds a folder outside the root (on photo_index, 2,574 top folders the whole walk listed).
        elsewhere = os.path.join(self.home.root, "Other Photos")
        rl.make_jpeg(os.path.join(elsewhere, "IMG_0004.jpg"))
        library_actions.record_added(self.library, [elsewhere])
        whole = sync.review(self.library, [self.photos], [], adding=[self.regatta])["folders"]
        bounded = sync.review(self.library, [self.photos], [], adding=[self.regatta], within=self.photos)["folders"]
        self.assertEqual(whole, bounded)
        listed, read = [], []
        stamps_under, stamps = sync.images.stamps_under, store_photos.stamps

        def listing(folder, *args, **kwargs):
            listed.append(folder)
            return stamps_under(folder, *args, **kwargs)

        def rows(conn, folder=None, *args, **kwargs):
            read.append(folder)
            return stamps(conn, folder, *args, **kwargs)
        with mock.patch.object(sync.images, "stamps_under", side_effect=listing), \
                mock.patch.object(sync.store_photos, "stamps", side_effect=rows):
            result = self.add(self.regatta)
        self.assertIsNone(result.refused, result.refused)
        self.assertEqual(([self.photos], [self.photos]), (listed, read), "walked or read outside the ignored entry")
        self.assertEqual([self.sailing, self.coast], self.ignored())

    def test_a_folder_that_will_not_list_on_a_share_that_answers_is_left_to_review(self):
        # No access to 2025 Coast (or a System Volume Information): it refused every Add under the root, forever.
        listing = shares.listing

        def denied(folder, *args, **kwargs):
            if paths.same(folder, self.coast):
                raise PermissionError(13, "Access is denied")
            return listing(folder, *args, **kwargs)
        with mock.patch.object(shares, "listing", side_effect=denied):
            result = self.add(self.regatta)
        self.assertIsNone(result.refused, result.refused)
        self.assertEqual(([self.photos], [self.sailing]), (result.details["unignored"], result.details["ignored_instead"]))
        self.assertEqual([self.sailing], self.ignored(), "a folder not looked at put on the list")
        self.assertIn("Left to review (could not be listed): %s." % self.coast, result.details["note"])
        self.assertEqual([self.regatta], self.added())
        self.assertEqual([self.coast], self.to_review())

    def test_a_folder_under_no_ignored_entry_walks_nothing_and_changes_nothing(self):
        self.add(self.regatta)
        elsewhere = os.path.join(self.home.root, "Other Photos")
        rl.make_jpeg(os.path.join(elsewhere, "IMG_0004.jpg"))
        with mock.patch.object(sync, "review", side_effect=AssertionError("walked")):
            result = self.add(elsewhere)
        self.assertIsNone(result.refused, result.refused)
        self.assertEqual(([], [], 1), (result.details["unignored"], result.details["ignored_instead"], result.changed))
        self.assertNotIn("note", result.details)
        self.assertEqual([self.sailing, self.coast], self.ignored())

    def test_photos_in_the_root_itself_are_left_to_review(self):
        rl.make_jpeg(os.path.join(self.photos, "IMG_0009.jpg"))
        result = self.add(self.regatta)
        self.assertIsNone(result.refused, result.refused)
        self.assertEqual([self.sailing, self.coast], self.ignored(), "the root is not put back: it holds the added one")
        self.assertIn("Left to review, as ignoring it would ignore the added folder: %s." % self.photos,
                      result.details["note"])
        self.assertEqual([self.photos], self.to_review())

    def test_ignore_of_a_folder_above_an_added_one_is_refused_and_not_offered(self):
        rl.make_jpeg(os.path.join(self.photos, "IMG_0009.jpg"))
        self.add(self.regatta)
        harbour = os.path.join(self.photos, "2026 Harbour")
        rl.make_jpeg(os.path.join(harbour, "IMG_0010.jpg"))
        self.assertTrue(runtime.Runtime().sync(self.library, apply=True, index_new=False).ok)
        offered = {entry["path"]: entry["ignore_refused"] for entry in activity.sync_state(self.library)["review"]["folders"]}
        self.assertEqual([self.photos, harbour], sorted(offered, key=paths.key))
        self.assertIn(self.regatta, offered[self.photos] or "", "Folders to review offered Ignore of the root")
        self.assertIsNone(offered[harbour])
        refused = settings.ignore_folder(self.library, self.photos)
        self.assertIn("would hide %s" % self.regatta, refused.refused or "")
        self.assertIn("remove it from the library first", refused.refused)
        self.assertEqual([self.sailing, self.coast], self.ignored(), "nothing written")
        ignored = settings.ignore_folder(self.library, harbour)
        self.assertEqual((None, 1), (ignored.refused, ignored.changed))
        self.assertEqual([self.sailing, self.coast, harbour], self.ignored())

    # ---- no writer of the list hides an added folder -------------------------------------------------------------

    def last_change(self):
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            return conn.execute("SELECT MAX(id) FROM changes").fetchone()[0]
        finally:
            conn.close()

    def test_undoing_the_adds_change_in_history_is_refused(self):
        self.add(self.regatta)
        undone = journal_service.undo(self.library, self.last_change(), apply=True)
        self.assertIn("would hide %s" % self.regatta, undone.refused or "", "the root put back above the added folder")
        self.assertEqual([self.sailing, self.coast], self.ignored(), "nothing written")

    def test_the_settings_dialogs_edit_of_the_list_is_refused(self):
        self.add(self.regatta)
        text = chr(10).join([self.sailing, self.coast, self.photos])
        changed = settings.change(self.library, {settings.IGNORED: text})
        self.assertIn("would hide %s" % self.regatta, changed.refused or "")
        self.assertEqual([self.sailing, self.coast], self.ignored(), "nothing written")

    def test_an_ignore_is_refused_at_its_write_when_an_add_records_a_folder_under_it_meanwhile(self):
        self.add(self.regatta)
        harbour = os.path.join(self.photos, "2026 Harbour")
        day = os.path.join(harbour, "Day 1")
        rl.make_jpeg(os.path.join(day, "IMG_0010.jpg"))
        write = settings.journal.apply

        def add_lands_first(*args, **kwargs):
            library_actions.record_added(self.library, [day])
            return write(*args, **kwargs)
        with mock.patch.object(settings.journal, "apply", side_effect=add_lands_first):
            refused = settings.ignore_folder(self.library, harbour)
        self.assertIn("would hide %s" % day, refused.refused or "")
        self.assertEqual([self.sailing, self.coast], self.ignored(), "nothing written")

    def test_an_add_is_refused_at_its_record_when_an_ignore_above_its_folder_lands_meanwhile(self):
        # The other order: the Add takes the root off, then an Ignore of the root (nothing held under it yet) is saved
        # before the Add records Regatta -- recorded, it would be under an ignored folder and never the library's.
        edit = settings.Unignoring.apply

        def ignore_lands_after(unignoring):
            changed = edit(unignoring)
            ignored = settings.ignore_folder(self.library, self.photos)
            self.assertEqual((None, 1), (ignored.refused, ignored.changed), "nothing held under the root yet")
            return changed
        with mock.patch.object(settings.Unignoring, "apply", ignore_lands_after):
            result = self.add(self.regatta)
        self.assertIn("Not added: %s was put on the ignored list meanwhile" % self.regatta, result.refused or "")
        self.assertEqual([], self.added(), "nothing recorded")
        self.assertEqual([self.photos, self.sailing, self.coast], self.ignored())
        again = self.add(self.regatta)
        self.assertIsNone(again.refused, again.refused)
        self.assertEqual([self.regatta], self.added())
        self.assertEqual(([self.photos], []), (again.details["unignored"], again.details["ignored_instead"]),
                         "the folders already on the list are not put on again")
        self.assertEqual([self.sailing, self.coast], self.ignored())

    def test_what_an_add_and_a_new_root_put_on_the_list_hides_nothing(self):
        # By construction (each a topmost folder holding no indexed photo, one above a held folder left to review):
        # every entry they put on passes the change's own check, the loose photos of a folder above one included.
        rl.make_jpeg(os.path.join(self.photos, "IMG_0009.jpg"))
        rl.make_jpeg(os.path.join(self.sailing, "IMG_0011.jpg"))
        added = self.add(os.path.join(self.sailing, "Day 1"))
        self.assertIsNone(added.refused, added.refused)
        self.assertEqual([self.coast, self.regatta], self.ignored())
        self.assertIn("Left to review", added.details["note"])
        other = Library(self.home.library("other.db"))
        library_actions.create(other.path)
        settings.of(other)
        library_actions.record_added(other, [self.regatta])
        set_root = settings.change(other, {settings.ROOTS: self.photos})
        self.assertTrue(set_root.ok, set_root.message())
        self.assertEqual(sorted([self.sailing, self.coast], key=paths.key),
                         sorted(settings.of(other).ignored, key=paths.key), "the root, above Regatta, left to review")


if __name__ == "__main__":
    unittest.main()
