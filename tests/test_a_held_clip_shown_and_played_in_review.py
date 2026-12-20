"""The owner reviews the videos a gathering's senders sent (scenario C12; docs/plans/event-gathering.md, F8): a phone's
HEVC .MOV and an .MP4 show a poster and play as they are; a camera's .MOV whose picture no browser plays is converted
into the holding area, never the event folder, and the import copies the original; a clip cut short, and one whose
converted copy does not check out, is said once and not read or converted again at every ask; a server stopped mid-conversion leaves no ffmpeg behind, and the next process converts
the clip again, and an update's drain stops a making and waits for it, one asked while it drains making nothing; a moment's problem (no room, a temp another process holds, a file let go and sent again)
is said once and made again at the next ask; two asks at once make one conversion; a clip let go while it converts stops its ffmpeg and
leaves nothing made of it; a read that does not stop in time holds no arrival behind its release, the held file left
until a sweep removes it once the read ended. Real clips made by the machine's ffmpeg, taken in through gather_import.take_in, in a home of
the test's own (tests/test_gathered_files_imported_into_the_event_folder.AGathering).
"""
import io
import os
import sys
import threading
import time
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
from waiting import wait_until  # noqa: E402
import test_gathered_files_imported_into_the_event_folder as gathered  # noqa: E402
from test_a_clip_patched_in_place import TOOLS  # noqa: E402

from tagpup.core import processes  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.files import clip_convert, holding, thumbs, video_frames  # noqa: E402
from tagpup.services import clip_makings, gather_import, held_clips  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web.lifecycle import Lifecycle  # noqa: E402

#: Seconds a test waits for a making, at most.
WAIT = 120
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: A server asked for a held clip, ended hard (os._exit: no finally runs) once its conversion wrote into its temp. Its
#: arguments: the checkout, the holding area, the held name; it says the temp's size when it ended.
SERVER_ENDED_MID_CONVERSION = """
import os, sys, time
sys.path.insert(0, sys.argv[1])
from tagpup import config
from tagpup.files import clip_convert, holding
from tagpup.services import held_clips
folder, name = sys.argv[2], sys.argv[3]
held_clips.ask(folder, name, ".mov", config.locate_ffmpeg)
temp = clip_convert.temp_of(holding.made_path(folder, name, holding.PLAYABLE))
end = time.monotonic() + 120
while time.monotonic() < end and not (os.path.isfile(temp) and os.path.getsize(temp) > 0):
    time.sleep(0.1)
print(os.path.getsize(temp) if os.path.isfile(temp) else 0, flush=True)
os._exit(0)
"""

