"""A OneDrive source is a connection's account and its one folder (Integration, I50; plan gather-redesign, W4; DECISIONS
2026-12-19, "A ONEDRIVE SOURCE IS AN ACCOUNT AND A FOLDER"). The gather file the owner has is at version 4, of the live
file's shapes (counted read-only 2026-12-19, never its names or rows): one Microsoft and one Google connection; four
gatherings, two finished, an open backfill and an open event named with a planned folder; a OneDrive source by date
(its Camera Roll, place "") on each of the four, and on the fourth a chosen folder's too, which brought in 17 (one kept,
sixteen waiting). Its first look brings it to version 5: each connection scans "" (its Camera Roll), the dated sources
are the connection's own, the fourth's folder source a past result (`past`, shown with no verb), every candidate,
decision and source as it was. The card's one press, Bring in new photos, brings in only the photos not gathered
already, every decision kept and the past folder source untouched; pressed again while it runs it starts nothing new;
the page's asking (no `again`) never adds a source nor runs a done one.

Microsoft is faked at tagpup.services.https_json as in tests/test_a_gathering_fetched_reviewed_and_imported (Drive); the
connections' tokens sealed as the connect flow seals them (connected_accounts._sealed). A library in a home of its own,
Flask's test client; the fetch runs on the job's own thread, waited for. Fictional names; example.org only.
"""
import json
import os
import sqlite3
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_gathering_fetched_reviewed_and_imported import LOCAL, SIGNED, Drive, jpeg  # noqa: E402
from test_connecting_accounts import CLIENTS  # noqa: E402
import photo_rows  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, connected_accounts, gather_fetch, https_json  # noqa: E402
from tagpup.store import db, gather, home_file  # noqa: E402
from tagpup.store import gather_review as review  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402
from tagpup.store.gather_duplicates import NO_PICTURE  # noqa: E402
from tagpup.web import app as web  # noqa: E402

AT = "2026-11-24T09:00:00Z"
MICROSOFT, GOOGLE = 1, 2   # the live file's connection ids
#: A done walk's cursor keeps Graph's last link (the live rows' `page`): a press that followed it would ask a folder
#: Graph does not have.
STALE_PAGE = "https://graph.microsoft.com/v1.0/me/drive/items/GONE!1/children?$top=200"


