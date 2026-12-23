"""An event gathering is kept in the home's gather file (tagpup.store.gather; docs/plans/event-gathering.md, F1).

What the owner lives through before any page exists: a look before anything was gathered answers nothing gathered yet;
the first write of any kind makes the file, whole, in a folder of its own the library picker never offers; a file that
cannot be read, or was left by a newer TagPup, is refused with a sentence; a first write cut off part way leaves no
schema and no row behind, and the next write makes the file whole; two makers at once (the server and a CLI run, two
tabs) make it once and both their gatherings land; a file of an older version is brought up by its first look, its rows
kept. And the rules the schema holds for wave 2: a backfill gathering of no folder; a service's item once per
gathering, source and account; a connected account names whose it is once and is connected once while not removed; a
source goes on from one cursor; a photo has at most one photographer; out of the window is read against the window as
it is now; the queue reads in its index's order; a list of accounts never reads their tokens.

Each test runs in a home of its own. Fictional names only.
"""
import os
import sqlite3
import sys
import threading
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.core import library  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.store import db, gather, home_file  # noqa: E402
from tagpup.store import gather_review as review  # noqa: E402

AT = "2026-12-15T09:30:00Z"
LIBRARY = "photo_index.db"
FOLDER = "@Pictures/2026/2026-11-22 Harbour picnic"
ADMIN = 1


def a_gathering(conn, folder=FOLDER):
    return gather.add_gathering(conn, LIBRARY, folder, "2026-11-22T14:00:00Z", "2026-11-22T23:00:00Z",
                                "America/Toronto", ("drop", "google_picker"), ADMIN, AT)


def an_older_gathering(conn, folder=FOLDER):
    """a_gathering in a file of version 1 to 3, as the code of those versions wrote it: no planned folder (version 4's)."""
    gathering_id = conn.execute(
        "INSERT INTO gatherings (library, folder, window_start, window_end, zone, created_by, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (LIBRARY, folder, "2026-11-22T14:00:00Z", "2026-11-22T23:00:00Z",
                                             "America/Toronto", ADMIN, AT, AT)).lastrowid
    conn.executemany("INSERT INTO gathering_sources (gathering_id, source) VALUES (?, ?)",
                     [(gathering_id, source) for source in ("drop", "google_picker")])
    return gathering_id


def a_sender(conn, gathering_id, name="Marisol Venn"):
    return gather.add_contributor(conn, gathering_id, name, "drop", AT)


def the_gatherings(cur):
    return gather.gatherings_of(cur, LIBRARY, FOLDER)


class GatherFileCase(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.path = gather.file_in(self.home.data)

    def make(self, work=a_gathering):
        return gather.write(self.path, work)

    def version(self):
        return db.read_with_connection(self.path, lambda cur: cur.execute("PRAGMA user_version").fetchone()[0])

    def count(self, table):
        return gather.read(self.path, lambda cur: cur.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0])


