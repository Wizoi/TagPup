"""The owner cancels a gathering (Integration, I43; docs/plans/gather-redesign.md, S2; DECISIONS 2026-12-18): every
photo not yet saved is let go, kept ones too, the guest link closed, and the same items can be brought again by a new
gathering; photos already saved stay. A backfill holding one kept, pending, turned-down and duplicate photo (the live
gathering's shape) is cancelled whole; a cancel while its fetch runs writes the end and lets go once the fetch stops,
taking in nothing after; two presses at once end it once and let nothing go twice; Cancel then Finish and Finish then
Cancel are each told how it ended; Save in one tab and Cancel in another at once, either order, saves or lets go
each kept photo whole, never both (a Cancel waits for a save under way, a save after a Cancel places nothing and is told
it was cancelled, a save of a gathering not there is told so); an update cut off
after the end lets go on the next end asked or the next start (a guest's chunk arriving as the link closes: the I41 file,
tests/test_a_guest_drops_files_into_a_gathering.py).

Google is faked at tagpup.services.https_json, the accounts connected through the real flow (the I39 file's AGathering); a library in a home of its own, Flask's test client. Fictional names only.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_gathering_fetched_reviewed_and_imported import AGathering  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import holding  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import gather_fetch, gather_import, gatherings  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.store import gather_review as review  # noqa: E402


#: Where the guest's requests come from, as the drop link's routes give it.
GUEST_ADDRESS = "100.64.0.7"


def soon(days=7):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class ABackfillCancelled(AGathering):
    """A backfill (no folder), as the live gathering the owner cancels: one kept, the rest pending, turned down or a
    duplicate, a drop link open."""

    def setUp(self):
        super().setUp()
        self.gathering = self.post("create", folder=None, window_start="2026-11-22T00:00:00Z",
                                   window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.gather_path = gather.file_in(self.home.data)
        self.holding = gather_import.holding_folder(self.gather_path)
        self.account = self.connect("google", "g-1", "wren@example.org")

    def fetched(self, count):
        self.picks(count)
        self.add_picker(self.account)
        self.wait()
        return [c["id"] for c in self.queue(limit=50)]

    def rows(self, query, *args):
        return gather.read(self.gather_path, lambda conn: conn.execute(query, args).fetchall())

    def held(self):
        return holding.held_names(self.holding)

    def cancel(self, expect=200):
        return self.post("cancel", expect, id=self.gathering)


class TheOwnerCancelsABackfill(ABackfillCancelled):

    def test_every_unsaved_file_is_let_go_kept_ones_too_and_the_link_closed(self):
        kept, pending, rejected, duplicate = self.fetched(4)
        self.post("decide", id=self.gathering, candidates=[kept], status="approved")
        self.post("decide", id=self.gathering, candidates=[rejected], status="rejected")
        gather.write(self.gather_path, lambda conn: gather.set_status(conn, duplicate, gather.DUPLICATE))
        drop.make(self.home.data, self.gathering, soon())
        size = self.rows("SELECT SUM(size) FROM candidates WHERE gathering_id = ?", self.gathering)[0][0]
        self.assertEqual(4, len(self.held()))

        cancelled = self.cancel()
        self.assertEqual((4, 4, size, 1, False),
                         (cancelled["changed"], cancelled["files"], cancelled["bytes"], cancelled["link_closed"],
                          cancelled["fetching"]), cancelled)
        self.assertEqual([], self.held())
        self.assertEqual("cancelled", gather.read(self.gather_path, lambda conn: review.how_ended(conn, self.gathering)))
        self.assertEqual({kept: "approved", pending: "pending", rejected: "rejected", duplicate: "duplicate"},
                         dict(self.rows("SELECT id, status FROM candidates WHERE gathering_id = ?", self.gathering)),
                         "what was decided is kept as the record; only the files are let go")
        shown = self.get("one", id=self.gathering)["gathering"]
        self.assertEqual((False, shown["finished_at"]), (shown["open"], shown["cancelled_at"]))
        self.assertIsNotNone(shown["cancelled_at"])
        refused = self.post("decide", 400, id=self.gathering, candidates=[pending], status="approved")
        self.assertEqual(gatherings.CANCELLED, refused["error"], "said as cancelled, not finished")

    def test_a_new_gathering_brings_a_cancelled_candidates_item_again(self):
        kept, _pending = self.fetched(2)
        self.post("decide", id=self.gathering, candidates=[kept], status="approved")
        self.cancel()
        self.gathering = self.post("create", folder=None, window_start="2026-11-22T00:00:00Z",
                                   window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.add_picker(self.account)
        self.wait()
        again = self.rows("SELECT remote_id FROM candidates WHERE gathering_id = ? ORDER BY remote_id", self.gathering)
        self.assertEqual([("pick-0",), ("pick-1",)], again, "the cancelled one's items, kept one too, fetched again")
        self.assertEqual(2, len(self.held()))


class TwoEndsAtOnce(ABackfillCancelled):

    def test_two_presses_of_cancel_end_it_once_and_let_nothing_go_twice(self):
        self.fetched(3)
        real, second = holding.released, []

        def pressed_again(folder, names, wait=None):   # the second press lands while the first lets its files go
            if not second:
                second.append(None)
                second[0] = self.cancel(409)
            return real(folder, names, wait)
        with mock.patch.object(holding, "released", pressed_again):
            first = self.cancel()
        self.assertEqual("cancelled", second[0]["ended"], second[0])
        self.assertIn("cancelled already", second[0]["error"])
        self.assertEqual(3, first["files"] + second[0]["files"], "each file let go by one press, said by that one")
        self.assertEqual([], self.held())

    def test_cancel_then_finish_and_finish_then_cancel_are_each_told_how_it_ended(self):
        self.fetched(1)
        self.cancel()
        self.assertEqual("cancelled", self.post("finish", 409, id=self.gathering)["ended"])
        other = self.post("create", folder=None, window_start="2026-11-22T00:00:00Z",
                          window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.post("finish", id=other)
        told = self.post("cancel", 409, id=other)
        self.assertEqual(("finished", 0), (told["ended"], told["files"]))


class ACancelWhileItsFetchRuns(ABackfillCancelled):

    def test_the_end_is_written_first_and_the_files_let_go_once_the_fetch_stops(self):
        self.picks(3)
        real_take, said = gather_fetch._Run._take, []

        def take(run, *args, **kwargs):   # the owner presses Cancel as the second item arrives
            if run.cursor.get("fetched") == 1 and not said:
                said.append(gatherings.end(self.vl.library, self.home.data, self.gathering, gatherings.CANCEL,
                                           fetching=fetch_job.FETCHER.fetching))
                self.assertEqual(1, len(self.held()), "nothing let go while the fetch runs")
            return real_take(run, *args, **kwargs)
        with mock.patch.object(gather_fetch._Run, "_take", take):
            self.add_picker(self.account)
            self.wait()
        self.assertEqual((0, True), (said[0].details["files"], said[0].details["fetching"]))
        self.assertEqual(1, len(self.rows("SELECT id FROM candidates WHERE gathering_id = ?", self.gathering)),
                         "nothing taken in after the end")
        self.assertEqual([], self.held(), "let go once the fetch stopped")
        self.assertEqual([], os.listdir(os.path.join(self.holding, holding.PARTS)), "nor its item under way kept")

    def test_finish_is_still_refused_while_it_is_fetched(self):
        self.fetched(1)
        with mock.patch.object(fetch_job.FETCHER, "fetching", return_value=True):
            self.post("finish", 409, id=self.gathering)
        self.assertIsNone(gather.read(self.gather_path, lambda conn: review.how_ended(conn, self.gathering)))


class SaveAndCancelAtOnce(ABackfillCancelled):
    """Save pressed in one tab (the phone, a second tab) and Cancel on the desktop at the same moment."""

    def save(self, expect=200):
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            return self.post("import", expect, id=self.gathering, folder=self.folder)

    def told_cancelled(self, saved, kept):
        """The save refused whole with the Cancel's sentence: no kept photo shown as settled, nothing placed."""
        self.assertEqual(gatherings.CANCELLED, saved["error"], saved)
        self.assertNotIn("skipped", saved, "no kept photo shown as settled")
        self.assertEqual([], os.listdir(self.folder), "nothing copied from a cancelled gathering's candidate")
        self.assertEqual([("approved", None, None)],
                         self.rows("SELECT status, imported_photo_id, import_name FROM candidates WHERE id = ?", kept))

    def test_a_save_under_way_holds_the_cancel_off_until_it_ends(self):
        kept, _pending = self.fetched(2)
        self.post("decide", id=self.gathering, candidates=[kept], status="approved")
        real, told = holding.copy_into, []

        def cancel_mid_copy(*args, **kwargs):   # Cancel lands while the save copies: its name is recorded
            told.append(self.cancel(409))
            return real(*args, **kwargs)
        with mock.patch.object(holding, "copy_into", cancel_mid_copy):
            saved = self.save()
        self.assertEqual((1, 1), (told[0]["saving"], saved["changed"]), (told, saved))
        self.assertIn("being saved", told[0]["error"])
        self.assertEqual(["IMG_0000.jpg"], os.listdir(self.folder))
        cancelled = self.cancel()
        self.assertEqual(1, cancelled["files"], "the one not saved let go; the saved one stays in the folder")
        self.assertEqual([], self.held())

    def test_a_cancel_landing_after_the_save_read_its_kept_ones_is_told_as_cancelled_and_nothing_copied(self):
        kept, _pending = self.fetched(2)
        self.post("decide", id=self.gathering, candidates=[kept], status="approved")
        real, cancelled = gather_import._free_name, []

        def cancel_first(*args, **kwargs):   # Cancel lands after the save read its kept ones, before it names one
            cancelled.append(self.cancel())
            return real(*args, **kwargs)
        with mock.patch.object(gather_import, "_free_name", cancel_first):
            saved = self.save(400)
        self.assertEqual(2, cancelled[0]["files"], cancelled)
        self.told_cancelled(saved, kept)

    def test_a_cancel_landing_before_a_save_that_shares_its_bytes_with_an_open_gathering_places_nothing(self):
        kept, _pending = self.fetched(2)
        self.post("decide", id=self.gathering, candidates=[kept], status="approved")
        # one photo sent to two gatherings: a guest drops the same bytes at the other, open one's link, so the Cancel
        # keeps the held file
        other = self.post("create", folder=None, window_start="2026-11-22T00:00:00Z",
                          window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        held_name = self.rows("SELECT held_name FROM candidates WHERE id = ?", kept)[0][0]
        with open(holding.path_of(self.holding, held_name), "rb") as handle:
            data = handle.read()
        made = drop.make(self.home.data, other, soon())
        link = drop.lookup(self.home.data, made["token"], GUEST_ADDRESS)
        guest = drop.welcome(self.home.data, link, made["token"], "Ivy Marlow", GUEST_ADDRESS)["guest"]
        upload = drop.begin(self.home.data, link, made["token"], guest, "IMG_0000.jpg", len(data), GUEST_ADDRESS)["upload"]
        self.assertTrue(drop.receive(self.home.data, link, upload, 0, data, GUEST_ADDRESS)["taking_in"])
        self.assertEqual(1, drop.take_in_whole(self.home.data, other, lambda: False), "the fetch job's pass takes it in")
        self.assertEqual([(held_name,)], self.rows("SELECT held_name FROM candidates WHERE gathering_id = ?", other))
        real, cancelled = gather_import._free_name, []

        def cancel_first(*args, **kwargs):   # Cancel lands after the save read its kept ones, before it names one
            cancelled.append(self.cancel())
            return real(*args, **kwargs)
        with mock.patch.object(gather_import, "_free_name", cancel_first):
            saved = self.save(400)
        self.assertEqual(1, cancelled[0]["files"], "the other gathering's candidate keeps the shared held file")
        self.assertIn(held_name, self.held())
        self.told_cancelled(saved, kept)

    def test_a_save_pressed_in_a_tab_opened_before_the_cancel_is_told_it_was_cancelled(self):
        kept, _pending = self.fetched(2)
        self.post("decide", id=self.gathering, candidates=[kept], status="approved")
        self.cancel()
        self.told_cancelled(self.post("import", 400, id=self.gathering, folder=self.folder), kept)

    def test_a_save_of_a_gathering_not_there_is_told_so(self):
        kept, _pending = self.fetched(2)
        self.post("decide", id=self.gathering, candidates=[kept], status="approved")
        told = self.post("import", 404, id=self.gathering + 1000, folder=self.folder)   # a stale id, another library's
        self.assertEqual(gatherings.NO_SUCH, told["error"])
        self.assertEqual([], os.listdir(self.folder))


class AnUpdateMidCancel(ABackfillCancelled):

    def cut_off(self):
        """A cancel whose process ended after its write, before its files were let go."""
        with mock.patch.object(gatherings, "let_go_of_ended", side_effect=SystemExit("the server updated")):
            with self.assertRaises(SystemExit):
                gatherings.end(self.vl.library, self.home.data, self.gathering, gatherings.CANCEL,
                               lambda _id: False)
        self.assertEqual("cancelled", gather.read(self.gather_path, lambda conn: review.how_ended(conn, self.gathering)))
        self.assertEqual(2, len(self.held()))

    def test_the_next_cancel_asked_lets_go_of_what_it_left(self):
        self.fetched(2)
        self.cut_off()
        told = self.cancel(409)
        self.assertEqual(("cancelled", 2), (told["ended"], told["files"]))
        self.assertEqual([], self.held())

    def test_the_next_start_sweeps_what_it_left(self):
        self.fetched(2)
        self.cut_off()
        self.assertEqual(2, gather_import.swept(self.gather_path))
        self.assertEqual([], self.held())


if __name__ == "__main__":
    unittest.main()
