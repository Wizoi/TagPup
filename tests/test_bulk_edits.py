"""An edit of a selection of photos by id, written in one request (POST /api/library/bulk-edit, tagpup.services.bulk_edit;
docs/ARCHITECTURE.md). The selection's limit is 5,000 photos (tagpup.services.batches.MAX_BATCH).

The library's reader and rewrite are a table of files (tests/files_table.py), the photos are real small JPEGs and rows as the indexer records them, the
tag tree and the journal are real. The table ends a write as the library's own rewrite does (TheTableAnswersAsTheLibrary):
a value its converter refuses is refused, and a photo another program wrote meanwhile is not written over. A write is paused in the middle by an event the fake sets and waits on, in a thread of the
test's own (no sleep). Fictional names only: the library is photographs of real people, many of them minors.
"""
import contextlib
import json
import os
import shutil
import socket
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import roots_library as rl  # noqa: E402
import web_client  # noqa: E402
import files_table  # noqa: E402
import page_writes  # noqa: E402
import page_fixtures  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.core.result import Refused  # noqa: E402
from tagpup.files import field_values, in_place, shares  # noqa: E402
from tagpup.services import activity, batches, bulk_edit, file_changes  # noqa: E402
from tagpup.services import journal, selection  # noqa: E402
from tagpup.store import db, file_journal, job_runs  # noqa: E402
from test_file_journal import Crash as StoppedAt, crash_at  # noqa: E402
from tagpup.web import tagpup_routes  # noqa: E402

ALL = {"source": {"kind": "all"}}
GHOST = "%s:4000000:1" % socket.gethostname()   # a process that ended: no such id
#: The library's own rewrite, before a test puts the table in its place.
LIBRARYS_REWRITE = field_values._rewritten


class Crash(BaseException):
    """The process dying: nothing in the edit catches it as it does an Exception."""


class Gate:
    """Pause the writes at the `at`-th (the first one seen when `at` is None): the edit sets `reached` and waits to be released."""

    def __init__(self, at):
        self.at, self.reached, self.release = at, threading.Event(), threading.Event()

    def __call__(self, _path, n):
        if self.at is None or n == self.at:
            self.reached.set()
            if not self.release.wait(30):
                raise AssertionError("the test never released the write")


class Bulk(unittest.TestCase):
    PHOTOS = 60

    def setUp(self):
        batches.reopen()        # a test that drained a server in this process leaves batches stopped
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.library = self.vl.library
        self.files = files_table.standing_in(self)
        self.vl.tree("Trips/Coast", "Trips/Lakes", "Old/Stuff", "People/Wren Halloway", "People/Rowan Thackeray", face_root="People")
        self.ids, self.taken = [], {}
        for n in range(self.PHOTOS):
            taken = "2024:06:%02d 10:%02d:00" % (n % 28 + 1, n % 60)
            tags = ["Old/Stuff"] if n % 3 == 0 else []
            photo_id = self.vl.photo("2024 %s" % "AB"[n % 2], "p%03d.jpg" % n, taken=taken, tags=tags, real=True, size=(16, 16))
            self.files.hold(self.vl.path_of(photo_id), EXIF__DateTimeOriginal=taken)
            self.files.keep_tags(self.vl.path_of(photo_id), tags)
            self.ids.append(photo_id)
            self.taken[photo_id] = taken

    # ---- asking ------------------------------------------------------------------------------------

    def post(self, body, client=None, **kwargs):
        return (client or self.client).post("/library/api/library/bulk-edit", json=body, **kwargs)

    def edit(self, op="tags", selection_body=None, params=None, expect=200):
        reply = self.post({"op": op, "selection": selection_body or ALL, "params": params or {}})
        self.assertEqual(expect, reply.status_code, reply.get_json())
        return reply.get_json()

    def tags_edit(self, add=(), remove=(), selection_body=None, expect=200):
        return self.edit("tags", selection_body, {"add": list(add), "remove": list(remove)}, expect)

    def path(self, photo_id):
        return self.vl.path_of(photo_id)

    def tags(self, photo_id):
        return self.files.tags_of(self.path(photo_id))

    def row_tags(self, photo_id):
        return json.loads(self.vl.rows("SELECT tags FROM photos WHERE id = ?", photo_id)[0][0])

    def changes(self, like):
        return self.vl.rows("SELECT id, operation, status FROM changes WHERE operation LIKE ? ORDER BY id", like)


