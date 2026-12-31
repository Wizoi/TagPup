"""The owner ends a gathering at its step 4 with its one button (Integration, I51; DECISIONS 2026-12-19, "A GATHERING ENDS AT
ITS STEP 4, FINISH, WITH ONE BUTTON"; docs/plans/gather-redesign.md, Y10): POST /api/gather/finish saves the kept ones
not yet saved through the one Save, then finishes through the one end, only when every one was placed. Save 2 and
finish with every write landing; one write refused (the share stops answering after the first), so it stays open, the
count right, and the next press carries on and finishes; a Save the share does not answer at all, nothing finished; two
presses at once, one Save and one finish; one kept in another tab between the Save and the end, stopped at
`still_approved` with its held file kept; the server stopping between the Save and the end, never finished half; a
gathering not there, 404 saying nothing saved; the
guest link open, closed by the finish and said; a guest's photo told "Sent." and not yet taken in as the owner presses
Save 2 and finish: the two saved, the end refused with its count and the link closed, the photo in the review, and the
next press finishes (DECISIONS 2026-12-31); nothing kept, a plain Finish; a finished gathering opened again is
read-only. A library in a home of its own, Flask's test client; Google faked (the I39 file's AGathering). Fictional
names only.
"""
import datetime
import io
import os
import sys
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_gathering_fetched_reviewed_and_imported import LOCAL, AGathering  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import holding, shares  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import gather_import, gatherings  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402
from tagpup.store import gather, gather_drop  # noqa: E402

#: The guest's phone, as the drop's limits key it.
GUEST_ADDRESS = "203.0.113.7"

NO_INDEX = mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result())


class AGatheringAtItsStep4(AGathering):
    """Three photos picked from Google, two kept and one left undecided: step 4 offers Save 2 and finish."""

    def setUp(self):
        super().setUp()
        self.picks(3)
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        self.first, self.second, self.undecided = [c["id"] for c in self.queue()]
        self.post("decide", id=self.gathering, candidates=[self.first, self.second], status="approved")
        self.enterContext(NO_INDEX)

    def shown(self):
        return self.get("one", id=self.gathering)["gathering"]

    def counts(self):
        return {status: n for status, n in self.shown()["counts"].items() if n}

    def finish(self, expect=200):
        """The press, then the index it queued ended: a press while one covers the folder is refused, rightly (#5849)."""
        reply = self.post("finish", expect, id=self.gathering)
        queue = self.runtime.index_queues.of(self.vl.library)
        wait_until(lambda: not queue.busy(), 30, what="the index the press queued ended")
        return reply

    def saved_files(self):
        return sorted(os.listdir(self.folder))

    def a_guests_photo_waiting(self):
        """A guest's photo received whole through the gathering's drop link, its guest told "Sent.", and not yet taken
        in: the link made by the admin's route, the photo sent through the drop's own writers, whose take-in (the fetch
        job's, asked by the chunk's route) is not asked."""
        fetch_job.FETCHER.start()   # as the server starts it: a server a test before ran stopped it
        closes = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
        made = self.client.post("/api/drop/make", base_url=LOCAL, json={"gathering": self.gathering, "closes_at": closes})
        token = self.check(made)["token"]
        link = drop.lookup(self.home.data, token, GUEST_ADDRESS)
        guest = drop.welcome(self.home.data, link, token, "Ida Marchbank", GUEST_ADDRESS)["guest"]
        out = io.BytesIO()
        Image.new("RGB", (64, 48), (40, 90, 160)).save(out, "JPEG")
        photo = out.getvalue()
        upload = drop.begin(self.home.data, link, token, guest, "IMG_7001.jpg", len(photo), GUEST_ADDRESS)["upload"]
        self.assertTrue(drop.receive(self.home.data, link, upload, 0, photo, GUEST_ADDRESS)["taking_in"], "told Sent.")
        self.assertEqual([self.gathering], drop.waiting(self.home.data))


