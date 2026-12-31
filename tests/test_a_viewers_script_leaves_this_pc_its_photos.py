"""A viewer's script asks every photo at a size of its own while the owner opens photos at this PC (Integration, I111;
docs/plans/door-hardening.md, DH6b).

A copy of a photo is made only at the sizes the pages ask (photos.PAGE_SIZES, held equal to the pages' code by
test_the_pages_ask_copies_at_the_servers_sizes): any other is refused before anything is decoded. What is decoded -- a
copy made, a clip's header read by ffprobe for /api/clip/convert-plan -- is a few at once at each remote address and
fewer of one person's (photos.decoding); the next waits its turn, and past the wait is told the server is busy, 503 with
Retry-After and never as an update. The other address and this PC's door open theirs meanwhile, and a share gone
mid-decode frees its turn. Each test in a home of its own, through Flask's test client (test_the_remote_door's
RemoteDoor); a turn is held by entering photos.decoding as a request does. Fictional names only.
"""
import concurrent.futures
import contextlib
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_the_remote_door import RemoteDoor  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.files import images, video_frames  # noqa: E402
from tagpup.services import accounts, photos  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import responses, security  # noqa: E402
from tagpup.web.lifecycle import UPDATING_HEADER  # noqa: E402

#: A share as the owner's photos are on one, made up.
SHARE = r"\\nas.example\Pictures"
#: Long enough for a turn freed on this thread to reach one waiting on another; the wait ends at the turn, not at this.
PROMPTLY = 10


def dropped(path):
    """What Windows raises reading a file whose share went away mid-read."""
    return OSError(64, "The specified network name is no longer available", path)


class AtTheRemoteAddresses(RemoteDoor):
    """A viewer (wren) at the private address and another (tern), the public address beside it, a photo of the
    library."""

    def setUp(self):
        super().setUp()
        self.tern = self.person("tern", {"library.db": accounts.VIEWER})
        self.turns = contextlib.ExitStack()
        self.addCleanup(self.turns.close)

    def held(self, door, person, count):
        """`count` of the turns to decode at `door` taken for `person`, as that many requests decoding there hold them."""
        for _ in range(count):
            self.turns.enter_context(photos.decoding(door, person))

    def ask(self, client, size=300, **query):
        return self.get(client, "/library/api/photo-file", query_string={"id": self.photo_id, "size": size, **query})

    def assertBusy(self, reply):
        self.assertEqual(503, reply.status_code)
        self.assertIn(photos.BUSY, reply.get_data(as_text=True))
        self.assertEqual(str(responses.RETRY_AFTER_SECONDS), reply.headers.get("Retry-After"))
        self.assertNotIn(UPDATING_HEADER, reply.headers, "busy is not an update: the page does not wait it out")


