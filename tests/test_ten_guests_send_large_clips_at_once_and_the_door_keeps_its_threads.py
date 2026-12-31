"""I112: a drop link shared with a team, ten guests send large clips at once, and the door keeps its threads
(Integration; docs/plans/door-hardening.md, DN1). Each guest's last chunk is answered at once, received and being taken
in, while the fetch job takes the files in one after another on its own thread: the kind check, the copy into holding
and its SHA-256 never run on a guest's request, so ten whole clips of up to 2 GB hold none of the door's threads. Once
the fetch job's pass ends each clip is one candidate, credited to its own guest. A file received whole and waiting for
the job holds no place of a file being sent: while the job is busy (a clip's copy, or the owner's fetch of a source),
each guest goes on to their next file and the link takes an eleventh. In a home of its own through Flask's test client;
fictional names only.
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
    send = drops.AGuestDrops.send
    chunk_on = drops.AGuestDrops.chunk_on   # send's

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

    def held_take_in(self):
        """gather_import.take_in held on the fetch job's thread, as a 2 GB clip's copy or the owner's fetch holds the
        job: (the patch, set once the first take-in is under way, release)."""
        real, running, release = gather_import.take_in, threading.Event(), threading.Event()
        self.threads = []

        def held_on_its_thread(*args, **kwargs):
            self.threads.append(threading.current_thread().name)
            running.set()
            release.wait(30)
            return real(*args, **kwargs)
        self.addCleanup(release.set)
        return mock.patch.object(gather_import, "take_in", held_on_its_thread), running, release

    def begun(self, token, guest, name, phone):
        status, told = self.ask("POST", token, "upload", phone, json={"guest": guest, "name": name, "size": 100})
        return status, told.get("error")

    def test_ten_guests_last_chunks_are_answered_while_the_fetch_job_takes_their_clips_in(self):
        token = self.link(unlocked=False)
        phones = [{"X-Forwarded-For": "203.0.113.%d" % (10 + number), "X-TagPup": "1"} for number in range(len(TEAM))]
        sent, guests = [], []
        for name, phone in zip(TEAM, phones):
            self.unlock(token, headers=phone)
            guest = self.guest(token, name, headers=phone)
            guests.append(guest)
            clip = drops.mp4() + drops.box(b"free", name.encode("ascii") * 400)   # its own bytes, a few chunks
            upload = self.begin(token, guest, "MVI_%04d.mp4" % len(sent), clip, headers=phone)
            offset = 0
            while offset + drops.SMALL_CHUNK < len(clip):
                status, told = self.chunk(token, upload, offset, clip[offset:offset + drops.SMALL_CHUNK], headers=phone)
                self.assertEqual(200, status, told)
                offset = told["offset"]
            sent.append((phone, upload, offset, clip))
        self.assertEqual(drop.MOST_OPEN, len(sent), "the link's every place open at once")

        held, running, release = self.held_take_in()   # a 2 GB clip's copy and SHA-256: until every guest is answered
        answers = []
        with held:
            for number, (phone, upload, offset, clip) in enumerate(sent):
                answers.append(self.chunk(token, upload, offset, clip[offset:], headers=phone))
                if number == 0:
                    self.assertTrue(running.wait(30), "the first clip's take-in begun on the fetch job")
            self.assertFalse(release.is_set())
            self.assertEqual([(200, True, True)] * len(TEAM),
                             [(status, told.get("done"), told.get("taking_in")) for status, told in answers],
                             "every guest told at once their clip was received, the first still being taken in")
            first_phone = sent[0][0]
            first_guest = guests[0]
            self.assertEqual([(200, None)] * drop.OPEN_A_GUEST,
                             [self.begun(token, first_guest, "MVI_1%d.mp4" % number, first_phone)
                              for number in range(drop.OPEN_A_GUEST)],
                             "ten clips wait whole: the link's places are free, a guest goes on to their next files")
            self.assertEqual((429, drop.SENDING), self.begun(token, first_guest, "MVI_19.mp4", first_phone),
                             "and three being sent are still a guest's most")
            late_phone = {"X-Forwarded-For": "203.0.113.40", "X-TagPup": "1"}
            self.unlock(token, headers=late_phone)
            late = self.guest(token, "Kestrel Ambrose", headers=late_phone)
            self.assertEqual((200, None), self.begun(token, late, "MVI_0099.mp4", late_phone), "the link's eleventh")
            listed = self.local.get("/api/drop", base_url=drops.LOCAL).get_json()["links"][0]
            self.assertEqual(drop.OPEN_A_GUEST + 1, listed["uploading"], "the owner is told of the files being sent alone")
            release.set()
            self.assertTrue(fetch_job.FETCHER.wait(30))
        self.assertEqual(["GatherFetchThread"] * len(TEAM), self.threads, "never a guest's request's thread")
        rows = gather.read(self.gather_path, lambda cursor: cursor.execute(
            "SELECT k.display_name, c.kind FROM candidates c JOIN contributors k ON k.id = c.contributor_id"
            " WHERE c.gathering_id = ? ORDER BY c.id", (self.gathering,)).fetchall(), [])
        self.assertEqual(sorted((name, "video") for name in TEAM), sorted(rows), "each clip credited to its own guest")
        progress = [self.ask("GET", token, "chunk?upload=" + upload, phone)[1] for phone, upload, _o, _c in sent]
        self.assertEqual([True] * len(TEAM), [told["done"] for told in progress])

    def test_a_guest_whose_three_files_wait_to_be_taken_in_begins_a_fourth_at_once(self):
        """The guest's page sends three at a time and begins the fourth as the first is answered received: the fetch job
        busy, three received files hold none of the guest's places of a file being sent."""
        token = self.link(unlocked=False)
        phone = {"X-Forwarded-For": "203.0.113.30", "X-TagPup": "1"}
        self.unlock(token, headers=phone)
        guest = self.guest(token, "Linnea Waverley", headers=phone)
        held, running, release = self.held_take_in()
        with held:
            told = [self.send(token, guest, "IMG_%04d.jpg" % number, drops.jpeg(40 + number), headers=phone)
                    for number in range(drop.OPEN_A_GUEST)]
            self.assertTrue(running.wait(30), "the first file's take-in under way on the fetch job")
            self.assertEqual([True] * drop.OPEN_A_GUEST, [answer.get("taking_in") for answer in told])
            self.assertEqual((200, None), self.begun(token, guest, "IMG_0099.jpg", phone),
                             "the fourth begun at once, not told three are being sent")
            release.set()
            self.assertTrue(fetch_job.FETCHER.wait(30))
        self.assertEqual(drop.OPEN_A_GUEST, gather.read(self.gather_path, lambda cursor: cursor.execute(
            "SELECT COUNT(*) FROM candidates WHERE gathering_id = ?", (self.gathering,)).fetchone()[0], 0))


if __name__ == "__main__":
    unittest.main()