class SaveAndFinish(AGatheringAtItsStep4):

    def test_every_write_lands_then_it_finishes_and_lets_the_undecided_go(self):
        done = self.finish()
        self.assertEqual((2, True, 1, 0), (done["saved"], done["indexing"], done["files"], done["link_closed"]))
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], self.saved_files())
        shown = self.shown()
        self.assertFalse(shown["open"])
        self.assertIsNone(shown["cancelled_at"], "finished, never cancelled")
        self.assertEqual({"imported": 2, "pending": 1}, self.counts())

    def test_one_write_refused_it_stays_open_with_the_count_right_and_the_next_press_finishes(self):
        real_place = gather_import._place

        def stops(library, gather_path, folder, candidate, *rest):
            if candidate.id == self.second:
                raise gather_import._Stopped("Its share stopped answering: the import stopped here.")
            return real_place(library, gather_path, folder, candidate, *rest)
        with mock.patch.object(gather_import, "_place", stops):
            refused = self.finish(409)
        self.assertEqual((1, [self.second], True), (refused["saved"], refused["not_saved"], refused["indexing"]))
        self.assertEqual("Saved 1. 1 kept are not saved yet, so the gathering is not finished: Its share stopped "
                         "answering: the import stopped here.", refused["error"])
        self.assertTrue(self.shown()["open"], "not finished with a kept one unsaved")
        self.assertEqual({"imported": 1, "approved": 1, "pending": 1}, self.counts())
        again = self.finish()
        self.assertEqual(1, again["saved"])
        self.assertFalse(self.shown()["open"])
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], self.saved_files())

    def test_a_save_the_share_does_not_answer_finishes_nothing(self):
        with mock.patch.object(shares, "folder_state", return_value="unanswered"):
            refused = self.finish(503)
        self.assertEqual((0, False), (refused["saved"], refused["indexing"]))
        self.assertTrue(self.shown()["open"])
        self.assertEqual({"approved": 2, "pending": 1}, self.counts(), "the kept ones still kept, their files held")
        self.assertEqual([], self.saved_files())

    def test_two_presses_at_once_save_once_and_finish_once(self):
        real_end = gatherings.end
        second = {}

        def pressed_again_first(*args, **kwargs):   # the second tab's press lands between the first's Save and its end
            if not second:
                second["reply"] = None   # its own end below runs unhindered
                second["reply"] = self.finish()
            return real_end(*args, **kwargs)
        with mock.patch.object(gatherings, "end", pressed_again_first):
            first = self.finish(409)
        self.assertEqual((0, 1), (second["reply"]["saved"], second["reply"]["files"]), "nothing left to save: it finished")
        self.assertEqual(("finished", 2), (first["ended"], first["saved"]), "the first is told it ended, and what it saved")
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], self.saved_files(), "each kept one saved once")
        self.assertEqual({"imported": 2, "pending": 1}, self.counts())

    def test_one_kept_in_another_tab_between_the_save_and_the_end_stops_it_and_lets_go_of_nothing(self):
        gather_path = gather.file_in(self.home.data)
        held = dict(gather.read(gather_path, lambda conn: conn.execute("SELECT id, held_name FROM candidates").fetchall()))
        real_save = gatherings.save

        def kept_meanwhile(*args, **kwargs):   # the other tab's Approve lands after this Save read its kept ones
            saved = real_save(*args, **kwargs)
            self.post("decide", id=self.gathering, candidates=[self.undecided], status="approved")
            return saved
        with mock.patch.object(gatherings, "save", kept_meanwhile):
            refused = self.finish(409)
        self.assertEqual((1, 2, True), (refused["still_approved"], refused["saved"], refused["indexing"]))
        self.assertEqual("1 kept are not saved yet: kept, or being saved, in another tab meanwhile. Save them, or move "
                         "them back, then finish the gathering.", refused["error"])
        self.assertTrue(self.shown()["open"], "never finished with a kept one unsaved")
        self.assertEqual({"imported": 2, "approved": 1}, self.counts())
        self.assertTrue(os.path.isfile(holding.path_of(gather_import.holding_folder(gather_path), held[self.undecided])),
                        "the kept one's held file is never let go")
        again = self.finish()
        self.assertEqual(1, again["saved"])
        self.assertFalse(self.shown()["open"])
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg", "IMG_0002.jpg"], self.saved_files())

    def test_a_gathering_not_there_is_404_saying_nothing_was_saved(self):
        told = self.post("finish", 404, id=self.gathering + 99)
        self.assertEqual((0, False), (told["saved"], told["indexing"]))
        self.assertEqual({"approved": 2, "pending": 1}, self.counts())

    def test_the_server_stopping_between_the_save_and_the_end_leaves_it_open_and_the_next_press_finishes(self):
        with mock.patch.object(gatherings, "end", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.finish()
        self.assertTrue(self.shown()["open"], "never finished half")
        self.assertEqual({"imported": 2, "pending": 1}, self.counts())
        done = self.finish()
        self.assertEqual((0, False, 1), (done["saved"], done["indexing"], done["files"]))
        self.assertFalse(self.shown()["open"])


class TheGuestLinkOpen(AGatheringAtItsStep4):

    def test_it_is_shown_while_open_and_the_finish_closes_it(self):
        gather.write(gather.file_in(self.home.data), lambda conn: gather_drop.set_link(
            conn, self.gathering, "a" * 64, None, "2026-12-31T00:00:00Z", "2026-12-19T09:00:00Z"))
        self.assertEqual({"files": 0}, self.shown()["guest_link"])
        done = self.finish()
        self.assertEqual((2, 1), (done["saved"], done["link_closed"]))
        self.assertIsNone(self.shown()["guest_link"])


class AGuestsPhotoTakenIn(AGatheringAtItsStep4):

    def test_save_2_and_finish_saves_them_says_the_guests_photo_is_taken_in_and_the_next_press_finishes(self):
        self.a_guests_photo_waiting()
        refused = self.finish(409)
        self.assertEqual((2, gatherings.TAKING_IN[1], 1, 1),
                         (refused["saved"], refused["error"], refused["taking_in"], refused["link_closed"]), refused)
        shown = self.shown()
        self.assertEqual((True, None), (shown["open"], shown["guest_link"]), "open, its guest link closed")
        self.assertTrue(fetch_job.FETCHER.wait(30), "the take-in the press asked ended")
        self.assertEqual({"imported": 2, "pending": 2}, self.counts(), "the guest's photo in the review")
        self.assertEqual([], drop.waiting(self.home.data))
        done = self.finish()
        self.assertEqual((0, 0, 2), (done["saved"], done["link_closed"], done["files"]))
        self.assertFalse(self.shown()["open"])
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], self.saved_files())


