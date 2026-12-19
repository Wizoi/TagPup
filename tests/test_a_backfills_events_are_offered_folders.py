"""A backfill's events are offered folders at Save (tagpup.services.gather_clusters; docs/plans/event-gathering.md, F4).

The owner backfills the month of a wedding: three guests sent the next afternoon's brunch, and Save offers it as one
new folder, said in the gathering's zone; seven photos from one person are offered nothing; an afternoon inside the
days of a folder the library has is offered to that folder, the narrowest of an event's shape, never a year's folder
of everything; a year-long backfill of 60,000 candidates is cut into one cluster per event-like day in one pass, the
library read once. Undated candidates and those already settled are never clustered. A gathering of the wedding's
folder is offered none: its photos out of its dates are kept or rejected under Outside the dates (the owner,
2026-12-19).

Candidates are seeded through the gather file's own writers (tagpup.store.gather), photos as the indexer records them
(tests/view_library.py). The gathering's zone is read by zoneinfo from a zone file this test writes (a Python on
Windows has none), so the sentence is the one a PC with time zone data says. Each test runs in a home of its own;
fictional names only.
"""
import datetime
import os
import shutil
import struct
import sys
import tempfile
import time
import unittest
import zoneinfo
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.core.result import NotFound  # noqa: E402
from tagpup.services import gather_clusters, settings  # noqa: E402
from tagpup.store import db, gather  # noqa: E402

AT = "2026-12-15T09:30:00Z"
ZONE = "America/Chicago"
ADMIN = 1
_ZONES = None


def setUpModule():
    """A zone file for ZONE (TZif 2: no transitions, its rule in the footer, as zic writes one), the only zone zoneinfo
    finds while these run."""
    global _ZONES
    _ZONES = tempfile.mkdtemp(prefix="tagpup_zones_")
    os.makedirs(os.path.join(_ZONES, "America"))
    chars = b"CST\0"
    header = b"TZif2" + b"\0" * 15 + struct.pack(">6l", 0, 0, 0, 0, 1, len(chars))
    body = struct.pack(">lBB", -6 * 3600, 0, 0) + chars
    with open(os.path.join(_ZONES, *ZONE.split("/")), "wb") as handle:
        handle.write(header + body + header + body + b"\nCST6CDT,M3.2.0,M11.1.0\n")
    zoneinfo.reset_tzpath(to=[_ZONES])
    zoneinfo.ZoneInfo.clear_cache()


def tearDownModule():
    zoneinfo.reset_tzpath()
    zoneinfo.ZoneInfo.clear_cache()
    shutil.rmtree(_ZONES, ignore_errors=True)


def instant(text):
    """"2026-11-23 14:10" in Chicago as the gather file's UTC instant."""
    local = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=zoneinfo.ZoneInfo(ZONE))
    return local.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Gathering(unittest.TestCase):
    def setUp(self):
        self.vl = ViewLibrary(self, "harbour")
        self.gather_path = gather.file_in(self.vl.home.data)
        self.held = 0

    def folder(self, name, *taken):
        """A library folder holding a photo taken at each of `taken` ("2026:11:22 15:00:00")."""
        for n, at in enumerate(taken):
            self.vl.photo(name, "p%d.jpg" % n, at)
        return paths.stored(os.path.join(self.vl.pictures, name))

    def gathering(self, folder, start, end):
        return gather.write(self.gather_path, lambda conn: gather.add_gathering(
            conn, self.vl.library.file_key, folder, instant(start), instant(end), ZONE, ("drop",), ADMIN, AT))

    def senders(self, gathering_id, *names):
        return gather.write(self.gather_path, lambda conn: [
            gather.add_contributor(conn, gathering_id, name, "drop", AT) for name in names])

    def sent(self, gathering_id, sender, *taken, kind="photo"):
        """Candidates from `sender`, one taken at each of `taken` (local, None: undated). Their ids."""
        def add(conn):
            ids = []
            for at in taken:
                self.held += 1
                ids.append(gather.add_candidate(conn, gathering_id, sender, "drop", "held-%d" % self.held,
                                                "%064x" % self.held, 1000, kind, AT,
                                                taken_at=None if at is None else instant(at)))
            return ids
        return gather.write(self.gather_path, add)

    def backfill(self):
        """A backfill (a gathering of no folder) of November and December."""
        return self.gathering(None, "2026-11-01 00:00", "2026-12-31 23:59")

    def suggestions(self, gathering_id):
        return gather_clusters.suggest(self.vl.library, self.gather_path, gathering_id)["suggestions"]


