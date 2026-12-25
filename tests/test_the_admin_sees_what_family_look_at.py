"""The admin sees what family look at (Integration, I31; docs/plans/usage-statistics-and-edit-audit.md, cut 2, "See"):
Popular's counts, areas of interest and quiet areas, its photos ranked; People with their days, counts and edits, a
disabled person and one the accounts no longer hold marked; one person's folders and recently opened, and History
listing their changes alone for the admin (a contributor's `by` changes nothing); recording off
stops new rows; clearing one person removes only theirs, what is queued for them too; each clear and each recording
change is an event of the accounts file, naming who did it, whose and how many; a viewer and a contributor are
refused every route; no usage file is a sentence's worth of nothing, and a library that cannot be read says so. Each in a
home of its own, through Flask's test client at the remote door. The rows are seeded by the writer's own statement
(tagpup.store.usage.add_seen) and its report; fictional names only.
"""
import datetime
import os
import sqlite3
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup.services import accounts, usage  # noqa: E402
from tagpup.core import dates  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import file_journal  # noqa: E402
from tagpup.store import usage as store_usage  # noqa: E402

DAY = datetime.datetime(2026, 3, 30, 10, 0, tzinfo=datetime.timezone.utc)
TODAY, EARLIER, LONG_AGO = "2026-03-30", "2026-03-20", "2025-06"
ROUTES = (("GET", "/library/api/usage/summary"), ("GET", "/library/api/usage/popular"),
          ("GET", "/library/api/usage/people"), ("GET", "/library/api/usage/person?login=wren"),
          ("GET", "/library/api/usage/recording"),
          ("POST", "/library/api/usage/recording"), ("POST", "/library/api/usage/clear"))


