"""The admin audits who changed what (Data, D2; docs/plans/usage-statistics-and-edit-audit.md, cut 3, "Audit").

The family tag photos at the remote door, the owner at this PC. The admin narrows History to one kind of change, a
span of days and a folder -- the folder's changes found under its name now even after it was renamed, and under its
old name by the path each change recorded, a bulk write in chunks listed whole under a folder only one chunk
touched -- and a contributor, whatever they ask, is listed their own changes alone,
offered no one's name. A photo's details say who last changed it and when: to the admin, and to the person who made
it, never to another contributor; this PC acts as the admin, so its changes are the admin's (docs/plans/collections.md).
The photos are
under a root, held `@pictures/...` as the live libraries hold theirs (60,100 of 60,403 photos of the largest, counted
2026-12-12), and a folder is renamed on disk and followed by the real sync. Each test in a home of its own, through
Flask's test client; the names are fictional.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import sync  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import journal as journal_store  # noqa: E402
from tagpup.web import security  # noqa: E402


class TheAdminAuditsWhoChangedWhat(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        self.person("heron", {"library.db": accounts.CONTRIBUTOR})
        self.tern, _ = self.signed_in("tern")
        self.heron, _ = self.signed_in("heron")
        self.warden, _ = self.signed_in("warden")
        self.local = self.app(security.LOCAL_DOOR).test_client()
        self.pictures = os.path.join(self.home.root, "pictures")
        self.north = os.path.join(self.pictures, "North")
        self.south = os.path.join(self.pictures, "South")
        self.pier = self.photo_in(self.north, "pier.jpg")
        self.dune = self.photo_in(self.south, "dune.jpg")
        machine = roots_service.Machine(config.machine_roots, config.add_machine_root, config.machine_roots_path)
        made = roots_service.set_root(self.library, "pictures", self.pictures, machine, apply=True)
        self.assertIsNone(made.refused, made.refused)
        self.rooted = self.newest()   # the root's setting: a change of every photo row under it
        self.assertEqual(["@pictures/North/pier.jpg", "@pictures/South/dune.jpg"],
                         [self.held(self.pier[1]), self.held(self.dune[1])], "held as the live libraries hold theirs")
        self.terns = self.tag(self.tern, self.pier, "Kite")
        self.wardens = self.tag(self.warden, self.dune, "Harbour")
        self.this_pcs = self.tag(self.local, self.photo, "Meadow", self.photo_id, remote=False)

    def newest(self):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT MAX(id) FROM changes").fetchone()[0]
        finally:
            conn.close()

    def held(self, photo_id):
        """Photo `photo_id`'s path as the library holds it."""
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT path FROM photos WHERE id = ?", (photo_id,)).fetchone()[0]
        finally:
            conn.close()

    def photo_in(self, folder, name):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        Image.new("RGB", (60, 30)).save(path)
        conn = db.connect(self.library.path)
        try:
            photo_id = photo_rows.add_read(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        return path, photo_id

    def tag(self, client, photo, tag, photo_id=None, remote=True):
        """`client` tags `photo` (a path, or (path, id)); the change's id."""
        path, photo_id = photo if isinstance(photo, tuple) else (photo, photo_id)
        reply = client.post("/library/api/photos/write", base_url=REMOTE if remote else "http://localhost",
                            headers=SIGNED, json={"op": "tags", "changes": {path: {"id": photo_id, "add": [tag]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return self.newest()

    def history(self, client, query="", remote=True):
        reply = client.get("/library/api/history?" + query, base_url=REMOTE if remote else "http://localhost")
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def ids(self, client, query="", remote=True):
        return [change["id"] for change in self.history(client, query, remote)["changes"]]

    def last(self, client, photo_id, remote=True):
        reply = client.get("/library/api/history/last-change?photo=%d" % photo_id,
                           base_url=REMOTE if remote else "http://localhost")
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()["last"]

    def test_the_admin_narrows_history_by_what_when_and_folder(self):
        everyone = [self.this_pcs, self.wardens, self.terns]
        self.assertEqual(everyone, [each for each in self.ids(self.warden) if each in everyone])
        answer = self.history(self.warden)
        self.assertIn({"kind": "add to all selected", "label": "add to all selected"}, answer["kinds"])
        self.assertEqual([{"login": "warden", "name": "Ada Warden"}, {"login": "tern", "name": "Tern Holloway"}],
                         answer["people"], "who made a change, by name; this PC's are the admin's")
        self.assertEqual(everyone, [each for each in self.ids(self.warden, "what=add%20to%20all%20selected") if each in everyone])
        self.assertEqual([], self.ids(self.warden, "what=rotate"))
        self.assertEqual([self.terns, self.rooted], self.ids(self.warden, "folder=" + self.north),
                         "Tern's tag, and the root's setting, which rewrote the photo's row")
        self.assertEqual([self.terns], self.ids(self.warden, "by=tern&folder=" + self.north))
        self.assertEqual([], self.ids(self.warden, "by=warden&folder=" + self.north))
        today = datetime.date.today()
        self.assertEqual(everyone, [each for each in self.ids(self.warden, "days=1") if each in everyone])
        self.assertEqual(everyone, [each for each in self.ids(self.warden, "from=%s&to=%s" % (today, today))
                                    if each in everyone])
        self.assertEqual([], self.ids(self.warden, "from=%s" % (today + datetime.timedelta(days=1))))
        self.assertEqual([], self.ids(self.warden, "to=%s" % (today - datetime.timedelta(days=1))))
        for query in ("days=a+week", "days=0", "days=99999999999", "to=9999-12-31", "from=10000-01-01"):
            with self.subTest(query=query):
                bad = self.warden.get("/library/api/history?" + query, base_url=REMOTE)
                self.assertEqual(400, bad.status_code, bad.get_data(as_text=True))
        for photo in ("9" * 30, "0", "pier"):
            with self.subTest(photo=photo):
                bad = self.warden.get("/library/api/history/last-change?photo=" + photo, base_url=REMOTE)
                self.assertEqual(400, bad.status_code, bad.get_data(as_text=True))

    def test_the_folder_box_takes_a_folders_name_or_its_path_under_the_root(self):
        """The admin types what they know of a folder: its name, any case, or its path under the root with either
        slash. A name the library holds no folder of is said as such, not as no changes."""
        for typed in ("North", "north", "pictures/North", "pictures\\NORTH\\"):
            with self.subTest(typed=typed):
                answer = self.history(self.warden, "by=tern&folder=" + typed)
                self.assertEqual(([self.terns], 1), ([c["id"] for c in answer["changes"]], answer["folders"]))
        for typed in ("Nort", "South/North", "Westward"):
            with self.subTest(typed=typed):
                answer = self.history(self.warden, "folder=" + typed)
                self.assertEqual(([], 0), (answer["changes"], answer["folders"]))
        self.assertIsNone(self.history(self.warden)["folders"], "no folder asked")

    def test_a_bulk_write_in_chunks_across_two_folders_is_listed_whole_under_either(self):
        """The page sends a bulk tag write in chunks, one token for all (journal.GROUP): its first chunk wrote the
        photo under North, its second the one under South. Filtered to either folder it is one line holding both, so
        Undo puts back the whole action, not the chunk the filter matched."""
        chunks = []
        for path, photo_id in (self.pier, self.dune):
            reply = self.warden.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED,
                                     json={"op": "tags", "changes": {path: {"id": photo_id, "add": ["Regatta"]}},
                                           "group": "drain-9"})
            self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
            chunks.insert(0, self.ids(self.warden, "limit=1")[0])
        for folder in (self.north, self.south):
            lines = [change for change in self.history(self.warden, "folder=" + folder)["changes"]
                     if change.get("group") == "drain-9"]
            self.assertEqual([chunks], [[member["id"] for member in line["members"]] for line in lines], folder)
            self.assertEqual(2, lines[0]["summary"]["photos"])
        lines = [change for change in self.history(self.warden, "days=1&what=add%20to%20all%20selected")["changes"]
                 if change.get("group") == "drain-9"]
        self.assertEqual([chunks], [[member["id"] for member in line["members"]] for line in lines])

    def test_the_folder_is_looked_for_once_however_many_changes_history_reads(self):
        """The folder's changes cost a scan of every file the journal wrote (about 315 ms on the largest library):
        read once for the request, not again for each batch History reads to fill its lines."""
        looks = mock.Mock(wraps=journal_store._under_folder)
        with mock.patch.object(journal_service, "READ_AT_ONCE", 1), \
                mock.patch.object(journal_store, "_under_folder", looks):
            listed = self.ids(self.warden, "folder=" + self.home.root)
        self.assertEqual([self.this_pcs, self.wardens, self.terns], listed[:3])
        self.assertEqual(1, looks.call_count)

    def test_a_renamed_folders_changes_are_found_under_its_new_name_and_its_old(self):
        """The folder is renamed outside TagPup and the sync moves the photo's row to the new path; the change keeps
        the path it wrote."""
        nord = os.path.join(self.pictures, "Nord")
        os.rename(self.north, nord)
        synced = sync.sync(self.library, folder=self.pictures, apply=True)
        self.assertEqual(1, synced.details["counts"]["moved"], synced.details["counts"])
        self.assertEqual("@pictures/Nord/pier.jpg", self.held(self.pier[1]))
        moved = self.newest()
        self.assertEqual([moved, self.terns, self.rooted], self.ids(self.warden, "folder=" + nord),
                         "by the photo, under its name now: the sync that moved it, Tern's tag, the root's setting")
        self.assertEqual([self.terns], self.ids(self.warden, "by=tern&folder=" + self.north),
                         "by the path the change wrote")

    def test_a_contributor_is_listed_their_own_whatever_they_ask(self):
        answer = self.history(self.tern, "by=warden&folder=" + self.home.root)
        self.assertEqual([self.terns], [change["id"] for change in answer["changes"]])
        self.assertEqual([], answer["people"], "no one's name offered")
        self.assertEqual(["add to all selected"], [kind["kind"] for kind in answer["kinds"]], "the kinds of their own changes")
        self.assertEqual([], self.ids(self.heron, "folder=" + self.north), "another contributor sees none of it")

    def test_a_photos_last_change_names_who_to_the_admin_and_to_them_alone(self):
        said = self.last(self.warden, self.pier[1])
        self.assertEqual("Tern Holloway", said["by"])
        self.assertTrue(said["when"])
        self.assertEqual(said, self.last(self.tern, self.pier[1]), "theirs to see")
        self.assertEqual(said, self.last(self.local, self.pier[1], remote=False), "this PC sees what the admin sees")
        self.assertIsNone(self.last(self.heron, self.pier[1]), "another contributor is told nothing")
        self.assertIsNone(self.last(self.tern, self.dune[1]), "the admin's change, to a contributor")
        self.assertEqual("Ada Warden", self.last(self.warden, self.photo_id)["by"], "changed at this PC: the admin")
        self.tag(self.local, self.pier, "Meadow", remote=False)
        self.assertEqual("Ada Warden", self.last(self.warden, self.pier[1])["by"],
                         "this PC changed it last: the admin is named, not Tern, who was not last")
        self.assertEqual(said, self.last(self.tern, self.pier[1]), "Tern is told their own change still")
        undone = self.warden.post("/library/api/history/%d/undo" % self.wardens, base_url=REMOTE, headers=SIGNED,
                                  json={"apply": True})
        self.assertEqual(200, undone.status_code, undone.get_data(as_text=True))
        self.assertIsNone(self.last(self.warden, self.dune[1]), "an undone change is no last change")

    def test_a_contributor_is_told_their_own_last_change_whatever_another_did_after(self):
        """Heron tags the pier after Tern: the admin is told Heron; Tern is told their own change, as before Heron's,
        so nothing Tern sees says another touched it."""
        before = self.last(self.tern, self.pier[1])
        reply = self.heron.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED,
                                json={"op": "tags", "changes": {self.pier[0]: {"id": self.pier[1], "add": ["Gull"]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual("Heron Holloway", self.last(self.warden, self.pier[1])["by"])
        self.assertEqual("Heron Holloway", self.last(self.heron, self.pier[1])["by"])
        self.assertEqual(before, self.last(self.tern, self.pier[1]))
        self.assertEqual("Tern Holloway", before["by"])

    def test_the_admin_at_the_public_door_is_audited_as_a_contributor(self):
        """At the internet's door the admin signs in as a contributor (owner, 2026-12-12): History lists their own
        changes alone -- those made at this PC are theirs too, this PC acting as them -- offers no one's name, and a
        photo another changed says nothing."""
        capped = self.capped_admin()
        answer = self.history(capped, "by=tern")
        self.assertEqual([self.this_pcs, self.wardens], [change["id"] for change in answer["changes"]])
        self.assertEqual([], answer["people"])
        self.assertIsNone(answer["by"])
        self.assertIsNone(self.last(capped, self.pier[1]), "Tern's change, to the capped admin")
        self.assertEqual("Ada Warden", self.last(capped, self.dune[1])["by"], "their own")

    def test_a_save_answered_while_another_persons_request_is_under_way_leaves_this_pc_its_own_changes(self):
        """Heron's save is answered while Tern's request is under way (a second tab: Flask's test client answers it
        inside the first, as these tests make two requests at once, in one thread), both at the remote door's one app
        as a server has it: the save is Heron's, and once both have ended a change this PC makes outside any request
        -- a setting, as the CLI changes one -- names no one. Each request's person was kept in the app context the
        two shared, so the second's end let go of its own and the first's stayed on: this PC's next changes were
        Tern's (#6400)."""
        door = self.app()
        tern, _ = self.signed_in("tern", door)
        heron, _ = self.signed_in("heron", door)
        real, saved = journal_service.last_change, []

        def while_terns_is_read(*args, **kwargs):
            if not saved:
                saved.append(self.tag(heron, self.pier, "Gull"))
            return real(*args, **kwargs)
        with mock.patch.object(journal_service, "last_change", while_terns_is_read):
            self.assertEqual("Tern Holloway", self.last(tern, self.pier[1])["by"], "read before Heron's save")
        self.assertEqual("Heron Holloway", self.last(self.warden, self.pier[1])["by"])
        changed = library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Lantern"})
        self.assertIsNone(changed.refused, changed.refused)
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            made_by = conn.execute("SELECT actor FROM changes WHERE id = ?", (self.newest(),)).fetchone()[0]
        finally:
            conn.close()
        self.assertIsNone(made_by, "this PC's change, made outside any request")

    def test_a_failed_request_whose_log_cannot_be_written_still_leaves_this_pc_its_own_changes(self):
        """Tern's request raises, and its failure cannot be logged either (the request log's write raises): the request
        still lets go of Tern, so a change this PC makes afterwards outside any request names no one. The person was
        let go by the last teardown, after the failure's log, and a teardown that raises skips the ones after it."""
        from tagpup.web import app as web_app
        from tagpup.web import history_routes

        def fails(*args, **kwargs):
            raise RuntimeError("the answer could not be made")

        def unlogged(*args, **kwargs):
            raise OSError("the request log cannot be written")
        with mock.patch.object(history_routes, "jsonify", fails), \
                mock.patch.object(web_app.requests_log, "error", unlogged):
            try:
                self.last(self.tern, self.pier[1])
            except Exception:  # noqa: BLE001 -- the test client hands on what the teardown raised
                pass
        changed = library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Lantern"})
        self.assertIsNone(changed.refused, changed.refused)
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            made_by = conn.execute("SELECT actor FROM changes WHERE id = ?", (self.newest(),)).fetchone()[0]
        finally:
            conn.close()
        self.assertIsNone(made_by, "this PC's change, made outside any request")

    def test_a_viewer_is_not_told(self):
        viewer, _ = self.signed_in("wren")
        reply = viewer.get("/library/api/history/last-change?photo=%d" % self.pier[1], base_url=REMOTE)
        self.assertEqual(403, reply.status_code)


if __name__ == "__main__":
    unittest.main()
