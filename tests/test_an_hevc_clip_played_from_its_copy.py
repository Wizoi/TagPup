"""An HEVC clip this browser does not decode is played from its copy, made once on the owner's click, kept through a
save, removed with its row (scenario C13; docs/plans/hevc-playable-copy.md, H2b).

What the owner lives through: a Pixel's HEVC clip opens in the photo panel and shows no picture (Chrome decodes HEVC
only on the graphics card); /api/clip/convert-plan says `copy`, its plan still NOTHING, so Convert is never offered (Make
smaller, clicked where it plays, replaces it with an H.264 MP4 as any clip's, and takes its copy: #5706). The owner clicks for a copy: POST /api/clip/playable-copy starts its making (a second click, or a second
page, joins it: one conversion), and once it is ready /api/video-file's `copy=playable` plays an H.264 copy kept in the
library's cache, never in the photo folder, the original's bytes untouched. A tag saved afterwards keeps the copy (it is
keyed by the clip's document id); one saved while the copy is made stops the making first (the write door's
clip_makings.stop) and nothing of the old bytes is kept; a clip another program writes meanwhile has its copy dropped by
its stamp and says so. Two libraries holding the folder make a copy each, neither 404s. A delete meanwhile is not
refused as held open, and a made copy goes with its row (the Delete's settle, sync's removal). An update's drain stops a
making (said, made again at the next ask); a share that stops answering, or a full disk, is a 503 with nothing half
written kept; a crash's temp is swept when the next making starts. A held clip in review keeps its plan: HEVC plays as
it is there (tests/test_a_held_clip_shown_and_played_in_review.py, C12, unchanged).

Real clips made by the machine's ffmpeg, recorded as the indexer records a read (ViewLibrary, the document id the bake
gives a clip), in a home of the test's own; Flask's test client, no port. Fictional names only.
"""
import hashlib
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import web_client  # noqa: E402
from tests import page_writes  # noqa: E402
from view_library import ViewLibrary  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core import paths  # noqa: E402
from tagpup.files import clip_convert, field_values, shares, thumbs, video_frames  # noqa: E402
from tagpup.services import clip_makings, convert, sync, thumbnails  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.web import auth  # noqa: E402