class AWedding(Gathering):
    def setUp(self):
        super().setUp()
        self.wedding = self.folder("2026-11-22 Wedding", "2026:11:22 15:30:00", "2026:11:22 22:45:00")
        self.id = self.backfill()
        self.guests = self.senders(self.id, "Marisol Venn", "Tobiah Crane", "Odile Farrow")

    def test_an_afternoon_from_three_guests_is_one_new_folder(self):
        first, second, third = self.guests
        brunch = []
        # 2:10 to 5:40 PM the next day, a pause of under two hours in it; 18 photos and 3 videos among three guests.
        minutes = [10 * n for n in range(18)] + [200, 205, 210]
        for n, minute in enumerate(minutes):
            at = (datetime.datetime(2026, 11, 23, 14, 10) + datetime.timedelta(minutes=minute)).strftime("%Y-%m-%d %H:%M")
            brunch += self.sent(self.id, self.guests[n % 3], at, kind="video" if n >= 18 else "photo")
        self.sent(self.id, first, "2026-11-22 16:00", "2026-11-22 21:00")      # five hours apart: two runs too small
        self.sent(self.id, second, None, None)                                  # undated: never clustered
        settled = self.sent(self.id, third, "2026-11-23 15:00", "2026-11-23 15:05", "2026-11-23 15:15")
        # Approved is still to be filed: clustered. Rejected, imported and a duplicate are settled: never.
        gather.write(self.gather_path, lambda conn: conn.executemany(
            "UPDATE candidates SET status = ? WHERE id = ?",
            [(gather.APPROVED, brunch[4])] + list(zip((gather.REJECTED, gather.IMPORTED, gather.DUPLICATE), settled))))

        found = self.suggestions(self.id)

        self.assertEqual(1, len(found), found)
        offered = found[0]
        self.assertEqual("Nov 23, 2:10 to 5:40 PM: 18 photos, 3 videos, from 3 people. Create folder?", offered["sentence"])
        self.assertEqual(brunch, offered["candidates"],
                         "a settled, undated or lone candidate was clustered, or an approved one was not")
        self.assertEqual((18, 3, 3, None, None), (offered["photos"], offered["videos"], offered["people"],
                                                  offered["folder"], offered["folder_name"]))
        self.assertEqual((instant("2026-11-23 14:10"), instant("2026-11-23 17:40")), (offered["first"], offered["last"]))

    def test_seven_photos_from_one_person_are_offered_nothing_and_eight_across_a_pause_of_1_h_55_are_one_folder(self):
        self.sent(self.id, self.guests[0], *("2026-11-23 1%d:00" % n for n in range(7)))
        self.assertEqual([], self.suggestions(self.id), "7 items from one person were offered a folder")
        self.sent(self.id, self.guests[1], "2026-11-25 09:00", "2026-11-25 09:10", "2026-11-25 09:20", "2026-11-25 09:30")
        self.sent(self.id, self.guests[1], "2026-11-25 11:25", "2026-11-25 11:35", "2026-11-25 11:45", "2026-11-25 11:55")
        self.assertEqual(["Nov 25, 9:00 to 11:55 AM: 8 photos, from 1 person. Create folder?"],
                         [each["sentence"] for each in self.suggestions(self.id)],
                         "a pause of 1 h 55 split a cluster")

    def test_one_person_sending_by_drop_and_by_google_is_one_person_and_three_items_are_offered_nothing(self):
        by_drop, by_google = gather.write(self.gather_path, lambda conn: [
            gather.add_contributor(conn, self.id, "Wren Halloway", source, AT, person_id=7)
            for source in ("drop", "google_picker")])
        self.sent(self.id, by_drop, "2026-11-24 09:00", "2026-11-24 09:20")
        self.sent(self.id, by_google, "2026-11-24 09:40")
        self.assertEqual([], self.suggestions(self.id), "one person's two ways in were counted as two people")

    def test_two_people_make_a_cluster_of_a_few_and_a_long_pause_makes_two(self):
        self.sent(self.id, self.guests[0], "2026-11-24 09:00", "2026-11-24 09:20")
        self.sent(self.id, self.guests[1], "2026-11-24 09:40")
        self.sent(self.id, self.guests[1], "2026-11-24 11:41")     # more than two hours after: a run of its own, too small
        found = self.suggestions(self.id)
        self.assertEqual(["Nov 24, 9:00 to 9:40 AM: 3 photos, from 2 people. Create folder?"],
                         [each["sentence"] for each in found])

    def test_a_new_folder_is_offered_in_the_librarys_first_root(self):
        """Save of a backfill in a library with two roots: the afternoon matching no folder is offered a new one made in
        the first root; an afternoon inside the wedding's folder names no parent."""
        second = os.path.join(self.vl.home.root, "harbour", "Elsewhere")
        settings.change(self.vl.library, {"library.roots": "\n".join([self.vl.pictures, second])})
        self.sent(self.id, self.guests[0], *("2026-11-25 1%d:00" % n for n in range(8)))
        self.sent(self.id, self.guests[1], *("2026-11-22 16:%02d" % (5 * n) for n in range(8)))

        new, filed = sorted(self.suggestions(self.id), key=lambda s: s["folder"] is not None)

        self.assertEqual(os.path.normcase(os.path.normpath(self.vl.pictures)),
                         os.path.normcase(os.path.normpath(new["parent"] or "")), "a new folder is made in the first root")
        self.assertEqual((None, None), (filed["new_name"], filed["parent"]))

    def test_a_gathering_of_the_wedding_s_folder_is_offered_none(self):
        """Its brunch, out of its dates, is kept or rejected under Outside the dates, never offered a folder."""
        event = self.gathering(self.wedding, "2026-11-22 15:00", "2026-11-22 23:00")
        guest, other = self.senders(event, "Marisol Venn", "Tobiah Crane")
        self.sent(event, guest, *("2026-11-23 1%d:00" % n for n in range(8)))
        self.sent(event, other, "2026-11-23 10:30", "2026-11-22 18:00")
        self.assertEqual([], self.suggestions(event), "an event's photos out of its dates were offered a folder")

    def test_another_librarys_gathering_or_one_gone_is_not_found(self):
        other = ViewLibrary(self, "lighthouse", home=self.vl.home)
        with self.assertRaises(NotFound):   # the same answer as every gather route's (gatherings.owned)
            gather_clusters.suggest(other.library, self.gather_path, self.id)
        with self.assertRaises(NotFound):
            gather_clusters.suggest(self.vl.library, self.gather_path, self.id + 1)


