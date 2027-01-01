"""Recording what family look at away from this PC (Integration, I30; docs/plans/usage-statistics-and-edit-audit.md,
cut 1): two people browsing at once are folded into their own rows; a photo of the hidden tag a viewer reports is
dropped; recording off writes nothing; this PC's own door records nothing; a full queue drops and counts; the first
write of a new day folds detail older than 90 days into months and forgets a photo the library no longer has; a usage
file that is not a database says so, as the collections file does (tagpup.store.home_file). Each in a home of its own, through Flask's test client at the remote door; the writer's flush is asked on the test's thread.

What the server sent each day (I104, lifted; docs/plans/door-hardening.md, DV8): family browse and download all day while
recording is off and the day's total still adds up; a usage file of version 1, rows and all, is brought up by the first
flush with its rows kept; clearing a person leaves the total; a clip's later parts add their bytes alone; the admin and
this PC add nothing; an album's ZIP adds its bytes; two servers at once (an update's hand-over) each add their own, and
a write that fails keeps its delta for the next; a day past 90 is deleted by the fold; the admin reads today and the last
30 days.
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

from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import usage  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import usage as store_usage  # noqa: E402
from tagpup.web import security  # noqa: E402

#: A usage file as version 1 made it: the tables of the code before sent_days, word for word.
VERSION_1 = (
    """CREATE TABLE seen_days (library TEXT NOT NULL, photo_id INTEGER NOT NULL, who TEXT NOT NULL, day TEXT NOT NULL,
           seen INTEGER NOT NULL DEFAULT 0, opened INTEGER NOT NULL DEFAULT 0, ms INTEGER NOT NULL DEFAULT 0,
           PRIMARY KEY (library, photo_id, who, day)) WITHOUT ROWID""",
    "CREATE INDEX seen_days_by_day ON seen_days(library, day)",
    """CREATE TABLE seen_months (library TEXT NOT NULL, photo_id INTEGER NOT NULL, who TEXT NOT NULL, month TEXT NOT NULL,
           seen INTEGER NOT NULL DEFAULT 0, opened INTEGER NOT NULL DEFAULT 0, ms INTEGER NOT NULL DEFAULT 0,
           PRIMARY KEY (library, photo_id, who, month)) WITHOUT ROWID""",
    "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
)

HIDDEN = "Sequestered"
DAY = datetime.datetime(2026, 3, 2, 10, 0, tzinfo=datetime.timezone.utc)


class Recording(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.place = usage.file_of(self.library)
        self.person("tern", {"library.db": "viewer"})
        self.clock = mock.patch.object(usage, "_now", side_effect=lambda: self.now)
        self.now = DAY
        self.clock.start()
        self.addCleanup(self.clock.stop)
        # The writer thread is not started: each test flushes on its own thread, with nothing racing it.
        no_thread = mock.patch.object(usage._Writer, "_start", return_value="not started")
        no_thread.start()
        self.addCleanup(no_thread.stop)

    def add_photo(self, name, subjects=(), size=(40, 20)):
        path = os.path.join(self.home.root, name)
        Image.new("RGB", size).save(path)
        conn = db.connect(self.library.path)
        try:
            photo_id = photo_rows.add_read(conn, path, {"XMP:Subject": list(subjects)} if subjects else {})
            conn.commit()
        finally:
            conn.close()
        return photo_id

    def rows(self, table):
        conn = db.connect(db.readonly_uri(self.place), uri=True)
        try:
            return sorted(conn.execute("SELECT * FROM %s" % table).fetchall())
        finally:
            conn.close()

    def send(self, client, body):
        return client.post("/library/api/usage", base_url=REMOTE, headers=SIGNED, json=body)


class TwoPeopleBrowsingAtOnce(Recording):
    def test_each_persons_reports_fold_into_their_own_rows_in_one_write(self):
        other = self.add_photo("heron.jpg")
        wren, _ = self.signed_in("wren")
        tern, _ = self.signed_in("tern")
        for client, body in ((wren, {"seen": [self.photo_id, other]}),
                             (tern, {"seen": [self.photo_id], "opened": [[self.photo_id, 4000]]}),
                             (wren, {"opened": [[self.photo_id, 9_000_000]]})):
            reply = self.send(client, body)
            self.assertEqual(204, reply.status_code, reply.get_data(as_text=True))
            self.assertEqual(b"", reply.data)
        self.assertFalse(os.path.exists(self.place), "a request wrote: the writer writes")
        said = usage.flush(self.place)
        self.assertEqual({"seen": 3, "folded": 0, "forgotten": 0, "sent": 0, "sent_deleted": 0}, said,
                         "a page's report is no answer the server sent")
        day = "2026-03-02"
        self.assertEqual(sorted([
            ("library.db", self.photo_id, "tern", day, 1, 1, 4000),
            ("library.db", self.photo_id, "wren", day, 1, 1, usage.MOST_VIEW_MS),    # five minutes at most a view
            ("library.db", other, "wren", day, 1, 0, 0)]), self.rows("seen_days"))

    def test_a_body_that_is_not_a_report_is_400_and_queues_nothing(self):
        wren, _ = self.signed_in("wren")
        for body in ({"seen": ["12"]}, {"seen": [True]}, {"seen": list(range(1, 502))}, {"peeked": [1]},
                     {"visits": [["today", "phone", 0, 0, 0, 0, 0]]}, [1, 2]):
            with self.subTest(body=body):
                self.assertEqual(400, self.send(wren, body).status_code)
        self.assertIsNone(usage.flush(self.place))

    def test_a_full_queue_drops_and_counts_what_came_after(self):
        more = [self.add_photo("crake%d.jpg" % n) for n in range(4)]
        wren, _ = self.signed_in("wren")
        with mock.patch.object(usage, "MOST_QUEUED", 3):
            for body in ({"seen": [self.photo_id, more[0]]}, {"seen": more[1:3]}, {"seen": [more[3]]}):
                self.assertEqual(204, self.send(wren, body).status_code)
        self.assertEqual(2, usage.dropped(self.place))
        self.assertEqual(3, usage.flush(self.place)["seen"])

    def test_one_persons_flood_leaves_anothers_report_queued(self):
        other = self.add_photo("heron.jpg")
        wren, _ = self.signed_in("wren")
        tern, _ = self.signed_in("tern")
        with mock.patch.object(usage, "PER_PERSON", 2):
            for _ in range(5):
                self.send(wren, {"seen": [self.photo_id, other]})
            self.send(tern, {"seen": [other]})
        usage.flush(self.place)
        self.assertEqual([("tern", other), ("wren", self.photo_id), ("wren", other)],
                         sorted((row[2], row[1]) for row in self.rows("seen_days")))

    def test_made_up_ids_write_nothing_and_a_photo_opened_twice_is_one_view(self):
        wren, _ = self.signed_in("wren")
        made_up = list(range(9_000_001, 9_000_400))
        self.assertEqual(204, self.send(wren, {"seen": made_up, "opened": [[self.photo_id, 200_000]] * 3}).status_code)
        usage.flush(self.place)
        self.assertEqual([("library.db", self.photo_id, "wren", "2026-03-02", 0, 1, usage.MOST_VIEW_MS)],
                         self.rows("seen_days"))


    def test_one_photo_reported_again_and_again_stops_at_a_days_ceiling(self):
        wren, _ = self.signed_in("wren")
        with mock.patch.object(store_usage, "MOST_A_DAY", 3):
            for _ in range(5):
                self.send(wren, {"seen": [self.photo_id], "opened": [[self.photo_id, 1000]]})
                usage.flush(self.place)
        self.assertEqual([("library.db", self.photo_id, "wren", "2026-03-02", 3, 3, 5000)], self.rows("seen_days"))


class AnUpdateWhileFamilyBrowse(Recording):
    def test_a_stop_during_a_flush_waits_its_bound_and_loses_nothing_it_did_not_have_to(self):
        wren, _ = self.signed_in("wren")
        self.assertEqual(204, self.send(wren, {"seen": [self.photo_id]}).status_code)
        writer = usage._writers[self.place]
        with writer._flushing:                 # the writer thread mid-write as the hand-over stops the process
            self.assertIsNone(usage.flush(self.place, wait=0.01), "a stop waited past its bound")
        self.assertEqual(1, usage.flush(self.place)["seen"], "the report was lost though nothing failed")


class AViewResumed(Recording):
    def test_a_view_resumed_after_the_tab_was_hidden_adds_time_not_a_view(self):
        wren, _ = self.signed_in("wren")
        self.send(wren, {"opened": [[self.photo_id, 4000]]})
        self.send(wren, {"opened": [[self.photo_id, 1000, 0]]})
        self.assertEqual(400, self.send(wren, {"opened": [[self.photo_id, 1000, 2]]}).status_code)
        usage.flush(self.place)
        self.assertEqual([("library.db", self.photo_id, "wren", "2026-03-02", 0, 1, 5000)], self.rows("seen_days"))


class AViewerIsNotCountedOnAHiddenPhoto(Recording):
    def test_a_photo_of_the_hidden_tag_is_dropped_from_a_viewers_report(self):
        hidden = self.add_photo("lanternfish.jpg", [HIDDEN])
        changed = library_settings.change(self.library, {library_settings.HIDDEN_TAG: HIDDEN})
        self.assertIsNone(changed.refused, changed.refused)
        wren, _ = self.signed_in("wren")
        self.assertEqual(204, self.send(wren, {"seen": [self.photo_id, hidden], "opened": [[hidden, 500]]}).status_code)
        usage.flush(self.place)
        self.assertEqual([self.photo_id], [row[1] for row in self.rows("seen_days")])


class RecordingOffAndThisPC(Recording):
    def test_recording_off_writes_nothing(self):
        usage.set_recording(self.place, False, self.accounts)
        wren, _ = self.signed_in("wren")
        self.assertEqual(204, self.send(wren, {"seen": [self.photo_id]}).status_code)
        self.assertIsNone(usage.flush(self.place))
        self.assertEqual([], self.rows("seen_days"))
        usage.set_recording(self.place, True, self.accounts)
        self.assertEqual(204, self.send(wren, {"seen": [self.photo_id]}).status_code)
        self.assertEqual(1, usage.flush(self.place)["seen"])

    def test_the_local_door_records_nothing(self):
        client = self.app(door=security.LOCAL_DOOR).test_client()
        reply = client.post("/library/api/usage", json={"seen": [self.photo_id]})
        self.assertEqual(204, reply.status_code)
        self.assertIsNone(usage.flush(self.place))
        self.assertFalse(os.path.exists(self.place))


class ANewDayFoldsTheDetail(Recording):
    def test_detail_older_than_ninety_days_folds_into_months_and_a_forgotten_photo_goes(self):
        gone = self.add_photo("sandpiper.jpg")
        wren, _ = self.signed_in("wren")
        self.send(wren, {"seen": [self.photo_id, gone], "opened": [[self.photo_id, 1000]]})
        usage.flush(self.place)
        self.now = DAY + datetime.timedelta(days=1)
        self.send(wren, {"seen": [self.photo_id]})
        self.assertEqual(0, usage.flush(self.place)["folded"], "a day inside the detail period folded")
        conn = db.connect(self.library.path)
        try:
            conn.execute("DELETE FROM photos WHERE id = ?", (gone,))
            conn.commit()
        finally:
            conn.close()
        self.now = DAY + datetime.timedelta(days=usage.DETAIL_DAYS + 2)
        self.send(wren, {"seen": [self.photo_id]})
        said = usage.flush(self.place)
        self.assertEqual(3, said["folded"], said)    # three day rows: March 2 and 3
        self.assertEqual([("library.db", self.photo_id, "wren", "2026-03", 2, 1, 1000)], self.rows("seen_months"))
        self.assertEqual([("library.db", self.photo_id, "wren", "2026-06-02", 1, 0, 0)], self.rows("seen_days"))
        self.send(wren, {"seen": [self.photo_id]})
        self.assertEqual(0, usage.flush(self.place)["folded"], "folded twice in one day")


class AUsageFileThatIsNotADatabase(Recording):
    def test_turning_recording_off_says_the_file_cannot_be_written(self):
        """The usage file and the collections file are opened by one owner: a write's database error is Unavailable with
        a sentence (a 503 to the page), never a raw sqlite3 error (a 500)."""
        os.makedirs(os.path.dirname(self.place), exist_ok=True)
        with open(self.place, "wb") as handle:
            handle.write(b"not a database " * 100)
        with self.assertRaises(Unavailable) as caught:
            usage.set_recording(self.place, False, self.accounts)
        self.assertTrue(str(caught.exception).startswith("The usage file cannot be"), caught.exception)


class WhatTheServerSentEachDay(Recording):
    """The home's one total a UTC day of what the remote doors sent (sent_days), people and links together."""

    def setUp(self):
        super().setUp()
        # Larger than a page's 300: a copy at 300 is made smaller (a view); at or past its long side it is whole.
        self.photo_id = self.add_photo("estuary.jpg", size=(600, 300))

    def sent(self, client, path, **kwargs):
        reply = self.get(client, path, **kwargs)
        self.assertIn(reply.status_code, (200, 206), reply.data[:300])
        return len(reply.get_data())

    def a_morning(self, client):
        """A person's morning: a photo whole, its thumbnail and a smaller copy. The bytes sent."""
        return (self.sent(client, "/library/api/photo-file", query_string={"id": self.photo_id})
                + self.sent(client, "/library/api/photo-thumb", query_string={"id": self.photo_id})
                + self.sent(client, "/library/api/photo-file", query_string={"id": self.photo_id, "size": 300}))

    def test_recording_off_still_adds_each_answer_to_the_day(self):
        usage.set_recording(self.place, False, self.accounts)
        wren, _ = self.signed_in("wren")
        tern, _ = self.signed_in("tern")
        sent = self.a_morning(wren) + self.a_morning(wren) + self.a_morning(tern)
        said = usage.flush(self.place)
        self.assertEqual((0, 1), (said["seen"], said["sent"]), said)
        self.assertEqual([("2026-03-02", 3, 6, sent)], self.rows("sent_days"),
                         "each answer once: three photos whole, six views, the bytes of all nine")
        self.assertEqual([], self.rows("seen_days"), "recording off: nobody's photos")
        self.assertIsNone(usage.flush(self.place), "written once: the counter holds nothing after")

    def test_a_version_1_file_with_rows_is_brought_up_by_the_first_flush_and_keeps_them(self):
        os.makedirs(os.path.dirname(self.place))
        conn = db.connect(self.place)
        try:
            for statement in VERSION_1:
                conn.execute(statement)
            conn.execute("INSERT INTO seen_days VALUES ('library.db', ?, 'wren', '2026-03-01', 4, 2, 900)", (self.photo_id,))
            conn.execute("INSERT INTO seen_months VALUES ('library.db', ?, 'tern', '2025-12', 7, 3, 4000)", (self.photo_id,))
            conn.execute("INSERT INTO settings VALUES ('recording', 'off')")
            conn.execute("PRAGMA user_version = 1")
            conn.commit()
        finally:
            conn.close()
        wren, _ = self.signed_in("wren")
        sent = self.sent(wren, "/library/api/photo-file", query_string={"id": self.photo_id})
        self.assertEqual(1, usage.flush(self.place)["sent"])
        self.assertEqual([("2026-03-02", 1, 0, sent)], self.rows("sent_days"))
        self.assertEqual([("library.db", self.photo_id, "wren", "2026-03-01", 4, 2, 900)], self.rows("seen_days"))
        self.assertEqual([("library.db", self.photo_id, "tern", "2025-12", 7, 3, 4000)], self.rows("seen_months"))
        self.assertFalse(usage.recording(self.place), "its setting kept")
        version = store_usage.read(self.place, lambda cursor: cursor.execute("PRAGMA user_version").fetchone()[0])
        self.assertEqual(store_usage.SCHEMA_VERSION, version)

    def test_clearing_a_person_leaves_the_days_total(self):
        wren, _ = self.signed_in("wren")
        first = self.a_morning(wren)
        self.send(wren, {"seen": [self.photo_id], "opened": [[self.photo_id, 1000]]})   # what the page counted
        usage.flush(self.place)
        then = self.a_morning(wren)   # counted, not yet written, as the admin clears
        self.assertGreater(usage.clear(self.place, "wren", self.accounts), 0, "wren's photos were recorded")
        usage.clear(self.place, None, self.accounts)
        usage.flush(self.place)
        self.assertEqual([("2026-03-02", 2, 4, first + then)], self.rows("sent_days"))
        self.assertEqual([], self.rows("seen_days"))

    def test_a_clips_later_parts_add_their_bytes_alone(self):
        clip = os.path.join(self.home.root, "estuary.mp4")
        with open(clip, "wb") as handle:
            handle.write(bytes(range(256)) * 40)
        conn = db.connect(self.library.path)
        try:
            clip_id = photo_rows.add_read(conn, clip, {})
            conn.commit()
        finally:
            conn.close()
        wren, _ = self.signed_in("wren")
        parts = [self.sent(wren, "/library/api/video-file", query_string={"id": clip_id}, headers={"Range": asked})
                 for asked in ("bytes=0-", "bytes=4000-", "bytes=9000-")]
        usage.flush(self.place)
        self.assertEqual([("2026-03-02", 1, 0, sum(parts))], self.rows("sent_days"), "the clip once, every part's bytes")

    def test_the_admin_and_this_pc_add_nothing(self):
        warden, _ = self.signed_in("warden")
        self.a_morning(warden)
        here = self.app(door=security.LOCAL_DOOR).test_client()
        self.assertEqual(200, here.get("/library/api/photo-file", query_string={"id": self.photo_id}).status_code)
        self.assertIsNone(usage.flush(self.place))
        self.assertFalse(os.path.exists(self.place))

    def test_an_albums_zip_adds_its_bytes_alone(self):
        warden, _ = self.signed_in("warden")
        made = warden.post("/library/api/collections/create", base_url=REMOTE, headers=SIGNED, json={"name": "Shore days"})
        album = made.get_json()["id"]
        added = warden.post("/library/api/collections/add", base_url=REMOTE, headers=SIGNED,
                            json={"id": album, "photos": [self.photo_id]})
        self.assertEqual(200, added.status_code, added.get_data(as_text=True))
        published = warden.post("/library/api/albums/publish", base_url=REMOTE, headers=SIGNED, json={"id": album})
        self.assertEqual(200, published.status_code, published.get_data(as_text=True))
        wren, _ = self.signed_in("wren")
        # Buffered: the answer is closed, as the server closes it, which is when its bytes are counted.
        zipped = wren.get("/library/api/albums/download", base_url=REMOTE, query_string={"id": str(album)}, buffered=True)
        self.assertEqual(("application/zip", None), (zipped.mimetype, zipped.content_length), "streamed, no length")
        self.assertEqual(200, warden.get("/library/api/albums/download", base_url=REMOTE, query_string={"id": str(album)},
                                         buffered=True).status_code)
        usage.flush(self.place)
        self.assertEqual([("2026-03-02", 0, 0, len(zipped.get_data()))], self.rows("sent_days"),
                         "a ZIP adds its bytes alone, the admin's none")

    def test_two_servers_at_once_each_add_their_own_and_a_failed_write_keeps_its_delta(self):
        """An update's hand-over: the old server and the new one each count in memory and add in their own write."""
        old, new = usage._Writer(self.place), usage._Writer(self.place)
        old.put_sent(usage.FULL, 1000)
        new.put_sent(usage.VIEW, 30)
        with mock.patch.object(store_usage, "write", side_effect=Unavailable("The usage file cannot be written")):
            self.assertIsNone(new.flush())
        new.put_sent(None, 70)
        self.assertEqual(1, old.flush()["sent"])
        self.assertEqual(1, new.flush()["sent"])
        self.assertEqual([("2026-03-02", 1, 1, 1100)], self.rows("sent_days"))

    def test_a_day_past_ninety_is_deleted_by_the_fold(self):
        wren, _ = self.signed_in("wren")
        first = self.a_morning(wren)
        usage.flush(self.place)
        self.now = DAY + datetime.timedelta(days=usage.DETAIL_DAYS - 1)
        later = self.a_morning(wren)
        usage.flush(self.place)
        self.assertEqual([("2026-03-02", 1, 2, first), ("2026-05-30", 1, 2, later)], self.rows("sent_days"))
        self.now = DAY + datetime.timedelta(days=usage.DETAIL_DAYS + 1)
        last = self.a_morning(wren)
        said = usage.flush(self.place)
        self.assertEqual(1, said["sent_deleted"], said)
        self.assertEqual([("2026-05-30", 1, 2, later), ("2026-06-01", 1, 2, last)], self.rows("sent_days"))

    def test_the_admin_reads_today_and_the_last_thirty_days(self):
        wren, _ = self.signed_in("wren")
        old = self.a_morning(wren)
        usage.flush(self.place)
        self.now = DAY + datetime.timedelta(days=usage.SENT_DAYS)   # the first day is past the thirty now
        before = self.a_morning(wren)
        usage.flush(self.place)
        self.now += datetime.timedelta(days=1)
        today = self.sent(wren, "/library/api/photo-file", query_string={"id": self.photo_id})
        usage.flush(self.place)
        warden, _ = self.signed_in("warden")
        found = self.get(warden, "/api/activity/looked").get_json()
        self.assertEqual({"today": {"full": 1, "views": 0, "bytes": today}, "days": 30,
                          "last_days": {"full": 2, "views": 2, "bytes": before + today}}, found["sent"],
                         "%d bytes thirty-one days ago left out" % old)


if __name__ == "__main__":
    unittest.main()
