"""The admin opens Resources while a gathering's drop uploads and a snapshot writes, and presses Look again from two tabs
(Integration, I108; docs/plans/storage-view.md, SV2): GET /api/activity/storage gives a row for every folder TagPup fills on
its own -- its size, files, oldest item and its disk's free space -- the holding row naming the gathering each held file
waits for, a photo two relatives sent to two gatherings under each; a folder of thousands is cut at the bound, "at
least"; a folder that cannot be read says so, never 0; a file or folder gone mid-walk is passed over; the answer is kept,
Look again walks now, and two asking at once walk once. TagPup's bin (docs/plans/linux-install.md, "The TagPup bin"):
the kept folders of two libraries' roots on one disk are one row, none while there is none; a library whose roots
this machine does not place takes no row with it (the first cut answered 500 for every row). Through Flask's test client,
in a home of its own; nothing is written by looking.
"""
import io
import os
import sys
import threading
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import holding, shares  # noqa: E402
from tagpup.ml import photo_models  # noqa: E402
from tagpup.services import gather_import, storage  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import gather  # noqa: E402

LOCAL = "http://localhost:8090"
STORAGE = "/api/activity/storage"
AT = "2026-12-28T09:30:00Z"
ORDER = ["holding", "incoming", "backups", "audit", "logs", "resources", "cache", "links", "traces", "models"]


def jpeg(shade):
    out = io.BytesIO()
    Image.new("RGB", (32, 24), (shade, 90, 160)).save(out, "JPEG")
    return out.getvalue()


def put(path, size):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(b"x" * size)