TOOLS = config.locate_ffmpeg()
#: Seconds a test waits for a making, at most.
WAIT = 120
#: A Pixel's clip: HEVC tagged hvc1 with AAC sound in an .mp4, its index at the end, as the phone writes it.
PIXEL = ["-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30", "-f", "lavfi", "-i",
         "sine=frequency=440", "-t", "2", "-c:v", "libx265", "-x265-params", "log-level=error", "-tag:v", "hvc1",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"]
#: A phone's H.264 clip, which plays as it is.
H264 = ["-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25", "-t", "1", "-c:v", "libx264",
        "-pix_fmt", "yuv420p"]
DOCUMENT = "xmp.did:5d1f0c3a-7e2b-4c11-9a6e-2f0d8b4c7a91"


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


@unittest.skipIf(TOOLS.problem, "ffmpeg is not installed on this machine")
class AnHevcClip(unittest.TestCase):

    def setUp(self):
        clip_makings.reopen()   # a test that drained in this process leaves the makings halted
        self.addCleanup(clip_makings.reopen)
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.folder = os.path.join(self.vl.pictures, "Ferry")
        os.makedirs(self.folder)
        self.path = corpus.clip(os.path.join(self.folder, "PXL_20261220_101500123.mp4"), PIXEL, TOOLS.ffmpeg)
        self.clip = self.vl.photo("Ferry", os.path.basename(self.path), fields={"XMP:DocumentID": DOCUMENT})
        self.original = digest(self.path)
        self.conversions = []
        real = clip_convert.convert

        def counted(*args, **kwargs):
            self.conversions.append(args[1])
            return real(*args, **kwargs)
        patcher = mock.patch.object(clip_convert, "convert", side_effect=counted)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ask(self, library="library", clip=None, **body):
        return self.client.post("/%s/api/clip/playable-copy" % library, json=body or {"id": clip or self.clip})

    def made(self, library="library", clip=None):
        """Wait for the makings under way to end (clip_makings.running, the drain's count), then ask once more, as the
        page's next poll does."""
        self.wait_for_the_makings()
        return self.ask(library, clip)

    @staticmethod
    def wait_for_the_makings():
        wait_until(lambda: clip_makings.running() == 0, timeout=WAIT, what="the makings under way to end")

    def play(self, library="library", clip=None):
        return self.client.get("/%s/api/video-file" % library, headers={"Range": "bytes=0-99"},
                               query_string={"id": clip or self.clip, "copy": "playable"})

    def copies(self, library=None):
        root = (library or self.vl.library).playable
        return sorted(name for _dirs, _subs, names in os.walk(root) for name in names)

    def in_photo_folder(self):
        return sorted(os.listdir(self.folder))


class MadeOnceAndKept(AnHevcClip):

    def test_it_is_played_from_its_copy_made_once_on_two_clicks_and_kept_through_a_save(self):
        plan = self.client.get("/library/api/clip/convert-plan", query_string={"id": self.clip}).get_json()
        self.assertEqual(("NOTHING", True), (plan["action"], plan["copy"]), "offered a copy, nothing replaces it")
        nothing = self.play()
        self.assertEqual((404, photo_actions.NO_COPY), (nothing.status_code, nothing.get_json()["error"]))

        first, second = self.ask(), self.ask()   # two clicks, or two pages, at once
        self.assertEqual(({"under_way": True}, {"under_way": True}), (first.get_json(), second.get_json()))
        ready = self.made()
        self.assertEqual(200, ready.status_code, ready.data)
        self.assertTrue(ready.get_json()["ready"])
        self.assertEqual(1, len(self.conversions), "one making for both asks")

        played = self.play()
        copy = thumbs.copy_path(self.vl.library.playable, self.clip, DOCUMENT)
        self.assertEqual(int(os.path.getmtime(copy)), ready.get_json()["v"], "whole seconds, as Last-Modified gives them")
        self.assertEqual((206, "video/mp4"), (played.status_code, played.mimetype))
        with open(copy, "rb") as handle:
            self.assertEqual(handle.read(100), played.data)
        self.assertEqual("h264", video_frames.streams(TOOLS, copy).video)
        self.assertEqual([os.path.basename(copy)], self.copies())
        self.assertEqual([os.path.basename(self.path)], self.in_photo_folder(), "nothing written into the photo folder")
        self.assertEqual(self.original, digest(self.path), "the original's bytes untouched")
        self.assertEqual((1, os.path.getsize(copy)), thumbnails.stats(self.vl.library)[2:])

        self.vl.tree("Trips/Ferry")
        saved = self.client.post("/library/api/photos/write",
                                 json=page_writes.save(self.vl.library, self.path, tags=["Trips/Ferry"]))
        self.assertEqual(200, saved.status_code, saved.data)
        self.assertNotEqual(self.original, digest(self.path), "the save patched the clip")
        again = self.ask()
        self.assertEqual({"ready": True, "v": ready.get_json()["v"]}, again.get_json(), "kept through the save")
        self.assertEqual(1, len(self.conversions), "and not made again")
        self.assertEqual(206, self.play().status_code)


class WrittenWhileItIsMade(AnHevcClip):

    def held_until_stopped(self, then=None):
        """clip_convert.convert held until its making is stopped (or `then` runs, a write of another program), then the
        real conversion, which hears the stop at once."""
        real = clip_convert.convert

        def held(tools, source, temp, streams, stop=None, deadline=None, stall=clip_convert.STALL):
            self.conversions.append(source)
            if then is None:
                stop.wait(WAIT)
            made = real(tools, source, temp, streams, stop=stop, deadline=deadline, stall=stall)
            if then is not None:
                then()
            return made
        return mock.patch.object(clip_convert, "convert", side_effect=held)

    def test_a_tag_saved_meanwhile_stops_the_making_first_and_nothing_of_it_is_kept(self):
        self.vl.tree("Trips/Ferry")
        with self.held_until_stopped():
            self.assertEqual({"under_way": True}, self.ask().get_json())
            saved = self.client.post("/library/api/photos/write",
                                     json=page_writes.save(self.vl.library, self.path, tags=["Trips/Ferry"]))
            self.assertEqual(200, saved.status_code, saved.data)
            stopped = self.made()
        self.assertEqual((503, clip_makings.CHANGED), (stopped.status_code, stopped.get_json()["error"]))
        self.assertIn("Retry-After", stopped.headers)
        self.assertEqual([], self.copies(), "no copy and no temp left")
        self.assertEqual({"under_way": True}, self.ask().get_json(), "made again at the next ask")
        ready = self.made()
        self.assertTrue(ready.get_json()["ready"], "made again at the next ask, of the clip as it is now")

    def test_a_clip_another_program_writes_meanwhile_has_its_copy_dropped_and_said(self):
        def written():   # another program: no door of TagPup's, only the clip's stamp says it
            moved = os.stat(self.path).st_mtime + 10
            os.utime(self.path, (moved, moved))
        with self.held_until_stopped(then=written):
            self.ask()
            dropped = self.made()
        self.assertEqual((503, clip_makings.CHANGED), (dropped.status_code, dropped.get_json()["error"]))
        self.assertEqual([], self.copies())

    def test_a_delete_meanwhile_is_not_refused_as_held_open_and_a_made_copy_goes_with_its_row(self):
        # The library rooted at its Pictures folder, as the owner sets it: each delete is kept in TagPup's bin.
        rooted = library_settings.change(self.vl.library, {library_settings.ROOTS: self.vl.pictures})
        self.assertTrue(rooted.ok, rooted.message())
        with self.held_until_stopped():
            self.ask()
            deleted = self.client.post("/library/api/photo/delete", json={"path": self.path})
            self.assertEqual(200, deleted.status_code, deleted.data)
        self.assertFalse(os.path.exists(self.path))
        self.assertEqual([], self.copies())

        other = corpus.clip(os.path.join(self.folder, "PXL_20261220_101600456.mp4"), PIXEL, TOOLS.ffmpeg)
        second = self.vl.photo("Ferry", os.path.basename(other), fields={"XMP:DocumentID": DOCUMENT + "-2"})
        self.ask(clip=second)
        self.assertTrue(self.made(clip=second).get_json()["ready"])
        self.assertEqual(1, len(self.copies()))
        self.assertEqual(200, self.client.post("/library/api/photo/delete", json={"path": other}).status_code)
        self.assertEqual([], self.copies(), "the copy went with its row")


class TwoLibrariesAndAnUpdate(AnHevcClip):

    def test_two_libraries_holding_its_folder_make_a_copy_each_and_neither_404s(self):
        second = ViewLibrary(self, "second", home=self.home)
        there = second.photo("Ferry", os.path.basename(self.path), at=self.path, fields={"XMP:DocumentID": DOCUMENT})
        self.ask()
        self.ask("second", there)
        self.assertTrue(self.made().get_json()["ready"])
        self.assertTrue(self.made("second", there).get_json()["ready"])
        self.assertEqual(2, len(self.conversions), "a copy each: twice the cost, said in the plan")
        self.assertEqual((206, 206), (self.play().status_code, self.play("second", there).status_code))
        self.assertEqual(1, len(self.copies()))
        self.assertEqual(1, len(self.copies(second.library)))

    def test_an_update_drains_a_making_which_is_said_and_made_again_once_the_server_takes_work(self):
        real = clip_convert.convert

        def drained(tools, source, temp, streams, stop=None, deadline=None, stall=clip_convert.STALL):
            self.conversions.append(source)
            clip_makings.stop_all()   # the drain, while ffmpeg converts
            return real(tools, source, temp, streams, stop=stop, deadline=deadline, stall=stall)
        with mock.patch.object(clip_convert, "convert", side_effect=drained):
            self.ask()
            stopped = self.made()
        self.assertEqual((503, clip_makings.STOPPED), (stopped.status_code, stopped.get_json()["error"]))
        self.assertEqual([], self.copies(), "nothing half made kept")
        clip_makings.reopen()
        self.ask()
        self.assertTrue(self.made().get_json()["ready"])


class AMomentsProblem(AnHevcClip):

    def test_a_share_that_stops_answering_mid_making_is_a_503_and_nothing_half_written_is_kept(self):
        real = clip_convert.convert
        away = []
        stamp_of = shares.stamp_of

        def converted_then_away(*args, **kwargs):
            made = real(*args, **kwargs)
            away.append(True)   # the share stops answering before the copy is kept
            return made
        clip = paths.key(self.path)
        with mock.patch.object(clip_convert, "convert", side_effect=converted_then_away), \
                mock.patch.object(shares, "stamp_of", side_effect=lambda path: (
                    shares.UNANSWERED if away and paths.key(path) == clip else stamp_of(path))):
            self.ask()
            self.wait_for_the_makings()
        told = self.ask()   # the share back: the making's own sentence, once (its verify, or its last look, unanswered)
        self.assertEqual(503, told.status_code, told.get_json())
        self.assertIn("Retry-After", told.headers)
        self.assertEqual([], self.copies())
        self.assertEqual({"under_way": True}, self.ask().get_json(), "the moment's, not remembered: made again")
        self.wait_for_the_makings()
        with mock.patch.object(shares, "stamp_of", return_value=shares.UNANSWERED):
            self.assertEqual(503, self.ask().status_code, "a share away at the click: the clip's own rule")

    def test_a_full_disk_is_said_and_a_crash_temp_is_swept_when_the_next_making_starts(self):
        no_room = clip_convert.NO_ROOM.format(30, 1)
        with mock.patch.object(clip_convert, "room_for", return_value=no_room):
            self.ask()
            full = self.made()
        self.assertEqual((503, clip_makings.NOT_CONVERTED % no_room), (full.status_code, full.get_json()["error"]))
        self.assertEqual([], self.copies())

        shard = os.path.dirname(thumbs.copy_path(self.vl.library.playable, self.clip, DOCUMENT))
        crashed = clip_convert.temp_of(os.path.join(shard, "%d_0badc0de.mp4" % self.clip))
        fresh = clip_convert.temp_of(os.path.join(shard, "%d_0dec0ded.mp4" % (self.clip + 1)))
        for path, age in ((crashed, thumbs.TEMPORARY_AGE + 60), (fresh, 0)):
            with open(path, "wb") as handle:
                handle.write(b"half a copy")
            os.utime(path, (time.time() - age, time.time() - age))
        self.ask()
        self.assertTrue(self.made().get_json()["ready"])
        self.assertFalse(os.path.exists(crashed), "a crash's temp, old and unclaimed, swept")
        self.assertTrue(os.path.exists(fresh), "one younger than TEMPORARY_AGE may be a making's: left")


class RefusedOrNotNeeded(AnHevcClip):

    def test_a_path_is_refused_a_clip_that_needs_no_copy_is_said_and_asking_is_the_admins(self):
        by_path = self.ask(path=self.path)
        self.assertEqual((400, "Name the video by its 'id': a playable copy is kept only of a video of the library."),
                         (by_path.status_code, by_path.get_json()["error"]))
        self.assertEqual(400, self.client.get("/library/api/video-file", query_string={
            "path": self.path, "copy": "playable"}).status_code)
        self.assertEqual(auth.ADMIN, auth.NEEDS[("/api/clip/playable-copy", "POST")])
        self.assertEqual(auth.VIEW, auth.NEEDS[("/api/video-file", "GET")], "playing a made copy stays a viewer's")

        plays = corpus.clip(os.path.join(self.folder, "PXL_20261220_101700789.mp4"), H264, TOOLS.ffmpeg)
        h264 = self.vl.photo("Ferry", os.path.basename(plays), fields={"XMP:DocumentID": DOCUMENT + "-3"})
        self.ask(clip=h264)
        told = self.made(clip=h264)
        self.assertEqual((400, photo_actions.NOT_COPIED), (told.status_code, told.get_json()["error"]))
        self.assertEqual([], self.conversions)

        # A clip whose row holds no document id (18 .mp4 clips of one library): nothing to keep a copy by.
        unnamed = corpus.clip(os.path.join(self.folder, "PXL_20261220_101800012.mp4"), PIXEL, TOOLS.ffmpeg)
        bare = self.vl.photo("Ferry", os.path.basename(unnamed))
        for reply in (self.ask(clip=bare), self.play(clip=bare)):
            self.assertEqual((400, photo_actions.NO_IDENTITY), (reply.status_code, reply.get_json()["error"]))
        self.assertEqual([], self.conversions)


class MadeSmaller(AnHevcClip):

    def test_make_smaller_of_an_hevc_clip_makes_it_an_h264_mp4_and_takes_its_copy(self):
        # The owner's click on a concert clip too big to keep (#5706): an HEVC clip held at a quality its H.264 is smaller
        # than, as a phone's 43 Mbit/s 4K is.
        big = [("log-level=error:lossless=1" if arg == "log-level=error" else arg) for arg in PIXEL]
        path = corpus.clip(os.path.join(self.folder, "PXL_20261223_190500456.mp4"), big, TOOLS.ffmpeg)
        clip = self.vl.photo("Ferry", os.path.basename(path), fields={"XMP:DocumentID": DOCUMENT + "-4"})
        self.ask(clip=clip)
        self.assertTrue(self.made(clip=clip).get_json()["ready"])
        before = os.path.getsize(path)
        with field_values.opened() as fields:
            result = convert.convert_clip(self.vl.library, fields, TOOLS, path, reason=convert.SMALLER)
        self.assertEqual(1, result.changed, result.message())
        self.assertLess(os.path.getsize(path), before)
        self.assertEqual(("h264", "aac"), video_frames.streams(TOOLS, path)[:2])
        self.assertEqual([], self.copies(), "its playable copy went with the HEVC it was made of")


class RemovedWithItsRow(AnHevcClip):

    def test_a_clip_deleted_outside_tagpup_takes_its_copy_at_the_next_sync(self):
        self.ask()
        self.assertTrue(self.made().get_json()["ready"])
        self.vl.photo("Ferry", "deck.jpg", real=True)   # a file of the folder still there: its drive is confirmed
        os.remove(self.path)
        synced = sync.sync(self.vl.library, apply=True, roots=[self.vl.pictures])
        self.assertEqual(1, synced.details["changed"]["removed"], synced.details)
        self.assertEqual([], self.vl.rows("SELECT id FROM photos WHERE id = ?", self.clip))
        self.assertEqual([], self.copies(), "its copy went with its row")


if __name__ == "__main__":
    unittest.main()
