"""Whether a library holds a folder: one answer, which every entry point asks.

With ridge-track selected, the owner opened a folder another library held, on a network
share outside ridge-track's root folders, and Suggest made 25 rows for its photos in
ridge-track without asking (2026-09-28). The page is to ask first -- "Add this folder to
ridge-track?" -- saying how many photos the folder holds (and no other library: the page
names only its own); which of the library's roots holds it is
tests/test_adding_a_folder_says_its_root.py. This is what it asks:
tagpup.services.libraries.membership, and GET /api/folder/membership.

A folder is a library's when the library holds a photo directly in it
(tagpup.store.folders.holds): a photo in a folder under it does not make it so.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import photo_rows  # noqa: E402
import web_client  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import folders as store_folders  # noqa: E402


def make_photos(folder, *names):
    os.makedirs(folder, exist_ok=True)
    made = []
    for name in names:
        path = os.path.join(folder, name)
        with open(path, "wb") as handle:
            handle.write(b"jpeg")
        made.append(path)
    return made


def index(db_path, photo_paths):
    """Record each photo as the indexer does after reading it."""
    conn = db.connect(db_path)
    try:
        for path in photo_paths:
            photo_rows.add_read(conn, path, {"XMP:Subject": ["Trips/Harbour"]})
        conn.commit()
    finally:
        conn.close()


class Libraries:
    """Two libraries in one home: harbour holds Regatta's own photos, and quayside every
    photo of the share's Lighthouse folder. Regatta's Scans subfolder is held by none."""

    def make(self, root):
        self.regatta = os.path.join(root, "Pictures", "Regatta")
        self.scans = os.path.join(self.regatta, "Scans")
        self.lighthouse = os.path.join(root, "Share", "Lighthouse")
        held = make_photos(self.regatta, "regatta_01.jpg", "regatta_02.jpg")
        make_photos(self.scans, "scan_01.jpg")
        shared = make_photos(self.lighthouse, "IMG_0001.jpg", "IMG_0002.jpg", "IMG_0003.jpg")
        self.harbour = Library(self.home.library("harbour.db"))
        self.quayside = Library(self.home.library("quayside.db"))
        for library in (self.harbour, self.quayside):
            library_actions.create(library.path)
        index(self.harbour.path, held)
        index(self.quayside.path, shared)


class AFolderIsHeld(Libraries, unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.make(self.home.root)

    def holds(self, library, folder):
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            return store_folders.holds(conn, folder)
        finally:
            conn.close()

    def test_only_by_a_photo_directly_in_it(self):
        self.assertTrue(self.holds(self.harbour, self.regatta))
        self.assertTrue(self.holds(self.harbour, self.regatta.upper()), "another spelling of the folder")
        self.assertFalse(self.holds(self.harbour, self.scans), "a folder under a held one is not held")
        self.assertFalse(self.holds(self.harbour, os.path.dirname(self.regatta)),
                         "a photo in a folder under it does not make a folder held")
        self.assertFalse(self.holds(self.harbour, self.regatta + " 2"), "a sibling whose name starts the same")
        self.assertFalse(self.holds(self.harbour, self.lighthouse))

    def test_the_folders_not_held_are_named_once_each(self):
        photos = [os.path.join(self.regatta, "regatta_01.jpg"), os.path.join(self.scans, "scan_01.jpg"),
                  os.path.join(self.scans, "scan_02.jpg"), os.path.join(self.lighthouse, "IMG_0001.jpg")]
        self.assertEqual(sorted([self.scans, self.lighthouse]),
                         sorted(library_actions.not_held(self.harbour, photos)))
        self.assertEqual([], library_actions.not_held(self.quayside, photos[3:]))

    def test_a_library_not_on_disk_holds_nothing(self):
        gone = Library(self.home.library("gone.db"))
        self.assertEqual([self.lighthouse],
                         library_actions.not_held(gone, [os.path.join(self.lighthouse, "IMG_0001.jpg")]))
        self.assertFalse(os.path.exists(gone.path), "asking made the library")


class Membership(Libraries, unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.make(self.home.root)

    def test_a_folder_another_library_holds(self):
        found = library_actions.membership(self.harbour, self.lighthouse)
        self.assertEqual({
            "library": "harbour", "folder": self.lighthouse, "photos": 3, "photos_direct": 3, "photos_held": 0, "photos_ignored": 0,
            "photos_not_held": 3, "folders_not_held": 1, "first_not_held": self.lighthouse, "suggest_looks": True,
            "ignored": False, "root": None, "over_root": [], "root_said": None, "root_warns": False,
            "permanent_delete": False,
            "permanent_reason": None,
        }, found)

    def test_a_held_folder_with_a_subfolder_not_held(self):
        found = library_actions.membership(self.harbour, self.regatta)
        self.assertEqual((3, 2, 1, 1, self.scans), (found["photos"], found["photos_held"], found["photos_not_held"],
                                                   found["folders_not_held"], found["first_not_held"]))

    def test_its_ignored_subfolder_is_neither_held_nor_offered(self):
        found = library_actions.membership(self.harbour, self.regatta, ignored=[self.scans])
        self.assertEqual((3, 2, 1, 0, 0, None), (found["photos"], found["photos_held"], found["photos_ignored"],
                                                 found["photos_not_held"], found["folders_not_held"],
                                                 found["first_not_held"]))
        self.assertFalse(found["ignored"])

    def test_an_ignored_folder_says_so(self):
        found = library_actions.membership(self.harbour, self.scans, ignored=[self.scans])
        self.assertEqual((True, 0), (found["ignored"], found["photos_held"]))

    def test_it_carries_the_answer_suggest_runs_by(self):
        """Suggest only looks where some folder of photos under the folder is not the library's, and the reply says so by
        the same rule (suggest_how's), for each folder a page may open: never a rule the page keeps of its own."""
        year = os.path.join(self.home.root, "Pictures", "2019")
        event = os.path.join(year, "Event")
        make_photos(event, "event_01.jpg")
        index(self.harbour.path, [os.path.join(event, "event_01.jpg")])
        ignored = [self.scans]
        for what, folder, looks, folder_ignored in [
                ("a folder the library holds, with a new subfolder", self.regatta, True, []),
                ("a new folder", self.scans, True, []),
                ("a folder another library holds", self.lighthouse, True, []),
                ("a year folder above only held folders", year, False, []),
                ("a held folder, its new subfolder ignored", self.regatta, False, ignored),
                ("an ignored folder", self.scans, False, ignored)]:
            with self.subTest(what):
                found = library_actions.membership(self.harbour, folder, ignored=folder_ignored)
                self.assertIs(looks, found["suggest_looks"])
                self.assertEqual(library_actions.suggest_how(self.harbour, folder, ignored=folder_ignored)[1],
                                 found["suggest_looks"], "the server's two answers disagree")

    def test_a_library_without_roots(self):
        found = library_actions.membership(self.quayside, self.lighthouse)
        self.assertEqual((None, None, 3, 0, 0), (found["root"], found["root_said"], found["photos_held"],
                                                 found["photos_not_held"], found["folders_not_held"]))


class TheRoute(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.folder = os.path.join(self.home.root, "Share", "Lighthouse")
        shared = make_photos(self.folder, "IMG_0001.jpg", "IMG_0002.jpg")
        other = self.home.library("quayside.db")
        library_actions.create(other)
        index(other, shared)
        # Every connection the answer makes: only this library's may be among them.
        self.opened = []
        real = db.connect

        def watching(path, *args, **kwargs):
            if "quayside" in str(path):
                self.opened.append(path)
            return real(path, *args, **kwargs)
        patcher = mock.patch.object(db, "connect", watching)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_says_what_this_library_holds_and_opens_no_other(self):
        reply = self.client.get("/library/api/folder/membership", query_string={"path": self.folder})
        self.assertEqual(200, reply.status_code, reply.data)
        found = reply.get_json()
        self.assertEqual(("library", 2, 0, 2), (found["library"], found["photos"], found["photos_held"],
                                                found["photos_not_held"]))
        self.assertNotIn("others", found)
        self.assertNotIn("quayside", reply.get_data(as_text=True))
        self.assertIsNone(found["root_said"], "a library with no root says nothing of roots")
        self.assertEqual([], self.opened, "another library was opened to answer")

    def test_the_folders_mark_is_the_folders_tabs(self):
        # Not this library's: disk only, the one mark the page only looks by (cut 2b).
        found = self.client.get("/library/api/folder/membership", query_string={"path": self.folder}).get_json()
        self.assertEqual("disk_only", found["mark"])
        # Held, with a new file copied in: new files, never "not in" the library (#4049).
        index(self.home.library("library.db"), [os.path.join(self.folder, "IMG_0001.jpg")])
        found = self.client.get("/library/api/folder/membership", query_string={"path": self.folder}).get_json()
        self.assertEqual("new_files", found["mark"])
        self.assertEqual(0, found["photos_not_held"])

    def test_one_request_lists_the_folder_once(self):
        """#4083: the walk of membership and the folder's mark were two listings of the folder."""
        listed = []
        real = shares._list

        def counting(folder):
            listed.append(os.path.normcase(folder))
            return real(folder)
        with mock.patch.object(shares, "_list", counting):
            found = self.client.get("/library/api/folder/membership", query_string={"path": self.folder}).get_json()
        self.assertEqual("disk_only", found["mark"])
        self.assertEqual(1, listed.count(os.path.normcase(self.folder)), listed)

    def test_a_folder_windows_will_not_list_is_403_with_its_sentence_never_a_500(self):
        with mock.patch.object(shares, "_list", side_effect=PermissionError(13, "Access is denied")):
            reply = self.client.get("/library/api/folder/membership", query_string={"path": self.folder})
        self.assertEqual(403, reply.status_code, reply.data)
        self.assertIn("could not list", reply.get_json()["error"])

    def test_refuses_what_is_not_a_folder(self):
        self.assertEqual(400, self.client.get("/library/api/folder/membership").status_code)
        missing = os.path.join(self.home.root, "Nowhere")
        self.assertEqual(400, self.client.get("/library/api/folder/membership",
                                              query_string={"path": missing}).status_code)

    def test_asking_writes_nothing(self):
        path = self.home.library("library.db")
        before = os.path.getmtime(path)
        self.client.get("/library/api/folder/membership", query_string={"path": self.folder})
        conn = db.connect(db.readonly_uri(path), uri=True)
        try:
            self.assertEqual(0, conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0])
        finally:
            conn.close()
        self.assertEqual(before, os.path.getmtime(path))


class IgnoredFolders(unittest.TestCase):
    """A folder the library's settings ignore is neither held nor offered, as sync passes
    it over (tagpup.services.sync._sort_new). A root holding a held folder and an ignored
    one asked "Add the rest of this folder?", and Suggest on the root answered 409: four
    ignored folders of photo_index, 188 photos, sat under folders the owner opens."""

    def setUp(self):
        from tagpup.services import settings as settings_service
        from unittest import mock
        runtime = mock.Mock()
        runtime.index_queues.of.return_value.active.return_value = None     # nothing queued: the folder's mark (#4049)
        self.app, self.home = web_client.app_for(self, "tagpup", runtime=runtime)
        self.client = self.app.test_client()
        self.library = Library(self.home.library("library.db"))
        self.root = os.path.join(self.home.root, "Pictures")
        self.held = os.path.join(self.root, "Regatta")
        self.scans = os.path.join(self.root, "Scans")
        index(self.library.path, make_photos(self.held, "regatta_01.jpg"))
        make_photos(self.scans, "scan_01.jpg", "scan_02.jpg")
        settings_service.of(self.library)
        self.assertTrue(settings_service.change(self.library, {settings_service.ROOTS: self.root,
                                                               settings_service.IGNORED: self.scans}).ok)
        from tagpup.jobs import suggestions as suggestion_jobs
        from tagpup.web import tagpup_routes
        self.addCleanup(suggestion_jobs.forget, self.library)
        self.addCleanup(tagpup_routes.folders.forget, self.library)
        self.started = []
        patcher = mock.patch.object(suggestion_jobs.SuggestionRuns, "start",
                                    lambda runs, folder, work: self.started.append(work) or "running")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_root_asks_nothing(self):
        found = self.client.get("/library/api/folder/membership", query_string={"path": self.root}).get_json()
        self.assertEqual((0, 0, None, 2), (found["photos_not_held"], found["folders_not_held"],
                                           found["first_not_held"], found["photos_ignored"]))

    def test_suggest_starts_on_the_root_without_the_ignored_photos(self):
        from tagpup.core import paths
        from tagpup.web import tagpup_routes
        scanned = [os.path.join(self.held, "regatta_01.jpg"), os.path.join(self.scans, "scan_01.jpg")]
        from tagpup.services import photos as photo_actions
        # The kept scan's records as the scan makes them (services.photos.page_record).
        tagpup_routes.folders.of(self.library).put(self.root, {paths.key(p): photo_actions.page_record(p, {})
                                                               for p in scanned})
        reply = self.client.post("/library/api/folder/suggest-start", json={"folder_path": self.root})
        self.assertEqual(200, reply.status_code, reply.data)
        self.assertEqual(1, len(self.started))
        # The run is handed the folder's photos but those of the ignored folder.
        self.assertEqual([scanned[0]], [meta["path"] for meta in self.started[0].photos().values()])

    def test_the_ignored_folder_itself_is_still_not_the_librarys(self):
        self.assertEqual((None, True), library_actions.suggest_how(self.library, self.scans, ignored=[]))


if __name__ == "__main__":
    unittest.main()
