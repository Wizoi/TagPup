"""A folder's selection edited by the library's bulk edit (POST /api/library/bulk-edit, op `tags` or `people`, a selection
`{"paths": [...]}`; docs/plans/workbench-cut-4-one-bulk-edit-path.md, cut 4a). A folder's scan names its photos by path: the
paths a row of the library is at are its photos, written as ONE journaled change; a path no row is at (`selection.Resolved.no_row`)
is written all the same, in the same request -- with the rows in a folder the library holds (a file not indexed yet: journaled,
no row made), to its file only in one it does not (Just look: no row, no change) -- and the reply says how many each way
(`with_rows`, `file_only`), what was written, not what was attempted.

The scenarios the owner lives in: a folder half held (files copied in since its index), a folder only looked at, two libraries
holding one folder, a share that stops answering part-way, the server killed at the 30th of 60 and settled at its next start,
an update's stop between chunks. The library holds a root, as the live ones do: its rows are `@pictures/...` and the page
sends this PC's absolute paths. The library's reader and rewrite are the table of tests/files_table.py, the photos real
small JPEGs, rows as the indexer records them. Fictional names only.
"""
import json
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_writes  # noqa: E402
import roots_library as rl  # noqa: E402
import test_bulk_edits as T  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup.files import field_values  # noqa: E402
from tagpup.core import paths  # noqa: E402
from tagpup.services import batches, bulk_edit, file_changes, journal, selection  # noqa: E402
from tagpup.web import tagpup_routes  # noqa: E402