class TheFileIsMadeByItsFirstWrite(GatherFileCase):
    def test_a_look_before_anything_was_gathered_answers_nothing_gathered_yet(self):
        self.assertEqual([], gather.read(self.path, the_gatherings, nothing=[]))
        self.assertFalse(os.path.exists(os.path.dirname(self.path)), "a look makes nothing")

    def test_the_first_write_of_any_kind_makes_the_file_whole_in_a_folder_of_its_own(self):
        self.make(lambda conn: conn.execute(
            "INSERT INTO source_cursors (source, account_id, cursor, updated_at) VALUES ('onedrive', 4, 'delta-1', ?)",
            (AT,)))
        self.assertEqual(os.path.join(self.home.data, "gather", "gather.db"), self.path)
        self.assertEqual(gather.SCHEMA_VERSION, self.version())
        gathering_id = self.make()
        found = gather.read(self.path, the_gatherings)
        self.assertEqual([(gathering_id, "2026-11-22T14:00:00Z", "2026-11-22T23:00:00Z", "America/Toronto")], found)
        sources = gather.read(self.path, lambda cur: cur.execute(
            "SELECT source FROM gathering_sources WHERE gathering_id = ? ORDER BY source", (gathering_id,)).fetchall())
        self.assertEqual([("drop",), ("google_picker",)], sources)

    def test_a_first_write_cut_off_part_way_leaves_nothing_and_the_next_write_makes_it_whole(self):
        def cut_off(conn):
            a_sender(conn, a_gathering(conn))
            raise RuntimeError("the process ended here")
        with self.assertRaises(RuntimeError):
            self.make(cut_off)
        self.assertEqual(0, self.version(), "the version is set only with the whole schema")
        self.assertEqual([], gather.read(self.path, the_gatherings, nothing=[]))
        self.make(lambda conn: a_sender(conn, 7))          # a write of another kind makes it whole as well
        self.assertEqual(gather.SCHEMA_VERSION, self.version())
        self.assertEqual((0, 1), (self.count("gatherings"), self.count("contributors")),
                         "nothing of the write cut off is left: no orphan")

    def test_two_makers_at_once_make_it_once_and_both_gatherings_land(self):
        start, made, failed = threading.Barrier(2), [], []

        def maker(folder):
            start.wait()
            try:
                made.append(self.make(lambda conn: a_gathering(conn, folder)))
            except Exception as error:  # noqa: BLE001 -- the test reports what a maker raised
                failed.append(error)
        threads = [threading.Thread(target=maker, args=(FOLDER + suffix,)) for suffix in (" (day one)", " (day two)")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([], failed)
        self.assertEqual(2, self.count("gatherings"))
        self.assertEqual(2, len(set(made)))

    def test_the_library_picker_never_offers_it(self):
        self.make()
        offered = library.picker_names(os.listdir(self.home.data), test_mode=False)
        self.assertNotIn("gather", offered)
        self.assertEqual(library.picker_names([], test_mode=False), offered)


class AFileItCannotTrust(GatherFileCase):
    def test_a_file_that_is_not_a_database_is_refused_by_a_look_and_a_write(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "wb") as handle:
            handle.write(b"not a database at all, " * 100)
        with self.assertRaises(Unavailable):
            gather.read(self.path, the_gatherings, nothing=[])
        with self.assertRaises(Unavailable):
            self.make()

    def test_an_older_file_is_brought_up_by_its_first_look_and_keeps_its_rows(self):
        gathering_id = self.make()
        gather.write(self.path, lambda conn: a_sender(conn, gathering_id))
        later = home_file.HomeFile("The gather file", gather._TABLES, gather.SCHEMA_VERSION + 1,
                                   {gather.SCHEMA_VERSION + 1: ("ALTER TABLE candidates ADD COLUMN note TEXT",)})
        with mock.patch.object(gather, "_FILE", later):
            senders = gather.read(self.path, lambda cur: cur.execute(
                "SELECT display_name FROM contributors WHERE gathering_id = ?", (gathering_id,)).fetchall())
        self.assertEqual([("Marisol Venn",)], senders)
        self.assertEqual(gather.SCHEMA_VERSION + 1, self.version())
        # Now newer than the code: refused by a look and a write, never answered empty, and left as it is.
        with self.assertRaises(Unavailable) as said:
            gather.read(self.path, the_gatherings, nothing=[])
        self.assertIn("is of version %d" % (gather.SCHEMA_VERSION + 1), str(said.exception))
        with self.assertRaises(Unavailable):
            gather.write(self.path, a_gathering)
        self.assertEqual(gather.SCHEMA_VERSION + 1, self.version())


    def test_the_version_one_file_the_owner_has_reaches_version_two_with_every_row_kept(self):
        """G4's install made the live file at version 1, holding connected accounts: made here as the v1 code made it
        (the CREATE statements before finished_at was added), with an account and a gathering, never the real file."""
        v1 = gather._TABLES[:gather._TABLES.index(gather._FINISHED[0])]
        home_file.HomeFile("The gather file", v1, 1, {}).write(self.path, lambda conn: None)
        self.assertEqual(1, self.version())

        def rows(conn):
            conn.execute(
                "INSERT INTO connected_accounts (owner_person_id, for_person_id, for_name, service, service_account_id,"
                " account_name, token, status, created_at) VALUES (?, NULL, 'Rowan Thackeray', 'google', 'g-1001',"
                " 'rowan.example@gmail.example', ?, 'connected', ?)", (ADMIN, b"sealed", AT))
            return an_older_gathering(conn)
        with mock.patch.object(gather, "_FILE", home_file.HomeFile("The gather file", v1, 1, {})):
            gathering_id = gather.write(self.path, rows)
            self.assertEqual(1, self.version())
        self.assertEqual(1, self.version())
        kept = gather.read(self.path, lambda cur: (
            cur.execute("SELECT id, finished_at, library, folder FROM gatherings").fetchall(),
            cur.execute("SELECT service_account_id, account_name, status, token FROM connected_accounts").fetchall()))
        self.assertEqual(gather.SCHEMA_VERSION, self.version(), "the first look brought it up")
        self.assertEqual(([(gathering_id, None, LIBRARY, FOLDER)],
                          [("g-1001", "rowan.example@gmail.example", "connected", b"sealed")]), kept)
        self.assertEqual(["drop", "google_picker"], gather.read(self.path, lambda cur: [
            row[0] for row in cur.execute("SELECT source FROM gathering_sources ORDER BY source")]))


    def test_the_version_five_file_the_owner_has_reaches_version_six_its_candidates_added_by_no_one(self):
        """The live file is at version 5 (counted read-only 2026-12-23, 905 candidates): made here as the v5 code made it,
        with two candidates, never the real file. Its first look adds candidates.added_by, NULL on each, nothing else
        changed."""
        v5 = home_file.HomeFile("The gather file", gather._TABLES[:gather._TABLES.index(gather._ADDED_BY[0])], 5, {})

        def rows(conn):
            gathering_id = a_gathering(conn)
            sender = a_sender(conn, gathering_id)
            for n in range(2):
                gather.add_candidate(conn, gathering_id, sender, "drop", "held-%d.jpg" % n, "%064d" % n, 100 + n, "photo", AT)
            return gathering_id
        with mock.patch.object(gather, "_FILE", v5):
            gathering_id = gather.write(self.path, rows)
            before = gather.read(self.path, lambda cur: cur.execute("SELECT * FROM candidates ORDER BY id").fetchall())
        self.assertEqual(5, self.version())
        after = gather.read(self.path, lambda cur: cur.execute("SELECT * FROM candidates ORDER BY id").fetchall())
        self.assertEqual(gather.SCHEMA_VERSION, self.version(), "the first look brought it up")
        self.assertEqual([row + (None,) for row in before], after, "each candidate as it was, added by no one")
        _total, queue = gather.read(self.path, lambda cur: review.candidates(cur, gathering_id))
        added = ("added_by_id", "added_by", "album")
        self.assertEqual([dict.fromkeys(added)] * 2, [{key: value for key, value in zip(review.CANDIDATE_KEYS, row)
                                                       if key in added} for row in queue])


class TheRulesTheSchemaHolds(GatherFileCase):
    def setUp(self):
        super().setUp()
        self.gathering_id = self.make()
        self.sender = gather.write(self.path, lambda conn: a_sender(conn, self.gathering_id))

    def candidate(self, gathering_id=None, remote_id=None, account_id=0, taken_at=None):
        return gather.write(self.path, lambda conn: gather.add_candidate(
            conn, gathering_id or self.gathering_id, self.sender, "google_picker", "held-1.jpg", "ab" * 32, 2_400_000,
            "photo", AT, remote_id=remote_id, account_id=account_id, taken_at=taken_at))

    def test_a_backfill_is_a_gathering_of_no_folder(self):
        backfill = gather.write(self.path, lambda conn: gather.add_gathering(
            conn, LIBRARY, None, "2009-01-01T00:00:00Z", "2016-12-31T23:59:59Z", "America/Toronto", ("onedrive",),
            ADMIN, AT))
        self.assertEqual([(None, "2009-01-01T00:00:00Z")], gather.read(self.path, lambda cur: cur.execute(
            "SELECT folder, window_start FROM gatherings WHERE id = ?", (backfill,)).fetchall()))
        self.assertEqual([self.gathering_id], [row[0] for row in gather.read(self.path, the_gatherings)])

    def test_a_services_item_is_once_a_gathering_source_and_account(self):
        self.candidate(remote_id="item-7", account_id=3)
        with self.assertRaises(sqlite3.IntegrityError):
            self.candidate(remote_id="item-7", account_id=3)
        self.candidate(remote_id="item-7", account_id=4)    # the same id at another account is another item
        other = gather.write(self.path, lambda conn: a_gathering(conn, FOLDER + " (evening)"))
        self.candidate(gathering_id=other, remote_id="item-7", account_id=3)
        self.candidate()                                    # a drop has no remote id: never one of these
        self.candidate()
        self.assertEqual(4, len(gather.read(self.path, lambda cur: gather.queue(cur, self.gathering_id))))

    def test_out_of_the_window_is_read_against_the_window_as_it_is_now(self):
        inside = self.candidate(taken_at="2026-11-22T15:10:00Z")
        later = self.candidate(taken_at="2026-11-23T10:00:00Z")
        undated = self.candidate()
        queued = gather.read(self.path, lambda cur: gather.queue(cur, self.gathering_id))
        self.assertEqual([(undated, 0), (inside, 0), (later, 1)], [(row[0], row[4]) for row in queued])
        gather.write(self.path, lambda conn: conn.execute(
            "UPDATE gatherings SET window_end = '2026-11-23T23:00:00Z' WHERE id = ?", (self.gathering_id,)))
        queued = gather.read(self.path, lambda cur: gather.queue(cur, self.gathering_id))
        self.assertEqual([0, 0, 0], [row[4] for row in queued], "a window widened takes the day after in")

    def test_the_queue_reads_in_its_index_order_with_no_sort_of_its_own(self):
        plan = gather.read(self.path, lambda cur: cur.execute(
            "EXPLAIN QUERY PLAN SELECT c.id, c.contributor_id, c.sha256, c.taken_at,"
            " COALESCE(c.taken_at < g.window_start OR c.taken_at > g.window_end, 0)"
            " FROM candidates c JOIN gatherings g ON g.id = c.gathering_id"
            " WHERE c.gathering_id = ? AND c.status = ? ORDER BY c.taken_at, c.id", (1, gather.PENDING)).fetchall())
        said = " | ".join(row[3] for row in plan)
        self.assertIn("candidates_queue", said)
        self.assertNotIn("TEMP B-TREE", said)

    def test_a_connected_account_names_whose_it_is_once_and_is_connected_once(self):
        def account(for_person_id, for_name, at_service="g-1001", status="connected"):
            return lambda conn: conn.execute(
                "INSERT INTO connected_accounts (owner_person_id, for_person_id, for_name, service, service_account_id,"
                " account_name, token, status, created_at) VALUES (?, ?, ?, 'google', ?, 'rowan.example@gmail.example',"
                " ?, ?, ?)", (ADMIN, for_person_id, for_name, at_service, b"sealed", status, AT)).lastrowid
        gather.write(self.path, account(ADMIN, None))
        gather.write(self.path, account(None, "Rowan Thackeray", "g-2002"))   # several of one service a person
        with self.assertRaises(sqlite3.IntegrityError):
            gather.write(self.path, account(ADMIN, None))                     # the same account connected again
        gather.write(self.path, account(ADMIN, None, "g-3003", "removed"))
        gather.write(self.path, account(ADMIN, None, "g-3003"))              # a removed one connected anew
        for both_or_neither in ((ADMIN, "Rowan Thackeray"), (None, None)):
            with self.assertRaises(sqlite3.IntegrityError):
                gather.write(self.path, account(*both_or_neither, "g-4004"))
        listed = gather.read(self.path, lambda cur: cur.execute(
            "SELECT %s FROM connected_accounts WHERE owner_person_id = ?" % gather.ACCOUNT_COLUMNS, (ADMIN,)).fetchall())
        self.assertEqual(4, len(listed))
        self.assertNotIn("token", gather.ACCOUNT_COLUMNS)

    def test_the_version_two_file_the_owner_has_reaches_version_three_with_its_sources_kept_by_place(self):
        """The live file is at version 2 (holding connected accounts, no source yet, counted read-only 2026-12-16): made
        here as the v2 code made it, with an account, a gathering and a Picker and a OneDrive source, never the real
        file. Version 3 keys a source by its place too: the OneDrive one's is its cursor's folder."""
        v2 = gather._TABLES[:gather._TABLES.index(gather._PLACES[0])]
        older = home_file.HomeFile("The gather file", v2, 2, {})
        self.path = os.path.join(os.path.dirname(self.path), "older", gather.FILE)   # this case's own, made at v2

        def rows(conn):
            conn.execute(
                "INSERT INTO connected_accounts (owner_person_id, for_person_id, for_name, service, service_account_id,"
                " account_name, token, status, created_at) VALUES (?, NULL, 'Rowan Thackeray', 'microsoft', 'm-1001',"
                " 'rowan.example@outlook.example', ?, 'connected', ?)", (ADMIN, b"sealed", AT))
            gathering_id = an_older_gathering(conn)
            for source, cursor in (("google_picker", '{"session": "s-1"}'), ("onedrive", '{"folder": "AAAA!7"}')):
                conn.execute("INSERT INTO source_cursors (source, gathering_id, account_id, cursor, updated_at)"
                             " VALUES (?, ?, 1, ?, ?)", (source, gathering_id, cursor, AT))
            return gathering_id
        with mock.patch.object(gather, "_FILE", older):
            gathering_id = gather.write(self.path, rows)
        self.assertEqual(2, self.version())
        kept = gather.read(self.path, lambda cur: (
            cur.execute("SELECT source, gathering_id, account_id, place, cursor FROM source_cursors"
                        " ORDER BY source").fetchall(),
            cur.execute("SELECT service_account_id, token FROM connected_accounts").fetchall()))
        self.assertEqual(gather.SCHEMA_VERSION, self.version(), "the first look brought it up")
        self.assertEqual(([("google_picker", gathering_id, 1, "", '{"session": "s-1"}'),
                           ("onedrive", gathering_id, 1, "AAAA!7", '{"folder": "AAAA!7"}')],
                          [("m-1001", b"sealed")]), kept)
        gather.write(self.path, lambda conn: review.put_source(conn, gathering_id, "onedrive", 1, {"folder": ""}, AT))
        self.assertEqual({("google_picker", 1, ""), ("onedrive", 1, ""), ("onedrive", 1, "AAAA!7")},
                         set(gather.read(self.path, lambda cur: review.sources(cur, gathering_id))),
                         "a Camera Roll by date beside the shared folder")

    def test_the_version_three_file_the_owner_has_reaches_version_four_none_cancelled_and_none_late(self):
        """The live file is at version 3 (3 gatherings, 2 finished, counted read-only 2026-12-18): made here as the v3
        code made it, a finished gathering and an open one with a candidate, never the real file. Version 4 adds a
        gathering's planned folder and cancelled_at and a candidate's late."""
        v3 = gather._TABLES[:gather._TABLES.index(gather._ENDS[0])]
        older = home_file.HomeFile("The gather file", v3, 3, {})
        self.path = os.path.join(os.path.dirname(self.path), "older", gather.FILE)   # this case's own, made at v3

        def rows(conn):
            finished, open_one = an_older_gathering(conn), an_older_gathering(conn, folder=None)
            conn.execute("UPDATE gatherings SET finished_at = ? WHERE id = ?", (AT, finished))
            gather.add_candidate(conn, open_one, a_sender(conn, open_one), "drop", "ab" * 32, "ab" * 32, 10, "photo", AT)
            return finished, open_one
        with mock.patch.object(gather, "_FILE", older):
            finished, open_one = gather.write(self.path, rows)
        self.assertEqual(3, self.version())
        kept = gather.read(self.path, lambda cur: (
            cur.execute("SELECT id, finished_at, cancelled_at, planned FROM gatherings ORDER BY id").fetchall(),
            cur.execute("SELECT gathering_id, status, late FROM candidates").fetchall()))
        self.assertEqual(gather.SCHEMA_VERSION, self.version(), "the first look brought it up")
        self.assertEqual(([(finished, AT, None, None), (open_one, None, None, None)], [(open_one, "pending", 0)]), kept)
        self.assertEqual("finished", gather.read(self.path, lambda cur: review.how_ended(cur, finished)))
        self.assertTrue(gather.write(self.path, lambda conn: review.finish(conn, open_one, AT, cancelled=True)))
        self.assertEqual("cancelled", gather.read(self.path, lambda cur: review.how_ended(cur, open_one)))

    def test_a_source_goes_on_from_one_cursor_a_gathering_or_an_account(self):
        def kept(gathering_id, account_id, cursor):
            return lambda conn: conn.execute(
                "INSERT INTO source_cursors (source, gathering_id, account_id, cursor, updated_at) VALUES (?, ?, ?, ?, ?)"
                " ON CONFLICT (source, gathering_id, account_id, place) DO UPDATE SET cursor = excluded.cursor",
                ("google_picker", gathering_id, account_id, cursor, AT))
        gather.write(self.path, kept(self.gathering_id, 3, "session-a"))
        gather.write(self.path, kept(self.gathering_id, 3, "session-b"))
        with self.assertRaises(sqlite3.IntegrityError):
            gather.write(self.path, kept(0, 0, "of nothing"))
        self.assertEqual([("session-b",)], gather.read(self.path, lambda cur: cur.execute(
            "SELECT cursor FROM source_cursors").fetchall()))

    def test_a_photo_has_every_sender_and_at_most_one_photographer(self):
        cousin = gather.write(self.path, lambda conn: a_sender(conn, self.gathering_id, "Tobias Wren"))

        def sent(contributor_id, photographer):
            return lambda conn: conn.execute(
                "INSERT INTO provenance (library, photo_id, gathering_id, contributor_id, source,"
                " original_name, received_at, photographer) VALUES (?, 412, ?, ?, 'drop', 'IMG_2210.JPG',"
                " ?, ?)", (LIBRARY, self.gathering_id, contributor_id, AT, photographer))
        gather.write(self.path, sent(self.sender, 1))
        gather.write(self.path, sent(cousin, 0))
        for wrong in (1, 2):    # a second photographer, and a flag that is neither
            with self.assertRaises(sqlite3.IntegrityError):
                gather.write(self.path, sent(cousin, wrong))
        senders = gather.read(self.path, lambda cur: cur.execute(
            "SELECT contributor_id, photographer FROM provenance WHERE library = ? AND photo_id = 412 ORDER BY id",
            (LIBRARY,)).fetchall())
        self.assertEqual([(self.sender, 1), (cousin, 0)], senders)

    def test_a_candidates_state_and_kind_are_the_ones_named(self):
        with self.assertRaises(sqlite3.IntegrityError):
            gather.write(self.path, lambda conn: gather.add_candidate(
                conn, self.gathering_id, self.sender, "drop", "held-2.gif", "cd" * 32, 10, "drawing", AT))
        candidate_id = self.candidate()
        with self.assertRaises(sqlite3.IntegrityError):
            gather.write(self.path, lambda conn: conn.execute(
                "UPDATE candidates SET status = 'maybe' WHERE id = ?", (candidate_id,)))


if __name__ == "__main__":
    unittest.main()
