"""A guest drops files into a gathering (Integration, I41; docs/plans/event-gathering.md, D1): the owner makes a drop link
for an event's gathering at this PC, and guests open it at the public door on their phones, give their names and send
photos and a video in chunks. A file cut off part way goes on from where it stopped; two guests send at once; a link
closed while a file is under way refuses its next chunk and keeps none of it, and every file its guest was told was
sent reaches the review (DECISIONS 2026-12-31): a Close landing with a last chunk refuses it or keeps it, never "Sent."
and then removed; a Finish while one is taken in closes the link, says how many and finishes on the next press, a
guest sending every few seconds never holding it off; the owner finishing the gathering ends
its link the same way, a link finished before that fix too, and it is neither made nor reopened after; the owner
cancelling it as a chunk arrives refuses the next and keeps none of it (I43); past the link's date it stays open, a
file begun before the date or after it taken and marked late by the instant its last chunk is taken, until the owner
closes the link or ends the gathering, its passcode asked as before (DECISIONS 2026-12-18); a file named
.jpg that is no photo is
refused, and a PNG named .jpg is taken as the PNG it is; a passcode guessed too often locks the guesser out, and nothing
is sent without it; the admin's routes are not served at the public door, and a gathering's view in the
grid is the admin's alone though its routes are a viewer's. Each in a home of its own through Flask's test
client; fictional names only.
"""
import base64
import collections
import datetime
import hashlib
import hmac
import io
import os
import struct
import sys
import unittest
import zlib
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.files import holding  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import gather_import, gatherings, link_tokens, security_settings, share_links  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import security, share_routes  # noqa: E402

PHONE = {"X-Forwarded-For": "203.0.113.40", "X-TagPup": "1"}
OTHER_PHONE = {"X-Forwarded-For": "198.51.100.23", "X-TagPup": "1"}
GUESSER = {"X-Forwarded-For": "192.0.2.77", "X-TagPup": "1"}
INSTANT = "%Y-%m-%dT%H:%M:%SZ"
SMALL_CHUNK = 4096
GB = 1024 ** 3
Usage = collections.namedtuple("Usage", "total used free")
#: What an admin might type as a link's passcode: make takes none, it makes one (the main session's decision, 2026-12-15).
TYPED = "lantern-glow"


def jpeg(colour, side=200):
    out = io.BytesIO()
    Image.effect_noise((side, side), 60).convert("RGB").save(out, format="JPEG", quality=95)
    return out.getvalue()[:2] + bytes([0xFF, 0xFE, 0, 5]) + bytes([colour, 1, 2]) + out.getvalue()[2:]


def png():
    out = io.BytesIO()
    Image.new("RGB", (40, 30), (10, 200, 30)).save(out, format="PNG")
    return out.getvalue()


def box(kind, body=b""):
    return (8 + len(body)).to_bytes(4, "big") + kind + body


def mp4(brand=b"isom\x00\x00\x02\x00isomiso2mp41"):
    """A clip as a phone writes one: its brand, its movie box with its header and a track, its media."""
    return (box(b"ftyp", brand) + box(b"moov", box(b"mvhd", bytes(100)) + box(b"trak", box(b"tkhd", bytes(84))))
            + box(b"mdat", bytes(3000)))


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


class CountedReads:
    """A file opened by drop.kind_of, its reads counted: a whole file's check reads a bounded number of times."""
    reads = 0

    def __init__(self, path, mode):
        self.handle = open(path, mode)

    def __enter__(self):
        return self

    def __exit__(self, *problem):
        self.handle.close()

    def seek(self, *where):
        return self.handle.seek(*where)

    def tell(self):
        return self.handle.tell()

    def read(self, *count):
        CountedReads.reads += 1
        return self.handle.read(*count)


def tiff(width, length):
    """A TIFF as a scanner writes one, little-endian: its first IFD's entries, ImageWidth (256) and ImageLength (257)
    among them unless given as None, then its strip."""
    entries = [(256, 4, width), (257, 4, length), (258, 3, 8), (259, 3, 1), (262, 3, 1), (273, 4, 0), (277, 3, 1),
               (278, 4, length or 1), (279, 4, 16)]
    entries = [entry for entry in entries if entry[2] is not None]
    strip = 8 + 2 + 12 * len(entries) + 4
    table = b"".join(struct.pack("<HHII", tag, kind, 1, strip if tag == 273 else value) for tag, kind, value in entries)
    return b"II*\x00\x08\x00\x00\x00" + struct.pack("<H", len(entries)) + table + bytes(4) + bytes(16)


def heic():
    """A box file with no movie: an iPhone's photo, which the library does not take."""
    return box(b"ftyp", b"heic\x00\x00\x00\x00mif1heic") + box(b"meta", b"\x00" * 40) + box(b"mdat", b"\x00" * 200)