class Usage(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.place = usage.file_of(self.library)
        self.clock = mock.patch.object(usage, "_now", return_value=DAY)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        no_thread = mock.patch.object(usage._Writer, "_start", return_value="not started")
        no_thread.start()
        self.addCleanup(no_thread.stop)
        self.tern = self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        self.ids = {name: self.add_photo(name) for name in (
            "Coast/dune.jpg", "Coast/pier.jpg", "Coast/Cliffs/gull.jpg", "Garden/rose.jpg", "Garden/fern.jpg",
            "Garden/moss.jpg")}
        self.admin_client, _ = self.signed_in("warden")

    def add_photo(self, name):
        path = os.path.join(self.home.root, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        Image.new("RGB", (40, 20)).save(path)
        conn = db.connect(self.library.path)
        try:
            photo_id = photo_rows.add_read(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        return photo_id

    def seed(self, *rows):
        """Rows as the writer writes them: (photo name, who, day, seen, opened, ms) through its own statement."""
        store_usage.write(self.place, lambda conn: store_usage.add_seen(conn, [
            ("library.db", self.ids[name], who, day, seen, opened, ms) for name, who, day, seen, opened, ms in rows]))

    def seed_month(self, name, who, month, seen, opened, ms):
        """A month's totals, as the writer's fold leaves them."""
        store_usage.write(self.place, lambda conn: conn.execute(
            "INSERT INTO seen_months (library, photo_id, who, month, seen, opened, ms) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("library.db", self.ids[name], who, month, seen, opened, ms)))

    def ask(self, path, client=None, **query):
        reply = (client or self.admin_client).get(path, base_url=REMOTE, headers=SIGNED, query_string=query)
        return reply.status_code, reply.get_json()

    def post(self, path, body, client=None):
        reply = (client or self.admin_client).post(path, base_url=REMOTE, headers=SIGNED, json=body)
        return reply.status_code, reply.get_json()

    def rows(self):
        conn = db.connect(db.readonly_uri(self.place), uri=True)
        try:
            return sorted(conn.execute("SELECT who, photo_id FROM seen_days UNION ALL "
                                       "SELECT who, photo_id FROM seen_months").fetchall())
        finally:
            conn.close()


class TheAdminSeesWhatWasLookedAt(Usage):
    def setUp(self):
        super().setUp()
        heron = self.person("heron", {"library.db": accounts.VIEWER})
        accounts.disable(self.accounts, heron)
        self.seed(("Coast/Cliffs/gull.jpg", "wren", TODAY, 2, 3, 60_000), ("Coast/dune.jpg", "wren", EARLIER, 1, 0, 0),
                  ("Coast/Cliffs/gull.jpg", "tern", EARLIER, 1, 1, 5_000), ("Coast/pier.jpg", "tern", EARLIER, 1, 0, 0),
                  ("Garden/rose.jpg", "heron", EARLIER, 1, 0, 0), ("Garden/fern.jpg", "plover", EARLIER, 1, 0, 0))
        self.seed_month("Garden/moss.jpg", "plover", LONG_AGO, 4, 2, 9_000)
        made = self.post("/library/api/photos/write", {"op": "tags", "group": "Lighthouse", "changes": {
            self.photo: {"id": self.photo_id, "add": ["Lighthouse"]}}}, client=self.signed_in("tern")[0])
        self.assertEqual(200, made[0], made[1])

    def test_popular_counts_its_areas_and_quiet_areas(self):
        status, found = self.ask("/library/api/usage/summary", period="30")
        self.assertEqual(200, status, found)
        self.assertEqual({"seen": 5, "opened": 1, "folders": 3, "people": 4}, found["totals"])
        self.assertTrue(found["recorded"])
        self.assertEqual(self.ask("/library/api/usage/popular", period="30")[1]["photos"], found["popular"]["photos"],
                         "the first photos come with the counts, from the one read")
        areas = [(area["name"], area["photos"], area["opened"], area["seen"]) for area in found["areas"]]
        self.assertEqual([("Cliffs", 1, 4, 3)], areas, "each folder by its own photos: Coast and the root hold no open")
        by_seen = self.ask("/library/api/usage/summary", period="30", rank="seen")[1]["areas"]
        self.assertEqual([("Cliffs", 3), ("Coast", 2), ("Garden", 2)], [(area["name"], area["seen"]) for area in by_seen])
        views = sum(photo["seen"] for photo in self.ask("/library/api/usage/popular", period="30", rank="seen")[1]["photos"])
        self.assertEqual(views, sum(area["seen"] for area in by_seen), "the lines add up: no view counted twice")
        self.assertEqual(["Garden"], [area["name"] for area in found["quiet"]],
                         "the largest folder nobody opened in, not its parent with Coast's opens in it")
        self.assertIsNone(found["months_from"], "thirty days are all days")
        self.assertEqual("2025-03", self.ask("/library/api/usage/summary", period="365")[1]["months_from"],
                         "a year from 2025-03-31 counts March 2025 whole")
        self.assertEqual("2025-03", self.ask("/library/api/usage/people", period="365")[1]["months_from"])
        everything = self.ask("/library/api/usage/summary", period="all")[1]
        self.assertEqual((6, 2), (everything["totals"]["seen"], everything["totals"]["opened"]),
                         "a month's totals count in everything kept")

    def test_popular_photos_ranked_and_a_page_at_a_time(self):
        status, found = self.ask("/library/api/usage/popular", period="30", rank="seen")
        self.assertEqual(200, status, found)
        first = found["photos"][0]
        self.assertEqual(("gull.jpg", 3, 4, 65_000, 2), (first["name"], first["seen"], first["opened"], first["ms"],
                                                         first["people"]))
        self.assertTrue(first["folder"].endswith("Cliffs"))
        self.assertEqual(5, found["total"])
        with mock.patch.object(usage, "POPULAR", 2):
            pages = [self.ask("/library/api/usage/popular", period="30", rank="seen", offset=str(n))[1]
                     for n in (0, 2, 4)]
        self.assertEqual([True, True, False], [page["more"] for page in pages])
        self.assertEqual([2, 4, 5], [page["next_offset"] for page in pages])
        self.assertEqual(5, len({photo["id"] for page in pages for photo in page["photos"]}))
        self.assertEqual(["gull.jpg"], [photo["name"] for photo in self.ask(
            "/library/api/usage/popular", period="7", rank="ms")[1]["photos"]], "a week holds today's view alone")

    def test_people_each_with_their_days_counts_and_edits_the_gone_and_disabled_marked(self):
        status, found = self.ask("/library/api/usage/people", period="30")
        self.assertEqual(200, status, found)
        self.assertTrue(found["recording"])
        self.assertEqual((30, TODAY), (len(found["days"]), found["days"][-1]))
        people = {person["login"]: person for person in found["people"]}
        self.assertEqual({"warden", "wren", "tern", "heron", "plover"}, set(people))
        wren = people["wren"]
        self.assertEqual((TODAY, 2, 2, 1, 65_000 - 5_000, "Cliffs"),
                         (wren["last_seen"], wren["active_days"], wren["seen"], wren["opened"], wren["ms"],
                          wren["top_folder"]["name"]), "seen and opened are photos, each once, as Popular's totals")
        self.assertEqual([1, 1], wren["bars"][-1], "today: one photo, seen and opened")
        self.assertEqual((1, "contributor"), (people["tern"]["edits"], people["tern"]["role"]))
        self.assertEqual(("disabled", "gone", ""), (people["heron"]["status"], people["plover"]["status"],
                                                    people["warden"]["status"]))
        self.assertEqual(("admin", None), (people["warden"]["role"], people["warden"]["last_seen"]))
        self.assertEqual("wren", found["people"][0]["login"], "the last seen first")

    def test_an_edit_at_the_periods_first_instant_counts_and_one_a_second_before_does_not(self):
        """The period starts at a UTC midnight; the journal records local time: an edit is counted by the instant."""
        start = datetime.datetime(2026, 3, 24, tzinfo=datetime.timezone.utc).timestamp()   # 7 days ending DAY
        tern, _ = self.signed_in("tern")
        for at, tag in ((start - 1, "Harbour"), (start, "Jetty")):
            with mock.patch.object(file_journal, "_now", return_value=dates.recorded(at)):
                made = self.post("/library/api/photos/write", {"op": "tags", "group": tag, "changes": {
                    self.photo: {"id": self.photo_id, "add": [tag]}}}, client=tern)
            self.assertEqual(200, made[0], made[1])
        people = {person["login"]: person for person in self.ask("/library/api/usage/people", period="7")[1]["people"]}
        self.assertEqual(2, people["tern"]["edits"], "setUp's edit (now) and Jetty's, at the first instant; not Harbour's")

    def test_a_photo_the_library_no_longer_has_counts_in_no_day_of_a_person(self):
        gone = max(self.ids.values()) + 100
        store_usage.write(self.place, lambda conn: store_usage.add_seen(conn, [
            ("library.db", gone, "crake", TODAY, 4, 2, 9_000), ("library.db", gone, "wren", "2026-03-29", 1, 1, 10)]))
        people = {person["login"]: person for person in self.ask("/library/api/usage/people", period="30")[1]["people"]}
        crake, wren = people["crake"], people["wren"]
        self.assertEqual((None, 0, 0, 0), (crake["last_seen"], crake["active_days"], crake["seen"], sum(map(sum, crake["bars"]))))
        self.assertEqual((TODAY, 2, [0, 0]), (wren["last_seen"], wren["active_days"], wren["bars"][-2]),
                         "wren's day of the gone photo alone is no day")

    def test_a_day_holding_a_photo_the_library_lost_counts_the_photos_it_still_has_alone(self):
        def days():
            found = {person["login"]: (person["bars"], person["active_days"], person["last_seen"])
                     for person in self.ask("/library/api/usage/people", period="30")[1]["people"]}
            return found
        before = days()
        gone = max(self.ids.values()) + 100
        store_usage.write(self.place, lambda conn: store_usage.add_seen(conn, [
            ("library.db", gone, who, day, 3, 3, 10) for who in before for day in (TODAY, EARLIER)]))
        self.assertEqual(before, days(), "a day of a kept photo and a lost one counts the kept one")
    def test_one_persons_folders_by_time_and_recently_opened(self):
        status, found = self.ask("/library/api/usage/person", period="30", login="wren")
        self.assertEqual(200, status, found)
        self.assertEqual(["Cliffs", "Coast"], [folder["name"] for folder in found["folders"]])
        self.assertEqual([(TODAY, "Cliffs", 3, 60_000)],
                         [(line["day"], line["name"], line["opened"], line["ms"]) for line in found["opened"]])

    def test_history_lists_one_persons_changes_for_the_admin_alone(self):
        status, found = self.ask("/library/api/history", by="tern")
        self.assertEqual(200, status, found)
        self.assertEqual("tern", found["by"]["login"])
        self.assertEqual(1, len(found["changes"]))
        self.assertEqual({found["by"]["name"]}, {change["actor"] for change in found["changes"]})
        self.assertEqual([], self.ask("/library/api/history", by="wren")[1]["changes"], "wren made no change")
        self.assertIsNone(self.ask("/library/api/history")[1]["by"], "everyone's")
        tern, _ = self.signed_in("tern")
        theirs = self.ask("/library/api/history", client=tern, by="warden")[1]
        self.assertEqual((None, 1), (theirs["by"], len(theirs["changes"])),
                         "a contributor is listed their own, whatever `by` says")

    def test_a_period_or_rank_not_offered_is_refused(self):
        for path, query in (("/library/api/usage/summary", {"period": "14"}),
                            ("/library/api/usage/popular", {"rank": "size"}),
                            ("/library/api/usage/popular", {"offset": "\u00b2"}),
                            ("/library/api/usage/popular", {"offset": "-1"}),
                            ("/library/api/usage/person", {"period": "30"})):
            with self.subTest(path=path):
                self.assertEqual(400, self.ask(path, **query)[0])


class OnlyTheAdmin(Usage):
    def test_a_viewer_and_a_contributor_are_refused_every_route(self):
        self.seed(("Coast/dune.jpg", "wren", TODAY, 1, 0, 0))
        for login in ("wren", "tern"):
            client, _ = self.signed_in(login)
            for method, path in ROUTES:
                with self.subTest(login=login, path=path):
                    reply = client.open(path, method=method, base_url=REMOTE, headers=SIGNED,
                                        json={"everyone": True, "on": False} if method == "POST" else None)
                    self.assertEqual(403, reply.status_code)
        self.assertEqual([("wren", self.ids["Coast/dune.jpg"])], self.rows())
        self.assertTrue(usage.recording(self.place))


class ClearingAndRecording(Usage):
    def test_clearing_one_person_removes_only_their_rows_and_what_is_queued_for_them(self):
        self.seed(("Coast/dune.jpg", "wren", TODAY, 1, 0, 0), ("Coast/pier.jpg", "tern", TODAY, 1, 0, 0))
        self.seed_month("Garden/moss.jpg", "wren", LONG_AGO, 1, 1, 10)
        wren, _ = self.signed_in("wren")
        tern, _ = self.signed_in("tern")
        for client in (wren, tern):
            self.assertEqual(204, client.post("/library/api/usage", base_url=REMOTE, headers=SIGNED,
                                              json={"seen": [self.ids["Garden/rose.jpg"]]}).status_code)
        self.assertEqual((200, 2), self.post_cleared({"who": "wren"}))
        self.assertEqual((200, 0), self.post_cleared({"who": "wren"}), "a second clear, as two admins at once: none left")
        usage.flush(self.place)
        self.assertEqual(sorted([("tern", self.ids["Coast/pier.jpg"]), ("tern", self.ids["Garden/rose.jpg"])]),
                         self.rows())
        self.assertEqual(400, self.post("/library/api/usage/clear", {})[0], "neither a person nor everyone")
        self.assertEqual((200, 2), self.post_cleared({"everyone": True}))
        self.assertEqual([], self.rows())

    def post_cleared(self, body):
        status, found = self.post("/library/api/usage/clear", body)
        return status, found.get("cleared")

    def test_each_clear_and_recording_change_is_an_event_of_the_accounts(self):
        self.seed(("Coast/dune.jpg", "wren", TODAY, 1, 0, 0), ("Coast/pier.jpg", "wren", EARLIER, 1, 0, 0))
        before = len(accounts.events(self.accounts))
        self.assertEqual(2, self.post_cleared({"who": "wren"})[1])
        self.assertEqual(0, self.post_cleared({"everyone": True})[1])
        self.assertEqual(200, self.post("/library/api/usage/recording", {"on": False})[0])
        self.assertEqual(0, self.post("/library/api/usage/recording", {"on": False})[1]["changed"])
        warden = accounts.people(self.accounts)
        warden_id = next(person["id"] for person in warden if person["login"] == "warden")
        made = [(person_id, kind, detail) for _at, person_id, kind, _address, detail, *_ in accounts.events(self.accounts)[before:]]
        self.assertEqual([(warden_id, accounts.VIEWING_CLEARED, "cleared 2 rows of wren"),
                          (warden_id, accounts.VIEWING_CLEARED, "cleared 0 rows of everyone"),
                          (warden_id, accounts.RECORDING_OFF, None)], made,
                         "the admin who acted is the event's person; a clear of nothing is still a clear; recording "
                         "set as it was is no change")

    def test_a_change_made_by_this_pc_acting_as_no_one_has_no_person_and_says_so(self):
        """A home with no admin to act as (tagpup.web.auth.acting): the event says this PC made it."""
        before = len(accounts.events(self.accounts))
        usage.clear(self.place, "wren", self.accounts)
        usage.set_recording(self.place, False, self.accounts)
        made = [(person_id, kind, detail) for _at, person_id, kind, _address, detail, *_ in accounts.events(self.accounts)[before:]]
        self.assertEqual([(None, accounts.VIEWING_CLEARED, "cleared 0 rows of wren, by this PC"),
                          (None, accounts.RECORDING_OFF, "by this PC")], made)

    def test_recording_names_whom_to_clear_in_any_library(self):
        self.seed(("Coast/dune.jpg", "wren", TODAY, 1, 0, 0))
        store_usage.write(self.place, lambda conn: store_usage.add_seen(conn, [("other.db", 3, "crake", TODAY, 1, 0, 0)]))
        status, found = self.ask("/library/api/usage/recording")
        self.assertEqual(200, status, found)
        self.assertEqual((True, 90), (found["recording"], found["detail_days"]))
        self.assertEqual([("crake", "gone"), ("wren", "")], [(person["login"], person["status"]) for person in found["people"]],
                         "crake was seen only in another library, and is no longer in the accounts")
        self.assertIsNotNone(found["people"][1]["name"])

    def test_recording_off_stops_new_rows_and_on_again_records(self):
        wren, _ = self.signed_in("wren")
        send = lambda name: wren.post("/library/api/usage", base_url=REMOTE, headers=SIGNED,  # noqa: E731
                                      json={"seen": [self.ids[name]]})
        status, found = self.post("/library/api/usage/recording", {"on": False})
        self.assertEqual((200, False, 1), (status, found["recording"], found["changed"]))
        self.assertFalse(self.ask("/library/api/usage/people")[1]["recording"])
        send("Coast/dune.jpg")
        usage.flush(self.place)
        self.assertEqual([], self.rows())
        self.assertEqual(200, self.post("/library/api/usage/recording", {"on": True})[0])
        send("Coast/pier.jpg")
        usage.flush(self.place)
        self.assertEqual([("wren", self.ids["Coast/pier.jpg"])], self.rows())
        self.assertEqual(400, self.post("/library/api/usage/recording", {"on": "yes"})[0])


class NothingToShow(Usage):
    def test_no_usage_file_is_nothing_recorded_not_a_failure(self):
        self.assertFalse(os.path.exists(self.place))
        status, found = self.ask("/library/api/usage/summary")
        self.assertEqual((200, False), (status, found["recorded"]))
        self.assertEqual({"seen": 0, "opened": 0, "folders": 0, "people": 0}, found["totals"])
        self.assertEqual([], self.ask("/library/api/usage/popular")[1]["photos"])
        people = self.ask("/library/api/usage/people")[1]["people"]
        self.assertEqual({"warden", "wren", "tern"}, {person["login"] for person in people})
        self.assertFalse(os.path.exists(self.place), "a read makes no file")

    def test_a_library_that_cannot_be_read_says_so(self):
        self.seed(("Coast/dune.jpg", "wren", TODAY, 1, 0, 0))
        with mock.patch.object(usage.derived, "folder_tree", side_effect=sqlite3.OperationalError("database is locked")):
            status, found = self.ask("/library/api/usage/summary")
        self.assertEqual(503, status)
        self.assertEqual(usage.NO_FOLDERS % "OperationalError", found["error"])


if __name__ == "__main__":
    unittest.main()