class AnExistingFolder(Gathering):
    def test_a_cluster_inside_a_folders_dates_is_offered_to_that_folder_the_narrowest_of_an_events_shape(self):
        self.folder("Phone 2026", "2026:01:03 10:00:00", "2026:12:01 10:00:00")          # a year: never offered
        self.folder("2026-11-22 Wedding weekend", "2026:11:22 12:00:00", "2026:11:23 20:00:00")
        # Both overlap the cluster's times (none apart): the narrower is offered.
        brunch = self.folder("2026-11-23 Brunch", "2026:11:23 10:00:00", "2026:11:23 14:00:00")
        gathering_id = self.backfill()
        guest, = self.senders(gathering_id, "Marisol Venn")
        self.sent(gathering_id, guest, *("2026-11-23 %d:00" % hour for hour in range(13, 21)))   # 1 to 8 PM: 8 photos
        self.sent(gathering_id, guest, *("2026-12-20 1%d:00" % n for n in range(8)))           # only the year's folder

        statements = []
        opened = gather_clusters.library_view.opened

        def traced(library):
            conn = opened(library)
            conn.set_trace_callback(statements.append)
            return conn
        with mock.patch.object(gather_clusters.library_view, "opened", traced):
            found = self.suggestions(gathering_id)

        self.assertEqual(["Nov 23, 1:00 to 8:00 PM: 8 photos, from 1 person. Add to 2026-11-23 Brunch?",
                          "Dec 20, 10:00 AM to 5:00 PM: 8 photos, from 1 person. Create folder?"],
                         [each["sentence"] for each in found])
        self.assertEqual((paths.key(brunch), "2026-11-23 Brunch"), (paths.key(found[0]["folder"]), found[0]["folder_name"]))
        self.assertIsNone(found[1]["folder"])
        # The folders of every cluster are read once, by the date index and the folder index, never a scan of photos.
        reads = [s for s in statements if s.lstrip().upper().startswith("SELECT") and "photo_folder" in s]
        self.assertEqual(1, len(reads), reads)
        conn = db.connect(db.readonly_uri(self.vl.path), uri=True)
        self.addCleanup(conn.close)
        plan = "\n".join(row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + reads[0]))
        self.assertIn("idx_photos_taken", plan)
        self.assertIn("idx_photo_folder_folder", plan)
        self.assertNotRegex(plan, r"SCAN (p|p2|photos)\b")


    def test_a_folder_of_three_days_is_offered_and_one_of_four_is_not(self):
        self.folder("2026-11-01 Long weekend", "2026:11:01 09:00:00", "2026:11:03 18:00:00")
        self.folder("2026-11-10 Four days away", "2026:11:10 09:00:00", "2026:11:13 18:00:00")
        gathering_id = self.backfill()
        guest, = self.senders(gathering_id, "Marisol Venn")
        self.sent(gathering_id, guest, *("2026-11-02 1%d:00" % n for n in range(8)))
        self.sent(gathering_id, guest, *("2026-11-11 1%d:00" % n for n in range(8)))
        self.assertEqual(["2026-11-01 Long weekend", None],
                         [each["folder_name"] for each in self.suggestions(gathering_id)])

    def test_of_two_folders_of_the_cluster_s_day_the_one_taken_nearest_its_times_is_offered(self):
        self.folder("2026-11-28 Morning swim", "2026:11:28 08:00:00", "2026:11:28 10:00:00")       # made first
        self.folder("2026-11-28 Evening party", "2026:11:28 18:00:00", "2026:11:28 22:00:00")
        gathering_id = self.backfill()
        guest, = self.senders(gathering_id, "Marisol Venn")
        self.sent(gathering_id, guest, *("2026-11-28 %d:00" % hour for hour in range(16, 24)))   # 4 to 11 PM
        self.sent(gathering_id, guest, *("2026-11-28 07:%02d" % (5 * n) for n in range(8)))      # 7:00 to 7:35 AM
        self.assertEqual(["2026-11-28 Morning swim", "2026-11-28 Evening party"],
                         [each["folder_name"] for each in self.suggestions(gathering_id)],
                         "a cluster is not offered the folder of its day taken nearest its own times")

