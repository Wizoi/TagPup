"""An event gathering is kept in the home's gather file (tagpup.store.gather; docs/plans/event-gathering.md, F1).

What the owner lives through before any page exists: the first gathering they make makes the file, whole, in a folder
of its own the library picker never offers; until then, and whenever the file is gone, cannot be read or was left by a
newer TagPup, a look at the gatherings is refused with a sentence, never answered "none"; a first write cut off part
way leaves no schema behind, and the next one makes it; two makers at once (the server and a CLI run, two tabs) make it
once and both their gatherings land; a file of an older version is brought up by its first look, its rows kept. And the
rules the schema itself holds for wave 2: a service's item once per gathering, source and account; a connected account
names whose it is once; a photo has at most one photographer; a list of accounts never reads their tokens.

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

AT = "2026-12-15T09:30:00Z"
LIBRARY = "photo_index.db"
FOLDER = "@Pictures/2026/2026-11-22 Harbour picnic"
ADMIN = 1


def a_gathering(conn, folder=FOLDER):
    return gather.add_gathering(conn, LIBRARY, folder, "2026-11-22T14:00:00Z", "2026-11-22T23:00:00Z",
                                "America/Toronto", ("drop", "google_picker"), ADMIN, AT)


def a_sender(conn, gathering_id, name="Marisol Venn"):
    return gather.add_contributor(conn, gathering_id, name, "drop", AT)


class GatherFileCase(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.path = gather.file_in(self.home.data)

    def make(self, work=a_gathering):
        return gather.write(self.path, work, make=True)

    def version(self):
        return db.read_with_connection(self.path, lambda cur: cur.execute("PRAGMA user_version").fetchone()[0])


class TheFileIsMadeByTheFirstGathering(GatherFileCase):
    def test_a_look_before_the_first_gathering_is_refused_never_empty(self):
        with self.assertRaises(Unavailable) as said:
            gather.read(self.path, lambda cur: gather.gatherings_of(cur, LIBRARY, FOLDER))
        self.assertIn("gather file is not there", str(said.exception))
        with self.assertRaises(Unavailable):
            gather.write(self.path, lambda conn: a_sender(conn, 1))
        self.assertFalse(os.path.exists(os.path.dirname(self.path)), "a write that is not the making makes nothing")

    def test_the_first_gathering_makes_the_file_whole_in_a_folder_of_its_own(self):
        gathering_id = self.make()
        self.assertEqual(os.path.join(self.home.data, "gather", "gather.db"), self.path)
        self.assertEqual(gather.SCHEMA_VERSION, self.version())
        found = gather.read(self.path, lambda cur: gather.gatherings_of(cur, LIBRARY, FOLDER))
        self.assertEqual([(gathering_id, "2026-11-22T14:00:00Z", "2026-11-22T23:00:00Z", "America/Toronto")], found)
        sources = gather.read(self.path, lambda cur: cur.execute(
            "SELECT source FROM gathering_sources WHERE gathering_id = ? ORDER BY source", (gathering_id,)).fetchall())
        self.assertEqual([("drop",), ("google_picker",)], sources)

    def test_a_first_write_cut_off_part_way_leaves_no_schema_and_the_next_makes_it(self):
        def cut_off(conn):
            a_gathering(conn)
            raise RuntimeError("the process ended here")
        with self.assertRaises(RuntimeError):
            self.make(cut_off)
        self.assertEqual(0, self.version(), "the version is set only with the whole schema")
        with self.assertRaises(Unavailable):
            gather.read(self.path, lambda cur: gather.gatherings_of(cur, LIBRARY, FOLDER))
        gathering_id = self.make()
        self.assertEqual([gathering_id], [row[0] for row in gather.read(
            self.path, lambda cur: gather.gatherings_of(cur, LIBRARY, FOLDER))])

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
        count = gather.read(self.path, lambda cur: cur.execute("SELECT COUNT(*) FROM gatherings").fetchone()[0])
        self.assertEqual(2, count)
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
            gather.read(self.path, lambda cur: gather.gatherings_of(cur, LIBRARY, FOLDER))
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
        # Now newer than the code: refused by a look and a write, and left as it is.
        with self.assertRaises(Unavailable) as said:
            gather.read(self.path, lambda cur: gather.gatherings_of(cur, LIBRARY, FOLDER))
        self.assertIn("is of version %d" % (gather.SCHEMA_VERSION + 1), str(said.exception))
        with self.assertRaises(Unavailable):
            gather.write(self.path, a_gathering)
        self.assertEqual(gather.SCHEMA_VERSION + 1, self.version())


class TheRulesTheSchemaHolds(GatherFileCase):
    def setUp(self):
        super().setUp()
        self.gathering_id = self.make()
        self.sender = gather.write(self.path, lambda conn: a_sender(conn, self.gathering_id))

    def candidate(self, gathering_id=None, remote_id=None, account_id=0, sha="ab" * 32):
        return gather.write(self.path, lambda conn: gather.add_candidate(
            conn, gathering_id or self.gathering_id, self.sender, "google_picker", "held-1.jpg", sha, 2_400_000,
            "photo", AT, remote_id=remote_id, account_id=account_id))

    def test_a_services_item_is_once_a_gathering_source_and_account(self):
        self.candidate(remote_id="item-7", account_id=3)
        with self.assertRaises(sqlite3.IntegrityError):
            self.candidate(remote_id="item-7", account_id=3)
        self.candidate(remote_id="item-7", account_id=4)    # the same id at another account is another item
        other = gather.write(self.path, lambda conn: a_gathering(conn, FOLDER + " (evening)"))
        self.candidate(gathering_id=other, remote_id="item-7", account_id=3)
        self.candidate()                                    # a drop has no remote id: never one of these
        self.candidate()
        pending = gather.read(self.path, lambda cur: gather.queue(cur, self.gathering_id))
        self.assertEqual(4, len(pending))

    def test_a_connected_account_names_whose_it_is_once(self):
        def account(for_person_id, for_name):
            return lambda conn: conn.execute(
                "INSERT INTO connected_accounts (owner_person_id, for_person_id, for_name, service, account_name, token,"
                " created_at) VALUES (?, ?, ?, 'google', 'rowan.example@gmail.example', ?, ?)",
                (ADMIN, for_person_id, for_name, b"sealed", AT)).lastrowid
        gather.write(self.path, account(ADMIN, None))
        gather.write(self.path, account(None, "Rowan Thackeray"))
        gather.write(self.path, account(ADMIN, None))       # several of one service a person
        for both_or_neither in ((ADMIN, "Rowan Thackeray"), (None, None)):
            with self.assertRaises(sqlite3.IntegrityError):
                gather.write(self.path, account(*both_or_neither))
        listed = gather.read(self.path, lambda cur: cur.execute(
            "SELECT %s FROM connected_accounts WHERE owner_person_id = ?" % gather.ACCOUNT_COLUMNS, (ADMIN,)).fetchall())
        self.assertEqual(3, len(listed))
        self.assertNotIn("token", gather.ACCOUNT_COLUMNS)
        self.assertEqual({gather.CONNECTED}, {row[6] for row in listed})

    def test_a_photo_has_every_sender_and_at_most_one_photographer(self):
        cousin = gather.write(self.path, lambda conn: a_sender(conn, self.gathering_id, "Tobias Wren"))

        def sent(contributor_id, photographer):
            return lambda conn: conn.execute(
                "INSERT INTO provenance (library, photo_id, document_id, gathering_id, contributor_id, source,"
                " original_name, received_at, photographer) VALUES (?, 412, 'xmp.did:4a1f', ?, ?, 'drop', 'IMG_2210.JPG',"
                " ?, ?)", (LIBRARY, self.gathering_id, contributor_id, AT, photographer))
        gather.write(self.path, sent(self.sender, 1))
        gather.write(self.path, sent(cousin, 0))
        with self.assertRaises(sqlite3.IntegrityError):
            gather.write(self.path, sent(cousin, 1))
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