def soon(days=7):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class AGuestDrops(RemoteDoor):
    def setUp(self):
        super().setUp()
        fetch_job.FETCHER.start()   # as the server starts it: a server a test before ran (tagpup_web.main) stopped it
        self.addCleanup(fetch_job.FETCHER.wait)   # each whole file asks the fetch job to settle it: ended before the home
        self.public = self.app(public=True).test_client()
        self.local = self.app(door=security.LOCAL_DOOR).test_client()
        self.gather_path = gather.file_in(self.home.data)
        self.gathering = gather.write(self.gather_path, lambda conn: gather.add_gathering(
            conn, "library.db", "Events/Lakeside picnic", "2026-07-04T15:00:00Z", "2026-07-04T23:00:00Z",
            "America/Chicago", ("drop",), self.admin, "2026-07-01T09:00:00Z"))
        # Small chunks, so a photo is many; and as many a second as the test sends (the limit is a test of its own).
        for name, value in (("MOST_CHUNK", SMALL_CHUNK), ("CHUNKS_PER_ADDRESS", drop.accounts.Limit(10 ** 6, 1.0, 0.0)),
                            ("CHUNKS_PER_LINK", drop.accounts.Limit(10 ** 6, 1.0, 0.0))):
            patched = mock.patch.object(drop, name, value)
            patched.start()
            self.addCleanup(patched.stop)

    # ---- the admin's ----

    def admin_post(self, path, body, client=None, base_url=LOCAL):
        reply = (client or self.local).post(path, base_url=base_url, headers=SIGNED, json=body)
        return reply.status_code, reply.get_json()

    def link(self, unlocked=True, **body):
        """A new link's token, its passcode the one make gave (kept in self.passcodes); `unlocked`, its pass held by the
        first phone."""
        status, made = self.admin_post("/api/drop/make", dict({"gathering": self.gathering, "closes_at": soon()}, **body))
        self.assertEqual(200, status, made)
        self.passcodes = dict(getattr(self, "passcodes", {}), **{made["token"]: made["passcode"]})
        if unlocked:
            self.unlock(made["token"])
        return made["token"]

    def unlock(self, token, passcode=None, headers=PHONE, client=None):
        passcode = self.passcodes[token] if passcode is None else passcode
        status, told = self.ask("POST", token, "passcode", headers, client, json={"passcode": passcode})
        self.assertEqual(200, status, told)

    # ---- the guest's ----

    def ask(self, method, token, rest, headers=PHONE, client=None, **kwargs):
        reply = (client or self.public).open("/s/%s/drop/%s" % (token, rest), method=method, base_url=REMOTE,
                                             headers=headers, **kwargs)
        return reply.status_code, reply.get_json()

    def guest(self, token, name, headers=PHONE, client=None):
        status, told = self.ask("POST", token, "guest", headers, client, json={"name": name})
        self.assertEqual(200, status, told)
        return told["guest"]

    def begin(self, token, guest, name, data, headers=PHONE, client=None):
        status, told = self.ask("POST", token, "upload", headers, client,
                                json={"guest": guest, "name": name, "size": len(data)})
        self.assertEqual((200, 0), (status, told.get("offset")), told)
        return told["upload"]

    def chunk(self, token, upload, offset, data, headers=PHONE, client=None):
        return self.ask("POST", token, "chunk?upload=%s&offset=%d" % (upload, offset), headers, client, data=data,
                        content_type="text/plain")

    def send(self, token, guest, name, data, headers=PHONE, client=None):
        upload = self.begin(token, guest, name, data, headers, client)
        offset, told = 0, None
        while offset < len(data):
            status, told = self.chunk_on(token, upload, offset, data, headers, client)
            self.assertEqual(200, status, told)
            offset = told["offset"]
        return told

    def chunk_on(self, token, upload, offset, data, headers=PHONE, client=None):
        """The part of `data` at `offset` sent as the page sends it (web/share/drop.js): a Behind (409) with an offset,
        as a chunk meets while the fetch job's take-in looks at its upload (take_in_whole takes each upload of the
        gathering in turn), goes on from the offset given. (status, told) of the first other answer."""
        while True:
            status, told = self.chunk(token, upload, offset, data[offset:offset + SMALL_CHUNK], headers, client)
            if status != 409 or not isinstance(told.get("offset"), int):
                return status, told
            offset = told["offset"]

    def taken_in(self):
        """The fetch job's pass over the files made whole, ended: each takes in on its thread, never the request's."""
        self.assertTrue(fetch_job.FETCHER.wait(30), "the fetch job's pass ended")

    def candidates(self):
        self.taken_in()
        return gather.read(self.gather_path, lambda cursor: cursor.execute(
            "SELECT c.contributor_id, k.display_name, c.kind, c.original_name, c.size FROM candidates c"
            " JOIN contributors k ON k.id = c.contributor_id WHERE c.gathering_id = ? ORDER BY c.id",
            (self.gathering,)).fetchall(), [])

    def lateness(self):
        """[(name sent under, late)] of the gathering's candidates, as the drop's take-in wrote them."""
        self.taken_in()
        return gather.read(self.gather_path, lambda cursor: cursor.execute(
            "SELECT original_name, late FROM candidates WHERE gathering_id = ? ORDER BY id", (self.gathering,)).fetchall(),
            [])

    @staticmethod
    def clock(closes_at, seconds):
        """The drop's clock `seconds` past the link's date `closes_at` (0: the instant itself; below 0, before it)."""
        at = (datetime.datetime.strptime(closes_at, INSTANT) + datetime.timedelta(seconds=seconds)).strftime(INSTANT)
        return mock.patch.object(drop, "_now", lambda: at)

    def send_all_but_the_last(self, token, upload, data):
        """Every chunk of `data` but its last, sent; the offset of the last."""
        offset = 0
        while offset + SMALL_CHUNK < len(data):
            status, told = self.chunk_on(token, upload, offset, data)
            self.assertEqual(200, status, told)
            offset = told["offset"]
        return offset

    def unfinished(self):
        self.taken_in()
        folder = os.path.join(os.path.dirname(self.gather_path), drop.INCOMING, str(self.gathering))
        return sorted(name for name in os.listdir(folder) if name.endswith((drop.PART, drop.META))) \
            if os.path.isdir(folder) else []

    def test_a_guest_sends_three_photos_and_a_clip_one_cut_off_and_resumed(self):
        token = self.link()
        status, told = self.ask("GET", token, "data")
        self.assertEqual((200, True, SMALL_CHUNK), (status, told["passcode"], told["chunk"]), told)
        self.assertEqual({"success", "passcode", "closes_at", "late", "chunk", "most_bytes", "at_once"}, set(told),
                         "nothing of the gathering, its folder or its library")
        self.assertIs(False, told["late"], "before its date")
        self.assertEqual(drop.OPEN_A_GUEST, told["at_once"], "the page sends no more at once than a guest may open")
        guest = self.guest(token, "Marta Quillfeather")
        first, second, third, clip = jpeg(1), jpeg(2, 400), jpeg(3), mp4()
        self.assertGreater(len(second), 3 * SMALL_CHUNK, "the cut-off photo is many chunks")
        self.assertTrue(self.send(token, guest, "IMG_0101.JPG", first)["done"])
        upload = self.begin(token, guest, "IMG_0102.jpg", second)
        self.assertEqual(200, self.chunk(token, upload, 0, second[:SMALL_CHUNK])[0])
        self.assertEqual(200, self.chunk(token, upload, SMALL_CHUNK, second[SMALL_CHUNK:2 * SMALL_CHUNK])[0])
        self.assertEqual([], self.candidates()[1:], "nothing of a file is taken in before it is whole")
        # The phone lost its signal after sending the third part; the page asks where it stands and resends from there.
        status, told = self.chunk(token, upload, SMALL_CHUNK, second[SMALL_CHUNK:2 * SMALL_CHUNK])
        self.assertEqual((409, 2 * SMALL_CHUNK), (status, told["offset"]), "a part sent again is never written twice")
        status, told = self.ask("GET", token, "chunk?upload=" + upload)
        self.assertEqual((200, 2 * SMALL_CHUNK, len(second), False), (status, told["offset"], told["size"], told["done"]))
        offset = told["offset"]
        while offset < len(second):
            status, told = self.chunk(token, upload, offset, second[offset:offset + SMALL_CHUNK])
            self.assertEqual(200, status, told)
            offset = told["offset"]
        self.assertEqual((True, True), (told["done"], told["taking_in"]), "received whole, taken in off the request")
        self.assertEqual(2, len(self.candidates()))
        status, again = self.chunk(token, upload, len(second), b"")
        self.assertEqual((200, True), (status, again["done"]), "a finish asked again is told it is done")
        self.assertEqual(2, len(self.candidates()), "and taken once")
        self.send(token, guest, "IMG_0103.jpeg", third)
        self.send(token, guest, "clip", clip)
        self.assertEqual([("photo", "IMG_0101.JPG", len(first)), ("photo", "IMG_0102.jpg", len(second)),
                          ("photo", "IMG_0103.jpeg", len(third)), ("video", "clip.mp4", len(clip))],
                         [row[2:] for row in self.candidates()], "a clip sent with no ending is named for what its bytes are")
        self.assertEqual({"Marta Quillfeather"}, {row[1] for row in self.candidates()})
        self.assertEqual([], self.unfinished(), "no part is left behind")
        held = os.listdir(gather_import.holding_folder(self.gather_path))
        self.assertEqual(4, len([name for name in held if len(name) == 64]))
        logged = share_routes.as_logged("/s/%s/drop/chunk?upload=%s&offset=0" % (token, upload))
        self.assertNotIn(token, logged)
        self.assertNotIn(upload, logged)

    def test_two_guests_send_at_once_each_credited_with_their_own(self):
        token = self.link()
        other = self.app(public=True).test_client()
        self.unlock(token, headers=OTHER_PHONE, client=other)
        marta = self.guest(token, "Marta Quillfeather")
        jonah = self.guest(token, "Jonah Brindlewood", OTHER_PHONE, other)
        shared, hers, his = jpeg(7, 300), jpeg(8), jpeg(9)
        hers_up = self.begin(token, marta, "IMG_2001.jpg", shared)
        his_up = self.begin(token, jonah, "PXL_3001.jpg", shared, OTHER_PHONE, other)
        offset = 0
        while offset < len(shared):
            piece = shared[offset:offset + SMALL_CHUNK]
            self.assertEqual(200, self.chunk(token, hers_up, offset, piece)[0])
            self.assertEqual(200, self.chunk(token, his_up, offset, piece, OTHER_PHONE, other)[0])
            offset += len(piece)
        self.send(token, marta, "IMG_2002.jpg", hers)
        self.send(token, jonah, "PXL_3002.jpg", his, OTHER_PHONE, other)
        status, stolen = self.ask("POST", token, "upload", json={"guest": jonah[:-1] + ("A" if jonah[-1] != "A" else "B"),
                                                                 "name": "x.jpg", "size": 10})
        self.assertEqual((400, drop.WHO_FIRST), (status, stolen["error"]), "a guest word not given here begins nothing")
        rows = self.candidates()
        self.assertEqual(2, len({row[0] for row in rows}))
        self.assertEqual({"Marta Quillfeather": ["IMG_2001.jpg", "IMG_2002.jpg"],
                          "Jonah Brindlewood": ["PXL_3001.jpg", "PXL_3002.jpg"]},
                         {name: [row[3] for row in rows if row[1] == name] for name in {row[1] for row in rows}},
                         "each guest's same photo is a candidate of their own, for the duplicate check to stack")

    def test_a_guest_cannot_make_another_contributors_word_from_the_link(self):
        """Every guest holds the token: a guest word made from it (the reviewer's attack) begins nothing, for another
        guest, a contributor of another gathering or of another source, or none; a word made under the home's own key
        begins nothing either for a contributor who is not this gathering's drop guest."""
        token = self.link()
        marta = self.guest(token, "Marta Quillfeather")
        elsewhere = gather.write(self.gather_path, lambda conn: gather.add_gathering(
            conn, "library.db", "Events/Harbour fair", "2026-08-01T15:00:00Z", "2026-08-01T23:00:00Z",
            "America/Chicago", ("drop",), self.admin, "2026-07-01T09:00:00Z"))
        other_gathering, by_google = gather.write(self.gather_path, lambda conn: (
            gather.add_contributor(conn, elsewhere, "Ida Marchbank", "drop", "2026-07-01T09:00:00Z"),
            gather.add_contributor(conn, self.gathering, "Jonah Brindlewood", "google", "2026-07-01T09:00:00Z")))

        def from_token(contributor_id):
            digest = hmac.new(token.encode("ascii"), b"drop guest %d" % contributor_id, hashlib.sha256).digest()
            return "%d.%s" % (contributor_id, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii"))
        photo = jpeg(11)
        for contributor_id in (int(marta.split(".")[0]), other_gathering, by_google, 999999):
            status, told = self.ask("POST", token, "upload", json={"guest": from_token(contributor_id), "name": "x.jpg",
                                                                   "size": len(photo)})
            self.assertEqual((400, drop.WHO_FIRST), (status, told["error"]), contributor_id)
        # The word's own message, under each key a guest holds: the token, its hash, their own word's MAC.
        nell = int(self.guest(token, "Nell Ashgrove").split(".")[0])
        said = b"drop guest %d %d %s" % (self.gathering, nell, link_tokens.hash_of(token).encode("ascii"))
        for key in (token.encode("ascii"), link_tokens.hash_of(token).encode("ascii"), marta.split(".")[1].encode("ascii"),
                    base64.urlsafe_b64decode(marta.split(".")[1] + "=")):
            digest = hmac.new(key, said, hashlib.sha256).digest()
            word = "%d.%s" % (nell, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii"))
            status, told = self.ask("POST", token, "upload", json={"guest": word, "name": "x.jpg", "size": len(photo)})
            self.assertEqual((400, drop.WHO_FIRST), (status, told["error"]), key)
        secret = share_links.home_secret(self.home.data)
        for contributor_id in (other_gathering, by_google, 999999):
            word = "%d.%s" % (contributor_id, drop._mac(secret, token, self.gathering, contributor_id))
            status, told = self.ask("POST", token, "upload", json={"guest": word, "name": "x.jpg", "size": len(photo)})
            self.assertEqual((400, drop.WHO_FIRST), (status, told["error"]), contributor_id)
        self.assertEqual([], self.unfinished(), "nothing begun")
        self.send(token, marta, "IMG_8001.jpg", photo)
        self.assertEqual([("Marta Quillfeather", "IMG_8001.jpg")], [row[1::2] for row in self.candidates()])
        again = self.link()
        status, told = self.ask("POST", again, "upload", json={"guest": marta, "name": "x.jpg", "size": len(photo)})
        self.assertEqual((400, drop.WHO_FIRST), (status, told["error"]), "a word dies with its link's token")

    def test_a_link_closed_mid_upload_refuses_the_next_chunk_and_keeps_nothing(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        photo = jpeg(4, 300)
        upload = self.begin(token, guest, "IMG_4001.jpg", photo)
        self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
        self.assertEqual(2, len(self.unfinished()))
        status, closed = self.admin_post("/api/drop/close", {"gathering": self.gathering})
        self.assertEqual((200, 1, 1), (status, closed["changed"], closed["removed"]), closed)
        self.assertEqual([], self.unfinished(), "closing removes what was under way")
        status, told = self.chunk(token, upload, SMALL_CHUNK, photo[SMALL_CHUNK:2 * SMALL_CHUNK])
        self.assertEqual(410, status, told)
        for rest, method in (("data", "GET"), ("guest", "POST"), ("upload", "POST")):
            self.assertEqual(410, self.ask(method, token, rest, json={"name": "Jonah Brindlewood"})[0], rest)
        self.assertEqual([], self.candidates())
        self.assertEqual([], self.unfinished())
        status, listed = self.local.get("/api/drop", base_url=LOCAL).status_code, \
            self.local.get("/api/drop", base_url=LOCAL).get_json()
        self.assertEqual((200, False, 1), (status, listed["links"][0]["live"], listed["links"][0]["guests"]))
        self.assertEqual(self.admin, listed["links"][0]["made_by"], "the account that made the gathering")
        self.assertEqual(200, self.admin_post("/api/drop/reopen", {"gathering": self.gathering})[0])
        self.assertEqual(200, self.ask("GET", token, "data")[0], "reopened under the same address")
        self.unlock(token)
        self.assertEqual(404, self.chunk(token, upload, SMALL_CHUNK, photo[SMALL_CHUNK:2 * SMALL_CHUNK])[0],
                         "the upload cut off by the close begins again")
        later = self.link()
        self.assertEqual(404, self.ask("GET", token, "data")[0], "a link made again: the old address opens nothing")
        self.assertEqual(200, self.ask("GET", later, "data")[0])

    def finish(self):
        """The owner's Finish this gathering, as the workbench asks it, once the guest's files are settled (a Finish while
        one is settled is refused: tests/test_an_event_gathered_from_every_source)."""
        self.assertTrue(fetch_job.FETCHER.wait(30))
        status, finished = self.admin_post("/library/api/gather/finish", {"id": self.gathering})
        self.assertEqual(200, status, finished)
        return finished

    def test_a_gathering_finished_mid_upload_ends_its_link_and_takes_nothing_more(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        self.send(token, guest, "IMG_4101.jpg", jpeg(1, 200))
        photo = jpeg(4, 300)
        upload = self.begin(token, guest, "IMG_4102.jpg", photo)
        self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
        self.assertEqual(2, len(self.unfinished()))
        finished = self.finish()
        self.assertEqual((1, 1), (finished["link_closed"], finished["uploads"]), finished)
        self.assertEqual([], self.unfinished(), "finishing removes what was under way")
        status, told = self.chunk(token, upload, SMALL_CHUNK, photo[SMALL_CHUNK:2 * SMALL_CHUNK])
        self.assertEqual(410, status, told)
        for rest, method in (("data", "GET"), ("guest", "POST"), ("upload", "POST")):
            self.assertEqual(410, self.ask(method, token, rest, json={"name": "Jonah Brindlewood"})[0], rest)
        self.assertEqual(["IMG_4101.jpg"], [row[3] for row in self.candidates()], "nothing taken in after the finish")
        self.assertEqual([], self.unfinished())
        listed = self.local.get("/api/drop", base_url=LOCAL).get_json()
        self.assertIs(False, listed["links"][0]["live"])

    def test_a_gathering_cancelled_mid_upload_refuses_the_next_chunk_and_keeps_none_of_it(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        self.send(token, guest, "IMG_4101.jpg", jpeg(1, 200))
        photo = jpeg(4, 300)
        upload = self.begin(token, guest, "IMG_4102.jpg", photo)
        self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
        self.assertTrue(fetch_job.FETCHER.wait(30))
        status, cancelled = self.admin_post("/library/api/gather/cancel", {"id": self.gathering})
        self.assertEqual(200, status, cancelled)
        self.assertEqual((1, 1, 1), (cancelled["files"], cancelled["link_closed"], cancelled["uploads"]), cancelled)
        status, told = self.chunk(token, upload, SMALL_CHUNK, photo[SMALL_CHUNK:2 * SMALL_CHUNK])
        self.assertEqual(410, status, told)
        self.assertEqual([], self.unfinished())
        self.assertEqual([], holding.held_names(gather_import.holding_folder(self.gather_path)))

    def test_a_finish_racing_a_last_chunk_refuses_it_or_keeps_it_and_the_next_press_finishes(self):
        """The owner presses Finish as a guest's last chunk lands. Before its whole mark: the gathering finishes and the
        guest is told the link ended, none of it kept. After it, while the fetch job takes it in: Finish is refused with
        the count, the link closed in that write and the take-in asked; the file reaches the review, and the next press
        finishes."""
        real_first_look, real_take_in = drop._first_look, drop.gather_import.take_in
        for when in ("before_the_mark", "after_the_mark"):
            with self.subTest(when=when):
                self.gathering = gather.write(self.gather_path, lambda conn: gather.add_gathering(
                    conn, "library.db", "Events/Pier race " + when, "2026-07-04T15:00:00Z", "2026-07-04T23:00:00Z",
                    "America/Chicago", ("drop",), self.admin, "2026-07-01T09:00:00Z"))
                token = self.link()
                guest = self.guest(token, "Marta Quillfeather")
                photo = jpeg(4, 300)
                upload = self.begin(token, guest, "IMG_4104.jpg", photo)
                offset = self.send_all_but_the_last(token, upload, photo)
                pressed, settled = [], []

                def press():
                    try:
                        pressed.append(gatherings.end(self.library, self.home.data, self.gathering, gatherings.FINISH,
                                                      lambda _id: False, lambda *asked: settled.append(asked)))
                    except gatherings.Told as told:
                        pressed.append(told)

                def first_look(*args, **kwargs):   # after the chunk's last _open_until, before its whole mark
                    press()
                    return real_first_look(*args, **kwargs)

                def take_in(*args, **kwargs):   # marked whole: the fetch job copies it into holding
                    press()
                    return real_take_in(*args, **kwargs)
                patched = (mock.patch.object(drop, "_first_look", first_look) if when == "before_the_mark"
                           else mock.patch.object(drop.gather_import, "take_in", take_in))
                with patched:
                    status, told = self.chunk(token, upload, offset, photo[offset:])
                    self.taken_in()
                self.assertEqual(1, len(pressed))
                listed = [row for row in self.local.get("/api/drop", base_url=LOCAL).get_json()["links"]
                          if row["gathering"] == self.gathering][0]
                self.assertIs(False, listed["live"], "the link closed by the press")
                if when == "before_the_mark":
                    self.assertEqual((410, link_tokens.ENDED), (status, told.get("error")), "never told Sent.")
                    self.assertEqual(1, pressed[0].details["link_closed"], "finished")
                    self.assertEqual([], self.candidates())
                    self.assertEqual([], settled)
                else:
                    self.assertEqual((200, True), (status, told.get("taking_in")), "told Sent.")
                    self.assertEqual((gatherings.TAKING_IN[1], 1, 1), (str(pressed[0]), pressed[0].extra["taking_in"],
                                                                       pressed[0].extra["link_closed"]))
                    self.assertEqual([(self.home.data, self.gathering)], settled, "the take-in asked")
                    self.assertEqual(["IMG_4104.jpg"], [row[3] for row in self.candidates()], "in the review")
                    self.assertTrue(self.local.get("/library/api/gather/one?id=%d" % self.gathering, base_url=LOCAL,
                                                   headers=SIGNED).get_json()["gathering"]["open"],
                                    "the first press ends nothing")
                    self.assertEqual(0, self.finish()["link_closed"], "the next press finishes")
                self.assertEqual([], self.unfinished())

    def test_a_finished_gatherings_link_is_neither_made_nor_reopened(self):
        token = self.link(unlocked=False)
        self.finish()
        for path, body in (("/api/drop/make", {"gathering": self.gathering, "closes_at": soon()}),
                           ("/api/drop/reopen", {"gathering": self.gathering}),
                           ("/api/drop/reopen", {"gathering": self.gathering, "closes_at": soon()})):
            status, told = self.admin_post(path, body)
            self.assertEqual((400, drop.FINISHED), (status, told.get("error")), path)
        self.assertEqual(410, self.ask("GET", token, "data")[0])

    # ---- past the link's date: still open, each file marked late, until the owner closes it (DECISIONS 2026-12-18) ----

    def test_a_file_begun_before_the_links_date_and_finished_after_it_is_taken_marked_late(self):
        """The guest's phone was sending as the date passed: the file is taken, its candidate marked late by the instant
        its last chunk was taken, and the late mark reaches the review queue and the grid's card; the page and the
        owner's list say the link is still open, past its date. One sent again after the date keeps what it had."""
        closes = soon()
        token = self.link(closes_at=closes)
        guest = self.guest(token, "Marta Quillfeather")
        first = jpeg(1)
        self.send(token, guest, "IMG_5001.jpg", first)
        photo = jpeg(5, 300)
        upload = self.begin(token, guest, "IMG_5002.jpg", photo)
        self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
        with self.clock(closes, 3600):
            status, told = self.ask("GET", token, "data")
            self.assertEqual((200, True), (status, told["late"]), "past its date the link still opens, and says so")
            link = self.local.get("/api/drop", base_url=LOCAL).get_json()["links"][0]
            self.assertEqual((True, True), (link["live"], link["late"]), link)
            offset = SMALL_CHUNK
            while offset < len(photo):
                status, told = self.chunk(token, upload, offset, photo[offset:offset + SMALL_CHUNK])
                self.assertEqual(200, status, told)
                offset = told["offset"]
            self.assertEqual((True, True), (told["done"], told["taking_in"]))
            self.send(token, guest, "IMG_5001 again.jpg", first)
        self.assertEqual([("IMG_5001.jpg", 0), ("IMG_5002.jpg", 1)], self.lateness())
        self.assertTrue(fetch_job.FETCHER.wait(30))
        queue = self.local.get("/library/api/gather/candidates?id=%d" % self.gathering, base_url=LOCAL,
                               headers=SIGNED).get_json()["candidates"]
        self.assertEqual({"IMG_5001.jpg": False, "IMG_5002.jpg": True}, {c["original_name"]: c["late"] for c in queue})
        cards = self.local.get("/library/api/library/cards?kind=gathering&value=%d&ids=%s" % (
            self.gathering, ",".join(str(-c["id"]) for c in queue)), base_url=LOCAL).get_json()["cards"]
        self.assertEqual({"IMG_5001.jpg": False, "IMG_5002.jpg": True}, {card["name"]: card["late"] for card in cards})

    def test_a_file_begun_after_the_links_date_is_taken_marked_late_until_the_owner_closes_the_link(self):
        """A guest who comes after the date gives their name and sends: taken, late. The owner's Close is the stop: the
        file under way is refused and none of it kept, and the link opens nothing more."""
        closes = soon()
        token = self.link(closes_at=closes)
        with self.clock(closes, 24 * 3600):
            guest = self.guest(token, "Jonah Brindlewood")
            self.send(token, guest, "PXL_5101.jpg", jpeg(2))
            self.taken_in()   # before the Close below, which stops a file not yet taken in too (DECISIONS 2026-12-18)
            photo = jpeg(6, 300)
            upload = self.begin(token, guest, "PXL_5102.jpg", photo)
            self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
            status, closed = self.admin_post("/api/drop/close", {"gathering": self.gathering})
            self.assertEqual((200, 1, 1), (status, closed["changed"], closed["removed"]), closed)
            status, told = self.chunk(token, upload, SMALL_CHUNK, photo[SMALL_CHUNK:2 * SMALL_CHUNK])
            self.assertEqual(410, status, told)
            for rest, method in (("data", "GET"), ("guest", "POST"), ("upload", "POST")):
                self.assertEqual(410, self.ask(method, token, rest, json={"name": "Nell Ashgrove"})[0], rest)
            link = self.local.get("/api/drop", base_url=LOCAL).get_json()["links"][0]
            self.assertEqual((False, False), (link["live"], link["late"]), link)
        self.assertEqual([("PXL_5101.jpg", 1)], self.lateness())
        self.assertEqual([], self.unfinished())

    def test_past_its_date_a_gathering_finished_or_cancelled_refuses_the_file_under_way(self):
        for how in ("finish", "cancel"):
            with self.subTest(how=how):
                self.gathering = gather.write(self.gather_path, lambda conn: gather.add_gathering(
                    conn, "library.db", "Events/Orchard walk " + how, "2026-07-04T15:00:00Z", "2026-07-04T23:00:00Z",
                    "America/Chicago", ("drop",), self.admin, "2026-07-01T09:00:00Z"))
                closes = soon()
                token = self.link(closes_at=closes)
                guest = self.guest(token, "Ida Marchbank")
                photo = jpeg(4, 300)
                with self.clock(closes, 3600):
                    upload = self.begin(token, guest, "IMG_5301.jpg", photo)
                    self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
                    self.assertTrue(fetch_job.FETCHER.wait(30))
                    status, ended = self.admin_post("/library/api/gather/" + how, {"id": self.gathering})
                    self.assertEqual((200, 1, 1), (status, ended["link_closed"], ended["uploads"]), ended)
                    status, told = self.chunk(token, upload, SMALL_CHUNK, photo[SMALL_CHUNK:2 * SMALL_CHUNK])
                    self.assertEqual(410, status, told)
                self.assertEqual([], self.lateness())
                self.assertEqual([], self.unfinished())

    def test_a_last_chunk_at_the_links_closing_instant_is_late_and_one_a_second_before_it_is_not(self):
        closes = soon()
        token = self.link(closes_at=closes)
        guest = self.guest(token, "Ines Calloway")
        for colour, (name, seconds) in enumerate((("IMG_5401.jpg", -1), ("IMG_5402.jpg", 0))):
            photo = jpeg(colour + 20, 300)
            upload = self.begin(token, guest, name, photo)
            offset = self.send_all_but_the_last(token, upload, photo)
            with self.clock(closes, seconds):
                status, told = self.chunk(token, upload, offset, photo[offset:])
            self.assertEqual((200, True), (status, told.get("done")), told)
        self.assertEqual([("IMG_5401.jpg", 0), ("IMG_5402.jpg", 1)], self.lateness())

    def test_a_close_or_a_new_link_landing_while_a_chunk_is_written_refuses_the_file_or_keeps_one_told_sent(self):
        """Past the link's date the owner's Close is the one stop (DECISIONS 2026-12-18): one pressed while a guest's
        chunk is being written, or while its last chunk is looked at before its whole mark, refuses the file and keeps
        none of it; one pressed once it is marked whole, its guest told "Sent." and the fetch job copying it into
        holding, keeps it (DECISIONS 2026-12-31), never "Sent." and then removed. Making the link again refuses the old
        link's file in all three: its address opens nothing more, and nothing of it is taken."""
        real_take_in, real_append, real_first_look = drop.gather_import.take_in, drop._append, drop._first_look
        for how, during in (("close", "take_in"), ("make", "take_in"), ("close", "append"), ("make", "append"),
                            ("close", "first_look"), ("make", "first_look")):
            with self.subTest(how=how, during=during):
                self.gathering = gather.write(self.gather_path, lambda conn: gather.add_gathering(
                    conn, "library.db", "Events/Harbour day %s %s" % (how, during), "2026-07-04T15:00:00Z",
                    "2026-07-04T23:00:00Z", "America/Chicago", ("drop",), self.admin, "2026-07-01T09:00:00Z"))
                closes = soon()
                token = self.link(closes_at=closes)
                guest = self.guest(token, "Wren Halloway")
                photo = jpeg(7, 300)
                folder = gather_import.holding_folder(self.gather_path)
                held = (holding.held_names(folder), os.listdir(os.path.join(folder, holding.PARTS))
                        if os.path.isdir(os.path.join(folder, holding.PARTS)) else [])
                landed = []

                def owner_acts():
                    if how == "close":
                        landed.append(drop.close(self.home.data, self.gathering)["changed"])
                    else:
                        landed.append(bool(drop.make(self.home.data, self.gathering, soon(2))["token"]))

                def take_in(*args, **kwargs):   # the part streamed into holding: the owner acts before its write
                    owner_acts()
                    return real_take_in(*args, **kwargs)

                def append(*args, **kwargs):   # a chunk being written: the owner acts before it lands
                    owner_acts()
                    return real_append(*args, **kwargs)

                def first_look(*args, **kwargs):   # the last chunk written, looked at before its whole mark
                    owner_acts()
                    return real_first_look(*args, **kwargs)
                kept = how == "close" and during == "take_in"   # its guest told "Sent." before the Close
                with self.clock(closes, 3600):
                    upload = self.begin(token, guest, "IMG_5401.jpg", photo)
                    offset = self.send_all_but_the_last(token, upload, photo) if during != "append" else 0
                    patched = {"take_in": mock.patch.object(drop.gather_import, "take_in", take_in),
                               "append": mock.patch.object(drop, "_append", append),
                               "first_look": mock.patch.object(drop, "_first_look", first_look)}[during]
                    with patched:
                        status, told = self.chunk(token, upload, offset, photo[offset:offset + SMALL_CHUNK])
                        self.taken_in()
                    self.assertEqual([True], [bool(changed) for changed in landed])
                    self.assertEqual((200, True) if during == "take_in" else (410, link_tokens.ENDED),
                                     (status, told.get("taking_in") if during == "take_in" else told.get("error")), told)
                    self.assertEqual([("IMG_5401.jpg", 1)] if kept else [], self.lateness(),
                                     "a file taken in after the owner's %s" % how)
                    self.assertEqual([], self.unfinished(), "the refused file's part left behind")
                    self.assertEqual((len(held[0]) + kept, held[1]),
                                     (len(holding.held_names(folder)), os.listdir(os.path.join(folder, holding.PARTS))),
                                     "nothing held of a refused one, nor left for the sweep")
                    link = [row for row in self.local.get("/api/drop", base_url=LOCAL).get_json()["links"]
                            if row["gathering"] == self.gathering][0]
                    self.assertEqual((how == "make", int(kept)), (link["live"], link["files"]), link)

    def test_a_close_keeps_a_file_told_sent_and_it_reaches_the_review(self):
        """A relative's last photo is whole (told "Sent.") and another is under way as the owner presses Close, the
        fetch job not yet come to the first: the one under way is removed, the whole one kept, the Close's answer says
        so and asks the take-in, and the photo reaches the review."""
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        with mock.patch.object(fetch_job.FETCHER, "settle", lambda *asked: None):   # the take-in not yet come
            self.assertTrue(self.send(token, guest, "IMG_4201.jpg", jpeg(8, 200))["taking_in"])
            photo = jpeg(9, 300)
            upload = self.begin(token, guest, "IMG_4202.jpg", photo)
            self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
        self.assertEqual([self.gathering], drop.waiting(self.home.data))
        status, closed = self.admin_post("/api/drop/close", {"gathering": self.gathering})
        self.assertEqual((200, 1, 1, 1), (status, closed["changed"], closed["removed"], closed["taking_in"]), closed)
        self.assertEqual(410, self.chunk(token, upload, SMALL_CHUNK, photo[SMALL_CHUNK:2 * SMALL_CHUNK])[0])
        self.assertEqual(["IMG_4201.jpg"], [row[3] for row in self.candidates()], "taken in after the Close")
        queue = self.local.get("/library/api/gather/candidates?id=%d" % self.gathering, base_url=LOCAL,
                               headers=SIGNED).get_json()["candidates"]
        self.assertEqual([("IMG_4201.jpg", "pending")], [(c["original_name"], c["status"]) for c in queue], "in the review")
        self.assertEqual([], self.unfinished())
        self.assertEqual([], drop.waiting(self.home.data))

    def test_a_finish_while_a_guest_sends_every_few_seconds_ends_on_the_second_press(self):
        """A guest still sending as the owner presses Finish: a photo of theirs whole and not yet taken in, the next one
        under way. The first press closes the link in its write, says how many are being taken in and asks the take-in;
        the guest's next chunk and next file are refused, so nothing more arrives to hold Finish off; the photo reaches
        the review and the second press finishes."""
        token = self.link()
        guest = self.guest(token, "Jonah Brindlewood")
        with mock.patch.object(fetch_job.FETCHER, "settle", lambda *asked: None):   # the take-in not yet come
            self.send(token, guest, "PXL_4301.jpg", jpeg(10, 200))
            photo = jpeg(11, 300)
            upload = self.begin(token, guest, "PXL_4302.jpg", photo)
            self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
        status, refused = self.admin_post("/library/api/gather/finish", {"id": self.gathering})
        self.assertEqual((409, gatherings.TAKING_IN[1], 1, 1, 1),
                         (status, refused["error"], refused["taking_in"], refused["link_closed"], refused["uploads"]),
                         refused)
        self.assertEqual(410, self.chunk(token, upload, SMALL_CHUNK, photo[SMALL_CHUNK:2 * SMALL_CHUNK])[0])
        self.assertEqual(410, self.ask("POST", token, "upload", json={"guest": guest, "name": "PXL_4303.jpg",
                                                                       "size": 10})[0])
        self.assertEqual(["PXL_4301.jpg"], [row[3] for row in self.candidates()], "in the review before it finishes")
        finished = self.finish()
        self.assertEqual((0, 0, 1), (finished["link_closed"], finished["uploads"], finished["files"]), finished)
        self.assertEqual([], self.unfinished())

    def test_past_its_date_a_link_still_asks_its_passcode_and_locks_out_a_guesser(self):
        closes = soon()
        token = self.link(unlocked=False, closes_at=closes)
        guesser = self.app(public=True).test_client()
        with self.clock(closes, 3600):
            status, told = self.ask("POST", token, "guest", json={"name": "Marta Quillfeather"})
            self.assertEqual((401, share_links.NEEDS_PASSCODE), (status, told["error"]))
            for _ in range(share_links.PASSCODE_LIMIT.failures):
                status, told = self.ask("POST", token, "passcode", GUESSER, guesser,
                                        json={"passcode": self.passcodes[token][:-1]})
                self.assertEqual((401, share_links.WRONG_PASSCODE), (status, told["error"]))
            status, told = self.ask("POST", token, "passcode", GUESSER, guesser, json={"passcode": self.passcodes[token]})
            self.assertEqual((429, share_links.TOO_MANY), (status, told["error"]), "locked, even the right one")
            self.unlock(token)
            self.send(token, self.guest(token, "Marta Quillfeather"), "IMG_5501.jpg", jpeg(9))
        self.assertEqual([("IMG_5501.jpg", 1)], self.lateness())

    def test_a_file_named_jpg_that_is_no_photo_is_refused_and_a_png_named_jpg_is_taken_as_a_png(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        for name, data, refused in (("beach.jpg", b"MZ\x90\x00 this is a program " * 50, True),
                                    ("IMG_5001.HEIC", heic(), True), ("IMG_5002.jpg", jpeg(5)[:200], False)):
            upload = self.begin(token, guest, name, data)
            status, told = self.chunk(token, upload, 0, data)
            self.assertEqual((400, drop.NOT_TAKEN) if refused else (200, None), (status, told.get("error")), name)
            self.assertEqual([], self.unfinished(), "a refused file is removed, by the request or the fetch job")
        self.assertEqual([], self.candidates())
        self.send(token, guest, "sunset.jpg", png())
        self.assertEqual([("photo", "sunset.png")], [row[2:4] for row in self.candidates()],
                         "its kind and name are its bytes', never its name's or its Content-Type's")

    def test_a_file_is_taken_by_a_header_that_decodes_and_refused_by_one_that_does_not(self):
        """The reviewer's files: each is refused and removed, by the last chunk's first look (NOT_TAKEN) or, once
        received, by the fetch job's decode; a photo, a PNG, a TIFF sent as .tif, a MOV and an MP4 whole are taken."""
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        whole, signature, tiff_head = jpeg(12), b"\x89PNG\r\n\x1a\n", b"II*\x00\x08\x00\x00\x00"
        ftyp = box(b"ftyp", b"isom\x00\x00\x00\x00isom")
        frame = whole.index(b"\xff\xc0")
        over_the_cap = whole[:frame + 5] + struct.pack(">HH", 14143, 14143) + whole[frame + 9:]   # 200,024,449 pixels
        lossless_cap = signature + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 7072, 7072, 8, 2, 0, 0, 0))
        refused = {
            "png signature only.png": signature,
            "png of 60000 by 60000.png": signature + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 60000, 60000, 8, 2, 0, 0, 0))
            + png_chunk(b"IDAT", zlib.compress(bytes(100000))) + png_chunk(b"IEND", b""),
            "png of more than its pixel cap.png": lossless_cap + png_chunk(b"IDAT", zlib.compress(bytes(1000)))
            + png_chunk(b"IEND", b""),
            "png with no end.png": png()[:-12],
            "png whose header's crc is wrong.png": png()[:29] + bytes([png()[29] ^ 1]) + png()[30:],
            "jpeg of more than the pixel cap.jpg": over_the_cap,
            "soi only.jpg": b"\xff\xd8\xff\xe0" + bytes(20),
            "jpeg cut after its scan began.jpg": whole[:len(whole) // 2],
            "tiff with no ifd.tif": tiff_head + bytes(100),
            "raw over a tiff.cr2": tiff_head + bytes(100),
            "tiff of 60000 by 60000.tif": tiff(60000, 60000),
            "tiff of more than its pixel cap.tif": tiff(7072, 7072),
            "scan of 250 MP.tiff": tiff(25000, 10000),
            "tiff with no width.tif": tiff(None, 20),
            "tiff with no length.tif": tiff(30, None),
            "clip of size 0 boxes.mp4": ftyp + bytes(4) + b"moov",
            "clip of a box past the end.mp4": ftyp + b"\x00\x00\x00\x01moov" + struct.pack(">Q", 2 ** 62) + bytes(64),
            "clip of 4-byte boxes.mp4": ftyp + b"\x00\x00\x00\x04moov" * 50,
            "clip whose movie runs past its end.mp4": ftyp + struct.pack(">I", 10 ** 6) + b"moov" + bytes(64),
            "clip whose movie is garbage.mp4": ftyp + box(b"moov", b"\xff" * 300),
            "clip with no track.mp4": ftyp + box(b"moov", box(b"udta")) + box(b"free") * 2000,
            "heic.heic": heic(),
            "heic with a movie.heic": box(b"ftyp", b"heic\x00\x00\x00\x00mif1heic") + box(b"moov", box(b"trak"))
            + box(b"mdat", bytes(100)),
            "heif sequence.mp4": mp4(b"msf1\x00\x00\x00\x00msf1hevc"),
            "program.jpg": b"MZ" + bytes(200),
            "zip.mp4": b"PK\x03\x04" + bytes(200),
            "one byte.jpg": b"\xff",
        }
        first_look = {"raw over a tiff.cr2", "heic.heic", "heic with a movie.heic", "heif sequence.mp4", "program.jpg",
                      "zip.mp4", "one byte.jpg"}
        for name, data in refused.items():
            upload = self.begin(token, guest, name, data)
            status, told = self.chunk_on(token, upload, 0, data)
            offset = told.get("offset", 0) if status == 200 else None
            while status == 200 and offset < len(data):
                status, told = self.chunk_on(token, upload, offset, data)
                offset = told.get("offset")
            self.assertEqual((400, drop.NOT_TAKEN) if name in first_look else (200, None), (status, told.get("error")),
                             name)
        self.assertEqual([], self.unfinished(), "a refused file is removed")
        self.assertEqual([], self.candidates())
        out = io.BytesIO()
        Image.new("RGB", (30, 20), (40, 50, 60)).save(out, format="TIFF")
        for name, data in (("IMG_9001.jpg", whole), ("IMG_9002.png", png()), ("scan.tif", out.getvalue()),
                           ("scan of 49 MP.tiff", tiff(7000, 7000)),
                           ("MVI_9003.mp4", mp4()), ("IMG_9004.mov", mp4(b"qt  \x00\x00\x00\x00qt  "))):
            self.assertTrue(self.send(token, guest, name, data)["done"], name)
        self.assertEqual([("IMG_9001.jpg", "photo"), ("IMG_9002.png", "photo"), ("IMG_9004.mov", "video"),
                          ("MVI_9003.mp4", "video"), ("scan of 49 MP.tiff", "photo"), ("scan.tif", "photo")],
                         sorted((row[3], row[2]) for row in self.candidates()),
                         "files waiting whole at once are taken in in no set order")

    def test_a_file_of_a_million_tiny_boxes_is_told_in_a_few_reads(self):
        """A stranger's file is never walked box by box or segment by segment: its check reads it a bounded number
        of times, whatever it holds (the reviewer's boxes.py took minutes and gigabytes)."""
        ftyp, track = box(b"ftyp", b"isom\x00\x00\x00\x00isom"), box(b"trak", box(b"tkhd", bytes(84)))
        tiny = 1024 * 1024 // 8
        files = {
            "boxes after its movie.mp4": (ftyp + box(b"moov", track) + box(b"free") * tiny, "video"),
            "boxes before its movie.mp4": (ftyp + box(b"free") * tiny + box(b"moov", track), None),
            "boxes inside its movie.mp4": (ftyp + box(b"moov", box(b"free") * tiny + track), None),
            "segments before its scan.jpg": (b"\xff\xd8" + b"\xff\xfe\x00\x02" * (tiny * 2) + jpeg(13)[2:], None),
        }
        folder = os.path.join(self.home.data, "checked")
        os.makedirs(folder)
        for name, (data, kind) in files.items():
            path = os.path.join(folder, name)
            with open(path, "wb") as out:
                out.write(data)
            CountedReads.reads = 0
            with mock.patch.object(drop, "open", CountedReads, create=True):
                found = drop.kind_of(path, name)
            self.assertEqual(kind, found and found[0], name)
            self.assertLess(CountedReads.reads, drop.MOST_SEGMENTS + 4 * drop.MOST_BOXES + 50, name)

    def test_the_disk_is_never_filled_by_the_uploads_open_or_a_links_total(self):
        """Every open upload claims the rest of its part and the copy taken into holding: begins past the free space
        (less ROOM) are refused, and so is a chunk once something else filled the disk (its part kept, to go on from);
        a link holds at most MOST_HELD; a file is at most 2 GB."""
        self.assertEqual((2 * GB, 10, 40 * GB, 2 * GB), (drop.MOST_FILE, drop.MOST_OPEN, drop.MOST_HELD, drop.ROOM))
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        free = [5 * GB]
        with mock.patch.object(drop.shutil, "disk_usage", lambda folder: Usage(10 * GB, 0, free[0])):
            status, told = self.ask("POST", token, "upload", json={"guest": guest, "name": "MVI_1.mp4", "size": GB})
            self.assertEqual(200, status, told)
            first = told["upload"]
            for size in (GB, int(0.6 * GB)):
                status, told = self.ask("POST", token, "upload", json={"guest": guest, "name": "MVI_2.mp4", "size": size})
                self.assertEqual((400, drop.NO_ROOM), (status, told.get("error")), "two claims and ROOM are past 5 GB")
            self.assertEqual(200, self.chunk(token, first, 0, b"\x00" * 100)[0])
            free[0] = int(3.5 * GB)
            status, told = self.chunk(token, first, 100, b"\x00" * 100)
            self.assertEqual((503, drop.NO_ROOM), (status, told.get("error")),
                             "something else filled the disk: Unavailable, the chunk to be sent again")
            free[0] = 5 * GB
            self.assertEqual((200, 200), (self.chunk(token, first, 100, b"\x00" * 100)[0],
                                          self.ask("GET", token, "chunk?upload=" + first)[0]), "its part was kept")
        status, told = self.ask("POST", token, "upload", json={"guest": guest, "name": "huge.mov", "size": 2 * GB + 1})
        self.assertEqual((400, drop.TOO_BIG), (status, told["error"]))
        self.assertEqual(200, self.admin_post("/api/drop/close", {"gathering": self.gathering})[0])
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        photo = jpeg(14)
        with mock.patch.object(drop, "MOST_HELD", 2 * len(photo) + 10):
            self.send(token, guest, "IMG_1401.jpg", photo)
            self.taken_in()
            self.begin(token, guest, "IMG_1402.jpg", photo)
            status, told = self.ask("POST", token, "upload", json={"guest": guest, "name": "IMG_1403.jpg", "size": 20})
            self.assertEqual((400, drop.HELD_FULL), (status, told.get("error")), "taken in, open and asked for")

    def test_idle_begins_hold_a_link_a_quarter_hour_and_one_guest_never_all_of_it(self):
        """The reviewer's lockout: begins with no chunk sent. One guest holds at most OPEN_A_GUEST uploads open, one
        address OPEN_AN_ADDRESS, the link MOST_OPEN, each place counted and claimed under one lock; an upload no chunk
        has reached for a quarter of an hour is freed, so another guest begins."""
        self.assertEqual((10, 3, 3, 15 * 60), (drop.MOST_OPEN, drop.OPEN_A_GUEST, drop.OPEN_AN_ADDRESS,
                                               drop.PARTIAL_SECONDS))
        token = self.link()
        phones = [{"X-Forwarded-For": "203.0.113.%d" % number, "X-TagPup": "1"} for number in range(50, 55)]
        guests = [self.guest(token, name, phone) for name, phone in zip(
            ("Ilse Brandwick", "Oskar Fennimore", "Pia Lattimer", "Rufus Hollin", "Sabine Orrell"), phones)]
        written = drop._write_whole
        under_lock = []

        def write(path, value):
            under_lock.append(drop._begin_guard.locked())
            return written(path, value)

        def begun(guest, phone, number):
            status, told = self.ask("POST", token, "upload", phone, json={"guest": guest, "name": "IMG_%d.jpg" % number,
                                                                          "size": 1})
            return status, told.get("error")
        with mock.patch.object(drop, "_write_whole", write):
            for number in range(drop.OPEN_A_GUEST):
                self.assertEqual((200, None), begun(guests[0], phones[0], number))
            self.assertEqual((429, drop.SENDING), begun(guests[0], phones[0], 3), "a fourth from one guest")
            self.assertEqual((429, drop.SENDING), begun(guests[0], phones[1], 4), "nor from another address")
            other = self.guest(token, "Tobias Wrenfield", phones[0])
            self.assertEqual((429, drop.SENDING), begun(other, phones[0], 5), "nor another guest at the same address")
            for at in (1, 2, 3):
                for number in range(drop.OPEN_A_GUEST if at < 3 else 1):
                    self.assertEqual((200, None), begun(guests[at], phones[at], 10 * at + number))
            self.assertEqual(drop.MOST_OPEN, len([name for name in self.unfinished() if name.endswith(drop.META)]))
            self.assertEqual((429, drop.BUSY), begun(guests[4], phones[4], 50), "the link's places are all held")
        self.assertEqual([True] * drop.MOST_OPEN, under_lock, "two begins at once never both take the last place")
        folder = os.path.join(os.path.dirname(self.gather_path), drop.INCOMING, str(self.gathering))
        idle = datetime.datetime.now().timestamp() - drop.PARTIAL_SECONDS - 60
        for name in os.listdir(folder):
            os.utime(os.path.join(folder, name), (idle, idle))
        self.assertEqual((200, None), begun(guests[4], phones[4], 51), "a quarter of an hour later the places are free")
        self.assertEqual(1, len(self.unfinished()), "the idle uploads were removed, their claims with them")
        self.assertEqual((200, None), begun(guests[0], phones[0], 52), "and the guest who held them may send again")

    def test_a_name_sent_keeps_no_unshown_character(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        for name in (chr(0x202E) + "gpj.exe", "IMG" + chr(13) + chr(10) + "_0001.jpg", chr(0x200B) + "IMG_0002.jpg"):
            self.send(token, guest, name, jpeg(len(name)))
        self.assertEqual(["gpj.jpg", "IMG_0001.jpg", "IMG_0002.jpg"], [row[3] for row in self.candidates()],
                         "a right-to-left override, a line break or a zero-width space is not kept")
        status, told = self.ask("POST", token, "upload", json={"guest": guest, "name": chr(0x202E) + chr(7), "size": 10})
        self.assertEqual((400, drop.NAME), (status, told["error"]), "a name of nothing shown is none")

    def test_a_part_held_open_by_another_program_is_left_for_the_sweep(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        photo = jpeg(15)
        upload = self.begin(token, guest, "IMG_1501.jpg", photo)
        self.assertEqual(200, self.chunk(token, upload, 0, photo[:SMALL_CHUNK])[0])
        removed = os.remove

        def held_open(path):
            if path.endswith(drop.PART):
                raise PermissionError(32, "The process cannot access the file", path)
            return removed(path)
        with mock.patch.object(drop.os, "remove", held_open), self.assertLogs(drop.logger, "WARNING") as logged:
            status, closed = self.admin_post("/api/drop/close", {"gathering": self.gathering})
        self.assertEqual((200, 1), (status, closed["changed"]), "a part held open does not fail the close")
        self.assertIn("left for the sweep", logged.output[0])
        self.assertNotIn(upload, " ".join(logged.output), "an upload's id is its capability: never logged")
        self.assertEqual([upload + drop.PART], self.unfinished())
        drop.sweep(self.home.data)
        self.assertEqual([upload + drop.PART], self.unfinished(), "a part touched today is kept")
        with mock.patch.object(drop, "PARTIAL_SECONDS", -1):
            drop.sweep(self.home.data)
        self.assertEqual([], self.unfinished(), "the sweep removes it once the program lets go")

    def test_a_file_received_whole_as_the_server_drains_is_taken_in_by_the_next_servers_pass(self):
        """The guest's last chunk lands as an update drains the server: they are told it was received, and nothing is
        taken in by the request. The file waits whole, past the sweep's quarter hour, and the next server's start takes
        it in."""
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        photo = jpeg(18)
        fetch_job.FETCHER.stop()
        upload = self.begin(token, guest, "IMG_1801.jpg", photo)
        offset = self.send_all_but_the_last(token, upload, photo)
        status, told = self.chunk(token, upload, offset, photo[offset:])
        self.assertEqual((200, True), (status, told.get("taking_in")), told)
        self.assertEqual((200, True), (self.ask("GET", token, "chunk?upload=" + upload)[0],
                                       self.ask("GET", token, "chunk?upload=" + upload)[1].get("taking_in")))
        self.assertEqual([], self.candidates(), "nothing taken in on the request")
        folder = os.path.join(os.path.dirname(self.gather_path), drop.INCOMING, str(self.gathering))
        idle = datetime.datetime.now().timestamp() - drop.PARTIAL_SECONDS - 60
        for name in os.listdir(folder):
            os.utime(os.path.join(folder, name), (idle, idle))
        drop.sweep(self.home.data)
        self.assertEqual(sorted([upload + drop.META, upload + drop.PART]), self.unfinished(), "a whole file is never swept")
        fetch_job.FETCHER.start()   # the next server
        fetch_job.FETCHER.settle_left(self.home.data, self.library)
        self.assertEqual([("photo", "IMG_1801.jpg", len(photo))], [row[2:] for row in self.candidates()])
        self.assertEqual([], self.unfinished())

    def test_a_note_held_open_as_its_file_is_taken_in_is_swept_and_holds_nothing_meanwhile(self):
        """The fetch job takes a whole file in while another program (a guest's chunk reading every note, an
        antivirus) holds its note open: the part is removed and the note left. It waits for nothing: the next pass
        passes it by, it holds no place and claims none of the disk, and the sweep removes it a quarter of an hour
        on."""
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        photo = jpeg(19)
        fetch_job.FETCHER.stop()   # the file waits whole for the job's pass
        upload = self.begin(token, guest, "IMG_1901.jpg", photo)
        offset = self.send_all_but_the_last(token, upload, photo)
        self.assertEqual(200, self.chunk(token, upload, offset, photo[offset:])[0])
        removed = os.remove

        def note_held_open(path):
            if path.endswith(drop.META):
                raise PermissionError(32, "The process cannot access the file", path)
            return removed(path)
        fetch_job.FETCHER.start()
        with mock.patch.object(drop.os, "remove", note_held_open), self.assertLogs(drop.logger, "WARNING") as logged:
            self.assertEqual(1, drop.take_in_whole(self.home.data, self.gathering, lambda: False))
        self.assertIn("left for the sweep", " ".join(logged.output))
        self.assertEqual([upload + drop.META], self.unfinished(), "its part removed, its note left")
        with self.assertNoLogs(drop.logger, "WARNING"):
            self.assertEqual(0, drop.take_in_whole(self.home.data, self.gathering, lambda: False),
                             "the next pass passes it by")
        self.assertEqual([], drop._unfinished(self.home.data), "its DONE note written: no place, no claim")
        folder = os.path.join(os.path.dirname(self.gather_path), drop.INCOMING, str(self.gathering))
        idle = datetime.datetime.now().timestamp() - drop.PARTIAL_SECONDS - 60
        for name in os.listdir(folder):
            os.utime(os.path.join(folder, name), (idle, idle))
        drop.sweep(self.home.data)
        self.assertEqual([], self.unfinished(), "the sweep removes it once the program lets go")
        self.assertEqual([("photo", "IMG_1901.jpg", len(photo))], [row[2:] for row in self.candidates()],
                         "taken in once")

    def test_a_note_read_as_it_is_written_over_is_read_again_and_a_pass_goes_on_past_one_it_cannot_read(self):
        """Every begin and chunk reads every note of the home while a last chunk writes its own over (PermissionError
        on Windows for that moment): a read that meets it reads again; one still held past NOTE_HELD_SECONDS is told
        to ask again (503), and the fetch job's pass leaves that file whole and takes in the next. A note written over
        while it is read is written once let go."""
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        fetch_job.FETCHER.stop()   # the files wait whole for the job's pass
        uploads = []
        for number in (1, 2):
            photo = jpeg(20 + number)
            upload = self.begin(token, guest, "IMG_200%d.jpg" % number, photo)
            offset = self.send_all_but_the_last(token, upload, photo)
            self.assertEqual(200, self.chunk(token, upload, offset, photo[offset:])[0])
            uploads.append(upload)
        held, real = uploads[0] + drop.META, open
        refusals = [1]

        def written_over(path, *args, **kwargs):
            if path.endswith(held) and refusals[0]:
                refusals[0] -= 1
                raise PermissionError(13, "Access is denied", path)
            return real(path, *args, **kwargs)
        with mock.patch.object(drop, "open", written_over, create=True):
            status, told = self.ask("GET", token, "chunk?upload=" + uploads[0])
            self.assertEqual((200, True), (status, told.get("taking_in")), "read once more")
            refusals[0] = 10 ** 6
            status, told = self.ask("GET", token, "chunk?upload=" + uploads[0])
            self.assertEqual((503, drop.NOT_KEPT), (status, told.get("error")), "asked again, not a 500")
            fetch_job.FETCHER.start()
            with self.assertLogs(drop.logger, "WARNING") as logged:
                self.assertEqual(1, drop.take_in_whole(self.home.data, self.gathering, lambda: False))
        self.assertIn("left for the next pass", " ".join(logged.output))
        self.assertEqual([("IMG_2002.jpg",)], [row[3:4] for row in self.candidates()], "the pass went on past it")
        self.assertEqual(1, drop.take_in_whole(self.home.data, self.gathering, lambda: False), "and the next takes it")
        replaced, replacing = os.replace, [2]

        def read_meanwhile(source, target):
            if replacing[0]:
                replacing[0] -= 1
                raise PermissionError(5, "Access is denied", target)
            return replaced(source, target)
        photo = jpeg(23)
        upload = self.begin(token, guest, "IMG_2003.jpg", photo)
        offset = self.send_all_but_the_last(token, upload, photo)
        with mock.patch.object(drop.os, "replace", read_meanwhile):
            status, told = self.chunk(token, upload, offset, photo[offset:])
        self.assertEqual((200, True), (status, told.get("taking_in")), "written once the reader let go")

    def test_a_file_whose_take_in_fails_is_tried_once_more_at_once_and_then_waits(self):
        """The fetch job's pass cannot read a guest's file just now (another program holds it): its guest was told it
        was received, so the job asks the gathering's settle once more at once, which takes it in. One that fails
        every time is tried twice, then waits whole for the next guest's file, a Fetch or the start: no loop."""
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        real, looks = drop.kind_of, []

        def held_once(path, name):
            looks.append(name)
            if len(looks) <= failures[0]:
                raise PermissionError(32, "The process cannot access the file", path)
            return real(path, name)
        for failures, colour, sent, taken in (([1], 21, "IMG_2101.jpg", ["IMG_2101.jpg"]),
                                      ([10 ** 6], 22, "IMG_2102.jpg", ["IMG_2101.jpg"])):
            looks.clear()
            with mock.patch.object(drop, "kind_of", held_once), self.assertLogs(drop.logger, "WARNING"):
                self.assertTrue(self.send(token, guest, sent, jpeg(colour))["taking_in"])
                self.taken_in()
            self.assertEqual(taken, [row[3] for row in self.candidates()], sent)
            self.assertEqual([sent] * 2, looks, "tried once more, and only once")
        self.assertEqual([self.gathering], drop.waiting(self.home.data), "the one that failed twice waits whole")

    def test_the_sweep_removes_an_upload_left_idle(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        photo = jpeg(16)
        left = self.begin(token, guest, "IMG_1601.jpg", photo)
        self.assertEqual(200, self.chunk(token, left, 0, photo[:SMALL_CHUNK])[0])
        self.send(token, guest, "IMG_1602.jpg", jpeg(17))
        self.taken_in()
        folder = os.path.join(os.path.dirname(self.gather_path), drop.INCOMING, str(self.gathering))
        idle = datetime.datetime.now().timestamp() - drop.PARTIAL_SECONDS - 60
        for name in os.listdir(folder):
            os.utime(os.path.join(folder, name), (idle, idle))
        status, listed = self.local.get("/api/drop", base_url=LOCAL).status_code, \
            self.local.get("/api/drop", base_url=LOCAL).get_json()
        self.assertEqual((200, 0), (status, listed["links"][0]["uploading"]), "the list sweeps first")
        self.assertEqual([], os.listdir(folder), "the unfinished upload and the finished one's note")
        self.assertEqual(404, self.ask("GET", token, "chunk?upload=" + left)[0])

    def test_a_guests_requests_of_every_shape_the_door_and_the_limits(self):
        token = self.link()
        private = self.app().test_client()
        for method, rest in (("GET", "data"), ("POST", "guest")):
            reply = private.open("/s/%s/drop/%s" % (token, rest), method=method, base_url=REMOTE, headers=PHONE,
                                 json={"name": "Marta Quillfeather"})
            self.assertEqual(404, reply.status_code, "the private door has no /s/, a real token's neither")
        status, told = self.ask("POST", token, "guest", {"X-Forwarded-For": PHONE["X-Forwarded-For"]},
                                json={"name": "Marta Quillfeather"})
        self.assertEqual(403, status, "a POST at the public door without X-TagPup is no page's")
        guest = self.guest(token, "Marta Quillfeather")
        photo = jpeg(18)
        upload = self.begin(token, guest, "IMG_1801.jpg", photo)
        for offset in ("-1", "1e2", "0x10", chr(0x661), "9" * 13, ""):
            reply = self.public.post("/s/%s/drop/chunk" % token, query_string={"upload": upload, "offset": offset},
                                     base_url=REMOTE, headers=PHONE, data=b"zz")
            self.assertEqual(400, reply.status_code, ascii(offset))
        status, told = self.chunk(token, upload, 5, photo[5:10])
        self.assertEqual((409, 0), (status, told["offset"]), "a part ahead of the file goes on from where it is")
        for bad in ("../../x", "a" * 24 + "/..", "", "A" * 23):
            self.assertEqual(404, self.ask("GET", token, "chunk", query_string={"upload": bad})[0], bad)
        offset = 0
        while len(photo) - offset > SMALL_CHUNK:
            offset = self.chunk(token, upload, offset, photo[offset:offset + SMALL_CHUNK])[1]["offset"]
        status, told = self.chunk(token, upload, offset, photo[offset:] + b"over")
        self.assertEqual((400, drop.PAST_END), (status, told["error"]))
        for size in (True, -1, 0, 1.5, "10", None, 10 ** 30):
            status, told = self.ask("POST", token, "upload", json={"guest": guest, "name": "a.jpg", "size": size})
            self.assertEqual(400, status, repr(size))
        with mock.patch.object(drop, "UPLOADS_PER_ADDRESS", drop.accounts.Limit(2, 3600.0, 0.0)):
            self.begin(token, guest, "IMG_1802.jpg", photo)
            status, told = self.ask("POST", token, "upload", json={"guest": guest, "name": "b.jpg", "size": 10})
            self.assertEqual((429, share_links.TOO_MANY), (status, told["error"]), "uploads begun from one address")
        with mock.patch.object(drop, "CHUNKS_PER_ADDRESS", drop.accounts.Limit(2, 1.0, 0.0)):
            self.ask("GET", token, "chunk?upload=" + upload)
            codes = [self.chunk(token, upload, offset, b"")[0] for _ in range(3)]
            self.assertEqual(429, codes[-1], "chunks sent from one address in a second")

    def test_a_passcode_guessed_too_often_locks_the_guesser_and_nothing_is_sent_without_it(self):
        token = self.link(unlocked=False)
        self.assertTrue(self.ask("GET", token, "data")[1]["passcode"])
        status, told = self.ask("POST", token, "guest", json={"name": "Marta Quillfeather"})
        self.assertEqual((401, share_links.NEEDS_PASSCODE), (status, told["error"]))
        guesser = self.app(public=True).test_client()
        for _ in range(share_links.PASSCODE_LIMIT.failures):
            status, told = self.ask("POST", token, "passcode", OTHER_PHONE, guesser,
                                    json={"passcode": self.passcodes[token][:-1]})
            self.assertEqual((401, share_links.WRONG_PASSCODE), (status, told["error"]))
        status, told = self.ask("POST", token, "passcode", OTHER_PHONE, guesser,
                                json={"passcode": self.passcodes[token]})
        self.assertEqual((429, share_links.TOO_MANY), (status, told["error"]), "locked, even the right one")
        self.assertEqual(200, self.ask("POST", token, "passcode", json={"passcode": self.passcodes[token]})[0],
                         "a relative at another address is not locked out by a stranger's guesses")
        guest = self.guest(token, "Marta Quillfeather")
        upload = self.begin(token, guest, "IMG_6001.jpg", jpeg(6))
        status, _told = self.chunk(token, upload, 0, b"\xff\xd8\xff" * 10, OTHER_PHONE, guesser)
        self.assertEqual(401, status, "a chunk without the pass is refused before a byte is kept")
        self.assertEqual([upload + drop.META], self.unfinished(), "no byte of it kept")

    def test_every_link_has_a_passcode_made_for_it_and_lives_a_month_at_most(self):
        """The admin types no passcode: make makes one of 12 characters none of which reads as another, given once for
        the admin to copy; one typed is no passcode of the link."""
        self.assertFalse(set(drop.PASSCODE_ALPHABET) & set("0Oo1lI"), "no character that reads as another")
        status, made = self.admin_post("/api/drop/make", {"gathering": self.gathering, "closes_at": soon(),
                                                          "passcode": TYPED})
        self.assertEqual(200, status, made)
        code = made["passcode"]
        self.assertEqual(12, len(code))
        self.assertLessEqual(set(code), set(drop.PASSCODE_ALPHABET))
        self.assertEqual(401, self.ask("POST", made["token"], "passcode", json={"passcode": TYPED})[0],
                         "a passcode typed is not the link's")
        self.unlock(made["token"], code)
        again = self.admin_post("/api/drop/make", {"gathering": self.gathering, "closes_at": soon()})[1]
        self.assertNotEqual(code, again["passcode"], "a link made again has a passcode of its own")
        status, listed = self.local.get("/api/drop", base_url=LOCAL).status_code, \
            self.local.get("/api/drop", base_url=LOCAL).get_json()
        self.assertNotIn(again["passcode"], str(listed), "the passcode is given once, never listed")
        status, told = self.admin_post("/api/drop/make", {"gathering": self.gathering,
                                                          "closes_at": soon(security_settings.DROP_LONGEST.days + 1)})
        self.assertEqual((400, drop.closes(self.home.data)), (status, told.get("error")), "past its longest, told that longest")
        self.link(closes_at=soon(security_settings.DROP_LONGEST.days - 1))
        # A link written with no passcode (as no make writes now) opens nothing: it fails closed.
        token = self.link()
        gather.write(self.gather_path, lambda conn: conn.execute(
            "UPDATE gatherings SET drop_passcode_hash = NULL WHERE id = ?", (self.gathering,)))
        for method, rest in (("GET", "data"), ("POST", "guest")):
            self.assertEqual(410, self.ask(method, token, rest, json={"name": "Marta Quillfeather"})[0], rest)

    def test_the_admins_routes_are_not_served_at_the_public_door(self):
        self.link()
        stranger = self.public
        self.assertNotEqual(200, stranger.get("/api/drop", base_url=REMOTE).status_code)
        self.assertNotEqual(200, stranger.post("/api/drop/make", base_url=REMOTE, headers=SIGNED,
                                               json={"gathering": self.gathering, "closes_at": soon()}).status_code)
        admin_there = self.capped_admin()
        for method, path in (("GET", "/api/drop"), ("POST", "/api/drop/make"), ("POST", "/api/drop/close"),
                             ("POST", "/api/drop/reopen")):
            reply = admin_there.open(path, method=method, base_url=REMOTE, headers=SIGNED,
                                     json={"gathering": self.gathering, "closes_at": soon()})
            self.assertIn(reply.status_code, (403, 404), path)
        private, _reply = self.signed_in("warden")
        self.assertEqual(200, private.get("/api/drop", base_url=REMOTE).status_code, "the private door's admin lists them")
        viewer, _reply = self.signed_in("wren")
        self.assertEqual(403, viewer.get("/api/drop", base_url=REMOTE).status_code)
        self.assertEqual(404, self.public.get("/s/%s/drop/data" % ("A" * 43), base_url=REMOTE,
                                              headers=PHONE).status_code)
        self.assertNotEqual(200, self.app().test_client().get("/s/%s/drop/data" % ("A" * 43), base_url=REMOTE,
                                                              headers=PHONE).status_code, "the private door has no /s/")

    def test_a_gatherings_view_in_the_grid_is_the_admins_though_its_routes_are_a_viewers(self):
        """/api/library/ids and /api/library/cards answer a gathering only to the admin (auth.admin_here)."""
        ids = "/library/api/library/ids?kind=gathering&value=%d&order=taken" % self.gathering
        cards = "/library/api/library/cards?kind=gathering&value=%d&ids=-1" % self.gathering
        viewer, _reply = self.signed_in("wren")
        for who, client in (("a viewer", viewer), ("the admin at the public door", self.capped_admin())):
            for path in (ids, cards):
                with self.subTest(who=who, path=path):
                    self.assertEqual(403, client.get(path, base_url=REMOTE).status_code)
            self.assertEqual(200, client.get("/library/api/library/ids?kind=all", base_url=REMOTE).status_code,
                             who + " still reads the library's views")
        private, _reply = self.signed_in("warden")
        for path in (ids, cards):
            self.assertEqual(200, private.get(path, base_url=REMOTE).status_code, path)

    def test_limits_a_chunk_too_large_and_a_file_past_the_cap(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        status, told = self.ask("POST", token, "upload", json={"guest": guest, "name": "huge.mov",
                                                               "size": drop.MOST_FILE + 1})
        self.assertEqual((400, drop.TOO_BIG), (status, told["error"]))
        upload = self.begin(token, guest, "IMG_7001.jpg", jpeg(7))
        self.assertEqual(413, self.chunk(token, upload, 0, b"x" * (SMALL_CHUNK + 1))[0])
        self.assertEqual([], [name for name in self.unfinished() if name.endswith(drop.PART)])
        with mock.patch.object(drop, "GUESTS_PER_ADDRESS", drop.accounts.Limit(3, 3600.0, 0.0)):
            for name in ("Ana Pell", "Ben Corrow"):
                self.guest(token, name)
            status, _told = self.ask("POST", token, "guest", json={"name": "Cal Fenwick"})
            self.assertEqual(429, status)

    def test_a_link_takes_a_bounded_number_of_names_in_all_whatever_the_hours_limits(self):
        """Names given again and again, from addresses enough to pass the hours' limits, end at MOST_GUESTS in all: the
        next is refused with one sentence and adds no row; the owner's link made again (a moment later) takes a name
        once more, the full list being the old link's."""
        self.assertEqual(500, drop.MOST_GUESTS)
        token = self.link()
        names = ("Ana Pell", "Ben Corrow", "Cal Fenwick")
        with mock.patch.object(drop, "MOST_GUESTS", len(names)):
            for number, name in enumerate(names):
                self.guest(token, name, {"X-Forwarded-For": "203.0.113.%d" % (60 + number), "X-TagPup": "1"})
            status, told = self.ask("POST", token, "guest", {"X-Forwarded-For": "203.0.113.70", "X-TagPup": "1"},
                                    json={"name": "Dora Quint"})
            self.assertEqual((400, drop.GUESTS_FULL), (status, told.get("error")), told)
            later = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=5)).strftime(INSTANT)
            with mock.patch.object(drop, "_now", lambda: later):
                again = self.link()
                self.guest(again, "Dora Quint")
        added = gather.read(self.gather_path, lambda cursor: cursor.execute(
            "SELECT display_name FROM contributors WHERE gathering_id = ? AND source = 'drop' ORDER BY id",
            (self.gathering,)).fetchall(), [])
        self.assertEqual([(name,) for name in names + ("Dora Quint",)], added,
                         "no row for a name refused, and one for the new link's guest")


if __name__ == "__main__":
    unittest.main()
