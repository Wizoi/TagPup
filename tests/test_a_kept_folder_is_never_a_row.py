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
TagPup made in one: tests/test_doctor.py.) The inner root a dataset of its own (a mount point of the outer's), the two
libraries keeping deletes for different days: the outer library's daily job expires its own top's kept folder alone, by
its own days, and its delete of a photo under the inner mount asks "delete for good?", as a rename across the mount is
refused (EXDEV). A file beside the two libraries that is no library the owner can read (damaged, or empty: the
picker offers every .db) leaves where a delete is kept unknown: a Delete, single or of a selection, is refused with a
sentence naming it, nothing planned or moved, the daily job says it and removes nothing, a settle leaves its change for
the next one, and the storage view's row says it, the other rows standing. Before, each raised SQLite's error, the bulk
Delete after its plan, leaving its change planned.

Fails with the walk's skip taken out (images.NEVER_WALKED empty): the outer library's sync took the photo kept in
the inner root's bin for its row of it moved there, and listed four folders to review; the Folders tab listed them.
And on the kept arm's second cut: a mount point at the inner root was a top of the outer library too, so its daily job
removed the inner library's deletes by the outer's 7 days, not the inner's 365, and its delete under the mount was kept
in the inner library's kept folder (test_the_outer_library_counts_and_expires_only_its_own_tops_kept_folder).
"""
import errno
import io
import os
import sys
import unittest
import time
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup.core import library as core_library  # noqa: E402
from tagpup.core import mounts, paths  # noqa: E402
from tagpup.core.result import NotFound, Refused  # noqa: E402
from tagpup.files import field_values, images, names, recycle_bin, shares  # noqa: E402
from tagpup.services import file_changes, gather_import, gatherings, libraries, storage  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import thumbnails  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import sync as sync_service  # noqa: E402
from tagpup.store import file_journal  # noqa: E402
from tagpup.store import photos as store_photos  # noqa: E402

APPLIANCE = ("@eaDir", "#recycle", ".zfs")
LOCAL = "http://localhost:8090"
DAY = 24 * 3600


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

    @unittest.skipUnless(os.name == "nt", "NTFS opens a folder under other spellings")
    def test_on_windows_a_kept_folder_spelled_as_ntfs_also_opens_it_is_the_bin_all_the_same(self):
        # B2's security review: the bin was judged by its parts as spelled, and NTFS opens the kept folder with a
        # trailing dot or space and through its folder stream, so this PC's own browser was sent a deleted photo's
        # bytes and the Folders tab listed the bin. Fails on the old code: in_bin answered False for each spelling.
        day = os.listdir(self.kept[0])[0]
        kept_photo = os.path.join(self.kept[0], day, "2026 Harbour", "IMG_0001.jpg")
        self.assertTrue(os.path.isfile(kept_photo))
        client = self.app.test_client()
        for spelling in (paths.DELETED_FOLDER + ".", paths.DELETED_FOLDER + "::$INDEX_ALLOCATION"):
            folder = os.path.join(self.root, spelling)
            photo = os.path.join(folder, day, "2026 Harbour", "IMG_0001.jpg")
            self.assertTrue(os.path.isfile(photo), "NTFS opens the kept photo as %r" % spelling)
            self.assertTrue(paths.in_bin(photo), spelling)
            with self.assertRaises(NotFound) as refused:
                photo_actions.page_copy(photo)
            self.assertEqual(paths.IN_THE_BIN, str(refused.exception))
            reply = client.get("/outer/api/photo-file", query_string={"path": photo}, base_url=LOCAL)
            self.assertEqual(404, reply.status_code, spelling)
            self.assertNotIn(b"JFIF", reply.get_data())
            for route in ("/outer/api/library/folder-children", "/outer/api/folder/scan"):
                for asked in (folder, os.path.join(folder, day)):
                    reply = client.get(route, query_string={"path": asked}, base_url=LOCAL)
                    self.assertEqual(400, reply.status_code, (route, spelling, reply.get_data(as_text=True)))
                    self.assertIn("is in TagPup's bin", reply.get_data(as_text=True))
        # Trailing spaces and dots, which NTFS drops from the last part; its 8.3 name, by the form Windows gives one
        # (this PC's volumes may make none to open).
        for short in (paths.DELETED_FOLDER + " ", paths.DELETED_FOLDER + ". .", paths.DELETED_FOLDER + ":x",
                      "TAGPUP~1", "tagpup~12", "TA3F0B~1"):
            self.assertTrue(paths.in_bin(os.path.join(self.root, short, day, "IMG_0001.jpg")), short)
        for other in ("TAIWAN~1", "TAGPUP", "TA3F0B", "Harbour.", ".tagpup-deleted-not", "2026 Harbour~1"):
            self.assertFalse(paths.in_bin(os.path.join(self.root, other, "IMG_0001.jpg")), other)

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

    def inner_a_dataset_of_its_own(self):
        """This process's mount table naming the inner root a mount point (a child dataset), as Linux writes it
        (test_a_deleted_photo_is_kept_for_its_days.py's `mounted`), and a rename across it refused as the system refuses
        one (EXDEV): a move from one side of the mount to the other."""
        table = os.path.join(self.home.root, "mountinfo")
        spelled = os.path.realpath(self.nested).replace(os.sep, "/").replace(" ", chr(92) + "040")
        with open(table, "w", encoding="utf-8") as out:
            out.write("22 1 8:1 / / rw,relatime shared:1 - ext4 /dev/sda1 rw\n")
            out.write("40 22 0:40 / %s rw,relatime shared:2 - zfs tank/inner rw\n" % spelled)
        moved = names.move

        def across_the_mount(source, target):
            if paths.is_under(source, self.nested) != paths.is_under(target, self.nested):
                raise names.MoveRefused(errno.EXDEV, "the rename would cross a filesystem", source)
            return moved(source, target)
        for patcher in (mock.patch.object(mounts, "MOUNT_TABLE", table),
                        mock.patch.object(names, "move", across_the_mount)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_the_outer_library_counts_and_expires_only_its_own_tops_kept_folder(self):
        for vl, days in ((self.outer, "7"), (self.inner, "365")):
            result = library_settings.change(vl.library, {"deleted.keep_days": days})
            self.assertTrue(result.ok, result.message())
        self.inner_a_dataset_of_its_own()
        inners_day = os.path.join(self.kept[1], os.listdir(self.kept[1])[0])
        # The outer library's delete of its photo under the inner mount: kept at its own top, a rename the mount
        # refuses, so asked; never kept in the inner library's kept folder, to go by the inner's days.
        under_the_mount = os.path.join(self.nested, "2026 Harbour", "IMG_0003.jpg")
        asked = photo_actions.delete(self.outer.library, under_the_mount, field_values.opened())
        self.assertFalse(asked.ok)
        self.assertIn(recycle_bin.NOT_MOVED_WHY.split(":")[0], asked.message())
        self.assertEqual(["IMG_0003.jpg"], asked.details["not_kept"])
        self.assertTrue(os.path.isfile(under_the_mount), "nothing touched")
        confirmed = photo_actions.delete(self.outer.library, under_the_mount, field_values.opened(), for_good=True)
        self.assertTrue(confirmed.ok, confirmed.message())
        self.assertFalse(os.path.exists(under_the_mount))
        self.assertEqual(["IMG_0004.jpg"], [name for _folder, _dirs, files in os.walk(self.kept[1]) for name in files],
                         "the inner library's kept folder holds its own delete alone")
        # A month on, the outer library's daily run removes its own delete by its 7 days; the inner's stays for 365.
        month = time.time() + 30 * DAY
        self.assertEqual(1, recycle_bin.expire(photo_actions.keeping_of(self.outer.library), now=month).files)
        self.assertEqual([], os.listdir(self.kept[0]))
        self.assertTrue(os.path.isdir(inners_day), "never expired by the outer library's days")
        self.assertEqual(0, recycle_bin.expire(photo_actions.keeping_of(self.inner.library), now=month).files)
        self.assertEqual(1, recycle_bin.expire(photo_actions.keeping_of(self.inner.library), now=month + 365 * DAY).files)
        # What each library counts against its cap and the storage view: its own top's kept folder alone.
        for vl, kept in ((self.outer, self.kept[0]), (self.inner, self.kept[1])):
            keeping = photo_actions.keeping_of(vl.library)
            found, away = recycle_bin.deleted_folders(keeping.roots, keeping.others)
            self.assertEqual(([paths.key(kept)], []), ([paths.key(each.folder) for each in found], away))

    def test_a_library_file_beside_them_that_cannot_be_read_refuses_each_delete_with_its_name_and_plans_nothing(self):
        photo = os.path.join(self.root, "2026 Harbour", "IMG_0002.jpg")
        photo_id = self.held[self.outer.path][1]
        client = self.app.test_client()
        data = self.outer.library.folder
        for name, content in (("damaged.db", b"not a library " * 64), ("empty.db", b"")):
            with self.subTest(name):
                # Asked before the file was there: the question the page holds when the owner presses OK.
                asked = client.post("/outer/api/library/selection/delete-check", json={"selection": {"ids": [photo_id]}},
                                    base_url=LOCAL)
                self.assertEqual(200, asked.status_code, asked.get_json())
                stray = os.path.join(data, name)
                with open(stray, "wb") as out:
                    out.write(content)
                said = "could not read the library file %s in the data folder" % name
                single = photo_actions.delete(self.outer.library, photo, field_values.opened())
                self.assertFalse(single.ok)
                self.assertIn(said, single.message())
                again = client.post("/outer/api/library/selection/delete-check", json={"selection": {"ids": [photo_id]}},
                                    base_url=LOCAL)
                self.assertEqual(400, again.status_code, again.get_json())
                self.assertIn(said, again.get_json()["error"], "the question itself names the file")
                bulk = client.post("/outer/api/library/bulk-edit", base_url=LOCAL, json={
                    "op": "delete", "selection": {"ids": [photo_id]}, "params": {"token": asked.get_json()["token"]}})
                self.assertEqual(400, bulk.status_code, bulk.get_json())
                self.assertIn(said, bulk.get_data(as_text=True))
                self.assertTrue(os.path.isfile(photo), "nothing moved")
                self.assertEqual([], file_journal.unfinished(self.outer.path), "nothing planned")
                daily = photo_actions.expire_deleted(self.inner.library)
                self.assertFalse(daily.ok)
                self.assertIn(said, daily.message())
                home = storage.Home(data, tuple(core_library.libraries_in(data, False)), os.path.join(data, "logs"))
                with mock.patch.object(storage, "AGAIN_SECONDS", 0):   # each file's own walk, not the last answer
                    rows = {row["key"]: row for row in storage.look(home, again=True)["folders"]}
                self.assertIn(said, rows["deleted"]["error"])
                self.assertIn("backups", rows, "the other rows stand")
                # A Delete a stop left: its settle leaves it as it is while the file cannot be read, then settles it.
                with file_changes.exclusively():
                    change_id, _rows = photo_actions.plan_deletes(self.outer.library, [(photo_id, photo, False, None)])
                change = file_journal.unfinished(self.outer.path)[0]
                self.assertFalse(photo_actions.settle_delete(self.outer.library, change))
                self.assertEqual(["planned"], [row.state for row in file_journal.files_of(self.outer.path, change_id)])
                os.remove(stray)
                self.assertTrue(photo_actions.settle_delete(self.outer.library, change))
                self.assertEqual([], file_journal.unfinished(self.outer.path))
        done = photo_actions.delete(self.outer.library, photo, field_values.opened())
        self.assertTrue(done.ok, done.message())

    def test_a_root_at_or_under_a_kept_folder_is_refused(self):
        for root in (self.kept[0], os.path.join(self.kept[0], "2027-01-01")):
            result = library_settings.change(self.outer.library, {library_settings.ROOTS: root})
            self.assertFalse(result.ok)
            self.assertIn("cannot be one of the library's folders: it holds the photos TagPup deleted",
                          result.message())
        self.assertEqual([self.root], library_settings.read(self.outer.library).roots)


if __name__ == "__main__":
    unittest.main()