class TheGatherFileTheOwnerHas(unittest.TestCase):
    """The owner's version 4 gather file, as its code wrote it, and the app on it."""

    def setUp(self):
        self.vl = ViewLibrary(self, "harbour")
        self.home = self.vl.home
        self.path = gather.file_in(self.home.data)
        self.enterContext(accounts.cheap_hashing_for_tests())
        self.admin = accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden",
                                               "a long meadow walk").details["person_id"]
        connected_accounts.forget()
        self.addCleanup(connected_accounts.forget)
        self.drive = Drive()
        self.enterContext(mock.patch.object(https_json, "ask", self.drive.ask))
        self.enterContext(mock.patch.object(https_json, "download", self.drive.download))
        self.sent = os.path.join(self.home.root, "sent")
        self.camera_roll()
        self.version_four()
        self.assertEqual(4, self.version(), "made as the version 4 code made it")
        self.width = db.read_with_connection(self.path, lambda cur: len(cur.execute(
            "PRAGMA table_info(candidates)").fetchall()))   # the version 4 code's columns; a later version's come after
        self.before = self.rows()
        made = web.create_app(startup=self.vl.library, runtime=Runtime())
        made.testing = True
        self.client = made.test_client()
        for service, (client_id, secret) in CLIENTS.items():
            self.check(self.client.post("/api/connected/clients", base_url=LOCAL, json={
                "service": service, "client_id": client_id, "client_secret": secret}))
        self.addCleanup(fetch_job.FETCHER.wait)

    # --- the owner's drive and file ---

    def camera_roll(self):
        """The Camera Roll: the folder the fourth gathering chose under it (two of its 17 still there), a photo the open
        backfill holds, two new in the event's dates, and one long before them."""
        drive = self.drive
        self.shared = drive.folder_in(drive.CAMERA, "Harbour shared")

        def photo(folder, n, taken):
            return drive.file_in(folder, "IMG_01%02d.jpg" % n, jpeg(self.sent, "d%d.jpg" % n, (30 + 40 * n, 90, 200 - 30 * n)),
                                 taken=taken)
        self.kept = photo(self.shared, 1, "2026-11-22T10:00:00Z")      # the fourth's kept one
        self.waiting = photo(self.shared, 2, "2026-11-22T10:05:00Z")   # the fourth's, waiting
        self.backfills = photo(drive.CAMERA, 3, "2026-11-22T11:00:00Z")   # the open backfill's
        self.new = [photo(drive.CAMERA, 4, "2026-11-22T12:00:00Z"), photo(self.shared, 5, "2026-11-22T13:00:00Z")]
        photo(drive.CAMERA, 0, "2026-06-01T09:00:00Z")   # long before the event's dates

    def token(self, service, account, address, account_id):
        """The connection `account_id`'s token as the connect flow seals it, one the fake service knows."""
        access, refresh = "at-%s-live" % service, "rt-%s-live" % service
        self.drive.tokens[access] = (service, account, address)
        self.drive.refreshes[refresh] = (service, account, address)
        held = connected_accounts._held({"access_token": access, "refresh_token": refresh, "expires_in": 3600})
        return connected_accounts._sealed(held, account_id)

    def version_four(self):
        v4 = gather._TABLES[:gather._TABLES.index(gather._FOLDERS[0])]
        older = home_file.HomeFile("The gather file", v4, 4, {})
        library = self.vl.library.file_key
        event = store_roots.to_row(self.vl.conn, os.path.join(self.vl.pictures, "Harbour Day"))
        finished = os.path.join(self.vl.pictures, "Spring Fair")
        os.makedirs(finished)
        photo_rows.hold(self.vl.conn, finished)
        self.vl.conn.commit()
        finished = store_roots.to_row(self.vl.conn, finished)

        def rows(conn):
            for service, account, address in (("microsoft", "m-1", "wren@example.org"),
                                              ("google", "g-1", "wren@example.net")):
                added = conn.execute("INSERT INTO connected_accounts (owner_person_id, for_person_id, for_name,"
                                     " service, service_account_id, account_name, token, status, last_used_at,"
                                     " created_at) VALUES (?, ?, NULL, ?, ?, ?, NULL, 'connected', ?, ?)",
                                     (self.admin, self.admin, service, account, address, AT, AT)).lastrowid
                conn.execute("UPDATE connected_accounts SET token = ? WHERE id = ?",
                             (self.token(service, account, address, added), added))
            year = ("2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z")
            made = [gather.add_gathering(conn, library, None, *year, "Europe/London", ("drop", "onedrive"), self.admin,
                                         AT),
                    gather.add_gathering(conn, library, finished, "2026-04-11T00:00:00Z", "2026-04-12T00:00:00Z",
                                         "Europe/London", ("drop", "google_picker", "onedrive"), self.admin, AT),
                    gather.add_gathering(conn, library, None, *year, "Europe/London",
                                         ("drop", "google_picker", "onedrive"), self.admin, AT),
                    gather.add_gathering(conn, library, None, "2026-11-22T00:00:00Z", "2026-11-23T00:00:00Z",
                                         "Europe/London", ("google_picker", "onedrive"), self.admin, AT, planned=event)]
            self.assertEqual([1, 2, 3, 4], made)
            conn.execute("UPDATE gatherings SET finished_at = ? WHERE id IN (1, 2)", (AT,))
            sender = {}
            for gathering_id, source, account in ((1, "drop", None), (1, "onedrive", MICROSOFT),
                                                  (2, "google_picker", GOOGLE), (2, "onedrive", MICROSOFT),
                                                  (3, "drop", None), (3, "google_picker", GOOGLE),
                                                  (3, "onedrive", MICROSOFT), (4, "google_picker", GOOGLE),
                                                  (4, "onedrive", MICROSOFT)):
                person = None if source == "drop" else self.admin
                sender[gathering_id, source] = review.contributor_of(
                    conn, gathering_id, source, account, "Guest" if source == "drop" else "Ada Warden", person, AT)

            def cursor(source, gathering_id, folder="", **counts):
                kept = {"contributor": sender[gathering_id, source], "state": review.DONE, "failed": 0, "said": None,
                        **counts}
                if source == "onedrive":
                    kept.update(folder=folder, folder_name="Harbour shared" if folder else "", page=STALE_PAGE)
                    if not folder:
                        kept["walk"] = []
                else:
                    kept["session"] = "picker-live-%d" % gathering_id
                return kept
            for gathering_id, fetched, seen in ((1, 20, 0), (2, 15, 0), (3, 86, 35), (4, 0, 64)):
                review.put_source(conn, gathering_id, "onedrive", MICROSOFT,
                                  cursor("onedrive", gathering_id, fetched=fetched, seen=seen), AT)
            review.put_source(conn, 4, "onedrive", MICROSOFT, cursor("onedrive", 4, self.shared, fetched=17, seen=47),
                              AT, self.shared)
            for gathering_id, fetched, seen in ((3, 36, 0), (4, 0, 24)):
                review.put_source(conn, gathering_id, "google_picker", GOOGLE,
                                  cursor("google_picker", gathering_id, fetched=fetched, seen=seen), AT)
            review.put_source(conn, 2, "google_picker", GOOGLE, dict(cursor("google_picker", 2, fetched=0, seen=0),
                                                                       state=review.WAITING, said="Not picked yet."), AT)

            def candidate(gathering_id, source, remote_id, status, n):
                account = {"onedrive": MICROSOFT, "google_picker": GOOGLE}.get(source, 0)
                made = gather.add_candidate(conn, gathering_id, sender[gathering_id, source], source, "held-%d.jpg" % n,
                                            "%064x" % n, 1000 + n, "photo", AT, remote_id=remote_id, account_id=account,
                                            taken_at="2026-11-22T09:00:00Z")
                conn.execute("UPDATE candidates SET status = ?, signature = ?, width = 4000, height = 3000 WHERE id = ?",
                             (status, NO_PICTURE, made))
            n = 0
            fourth = [(self.kept, "approved"), (self.waiting, "pending")] + [
                ("AAAA!9%02d" % each, "pending") for each in range(15)]   # 15 once the second's, let go at its finish
            for gathering_id, source, remote_id, status in (
                    [(1, "onedrive", "AAAA!80%d" % each, "pending") for each in range(2)]
                    + [(2, "onedrive", "AAAA!9%02d" % each, "rejected") for each in range(3)]
                    + [(2, "onedrive", "AAAA!950", "duplicate")]
                    + [(3, "drop", None, "duplicate"), (3, "google_picker", "pick-1", "approved"),
                       (3, "google_picker", "pick-2", "pending"), (3, "google_picker", "pick-3", "rejected"),
                       (3, "onedrive", self.backfills, "pending"), (3, "onedrive", "AAAA!810", "pending"),
                       (3, "onedrive", "AAAA!811", "rejected")]
                    + [(4, "onedrive", remote_id, status) for remote_id, status in fourth]):
                n += 1
                candidate(gathering_id, source, remote_id, status, n)
        with mock.patch.object(gather, "_FILE", older):
            gather.write(self.path, rows)

    # --- what the owner and the page ask ---

    def version(self):
        return db.read_with_connection(self.path, lambda cur: cur.execute("PRAGMA user_version").fetchone()[0])

    def rows(self):
        """Every candidate and every source cursor, as the file holds them."""
        return db.read_with_connection(self.path, lambda cur: (
            [row[:self.width] for row in cur.execute("SELECT * FROM candidates ORDER BY id")],
            {(source, gathering_id, account_id, place): json.loads(kept) for source, gathering_id, account_id, place, kept
             in cur.execute("SELECT source, gathering_id, account_id, place, cursor FROM source_cursors")}))

    def check(self, reply, status=200):
        self.assertEqual(status, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def post(self, name, expect=200, **body):
        return self.check(self.client.post("/harbour/api/gather/" + name, base_url=LOCAL, headers=SIGNED, json=body),
                          expect)

    def onedrive_of(self, gathering_id):
        added = self.check(self.client.get("/harbour/api/gather/one", base_url=LOCAL, query_string={
            "id": gathering_id}))["gathering"]["added"]
        return [(each["folder"], each["past"], each["state"], each["fetched"], each["seen"]) for each in added
                if each["source"] == "onedrive"]

    def bring_in(self, gathering_id=4, expect=200):
        """The card's one press, Bring in new photos."""
        return self.post("fetch", expect, id=gathering_id, source="onedrive", account=MICROSOFT, again=True)

    def wait(self):
        self.assertTrue(fetch_job.FETCHER.wait(30))

    def walked(self):
        """How many times the walk began at the Camera Roll."""
        return sum(1 for url in self.drive.asked if "/special/cameraroll/" in url)


class ItsFirstLookBringsItToVersionFive(TheGatherFileTheOwnerHas):

    def test_each_connection_scans_its_camera_roll_and_the_folder_source_is_a_past_result(self):
        listed = self.check(self.client.get("/api/connected", base_url=LOCAL))["accounts"]
        self.assertEqual(gather.SCHEMA_VERSION, self.version(), "the first look brought it up")
        self.assertGreaterEqual(gather.SCHEMA_VERSION, 5)
        self.assertEqual({MICROSOFT: ("microsoft", "", ""), GOOGLE: ("google", "", "")},
                         {each["id"]: (each["service"], each["folder"], each["folder_name"]) for each in listed},
                         "each kept connection scans its Camera Roll, the by-date source's folder")
        self.assertEqual([("", False, "done", 0, 64), (self.shared, True, "done", 17, 47)], self.onedrive_of(4),
                         "the dated source the connection's own; the chosen folder's a past result")
        for gathering_id, fetched, seen in ((1, 20, 0), (2, 15, 0), (3, 86, 35)):
            self.assertEqual([("", False, "done", fetched, seen)], self.onedrive_of(gathering_id))
        self.assertEqual(self.before, self.rows(), "every candidate, decision and source cursor as it was")

    def test_the_account_connected_again_is_a_second_folder_and_the_first_keeps_its_own(self):
        self.check(self.client.get("/api/connected", base_url=LOCAL))   # brought up
        with self.assertRaises(sqlite3.IntegrityError):   # one folder per account and owner, kept connections included
            gather.write(self.path, lambda conn: conn.execute(
                "INSERT INTO connected_accounts (owner_person_id, for_person_id, for_name, service, service_account_id,"
                " account_name, token, status, last_used_at, created_at, folder) SELECT owner_person_id, for_person_id,"
                " for_name, service, service_account_id, account_name, token, status, last_used_at, created_at, folder"
                " FROM connected_accounts WHERE id = ?", (MICROSOFT,)))
        refused = self.post("onedrive/choose", 400, account=MICROSOFT, folder=self.shared, folder_name="Harbour shared")
        self.assertEqual(connected_accounts.FOLDER_KEPT, refused["error"], "its folder is chosen already")
        self.assertEqual(self.before, self.rows())


class TheCardsOnePressBringsInNewPhotos(TheGatherFileTheOwnerHas):

    def test_only_the_photos_not_gathered_come_and_every_decision_is_kept(self):
        self.assertTrue(self.bring_in()["fetching"])
        self.wait()
        candidates, cursors = self.rows()
        before, cursors_before = self.before
        self.assertEqual(before, candidates[:len(before)], "every earlier candidate and decision as it was")
        came = db.read_with_connection(self.path, lambda cur: cur.execute(
            "SELECT gathering_id, remote_id, status FROM candidates WHERE id > ? ORDER BY remote_id",
            (before[-1][0],)).fetchall())
        self.assertEqual([(4, remote_id, "pending") for remote_id in sorted(self.new)], came,
                         "only the two new in the dates, waiting")
        self.assertEqual([("", False, "done", 2, 3), (self.shared, True, "done", 17, 47)], self.onedrive_of(4),
                         "the two held here and the backfill's one skipped")
        self.assertEqual(cursors_before["onedrive", 4, MICROSOFT, self.shared], cursors["onedrive", 4, MICROSOFT,
                                                                                         self.shared],
                         "the past folder source untouched")
        self.assertEqual(sorted("https://files.example.org/onedrive/%s" % each for each in self.new),
                         sorted(self.drive.downloads), "nothing held downloaded")
        self.assertFalse(any("GONE!1" in url for url in self.drive.asked), "listed from the start, not the kept link")

        self.assertTrue(self.bring_in()["fetching"])   # pressed again later: nothing new to come
        self.wait()
        self.assertEqual(len(candidates), len(self.rows()[0]), "nothing brought twice")

    def test_a_press_while_it_runs_starts_nothing_new(self):
        inside, go_on, held = threading.Event(), threading.Event(), []
        self.addCleanup(go_on.set)
        original = gather_fetch._Run._take

        def take(run, *args):
            if not held:
                held.append(1)
                inside.set()
                go_on.wait(30)
            original(run, *args)
        self.enterContext(mock.patch.object(gather_fetch._Run, "_take", take))
        self.bring_in()
        self.assertTrue(inside.wait(30))
        self.assertEqual("fetching", self.onedrive_of(4)[0][2])
        for _ in range(3):
            self.assertTrue(self.bring_in()["fetching"], "said as fetching, never refused")
        go_on.set()
        self.wait()
        self.assertEqual(1, self.walked(), "one run however many presses")
        self.assertEqual(2, len(self.drive.downloads))
        self.assertEqual(len(self.before[0]) + 2, len(self.rows()[0]))


class ThePagesAskingNeverAddsOrRuns(TheGatherFileTheOwnerHas):

    def test_no_again_runs_no_done_source_and_adds_none_to_a_gathering_without_one(self):
        self.assertFalse(self.post("fetch", id=4, source="onedrive", account=MICROSOFT)["fetching"])
        self.assertFalse(self.post("fetch", id=4, source="onedrive", account=MICROSOFT, folder=self.shared)["fetching"])
        folder = os.path.join(self.vl.pictures, "Lighthouse")
        os.makedirs(folder)
        photo_rows.hold(self.vl.conn, folder)
        self.vl.conn.commit()
        fresh = self.post("create", folder=folder, window_start="2026-11-22T00:00:00Z", window_end="2026-11-23T00:00:00Z",
                          zone="Europe/London", sources=[])["gathering"]["id"]
        self.post("fetch", 404, id=fresh, source="onedrive", account=MICROSOFT)
        self.wait()
        self.assertEqual([], self.onedrive_of(fresh), "no source added by the page's asking")
        self.assertEqual(0, self.walked(), "Microsoft never asked")
        self.assertEqual(self.before, self.rows())


if __name__ == "__main__":
    unittest.main()
