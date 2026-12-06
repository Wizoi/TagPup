"""Setting a root on a library that holds rows, and removing it (scenario D7; docs/plans/set-roots-for-a-library.md,
DECISIONS 2026-12-03). A library made in the app holds native paths and no root; its owner sets one at the folder its
photos are in: a dry run first, then the change, then perhaps its undo from History.

How it fails, each a test: the dry run writes nothing; interrupted part-way (a crash once the change is written, before
its commit) the library is as it was and the map's entry for a root no library has is harmless, the next try sets it;
two clicks on Set (or two processes) set it once, the second told so; an index running in the library (any process's:
the library's job runs) refuses it, nothing written, instead of the index stopping for RootsChanged; two libraries
holding one folder share a root of one name and are refused a second name at its place; a later change of the converted
rows, or of a photo under the root since, refuses the undo until it is undone first. Roots nest as the owner's map has
them (one outer root, two inside it; the deeper root wins): the outer root set over rows under a place only the map keeps
takes them all; set on a library holding an inner root, it takes only the rows outside it; an inner root set over rows the
library holds under its outer root is refused with their count (moving rows between roots is not built). The journal
keeps each converted row's key and paths, never the text of its metadata (photo_index: 43 MB of it under its root): a set
or a removal recorded before, holding the text, undoes as one recorded now does. Fictional names; a home of the test's
own; rows as the indexer stores them (tests/roots_library.py).
"""
import json
import os
import sqlite3
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import photo_rows  # noqa: E402
import roots_library as rl  # noqa: E402
from test_file_journal import Crash, crash_at  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core.result import CONFLICT  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import db, derived, journal, roots_convert  # noqa: E402
from tagpup.store import job_runs as store_job_runs  # noqa: E402

WINDOWS = os.name == "nt"
#: What the journal and the runs keep of a change, and what is built again from the rows (the derived tables, the search
#: index's shadow tables among them, and their generations), beside the library's own rows.
BOOKKEEPING = ("changes", "change_rows", "job_runs", "generations")
#: How many variables one statement takes, lowered from this SQLite's 32,766 to the 999 of a build before 3.32, and the
#: photos that are more than it: photo_index's 60,086 under its root against 32,766, in a library made in a moment.
VARIABLES, MANY = 999, 1200