class ANoteHeldOpen(AGatheringAtItsStep4):
    """Another program (an antivirus) holds a guest's upload note open past NOTE_HELD_SECONDS as the owner presses."""

    def held_open(self, when=lambda: True):
        """Every upload note refuses to open, as Windows refuses a held one, while `when()`."""
        real = open

        def opened(path, *args, **kwargs):
            if str(path).endswith(drop.META) and when():
                raise PermissionError(13, "Access is denied", path)
            return real(path, *args, **kwargs)
        return mock.patch.multiple(drop, create=True, open=opened, NOTE_HELD_SECONDS=0.02)

    def test_the_save_is_answered_and_the_next_press_finishes(self):
        self.a_guests_photo_waiting()
        with self.held_open():
            refused = self.finish(503)
        self.assertEqual((2, True, gatherings.GUEST_NOTE_BUSY), (refused["saved"], refused["indexing"], refused["error"]))
        self.assertTrue(self.shown()["open"], "whether one waits cannot be said: nothing ended")
        self.assertEqual(1, self.finish(409)["taking_in"])
        self.assertTrue(fetch_job.FETCHER.wait(30), "the take-in the press asked ended")

    def test_a_note_held_as_the_uploads_being_sent_are_removed_still_asks_the_take_in(self):
        self.a_guests_photo_waiting()
        counted = []
        real = drop.waiting_in

        def waiting_in(*args):
            counted.append(real(*args))
            return counted[-1]
        with mock.patch.object(drop, "waiting_in", waiting_in), self.held_open(lambda: bool(counted)), \
                mock.patch.object(fetch_job.FETCHER, "settle") as settle:
            refused = self.finish(409)
        self.assertEqual((2, 1, 1, 0), (refused["saved"], refused["taking_in"], refused["link_closed"], refused["uploads"]))
        settle.assert_called_once_with(self.home.data, self.gathering)


class TheTakeInEndsAsTheStepIsRead(AGatheringAtItsStep4):

    def test_the_read_says_to_read_again(self):
        read, real = [], gatherings.one

        def one(*args, **kwargs):
            read.append(real(*args, **kwargs))
            return read[-1]
        with mock.patch.object(gatherings, "one", one), \
                mock.patch.object(fetch_job.FETCHER, "fetching", lambda gathering_id: not read):
            self.assertTrue(self.get("one", id=self.gathering)["fetching"], "it ran as the read began")


class NothingKept(AGatheringAtItsStep4):

    def test_a_plain_finish_saves_nothing_and_a_finished_gathering_is_read_only(self):
        self.post("decide", id=self.gathering, candidates=[self.first, self.second], status="rejected")
        self.assertIsNone(self.shown()["guest_link"])
        done = self.finish()
        self.assertEqual((0, False, 3), (done["saved"], done["indexing"], done["files"]))
        self.assertEqual([], self.saved_files())
        self.assertEqual(("finished", 0), (lambda told: (told["ended"], told["saved"]))(self.finish(409)))
        self.post("decide", 400, id=self.gathering, candidates=[self.first], status="approved")
        self.post("import", 400, id=self.gathering)
        self.assertEqual({"rejected": 2, "pending": 1}, self.counts())