class AViewersScript(AtTheRemoteAddresses):

    def test_a_copy_at_a_size_no_page_asks_is_refused_and_nothing_is_decoded(self):
        client, _ = self.signed_in()
        with mock.patch.object(images, "smaller_copy", side_effect=AssertionError("decoded")):
            for size in ("301", "1023", "4000", "big"):
                reply = self.ask(client, size)
                self.assertEqual(400, reply.status_code, size)
                self.assertIn("only at the sizes the pages", reply.get_data(as_text=True), size)
        for size in sorted(photos.PAGE_SIZES):
            self.assertEqual(200, self.ask(client, size).status_code, size)

    def test_a_persons_decodes_past_their_turns_are_told_busy_while_others_open_theirs(self):
        wren, _ = self.signed_in("wren")
        tern, _ = self.signed_in("tern")
        this_pc = self.app(door=security.LOCAL_DOOR).test_client()
        self.assertEqual(web.BUSY, photos.BUSY, "one sentence whichever turn held: nobody is told which")
        self.held(security.REMOTE_DOOR, self.viewer, photos.DECODES_A_PERSON)
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0):
            self.assertBusy(self.ask(wren))
            self.assertEqual(200, self.ask(wren, size="").status_code, "the file itself: nothing to decode")
            self.assertEqual(200, self.ask(tern).status_code, "the address's remaining turn is another person's")
            self.assertEqual(200, this_pc.get("/library/api/photo-file",
                                              query_string={"id": self.photo_id, "size": 800}).status_code)

    def test_an_address_full_of_decodes_leaves_the_other_address_and_this_pc_theirs(self):
        public = self.app(public=True)
        tern_there, _ = self.signed_in("tern", app=public)
        tern_here, _ = self.signed_in("tern")
        this_pc = self.app(door=security.LOCAL_DOOR).test_client()
        for stranger in range(photos.DECODES_AT_A_DOOR):
            self.held(accounts.PUBLIC_DOOR, "made-up-%d" % stranger, 1)
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0):
            self.assertBusy(self.ask(tern_there))
            self.assertEqual(200, self.ask(tern_here).status_code, "the private address keeps its own turns")
            for _ in range(photos.DECODES_AT_A_DOOR + 1):
                self.assertEqual(200, this_pc.get("/library/api/photo-file",
                                                  query_string={"id": self.photo_id, "size": 800}).status_code)

    def test_a_decode_waiting_its_turn_takes_the_one_freed(self):
        freed = contextlib.ExitStack()
        self.addCleanup(freed.close)
        self.held(security.REMOTE_DOOR, self.viewer, photos.DECODES_A_PERSON - 1)
        freed.enter_context(photos.decoding(security.REMOTE_DOOR, self.viewer))

        def next_decode():
            with photos.decoding(security.REMOTE_DOOR, self.viewer):
                return "decoded"
        with concurrent.futures.ThreadPoolExecutor(1) as pool, mock.patch.object(photos, "DECODE_WAIT_SECONDS", 60):
            waiting = pool.submit(next_decode)
            freed.close()
            self.assertEqual("decoded", waiting.result(PROMPTLY))

    def test_a_share_gone_mid_decode_frees_its_turn(self):
        client, _ = self.signed_in()
        with mock.patch.object(images, "smaller_copy", side_effect=dropped(SHARE + r"\2026\lake.jpg")), \
                mock.patch("tagpup.services.photos.open", create=True, side_effect=dropped(SHARE + r"\2026\lake.jpg")), \
                mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0), self.assertLogs(level="WARNING"):
            for _ in range(photos.DECODES_AT_A_DOOR + 1):
                self.assertEqual(500, self.ask(client).status_code, "the share's failure, never busy")
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0):
            self.assertEqual(200, self.ask(client).status_code, "every turn given back")


class WhatAClipNeedsOnTheSameTurns(AtTheRemoteAddresses):
    """A clip of the library beside the photo: what it needs to play is read by ffprobe on the person's turns."""

    def setUp(self):
        super().setUp()
        clip = os.path.join(self.home.root, "harbour.mp4")
        with open(clip, "wb") as f:
            f.write(b"\0\0\0\x18ftypmp42")
        conn = db.connect(self.library.path)
        try:
            self.clip_id = photo_rows.add_read(conn, clip, {})
            conn.commit()
        finally:
            conn.close()

    def plan(self, client):
        return self.get(client, "/library/api/clip/convert-plan", query_string={"id": self.clip_id})

    def test_a_clips_look_past_the_persons_turns_is_told_busy_and_starts_nothing(self):
        client, _ = self.signed_in()
        found = config.Ffmpeg("ffmpeg.exe", "ffprobe.exe", None)
        with mock.patch.object(config, "locate_ffmpeg", return_value=found), \
                mock.patch.object(video_frames, "streams", return_value=video_frames.Streams("h264", "aac", None)) as read:
            with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0), contextlib.ExitStack() as turns:
                for _ in range(photos.DECODES_A_PERSON):
                    turns.enter_context(photos.decoding(security.REMOTE_DOOR, self.viewer))
                self.assertBusy(self.plan(client))
                self.assertEqual(0, read.call_count, "no ffprobe started past the turns")
            reply = self.plan(client)
        self.assertEqual((200, "NOTHING"), (reply.status_code, reply.get_json()["action"]))
        self.assertEqual(1, read.call_count)


if __name__ == "__main__":
    unittest.main()