#: A phone's clip: HEVC tagged hvc1 with AAC sound in a .MOV, its index at the end, as a phone writes it.
PHONE = ["-f", "lavfi", "-i", "testsrc=size=320x240:rate=30", "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2",
         "-c:v", "libx265", "-x265-params", "log-level=error", "-tag:v", "hvc1", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-shortest"]
#: An .MP4 of H.264 and AAC.
MP4 = ["-f", "lavfi", "-i", "testsrc=size=320x240:rate=25", "-f", "lavfi", "-i", "sine=frequency=330", "-t", "2",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"]


def camera(seconds, size="320x240"):
    """An older camera's .MOV: MPEG-4 Part 2, which a browser shows no picture of, with AAC sound."""
    return ["-f", "lavfi", "-i", "testsrc=size=%s:rate=30" % size, "-f", "lavfi", "-i", "sine=frequency=550",
            "-t", str(seconds), "-c:v", "mpeg4", "-q:v", "5", "-c:a", "aac", "-shortest"]


@unittest.skipIf(TOOLS.problem, "ffmpeg is not installed on this machine")
class HeldClips(gathered.AGathering):

    def setUp(self):
        super().setUp()
        self.holding = gather_import.holding_folder(self.gather_path)
        clip_makings.reopen()   # a test that drained a server in this process leaves the makings halted

    def sent_clip(self, name, arguments):
        os.makedirs(self.sources, exist_ok=True)
        return corpus.clip(os.path.join(self.sources, name), ["-y", "-loglevel", "error"] + arguments, TOOLS.ffmpeg)

    def held_name(self, candidate_id):
        return self.candidate(candidate_id)[2]

    def ask(self, candidate_id, extension, wait=WAIT):
        return held_clips.ask(self.holding, self.held_name(candidate_id), extension, lambda: TOOLS, wait=wait)

    def made(self):
        folder = os.path.join(self.holding, holding.MADE)
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def assert_a_poster(self, path):
        with Image.open(path) as picture:
            self.assertEqual("JPEG", picture.format)
            self.assertLessEqual(max(picture.size), thumbs.SIZE)


class APhoneMovAndAnMp4(HeldClips):

    def test_each_shows_its_poster_and_plays_as_it_is(self):
        phone = self.take_in(self.sent_clip("IMG_0412.MOV", PHONE))
        mp4 = self.take_in(self.sent_clip("VID_0007.mp4", MP4))

        for candidate, extension, media_type in ((phone, ".MOV", "video/quicktime"), (mp4, ".mp4", "video/mp4")):
            held = self.ask(candidate, extension)
            self.assertIsNone(held.problem)
            self.assertFalse(held.under_way)
            self.assert_a_poster(held.poster)
            # The held file itself: HEVC and H.264 play as they are (convertible), nothing converted.
            self.assertEqual(holding.path_of(self.holding, self.held_name(candidate)), held.playable)
            self.assertEqual(media_type, held.media_type)
            self.assertFalse(held.converted)
        self.assertEqual(sorted(self.held_name(c) + holding.POSTER for c in (phone, mp4)), self.made())
        self.assertEqual([], self.in_folder())

    def test_the_first_ask_answers_at_once_and_a_later_one_what_was_made(self):
        mp4 = self.take_in(self.sent_clip("VID_0008.mp4", MP4))
        gate = threading.Event()
        real = video_frames.streams

        def held_back(*args, **kwargs):
            gate.wait(WAIT)
            return real(*args, **kwargs)
        with mock.patch.object(video_frames, "streams", side_effect=held_back):
            first = self.ask(mp4, ".mp4", wait=None)
            self.assertEqual((None, None, True), (first.poster, first.playable, first.under_way))
            gate.set()
            later = self.ask(mp4, ".mp4")
        self.assertFalse(later.under_way)
        self.assertIsNotNone(later.poster)
        self.assertIsNotNone(later.playable)


class AnAskAsItsMakingEnds(unittest.TestCase):

    def test_it_answers_what_the_making_ended_with(self):
        making = clip_makings._Making()

        class Ending:   # the making ends between the answer's reads
            def is_alive(self):
                making.playable, making.media_type = "made.mp4", "video/mp4"
                return False
        making.thread = Ending()

        answered = making.answer()

        self.assertEqual(("made.mp4", False), (answered.playable, answered.under_way),
                         "never 'nothing more will come' with nothing made")


class ACameraMovNoBrowserPlays(HeldClips):

    def test_it_is_converted_into_the_holding_area_and_the_import_copies_the_original(self):
        candidate = self.take_in(self.sent_clip("MVI_0021.MOV", camera(2)))

        held = self.ask(candidate, ".MOV")

        self.assertIsNone(held.problem)
        self.assertTrue(held.converted)
        self.assertEqual(("video/mp4", holding.made_path(self.holding, self.held_name(candidate), holding.PLAYABLE)),
                         (held.media_type, held.playable))
        made = video_frames.streams(TOOLS, held.playable)
        self.assertEqual(("h264", "aac"), (made.video, made.audio))
        self.assert_a_poster(held.poster)
        self.assertEqual([], self.in_folder())
        name = self.held_name(candidate)
        with open(held.playable, "rb") as handle:
            copy = handle.read()
        streamed = b"".join(held_clips.span(self.holding, name, True, at, 65536) for at in range(0, len(copy), 65536))
        self.assertEqual(copy, streamed, "a route streams the copy a piece at a time, holding no handle between")

        self.approve(candidate)
        result = self.import_now()

        self.assertEqual(1, result.changed, result)
        self.assertEqual(["MVI_0021.MOV"], self.in_folder())
        imported = video_frames.streams(TOOLS, os.path.join(self.folder, "MVI_0021.MOV"))
        self.assertEqual("mpeg4", imported.video, "the original is imported, not its converted copy")
        # Released with the held file: nothing made of it is left.
        self.assertEqual([], self.made())
        self.assertEqual(held_clips.NOT_HELD, self.ask(candidate, ".MOV").problem)
        self.assertIsNone(held_clips.span(self.holding, name, True, 0, 65536))


class AnOlderFormatClip(HeldClips):

    def test_it_is_refused_when_it_arrives_and_nothing_is_held(self):
        path = self.sent_clip("MOV00412.avi", ["-f", "lavfi", "-i", "testsrc=size=160x120:rate=10", "-t", "1",
                                               "-c:v", "mpeg4"])
        with open(path, "rb") as handle:
            taken = gather_import.take_in(self.gather_path, self.gathering, self.sender, "drop",
                                          io.BytesIO(handle.read()), "MOV00412.avi", at=gathered.AT)

        self.assertFalse(taken.ok)
        self.assertEqual(gather_import.NOT_A_KEPT_CLIP, taken.message())
        self.assertEqual([], [name for name in self.held() if name != holding.MADE])
        self.assertEqual(0, gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT COUNT(*) FROM candidates").fetchone()[0]))


class AClipCutShort(HeldClips):

    def test_it_is_said_once_and_not_read_again_at_every_ask(self):
        with open(self.sent_clip("IMG_0413.MOV", PHONE), "rb") as handle:
            whole = handle.read()
        # A phone writes its index last: cut short, the clip has none.
        candidate = gather_import.take_in(self.gather_path, self.gathering, self.sender, "drop",
                                          io.BytesIO(whole[:len(whole) // 2]), "IMG_0413.MOV", at=gathered.AT)
        self.assertTrue(candidate.ok, candidate.message())
        candidate = candidate.details["candidate"]

        with mock.patch.object(video_frames, "streams", wraps=video_frames.streams) as read:
            held = self.ask(candidate, ".MOV")
            again = self.ask(candidate, ".MOV")

        self.assertEqual(video_frames.NOT_A_VIDEO, held.problem)
        self.assertEqual((None, None, False), (held.poster, held.playable, held.under_way))
        self.assertEqual(held, again)
        self.assertEqual(1, read.call_count, "a file's problem is not read again at every ask")
        self.assertEqual([], self.made())


class AServerStoppedMidConversion(HeldClips):

    def test_its_ffmpeg_ends_with_it_and_the_next_process_converts_the_clip_again(self):
        candidate = self.take_in(self.sent_clip("MVI_0105.MOV", camera(120, "1280x720")))
        name = self.held_name(candidate)

        ended = processes.run([sys.executable, "-c", SERVER_ENDED_MID_CONVERSION, ROOT, self.holding, name],
                              capture_output=True, text=True, timeout=WAIT)
        self.assertGreater(int((ended.stdout.split() or ["0"])[-1]), 0, "it ended mid-conversion: " + ended.stderr[-500:])

        # The next process (this one) asks: its ffmpeg ended with it, so its temp is removed and claimed again. Asked
        # again while Windows ends that ffmpeg (a moment), as the review page asks again.
        answers = []

        def not_held_elsewhere():
            answers.append(self.ask(candidate, ".MOV"))
            return answers[-1].problem != clip_makings.CONVERTED_ELSEWHERE
        wait_until(not_held_elsewhere, 2, 0.25, "the ended server's ffmpeg to let its temp go")
        held = answers[-1]

        self.assertIsNone(held.problem)
        self.assertTrue(held.converted)
        self.assertEqual(sorted(name + suffix for suffix in (holding.PLAYABLE, holding.POSTER)), self.made())


class AnUpdateWhileAHeldClipConverts(HeldClips):

    def test_the_drain_stops_its_ffmpeg_waits_for_it_and_the_next_ask_converts_it(self):
        candidate = self.take_in(self.sent_clip("MVI_0107.MOV", camera(30, "1280x720")))
        lifecycle = Lifecycle(version="v", launcher_token="a-token", runtime=Runtime())
        started, ended = threading.Event(), []
        real = clip_convert.convert

        def converting(*args, **kwargs):
            started.set()
            ended.append(real(*args, **kwargs))
            return ended[-1]
        with mock.patch.object(clip_convert, "convert", side_effect=converting):
            self.ask(candidate, ".MOV", wait=None)
            self.assertTrue(started.wait(WAIT))
            drained = lifecycle.drain(30, 0, lease=60)
            self.assertEqual([clip_convert.STOPPED], ended, "stopped and waited for before the drain answered")
            lifecycle.resume()

        self.assertEqual({"drained": True}, drained)
        self.assertEqual([self.held_name(candidate) + holding.POSTER], self.made(), "its poster kept, no temp left")
        told = self.ask(candidate, ".MOV")   # the page's next poll is told, once: a moment's problem is said
        self.assertEqual((clip_makings.STOPPED, True, False), (told.problem, told.again, told.under_way))
        again = self.ask(candidate, ".MOV")
        self.assertIsNone(again.problem)
        self.assertTrue(again.converted)


class ACopyThatDoesNotCheckOut(HeldClips):

    def test_it_is_said_once_and_not_converted_again_at_every_ask(self):
        # The file's own problem, found again by every conversion of it: a copy of another length than its original's.
        candidate = self.take_in(self.sent_clip("MVI_0110.MOV", camera(2)))
        short = "its converted copy is 1.00 s long and the original 2.00 s"
        with mock.patch.object(clip_convert, "verified", return_value=short), \
                mock.patch.object(clip_convert, "convert", wraps=clip_convert.convert) as converting:
            first = self.ask(candidate, ".MOV")
            again = self.ask(candidate, ".MOV")

        self.assertEqual((clip_makings.NOT_CONVERTED % short, None, False), (first.problem, first.playable, first.under_way))
        self.assertEqual(first, again)
        self.assertEqual(1, converting.call_count, "a file's problem is not converted again at every ask")
        self.assertEqual([self.held_name(candidate) + holding.POSTER], self.made(), "its poster kept, no temp left")


class AnAskWhileAnUpdateDrains(HeldClips):

    def test_it_makes_nothing_and_the_drain_ends(self):
        candidate = self.take_in(self.sent_clip("MVI_0111.MOV", camera(2)))
        lifecycle = Lifecycle(version="v", launcher_token="a-token", runtime=Runtime())
        request = threading.get_ident()
        self.assertTrue(lifecycle._enter(False, request), "a request in flight, which the drain waits for")
        drained = []
        draining = threading.Thread(target=lambda: drained.append(lifecycle.drain(30, 0, lease=60)))
        draining.start()
        try:
            wait_until(lambda: lifecycle._closed, WAIT, 0.05, "the drain to close the server")
            during = self.ask(candidate, ".MOV")   # the request in flight asks for the clip
        finally:
            lifecycle._leave(request)
            draining.join(WAIT)
        lifecycle.resume()

        self.assertEqual((clip_makings.STOPPED, None, None, False),
                         (during.problem, during.poster, during.playable, during.under_way))
        self.assertEqual([], self.made(), "nothing made while the drain held")
        self.assertEqual([{"drained": True}], drained)
        after = self.ask(candidate, ".MOV")
        self.assertIsNone(after.problem)
        self.assertTrue(after.converted)


class ManyClipsAskedAtOnce(HeldClips):

    def test_their_streams_are_read_a_few_at_a_time(self):
        candidates = [self.take_in(self.sent_clip("VID_02%02d.mp4" % number, MP4[:-1] + ["-metadata", "title=%d" % number,
                                                                                         "-shortest"]))
                      for number in range(5)]
        real, lock, now, most = video_frames.streams, threading.Lock(), [0], [0]

        def counted(*args, **kwargs):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            try:
                time.sleep(0.3)
                return real(*args, **kwargs)
            finally:
                with lock:
                    now[0] -= 1
        with mock.patch.object(video_frames, "streams", side_effect=counted):
            for candidate in candidates:
                self.ask(candidate, ".mp4", wait=None)
            answers = [self.ask(candidate, ".mp4") for candidate in candidates]

        self.assertEqual([None] * 5, [answer.problem for answer in answers])
        self.assertEqual(clip_makings.STREAMS_AT_ONCE, most[0])


class AHeldClipAndALibrarysConvertAtOnce(HeldClips):

    def test_their_ffmpegs_take_turns(self):
        candidate = self.take_in(self.sent_clip("MVI_0108.MOV", camera(20, "1280x720")))
        library_clip = self.sent_clip("MVI_0109.MOV", camera(4, "320x200"))
        temp = clip_convert.temp_of(clip_convert.target_of(library_clip))
        real, lock, now, most, began = clip_convert._watched, threading.Lock(), [0], [0], threading.Event()

        def counted(*args, **kwargs):   # runs while a conversion's ffmpeg does
            began.set()
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            try:
                return real(*args, **kwargs)
            finally:
                with lock:
                    now[0] -= 1
        made = []
        with mock.patch.object(clip_convert, "_watched", side_effect=counted):
            self.ask(candidate, ".MOV", wait=None)
            self.assertTrue(began.wait(WAIT), "the held clip converts")
            self.assertIs(True, clip_convert.claimed(temp))
            converting = threading.Thread(target=lambda: made.append(clip_convert.convert(
                TOOLS, library_clip, temp, video_frames.streams(TOOLS, library_clip))))
            converting.start()
            held = self.ask(candidate, ".MOV")
            converting.join(WAIT)

        self.assertEqual([None], made)
        self.assertTrue(held.converted)
        self.assertEqual(1, most[0], "one ffmpeg converting at a time in the process")
        os.remove(temp)


class AMomentsProblem(HeldClips):

    def test_no_room_is_said_and_the_next_ask_converts_once_there_is(self):
        candidate = self.take_in(self.sent_clip("MVI_0101.MOV", camera(2)))
        no_room = clip_convert.NO_ROOM.format(3, 1)
        with mock.patch.object(clip_convert, "room_for", return_value=no_room):
            first = self.ask(candidate, ".MOV")

        self.assertEqual((clip_makings.NOT_CONVERTED % no_room, None, False),
                         (first.problem, first.playable, first.under_way))
        later = self.ask(candidate, ".MOV")
        self.assertIsNone(later.problem)
        self.assertTrue(later.converted)

    def test_a_temp_another_process_holds_is_said_once_and_tried_again_when_it_lets_go(self):
        candidate = self.take_in(self.sent_clip("MVI_0102.MOV", camera(2)))
        name = self.held_name(candidate)
        os.makedirs(os.path.join(self.holding, holding.MADE), exist_ok=True)
        temp = clip_convert.temp_of(holding.made_path(self.holding, name, holding.PLAYABLE))
        with open(temp, "wb"):   # held open: Windows will not remove it, as another process's ffmpeg holds it
            first = self.ask(candidate, ".MOV")

        self.assertEqual(clip_makings.CONVERTED_ELSEWHERE, first.problem, "said once, not wrapped in another sentence")
        later = self.ask(candidate, ".MOV")
        self.assertIsNone(later.problem)
        self.assertTrue(later.converted)

    def test_the_same_bytes_sent_again_after_a_release_are_shown_again(self):
        path = self.sent_clip("VID_0103.mp4", MP4)
        first = self.take_in(path)
        gather.write(self.gather_path, lambda conn: conn.execute(
            "UPDATE candidates SET status = ? WHERE id = ?", (gather.IMPORTED, first)))
        gather_import.release(self.gather_path, [self.held_name(first)])
        self.assertEqual(held_clips.NOT_HELD, self.ask(first, ".mp4").problem)

        another = gather.write(self.gather_path, lambda conn: gather.add_contributor(
            conn, self.gathering, "Tamsin Verrall", "drop", gathered.AT))
        with open(path, "rb") as handle:
            taken = gather_import.take_in(self.gather_path, self.gathering, another, "drop", io.BytesIO(handle.read()),
                                          "VID_0103.mp4", at=gathered.AT)
        self.assertTrue(taken.ok, taken.message())
        again = self.ask(taken.details["candidate"], ".mp4")

        self.assertEqual(self.held_name(first), self.held_name(taken.details["candidate"]))
        self.assertIsNone(again.problem)
        self.assertEqual(holding.path_of(self.holding, self.held_name(first)), again.playable)


class TwoAsksAtOnce(HeldClips):

    def test_they_make_one_conversion_and_both_answer_it(self):
        candidate = self.take_in(self.sent_clip("MVI_0022.MOV", camera(2)))
        together = threading.Barrier(2)
        answers = []

        def asking():
            together.wait(WAIT)
            answers.append(self.ask(candidate, ".MOV"))
        with mock.patch.object(clip_convert, "convert", wraps=clip_convert.convert) as converting:
            threads = [threading.Thread(target=asking) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(WAIT)

        self.assertEqual(1, converting.call_count)
        self.assertEqual(2, len(answers))
        self.assertEqual(answers[0], answers[1])
        self.assertTrue(answers[0].converted)
        self.assertEqual(sorted(self.held_name(candidate) + suffix for suffix in (holding.PLAYABLE, holding.POSTER)),
                         self.made())


class AClipLetGoWhileItConverts(HeldClips):

    def test_its_ffmpeg_is_stopped_and_nothing_made_of_it_is_left(self):
        candidate = self.take_in(self.sent_clip("MVI_0023.MOV", camera(30, "1280x720")))
        started, ended = threading.Event(), []
        real = clip_convert.convert

        def converting(*args, **kwargs):
            started.set()
            ended.append(real(*args, **kwargs))
            return ended[-1]
        with mock.patch.object(clip_convert, "convert", side_effect=converting):
            self.ask(candidate, ".MOV", wait=None)
            self.assertTrue(started.wait(WAIT))
            gather.write(self.gather_path, lambda conn: conn.execute(
                "UPDATE candidates SET status = ? WHERE id = ?", (gather.IMPORTED, candidate)))

            self.assertEqual(1, gather_import.release(self.gather_path, [self.held_name(candidate)]))

            after = self.ask(candidate, ".MOV")
        self.assertEqual([clip_convert.STOPPED], ended)
        self.assertEqual((held_clips.NOT_HELD, None, None, False),
                         (after.problem, after.poster, after.playable, after.under_way))
        self.assertEqual([], self.made())
        self.assertEqual([], [name for name in self.held() if name != holding.MADE])


class AClipLetGoWhileItWaitsForAPoster(HeldClips):

    def test_its_wait_ends_and_the_release_is_prompt(self):
        candidate = self.take_in(self.sent_clip("VID_0106.mp4", MP4))
        waiting = threading.Event()
        turns = threading.Semaphore(0)   # every poster run taken: a grid of clips scrolled past
        real = turns.acquire

        def taking(*args, **kwargs):
            waiting.set()
            return real(*args, **kwargs)
        turns.acquire = taking
        with mock.patch.object(thumbs, "_poster_runs", turns):
            self.ask(candidate, ".mp4", wait=None)
            self.assertTrue(waiting.wait(WAIT))
            gather.write(self.gather_path, lambda conn: conn.execute(
                "UPDATE candidates SET status = ? WHERE id = ?", (gather.IMPORTED, candidate)))
            began = time.monotonic()
            removed = gather_import.release(self.gather_path, [self.held_name(candidate)])
            took = time.monotonic() - began

        self.assertEqual(1, removed)
        self.assertLess(took, 3)
        self.assertEqual([], self.made())


class AReadThatDoesNotStopInTime(HeldClips):

    def test_its_release_holds_no_arrival_back_and_the_sweep_removes_the_file_once_the_read_ended(self):
        candidate = self.take_in(self.sent_clip("VID_0104.mp4", MP4))
        name = self.held_name(candidate)
        reading, let_go = threading.Event(), threading.Event()
        real = video_frames.streams

        def deaf(*args, **kwargs):   # a read that does not hear its stop: an ffprobe blocked in a read
            reading.set()
            let_go.wait(WAIT)
            return real(*args, **kwargs)
        gather.write(self.gather_path, lambda conn: conn.execute(
            "UPDATE candidates SET status = ? WHERE id = ?", (gather.IMPORTED, candidate)))
        took = {}

        def releasing():
            began = time.monotonic()
            took["removed"] = gather_import.release(self.gather_path, [self.held_name(candidate)])
            took["release"] = time.monotonic() - began
        with mock.patch.object(video_frames, "streams", side_effect=deaf), \
                mock.patch.object(holding, "RELEASE_WAIT", 1), \
                self.assertLogs("tagpup.services.gather_import", "WARNING") as said:
            self.ask(candidate, ".mp4", wait=None)
            self.assertTrue(reading.wait(WAIT))
            release = threading.Thread(target=releasing)
            release.start()
            began = time.monotonic()
            self.take_in(self.sent_photo("IMG_0900.jpg"))
            arrival = time.monotonic() - began
            release.join(WAIT)
            let_go.set()
            self.ask(candidate, ".mp4")

        self.assertLess(arrival, 0.9, "an arrival does not wait behind a read of a released file")
        self.assertEqual(0, took["removed"])
        self.assertLess(took["release"], 5)
        self.assertEqual([gather_import.STILL_READ % 1], [record.getMessage() for record in said.records])
        self.assertIn(name, self.held(), "left in holding")

        self.assertEqual(1, gather_import.swept(self.gather_path), "the sweep removes it")
        self.assertNotIn(name, self.held())
        self.assertEqual([], self.made())


if __name__ == "__main__":
    unittest.main()