@unittest.skipUnless(WINDOWS, "spellings below are Windows paths")
class SettingARoot(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="set_root_")
        self.side = rl.Side(self.home, "harbour", real=2, bulk=3, outside=1)
        self.under = len(self.side.real) + len(self.side.rows_only)

    def set(self, apply=True, side=None, name=rl.NAME, location=None, busy=None, address=""):
        side = side or self.side
        return roots_service.set_root(side.library, name, location or side.pictures, rl.machine(), address=address,
                                      apply=apply, busy=busy)

    def state(self, side=None):
        held = (side or self.side).dump(leave_out=BOOKKEEPING)
        return json.dumps({table: rows for table, rows in held.items() if not table.startswith(derived.ALL)},
                          default=repr, sort_keys=True)

    def change_of(self, result):
        self.assertIsNone(result.refused, result.refused)
        return result.details["change"]

    def recorded(self, change):
        """{(table, column): (rows, bytes of their old and new values)} of what change `change` recorded."""
        return {(table, column): (rows, size) for table, column, rows, size in self.side.rows(
            "SELECT table_name, column_name, COUNT(*), SUM(COALESCE(LENGTH(old), 0) + COALESCE(LENGTH(new), 0))"
            " FROM change_rows WHERE change_id = ? GROUP BY table_name, column_name", (change,))}

    # ---- the owner's flow --------------------------------------------------------------------------------------------

    def test_a_dry_run_then_the_change_then_its_undo(self):
        before = self.state()
        dry = self.set(apply=False)
        self.assertIsNone(dry.refused, dry.refused)
        self.assertEqual(self.under, dry.details["converted"]["photos.path"])
        self.assertEqual(before, self.state(), "the dry run wrote")
        self.assertEqual({}, config.machine_roots(), "the dry run wrote the map")

        done = self.set()
        self.assertEqual(self.under, done.changed)
        held = self.side.raw_paths()
        self.assertEqual(self.under, len([p for p in held if p.startswith("@%s/" % rl.NAME)]))
        self.assertEqual(sorted(self.side.outside), sorted(p for p in held if not p.startswith("@")))
        self.assertEqual([], roots_service.check(self.side.library))
        self.assertIn(self.side.pictures, config.machine_roots()[rl.NAME])

        undone = journal_service.undo(self.side.library, self.change_of(done), apply=True)
        self.assertIsNone(undone.refused, undone.refused)
        self.assertEqual(before, self.state(), "the undo did not put the library back")
        self.assertIn(rl.NAME, config.machine_roots(), "the map keeps the root: a root no library has is harmless")

    def test_a_library_made_by_the_page_gets_the_root_walked_and_its_unindexed_folders_ignored(self):
        cleared = library_settings.change(self.side.library, {library_settings.ROOTS: ""}, apply=True)
        self.assertTrue(cleared.changed, cleared.message())
        rl.make_jpeg(os.path.join(self.side.pictures, "Unsorted", "IMG_9001.jpg"))
        done = self.set()
        self.assertEqual(1, done.details["ignored"])
        values = library_settings.of(self.side.library).values
        self.assertEqual(self.side.pictures, values[library_settings.ROOTS])
        self.assertIn(os.path.join(self.side.pictures, "Unsorted"), values[library_settings.IGNORED].split("\n"))
        self.assertEqual("@%s" % rl.NAME, self.side.rows(
            "SELECT value FROM settings WHERE key = ?", (library_settings.ROOTS,))[0][0])

    def test_removing_it_converts_back_and_its_undo_sets_it_again(self):
        """The root set at the folder sync walks already, then removed: the folder is walked still, its line native
        again, as before the set (a removal converts the line back and never takes it off)."""
        walked = self.side.rows("SELECT value FROM settings WHERE key = ?", (library_settings.ROOTS,))
        self.set(address=rl.ADDRESS)
        set_rows = sorted(self.side.raw_paths())
        removed = roots_service.remove_root(self.side.library, rl.NAME, apply=True)
        self.assertEqual(self.under, removed.changed)
        self.assertEqual([], [p for p in self.side.raw_paths() if p.startswith("@")])
        self.assertEqual([], self.side.library_roots())
        self.assertEqual([(self.side.pictures,)], walked)
        self.assertEqual(walked, self.side.rows("SELECT value FROM settings WHERE key = ?", (library_settings.ROOTS,)),
                         "set then remove is not the folders sync walked")
        self.assertIn(rl.NAME, config.machine_roots(), "another library may hold it; an undo needs it")
        undone = journal_service.undo(self.side.library, self.change_of(removed), apply=True)
        self.assertIsNone(undone.refused, undone.refused)
        self.assertEqual(set_rows, sorted(self.side.raw_paths()))
        self.assertEqual(rl.ADDRESS, self.side.library_roots()[0]["address"], "the share's address the set gave it")

    def test_a_set_and_a_removal_record_each_converted_row_by_its_paths_not_its_metadata_text(self):
        """photo_index holds 60,086 photos under its root, 43 MB of raw_metadata: a removal that recorded each one's text
        old and new would add about 100 MB to the journal. The owner sets the root, removes it, clicks Undo on the set
        (refused while the removal stands, nothing written), then undoes both in order. Each change recorded every
        converted row by its key -- its paths with their values, the metadata and the suggestion it respelled by their
        column and no text -- and the library is as it was."""
        before = self.state()
        first = self.change_of(self.set())
        removed = self.change_of(roots_service.remove_root(self.side.library, rl.NAME, apply=True))
        for change in (first, removed):
            with self.subTest(change=change):
                held = self.recorded(change)
                self.assertEqual((self.under, 0), held[("photos", "raw_metadata")], "a converted photo's text recorded")
                self.assertEqual((1, 0), held[("suggestions", "raw")], "a suggestion's text recorded")
                self.assertEqual(self.under, held[("photos", "path")][0])
                self.assertGreater(held[("photos", "path")][1], 0, "the paths are recorded with their values")
        both = self.state()
        because = "change %d (%s), applied after it" % (removed, roots_convert.REMOVE % rl.NAME)
        self.assertIn(because, journal_service.undo(self.side.library, first, apply=True).refused)
        self.assertEqual(both, self.state(), "a refused undo wrote")
        for change in (removed, first):
            rehearsed = journal_service.undo(self.side.library, change, apply=False)
            self.assertTrue(rehearsed.details["rehearsal"]["exact"], rehearsed.details["rehearsal"])
            self.assertIsNone(journal_service.undo(self.side.library, change, apply=True).refused)
        self.assertEqual(before, self.state())

    def test_a_set_and_a_removal_recorded_with_their_metadata_text_still_undo(self):
        """A set and a removal recorded before the journal left the text out (each photo's raw_metadata old and new):
        undone from History, each goes through and the library is as it was. Nothing rewrites the rows they hold."""
        before = self.state()
        with mock.patch.object(roots_convert, "_as_recorded", side_effect=list):
            first = self.change_of(self.set())
            set_rows = sorted(self.side.raw_paths())
            removed = self.change_of(roots_service.remove_root(self.side.library, rl.NAME, apply=True))
        for change in (first, removed):
            self.assertGreater(self.recorded(change)[("photos", "raw_metadata")][1], 0, "recorded as before")
        for change in (removed, first):
            rehearsed = journal_service.undo(self.side.library, change, apply=False)
            self.assertTrue(rehearsed.details["rehearsal"]["exact"], rehearsed.details["rehearsal"])
            self.assertIsNone(journal_service.undo(self.side.library, change, apply=True).refused)
            if change == removed:
                # The root's row is inserted again, at the time of the undo: its paths are the set's.
                self.assertEqual(set_rows, sorted(self.side.raw_paths()))
        self.assertEqual(before, self.state())

    # ---- how it fails ------------------------------------------------------------------------------------------------

    def test_a_crash_once_the_change_is_written_leaves_the_library_as_it_was_and_the_next_try_sets_it(self):
        before = self.state()
        with mock.patch.object(journal, "_reached", side_effect=crash_at("forward written")):
            with self.assertRaises(Crash):
                self.set()
        self.assertEqual(before, self.state())
        self.assertIn(rl.NAME, config.machine_roots(), "the map is written first")
        self.assertEqual([], roots_service.check(self.side.library), "a map entry for a root no library has")
        self.assertEqual(self.under, self.set().changed)

    def test_two_clicks_on_set_set_it_once(self):
        first, second = self.set(), self.set()
        self.assertEqual(self.under, first.changed)
        self.assertIn("has a root called %s already" % rl.NAME, second.refused)
        self.assertEqual(0, second.changed)
        self.assertEqual(1, len(self.side.rows("SELECT id FROM changes WHERE operation = ?",
                                               (roots_convert.SET % rl.NAME,))))

    def test_an_index_running_in_any_process_refuses_it_and_nothing_is_written(self):
        before = self.state()
        claim = store_job_runs.claim(self.side.db_path, "index", self.side.library.name, time.time())
        self.assertTrue(claim)
        refused = self.set()
        self.assertIn("index", refused.refused)
        self.assertEqual(CONFLICT, refused.refused_kind)
        self.assertEqual(before, self.state())
        self.assertEqual({}, config.machine_roots(), "refused before the map is written")
        told = self.set(busy=lambda: ["Suggest is queued"])
        self.assertIn("Suggest is queued", told.refused, "what the caller's process runs is said too")
        store_job_runs.finish(self.side.db_path, claim.run_id, "done", time.time(), {})
        self.assertEqual(self.under, self.set().changed)

    def test_two_libraries_holding_one_folder_share_a_root_of_one_name_and_not_two(self):
        other = rl.Side(self.home, "quay", real=2, bulk=3, outside=1, share=self.side)
        self.assertEqual(self.under, self.set().changed)
        clash = self.set(side=other, name="photos")
        self.assertIn("is listed under %r and under 'photos'" % rl.NAME, clash.refused, "the map's rule: check_locations")
        self.assertEqual([], [p for p in other.raw_paths() if p.startswith("@")])
        self.assertEqual(self.under, self.set(side=other).changed, "the same name: the map's place shared")

    def inner(self):
        """The two inner roots' places, folders of the side's Pictures folder, as the owner's map has them."""
        return {"parkrun": os.path.join(self.side.pictures, rl.FOLDERS[0]),
                "cross-country": os.path.join(self.side.pictures, rl.FOLDERS[1])}

    def held_under(self, place):
        return len([p for p in self.side.real + self.side.rows_only if p.startswith(place + os.sep)])

    def test_the_outer_root_set_over_rows_under_a_root_only_the_map_keeps_takes_them_all(self):
        """Another library holds the inner roots; this one, its rows native, takes the outer: every row under it is the
        outer root's, those under an inner root's place too (only this library's roots place its rows)."""
        for name, place in self.inner().items():
            self.assertTrue(rl.machine().add(name, place))
        done = self.set()
        self.assertEqual(self.under, done.changed)
        held = self.side.raw_paths()
        self.assertEqual(self.under, len([p for p in held if p.startswith("@%s/" % rl.NAME)]))
        self.assertEqual(sorted(self.side.outside), sorted(p for p in held if not p.startswith("@")))
        self.assertEqual([], roots_service.check(self.side.library))

    def test_the_outer_root_set_on_a_library_holding_an_inner_root_takes_only_the_rows_outside_it(self):
        """And its way back: undone from History, or removed, the outer gives back only its own rows, the inner root's
        left as they were; the inner's undo while the outer is set names the outer's change to undo first (its rows
        would be left native inside the outer's place)."""
        start = self.state()
        place = self.inner()["parkrun"]
        inner = self.set(name="parkrun", location=place)
        self.assertEqual(self.held_under(place), inner.changed)
        inner_rows = [p for p in self.side.raw_paths() if p.startswith("@parkrun/")]
        self.assertEqual(self.held_under(place), len(inner_rows))
        with_inner, with_inner_paths = self.state(), self.side.raw_paths()
        outer = self.set()
        self.assertIsNone(outer.refused, outer.refused)
        self.assertEqual(self.under - self.held_under(place), outer.changed)
        held = self.side.raw_paths()
        self.assertEqual(inner_rows, [p for p in held if p.startswith("@parkrun/")], "the inner root's rows changed")
        self.assertEqual(self.under - self.held_under(place), len([p for p in held if p.startswith("@%s/" % rl.NAME)]))
        self.assertEqual(sorted(self.side.outside), sorted(p for p in held if not p.startswith("@")))
        self.assertEqual(["parkrun", rl.NAME], sorted(each["name"] for each in self.side.library_roots()))
        self.assertEqual([], roots_service.check(self.side.library))

        first = journal_service.undo(self.side.library, self.change_of(inner), apply=True)
        self.assertIn("change %d (%s), applied after it" % (self.change_of(outer), roots_convert.SET % rl.NAME),
                      first.refused)
        undone = journal_service.undo(self.side.library, self.change_of(outer), apply=True)
        self.assertIsNone(undone.refused, undone.refused)
        self.assertEqual(with_inner, self.state(), "the outer's undo did not give back its rows alone")

        self.assertEqual(self.under - self.held_under(place), self.set().changed)
        removed = roots_service.remove_root(self.side.library, rl.NAME, apply=True)
        self.assertIsNone(removed.refused, removed.refused)
        self.assertEqual(self.under - self.held_under(place), removed.changed)
        self.assertEqual(with_inner_paths, self.side.raw_paths(), "the outer's removal did not give back its rows alone")
        self.assertEqual(["parkrun"], [each["name"] for each in self.side.library_roots()])

        last = journal_service.undo(self.side.library, self.change_of(inner), apply=True)
        self.assertIsNone(last.refused, last.refused)
        self.assertEqual(start, self.state())

    def test_an_inner_root_over_rows_the_library_holds_under_its_outer_root_is_refused_with_their_count(self):
        """They would be shadowed (the deeper root wins) and moving rows from one root to another is not built: refused
        with the count -- the photos' rows and the added folder's -- nothing written, the map not given the inner root."""
        self.set()
        before = self.state()
        place = self.inner()["parkrun"]
        folder = "@%s/%s" % (rl.NAME, rl.FOLDERS[0])
        added = [p for p in self.side.raw_paths("added_folders") if p == folder or p.startswith(folder + "/")]
        self.assertEqual(1, len(added))
        refused = self.set(name="parkrun", location=place)
        self.assertIn("%d row(s) held under another of the library's roots lie inside the place of the root parkrun"
                      % (self.held_under(place) + len(added)), refused.refused)
        self.assertEqual(before, self.state())
        self.assertNotIn("parkrun", config.machine_roots())
        self.assertEqual([rl.NAME], [each["name"] for each in self.side.library_roots()])

    def test_a_folder_that_is_not_there_is_refused(self):
        refused = self.set(location=os.path.join(self.side.base, "Not here"))
        self.assertIsNotNone(refused.refused)
        self.assertEqual({}, config.machine_roots())

    def test_a_later_change_of_its_rows_refuses_the_undo_until_it_is_undone(self):
        change = self.change_of(self.set())
        photo_id, path = [row for row in self.side.rows("SELECT id, path FROM photos ORDER BY id")
                          if row[1].startswith("@")][0]
        later = journal.apply(self.side.db_path, "a change of a photo's path", [
            journal.update("photos", (photo_id,), {"path": path}, {"path": path[:-4] + " (2).jpg"})])
        self.assertIn("changed the same rows", journal_service.refusals(self.side.library, [{"id": change}])[change])
        self.assertIsNotNone(journal_service.undo(self.side.library, change, apply=True).refused)
        self.assertIsNone(journal_service.undo(self.side.library, later.change_id, apply=True).refused)
        self.assertIsNone(journal_service.undo(self.side.library, change, apply=True).refused)

    def test_a_later_change_of_a_photo_indexed_under_it_since_refuses_the_undo(self):
        change = self.change_of(self.set())
        added = os.path.join(self.side.pictures, "2024 Regatta", "IMG_8001.jpg")
        conn = db.connect(self.side.db_path)
        try:
            photo_rows.add_read(conn, added, rl.read(added))
            conn.commit()
            photo_id, path = conn.execute("SELECT id, path FROM photos ORDER BY id DESC LIMIT 1").fetchone()
        finally:
            conn.close()
        journal.apply(self.side.db_path, "a change of a photo's path", [
            journal.update("photos", (photo_id,), {"path": path}, {"path": path[:-4] + " (2).jpg"})])
        why = journal_service.refusals(self.side.library, [{"id": change}])[change]
        self.assertIn("recorded photos under the root %s" % rl.NAME, why)
        self.assertIn("recorded photos under the root", journal_service.undo(self.side.library, change,
                                                                             apply=True).refused)

    def test_a_removal_refuses_the_undo_of_an_earlier_change_that_recorded_rows_of_its_root_until_it_is_undone(self):
        """While the root is set, a sync removes the row of a photo whose file is gone, a later change renames another
        photo's row, and a folder under it is ignored; then the root is removed, and the owner clicks Undo on the sync's
        removal in History.
        Undone after the removal, either would put back a row of a root the library no longer has: each is refused
        naming the removal, History offers no Undo, nothing is written; undone in order, all three are."""
        self.change_of(self.set())
        rooted = [row for row in self.side.rows(
            "SELECT id, path FROM photos WHERE id NOT IN (SELECT photo_id FROM faces) ORDER BY id") if row[1].startswith("@")]
        (gone_id, gone_path), (renamed_id, renamed_path) = rooted[:2]
        removal = journal.apply(self.side.db_path, "sync", [journal.delete("photos", (gone_id,), {"path": gone_path})])
        renamed = journal.apply(self.side.db_path, "a change of a photo's path", [
            journal.update("photos", (renamed_id,), {"path": renamed_path}, {"path": renamed_path[:-4] + " (2).jpg"})])
        # A folder holding no row: one hiding a folder the library holds is refused (settings.ignores_refusal).
        ignored = self.change_of(library_settings.change(self.side.library, {
            library_settings.IGNORED: os.path.join(self.side.pictures, "Scans")}, apply=True))
        removed = self.change_of(roots_service.remove_root(self.side.library, rl.NAME, apply=True))
        because = "change %d (%s), applied after it" % (removed, roots_convert.REMOVE % rl.NAME)
        before = self.state()
        for earlier in (removal.change_id, renamed.change_id, ignored):
            with self.subTest(earlier=earlier):
                self.assertIn(because, journal_service.refusals(self.side.library, [{"id": earlier}])[earlier])
                self.assertIn(because, journal_service.undo(self.side.library, earlier, apply=False).refused)
                self.assertIn(because, journal_service.undo(self.side.library, earlier, apply=True).refused)
                self.assertEqual(before, self.state(), "a refused undo wrote")
        for change in (removed, ignored, renamed.change_id, removal.change_id):
            self.assertIsNone(journal_service.undo(self.side.library, change, apply=True).refused)
        self.assertIn(gone_path, self.side.raw_paths())
        self.assertIn(renamed_path, self.side.raw_paths())

    def test_a_removal_refuses_the_undo_of_an_earlier_change_that_recorded_its_root_inside_a_photos_metadata(self):
        """While the root is set, a sync reads a changed photo again (its raw_metadata, whose SourceFile is the root's
        row, and no path) and Suggest offers it something else (the paths in the suggestion's output); then the root is
        removed, and the owner clicks Undo on either in History. Each is refused naming the removal, nothing written;
        undone in order, all are. Every journaled column the conversion respells is one of these (the guard: a column
        the conversion takes on is a case here too)."""
        self.change_of(self.set())
        photo_id = self.side.rows("SELECT id FROM photos WHERE path = ?", (
            "@%s/%s" % (rl.NAME, os.path.relpath(self.side.real[0], self.side.pictures).replace(os.sep, "/")),))[0][0]
        raw, suggested = self.side.rows("SELECT p.raw_metadata, s.raw FROM photos p JOIN suggestions s ON s.photo_id = p.id"
                                        " WHERE p.id = ?", (photo_id,))[0]
        self.assertIn('"@%s/' % rl.NAME, raw)
        self.assertIn('"@%s/' % rl.NAME, suggested)
        earlier = {
            ("photos", "raw_metadata"): journal.apply(self.side.db_path, "sync", [journal.update(
                "photos", (photo_id,), {"raw_metadata": raw},
                {"raw_metadata": json.dumps(dict(json.loads(raw), **{"XMP:Rating": 3}))})]).change_id,
            ("suggestions", "raw"): journal.apply(self.side.db_path, "suggest", [journal.update(
                "suggestions", (photo_id,), {"raw": suggested},
                {"raw": json.dumps(dict(json.loads(suggested), title="Finish"))})]).change_id}
        self.assertEqual({(table, column) for table, (_key, columns, json_columns) in roots_convert._tables().items()
                          if table in journal.KEYS for column in columns + [each[0] for each in json_columns]},
                         set(earlier) | {("photos", "path")}, "a journaled column the conversion respells, not tested here")
        removed = self.change_of(roots_service.remove_root(self.side.library, rl.NAME, apply=True))
        because = "change %d (%s), applied after it" % (removed, roots_convert.REMOVE % rl.NAME)
        before = self.state()
        for column, change in earlier.items():
            with self.subTest(column=column):
                self.assertIn(because, journal_service.refusals(self.side.library, [{"id": change}])[change])
                self.assertIn(because, journal_service.undo(self.side.library, change, apply=False).refused)
                self.assertIn(because, journal_service.undo(self.side.library, change, apply=True).refused)
                self.assertEqual(before, self.state(), "a refused undo wrote")
        for change in [removed] + sorted(earlier.values(), reverse=True):
            self.assertIsNone(journal_service.undo(self.side.library, change, apply=True).refused)
        self.assertEqual([(raw, suggested)], self.side.rows(
            "SELECT p.raw_metadata, s.raw FROM photos p JOIN suggestions s ON s.photo_id = p.id WHERE p.id = ?", (photo_id,)))

    def test_a_second_root_set_after_it_refuses_its_undo_until_that_one_is_undone(self):
        """Two roots set one after the other (the photos' folder, then the loose ones' folder): the second added its
        line to the folders sync walks, which the first's undo would write over. Undo of the first in History: refused
        naming the second, no Undo offered, nothing written; undone in order, both are and the library is as it was."""
        before = self.state()
        first = self.change_of(self.set())
        second = self.change_of(self.set(name="loose", location=self.side.outside_folder))
        because = "change %d (%s), applied after it, changed the same rows: undo it first" % (
            second, roots_convert.SET % "loose")
        self.assertIn(because, journal_service.refusals(self.side.library, [{"id": first}])[first])
        both = self.state()
        self.assertIn(because, journal_service.undo(self.side.library, first, apply=False).refused)
        self.assertIn(because, journal_service.undo(self.side.library, first, apply=True).refused)
        self.assertEqual(both, self.state(), "a refused undo wrote")
        for change in (second, first):
            self.assertIsNone(journal_service.undo(self.side.library, change, apply=True).refused)
        self.assertEqual(before, self.state())

    def test_a_second_root_set_at_a_folder_already_walked_refuses_the_first_ones_undo(self):
        """Two folders added in Manage Folders (the photos' and the loose ones'), a root set at each: the second only
        respelled its line of the folders sync walks, which the first's undo, writing what it recorded, would write over.
        Undo of the first in History: refused naming the second, no Undo offered, nothing written; undone in order,
        both are and the library is as it was."""
        walked = library_settings.change(self.side.library, {library_settings.ROOTS: "\n".join(
            (self.side.pictures, self.side.outside_folder))}, apply=True)
        self.assertTrue(walked.changed, walked.message())
        before = self.state()
        first = self.change_of(self.set())
        second = self.change_of(self.set(name="loose", location=self.side.outside_folder))
        self.assertEqual(["@%s" % rl.NAME, "@loose"], self.side.rows(
            "SELECT value FROM settings WHERE key = ?", (library_settings.ROOTS,))[0][0].split("\n"))
        because = "change %d (%s), applied after it, changed the same rows: undo it first" % (
            second, roots_convert.SET % "loose")
        self.assertIn(because, journal_service.refusals(self.side.library, [{"id": first}])[first])
        both = self.state()
        self.assertIn(because, journal_service.undo(self.side.library, first, apply=False).refused)
        self.assertIn(because, journal_service.undo(self.side.library, first, apply=True).refused)
        self.assertEqual(both, self.state(), "a refused undo wrote")
        for change in (second, first):
            self.assertIsNone(journal_service.undo(self.side.library, change, apply=True).refused)
        self.assertEqual(before, self.state())

    def test_its_undo_over_more_photos_than_one_statement_takes(self):
        """photo_index holds 60,086 photos under its root, more than SQLite takes variables in one statement (32,766):
        the owner sets a root on such a library, then clicks Undo in History. The rehearsal and the undo go through, the
        change undone (not left derived_pending) and the rows as they were. Every connection takes VARIABLES, so that
        MANY photos stand for photo_index's (33,000 against 32,766 took 48 s), each read as the indexer reads it."""
        connect = db.connect

        def limited(*args, **kwargs):
            conn = connect(*args, **kwargs)
            conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, VARIABLES)
            return conn

        self.enterContext(mock.patch.object(db, "connect", limited))
        conn = db.connect(self.side.db_path)
        try:
            folder = os.path.dirname(self.side.rows_only[-1])
            for n in range(MANY):
                path = os.path.join(folder, "Later_%04d.jpg" % n)
                photo_rows.add_read(conn, path, rl.read(path))
            conn.commit()
        finally:
            conn.close()
        before = self.state()
        change = self.change_of(self.set())
        rehearsed = journal_service.undo(self.side.library, change, apply=False)
        self.assertIsNone(rehearsed.refused, rehearsed.refused)
        self.assertTrue(rehearsed.details["rehearsal"]["exact"], rehearsed.details["rehearsal"])
        undone = journal_service.undo(self.side.library, change, apply=True)
        self.assertIsNone(undone.refused, undone.refused)
        self.assertEqual("undone", journal.history(self.side.db_path, change_id=change)[0]["status"])
        self.assertEqual(before, self.state())

if __name__ == "__main__":
    unittest.main()
