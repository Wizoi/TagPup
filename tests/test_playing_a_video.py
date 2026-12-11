"""Playing a video in the browser (C8): /api/video-file answers the ranges a <video> asks for, a piece at a time
(tagpup.services.photos.video, video_bytes; tagpup.files.shares.read_span; tagpup.web.responses.ranged), and the cards
and the record say which photos are videos (`media`).

What the owner lives through: a video played, sought back and forth quickly, closed half way, renamed by TagPup while it
plays, on a share that stops answering, and in two libraries whose ids collide; and a phone's clip in a folder no library
holds, played by its path while the folder is organized before it is indexed (DECISIONS 2026-12-04, A CLIP IS PLAYED AND
CONVERTED BY PATH). Flask's test client in a home of its own,
no port; the bounded reads on a "share" make their own threads (tagpup.files.shares.bounded), which the test does not.

No writer stores a video's row yet (M4a): a row is made as the indexer records a read (tests/photo_rows.py, through
ViewLibrary), then its kind set to 'video', as migration 37 made the column for. Fictional names only.
"""
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.files import in_place, lock_owners, recycle_bin, shares  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402

#: The bytes of the fixture's video: no two neighbouring pieces alike, so a piece from the wrong place is seen.
CONTENT = bytes((n * 7 + n // 256) % 256 for n in range(1000))
SPAN, READ = 300, 100


class Videos(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.video = self.make_video(self.vl, "surf.mp4", CONTENT)
        self.path = self.vl.path_of(self.video)
        self.photo = self.vl.photo("Coast", "pier.jpg")
        for name, value in (("VIDEO_SPAN", SPAN), ("VIDEO_READ", READ)):
            patcher = mock.patch.object(photo_actions, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def make_video(vl, name, content):
        path = os.path.join(vl.pictures, "Clips", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(content)
        video_id = vl.photo("Clips", name)
        # No writer stores 'video' until M4a: the kind is set as the indexer will set it.
        vl.conn.execute("UPDATE photos SET kind = 'video' WHERE id = ?", (video_id,))
        vl.conn.commit()
        return video_id

    def ask(self, video_id=None, asked=None, library="library", **kwargs):
        headers = {"Range": asked} if asked else {}
        return self.client.get("/%s/api/video-file" % library,
                               query_string={"id": self.video if video_id is None else video_id}, headers=headers,
                               **kwargs)


class Playing(Videos):
    def test_a_range_is_answered_with_its_bytes(self):
        reply = self.ask(asked="bytes=100-249")
        self.assertEqual(206, reply.status_code)
        self.assertEqual(CONTENT[100:250], reply.data)
        self.assertEqual(("bytes 100-249/1000", "bytes", "150", "video/mp4"),
                         (reply.headers["Content-Range"], reply.headers["Accept-Ranges"],
                          reply.headers["Content-Length"], reply.mimetype))
        self.assertEqual("private, max-age=86400", reply.headers["Cache-Control"])   # no cache between keeps it (#4293)
        self.assertEqual(int(os.stat(self.path).st_mtime), reply.last_modified.timestamp())

    def test_an_open_ended_range_is_answered_a_span_at_a_time(self):
        reply = self.ask(asked="bytes=500-")
        self.assertEqual((206, "bytes 500-799/1000"), (reply.status_code, reply.headers["Content-Range"]))
        self.assertEqual(CONTENT[500:800], reply.data)
        rest = self.ask(asked="bytes=800-")
        self.assertEqual(("bytes 800-999/1000", CONTENT[800:]), (rest.headers["Content-Range"], rest.data))

    def test_no_range_is_the_first_span_never_the_whole_file(self):
        reply = self.ask()
        self.assertEqual((206, CONTENT[:SPAN], "bytes 0-299/1000", str(SPAN)),
                         (reply.status_code, reply.data, reply.headers["Content-Range"], reply.headers["Content-Length"]))
        self.assertIsNotNone(reply.last_modified)

    def test_a_range_that_cannot_be_answered_is_416_with_the_size(self):
        for asked in ("bytes=1000-", "bytes=0-1,5-6", "bytes=-2000"):
            with self.subTest(asked=asked):
                reply = self.ask(asked=asked)
                self.assertEqual((416, "bytes */1000"), (reply.status_code, reply.headers["Content-Range"]))

    def test_a_file_of_no_bytes_has_no_range_asked_or_not(self):
        empty = self.make_video(self.vl, "blank.mov", b"")
        for asked in (None, "bytes=0-"):
            with self.subTest(asked=asked):
                reply = self.ask(empty, asked=asked)
                self.assertEqual((416, "bytes */0"), (reply.status_code, reply.headers["Content-Range"]))


class WhatIsNotAVideo(Videos):
    def test_a_photo_an_unknown_id_and_a_file_gone_are_404_with_a_sentence(self):
        for video_id in (self.photo, 99999, -3, 2 ** 70):
            with self.subTest(video_id=video_id):
                reply = self.ask(video_id)
                self.assertEqual(404, reply.status_code)
                self.assertIn("no video", reply.get_json()["error"])
        os.remove(self.path)
        gone = self.ask()
        self.assertEqual(404, gone.status_code)
        self.assertIn("is not there", gone.get_json()["error"])

    def test_an_id_that_is_not_a_number_is_400(self):
        for wanted in ("surf", ""):
            with self.subTest(wanted=wanted):
                self.assertEqual(400, self.ask(wanted).status_code)

    def test_every_route_taking_an_id_says_the_same_of_one_that_is_not_a_number(self):
        # One parse of `id` and one sentence (#3725): the player's, its plan's, a thumbnail's, a face's crop and Convert's.
        said = {route: self.client.get("/library/api/%s?id=surf" % route)
                for route in ("video-file", "clip/convert-plan", "photo-thumb", "face-crop")}
        said["clip/convert"] = self.client.post("/library/api/clip/convert", json={
            "id": "surf", "mode": "convert", "stamp": {"mtime": 1, "size": 1}})
        self.assertEqual({route: (400, "Invalid 'id' parameter") for route in said},
                         {route: (reply.status_code, reply.get_json()["error"]) for route, reply in said.items()})


class WhileItPlays(Videos):
    def stream(self, asked):
        """(the reply, its pieces as they come): the body not read until asked, as a browser reads it."""
        reply = self.ask(asked=asked, buffered=False)
        self.addCleanup(reply.close)
        return reply, iter(reply.response)

    def test_closed_half_way_the_file_is_not_held(self):
        reply, pieces = self.stream("bytes=0-")
        self.assertEqual(CONTENT[:READ], next(pieces))
        reply.close()
        os.replace(self.path, self.path + ".moved")   # WinError 32 if a handle were held
        self.assertTrue(os.path.exists(self.path + ".moved"))

    def test_rapid_seeking_then_a_rename_ends_every_stream_short(self):
        streams = []
        for n in range(20):
            start = n * 37
            reply, pieces = self.stream("bytes=%d-" % start)
            self.assertEqual(206, reply.status_code)
            self.assertEqual(CONTENT[start:start + READ], next(pieces), "the first piece of the range from %d" % start)
            streams.append((start, pieces))
        os.replace(self.path, os.path.join(os.path.dirname(self.path), "surf renamed.mp4"))   # TagPup's own rename
        for start, pieces in streams:
            self.assertEqual(b"", b"".join(pieces), "the stream from %d ends at its first piece" % start)

    def test_a_file_rewritten_while_it_plays_sends_none_of_the_new_bytes(self):
        reply, pieces = self.stream("bytes=0-")   # the test client reads the first piece as it answers
        with open(self.path, "wb") as handle:
            handle.write(CONTENT[::-1] + b"longer")
        self.assertEqual(CONTENT[:READ], b"".join(pieces), "the piece read before, and nothing of the new file")

    def test_a_rename_while_a_piece_is_read_renames_and_the_piece_is_answered(self):
        """TagPup's own rename or replace of a clip lands while a piece of it is read (a clip's rename and delete, A5):
        the read shares delete, so the rename is not refused (WinError 32) for the length of the read; a save of it then
        still finds it open elsewhere (in_place._alone shares nothing)."""
        renamed = os.path.join(os.path.dirname(self.path), "surf renamed.mp4")
        real_fstat, seen = os.fstat, {}

        def renamed_mid_read(descriptor):
            if not seen:
                with self.assertRaises(OSError) as alone:
                    in_place._alone(self.path)
                seen["save"] = getattr(alone.exception, "winerror", None)
                os.replace(self.path, renamed)
                seen["renamed"] = True
            return real_fstat(descriptor)

        with mock.patch.object(os, "fstat", side_effect=renamed_mid_read):
            reply = self.ask(asked="bytes=0-%d" % (READ - 1))
        self.assertEqual({"save": 32, "renamed": True}, seen)
        self.assertEqual((206, CONTENT[:READ]), (reply.status_code, reply.data))
        self.assertTrue(os.path.exists(renamed))


class AShareThatStopsAnswering(Videos):
    def setUp(self):
        super().setUp()
        shares.forget()
        self.addCleanup(shares.forget)
        self.release = threading.Event()
        self.addCleanup(self.release.set)
        self.fails = OSError(None, "The specified network name is no longer available", None, 64)
        opened = []
        real = lock_owners.opened   # the one open of a piece's read (shares._read_span)

        def blocking(path, *args, **kwargs):
            opened.append(path)
            if len(opened) > 1:   # the share stops answering after the first piece
                self.release.wait(10)
                raise self.fails
            return real(path, *args, **kwargs)

        for patcher in (mock.patch.object(shares, "on_a_network_drive", lambda path: True),
                        mock.patch.object(lock_owners, "opened", blocking),
                        mock.patch.object(shares, "READ_WAIT", 0.3)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_the_stream_ends_within_the_wait_and_the_next_ask_is_503_at_once(self):
        reply = self.ask(asked="bytes=0-", buffered=False)
        self.addCleanup(reply.close)
        pieces = iter(reply.response)
        self.assertEqual(CONTENT[:READ], next(pieces))
        started = time.monotonic()
        self.assertEqual(b"", b"".join(pieces))
        self.assertLess(time.monotonic() - started, 2.0, "READ_WAIT is 0.3 s")
        started = time.monotonic()
        again = self.ask(asked="bytes=%d-" % READ)
        self.assertLess(time.monotonic() - started, 0.25, "a share taken as away is answered at once")
        self.assertEqual((503, "2"), (again.status_code, again.headers["Retry-After"]))
        self.assertIn("away", again.get_json()["error"])

    def test_a_server_that_says_not_found_after_the_wait_is_still_away(self):
        """The open waited past READ_WAIT (the share taken as away), then the server said "not found" (WinError 53):
        the share is not back, as a stamp or a listing that heard the same would say."""
        self.fails = FileNotFoundError(None, "The network path was not found", None, 53)
        reply = self.ask(asked="bytes=0-", buffered=False)
        self.addCleanup(reply.close)
        pieces = iter(reply.response)
        self.assertEqual(CONTENT[:READ], next(pieces))
        self.assertEqual(b"", b"".join(pieces), "the wait ran out")
        server = os.path.splitdrive(self.path)[0] + os.sep
        real = os.path.exists
        with mock.patch("os.path.exists", lambda path: path != server and real(path)):   # the server is gone
            self.release.set()
            for look in [thread for thread in threading.enumerate() if thread.name == "ShareLook"]:
                look.join(5)
        again = self.ask(asked="bytes=%d-" % READ)
        self.assertEqual(503, again.status_code, "the look that ended in 'not found' did not take the share as back")


class TwoLibraries(Videos):
    def test_an_id_that_is_a_video_in_one_library_and_a_photo_in_another(self):
        other = ViewLibrary(self, "other", home=self.home)
        ids = [other.photo("Garden", "shed%d.jpg" % n) for n in range(self.video)]
        self.assertEqual(self.video, ids[-1], "the same id in both libraries")
        self.assertEqual(404, self.ask(library="other").status_code)
        self.assertEqual((206, CONTENT[:SPAN]), (self.ask(asked="bytes=0-").status_code, self.ask(asked="bytes=0-").data))


class AClipNoLibraryHolds(Videos):
    """Organize of a phone-sync folder before it is indexed: its clip has no row in any library, and plays by its path
    (tagpup.services.photos.video_at, the one rule a library's clip is served by too)."""

    def setUp(self):
        super().setUp()
        folder = os.path.join(self.home.root, "Phone sync", "Camera")
        os.makedirs(folder)
        self.clip = os.path.join(folder, "PXL_20261204_101500000.mp4")
        with open(self.clip, "wb") as handle:
            handle.write(CONTENT)

    def by_path(self, path, asked=None, **query):
        return self.client.get("/library/api/video-file", query_string={"path": path, **query},
                               headers={"Range": asked} if asked else {})

    def test_its_ranges_are_answered_by_its_path_however_it_is_spelled(self):
        reply = self.by_path(self.clip, "bytes=100-249")
        self.assertEqual((206, CONTENT[100:250], "bytes 100-249/1000", "video/mp4"),
                         (reply.status_code, reply.data, reply.headers["Content-Range"], reply.mimetype))
        self.assertEqual(int(os.stat(self.clip).st_mtime), reply.last_modified.timestamp())
        other = self.clip.replace(os.sep, "/").upper()   # the same file, as another page or a typed path spells it
        self.assertEqual((206, CONTENT[:SPAN]), (self.by_path(other, "bytes=0-").status_code,
                                                 self.by_path(other, "bytes=0-").data))

    def test_neither_or_both_of_id_and_path_is_400(self):
        neither = self.client.get("/library/api/video-file")
        both = self.by_path(self.clip, id=self.video)
        for reply in (neither, both):
            self.assertEqual(400, reply.status_code)
            self.assertIn("one of the two", reply.get_json()["error"])

    def test_the_phone_is_refused_a_clip_by_its_path_and_plays_the_library_s_by_id(self):
        # The phone through `tailscale serve` (this PC's address, the tailnet name its Host), or anything a proxy
        # forwards: a path names any clip this PC opens, so it plays and converts by id alone (#4293).
        phone = "desk.example-tailnet.ts.net"
        with mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": phone}):
            for headers in ({"Host": phone}, {"X-Forwarded-For": "100.64.0.7"}):
                with self.subTest(headers=headers):
                    for route in ("/library/api/video-file", "/library/api/clip/convert-plan"):
                        reply = self.client.get(route, query_string={"path": self.clip}, headers=headers)
                        self.assertEqual(403, reply.status_code, route)
                        self.assertIn("asked for by its id", reply.get_json()["error"])
                    played = self.client.get("/library/api/video-file", query_string={"id": self.video},
                                             headers={"Range": "bytes=0-", **headers})
                    self.assertEqual((206, CONTENT[:SPAN]), (played.status_code, played.data))

    def test_a_file_that_is_no_clip_is_refused_and_never_looked_at(self):
        photo = os.path.join(os.path.dirname(self.clip), "PXL_20261204_101600000.jpg")
        note = os.path.join(os.path.dirname(self.clip), "notes.txt")
        for path in (photo, note):
            with open(path, "wb") as handle:
                handle.write(b"not a clip")
        with mock.patch.object(shares, "stamp_of", side_effect=AssertionError("a file that is no clip was looked at")):
            for path in (photo, note, os.path.dirname(self.clip)):
                with self.subTest(path=os.path.basename(path)):
                    reply = self.by_path(path)
                    self.assertEqual((400, photo_actions.NOT_A_CLIP), (reply.status_code, reply.get_json()["error"]))

    def test_a_clip_being_deleted_is_409_however_its_path_is_spelled_and_gone_is_404(self):
        with recycle_bin._deleting(self.clip.replace(os.sep, "/").lower()):
            reply = self.by_path(self.clip)
        self.assertEqual((409, photo_actions.BEING_DELETED), (reply.status_code, reply.get_json()["error"]))
        os.remove(self.clip)
        gone = self.by_path(self.clip)
        self.assertEqual(404, gone.status_code)
        self.assertIn("is not there", gone.get_json()["error"])

    def test_a_share_that_does_not_answer_is_503_at_once_never_a_hang(self):
        with mock.patch.object(shares, "stamp_of", return_value=shares.UNANSWERED):
            started = time.monotonic()
            reply = self.by_path(self.clip, "bytes=0-")
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual((503, "2"), (reply.status_code, reply.headers["Retry-After"]))
        self.assertIn("away", reply.get_json()["error"])


class TheCardsSayWhichAreVideos(Videos):
    def test_a_card_and_the_record_carry_media(self):
        cards = self.client.get("/library/api/library/cards",
                                query_string={"ids": "%d,%d" % (self.video, self.photo)}).get_json()["cards"]
        self.assertEqual(["video", "photo"], [card["media"] for card in cards])
        for photo_id, media in ((self.video, "video"), (self.photo, "photo")):
            record = self.client.get("/library/api/library/photo", query_string={"id": photo_id}).get_json()["photo"]
            self.assertEqual(media, record["media"])


if __name__ == "__main__":
    unittest.main()