class AYearLongBackfill(Gathering):
    def test_sixty_thousand_candidates_are_one_cluster_per_event_like_day_in_one_pass(self):
        self.folder("2025-03-08 Kite day", "2025:03:08 09:00:00", "2025:03:08 19:00:00")
        gathering_id = self.gathering(None, "2025-01-01 00:00", "2025-12-31 23:59")
        mine, theirs = self.senders(gathering_id, "Odile Farrow", "Tobiah Crane")
        saturdays = [datetime.datetime(2025, 1, 4, 14, 0) + datetime.timedelta(weeks=n) for n in range(52)]
        rows = []
        for day in saturdays:           # 1,100 items from 2 to about 8 PM, from both
            rows += [(day + datetime.timedelta(seconds=20 * n), (mine, theirs)[n % 2]) for n in range(1100)]
        lonely = datetime.datetime(2025, 1, 1, 1, 0)
        while len(rows) < 60000:        # one photo every two and a half hours on the other days: never a cluster
            if lonely.weekday() != 5:
                rows.append((lonely, mine))
            lonely += datetime.timedelta(minutes=150)

        def add(conn):
            for n, (at, sender) in enumerate(rows):
                gather.add_candidate(conn, gathering_id, sender, "onedrive", "held-%d" % n, "%064x" % n, 1000, "photo",
                                     AT, taken_at=_utc(at))
        gather.write(self.gather_path, add)

        started = time.perf_counter()
        found = self.suggestions(gathering_id)
        took = time.perf_counter() - started

        self.assertEqual(52, len(found))
        self.assertEqual(51, sum(each["sentence"].endswith("from 2 people. Create folder?") for each in found))
        self.assertEqual(["Jan 4, 2:00 to 8:06 PM: 1100 photos, from 2 people. Create folder?",
                          "Mar 8, 2:00 to 8:06 PM: 1100 photos, from 2 people. Add to 2025-03-08 Kite day?"],
                         [found[0]["sentence"], found[9]["sentence"]])
        self.assertEqual(52 * 1100, sum(len(each["candidates"]) for each in found))
        self.assertLess(took, 5.0, "60,000 candidates took %.1f s" % took)


def _utc(local):
    """A naive Chicago time to the gather file's UTC instant, to the second."""
    return local.replace(tzinfo=zoneinfo.ZoneInfo(ZONE)).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    unittest.main()
