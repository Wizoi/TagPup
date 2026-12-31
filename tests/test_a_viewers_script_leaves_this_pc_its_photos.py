"""A viewer's script asks every photo at a size of its own while the owner opens photos at this PC (Integration, I111;
docs/plans/door-hardening.md, DH6b).

A copy of a photo is made only at the sizes the pages ask (photos.PAGE_SIZES, held equal to the pages' code by
test_the_pages_ask_copies_at_the_servers_sizes): any other is refused before anything is decoded. What is decoded -- a
copy made, a clip's header read by ffprobe for /api/clip/convert-plan -- is a few at once at each remote address and
fewer of one person's (photos.decoding); the next waits its turn, and past the wait is told the server is busy, 503 with
Retry-After and never as an update. The other address and this PC's door open theirs meanwhile, and a share gone
mid-decode frees its turn. A public link's pictures wait their turn too (DH6c): the link's, whoever asks, the links
together never an address's last one; a picture kept, a token no link has and this PC's preview take none; a picture
many ask at once is made once; and a ZIP asks again while there is no turn, so it holds every picture, and past its
bound waits no more. Links' requests waiting their turns leave a relative a place among the door's requests in flight,
and a link holding every turn links may hands the next to another link waiting. Each test in a home of its own,
through Flask's test client (test_the_remote_door's RemoteDoor), the places through by_port; a turn is held by entering photos.decoding as a request does. Fictional names only.
"""
import concurrent.futures
import contextlib
import io
import os
import sys
import threading
import unittest
import zipfile
from unittest import mock

from werkzeug.test import Client

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_a_stranger_opens_a_public_link import STRANGER, PublicLinks  # noqa: E402
from test_the_remote_door import PASSWORD, REMOTE, SIGNED, RemoteDoor  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.files import images, thumbs, video_frames  # noqa: E402
from tagpup.services import accounts, photos, share_links  # noqa: E402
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


