"""Recording what family look at away from this PC (Integration, I30; docs/plans/usage-statistics-and-edit-audit.md,
cut 1): two people browsing at once are folded into their own rows; a photo of the hidden tag a viewer reports is
dropped; recording off writes nothing; this PC's own door records nothing; a full queue drops and counts; the first
write of a new day folds detail older than 90 days into months and forgets a photo the library no longer has; a usage
file that is not a database says so, as the collections file does (tagpup.store.home_file). Each in a home of its own, through Flask's test client at the remote door; the writer's flush is asked on the test's thread.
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

    def add_photo(self, name, subjects=()):
        path = os.path.join(self.home.root, name)
        Image.new("RGB", (40, 20)).save(path)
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
        self.assertEqual({"seen": 3, "folded": 0, "forgotten": 0}, said)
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


if __name__ == "__main__":
    unittest.main()
