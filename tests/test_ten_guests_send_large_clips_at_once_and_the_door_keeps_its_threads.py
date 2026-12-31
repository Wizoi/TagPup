"""I112: a drop link shared with a team, ten guests send large clips at once, and the door keeps its threads
(Integration; docs/plans/door-hardening.md, DN1). Each guest's last chunk is answered at once, received and being taken
in, while the fetch job takes the files in one after another on its own thread: the kind check, the copy into holding
and its SHA-256 never run on a guest's request, so ten whole clips of up to 2 GB hold none of the door's threads. Once
the fetch job's pass ends each clip is one candidate, credited to its own guest. In a home of its own through Flask's
test client; fictional names only.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_a_guest_drops_files_into_a_gathering as drops  # noqa: E402
from test_the_remote_door import RemoteDoor  # noqa: E402

from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import gather_import  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import security  # noqa: E402

TEAM = ("Ansel Brightwater", "Bryony Quill", "Cassian Merrow", "Delphine Ashgrove", "Emrys Talbot", "Fenna Holloway",
        "Gideon Starling", "Hester Pennant", "Isolde Varga", "Jasper Thornbury")


class TenGuestsSendAtOnce(RemoteDoor):
    # The guest's requests and the admin's link, as the drop link's own test sends them.
    admin_post = drops.AGuestDrops.admin_post
    link = drops.AGuestDrops.link
    unlock = drops.AGuestDrops.unlock
    ask = drops.AGuestDrops.ask
    guest = drops.AGuestDrops.guest
    begin = drops.AGuestDrops.begin
    chunk = drops.AGuestDrops.chunk

    def setUp(self):
        super().setUp()
        fetch_job.FETCHER.start()   # as the server starts it: a server a test before ran (tagpup_web.main) stopped it
        self.addCleanup(fetch_job.FETCHER.wait)
        self.public = self.app(public=True).test_client()
        self.local = self.app(door=security.LOCAL_DOOR).test_client()
        self.gather_path = gather.file_in(self.home.data)
        self.gathering = gather.write(self.gather_path, lambda conn: gather.add_gathering(
            conn, "library.db", "Events/Regatta", "2026-08-01T08:00:00Z", "2026-08-01T20:00:00Z", "Europe/London",
            ("drop",), self.admin, "2026-07-20T09:00:00Z"))
        for name, value in (("MOST_CHUNK", drops.SMALL_CHUNK),
                            ("CHUNKS_PER_ADDRESS", drop.accounts.Limit(10 ** 6, 1.0, 0.0)),
                            ("CHUNKS_PER_LINK", drop.accounts.Limit(10 ** 6, 1.0, 0.0))):
            patched = mock.patch.object(drop, name, value)
            patched.start()
            self.addCleanup(patched.stop)

    def test_ten_guests_last_chunks_are_answered_while_the_fetch_job_takes_their_clips_in(self):
        token = self.link(unlocked=False)
        phones = [{"X-Forwarded-For": "203.0.113.%d" % (10 + number), "X-TagPup": "1"} for number in range(len(TEAM))]
        sent = []
        for name, phone in zip(TEAM, phones):
            self.unlock(token, headers=phone)
            guest = self.guest(token, name, headers=phone)
            clip = drops.mp4() + drops.box(b"free", name.encode("ascii") * 400)   # its own bytes, a few chunks
            upload = self.begin(token, guest, "MVI_%04d.mp4" % len(sent), clip, headers=phone)
            offset = 0
            while offset + drops.SMALL_CHUNK < len(clip):
                status, told = self.chunk(token, upload, offset, clip[offset:offset + drops.SMALL_CHUNK], headers=phone)
                self.assertEqual(200, status, told)
                offset = told["offset"]
            sent.append((phone, upload, offset, clip))
        self.assertEqual(drop.MOST_OPEN, len(sent), "the link's every place open at once")

        real, threads, running, release = gather_import.take_in, [], threading.Event(), threading.Event()

        def held_on_its_thread(*args, **kwargs):   # a 2 GB clip's copy and SHA-256: held until every guest is answered
            threads.append(threading.current_thread().name)
            running.set()
            release.wait(30)
            return real(*args, **kwargs)
        self.addCleanup(release.set)
        answers = []
        with mock.patch.object(gather_import, "take_in", held_on_its_thread):
            for number, (phone, upload, offset, clip) in enumerate(sent):
                answers.append(self.chunk(token, upload, offset, clip[offset:], headers=phone))
                if number == 0:
                    self.assertTrue(running.wait(30), "the first clip's take-in begun on the fetch job")
            self.assertFalse(release.is_set())
            self.assertEqual([(200, True, True)] * len(TEAM),
                             [(status, told.get("done"), told.get("taking_in")) for status, told in answers],
                             "every guest told at once their clip was received, the first still being taken in")
            release.set()
            self.assertTrue(fetch_job.FETCHER.wait(30))
        self.assertEqual(["GatherFetchThread"] * len(TEAM), threads, "never a guest's request's thread")
        rows = gather.read(self.gather_path, lambda cursor: cursor.execute(
            "SELECT k.display_name, c.kind FROM candidates c JOIN contributors k ON k.id = c.contributor_id"
            " WHERE c.gathering_id = ? ORDER BY c.id", (self.gathering,)).fetchall(), [])
        self.assertEqual(sorted((name, "video") for name in TEAM), sorted(rows), "each clip credited to its own guest")
        progress = [self.ask("GET", token, "chunk?upload=" + upload, phone)[1] for phone, upload, _o, _c in sent]
        self.assertEqual([True] * len(TEAM), [told["done"] for told in progress])


if __name__ == "__main__":
    unittest.main()