class APublicLinksPicturesWaitTheirTurn(PublicLinks):
    """A link of three photos posted where strangers open it, at the public door, beside a relative signed in there."""

    def setUp(self):
        super().setUp()
        self.turns = contextlib.ExitStack()
        self.addCleanup(self.turns.close)

    def hold_the_links_turns(self):
        """The turns links may hold at the public door, taken by other links."""
        for other in range(photos.DECODES_AT_A_DOOR - 1):
            self.turns.enter_context(photos.decoding(accounts.PUBLIC_DOOR, (photos.A_LINK, 900 + other)))

    def published(self, **changes):
        """(the path of an album's link of two photos, its passcode pass not given)."""
        album = self.made(self.warden, "Shore days")
        self.assertEqual(200, self.post(self.warden, "/add", {"id": album, "folder": self.shore})[0])
        reply = self.warden.post("/library/api/albums/publish", base_url=REMOTE, headers=SIGNED,
                                 json=dict({"visibility": "unlisted"}, id=album, **changes))
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        told = self.warden.get("/library/api/albums/one", base_url=REMOTE, query_string={"id": str(album)})
        return told.get_json()["link"]["path"]

    def zipped(self, path):
        reply = self.public.get(path + "/download", base_url=REMOTE, headers=STRANGER, buffered=True)
        self.assertEqual(200, reply.status_code)
        with zipfile.ZipFile(io.BytesIO(reply.get_data())) as archive:
            return archive.namelist()

    def test_a_link_never_takes_the_last_turn_and_a_relative_there_keeps_it(self):
        token, _made = self.link()
        relative, _ = self.signed_in("wren", app=self.app(public=True))
        self.hold_the_links_turns()
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0):
            busy = self.open("/s/%s/i/1" % token)
            self.assertEqual((503, str(responses.RETRY_AFTER_SECONDS)),
                             (busy.status_code, busy.headers.get("Retry-After")))
            mine = relative.get("/library/api/photo-file", base_url=REMOTE,
                                query_string={"id": self.kept[0], "size": 300})
            self.assertEqual(200, mine.status_code, "the turn links may not hold")

    def test_this_pcs_preview_a_kept_picture_and_an_unknown_token_take_no_turn(self):
        token, _made = self.link()
        self.assertEqual(200, self.open("/s/%s/i/1" % token).status_code)
        self.hold_the_links_turns()
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0):
            self.assertEqual(200, self.open("/s/%s/i/1" % token).status_code, "kept from the view before")
            self.assertEqual(200, self.local.get("/s/%s/i/2" % token, base_url=LOCAL).status_code, "this PC's")
            with mock.patch.object(photos._DECODES, "turn", side_effect=AssertionError("a turn asked")):
                self.assertEqual(404, self.open("/s/%s/i/1" % ("A" * 43)).status_code)

    def test_a_picture_many_viewers_ask_at_once_is_made_once(self):
        token, _made = self.link()
        viewers, looked, release = 10, [], threading.Event()
        making, read, made = images.public_copy, thumbs.read, []

        def slow(*asked):
            made.append(1)
            release.wait(30)
            return making(*asked)

        def look(*asked):
            looked.append(1)
            return read(*asked)

        def view():
            return self.app(public=True).test_client().get("/s/%s/i/1" % token, base_url=REMOTE,
                                                           headers=STRANGER).status_code
        with mock.patch.object(images, "public_copy", slow), mock.patch.object(thumbs, "read", look), \
                mock.patch.object(photos, "DECODE_WAIT_SECONDS", 60), \
                concurrent.futures.ThreadPoolExecutor(viewers) as pool:
            asked = [pool.submit(view) for _ in range(viewers)]
            try:
                wait_until(lambda: len(looked) >= viewers, what="every viewer has found nothing kept")
            finally:
                release.set()
            self.assertEqual([200] * viewers, [each.result(60) for each in asked])
        self.assertEqual(1, len(made))

    def test_a_zip_made_while_the_turns_are_held_asks_again_and_holds_every_picture(self):
        path = self.published()
        real, busy = photos._DECODES.turn, []

        @contextlib.contextmanager
        def counted(*asked):
            try:
                with real(*asked):
                    yield
            except Unavailable:
                busy.append(1)
                if len(busy) == 3:
                    self.turns.close()   # the others' decodes end
                raise
        self.hold_the_links_turns()
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0), \
                mock.patch.object(photos._DECODES, "turn", counted):
            names = self.zipped(path)
        self.assertEqual(3, len(busy), "asked again each time there was no turn")
        self.assertNotIn(photos.NOT_INCLUDED, names)
        self.assertTrue(names)

    def test_a_zip_given_no_turn_ends_within_its_wait_and_names_what_it_left_out(self):
        path = self.published()
        self.hold_the_links_turns()
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0), \
                mock.patch.object(share_links, "ZIP_WAITS_SECONDS", 0):
            self.assertEqual([photos.NOT_INCLUDED], self.zipped(path))

    def test_links_waiting_their_turns_leave_a_relative_a_place_at_the_door(self):
        token, _made = self.link()
        threads = web.LOCAL_SHARE + 3   # the public door's share alone: 3 requests in flight
        served = web.by_port({443: self.app(public=True)}, threads=threads)
        relative = Client(served)
        signed = relative.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                               json={"login": "wren", "password": PASSWORD})
        self.assertEqual(200, signed.status_code, signed.get_data(as_text=True))
        real, parked = threading.Condition.wait_for, []

        def seen(condition, predicate, timeout=None):
            if not predicate():
                parked.append(1)   # still under the condition's lock: whoever takes it next finds this one waiting
            return real(condition, predicate, timeout)

        def stranger(n):
            return Client(served).get("/s/%s/i/%d" % (token, n), base_url=REMOTE, headers=STRANGER,
                                      buffered=True).status_code
        self.hold_the_links_turns()
        with mock.patch.object(threading.Condition, "wait_for", seen), \
                mock.patch.object(photos, "DECODE_WAIT_SECONDS", 60), mock.patch.object(web, "WAIT_SECONDS", 5), \
                concurrent.futures.ThreadPoolExecutor(3) as pool:
            asked = [pool.submit(stranger, n) for n in (1, 2, 1)]
            try:
                wait_until(lambda: len(parked) >= 3, what="every stranger's request is waiting for something")
                mine = relative.get("/library/api/photo-file", base_url=REMOTE, buffered=True,
                                    query_string={"id": self.kept[0], "size": 300})
                self.assertEqual(200, mine.status_code, "a place, and the turn links may not hold")
            finally:
                self.turns.close()
            self.assertEqual([200] * 3, [each.result(60) for each in asked], "each waited, none refused")

    def test_a_link_holding_every_turn_links_may_gives_the_next_to_another_link_waiting(self):
        first, second = (photos.A_LINK, 1), (photos.A_LINK, 2)
        one = contextlib.ExitStack()
        self.addCleanup(one.close)
        one.enter_context(photos.decoding(accounts.PUBLIC_DOOR, first))
        self.turns.enter_context(photos.decoding(accounts.PUBLIC_DOOR, first))
        lock = photos._DECODES._turn
        real, waiting = lock.wait_for, threading.Event()

        def seen(predicate, timeout=None):
            if not predicate():
                waiting.set()
            return real(predicate, timeout)

        def other_link():
            with photos.decoding(accounts.PUBLIC_DOOR, second):
                return "decoded"
        with mock.patch.object(lock, "wait_for", seen), mock.patch.object(photos, "DECODE_WAIT_SECONDS", 60), \
                concurrent.futures.ThreadPoolExecutor(1) as pool:
            asked = pool.submit(other_link)
            self.assertTrue(waiting.wait(PROMPTLY))
            with lock:   # held: the other link's cannot wake between one turn's end and the first link's next ask
                one.close()
                with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0), self.assertRaises(Unavailable):
                    with photos.decoding(accounts.PUBLIC_DOOR, first):
                        pass
            self.assertEqual("decoded", asked.result(PROMPTLY))
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0), photos.decoding(accounts.PUBLIC_DOOR, first):
            pass   # nobody else waiting: the link has both again

    def test_a_zip_past_its_wait_asks_for_turns_without_waiting(self):
        path = self.published()
        self.hold_the_links_turns()
        real, waits = photos._DECODES._turn.wait_for, []

        def seen(predicate, timeout=None):
            waits.append(timeout)
            return real(predicate, timeout)
        with mock.patch.object(photos._DECODES._turn, "wait_for", seen), \
                mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0.05), \
                mock.patch.object(share_links, "ZIP_WAITS_SECONDS", 0):
            self.assertEqual([photos.NOT_INCLUDED], self.zipped(path))
        self.assertEqual({0}, set(waits), "asked, and waited for not at all")

    def test_a_passcode_cards_picture_waits_its_turn(self):
        path = self.published(visibility="passcode", passcode="harbor-lights")
        self.hold_the_links_turns()
        with mock.patch.object(photos, "DECODE_WAIT_SECONDS", 0):
            self.assertEqual(503, self.open(path + "/door").status_code)
        self.turns.close()
        self.assertEqual(200, self.open(path + "/door").status_code)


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