class AHomeLookedAt(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        storage.forget()
        self.addCleanup(storage.forget)
        caches = mock.patch.dict(os.environ, {"TORCH_HOME": os.path.join(self.home.root, "torch"),
                                              "HF_HUB_CACHE": os.path.join(self.home.root, "hub")})
        caches.start()
        self.addCleanup(caches.stop)
        at_once = mock.patch.object(storage, "AGAIN_SECONDS", 0.0, create=True)   # a test presses faster than a person
        at_once.start()
        self.addCleanup(at_once.stop)
        self.data = self.home.data
        self.library = Library(self.home.library("library.db"))

    def asked(self, again=False):
        reply = self.client.get(STORAGE + ("?again=1" if again else ""), base_url=LOCAL)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def rows(self, answer):
        return {row["key"]: row for row in answer["folders"]}

    def gathering(self, library):
        return gather.write(gather.file_in(self.data), lambda conn: gather.add_gathering(
            conn, library, None, "2026-12-27T14:00:00Z", "2026-12-27T23:00:00Z", "America/Toronto", ("drop",), 1, AT))

    def sent(self, gathering_id, sender, data, name):
        path = gather.file_in(self.data)
        contributor = gather.write(path, lambda conn: gather.add_contributor(conn, gathering_id, sender, "drop", AT))
        taken = gather_import.take_in(path, gathering_id, contributor, "drop", io.BytesIO(data), name, at=AT)
        self.assertTrue(taken.ok, taken)
        return taken.details["candidate"]

    def test_every_folder_is_a_row_and_a_held_photo_is_under_each_gathering_that_wants_it(self):
        picnic, regatta, gone = self.gathering("library.db"), self.gathering("library.db"), self.gathering("moved.db")
        shared, own, done = jpeg(10), jpeg(120), jpeg(200)
        self.sent(picnic, "Marisol Venn", shared, "IMG_0412.jpg")
        self.sent(picnic, "Theo Brannock", shared, "IMG_0412.jpg")      # one file, two senders, one gathering
        self.sent(regatta, "Ida Marsh", shared, "DSC_1001.jpg")         # the same file, another gathering
        self.sent(picnic, "Ida Marsh", own, "IMG_0413.jpg")
        self.sent(gone, "Ida Marsh", own, "IMG_0413.jpg")
        imported = self.sent(regatta, "Theo Brannock", done, "IMG_0500.jpg")
        gather.write(gather.file_in(self.data), lambda conn: gather.set_status(conn, imported, gather.IMPORTED,
                                                                                by_import=True))
        put(os.path.join(self.data, "backups", "library", "daily", "library-20261228.db"), 3000)
        put(os.path.join(self.data, "backups", "library", "daily", "library-20261229.db.partial"), 500)
        put(os.path.join(self.data, "backups", "before-repair-20261201", "IMG_0001.jpg"), 700)
        put(os.path.join(self.data, "backups", "repair-20261201.json"), 40)
        for n in range(3):
            put(os.path.join(self.library.thumbs, "%02d" % n, "photo%d.jpg" % n), 100)
        put(self.library.face_trace_file, 64)
        for path in photo_models.model_files()[:3]:
            put(path, 1000)
        put(os.path.join(photo_models.face_weights_folder(), "another_programs_model.pth"), 99999)
        put(os.path.join(photo_models.model_files()[3], "blobs", "weights"), 5000)
        put(os.path.join(self.home.root, "hub", "models--someone--else", "blobs", "w"), 77777)

        with mock.patch.object(storage.shutil, "disk_usage", wraps=storage.shutil.disk_usage) as usage:
            answer = self.asked()
        volumes = [os.path.splitdrive(call.args[0])[0].lower() or call.args[0] for call in usage.call_args_list]
        self.assertEqual(sorted(set(volumes)), sorted(volumes), "each disk asked once a look, not once a row")
        rows = self.rows(answer)
        self.assertEqual(ORDER, [row["key"] for row in answer["folders"]], "no recycle row before its folder is made")
        held = rows["holding"]
        self.assertEqual((True, 3), (held["there"], held["files"]))
        by_id = {line["gathering"]: line for line in held["gatherings"]}
        self.assertEqual({picnic, regatta, gone}, set(by_id))
        self.assertEqual(("library", 2, len(shared) + len(own), 2), tuple(by_id[picnic][k] for k in
                                                                            ("library", "files", "bytes", "shared")))
        self.assertEqual(("library", 1, len(shared), 1), tuple(by_id[regatta][k] for k in
                                                               ("library", "files", "bytes", "shared")))
        self.assertIsNone(by_id[gone]["library"])
        self.assertIn("no longer", by_id[gone]["said"])
        self.assertEqual((1, len(done)), (held["unwanted"]["files"], held["unwanted"]["bytes"]))
        self.assertEqual(len(shared) + len(own) + len(done), held["bytes"], "the row's total is the walk's")

        backups = rows["backups"]
        self.assertEqual((4, 4240), (backups["files"], backups["bytes"]))
        self.assertEqual({"library": (2, 3500), "before-repair-20261201": (1, 700), "repair-20261201.json": (1, 40)},
                         {line["name"]: (line["files"], line["bytes"]) for line in backups["lines"]})
        self.assertEqual([("library", 3, 300)], [(line["name"], line["files"], line["bytes"])
                                                 for line in rows["cache"]["lines"]])
        self.assertEqual((1, 64), (rows["traces"]["files"], rows["traces"]["bytes"]))
        self.assertEqual((4, 8000), (rows["models"]["files"], rows["models"]["bytes"]), "TagPup's files only")
        self.assertEqual((False, 0, None), (rows["incoming"]["there"], rows["incoming"]["files"], rows["incoming"]["error"]))
        for row in answer["folders"]:
            self.assertGreater(row["total"], 0)
            self.assertFalse(row["cut"] or row["at_least"], row["key"])
        self.assertIsNotNone(rows["backups"]["oldest"])

        with mock.patch.dict(os.environ, {"OneDrive": self.home.root}):
            self.assertNotIn("recycle", self.rows(self.asked(again=True)), "under OneDrive with no copy ever made: no row")
        put(os.path.join(os.environ["TAGPUP_DOWNLOADS"], "TagPup deleted from shares", "server", "a.jpg"), 10)
        self.assertEqual(1, self.rows(self.asked(again=True))["recycle"]["files"], "shown once its folder is made")
        with mock.patch.dict(os.environ, {"OneDrive": self.home.root}):
            listed = self.listings(lambda: self.asked(again=True))
        recycle = self.rows(listed[0])["recycle"]
        self.assertIn("OneDrive", recycle["said"])
        self.assertEqual(0, recycle["files"])
        self.assertFalse([folder for folder in listed[1] if "deleted from shares" in folder], "never walked")

    def test_the_kept_folders_of_two_libraries_on_one_disk_are_one_row(self):
        self.assertNotIn("deleted", self.rows(self.asked()), "no row while nothing is kept")
        second = self.home.library("second.db")
        library_actions.create(second)
        kept = []
        for library, name in ((self.library, "Pictures"), (Library(second), "Family")):
            root = os.path.join(self.home.root, name)
            os.makedirs(root)
            changed = library_settings.change(library, {library_settings.ROOTS: root})
            self.assertTrue(changed.ok, changed.message())
            kept.append(os.path.join(root, paths.DELETED_FOLDER))
            put(os.path.join(kept[-1], "2027-01-01", "2026 Harbour", "IMG_0001.jpg"), 300)
        rows = [row for row in self.asked(again=True)["folders"] if row["key"] == "deleted"]
        self.assertEqual(1, len(rows), "one row for the disk both lie on")
        self.assertEqual((sorted(os.path.normpath(folder) for folder in kept), 2, 600, True),
                         (sorted(rows[0]["paths"]), rows[0]["files"], rows[0]["bytes"], rows[0]["there"]))

    def test_a_library_whose_roots_are_not_placed_here_leaves_the_others_rows_standing(self):
        # Brought to this machine before the Roots dialog placed its roots: it has no folder here to keep a delete in.
        second = self.home.library("second.db")
        library_actions.create(second)
        root = os.path.join(self.home.root, "Pictures")
        os.makedirs(root)
        self.assertTrue(library_settings.change(self.library, {library_settings.ROOTS: root}).ok)
        put(os.path.join(root, paths.DELETED_FOLDER, "2027-01-01", "IMG_0001.jpg"), 300)
        read = library_settings.read

        def unplaced(library):
            if paths.key(library.path) == paths.key(second):
                raise paths.UnmappedRoot("the root 'family' is not placed on this machine")
            return read(library)
        with mock.patch.object(library_settings, "read", side_effect=unplaced):
            answer = self.asked(again=True)
        self.assertTrue({"holding", "backups", "logs", "cache"} <= set(self.rows(answer)), "every other row stands")
        deleted = [row for row in answer["folders"] if row["key"] == "deleted"]
        self.assertEqual([(1, 300)], [(row["files"], row["bytes"]) for row in deleted])

    def test_a_held_clips_poster_and_an_upload_under_way_are_counted(self):
        picnic, clip = self.gathering("library.db"), jpeg(40)
        self.sent(picnic, "Theo Brannock", clip, "IMG_0600.jpg")
        folder = gather_import.holding_folder(gather.file_in(self.data))
        name = holding.held_names(folder)[0]
        put(holding.made_path(folder, name, holding.POSTER), 700)
        put(os.path.join(folder, holding.PARTS, "u1.part"), 90)
        held = self.rows(self.asked())["holding"]
        self.assertEqual([(1, len(clip) + 700)], [(line["files"], line["bytes"]) for line in held["gatherings"]])
        self.assertEqual((90, 0), (held["arriving"], held["unwanted"]["files"]))

    def test_a_damaged_gather_file_is_said_in_its_row_and_the_other_rows_are_given(self):
        picnic = self.gathering("library.db")
        self.sent(picnic, "Ida Marsh", jpeg(60), "IMG_0601.jpg")
        with open(gather.file_in(self.data), "wb") as handle:
            handle.write(b"not a database " * 400)
        for name in (gather.file_in(self.data) + "-wal", gather.file_in(self.data) + "-shm"):
            if os.path.exists(name):
                os.remove(name)
        rows = self.rows(self.asked())
        self.assertIn("gather file", rows["holding"]["gatherings_error"])
        self.assertEqual((1, []), (rows["holding"]["files"], rows["holding"]["gatherings"]))
        self.assertIn("backups", rows)

    def listings(self, ask):
        """(what `ask()` answered, the folders it listed)."""
        listed, real = [], shares.listing

        def listing(folder):
            listed.append(folder)
            return real(folder)
        with mock.patch.object(shares, "listing", listing):
            return ask(), listed

    def test_a_folder_of_thousands_is_cut_at_the_bound(self):
        for n in range(3000):
            put(os.path.join(self.library.thumbs, "%02d" % (n % 30), "p%d.jpg" % n), 1)
        with mock.patch.object(storage, "WALK_ENTRIES", 1000):
            cache = self.rows(self.asked())["cache"]
        self.assertTrue(cache["cut"] and cache["at_least"])
        self.assertLessEqual(cache["files"], 1000)
        self.assertGreater(self.rows(self.asked(again=True))["cache"]["files"], 2999, "the bound, not the folder, cut it")

    def test_a_folder_that_cannot_be_read_says_so_and_one_gone_mid_walk_is_passed_over(self):
        put(os.path.join(self.library.audit, "library-1.audit"), 10)
        upload = os.path.join(self.data, "gather", "incoming", "7")
        put(os.path.join(upload, "u1.part"), 10)
        put(os.path.join(self.data, "backups", "library", "weekly", "library-1.db"), 10)
        put(os.path.join(self.data, "backups", "library", "daily", "library-2.db"), 20)
        put(os.path.join(self.data, "backups", "library", "daily", "library-3.db"), 30)
        real = shares.listing

        def listing(folder):
            if folder == self.library.audit:
                raise PermissionError(13, "Access is denied")
            if folder == upload:
                raise FileNotFoundError(2, "closed meanwhile")
            if folder.endswith("weekly"):
                raise PermissionError(13, "Access is denied")
            found = real(folder)
            if folder.endswith("daily"):
                return [Removed(entry) if entry.name == "library-2.db" else entry for entry in found]
            return found
        with mock.patch.object(shares, "listing", listing):
            rows = self.rows(self.asked())
        self.assertIn("could not read", rows["audit"]["error"])
        self.assertEqual((0, 0), (rows["audit"]["files"], rows["audit"]["bytes"]))
        self.assertEqual((True, 0, 0, None), (rows["incoming"]["there"], rows["incoming"]["files"],
                                              rows["incoming"]["refused"], rows["incoming"]["error"]))
        backups = rows["backups"]
        self.assertEqual((1, 30, 1, True, None), (backups["files"], backups["bytes"], backups["refused"],
                                                  backups["at_least"], backups["error"]))

    def test_look_again_pressed_over_and_over_walks_once(self):
        first = self.asked()
        with mock.patch.object(storage, "AGAIN_SECONDS", 5.0, create=True):
            replies, listed = self.listings(lambda: [self.asked(again=True), self.asked(again=True)])
        self.assertEqual([], listed, "just walked: another site's repeated request walks nothing")
        self.assertEqual([first["at"]] * 2, [reply["at"] for reply in replies])

    def test_a_file_kept_elsewhere_is_not_added_and_a_link_is_not_followed(self):
        put(os.path.join(self.data, "backups", "here.db"), 10)
        put(os.path.join(self.data, "backups", "away.db"), 20)
        put(os.path.join(self.data, "backups", "linked", "far.db"), 30)
        real = shares.listing

        def listing(folder):
            attributes = {"away.db": 0x400000, "linked": 0x400}
            return [Marked(entry, attributes[entry.name]) if entry.name in attributes else entry for entry in real(folder)]
        with mock.patch.object(shares, "listing", listing):
            backups = self.rows(self.asked())["backups"]
        self.assertEqual((1, 10, 1), (backups["files"], backups["bytes"], backups["elsewhere"]))

    def test_the_answer_is_kept_and_look_again_walks_now(self):
        first, listed = self.listings(self.asked)
        self.assertTrue(listed)
        put(os.path.join(self.data, "logs", "tagpup_web.log"), 500)
        kept, listed = self.listings(self.asked)
        self.assertEqual(([], first["at"]), (listed, kept["at"]), "kept: no folder listed again")
        self.assertEqual(self.rows(first)["logs"]["bytes"], self.rows(kept)["logs"]["bytes"])
        fresh = self.asked(again=True)
        self.assertEqual(self.rows(first)["logs"]["bytes"] + 500, self.rows(fresh)["logs"]["bytes"])
        self.assertEqual((300, False, None), (fresh["kept"], fresh["under_way"], fresh["said"]))

    def test_two_asking_at_once_walk_once_and_one_kept_waiting_is_given_the_last_answer(self):
        home = storage.Home(self.data, (self.library,), os.path.join(self.data, "logs"))
        walking, go, waiting, real = threading.Event(), threading.Event(), threading.Event(), shares.listing

        def listing(folder):
            if not walking.is_set():
                walking.set()
                self.assertTrue(go.wait(10))
            return real(folder)

        class Watched:
            def __init__(self, lock):
                self.lock = lock

            def acquire(self, timeout):
                if walking.is_set():
                    waiting.set()
                return self.lock.acquire(timeout=timeout)

            def release(self):
                self.lock.release()
        answers = []
        rows = mock.patch.object(storage, "_rows", wraps=storage._rows)
        with mock.patch.object(shares, "listing", listing), \
                mock.patch.object(storage, "_walking", Watched(threading.Lock())), rows as walked:
            first = threading.Thread(target=lambda: answers.append(storage.look(home)))
            first.start()
            self.assertTrue(walking.wait(10))
            second = threading.Thread(target=lambda: answers.append(storage.look(home, again=True)))
            second.start()
            self.assertTrue(waiting.wait(10))
            go.set()
            first.join(10)
            second.join(10)
        self.assertEqual(2, len(answers))
        self.assertEqual(answers[0], answers[1], "the second was given the walk it waited for")
        self.assertEqual(len(storage.FOLDERS), walked.call_count, "one walk: each folder's rows, once")

        stuck = threading.Lock()
        stuck.acquire()
        with mock.patch.object(storage, "_walking", stuck), mock.patch.object(storage, "WAIT_SECONDS", 0.01):
            late = storage.look(home, again=True)
        self.assertEqual((True, storage.UNDER_WAY, answers[0]["at"]), (late["under_way"], late["said"], late["at"]))
        with mock.patch.object(storage, "_walking", stuck):
            polled = storage.look(home)   # the tab's poll while that walk is on its way: the kept answer, said so
        self.assertEqual((True, storage.UNDER_WAY, answers[0]["at"]), (polled["under_way"], polled["said"], polled["at"]),
                         "a kept answer given while a walk is under way says so, so the page asks again")
        storage.forget()
        with mock.patch.object(storage, "_walking", stuck), mock.patch.object(storage, "WAIT_SECONDS", 0.01):
            none_yet = storage.look(home)
        self.assertEqual(([], storage.NONE_YET), (none_yet["folders"], none_yet["said"]))


class Marked:
    """A listed entry carrying Windows' attributes: kept elsewhere (OneDrive's on demand), or a junction."""

    def __init__(self, entry, attributes):
        self.name, self.path, self.entry, self.attributes = entry.name, entry.path, entry, attributes

    def stat(self, follow_symlinks=True):
        found = self.entry.stat(follow_symlinks=follow_symlinks)
        return mock.Mock(st_mode=found.st_mode, st_size=found.st_size, st_ctime=found.st_ctime,
                         st_birthtime=None, st_file_attributes=self.attributes)


class Removed:
    """A listed entry whose file is gone by the time it is asked its stat (removed between listing and stat)."""

    def __init__(self, entry):
        self.name, self.path = entry.name, entry.path

    def stat(self, follow_symlinks=True):
        raise FileNotFoundError(2, "removed meanwhile", self.path)


if __name__ == "__main__":
    unittest.main()