class Tags(Bulk):
    def test_a_tags_edit_adds_and_removes_in_every_photo_and_counts_what_it_changed(self):
        done = self.tags_edit(add=["Trips/Coast"], remove=["Old/Stuff"])
        self.assertEqual((self.PHOTOS, self.PHOTOS, 0, 0), (done["total"], done["requested"], done["missing"], done["excluded"]))
        self.assertEqual((self.PHOTOS, 0, 0, 0), (done["changed"], done["unchanged"], done["skipped_missing"],
                                                  done["error_count"]))
        for photo_id in self.ids:
            self.assertEqual(["Trips/Coast"], self.tags(photo_id))
            self.assertEqual(["Trips/Coast"], self.row_tags(photo_id), "the index is told what was written")

    def test_a_photo_that_holds_it_already_is_unchanged_and_is_not_written(self):
        first = self.tags_edit(add=["Trips/Coast"])
        writes = self.files.writes
        again = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual((first["changed"], again["changed"], again["unchanged"]), (self.PHOTOS, 0, self.PHOTOS))
        self.assertEqual(writes, self.files.writes)

    def test_it_adds_and_removes_against_the_files_own_tags_never_a_list(self):
        # Another program added a keyword the index has not read; an edit that replaced a list would lose it.
        self.files.keep_tags(self.path(self.ids[1]), ["Added By Another Program"])
        self.tags_edit(add=["Trips/Coast"])
        self.assertEqual(["Added By Another Program", "Trips/Coast"], self.tags(self.ids[1]))

    def test_the_tags_are_checked_up_front_and_nothing_is_written(self):
        for bad in ("Trips\u0007Coast", "   ", "///", "Trips//Coast"):
            reply = self.edit("tags", params={"add": [bad]}, expect=400)
            self.assertTrue(reply["error"])
        self.assertEqual(0, self.files.writes)

    def test_what_is_taken_off_may_be_a_tag_the_rules_would_not_let_in(self):
        self.files.keep_tags(self.path(self.ids[2]), ["Bad\u0007Tag"])
        self.tags_edit(remove=["Bad\u0007Tag"])
        self.assertEqual([], self.tags(self.ids[2]))

    def test_an_edit_that_means_nothing_is_a_400_with_a_sentence(self):
        for op, params in (("nope", {}), ("tags", {}), ("tags", {"add": "Trips"}), ("tags", {"add": ["A"], "remove": ["A"]}),
                           ("tags", {"remove": [""]}), ("tags", "x"), ("tags", {"add": ["t%d" % n for n in range(201)]}),
                           ("time_shift", {}), ("time_shift", {"minutes": 0}), ("people", {}), ("people", {"add": ["  "]})):
            with self.subTest(op=op, params=params):
                reply = self.edit(op, params=params, expect=400)
                self.assertNotIn("Traceback", reply["error"])
        self.assertEqual(0, self.files.writes)

    def test_a_selection_of_one_photo(self):
        done = self.tags_edit(add=["Trips/Lakes"], selection_body={"ids": [self.ids[7]]})
        self.assertEqual((1, 1), (done["total"], done["changed"]))
        self.assertEqual(["Trips/Lakes"], self.tags(self.ids[7]))
        self.assertEqual([], self.tags(self.ids[8]))

    def test_a_source_minus_the_excluded_is_resolved_on_the_server(self):
        keep = self.ids[:5]
        done = self.tags_edit(add=["Trips/Lakes"], selection_body={"source": {"kind": "all"}, "excluded": keep})
        self.assertEqual((self.PHOTOS - 5, self.PHOTOS, 5), (done["total"], done["requested"], done["excluded"]))
        for photo_id in self.ids:
            self.assertEqual(photo_id not in keep, "Trips/Lakes" in self.tags(photo_id), photo_id)

    def test_ids_nobody_has_and_duplicates_are_left_out_and_said(self):
        done = self.tags_edit(add=["Trips/Lakes"], selection_body={"ids": [self.ids[0], self.ids[0], 999999, self.ids[1]]})
        self.assertEqual((2, 3, 1, 2), (done["total"], done["requested"], done["missing"], done["changed"]))

    def test_a_selection_of_only_ids_nobody_has_writes_nothing(self):
        reply = self.edit("tags", {"ids": [999998, 999999]}, {"add": ["A"]}, expect=400)
        self.assertIn("no photos", reply["error"])
        self.assertEqual(0, self.files.writes)

    def test_the_journal_has_one_change_named_for_the_edit_whatever_the_count(self):
        self.tags_edit(add=["Trips/Coast"])
        found = self.changes("bulk tags%")
        self.assertEqual(1, len(found), "60 photos are one change")
        self.assertEqual(("bulk tags", "applied"), found[0][1:])

    def test_the_cached_scans_of_folders_are_read_again_after_it(self):
        photo = self.path(self.ids[0])
        cache = tagpup_routes.folders.of(self.library)
        self.addCleanup(tagpup_routes.folders.forget, self.library)
        cache.put(os.path.dirname(photo), {paths.key(photo): {"path": photo, "tags": []}})
        self.tags_edit(add=["Trips/Coast"])
        self.assertIsNone(cache.get(os.path.dirname(photo)), "the scan says what the photos held before the edit")

    def test_the_reply_names_what_each_photo_written_holds_now_and_the_page_scans_nothing(self):
        # #4103: the page's records take the reply as a one-photo write's (cache.js photosWritten): each photo's tags, its
        # people by the server's rule and its stamp after the write, so the folder is not read again file by file.
        from tagpup.services import photos as photo_actions
        picked = self.ids[:3]
        done = self.edit("people", selection_body={"ids": picked}, params={"add": ["Wren Halloway"]})
        self.assertEqual(sorted(paths.key(self.path(i)) for i in picked), sorted(paths.key(path) for path in done["written"]))
        for path, held in done["written"].items():
            self.assertEqual(["mtime", "people", "size", "tags"], sorted(held))
            self.assertEqual(sorted(self.files.tags_of(path)), sorted(held["tags"]))
            self.assertIn("People/Wren Halloway", held["tags"])
            self.assertEqual(["Wren Halloway"], held["people"])
            self.assertEqual(photo_actions.file_stamp(path), (held["mtime"], held["size"]))

    def test_a_pill_taken_off_between_two_chunks_is_not_put_back_by_the_reply(self):
        """Add a tag to 60 photos (chunks of 25) and, while the second chunk is written, take another tag's pill off a photo
        of the first: the save is let in after the second chunk, its reply patches the page's record, and the edit's reply,
        answered after it, names that photo as its file is now or not at all -- never as its chunk left it, which the page
        would set over the save's (bulk-run.js recordsTakeReply): the pill back, and a stamp the file no longer has."""
        from tagpup.services import photos as photo_actions
        # The first photo holding Old/Stuff in the order the edit writes them (a view's, newest first): in the first chunk.
        order = self.client.get("/library/api/library/ids", query_string={"kind": "all"}).get_json()["ids"]
        chosen = self.path(next(i for i in order if self.ids.index(i) % 3 == 0))
        seen, start = {}, self.files.writes

        def hook(_path, n):
            if n == start + 30 and "thread" not in seen:
                body = page_writes.tags({chosen: {"add": [], "remove": ["Old/Stuff"]}})

                def save():
                    seen["save"] = self.app.test_client().post("/library" + page_writes.ROUTE, json=body)
                seen["thread"] = threading.Thread(target=save)
                seen["thread"].start()
                wait_until(lambda: file_changes._waiting == 1, what="the pill's save waits for the lock")
        self.files.on_write = hook
        done = self.tags_edit(add=["Trips/Coast"])
        seen["thread"].join(30)
        saved = seen["save"].get_json()
        self.assertTrue(saved["success"], saved)
        self.assertEqual(["Trips/Coast"], self.files.tags_of(chosen), "the file holds the edit's tag, not the pill's")
        named = {paths.key(path): held for path, held in done["written"].items()}
        self.assertTrue(all(paths.key(self.path(i)) in named for i in self.ids if self.path(i) != chosen),
                        "every other photo is named")
        held = named.get(paths.key(chosen))
        if held is not None:
            self.assertEqual(["Trips/Coast"], sorted(held["tags"]), "the reply puts back the pill the save took off")
            self.assertEqual(photo_actions.file_stamp(chosen), (held["mtime"], held["size"]))

    def test_a_photo_kept_by_its_folders_scan_and_its_parents_is_read_once_a_chunk_and_both_take_the_reply(self):
        """The page opened the folder above 2024 A (its walk took 2024 A's photos in), then 2024 A: each photo of 2024 A is
        kept twice. An edit of the 60 photos reads everyone in them once a chunk (photos.people_of_each), not once a kept
        copy and again for the reply (#4242), and both copies hold what the reply names of the photo."""
        from tagpup.services import photos as photo_actions
        cache = tagpup_routes.folders.of(self.library)
        self.addCleanup(tagpup_routes.folders.forget, self.library)
        folder = os.path.dirname(self.path(self.ids[0]))
        parent = os.path.dirname(folder)
        tagpup_routes._folder_photos(self.library, parent)
        tagpup_routes._folder_photos(self.library, folder)
        with mock.patch.object(photo_actions, "people_of_each", wraps=photo_actions.people_of_each) as read:
            done = self.edit("people", params={"add": ["Wren Halloway"]})
        self.assertEqual(-(-self.PHOTOS // batches.CHUNK), read.call_count, "everyone in the photos was read more than once")
        self.assertEqual(self.PHOTOS, len(done["written"]))
        twice = 0
        for path, held in done["written"].items():
            self.assertEqual(["Wren Halloway"], held["people"])
            copies = [kept[paths.key(path)] for kept in (cache.peek(folder), cache.peek(parent)) if paths.key(path) in kept]
            twice += len(copies) == 2
            for record in copies:
                self.assertEqual((held["tags"], held["people"], held["mtime"], held["size"]),
                                 (record["tags"], record["people"], record["mtime"], record["size"]))
        self.assertEqual(self.PHOTOS // 2, twice, "2024 A's photos are each kept twice")

    def test_a_scan_is_let_go_only_when_a_photo_it_holds_was_written_while_it_read(self):
        """Two pages: one opens 2024 B while the other's edit writes a photo of 2024 A. B's scan holds nothing the edit wrote
        and is kept; a scan of 2024 A begun before the edit holds the photo as it was and is not; the page's own scan of
        2024 A after its edit is kept, as every scan begun after a write is."""
        cache = tagpup_routes.folders.of(self.library)
        self.addCleanup(tagpup_routes.folders.forget, self.library)
        written, other = self.path(self.ids[0]), self.path(self.ids[1])
        folder, other_folder = os.path.dirname(written), os.path.dirname(other)
        self.assertNotEqual(paths.key(folder), paths.key(other_folder))
        began = cache.began()
        self.tags_edit(add=["Trips/Coast"], selection_body={"ids": [self.ids[0]]})
        cache.put(other_folder, {paths.key(other): {"path": other}}, began)
        self.assertIsNotNone(cache.peek(other_folder), "a scan of another folder was let go by a write it holds nothing of")
        cache.put(folder, {paths.key(written): {"path": written, "tags": []}}, began)
        self.assertIsNone(cache.peek(folder), "a scan holding the photo as it was before the edit was kept")
        tagpup_routes._folder_photos(self.library, folder)
        self.assertIn("Trips/Coast", cache.peek(folder)[paths.key(written)]["tags"])

    def test_a_reply_stopped_part_way_names_only_the_photos_it_wrote(self):
        self.files.stalls_from(30, writing=True)
        done = self.tags_edit(add=["Trips/Coast"])
        self.assertTrue(done["stopped"], done)
        self.assertTrue(0 < len(done["written"]) < self.PHOTOS, len(done["written"]))
        for path, held in done["written"].items():
            self.assertIn("Trips/Coast", self.files.tags_of(path))
            self.assertIn("Trips/Coast", held["tags"])
        left = [i for i in self.ids if paths.key(self.path(i)) not in {paths.key(path) for path in done["written"]}]
        self.assertTrue(all("Trips/Coast" not in self.tags(i) for i in left), "a photo the stop left is not named")

    def test_a_shift_reads_nothing_back_and_names_nothing_written(self):
        self.assertNotIn("written", self.edit("shift", params={"minutes": 5}))

    def test_nothing_is_a_job_any_more(self):
        for path in ("start", "status?job=1", "current", "cancel"):
            reply = self.client.open("/library/api/library/bulk/" + path, method="POST" if path in ("start", "cancel") else "GET")
            self.assertEqual(404, reply.status_code, path)
        self.assertEqual([], self.vl.rows("SELECT id FROM job_runs"), "an edit leaves no run to claim, poll or cancel")


class RepliesForThePage(Bulk):
    """The replies of POST /api/library/bulk-edit the page tests answer from (tests/frontend/fixtures/bulk_edit_replies.json,
    tests/frontend/write-replies.mjs WRITE_ROUTES; page_fixtures.hold_to), so a field of the reply renamed here fails the
    page's tests rather than passing every one (#4236): `tags`, three photos given a tag, each named in `written` with what
    it holds now; `people`, a person put on them, everyone in each by the server's rule; `shift`, their dates moved, nothing
    named; `refused`, an edit that means nothing (400). A photo is named PHOTO_0.. and its stamp is fixed: those are this
    test's home's, which differ from run to run; the fields are the route's."""

    def steady(self, reply):
        reply = dict(reply)
        if "written" in reply:
            order = sorted(reply["written"], key=paths.key)
            reply["written"] = {"PHOTO_%d" % n: {**reply["written"][path], "mtime": 1700000000.0 + n, "size": 2048}
                                for n, path in enumerate(order)}
        return {"status": 200, "reply": reply}

    def test_the_replies_the_page_reads_are_written_for_its_tests(self):
        three = {"ids": self.ids[:3]}
        found = {"tags": self.steady(self.tags_edit(add=["Trips/Coast"], selection_body=three)),
                 "people": self.steady(self.edit("people", three, {"add": ["Wren Halloway"]})),
                 "shift": self.steady(self.edit("shift", three, {"minutes": 5}))}
        refused = self.post({"op": "tags", "selection": three, "params": {"add": ["Trips/Coast"], "remove": ["Trips/Coast"]}})
        found["refused"] = {"status": refused.status_code, "reply": refused.get_json()}
        self.assertEqual(["Wren Halloway"], found["people"]["reply"]["written"]["PHOTO_0"]["people"])
        self.assertNotIn("written", found["shift"]["reply"])
        self.assertEqual(400, found["refused"]["status"])
        text = json.dumps(found, indent=1, sort_keys=True) + "\n"
        page_fixtures.hold_to(self, page_fixtures.path_of("bulk_edit_replies.json"), text, "tests.test_bulk_edits",
                              "a bulk edit")


class TimeShift(Bulk):
    """A view's Time shift is a bulk edit, op `shift` (docs/plans/workbench-cut-2-every-verb.md, cut 2a, Decided 5): the
    selection across folders, one journaled change, a chunk at a time, History's undo; a clip left as it is."""

    def shifted(self, photo_id, minutes):
        from tagpup.core import dates
        return dates.shifted(self.taken[photo_id], minutes)

    def test_a_views_shift_by_source_across_two_folders_is_one_change(self):
        # One request of 60 photos, written a chunk at a time, is one line of History (#3284: the page's chunks of
        # /api/photos/write op shift were each a request under one group token; the route is gone).
        found = self.edit("shift", params={"minutes": 90})
        self.assertEqual((self.PHOTOS, 0, None), (found["changed"], found["error_count"], found["stopped"]))
        for photo_id in self.ids:
            self.assertEqual(self.shifted(photo_id, 90), self.files.taken_of(self.path(photo_id)))
        self.assertEqual(1, len(self.changes("time shift")), "one change in History")

    def test_minutes_that_are_not_a_whole_number_other_than_zero_are_refused_and_nothing_written(self):
        # The shift's own sentence, not an unknown op's (#4082: before op shift, every one of these was refused as unknown).
        for minutes in (0, 1.5, "30", None):
            with self.subTest(minutes=minutes):
                self.assertEqual(bulk_edit.SHIFT_MINUTES, self.edit("shift", params={"minutes": minutes}, expect=400)["error"])
        self.assertEqual([], self.changes("time shift"))

    def test_a_process_dying_at_the_thirtieth_of_sixty_leaves_a_change_the_next_settle_finishes(self):
        def die(_path, n):
            if n == 30:
                raise Crash()
        self.files.on_write = die
        edit = bulk_edit.prepare(self.library, "shift", {"minutes": -15})
        with self.assertRaises(Crash):
            bulk_edit.run(self.library, edit, self.ids, field_values.opened())
        self.assertEqual(0, batches.running_here(), "the line is free for the next batch")
        moved = [i for i in self.ids if self.files.taken_of(self.path(i)) == self.shifted(i, -15)]
        self.assertEqual(29, len(moved), "the files written before it are written")
        self.assertNotEqual("applied", self.changes("time shift")[0][2])
        self.files.on_write = None
        self.assertEqual(1, file_changes.settle(self.library, field_values.opened()))
        self.assertEqual(self.ids, [i for i in self.ids if self.files.taken_of(self.path(i)) == self.shifted(i, -15)],
                         "settled forward, none shifted twice")

    def test_a_share_asleep_part_way_stops_with_the_strips_sentence(self):
        self.files.stalls_from(30, writing=True)
        found = self.edit("shift", params={"minutes": 5})
        self.assertTrue(found["stopped"], found)
        self.assertLess(found["changed"], self.PHOTOS)

    def test_photos_on_a_share_that_does_not_answer_are_errors_with_the_sentence_never_unchanged(self):
        # #2129: the photo asleep is not "had no Date Taken to move": it was not shifted, and the run says so.
        away = {paths.key(self.path(photo_id)) for photo_id in self.ids[:6]}
        real = shares.stamp_of

        def stamp_of(path):
            return shares.UNANSWERED if paths.key(path) in away else real(path)
        with mock.patch.object(shares, "stamp_of", stamp_of):
            done = self.edit("shift", params={"minutes": 5})
        self.assertEqual((6, self.PHOTOS - 6, 0), (done["error_count"], done["changed"], done["unchanged"]), done)
        self.assertIn("share that did not answer", done["errors"][0]["why"])

    def test_a_whole_folder_on_a_share_asleep_is_every_photo_an_error_not_unchanged(self):
        with mock.patch.object(shares, "stamp_of", return_value=shares.UNANSWERED):
            done = self.edit("shift", params={"minutes": 5})
        self.assertEqual((self.PHOTOS, 0, 0), (done["error_count"], done["changed"], done["unchanged"]), done)

    def test_a_file_that_cannot_be_read_is_an_error_not_unchanged(self):
        self.files.unreadable.add(paths.key(self.path(self.ids[5])))
        done = self.edit("shift", params={"minutes": 5})
        self.assertEqual((1, self.PHOTOS - 1, 0), (done["error_count"], done["changed"], done["unchanged"]), done)
        self.assertEqual(self.ids[5], done["errors"][0]["id"])

    def test_a_shift_while_names_are_given_from_tags_is_refused_and_nothing_written(self):
        from flask import jsonify

        from tagpup.web import faces_page_routes
        with mock.patch.object(faces_page_routes, "naming_refusal",
                               side_effect=lambda _library: (jsonify(success=False, error="Names are being given."), 409)):
            self.edit("shift", params={"minutes": 30}, expect=409)
        self.assertEqual([], self.changes("time shift"))
        self.assertEqual(self.taken[self.ids[0]], self.files.taken_of(self.path(self.ids[0])))
        # The same shift once the naming is done is written: the 409 was the guard's, not an op the route did not know (#4082).
        self.assertEqual(self.PHOTOS, self.edit("shift", params={"minutes": 30})["changed"])

    def test_the_scans_kept_of_the_folders_it_wrote_are_let_go_once_each_and_another_folders_kept(self):
        # #4084: a shift reads nothing back, so a folder's kept scan (a Just-look folder's moves no counter) would show the
        # old Date Taken and order until Refresh. Each map holding a photo written is dropped; a folder it did not touch stays.
        cache = tagpup_routes.folders.of(self.library)
        self.addCleanup(tagpup_routes.folders.forget, self.library)
        shifted = [i for i in self.ids if "2024 A" in self.path(i)]
        left = next(i for i in self.ids if i not in shifted)
        for photo_id in (shifted[0], left):
            photo = self.path(photo_id)
            cache.put(os.path.dirname(photo), {paths.key(photo): {"path": photo, "taken": self.taken[photo_id]}})
        self.edit("shift", selection_body={"ids": shifted}, params={"minutes": 30})
        self.assertIsNone(cache.peek(os.path.dirname(self.path(shifted[0]))), "the kept scan says the old Date Taken")
        self.assertIsNotNone(cache.peek(os.path.dirname(self.path(left))), "a folder the shift did not touch was let go")

    def test_another_pages_scan_begun_before_the_shift_and_put_after_it_is_not_kept(self):
        # #4111: two pages on one Just-look folder. The second page's scan read the files before the shift wrote them and is
        # put after let_go_of ran: kept, it would be served with the old dates to the next open (no counter moved).
        cache = tagpup_routes.folders.of(self.library)
        self.addCleanup(tagpup_routes.folders.forget, self.library)
        photo_id = self.ids[0]
        photo, folder = self.path(photo_id), os.path.dirname(self.path(photo_id))
        began = cache.began()
        read_before = {paths.key(photo): {"path": photo, "taken": self.taken[photo_id]}}
        self.edit("shift", selection_body={"ids": [photo_id]}, params={"minutes": 30})
        self.assertEqual(read_before, cache.put(folder, read_before, began), "the scan's own page is answered with it")
        self.assertIsNone(cache.peek(folder), "a scan holding the dates before the shift was kept for the next open")
        # A scan begun after the shift is kept as always.
        cache.put(folder, {paths.key(photo): {"path": photo, "taken": self.shifted(photo_id, 30)}}, cache.began())
        self.assertIsNotNone(cache.peek(folder))


class AViewsShiftByCamera(Bulk):
    """A view's Time shift of one camera's photos (docs/plans/workbench-cut-2-every-verb.md, cut 2b-4, Decided 8): the page
    holds only the cards near the window, so it sends the selection and the camera, and the server narrows it to the photos
    that camera took -- never a clip -- before the batch: `total` is the tally's count the question named, and a clip is
    never counted "had no Date Taken to move". Lifted from TimeShift's clip case: a clip is no longer counted unchanged."""
    PHOTOS = 30
    CANON = "Canon EOS R6m2"

    def setUp(self):
        super().setUp()
        self.canon = []
        for n in range(4):
            taken = "2024:07:0%d 09:00:00" % (n + 1)
            photo_id = self.vl.photo("2024 %s" % "AB"[n % 2], "canon%d.jpg" % n, taken=taken, real=True, size=(16, 16),
                                     fields={"EXIF:Make": "Canon", "EXIF:Model": self.CANON})
            self.files.hold(self.path(photo_id), EXIF__DateTimeOriginal=taken)
            self.canon.append(photo_id)
            self.taken[photo_id] = taken
        # A clip of the same camera, in a folder with its photos: a time shift never moves a clip's date (A5).
        self.clip = self.vl.photo("2024 A", "clip.mp4", taken="2024:07:01 08:00:00",
                                  fields={"QuickTime:Make": "Canon", "QuickTime:Model": self.CANON})

    def shifted(self, photo_id, minutes):
        from tagpup.core import dates
        return dates.shifted(self.taken[photo_id], minutes)

    def cameras(self, selection_body):
        reply = self.client.post("/library/api/library/selection/tally", json={"selection": selection_body})
        return {each["name"]: each["count"] for each in reply.get_json()["cameras"]}

    def test_a_cameras_photos_of_two_folders_and_a_clip_are_what_the_tally_counted_and_no_more(self):
        asked = self.cameras(ALL)[self.CANON]
        done = self.edit("shift", params={"minutes": 30, "camera": self.CANON})
        self.assertEqual((asked, 4, 0, 0), (done["total"], done["changed"], done["unchanged"], done["error_count"]), done)
        for photo_id in self.canon:
            self.assertEqual(self.shifted(photo_id, 30), self.files.taken_of(self.path(photo_id)))
        self.assertEqual(self.taken[self.ids[0]], self.files.taken_of(self.path(self.ids[0])), "another camera's photo moved")
        self.assertEqual(4, self.files.writes, "a photo of another camera, or the clip, was written")
        self.assertEqual(1, len(self.changes("time shift")))

    def test_the_photos_naming_no_camera_are_unknown_cameras_as_the_tally_lists_them(self):
        done = self.edit("shift", params={"minutes": -5, "camera": "Unknown Camera"})
        self.assertEqual((self.cameras(ALL)["Unknown Camera"], self.PHOTOS), (done["total"], done["changed"]))
        self.assertEqual(self.taken[self.canon[0]], self.files.taken_of(self.path(self.canon[0])))

    def test_every_camera_leaves_the_clip_out_of_the_count(self):
        done = self.edit("shift", params={"minutes": 5})
        self.assertEqual((self.PHOTOS + 4, self.PHOTOS + 4, 0), (done["total"], done["changed"], done["unchanged"]), done)

    def test_a_camera_the_selection_no_longer_holds_is_refused_and_nothing_written(self):
        # The owner chose the camera, then changed the selection: the request names photos that camera did not take.
        refused = self.edit("shift", {"ids": self.ids[:5]}, {"minutes": 30, "camera": self.CANON}, expect=400)
        self.assertEqual(bulk_edit.NONE_OF_CAMERA % self.CANON, refused["error"])
        self.assertEqual((0, []), (self.files.writes, self.changes("time shift")))

    def test_a_selection_of_clips_alone_is_refused_with_the_folders_sentence(self):
        refused = self.edit("shift", {"ids": [self.clip]}, {"minutes": 30}, expect=400)
        self.assertEqual(bulk_edit.NOTHING_TO_SHIFT, refused["error"])

    def test_a_camera_is_refused_beside_a_folders_paths_no_row_is_at(self):
        new = os.path.join(self.vl.pictures, "New", "n.jpg")
        refused = self.edit("shift", {"paths": [new]}, {"minutes": 30, "camera": self.CANON}, expect=400)
        self.assertEqual(bulk_edit.SHIFT_CAMERA_PATHS, refused["error"])
        for camera in ("", "  ", 7, ["Canon"]):
            with self.subTest(camera=camera):
                self.assertEqual(bulk_edit.SHIFT_CAMERA, self.edit("shift", params={"minutes": 5, "camera": camera},
                                                                   expect=400)["error"])
        self.assertEqual(0, self.files.writes)

    def test_a_shift_posting_a_clips_path_is_refused_nothing_written_and_a_photos_path_still_shifts(self):
        # A folder's shift sends its photos' paths: a clip's path is refused, not left out (#4165), so `missing` never
        # counts a path the shift dropped. A loose photo's path (no row, a folder the library does not hold) is written.
        folder = os.path.join(self.vl.pictures, "New")
        clip = os.path.join(folder, "c.mp4")
        photo = make_jpeg(os.path.join(folder, "n.jpg"), size=(16, 16))
        with open(clip, "wb") as handle:
            handle.write(b"x")
        self.files.hold(clip, QuickTime__CreateDate="2024:07:01 08:00:00")
        self.files.hold(photo, EXIF__DateTimeOriginal="2024:07:01 09:00:00")
        with open(clip, "rb") as handle:
            before = handle.read()
        refused = self.edit("shift", {"paths": [photo, clip]}, {"minutes": 30}, expect=400)
        self.assertEqual(bulk_edit.SHIFT_CLIP_PATH, refused["error"])
        self.assertEqual((0, []), (self.files.writes, self.changes("time shift")))
        with open(clip, "rb") as handle:
            self.assertEqual(before, handle.read())
        done = self.edit("shift", {"paths": [photo]}, {"minutes": 30})
        self.assertEqual((1, 1, 0, 0), (done["total"], done["changed"], done["missing"], done["error_count"]), done)
        self.assertEqual("2024:07:01 09:30:00", self.files.taken_of(photo))

    def test_run_called_directly_with_a_clips_id_leaves_the_clip_out(self):
        # Every writer of a shift goes through bulk_edit.run, which narrows it itself: no caller can shift a clip.
        edit = bulk_edit.prepare(self.library, "shift", {"minutes": 30})
        out = bulk_edit.run(self.library, edit, [self.canon[0], self.clip], field_values.opened())
        self.assertEqual((1, 0, 0), (out.changed, out.unchanged, len(out.errors)), out.errors)
        self.assertEqual(1, self.files.writes, "the clip was written")
        self.assertEqual(1, out.taken, "the clip was counted")
        self.assertEqual(self.shifted(self.canon[0], 30), self.files.taken_of(self.path(self.canon[0])))

    def test_a_view_of_more_than_the_limit_is_refused_by_its_selection_before_the_camera_narrows_it(self):
        with mock.patch.object(batches, "MAX_BATCH", 20):
            refused = self.edit("shift", params={"minutes": 30, "camera": self.CANON}, expect=400)
        self.assertIn("Select up to 20 photos at a time", refused["error"])
        self.assertEqual(0, self.files.writes)

    def test_a_shift_stopped_after_its_first_chunk_is_undone_from_history_by_what_landed(self):
        self.files.stalls_from(27, writing=True)
        done = self.edit("shift", params={"minutes": 30, "camera": "Unknown Camera"})
        self.assertTrue(done["stopped"], done)
        self.assertGreaterEqual(done["changed"], 25, "the first chunk of 25 landed")
        self.files.stalls_from(None)
        ((change_id, _op, _status),) = self.changes("time shift")
        # The change is finished first (the next change of photo files settles it), then History undoes it whole.
        file_changes.settle(self.library, field_values.opened())
        undone = journal.undo(self.library, change_id, apply=True, fields=field_values.opened())
        self.assertIsNone(undone.refused)
        self.assertGreaterEqual(undone.changed, done["changed"])
        self.assertEqual([], [i for i in self.ids if self.files.taken_of(self.path(i)) != self.taken[i]], "left moved")


class TheLimit(Bulk):
    """5,000 photos at a time: the 5,000th is written, the 5,001st refuses the whole request before a file is read
    (findings #535: a select-all of 68,000 posted five megabytes of paths and held the file-changes lock for hours).

    Lifted: test_bulk_cap (3 tests, the same refusal through the folder routes of the time, the tag write and rename-photos). MAX_BATCH =
    5001 in a scratch copy fails test_the_limit_is_five_thousand and test_batches.Cap."""

    def test_the_limit_is_five_thousand(self):
        self.assertEqual(5000, batches.MAX_BATCH)

    def test_exactly_the_limit_is_written_and_one_more_is_refused_with_the_sentence(self):
        with mock.patch.object(batches, "MAX_BATCH", 50):
            done = self.tags_edit(add=["Trips/Coast"], selection_body={"ids": self.ids[:50]})
            self.assertEqual(50, done["changed"])
            refused = self.tags_edit(add=["Trips/Lakes"], selection_body={"ids": self.ids[:51]}, expect=400)
        self.assertEqual("Select up to 50 photos at a time (51 are selected).", refused["error"])
        self.assertNotIn("Trips/Lakes", self.tags(self.ids[0]))
        self.assertEqual(50, self.files.writes, "the refused request read and wrote nothing")

    def test_a_source_is_counted_once_the_excluded_are_out(self):
        with mock.patch.object(batches, "MAX_BATCH", 50):
            done = self.tags_edit(add=["Trips/Coast"], selection_body={"source": {"kind": "all"}, "excluded": self.ids[:10]})
            self.assertEqual((50, 10), (done["changed"], done["excluded"]), "60 less 10 is 50: within the limit")
            refused = self.tags_edit(add=["Trips/Lakes"], selection_body={"source": {"kind": "all"}, "excluded": self.ids[:9]}, expect=400)
        self.assertEqual("Select up to 50 photos at a time (51 are selected).", refused["error"])

    def test_the_question_before_a_delete_is_limited_the_same(self):
        with mock.patch.object(batches, "MAX_BATCH", 10):
            reply = self.client.post("/library/api/library/selection/delete-check", json={"selection": ALL})
        self.assertEqual(400, reply.status_code)
        self.assertIn("Select up to 10 photos at a time", reply.get_json()["error"])

    def test_a_tally_is_not_limited(self):
        with mock.patch.object(batches, "MAX_BATCH", 10):
            reply = self.client.post("/library/api/library/selection/tally", json={"selection": ALL})
        self.assertEqual((200, self.PHOTOS), (reply.status_code, reply.get_json()["total"]))


class OneAtATime(Bulk):
    def test_an_edit_that_fails_leaves_the_library_free_for_the_next(self):
        # A library that cannot be written is an exception out of the edit.
        with mock.patch.object(file_journal, "plan", side_effect=OSError("the library could not be written")):
            self.tags_edit(add=["Trips/Coast"], expect=500)
        self.assertEqual(0, batches.running_here())
        self.tags_edit(add=["Trips/Coast"])


class Interrupted(Bulk):
    """The request runs to its end on the server whether or not the page waits (a closed tab changes nothing). A process that dies
    part-way leaves the files it wrote written and journaled; the rest are planned, and the next change of photo files finishes
    them (file_changes.settle: the edit the person asked for is finished)."""

    def test_a_process_dying_in_the_middle_leaves_a_change_that_the_next_settle_finishes(self):
        def die(_path, n):
            if n == 30:
                raise Crash()
        self.files.on_write = die
        edit = bulk_edit.prepare(self.library, "tags", {"add": ["Trips/Coast"]})
        with self.assertRaises(Crash):
            bulk_edit.run(self.library, edit, self.ids, field_values.opened())
        self.assertEqual(0, batches.running_here(), "the line is free for the next batch")
        done = [photo_id for photo_id in self.ids if "Trips/Coast" in self.tags(photo_id)]
        self.assertEqual(29, len(done), "the files written before it are written")
        change = self.changes("bulk tags%")
        self.assertEqual(1, len(change))
        self.assertNotEqual("applied", change[0][2], "and the change says it is not finished")
        self.files.on_write = None
        self.assertEqual(1, file_changes.settle(self.library, field_values.opened()))
        self.assertEqual(self.PHOTOS, len([photo_id for photo_id in self.ids if "Trips/Coast" in self.tags(photo_id)]))
        self.assertEqual("applied", self.changes("bulk tags%")[0][2])
        for photo_id in self.ids:
            self.assertEqual(1, self.files.writes_of[paths.key(self.path(photo_id))], "no photo is written twice")

    def test_an_error_that_is_not_one_photos_is_a_500_with_a_fixed_sentence_naming_no_path(self):
        secret = "C:\\Users\\Someone\\Pictures\\Private Folder\\clip.jpg is locked by a program"
        with mock.patch.object(file_journal, "plan", side_effect=PermissionError(secret)):
            reply = self.tags_edit(add=["Trips/Coast"], expect=500)
        self.assertIn("PermissionError", reply["error"])
        self.assertNotIn("Private Folder", reply["error"])
        self.assertEqual(0, self.files.writes)

    def test_a_page_that_stops_waiting_changes_nothing_the_edit_is_done_when_the_request_returns(self):
        # The test client answers when the request is done, as the server does whether or not anyone is reading: what the request
        # wrote is in the files, the rows and the journal by then, with nothing left to settle.
        self.tags_edit(add=["Trips/Coast"])
        self.assertEqual(0, file_changes.settle(self.library, field_values.opened()))
        self.assertEqual("applied", self.changes("bulk tags%")[0][2])


class WhilePhotosMove(Bulk):
    def test_a_photo_deleted_before_the_write_is_skipped_and_counted_and_the_others_are_written(self):
        order = self.client.get("/library/api/library/ids", query_string={"kind": "all"}).get_json()["ids"]
        os.remove(self.path(order[40]))
        self.vl.conn.execute("DELETE FROM photos WHERE id = ?", (order[41],))
        self.vl.conn.commit()
        done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual((self.PHOTOS - 1, 1, self.PHOTOS - 2), (done["total"], done["skipped_missing"], done["changed"]),
                         "a row that is gone is not in the selection; a file that is gone is counted missing")
        self.assertIn("Trips/Coast", self.tags(order[59]), "the photos after the missing one are written")

    def test_a_file_edited_by_another_program_between_the_plan_and_the_write_is_reported_and_not_overwritten(self):
        target = self.path(self.ids[10])

        def other_program(path, n):
            # The second read of the file is the write's own check, after the plan was committed.
            if paths.key(path) == paths.key(target) and n == 2:
                self.files.keep_tags(target, ["Changed By Another Program"])
        self.files.on_read = other_program
        done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual((1, self.PHOTOS - 1), (done["error_count"], done["changed"]))
        self.assertEqual(self.ids[10], done["errors"][0]["id"])
        self.assertIn("changed since it was read", done["errors"][0]["why"])
        self.assertEqual(["Changed By Another Program"], self.files.tags_of(target), "never overwritten")

    def test_a_file_another_program_wrote_the_same_keyword_into_since_the_plan_is_taken_out_in_one_step(self):
        """Another program (a second window's edit) adds the keyword to one photo between the plan and its write. It is left
        alone, out of this change, its row saying what it holds, in one transaction: the process dying as that is recorded
        leaves no state between (done in this change too, whose undo would take back the other program's write); the
        undo of the change takes back only what it wrote. Break: done in one transaction and taken out in a second
        (the trunk before #1947: the crash at the second leaves it done)."""
        target, named = self.path(self.ids[10]), "photo %d:" % self.ids[10]

        def other_program(path, n):
            if paths.key(path) == paths.key(target) and n == 2:      # the write's own read, after the plan's
                self.files.keep_tags(target, ["Trips/Coast"])
        self.files.on_read = other_program
        real, recorded = db.write_with_connection, []

        def dies_at_its_second_write(path, work, label="database write"):
            if label.startswith(named):
                recorded.append(label)
                if len(recorded) == 2:
                    raise Crash()
            return real(path, work, label=label)
        try:
            with mock.patch.object(db, "write_with_connection", dies_at_its_second_write):
                done = self.tags_edit(add=["Trips/Coast"])
        except Crash:
            done = None
        states = self.vl.rows("SELECT state FROM change_files WHERE photo_id = ?", self.ids[10])
        self.assertEqual([], states, "the photo another program wrote is in the change")
        self.assertEqual((self.PHOTOS - 1, 0), (done["changed"], done["error_count"]))
        self.assertEqual(["Trips/Coast"], self.row_tags(self.ids[10]), "its row says what it holds")
        ((change_id, _op, status),) = self.changes("bulk tags%")
        self.assertEqual("applied", status)
        undone = journal.undo(self.library, change_id, apply=True, fields=field_values.opened())
        self.assertEqual((None, self.PHOTOS - 1), (undone.refused, undone.changed))
        self.assertEqual(["Trips/Coast"], self.tags(self.ids[10]), "the undo took back the other program's write")
        self.assertEqual([], self.tags(self.ids[11]))

    def test_and_so_is_one_written_after_a_crash_between_the_plan_and_its_write_when_the_next_start_settles(self):
        """The same, when the process dies after the plan is committed and before the photo's write: another program adds the
        same keyword to it, and the next start settles the change. A planned file was never written by this change (it is
        marked writing before its write), so one holding the change's after was written by another program: it is taken out,
        not done in this change too (whose undo would take the other program's keyword out). The settle itself dying as it
        takes the photo out leaves it planned, and the settle after that takes it out. Break: settle carried a planned file
        as one this change wrote."""
        target, named = self.path(self.ids[10]), "photo %d:" % self.ids[10]
        edit = bulk_edit.prepare(self.library, "tags", {"add": ["Trips/Coast"]})
        with mock.patch.object(file_changes, "_reached", side_effect=crash_at("plan committed")):
            with self.assertRaises(StoppedAt):
                bulk_edit.run(self.library, edit, self.ids, field_values.opened())
        self.files.keep_tags(target, self.tags(self.ids[10]) + ["Trips/Coast"])      # a second window's edit
        ((change_id, _op, status),) = self.changes("bulk tags%")
        self.assertEqual("planned", status)
        real = db.write_with_connection

        def dies_taking_it_out(path, work, label="database write"):
            if label.startswith(named):
                raise Crash()
            return real(path, work, label=label)
        with mock.patch.object(db, "write_with_connection", dies_taking_it_out):
            with self.assertRaises(Crash):
                file_changes.settle(self.library, field_values.opened())
        self.assertEqual([("planned",)], self.vl.rows("SELECT state FROM change_files WHERE photo_id = ?", self.ids[10]),
                         "the settle that died left the photo as it found it")
        self.vl.conn.execute("UPDATE changes SET owner = ? WHERE id = ?", (GHOST, change_id))   # that process is gone
        self.vl.conn.commit()
        self.assertEqual(1, file_changes.settle(self.library, field_values.opened()))
        self.assertEqual([], self.vl.rows("SELECT state FROM change_files WHERE photo_id = ?", self.ids[10]),
                         "the photo another program wrote is in the change")
        self.assertEqual(self.row_tags(self.ids[10]), self.tags(self.ids[10]), "its row says what it holds")
        self.assertEqual(0, self.files.writes_of.get(paths.key(target), 0), "and it was never written by the change")
        self.assertEqual("applied", self.changes("bulk tags%")[0][2])
        undone = journal.undo(self.library, change_id, apply=True, fields=field_values.opened())
        self.assertEqual((None, self.PHOTOS - 1), (undone.refused, undone.changed))
        self.assertIn("Trips/Coast", self.tags(self.ids[10]), "the undo took the other program's keyword out")
        self.assertNotIn("Trips/Coast", self.tags(self.ids[11]))

    def test_a_file_replaced_by_another_is_written_as_the_file_it_now_is(self):
        replaced = self.path(self.ids[4])
        self.files.fields[paths.key(replaced)] = {"EXIF:DateTimeOriginal": self.taken[self.ids[4]]}
        self.files.keep_tags(replaced, ["From The Replacement"])
        self.tags_edit(add=["Trips/Coast"])
        self.assertEqual(["From The Replacement", "Trips/Coast"], self.files.tags_of(replaced))


class WhatGoesWrong(Bulk):
    def test_an_unreadable_file_is_an_error_entry_and_the_others_go_on(self):
        self.files.unreadable.add(paths.key(self.path(self.ids[5])))
        done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual((1, self.PHOTOS - 1, 0), (done["error_count"], done["changed"], done["skipped_missing"]))
        self.assertEqual(self.ids[5], done["errors"][0]["id"])
        self.assertEqual("p005.jpg", done["errors"][0]["name"])
        self.assertTrue(done["errors"][0]["why"])

    def test_a_write_that_fails_does_not_stop_the_others(self):
        self.files.fails.add(paths.key(self.path(self.ids[2])))
        done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual((1, self.PHOTOS - 1), (done["error_count"], done["changed"]))
        self.assertIn("locked", done["errors"][0]["why"])
        self.assertEqual(["Trips/Coast"], self.tags(self.ids[59]), "the photos after the failure are written")

    def test_only_the_first_fifty_errors_are_named_and_all_are_counted(self):
        self.files.unreadable.update(paths.key(self.path(photo_id)) for photo_id in self.ids[:55])
        done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual((55, 50, self.PHOTOS - 55), (done["error_count"], len(done["errors"]), done["changed"]))

    def test_a_name_and_a_reason_are_kept_to_two_hundred_characters(self):
        target = self.path(self.ids[3])

        def fails(path, _n):
            if paths.key(path) == paths.key(target):
                raise RuntimeError("y" * 500)
        self.files.on_write = fails
        done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual(200, len(done["errors"][0]["why"]))

    def test_photos_on_a_share_that_does_not_answer_are_errors_not_sent_to_exiftool_and_the_others_are_written(self):
        away = {paths.key(self.path(photo_id)) for photo_id in self.ids[:6]}
        real = shares.stamp_of

        def stamp_of(path):
            return shares.UNANSWERED if paths.key(path) in away else real(path)
        with mock.patch.object(shares, "stamp_of", stamp_of):
            done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual((6, self.PHOTOS - 6, 0), (done["error_count"], done["changed"], done["unchanged"]))
        self.assertIn("share that did not answer", done["errors"][0]["why"])
        for key in away:
            self.assertNotIn(key, self.files.reads, "ExifTool was never asked to read a file on the share that is away")

    def test_a_whole_share_away_is_every_photo_an_error_at_once_and_nothing_is_read(self):
        with mock.patch.object(shares, "stamp_of", return_value=shares.UNANSWERED):
            done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual((self.PHOTOS, 0), (done["error_count"], done["changed"]))
        self.assertEqual({}, self.files.reads)

    def test_a_root_this_machine_does_not_place_is_the_gates_409_before_the_route_runs(self):
        with mock.patch("tagpup.web.roots_gate.problem_of", return_value="This machine does not place the root pictures."):
            reply = self.post({"op": "tags", "selection": ALL, "params": {"add": ["A"]}})
        self.assertEqual((409, True), (reply.status_code, reply.get_json()["roots_problem"]))
        self.assertEqual(0, self.files.writes)


class TheTableAnswersAsTheLibrary(Bulk):
    """A test on the table says what the library's writer would: the same write of a copy of a real JPEG, by the
    library's own rewrite and by the table, ends the same way, and the table keeps nothing of a write not made. Fails on
    the table before X5 piece 4: it wrote a field no editor writes and two texts into a caption, and moved its new file
    over a photo another program had written meanwhile."""
    PHOTOS = 1

    def ends(self, values, another_program, librarys):
        """(what a write of `values` into a copy of the photo raised, or None; the copy's bytes after it; whether the
        table's fields of the copy changed), by the library's own rewrite (`librarys`) or the table's."""
        copy = os.path.join(os.path.dirname(self.path(self.ids[0])), "librarys.jpg" if librarys else "tables.jpg")
        shutil.copyfile(self.path(self.ids[0]), copy)
        self.files.hold(copy, XMP__Description="Boats at dusk")
        before = dict(self.files.fields[paths.key(copy)])
        writer = mock.patch.object(field_values, "_rewritten", LIBRARYS_REWRITE) if librarys else contextlib.nullcontext()
        raised = None
        with writer, field_values.opened() as fields:
            try:
                fields.write(copy, values, scratch_written=(lambda: another_program(copy)) if another_program else None)
            except (Refused, RuntimeError) as error:
                raised = (type(error).__name__, str(error))
        self.assertIsNone(shares.stamp_of(in_place.scratch_of(copy)), "a new file was left beside the photo")
        with open(copy, "rb") as handle:
            return raised, handle.read(), self.files.fields[paths.key(copy)] != before

    def assert_alike(self, values, another_program=None):
        librarys = self.ends(values, another_program, librarys=True)
        self.assertIsNotNone(librarys[0], "the library's rewrite made the write: nothing refused to compare")
        self.assertEqual(librarys, self.ends(values, another_program, librarys=False),
                         "the table ended the write otherwise than the library, or kept a write not made")

    def test_a_field_no_editor_writes_is_refused_by_the_table_too(self):
        self.assert_alike({"XMP:Rating": "5"})

    def test_two_texts_in_a_field_holding_one_are_refused_by_the_table_too(self):
        self.assert_alike({"XMP:Description": ["Boats at dusk", "Gulls at noon"]})

    def test_a_photo_another_program_wrote_meanwhile_is_not_written_over_by_the_table_either(self):
        def another_program(path):
            # A comment segment laid after SOI: the bytes outside the picture are no longer what the rewrite read.
            with open(path, "rb") as handle:
                data = handle.read()
            with open(path, "wb") as handle:
                handle.write(data[:2] + bytes((0xFF, 0xFE, 0, 6)) + b"Quay" + data[2:])
        self.assert_alike({"XMP:Subject": ["Trips/Coast"]}, another_program)


class People(Bulk):
    def setUp(self):
        super().setUp()
        # Rowan is in the tree once; Wren twice, under one people root: where to file her is a question.
        self.vl.tree("People/Friends/Wren Halloway", face_root="People")
        self.rowan = ["Rowan Thackeray"]

    def test_a_person_is_filed_as_the_chip_files_them_and_no_node_is_made(self):
        nodes = self.vl.rows("SELECT COUNT(*) FROM tag_taxonomy")
        done = self.edit("people", {"ids": self.ids[:4]}, {"add": self.rowan})
        self.assertEqual(4, done["changed"])
        for photo_id in self.ids[:4]:
            self.assertIn("People/Rowan Thackeray", self.tags(photo_id))
        self.assertEqual(nodes, self.vl.rows("SELECT COUNT(*) FROM tag_taxonomy"))
        self.assertEqual(("bulk people", "applied"), self.changes("bulk people%")[0][1:])

    def test_a_name_the_tree_does_not_hold_is_filed_under_the_one_people_root_and_given_its_one_node(self):
        nodes = self.vl.rows("SELECT COUNT(*) FROM tag_taxonomy")
        self.edit("people", {"ids": self.ids[:2]}, {"add": ["Cora Ingersoll"]})
        self.assertIn("People/Cora Ingersoll", self.tags(self.ids[0]))
        # DECISIONS 2026-10-11: a name with no node gets one (taxonomy.ensure_node, via derived.make_nodes), and one only.
        self.assertEqual([(nodes[0][0] + 1,)], self.vl.rows("SELECT COUNT(*) FROM tag_taxonomy"))
        self.node("People/Cora Ingersoll")    # is there: the tag has its id

    def test_a_keyword_that_only_shares_the_persons_leaf_is_not_them_and_the_person_is_added(self):
        # By the id of their node alone (#1394): it was "already named by their leaf, whatever the path", and not written.
        self.files.keep_tags(self.path(self.ids[1]), ["Family/Rowan Thackeray"])
        done = self.edit("people", {"ids": [self.ids[1], self.ids[2]]}, {"add": self.rowan})
        self.assertEqual((2, 0), (done["changed"], done["unchanged"]))
        self.assertEqual(["Family/Rowan Thackeray", "People/Rowan Thackeray"], self.tags(self.ids[1]))
        self.assertEqual(["People/Rowan Thackeray"], self.tags(self.ids[2]))

    def test_a_person_filed_in_two_places_is_refused_up_front_with_a_sentence(self):
        reply = self.edit("people", params={"add": ["Wren Halloway"]}, expect=400)
        self.assertIn("More than one person is called", reply["error"])
        # Given the path, it is no question.
        done = self.edit("people", {"ids": self.ids[:1]}, {"add": ["People/Friends/Wren Halloway"]})
        self.assertEqual(1, done["changed"])
        self.assertIn("People/Friends/Wren Halloway", self.tags(self.ids[0]))

    def test_a_blank_name_is_refused(self):
        for params in ({"add": [""]}, {"add": ["   "]}, {"remove": ["\t"]}):
            self.edit("people", params=params, expect=400)

    def node(self, tag):
        return self.vl.rows("SELECT id FROM tag_taxonomy WHERE tag = ?", tag)[0][0]

    def test_two_people_called_alike_are_two_people_an_edit_adds_by_id(self):
        """A name two people have is refused (which one?); their ids are two persons, and a file that names the first by its
        leaf still gets the second."""
        self.vl.tree("People/Family/Sam", "People/Friends/Sam", face_root="People")
        reply = self.edit("people", params={"add": ["Sam"]}, expect=400)
        self.assertIn("More than one person is called", reply["error"])
        family, friends = self.node("People/Family/Sam"), self.node("People/Friends/Sam")
        self.files.keep_tags(self.path(self.ids[0]), ["People/Family/Sam"])
        done = self.edit("people", {"ids": self.ids[:2]}, {"add_ids": [friends]})
        self.assertEqual(2, done["changed"])
        self.assertEqual(["People/Family/Sam", "People/Friends/Sam"], sorted(self.tags(self.ids[0])))
        self.assertEqual(["People/Friends/Sam"], self.tags(self.ids[1]))
        again = self.edit("people", {"ids": self.ids[:2]}, {"add_ids": [friends]})
        self.assertEqual((0, 2), (again["changed"], again["unchanged"]), "a person the file names by their node is not added again")
        self.edit("people", {"ids": self.ids[:1]}, {"remove_ids": [family]})
        self.assertEqual(["People/Friends/Sam"], self.tags(self.ids[0]), "only the one picked is taken off")

    def test_an_id_that_is_nobodys_or_a_groups_is_refused_before_a_photo_is_touched(self):
        self.vl.tree("People/Family/Sam", face_root="People")
        group = self.node("People/Family")
        self.edit("people", params={"add_ids": [99999]}, expect=404)
        self.edit("people", params={"add_ids": [group]}, expect=400)
        for bad in ("7", 1.5, True, None):
            self.edit("people", params={"add_ids": [bad]}, expect=400)
        self.assertEqual(["Old/Stuff"], self.tags(self.ids[0]), "the file is as it was")

    def test_taking_a_person_off_takes_every_way_the_tree_files_them(self):
        self.files.keep_tags(self.path(self.ids[1]), ["People/Wren Halloway", "People/Friends/Wren Halloway", "Trips/Coast"])
        self.edit("people", {"ids": [self.ids[1]]}, {"remove": ["Wren Halloway"]})
        self.assertEqual(["Trips/Coast"], self.tags(self.ids[1]))


class RunsAnOlderVersionRecorded(Bulk):
    """Until this version an edit was a JOB, recorded in `job_runs` as 'bulk edit' with its counts. Those rows stay (no migration):
    the Activity page still lists them, a restart's abandoned one included, and nothing else reads them."""

    def old_run(self, outcome, counts):
        found = self.vl.conn.execute(
            "INSERT INTO job_runs (job, library, started, outcome, changed, owner) VALUES ('bulk edit', 'library', ?, ?, ?, ?)",
            (job_runs.stamp(time.time() - 3600), outcome, json.dumps(counts), GHOST if outcome == "running" else None)).lastrowid
        self.vl.conn.commit()
        return found

    def test_the_activity_page_lists_them_whatever_became_of_them(self):
        done = self.old_run("done", {"op": "tags", "job": 5, "total": 60, "done": 60, "changed": 60, "state": "done",
                                     "what": "bulk tags: add 1 tag(s), 60 of 60 photos"})
        abandoned = self.old_run("running", {"op": "tags", "job": 6, "total": 60, "done": 25, "changed": 25, "state": "running",
                                             "what": "bulk tags: add 1 tag(s), 25 of 60 photos"})
        bare = self.old_run("failed", {})
        listed = {entry["id"]: entry for entry in activity.timeline(self.library) if entry["kind"] == "job"}
        self.assertEqual({done, abandoned, bare}, set(listed))
        self.assertEqual("done", listed[done]["outcome"])
        self.assertEqual("bulk tags: add 1 tag(s), 60 of 60 photos", listed[done]["what"])
        self.assertEqual("bulk edit", listed[bare]["what"], "a run with no sentence is named for its job")
        self.assertEqual(200, self.client.get("/library/api/activity/jobs").status_code)

    def test_a_new_edit_is_not_refused_by_an_old_run_and_leaves_no_run_of_its_own(self):
        self.old_run("running", {"op": "tags", "job": 6, "total": 60, "done": 25, "changed": 25, "state": "running"})
        done = self.tags_edit(add=["Trips/Coast"])
        self.assertEqual(self.PHOTOS, done["changed"])
        self.assertEqual(1, self.vl.rows("SELECT COUNT(*) FROM job_runs")[0][0])

    def test_naming_faces_is_not_held_back_by_an_old_run(self):
        from tagpup.jobs import naming_faces
        self.old_run("running", {"op": "tags", "job": 6, "total": 60, "done": 25, "changed": 25, "state": "running"})
        self.assertEqual([], naming_faces.other_work(self.library))


class ASelectionByPath(Bulk):
    """A folder opened in Organize names its photos by path, as its scan holds them: a delete of them is the library view's
    delete (the question, its token, the Bin, the chunks), the paths looked up on the server in the library's rows
    (selection.resolve through store.roots.photo_ids_at). The library holds a root, as the live ones do: its rows are
    `@pictures/...` and the page sends this PC's absolute paths. The Recycle Bin is the test's (nothing reaches the owner's).
    Scenario V7 (the selection a bulk edit reads)."""

    def setUp(self):
        super().setUp()
        rl.convert_to_root(self.vl.path, self.vl.pictures)
        self.sent = []
        self.on_recycle = None
        patcher = mock.patch("tagpup.files.recycle_bin.send_to_recycle_bin", side_effect=self.recycle)
        patcher.start()
        self.addCleanup(patcher.stop)

    def recycle(self, path):
        self.sent.append(path)
        if self.on_recycle:
            self.on_recycle(len(self.sent))
        os.remove(path)
        return True

    def native(self, photo_id):
        """The photo's path as the page has it (this PC's, absolute), not as its row holds it."""
        return os.path.join(self.vl.pictures, "2024 %s" % "AB"[self.ids.index(photo_id) % 2], "p%03d.jpg" % self.ids.index(photo_id))

    def check(self, chosen, expect=200):
        reply = self.client.post("/library/api/library/selection/delete-check", json={"selection": chosen})
        self.assertEqual(expect, reply.status_code, reply.get_json())
        return reply.get_json()

    def delete(self, chosen, token=None, expect=200):
        """Delete as the page does: asked first, then started with the answer's token."""
        token = token or self.check(chosen)["token"]
        reply = self.post({"op": "delete", "selection": chosen, "params": {"token": token}})
        self.assertEqual(expect, reply.status_code, reply.get_json())
        return reply.get_json()

    def held(self, ids):
        found = {row[0] for row in self.vl.rows("SELECT id FROM photos")}
        return [photo_id for photo_id in ids if photo_id in found]

    def test_the_photos_at_the_paths_in_any_spelling_go_to_the_bin_with_their_rows_and_no_other(self):
        chosen = self.ids[:3]
        self.assertTrue(self.path(chosen[0]).startswith(paths.ROOT_MARK), "rows are the root's, as on the live libraries")
        natives = [self.native(photo_id) for photo_id in chosen]
        spelled = [natives[0], natives[1].replace(os.sep, "/").upper(), natives[2].lower()]
        tallied = self.client.post("/library/api/library/selection/tally", json={"selection": {"paths": spelled}}).get_json()
        self.assertEqual(3, tallied["total"], "the panel's tally reads the same photos")
        asked = self.check({"paths": spelled})
        self.assertEqual((3, asked["token"]), (asked["total"], selection.token_of(chosen)), "the token is of the ids the paths are")
        done = self.delete({"paths": spelled}, asked["token"])
        self.assertEqual((3, 3, 3, 0, 0), (done["total"], done["requested"], done["changed"], done["missing"], done["error_count"]))
        self.assertEqual([], self.held(chosen), "the rows went with the files")
        self.assertFalse([path for path in natives if os.path.exists(path)])
        self.assertEqual(sorted(map(paths.key, natives)), sorted(map(paths.key, self.sent)))
        self.assertEqual(self.ids[3:], self.held(self.ids[3:]), "nothing else is touched")

    def test_a_file_the_library_has_no_row_of_is_missing_and_left_and_only_such_files_are_nothing_to_delete(self):
        fresh = os.path.join(self.vl.pictures, "2024 A", "copied_in.jpg")        # copied in, not indexed yet
        make_jpeg(fresh, (10, 20, 30), (16, 16))
        chosen = {"paths": [fresh, self.native(self.ids[0]), self.native(self.ids[1])]}
        asked = self.check(chosen)
        self.assertEqual((2, 1), (asked["total"], asked["missing"]), "the question is told the file it leaves alone")
        done = self.delete(chosen, asked["token"])
        self.assertEqual((2, 3, 1, 2), (done["total"], done["requested"], done["missing"], done["changed"]))
        self.assertTrue(os.path.exists(fresh), "never deleted")
        alone = self.check({"paths": [fresh]})
        self.assertEqual((0, 1), (alone["total"], alone["missing"]))
        refused = self.delete({"paths": [fresh]}, expect=400)
        self.assertEqual("The selection holds no photos.", refused["error"])
        self.assertEqual(sorted(paths.key(self.native(photo_id)) for photo_id in self.ids[:2]),
                         sorted(paths.key(path) for path in self.sent))

    def test_a_photo_indexed_again_between_the_question_and_the_start_refuses_the_delete_and_nothing_goes(self):
        chosen = {"paths": [self.native(photo_id) for photo_id in self.ids[:3]]}
        asked = self.check(chosen)
        # Its row gone and made again by the index (a sync that lost it and found it): the same path, a new photo.
        self.vl.conn.execute("DELETE FROM photos WHERE id = ?", (self.ids[1],))
        self.vl.conn.commit()
        again = db.write_with_connection(self.vl.path, lambda conn: photo_rows.add_read(conn, self.native(self.ids[1]), {}),
                                         label="test: indexed again")
        self.assertNotEqual(self.ids[1], again)
        refused = self.delete(chosen, asked["token"], expect=409)
        self.assertEqual(bulk_edit.CHANGED, refused["error"])
        self.assertEqual([], self.sent, "nothing deleted")
        self.assertEqual(0, batches.running_here(), "nothing begun")
        self.assertEqual(3, self.delete(chosen)["changed"], "asked again, it deletes the photos the paths are now")

    def test_what_names_no_photos_by_path_is_a_400_with_its_sentence_and_nothing_goes(self):
        one = self.native(self.ids[0])
        refused = {
            "more than may be named": ({"paths": [one, self.native(self.ids[1]), self.native(self.ids[2])]}, "at most 2 may be named"),
            "not text": ({"paths": [one, self.ids[1]]}, "as text"),
            "not a list": ({"paths": one}, "a list of photos' paths"),
            "a row's own form": ({"paths": [one, "@pictures/2024 A/p001.jpg"]}, "full paths on this computer"),
            "a relative path": ({"paths": ["p001.jpg"]}, "full paths on this computer"),
            "a photo twice": ({"paths": [one, one.replace(os.sep, "/").upper()]}, "names a photo twice"),
            "with ids": ({"paths": [one], "ids": [self.ids[1]]}, "one of them, not two"),
            "with a source": ({"paths": [one], "source": {"kind": "all"}}, "one of them, not two"),
            "with excluded": ({"paths": [one], "excluded": [self.ids[1]]}, "goes with a source"),
        }
        with mock.patch.object(selection, "MAX_LISTED", 2):
            for what, (chosen, sentence) in refused.items():
                with self.subTest(what):
                    self.assertIn(sentence, self.check(chosen, expect=400)["error"])
                    self.assertIn(sentence, self.delete(chosen, "0" * 64, expect=400)["error"])
        with mock.patch.object(batches, "MAX_BATCH", 2):
            over = {"paths": [self.native(photo_id) for photo_id in self.ids[:3]]}
            self.assertIn("Select up to 2 photos at a time (3 are selected)", self.check(over, expect=400)["error"])
        self.assertEqual(([], self.ids), (self.sent, self.held(self.ids)))

    def test_a_photo_on_a_share_that_does_not_answer_is_an_error_and_the_others_go(self):
        away, real = paths.key(self.native(self.ids[1])), shares.stamp_of
        with mock.patch.object(shares, "stamp_of", lambda path: shares.UNANSWERED if paths.key(path) == away else real(path)):
            done = self.delete({"paths": [self.native(photo_id) for photo_id in self.ids[:3]]})
        self.assertEqual((2, 1), (done["changed"], done["error_count"]))
        self.assertEqual((self.ids[1], "p001.jpg", file_changes.AWAY_WHY), tuple(done["errors"][0][key] for key in ("id", "name", "why")))
        self.assertEqual([self.ids[1]], self.held(self.ids[:3]))


if __name__ == "__main__":
    unittest.main()
