"""What TagPup's bin keeps is never a photo of a library again (scenarios F23, D32; docs/plans/linux-install.md, "The
TagPup bin").

Two libraries hold one folder on a Linux server: the outer one its root, the inner one a folder inside it as its own
root (the 9 nested root pairs the live libraries hold). The owner deletes a photo in each; each is kept at the top of
its own library's root. A whole sync of either library afterwards finds nothing new, in the kept folders or in a NAS
appliance's own folders beside the photos (a Synology's @eaDir and #recycle, a ZFS dataset's .zfs), so no index adds a
row; the Folders tab lists none of them, the watcher takes a file appearing in one for no photo, and none of their
files' bytes is served. The outer library's kept folders are its own top's alone: the inner one's is never counted or
expired by it. A root at or under a kept folder is refused with a sentence, and so is a folder in one wherever a folder
is asked (an Add, an index, a scan, the Folders tab's children, a sync of it, a root set in the Roots dialog): the
first cut refused only a root saved in the settings, and an Add of a kept day folder indexed every deleted photo. The
second asked at each of those entries and missed a gathering's folder, whose import would have filed the guests' photos
in the bin, removed for good with the day folder: a folder in the bin is now never the library's in the one place every
row's folder is judged (store.folders.holds), so no entry makes a row there. (The doctor's count of a row an older
TagPup made in one: tests/test_doctor.py.)

Fails with the walk's skip taken out (images.NEVER_WALKED empty): the outer library's sync took the photo kept in
the inner root's bin for its row of it moved there, and listed four folders to review; the Folders tab listed them.
"""
import io
import os
import sys
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.core.result import NotFound, Refused  # noqa: E402
from tagpup.files import field_values, images, recycle_bin, shares  # noqa: E402
from tagpup.services import gather_import, gatherings, libraries  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import thumbnails  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import sync as sync_service  # noqa: E402
from tagpup.store import photos as store_photos  # noqa: E402

APPLIANCE = ("@eaDir", "#recycle", ".zfs")
LOCAL = "http://localhost:8090"