class AFoldersSelection(T.Bulk):
    def setUp(self):
        super().setUp()
        rl.convert_to_root(self.vl.path, self.vl.pictures)

    def native(self, photo_id):
        """The photo's path as a folder's scan has it (this PC's, absolute), not as its row holds it."""
        n = self.ids.index(photo_id)
        return os.path.join(self.vl.pictures, "2024 %s" % "AB"[n % 2], "p%03d.jpg" % n)

    def new_file(self, folder, name):
        """A real JPEG of `folder` under Pictures that no row of the library is at, holding no keyword."""
        path = make_jpeg(os.path.join(self.vl.pictures, folder, name), size=(16, 16))
        self.files.hold(path)
        return path

    def holding(self, tag, named):
        return [path for path in named if tag in self.files.tags_of(path)]

    def rows(self):
        return self.vl.rows("SELECT COUNT(*) FROM photos")[0][0]

    def files_of_changes(self):
        return self.vl.rows("SELECT state, COUNT(*) FROM change_files GROUP BY state")

    def counts(self, done, *names):
        return tuple(done[name] for name in names)

    def opened(self, folder):
        """The server's kept scan of `folder` once the page opened it (GET /api/folder/scan, the one filler of the
        cache): {paths.key(path): its record}."""
        self.addCleanup(tagpup_routes.folders.forget, self.library)
        reply = self.client.get("/library/api/folder/scan", query_string={"path": folder})
        self.assertEqual(200, reply.status_code)
        return tagpup_routes.folders.of(self.library).get(folder)

    def answered(self, add, named):
        """A tags edit of the paths `named` whatever it answers: (status, reply)."""
        reply = self.post({"op": "tags", "selection": {"paths": named}, "params": {"add": add}})
        return reply.status_code, reply.get_json()

    def test_a_folder_half_held_writes_its_new_files_in_the_one_journaled_change_and_history_takes_all_back(self):
        fresh = [self.new_file("2024 A", "copied_in_%d.jpg" % n) for n in range(2)]
        held = [self.ids[0], self.ids[2]]
        named = [self.native(photo_id) for photo_id in held] + fresh
        done = self.tags_edit(add=["Trips/Coast"], selection_body={"paths": named})
        self.assertEqual((4, 4, 0, 4, 4, 0, 0), self.counts(done, "total", "requested", "missing", "changed", "with_rows",
                                                             "file_only", "error_count"))
        self.assertEqual(named, self.holding("Trips/Coast", named))
        self.assertEqual([True, True], ["Trips/Coast" in self.row_tags(photo_id) for photo_id in held])
        self.assertEqual(self.PHOTOS, self.rows(), "no row is made for a file not indexed yet: the index reads it")
        ((change, _operation, status),) = self.changes("bulk tags%")
        self.assertEqual(("applied", [("done", 4)]), (status, self.files_of_changes()))
        undone = file_changes.undo(self.library, change, field_values.opened(), journal.why_not, apply=True)
        self.assertEqual(4, undone.changed, "History takes it back from every file it wrote, the new ones too")
        self.assertEqual([], self.holding("Trips/Coast", named))

    def test_a_folder_only_looked_at_is_written_to_its_files_only_beside_the_rows_and_no_change_is_planned_for_it(self):
        looking = [self.new_file("Just Looking", "q%d.jpg" % n) for n in range(3)]
        done = self.tags_edit(add=["Trips/Lakes"], selection_body={"paths": looking + [self.native(self.ids[1])]})
        self.assertEqual((4, 0, 4, 1, 3, 0), self.counts(done, "total", "missing", "changed", "with_rows", "file_only",
                                                          "error_count"))
        self.assertEqual(looking, self.holding("Trips/Lakes", looking))
        self.assertEqual(self.PHOTOS, self.rows(), "no row is made of a folder the library does not hold")
        self.assertEqual([("done", 1)], self.files_of_changes(), "the journal holds the held photo alone")
        people = self.edit("people", {"paths": looking}, {"add": ["Wren Halloway"]})
        self.assertEqual((3, 0, 3), self.counts(people, "changed", "with_rows", "file_only"))
        self.assertEqual(looking, self.holding("People/Wren Halloway", looking))
        self.assertEqual([], self.changes("bulk people%"), "a write to files only plans no change: History cannot undo it")

    def test_a_folder_only_looked_at_and_left_before_the_edit_ended_is_read_from_the_server_with_the_tags_written(self):
        looking = [self.new_file("Just Looking", "q%d.jpg" % n) for n in range(4)]
        folder = os.path.dirname(looking[0])
        self.assertEqual(len(looking), len(self.opened(folder)))
        self.files.stalls_from(2, writing=True)
        _status, done = self.answered(["Trips/Lakes"], looking)
        written = self.holding("Trips/Lakes", looking)
        self.assertTrue(0 < len(written) < 4, "the share stopped part-way: %d written" % len(written))
        kept = tagpup_routes.folders.of(self.library).get(folder)
        self.assertIsNotNone(kept, "no row moved: the kept scan is still the folder's")
        shown = {path: "Trips/Lakes" in kept[paths.key(path)]["tags"] for path in looking}
        self.assertEqual({path: path in written for path in looking}, shown,
                         "what the cache holds is what was written: a photo the write did not reach keeps its old tags")
        self.assertEqual(len(written), done["changed"])

    def test_a_save_let_in_between_chunks_of_a_folder_only_looked_at_keeps_its_record_and_the_next_save_is_written(self):
        """A 50-photo edit of a Just-look folder the page has open; while its 11th file is written the owner saves the 6th
        (written by the first chunk) from the page's record of it then: the save is let in after the first chunk, and the
        server's kept record of the photo is the save's, not put back to what the edit's chunk read. The next save from that
        record is written, not refused as changed on disk."""
        looking = [self.new_file("Just Looking", "q%02d.jpg" % n) for n in range(50)]
        folder = os.path.dirname(looking[0])
        self.opened(folder)
        chosen, seen, start = looking[5], {}, self.files.writes

        def hook(_path, n):
            if n == start + 11:
                body = page_writes.save(self.library, chosen, "", ["Trips/Coast", "Trips/Lakes"])

                def save():
                    seen["save"] = self.app.test_client().post("/library" + page_writes.ROUTE, json=body)
                seen["thread"] = threading.Thread(target=save)
                seen["thread"].start()
                wait_until(lambda: file_changes._waiting == 1, what="the save waits for the lock")
        self.files.on_write = hook
        _status, done = self.answered(["Trips/Coast"], looking)
        seen["thread"].join(30)
        self.assertEqual((50, 50), self.counts(done, "changed", "file_only"))
        self.assertTrue(seen["save"].get_json().get("success"), page_writes.why(seen["save"].get_json()))
        kept = tagpup_routes.folders.of(self.library).get(folder)[paths.key(chosen)]
        self.assertEqual(["Trips/Coast", "Trips/Lakes"], sorted(kept["tags"]), "the kept record is the save's")
        again = page_writes.set_from(kept, "", ["Trips/Coast", "Trips/Lakes", "Trips/Hills"], path=chosen)
        reply = self.client.post("/library" + page_writes.ROUTE, json=again).get_json()
        self.assertTrue(reply.get("success"), page_writes.why(reply))
        self.assertIn("Trips/Hills", self.files.tags_of(chosen))

    def test_a_delete_takes_no_path_without_a_row_and_an_edit_of_nothing_but_them_is_written(self):
        looking = [self.new_file("Just Looking", "q%d.jpg" % n) for n in range(2)]
        asked = self.client.post("/library/api/library/selection/delete-check", json={"selection": {"paths": looking}})
        self.assertEqual((0, 2), (asked.get_json()["total"], asked.get_json()["missing"]))
        refused = self.post({"op": "delete", "selection": {"paths": looking}, "params": {"token": asked.get_json()["token"]}})
        self.assertEqual((400, "The selection holds no photos."), (refused.status_code, refused.get_json()["error"]))
        self.assertTrue(all(os.path.exists(path) for path in looking))
        done = self.tags_edit(add=["Trips/Coast"], selection_body={"paths": looking})
        self.assertEqual((2, 2, 2), self.counts(done, "total", "changed", "file_only"))

    def test_two_libraries_holding_one_folder_each_writes_its_own_rows_and_the_other_reads_the_file_at_its_next_sync(self):
        other = ViewLibrary(self, "other", home=self.home)
        shared = [os.path.join(self.vl.pictures, "Shared", "s%d.jpg" % n) for n in range(2)]
        theirs = [other.photo(None, None, at=path, real=True, size=(16, 16)) for path in shared]
        for path in shared:
            self.files.hold(path)
        journal_before = other.rows("SELECT id FROM changes")
        done = self.tags_edit(add=["Trips/Coast"], selection_body={"paths": shared})
        self.assertEqual((2, 0, 2), self.counts(done, "changed", "with_rows", "file_only"),
                         "this library holds no row of them: their files only, for this one")
        self.assertEqual(shared, self.holding("Trips/Coast", shared))
        self.assertEqual(self.PHOTOS, self.rows())
        self.assertEqual([False, False], ["Trips/Coast" in json.loads(other.rows("SELECT tags FROM photos WHERE id = ?", photo_id)[0][0])
                                          for photo_id in theirs], "the other library's rows wait for its own sync")
        self.assertEqual(journal_before, other.rows("SELECT id FROM changes"))

    def test_a_share_that_stops_answering_part_way_counts_only_what_was_written(self):
        held = [self.native(photo_id) for photo_id in self.ids[:40]]
        self.files.stalls_from(30, writing=True)
        _status, done = self.answered(["Trips/Coast"], held)
        written = self.holding("Trips/Coast", held)
        self.assertEqual((len(written), len(written), 0), self.counts(done, "changed", "with_rows", "file_only"))
        self.assertTrue(done["stopped"], "the held photos' change stops at the share, said once")
        self.assertLess(len(written), 40)
        self.files.stalls_from(None)
        looking = [self.new_file("Just Looking", "q%d.jpg" % n) for n in range(6)]
        self.files.stalls_from(3, writing=True)
        _status, loose = self.answered(["Trips/Lakes"], looking)
        written = self.holding("Trips/Lakes", looking)
        self.assertEqual((len(written), len(written), 6 - len(written)),
                         self.counts(loose, "changed", "file_only", "error_count"),
                         "a file not reached is not written and is said, never counted written")
        self.assertLess(len(written), 6)

    def test_killed_at_the_30th_of_60_the_files_written_stay_and_the_next_start_settles_the_rest_new_files_too(self):
        fresh = [self.new_file("2024 A", "copied_in_0.jpg"), self.new_file("2024 B", "copied_in_1.jpg")]
        named = [self.native(photo_id) for photo_id in self.ids[:58]] + fresh
        resolved = selection.resolve(self.library, selection.read(self.library, {"paths": named}))
        self.assertEqual((58, 2, 2), (len(resolved.ids), len(resolved.no_row), resolved.missing))

        def die(_path, n):
            if n == 30:
                raise T.Crash()
        self.files.on_write = die
        edit = bulk_edit.prepare(self.library, "tags", {"add": ["Trips/Coast"]})
        with self.assertRaises(T.Crash):
            bulk_edit.run(self.library, edit, resolved.ids, field_values.opened(), resolved.no_row)
        self.assertEqual(0, batches.running_here(), "the line is free for the next batch")
        self.assertEqual(29, len(self.holding("Trips/Coast", named)), "the files written before it are written")
        self.files.on_write = None
        self.assertEqual(1, file_changes.settle(self.library, field_values.opened()))
        self.assertEqual(named, self.holding("Trips/Coast", named), "the settle finishes the edit, the new files too")
        self.assertEqual([1] * 60, [self.files.writes_of[paths.key(path)] for path in named], "no file is written twice")
        self.assertEqual("applied", self.changes("bulk tags%")[0][2])
        self.assertEqual(self.PHOTOS, self.rows())

    def test_an_updates_stop_ends_it_between_chunks_and_says_so_what_was_written_counted(self):
        self.addCleanup(batches.reopen)
        named = [self.native(photo_id) for photo_id in self.ids]

        def stop(_path, n):
            if n == 10:
                batches.stop_all()
        self.files.on_write = stop
        done = self.tags_edit(add=["Trips/Coast"], selection_body={"paths": named})
        self.assertEqual((25, 25, 0), self.counts(done, "changed", "with_rows", "file_only"), "the first chunk of 25")
        self.assertTrue(done["stopped"])
        self.assertEqual(25, len(self.holding("Trips/Coast", named)))



    def test_a_folder_only_looked_at_lets_a_save_in_between_chunks_and_an_updates_stop_ends_it_there(self):
        """Written to their files only, 60 photos are still a batch of chunks: a save waiting for the lock is let in after the
        first 25, and an update's stop asked meanwhile ends the edit there, saying so, the rest not written."""
        self.addCleanup(batches.reopen)
        looking = [self.new_file("Just Looking", "q%02d.jpg" % n) for n in range(60)]
        saved = {}

        def hook(_path, n):
            if n == 10:
                batches.stop_all()

                def save():
                    with file_changes.exclusively():
                        saved["after"] = self.files.writes
                saved["thread"] = threading.Thread(target=save)
                saved["thread"].start()
                wait_until(lambda: file_changes._waiting == 1, what="the save waits for the lock")
        self.files.on_write = hook
        _status, done = self.answered(["Trips/Lakes"], looking)
        saved["thread"].join(30)
        self.assertEqual(25, saved["after"], "the save got in after the first chunk, not after all 60")
        self.assertEqual((25, 25, 0), self.counts(done, "changed", "file_only", "with_rows"))
        self.assertIn("Stopped as asked after 25 of 60", done["stopped"] or "")
        self.assertEqual(looking[:25], self.holding("Trips/Lakes", looking))

    def test_a_stop_of_the_held_part_writes_nothing_of_the_part_only_looked_at(self):
        self.addCleanup(batches.reopen)
        held = [self.native(photo_id) for photo_id in self.ids[:30]]
        looking = [self.new_file("Just Looking", "q%d.jpg" % n) for n in range(3)]

        def stop(_path, n):
            if n == 10:
                batches.stop_all()
        self.files.on_write = stop
        _status, done = self.answered(["Trips/Coast"], held + looking)
        self.assertEqual((25, 25, 0), self.counts(done, "changed", "with_rows", "file_only"))
        self.assertTrue(done["stopped"])
        self.assertEqual([], self.holding("Trips/Coast", looking), "the files only looked at are not written after a stop")

    def test_a_share_that_stops_answering_in_the_held_part_reads_and_writes_nothing_of_the_part_only_looked_at(self):
        """A selection by path across a held folder and a Just-look one, the held folder's share stopping at its 5th file:
        the request stops there, as a Cancel stops it. The files only looked at are neither read (each a wait on a share
        that stopped) nor written, and the stop is said once."""
        held = [self.native(photo_id) for photo_id in self.ids[:10]]
        looking = [self.new_file("Just Looking", "q%d.jpg" % n) for n in range(3)]
        self.files.stalls_from(5, writing=True)
        _status, done = self.answered(["Trips/Coast"], held + looking)
        self.assertEqual((4, 4, 0), self.counts(done, "changed", "with_rows", "file_only"))
        self.assertIn("did not answer", done["stopped"] or "", "the held part's stop is the request's")
        self.assertEqual({}, {key: n for key, n in self.files.reads.items() if key in {paths.key(p) for p in looking}},
                         "no file only looked at is read after the share stopped")
        self.assertEqual([], self.holding("Trips/Coast", looking))

    def test_cancel_while_a_folder_only_looked_at_is_read_ends_the_read_there_and_writes_none(self):
        """Cancel (an update's stop) asked while the 30 files of a Just-look folder are read for the edit: the read ends
        at the next file, not after all 30, and nothing is written."""
        self.addCleanup(batches.reopen)
        looking = [self.new_file("Just Looking", "q%02d.jpg" % n) for n in range(30)]
        before = sum(self.files.reads.values())

        def stop(_path, _n):
            if sum(self.files.reads.values()) - before == 5:
                batches.stop_all()
        self.files.on_read = stop
        _status, done = self.answered(["Trips/Lakes"], looking)
        self.assertEqual(5, sum(self.files.reads.values()) - before, "the read stops at the file after the stop")
        self.assertEqual((0, 0), self.counts(done, "changed", "file_only"))
        self.assertIn("Stopped as asked before anything was written", done["stopped"] or "")
        self.assertEqual([], self.holding("Trips/Lakes", looking))


    def test_a_stop_in_the_part_only_looked_at_of_a_mixed_selection_is_said_as_a_stop(self):
        """10 held photos and 60 only looked at: a stop asked while the held ones are written ends the request before the
        first file only looked at, one asked in their first chunk ends it after that chunk; either is said as a stop."""
        held = [self.native(photo_id) for photo_id in self.ids[:10]]
        looking = [self.new_file("Just Looking", "q%02d.jpg" % n) for n in range(60)]
        for at, tag, written in ((5, "Trips/Coast", (10, 10, 0)), (20, "Trips/Lakes", (35, 10, 25))):
            with self.subTest(at=at):
                batches.reopen()
                self.addCleanup(batches.reopen)
                start = self.files.writes

                def stop(_path, n, at=at, start=start):
                    if n == start + at:
                        batches.stop_all()
                self.files.on_write = stop
                _status, done = self.answered([tag], held + looking)
                self.assertEqual(written, self.counts(done, "changed", "with_rows", "file_only"))
                self.assertIn("Stopped as asked", done["stopped"] or "", "the stop is said once, as a stop")
                self.assertEqual(written[2], len(self.holding(tag, looking)))


if __name__ == "__main__":
    unittest.main()
