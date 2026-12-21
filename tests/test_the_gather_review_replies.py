"""The gather routes' replies the pages' scenarios answer from (tests/frontend/fixtures/gather_review_replies.json;
Views, V64: its `listed`, the Name step's gatherings, read by scenario-gathering-from-a-folder-and-the-rail and
scenario-choosing-a-new-gatherings-kind; the phone's review queue that read the rest was removed, owner 2026-12-20),
made here by the real routes over a gathering fetched through a Picker session: the
gatherings listed, one read, the pending queue (two in the window, one out of it), an approve, its undo, a reject
(put back to pending and rejected again: its held file kept), an action refused on a candidate already imported, that candidate read again by its stack, and
an empty queue; then a video taken in, as its candidate reads, and its picture while it is being made (202). Held to the file by tests/page_fixtures.py; the times and the folder's path are the only parts made
the same each run. Fictional names and example.org only.
"""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import page_fixtures  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import AGathering, jpeg  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.services import gather_import, gatherings  # noqa: E402
from tagpup.services.clip_makings import Made  # noqa: E402
from tagpup.store import gather  # noqa: E402

REPLIES = page_fixtures.path_of("gather_review_replies.json")
TIMES = ("created_at", "updated_at", "last_used_at")
AT = "2026-12-15T09:30:00Z"


class TheGatherReviewReplies(AGathering):

    def steady(self, reply):
        """`reply` with its times one instant and the event folder's path one made-up path."""
        if isinstance(reply, dict):
            return {key: AT if key in TIMES and value else self.steady(value) for key, value in reply.items()}
        if isinstance(reply, list):
            return [self.steady(each) for each in reply]
        if isinstance(reply, str) and reply.startswith(self.vl.pictures):
            return "D:\\Pictures" + reply[len(self.vl.pictures):]
        return reply

    def test_the_replies_the_pages_answer_from(self):
        account = self.connect("google", "g-1", "wren@example.org")
        for n, taken in enumerate(("2026-11-22T10:00:00.000Z", "2026-11-22T11:00:00.000Z", "2026-11-24T09:00:00.000Z")):
            self.services.add("picker", "pick-%d" % n, "IMG_%04d.jpg" % n,
                              jpeg(self.sent, "p%d.jpg" % n, (40 + 60 * n, 90, 200 - 50 * n)), taken)
        self.add_picker(account)
        self.wait()
        replies = {"queue": self.get("candidates", id=self.gathering, status="pending")}
        first, second, outside = [c["id"] for c in replies["queue"]["candidates"]]
        self.assertTrue(replies["queue"]["candidates"][2]["out_of_window"], "the one taken after the window is last")
        replies["approved"] = self.post("decide", id=self.gathering, candidates=[first], status="approved")
        replies["undone"] = self.post("decide", id=self.gathering, candidates=[first], status="pending")
        self.post("decide", id=self.gathering, candidates=[first], status="approved")
        replies["rejected"] = self.post("decide", id=self.gathering, candidates=[second], status="rejected")
        self.assertNotIn("released", replies["rejected"], "a turn-down lets no file go")
        self.assertEqual(1, self.post("decide", id=self.gathering, candidates=[second], status="pending")["changed"],
                         "a sent turn-down undone like any decision")
        self.post("decide", id=self.gathering, candidates=[second], status="rejected")
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        replies["refused"] = self.post("decide", id=self.gathering, candidates=[first], status="rejected")
        self.assertEqual([first], replies["refused"]["unchanged"])
        replies["reread"] = self.get("candidates", id=self.gathering, stack=first)
        self.assertEqual("imported", replies["reread"]["candidates"][0]["status"])
        replies["one"] = self.get("one", id=self.gathering)
        empty = self.post("create", folder=self.held_folder("Harbour Night"), window_start="2026-12-01T00:00:00Z",
                          window_end="2026-12-02T00:00:00Z", zone="Europe/London", sources=["drop"])["gathering"]["id"]
        replies["empty"] = self.get("candidates", id=empty, status="pending")
        replies["listed"] = self.check(self.client.get("/harbour/api/gather", base_url="http://localhost:8090"))
        self.assertEqual([empty, self.gathering], [g["id"] for g in replies["listed"]["gatherings"]], "newest first")
        clip = gather_import.take_in(gather.file_in(self.home.data), self.gathering,
                                     replies["queue"]["candidates"][0]["contributor_id"], "google_picker",
                                     io.BytesIO(corpus.clip_of(next(iter(corpus.SHAPES)))), "VID_0001.mov").details["candidate"]
        replies["video"] = self.get("candidates", id=self.gathering, stack=clip)
        self.assertEqual("video", replies["video"]["candidates"][0]["kind"])
        making = Made(None, None, None, False, True, None)
        with mock.patch.object(gatherings.held_clips, "ask", lambda *_args: making):
            replies["making"] = self.picture(clip, "full", 202).get_json()
        text = json.dumps(self.steady(replies), indent=1, sort_keys=True) + "\n"
        page_fixtures.hold_to(self, REPLIES, text, "tests.test_the_gather_review_replies", "the gather routes' replies")


if __name__ == "__main__":
    unittest.main()