class TwoLibrariesOnOneFolder(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.outer = ViewLibrary(self, "outer", home=self.home)
        self.inner = ViewLibrary(self, "inner", home=self.home)
        self.root = self.outer.pictures
        self.nested = os.path.join(self.root, "Inner")
        for vl, root in ((self.outer, self.root), (self.inner, self.nested)):
            os.makedirs(root, exist_ok=True)
            result = library_settings.change(vl.library, {library_settings.ROOTS: root})
            self.assertTrue(result.ok, result.message())
        patcher = mock.patch.object(recycle_bin, "KEPT", True)
        patcher.start()
        self.addCleanup(patcher.stop)
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)
        self.held = {}
        for vl, folder, name in ((self.outer, self.root, "IMG_0001.jpg"), (self.outer, self.root, "IMG_0002.jpg"),
                                 (self.outer, self.nested, "IMG_0003.jpg"), (self.inner, self.nested, "IMG_0003.jpg"),
                                 (self.inner, self.nested, "IMG_0004.jpg"), (self.outer, self.nested, "IMG_0004.jpg")):
            at = os.path.join(folder, "2026 Harbour", name)
            if not os.path.exists(at):
                make_jpeg(at, size=(16, 16))
            self.held.setdefault(vl.path, []).append(vl.photo(None, None, taken="2024:02:01 10:00:00", at=at))
        for appliance in APPLIANCE:
            make_jpeg(os.path.join(self.root, "2026 Harbour", appliance, "IMG_0001.jpg"), size=(8, 8))
        self.outers = os.path.join(self.root, "2026 Harbour", "IMG_0001.jpg")
        self.inners = os.path.join(self.nested, "2026 Harbour", "IMG_0004.jpg")
        for vl, path in ((self.outer, self.outers), (self.inner, self.inners)):
            result = photo_actions.delete(vl.library, path, field_values.opened())
            self.assertTrue(result.ok, result.message())
        self.kept = [os.path.join(root, paths.DELETED_FOLDER) for root in (self.root, self.nested)]

    def found(self, vl, root):
        result = sync_service.sync(vl.library, apply=False, roots=[root])
        self.assertTrue(result.ok, result.message())
        counts = result.details["counts"]
        return {key: counts[key] for key in ("files", "new", "moved", "missing", "review_folders", "review_photos")}

    def test_a_whole_sync_of_either_library_after_the_deletes_finds_nothing_new_and_no_photo_moved_there(self):
        self.assertTrue(all(os.path.isdir(kept) for kept in self.kept), "each kept at its own root's top")
        # The outer library's files are IMG_0002 and the inner root's IMG_0003; its row of IMG_0004, which the inner
        # library deleted, is missing. Walked into, the kept photos were taken for its IMG_0004 moved, and four
        # folders to review.
        self.assertEqual({"files": 2, "new": 0, "moved": 0, "missing": 1, "review_folders": 0, "review_photos": 0},
                         self.found(self.outer, self.root))
        self.assertEqual({"files": 1, "new": 0, "moved": 0, "missing": 0, "review_folders": 0, "review_photos": 0},
                         self.found(self.inner, self.nested))

    def test_the_folders_tab_and_the_watcher_leave_them_out(self):
        self.assertEqual((["2026 Harbour", "Inner"], 0), (sorted(photo_actions.folder_contents(self.root)[0]),
                                                          photo_actions.folder_contents(self.root)[1]))
        self.assertEqual(([], 1), photo_actions.folder_contents(os.path.join(self.root, "2026 Harbour")))
        kept_photo = os.path.join(self.kept[0], "2027-01-01", "2026 Harbour", "IMG_0001.jpg")
        self.assertFalse(images.is_found(kept_photo))
        for appliance in APPLIANCE:
            self.assertFalse(images.is_found(os.path.join(self.root, appliance.upper(), "IMG_0001.jpg")))
        self.assertTrue(images.is_found(os.path.join(self.root, "2026 Harbour", "IMG_0002.jpg")))
        self.assertTrue(images.is_found(os.path.join(self.root, ".tagpup-deleted-not", "IMG_0002.jpg")))

    def test_no_bytes_of_a_kept_file_are_served(self):
        kept_photo = [os.path.join(folder, name) for folder, _dirs, names in os.walk(self.kept[0]) for name in names]
        self.assertEqual(1, len(kept_photo))
        with self.assertRaises(NotFound) as refused:
            photo_actions.page_copy(kept_photo[0])
        self.assertEqual(paths.IN_THE_BIN, str(refused.exception))
        clip = os.path.join(os.path.dirname(kept_photo[0]), "clip.mp4")
        with open(clip, "wb") as f:
            f.write(b"\0" * 64)
        with self.assertRaises(NotFound):
            photo_actions.video_at(clip)
        # By a row's id: a row an older TagPup made of the kept file (the doctor's check names it) is never drawn, nor
        # sent in an album's download.
        with mock.patch.object(paths, "in_bin", lambda path: False):   # an older TagPup knew no bin: it made the row
            photo_id = self.outer.photo(None, None, taken="2024:02:01 10:00:00", at=kept_photo[0])
        with self.assertRaises(NotFound) as refused:
            thumbnails.serve(self.outer.library, photo_id, lambda: None)
        self.assertEqual(paths.IN_THE_BIN, str(refused.exception))
        with zipfile.ZipFile(io.BytesIO(b"".join(photo_actions.originals_zip(kept_photo)))) as sent:
            self.assertEqual([photo_actions.NOT_INCLUDED], sent.namelist())
            self.assertIn(paths.IN_THE_BIN_NOTE, sent.read(photo_actions.NOT_INCLUDED).decode("utf-8"))


    def test_a_folder_in_a_kept_folder_is_refused_wherever_one_is_asked_and_makes_no_row(self):
        # Restore is by hand: the owner opens the kept day folder by its path to find a photo to put back.
        day = os.path.join(self.kept[0], os.listdir(self.kept[0])[0])
        folder = os.path.join(day, "2026 Harbour")
        rows = self.outer.rows("SELECT COUNT(*) FROM photos")
        said = shares.IN_THE_BIN_SENTENCE % paths.stored(day)
        self.assertEqual(said, photo_actions.folder_refusal(day).refused, "the one check of the folder routes")
        self.assertNotIn(paths.DELETED_FOLDER, photo_actions.subfolders(self.root), "never offered in the folder box")
        client = self.app.test_client()
        for asked in (lambda: client.post("/outer/api/folder/index-start", json={"folder_path": day}, base_url=LOCAL),
                      lambda: client.post("/outer/api/folder/add", json={"folder_path": day}, base_url=LOCAL),
                      lambda: client.get("/outer/api/folder/scan", query_string={"path": day}, base_url=LOCAL),
                      lambda: client.get("/outer/api/library/folder-children", query_string={"path": day},
                                         base_url=LOCAL)):
            reply = asked()
            self.assertEqual(400, reply.status_code, reply.get_data(as_text=True))
            self.assertIn("is in TagPup's bin", reply.get_data(as_text=True))
        synced = sync_service.sync(self.outer.library, folder=folder, apply=True, roots=[self.root])
        self.assertFalse(synced.ok)
        self.assertIn("is in TagPup's bin", synced.message())
        placed, _placed = roots_service.placeable("restored", day, None)
        self.assertIn("is in TagPup's bin", placed.message(), "never a root, set in the Roots dialog")
        self.assertEqual(rows, self.outer.rows("SELECT COUNT(*) FROM photos"), "no row made")

    def test_a_gathering_pointed_at_a_kept_folder_is_refused_and_no_row_is_made_in_one_by_any_way_in(self):
        # The owner's slip through a gathering (its page opened with a kept day folder, or Choose the folder), in a
        # library whose root was added with its subfolders: the guests' photos were imported into the bin, and went
        # for good with its day folder.
        self.assertEqual(1, libraries.record_added(self.outer.library, [self.root]))
        day = os.path.join(self.kept[0], os.listdir(self.kept[0])[0])
        folder = os.path.join(day, "2026 Harbour")
        self.assertTrue(libraries.holds(self.outer.library, os.path.join(self.root, "2027 Regatta")), "added, so held")
        for asked in (folder, day, self.kept[0]):
            self.assertFalse(libraries.holds(self.outer.library, asked), "a folder in the bin is never the library's")
            with self.assertRaises(Refused) as refused:
                gatherings._folder_row(self.outer.library, asked)
            self.assertEqual(gatherings.NOT_HELD, str(refused.exception))
            self.assertEqual(gather_import.NOT_HELD, gather_import._refusal(self.outer.library, asked, None).refused)
        # A gathering named with a new folder: none is planned in the bin, and none takes the bin's own name.
        self.assertEqual(photo_actions.NOT_THE_LIBRARYS,
                         photo_actions.folder_to_make(self.outer.library, day, "2027 Regatta").refused)
        year = os.path.join(self.root, "2027")
        os.makedirs(year)
        named = photo_actions.make_folder(self.outer.library, year, paths.DELETED_FOLDER.upper())
        self.assertIn("is in TagPup's bin", named.refused or "")
        self.assertEqual([], os.listdir(year), "none made: the next delete there would find a folder not TagPup's")
        # The one place every row's folder is judged: whatever asks next, no row is made in a kept folder.
        rows = self.outer.rows("SELECT COUNT(*) FROM photos")
        with self.assertRaises(store_photos.NotHeld):
            store_photos.ensure_row(self.outer.conn, os.path.join(folder, "IMG_0001.jpg"))
        self.outer.conn.rollback()
        self.assertEqual(rows, self.outer.rows("SELECT COUNT(*) FROM photos"))

    def test_the_outer_library_counts_and_expires_only_its_own_tops_kept_folder(self):
        found, away = recycle_bin.deleted_folders([self.root])
        self.assertEqual(([paths.key(self.kept[0])], []), ([paths.key(kept.folder) for kept in found], away))
        found, _away = recycle_bin.deleted_folders([self.nested])
        self.assertEqual([paths.key(self.kept[1])], [paths.key(kept.folder) for kept in found])

    def test_a_root_at_or_under_a_kept_folder_is_refused(self):
        for root in (self.kept[0], os.path.join(self.kept[0], "2027-01-01")):
            result = library_settings.change(self.outer.library, {library_settings.ROOTS: root})
            self.assertFalse(result.ok)
            self.assertIn("cannot be one of the library's folders: it holds the photos TagPup deleted",
                          result.message())
        self.assertEqual([self.root], library_settings.read(self.outer.library).roots)


if __name__ == "__main__":
    unittest.main()
