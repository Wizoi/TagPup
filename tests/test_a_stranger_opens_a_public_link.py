"""A stranger opens a public link (Integration, I34; docs/plans/public-share-links.md, cut 1, its threat model): the admin
makes a link of a collection at this PC, and a stranger opens it at the public door on a phone. Each row of the threat
model this cut builds is a test here: a guessed token, many tries, another photo or `..` or another link's item, the
metadata inside a picture, a photo hidden or deleted after sharing, a link revoked or expired or its collection deleted
(and an image address copied before), the headers, the token in no log line nor in the file, a second view reading no
photo file, a share that does not answer, and nobody but the admin, or a person the admin allows, making one. Each in a home of its own through Flask's
test client; rows seeded as the indexer stores them (tests/photo_rows.py); fictional names only.
"""
import datetime
import io
import os
import struct
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_person_keeps_collections import Collections  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

import photo_rows  # noqa: E402

from tagpup.files import shares  # noqa: E402
from tagpup.logs import REQUESTS  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import link_tokens, photos, share_links  # noqa: E402
from tagpup.store import photos as store_photos  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth  # noqa: E402

STRANGER = {"X-Forwarded-For": "203.0.113.7"}
ANOTHER = {"X-Forwarded-For": "198.51.100.9"}
COMMENT = b"Rowan Thackeray at Gull Point"
GPS_TEXT = b"GPSLatitudeRef"


def _segment(marker, body):
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(body) + 2) + body


def jpeg_full_of_metadata(width=3000, height=1200):
    """A JPEG carrying EXIF with a GPS block, XMP, IPTC (APP13), an ICC profile (APP2) and a comment."""
    picture = Image.new("RGB", (width, height), (120, 90, 60))
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (51.0, 30.0, 0.0), 3: "W", 4: (2.0, 35.0, 0.0)}
    out = io.BytesIO()
    picture.save(out, format="JPEG", exif=exif.tobytes(), comment=COMMENT)
    data = out.getvalue()
    xmp = b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta><dc:creator>Rowan Thackeray</dc:creator></x:xmpmeta>"
    iptc = b"\x1c\x02\x50" + struct.pack(">H", 15) + b"Rowan Thackeray"
    app13 = b"Photoshop 3.0\x008BIM\x04\x04\x00\x00" + struct.pack(">I", len(iptc)) + iptc
    icc = b"ICC_PROFILE\x00\x01\x01" + b"\x00" * 128
    extra = _segment(0xE1, xmp) + _segment(0xED, app13) + _segment(0xE2, icc)
    data = data[:2] + extra + data[2:]
    assert GPS_TEXT not in data   # the tags are numbers: the GPS block is found by its tag below
    return data


def markers(data):
    """The markers of a JPEG's header segments, up to its first scan."""
    found, at = [], 2
    while at < len(data) and data[at] == 0xFF:
        marker = data[at + 1]
        found.append(marker)
        if marker == 0xDA:
            break
        at += 2 + struct.unpack(">H", data[at + 2:at + 4])[0]
    return found


class PublicLinks(Collections):
    def add_photo(self, name, metadata):
        """A photo as the indexer records one: its file holds a DocumentID, which its row keeps (a photo made by
        Photoshop or by TagPup's own writer always has one)."""
        return super().add_photo(name, dict(metadata, **{"XMP-xmpMM:DocumentID": "xmp.did:" + name}))

    def setUp(self):
        super().setUp()
        self.public = self.app(public=True).test_client()
        # The vault's tag is not hidden yet (another tag is): hidden after sharing is a test of its own.
        self.add_photo("Garden/lantern.jpg", {"XMP:Subject": ["Lantern"]})
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Lantern"}).refused)
        self.beach = self.made(self.local, "Beach", base_url=LOCAL)
        self.kept = [self.ids[name] for name in ("Shore/dune.jpg", "Shore/pier.jpg", "Shore/vault.jpg")]
        status, body = self.post(self.local, "/add", {"id": self.beach, "photos": self.kept}, base_url=LOCAL)
        self.assertEqual(200, status, body)

    def make(self, client=None, collection=None, base_url=LOCAL, **body):
        reply = (client or self.local).post("/library/api/shares/make", base_url=base_url, headers=SIGNED,
                                            json=dict(body, collection=collection or self.beach))
        return reply.status_code, reply.get_json()

    def another_beach(self):
        """A new collection of this PC's owner holding the Beach's photos: a collection has one live link at a time."""
        self.beaches = getattr(self, "beaches", 0) + 1
        kept = self.made(self.local, "Beach %d" % self.beaches, base_url=LOCAL)
        status, body = self.post(self.local, "/add", {"id": kept, "photos": self.kept}, base_url=LOCAL)
        self.assertEqual(200, status, body)
        return kept

    def link(self, **body):
        status, made = self.make(**body)
        self.assertEqual(200, status, made)
        return made["token"], made

    def open(self, path, headers=STRANGER, client=None):
        return (client or self.public).get(path, base_url=REMOTE, headers=headers)


class TheOwnersPreviewAtThisPC(PublicLinks):
    def test_the_viewer_at_this_pcs_door_wears_the_public_doors_policy(self):
        token, _made = self.link()
        for path in ("/s/" + token, "/s/share.js", "/s/%s/data" % token, "/s/" + "A" * 43):
            reply = self.local.get(path, base_url=LOCAL)
            for header, value in auth.HARDENING:
                self.assertEqual(value, reply.headers.get(header), (path, header))


class AStrangerOpensAPublicLink(PublicLinks):
    def test_a_stranger_at_the_public_door_sees_the_frozen_pictures_and_the_private_address_serves_none(self):
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.assertEqual(2, self.make(collection=self.another_beach())[1]["count"], "the hidden tag's photo is never frozen into a link")
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Lantern"}).refused)
        token, made = self.link(title="Beach days")
        self.assertEqual(3, made["count"])
        page = self.open(made["path"] + "/data")
        self.assertEqual((200, "Beach days", 3), (page.status_code, page.get_json()["title"], page.get_json()["count"]))
        picture = self.open("/s/%s/i/1" % token)
        self.assertEqual((200, "image/jpeg"), (picture.status_code, picture.mimetype))
        self.assertEqual("private, max-age=3600", picture.headers["Cache-Control"])
        self.assertNotEqual(200, self.open(made["path"], client=self.app().test_client()).status_code,
                            "the private address has no /s/")
        later = self.ids["Garden/rose.jpg"]
        self.post(self.local, "/add", {"id": self.beach, "photos": [later]}, base_url=LOCAL)
        self.assertEqual(3, self.open(made["path"] + "/data").get_json()["count"], "frozen: a photo added later waits")

    def test_every_answer_under_s_keeps_search_engines_and_referrers_out(self):
        token, _made = self.link()
        for path in ("/s/%s" % token, "/s/%s/data" % token, "/s/%s/t/1" % token, "/s/%s/i/1" % token, "/s/%s/i/99" % token, "/s/" + "A" * 43, "/s/x/y/z", "/s/"):
            reply = self.open(path)
            with self.subTest(path=path, status=reply.status_code):
                self.assertEqual("noindex, nofollow, noimageindex", reply.headers.get("X-Robots-Tag"))
                self.assertEqual("no-referrer", reply.headers.get("Referrer-Policy"))
                kept = reply.headers.get("Cache-Control", "")
                self.assertTrue(kept == "private, max-age=3600" if reply.mimetype == "image/jpeg" else "no-store" in kept)
        robots = self.open("/robots.txt")
        self.assertEqual(200, robots.status_code)
        self.assertIn("Disallow: /s/", robots.get_data(as_text=True))

    def test_a_guess_is_404_and_thirty_from_one_address_refuse_more_guesses_for_a_while(self):
        token, made = self.link()
        self.assertRegex(token, r"^[A-Za-z0-9_-]{43}$")
        with open(share_links.collections_store.file_in(self.home.data), "rb") as handle:
            kept = handle.read()
        self.assertNotIn(token.encode(), kept, "the file holds the token's hash alone")
        for attempt in range(30):
            self.assertEqual(404, self.open("/s/%s" % ("B%042d" % attempt)).status_code)
        self.assertEqual(429, self.open("/s/" + "C" * 43).status_code, "the 31st try is refused")
        self.assertEqual(200, self.open(made["path"]).status_code, "a live link opens whatever the address's lock")
        self.assertEqual(404, self.open("/s/" + "C" * 43, headers=ANOTHER).status_code, "another address is not refused")
        sixty_four = {"X-Forwarded-For": "2001:db8:5:7::%x"}
        for attempt in range(30):
            self.open("/s/%s" % ("D%042d" % attempt), headers={"X-Forwarded-For": sixty_four["X-Forwarded-For"] % attempt})
        self.assertEqual(429, self.open("/s/" + "C" * 43, headers={"X-Forwarded-For": "2001:db8:5:7:ffff::1"}).status_code,
                         "an IPv6 address is counted by its /64")

    def test_a_crowd_of_addresses_leaves_a_bounded_count_behind(self):
        tick = [1000.0]
        with mock.patch.object(accounts, "_tick", lambda: tick[0]):
            for address in range(12000):   # one unknown token each, a minute apart: each window over within the hour
                tick[0] += 60.0
                accounts.failed(("share", "home", "10.%d.%d.1" % divmod(address, 250)), share_links.UNKNOWN_LIMIT)
        self.assertLessEqual(len(accounts._failures) + len(accounts._locked_until), accounts.MOST_KEYS)

    def test_more_than_thirty_pictures_a_second_from_one_address_are_refused(self):
        token, _made = self.link()
        with mock.patch.object(accounts, "_tick", return_value=5000.0):
            self.assertEqual([200] * 30, [self.open("/s/%s/i/1" % token).status_code for _ in range(30)])
            self.assertEqual(429, self.open("/s/%s/i/1" % token).status_code)
            self.assertEqual(200, self.open("/s/%s/i/1" % token, headers=ANOTHER).status_code)

    def test_no_request_reaches_a_photo_the_link_does_not_hold(self):
        token, _made = self.link()
        other = self.made(self.local, "Garden", base_url=LOCAL)
        self.post(self.local, "/add", {"id": other, "photos": [self.ids["Garden/rose.jpg"]]}, base_url=LOCAL)
        _other_token, _ = self.link(collection=other)
        for path in ("/s/%s/i/4" % token, "/s/%s/i/0" % token, "/s/%s/i/%d" % (token, self.ids["Garden/rose.jpg"]),
                     "/s/%s/i/..%%2F1" % token, "/s/%s/../1" % token, "/s/%s/i/-1" % token):
            with self.subTest(path=path):
                reply = self.open(path)
                self.assertEqual((404, link_tokens.NO_SUCH), (reply.status_code, reply.get_data(as_text=True)),
                                 "one sentence, naming no photo")

    def test_the_picture_carries_nothing_of_its_file(self):
        path = os.path.join(self.home.root, "Shore", "tagged.jpg")
        with open(path, "wb") as handle:
            handle.write(jpeg_full_of_metadata())
        tagged = self.add_photo_row(path)
        self.post(self.local, "/add", {"id": self.beach, "photos": [tagged]}, base_url=LOCAL)
        token, made = self.link()
        n = 1 + self.local.get("/library/api/collections/photos", base_url=LOCAL,
                               query_string={"id": self.beach}).get_json()["ids"].index(tagged)
        data = self.open("/s/%s/i/%d" % (token, n)).data
        self.assertEqual([0xE0, 0xDB, 0xC0, 0xC4, 0xDA], sorted(set(markers(data)), key=markers(data).index),
                         "JFIF, tables, frame, scan: no APP1, APP2, APP13 or comment")
        for text in (COMMENT, b"Rowan", b"Exif", b"8BIM", b"ICC_PROFILE", b"xmpmeta"):
            self.assertNotIn(text, data)
        with Image.open(io.BytesIO(data)) as picture:
            self.assertEqual((2048, 819), picture.size)
            self.assertFalse(picture.getexif())

    def test_a_clip_in_the_collection_is_not_frozen(self):
        clip = self.add_photo_row(os.path.join(self.home.root, "Shore", "wave.mp4"))
        self.post(self.local, "/add", {"id": self.beach, "photos": [clip]}, base_url=LOCAL)
        self.assertEqual(3, self.link()[1]["count"], "a clip waits for cut 3")

    def add_photo_row(self, path):
        from tagpup.store import db
        conn = db.connect(self.library.path)
        try:
            photo_id = photo_rows.add_read(conn, path, {"XMP-xmpMM:DocumentID": "xmp.did:tagged"})
            conn.commit()
        finally:
            conn.close()
        return photo_id


class AfterSharing(PublicLinks):
    def order(self):
        ids = self.local.get("/library/api/collections/photos", base_url=LOCAL,
                             query_string={"id": self.beach}).get_json()["ids"]
        return {photo_id: index + 1 for index, photo_id in enumerate(ids)}

    def sql(self, statement, params):
        from tagpup.store import db
        conn = db.connect(self.library.path)
        try:
            conn.execute(statement, params)
            conn.commit()
        finally:
            conn.close()

    def copies(self, share_id):
        folder = os.path.join(self.home.data, "collections", "shared", str(share_id))
        return sum(len(files) for _folder, _subs, files in os.walk(folder))

    def test_a_photo_edited_after_sharing_is_made_again_and_one_hidden_drops_its_copy(self):
        token, made = self.link()
        n = self.order()[self.ids["Shore/pier.jpg"]]
        first = self.open("/s/%s/i/%d" % (token, n)).data
        path = os.path.join(self.home.root, "Shore", "pier.jpg")
        Image.new("RGB", (80, 30), (250, 250, 250)).save(path)
        stat = os.stat(path)   # the row stamped as a journaled write stamps it (follow_fields)
        self.sql("UPDATE photos SET mtime = ?, size = ? WHERE id = ?",
                 (stat.st_mtime, stat.st_size, self.ids["Shore/pier.jpg"]))
        second = self.open("/s/%s/i/%d" % (token, n)).data
        self.assertNotEqual(first, second, "the photo as it is now")
        self.assertEqual(1, self.copies(made["id"]), "the copy made before it is gone")
        vault = "/s/%s/i/%d" % (token, self.order()[self.ids["Shore/vault.jpg"]])
        self.assertEqual((200, 2), (self.open(vault).status_code, self.copies(made["id"])))
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.assertEqual(404, self.open(vault).status_code)
        self.assertEqual(1, self.copies(made["id"]), "the hidden photo's copy dropped")
        self.sql("UPDATE photos SET document_id = 'xmp.did:another' WHERE id = ?", (self.ids["Shore/pier.jpg"],))
        self.assertEqual(404, self.open("/s/%s/i/%d" % (token, n)).status_code, "another photo under its id")
        self.assertEqual(0, self.copies(made["id"]), "its copy dropped with it")

    def test_a_photo_renamed_or_moved_after_sharing_stays_in_its_link(self):
        token, made = self.link()
        n = self.order()[self.ids["Shore/pier.jpg"]]
        before = os.path.join(self.home.root, "Shore", "pier.jpg")
        after = os.path.join(self.home.root, "Garden", "jetty.jpg")
        self.assertEqual(200, self.open("/s/%s/i/%d" % (token, n)).status_code)
        os.rename(before, after)
        moved, skipped = photo_rows.move(self.library.path, {before: after})   # the rename's row move, as the app does it
        self.assertEqual((1, []), (moved, skipped))
        picture = self.open("/s/%s/i/%d" % (token, n))
        self.assertEqual((200, "image/jpeg"), (picture.status_code, picture.mimetype), "its row keeps id and DocumentID")
        self.assertEqual(3, self.open(made["path"] + "/data").get_json()["count"])

    def test_an_expired_links_pictures_go_at_its_next_request(self):
        token, made = self.link(days=1)
        self.assertEqual(200, self.open("/s/%s/i/1" % token).status_code)
        self.assertEqual(1, self.copies(made["id"]))
        with mock.patch.object(share_links, "_now", return_value=share_links._now() + datetime.timedelta(days=2)):
            self.assertEqual(410, self.open(made["path"]).status_code)
        self.assertEqual(0, self.copies(made["id"]))

    def test_a_photo_hidden_deleted_or_taken_out_after_sharing_is_no_longer_served(self):
        token, _made = self.link()
        order = self.local.get("/library/api/collections/photos", base_url=LOCAL,
                               query_string={"id": self.beach}).get_json()["ids"]
        n = {photo_id: index + 1 for index, photo_id in enumerate(order)}
        for photo_id in self.kept:
            self.assertEqual(200, self.open("/s/%s/i/%d" % (token, n[photo_id])).status_code)
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.assertEqual(404, self.open("/s/%s/i/%d" % (token, n[self.ids["Shore/vault.jpg"]])).status_code)
        store_photos.forget_photo(self.library.path, os.path.join(self.home.root, "Shore", "dune.jpg"))
        self.assertEqual(404, self.open("/s/%s/i/%d" % (token, n[self.ids["Shore/dune.jpg"]])).status_code)
        self.post(self.local, "/remove", {"id": self.beach, "photos": [self.ids["Shore/pier.jpg"]]}, base_url=LOCAL)
        self.assertEqual(404, self.open("/s/%s/i/%d" % (token, n[self.ids["Shore/pier.jpg"]])).status_code)

    def test_revoked_expired_or_its_collection_deleted_answers_410_and_a_copied_image_address_too(self):
        token, made = self.link()
        address = "/s/%s/i/1" % token
        self.assertEqual(200, self.open(address).status_code)
        listed = self.local.get("/api/shares", base_url=LOCAL).get_json()["shares"]
        self.assertEqual([(made["id"], 3, True)], [(row["id"], row["count"], row["live"]) for row in listed])
        self.assertNotIn(token, str(listed))
        reply = self.local.post("/api/shares/revoke", base_url=LOCAL, headers=SIGNED, json={"id": made["id"]})
        self.assertEqual(1, reply.get_json()["changed"])
        self.assertEqual((410, 410), (self.open(made["path"]).status_code, self.open(address).status_code))
        self.assertFalse(os.path.isdir(os.path.join(self.home.data, "collections", "shared", str(made["id"]))),
                         "its pictures went with it")

        token, made = self.link(days=1)
        later = share_links._now() + datetime.timedelta(days=1, seconds=1)
        with mock.patch.object(share_links, "_now", return_value=later):
            self.assertEqual(410, self.open(made["path"]).status_code)
        self.assertEqual(200, self.open(made["path"]).status_code)
        self.post(self.local, "/delete", {"id": self.beach}, base_url=LOCAL)
        self.assertEqual(410, self.open("/s/%s/i/1" % token).status_code, "its collection deleted while it was open")

    def test_revoked_while_its_picture_is_made_keeps_nothing(self):
        token, made = self.link()
        public_copy = share_links.photos.public_copy

        def made_while_revoked(path, small=False):
            self.local.post("/api/shares/revoke", base_url=LOCAL, headers=SIGNED, json={"id": made["id"]})
            return public_copy(path, small)
        with mock.patch.object(share_links.photos, "public_copy", side_effect=made_while_revoked):
            self.assertEqual(200, self.open("/s/%s/i/1" % token).status_code, "the picture asked before the revoke")
        self.assertEqual((0, 410), (self.copies(made["id"]), self.open("/s/%s/i/1" % token).status_code))

    def test_make_link_in_two_tabs_at_once_makes_one_link_and_the_second_is_told(self):
        real, answers = photos.shared_photos, []

        def while_the_first_reads(library, photo_ids):
            found = real(library, photo_ids)
            if not answers:
                answers.append(None)
                answers[0] = self.make()   # the second tab's press, answered first
            return found
        with mock.patch.object(photos, "shared_photos", while_the_first_reads):
            status, said = self.make()
        self.assertEqual(200, answers[0][0], answers[0])
        self.assertEqual((409, share_links.ONE_LIVE), (status, said["error"]), "the first to write made it")
        self.assertEqual(1, len(self.local.get("/api/shares", base_url=LOCAL).get_json()["shares"]))
        self.assertEqual(409, self.make()[0], "a press later is told too")
        self.local.post("/api/shares/revoke", base_url=LOCAL, headers=SIGNED, json={"id": answers[0][1]["id"]})
        self.assertEqual(200, self.make()[0], "revoked: a new link")

    def test_a_second_view_reads_no_photo_file(self):
        token, _made = self.link()
        first = self.open("/s/%s/i/1" % token)
        order = self.local.get("/library/api/collections/photos", base_url=LOCAL,
                               query_string={"id": self.beach}).get_json()["ids"]
        name = {photo_id: name for name, photo_id in self.ids.items()}[order[0]]
        os.remove(os.path.join(self.home.root, *name.split("/")))
        second = self.open("/s/%s/i/1" % token)
        self.assertEqual((200, first.data), (second.status_code, second.data))

    def test_a_share_that_does_not_answer_is_asked_again_and_nothing_is_kept(self):
        token, _made = self.link()
        with mock.patch.object(shares, "stamp_of", return_value=shares.UNANSWERED):
            away = self.open("/s/%s/i/1" % token)
        self.assertEqual((503, "2"), (away.status_code, away.headers.get("Retry-After")))
        self.assertEqual(200, self.open("/s/%s/i/1" % token).status_code)

    def test_the_token_is_in_no_log_line(self):
        token, made = self.link()
        with mock.patch.object(web, "SLOW_REQUEST_SECONDS", 0), self.assertLogs(REQUESTS, "WARNING") as logged:
            self.open(made["path"])
            self.open("/s/%s/i/1" % token)
        self.assertTrue(logged.output)
        self.assertFalse([line for line in logged.output if token in line])
        self.assertIn("/s/<hidden>/i/1", "\n".join(logged.output))
        self.public.application.testing = False
        with mock.patch.object(share_links, "picture", side_effect=RuntimeError("a picture that failed")), \
                self.assertLogs(level="ERROR") as logged:
            self.assertEqual(500, self.open("/s/%s/i/1" % token).status_code)
        self.assertIn("/s/<hidden>/i/1", "\n".join(logged.output))
        self.assertFalse([line for line in logged.output if token in line])


class WhoMakesALink(PublicLinks):
    def test_a_viewer_a_contributor_and_the_admin_at_the_public_door_are_refused(self):
        for client, base_url in ((self.wren, REMOTE), (self.tern, REMOTE)):
            self.assertEqual(403, self.make(client, base_url=base_url)[0])
            self.assertEqual(403, client.get("/api/shares", base_url=REMOTE).status_code)
            self.assertEqual(403, client.post("/api/shares/revoke", base_url=REMOTE, headers=SIGNED,
                                              json={"id": 1}).status_code)
            self.assertNotIn("share", client.get("/library/api/me", base_url=REMOTE).get_json()["can"])
        public_admin = self.signed_in("warden", app=self.app(public=True))[0]
        self.assertEqual(403, self.make(public_admin, base_url=REMOTE)[0], "the admin is capped at the public door")
        self.assertNotIn("share", public_admin.get("/library/api/me", base_url=REMOTE).get_json()["can"])
        own = self.made(self.warden, "Kites")
        self.post(self.warden, "/add", {"id": own, "photos": [self.ids["Garden/rose.jpg"]]})
        self.assertEqual(200, self.make(self.warden, collection=own, base_url=REMOTE)[0], "the admin signed in")

    def allow(self, login, may, client=None):
        """The admin's switch for `login` (the Users page's), at the remote door: the reply's status and body."""
        person_id = accounts.person_by_identity(self.accounts, login=login).id
        reply = (client or self.warden).post("/library/api/accounts/may-share", base_url=REMOTE, headers=SIGNED,
                                             json={"person_id": person_id, "may_share": may})
        return reply.status_code, reply.get_json()

    def test_a_viewer_the_admin_allows_shares_their_own_collection_until_it_is_taken_away(self):
        self.assertEqual(200, self.allow("wren", True)[0])
        self.assertEqual((200, 0), (lambda s, b: (s, b["changed"]))(*self.allow("wren", True)), "a second press")
        self.assertIn("share", self.wren.get("/library/api/me", base_url=REMOTE).get_json()["can"],
                      "the session already open sees it: the page offers Share")
        listed = {p["login"]: p for p in self.wren_and_the_admin_listed()}
        self.assertEqual((True, True, False), (listed["wren"]["may_share"], listed["warden"]["may_share"],
                                               listed["tern"]["may_share"]))
        kites = self.made(self.wren, "Kites")
        self.post(self.wren, "/add", {"id": kites, "photos": [self.ids["Garden/rose.jpg"]]})
        status, made = self.make(self.wren, collection=kites, base_url=REMOTE)
        self.assertEqual(200, status, made)
        self.assertEqual(200, self.open(made["path"] + "/data").status_code, "a stranger opens it")
        self.assertTrue(self.get(self.wren, "/photos", id=kites)[1]["link"], "their collection tells them of its link")
        again = self.wren.get("/api/shares/address", base_url=REMOTE, query_string={"id": made["id"]}).get_json()
        self.assertEqual(made["path"], again["path"])
        self.assertEqual(200, self.wren.post("/library/api/shares/update", base_url=REMOTE, headers=SIGNED,
                                             json={"id": made["id"]}).status_code)
        self.assertEqual(403, self.wren.get("/api/shares", base_url=REMOTE).status_code, "every link is the admin's list")
        kinds = [kind for _at, _who, kind, _address, _detail in accounts.events(self.accounts)]
        self.assertIn("public links allowed", kinds)

        self.assertEqual(200, self.allow("wren", False)[0])
        self.assertEqual(403, self.wren.post("/library/api/shares/update", base_url=REMOTE, headers=SIGNED,
                                             json={"id": made["id"]}).status_code, "refused at the next request")
        self.assertNotIn("share", self.wren.get("/library/api/me", base_url=REMOTE).get_json()["can"])
        self.assertEqual(410, self.open(made["path"] + "/data").status_code, "their link stops answering")
        self.assertEqual(410, self.open(made["path"] + "/i/1").status_code, "and its pictures")
        listed = {s["id"]: s for s in self.warden.get("/api/shares", base_url=REMOTE).get_json()["shares"]}[made["id"]]
        self.assertEqual((False, True), (listed["live"], listed["paused"]), "the admin's list says it is paused")
        self.assertIn("public links taken away", [kind for _at, _who, kind, _a, _d in accounts.events(self.accounts)])
        self.assertEqual(200, self.allow("wren", True)[0])
        self.assertEqual(200, self.open(made["path"] + "/data").status_code, "given back, the same address answers")

    def test_a_sharer_disabled_or_losing_the_library_stops_their_links(self):
        self.assertEqual(200, self.allow("wren", True)[0])
        kites = self.made(self.wren, "Kites")
        self.post(self.wren, "/add", {"id": kites, "photos": [self.ids["Garden/rose.jpg"]]})
        made = self.make(self.wren, collection=kites, base_url=REMOTE, days=None)[1]
        wren = accounts.person_by_identity(self.accounts, login="wren").id
        self.assertEqual(200, self.open(made["path"] + "/i/1").status_code)
        self.assertEqual(1, accounts.set_grant(self.accounts, wren, "library.db", None).changed)
        self.assertEqual(410, self.open(made["path"] + "/i/1").status_code, "no role in the library: the link ends")
        self.assertEqual(400, self.wren.get("/api/shares/address", base_url=REMOTE,
                                            query_string={"id": made["id"]}).status_code, "nor its address told")
        self.assertEqual(1, accounts.set_grant(self.accounts, wren, "library.db", accounts.VIEWER).changed)
        self.assertEqual(200, self.open(made["path"] + "/i/1").status_code)
        self.assertEqual(1, accounts.disable(self.accounts, wren).changed)
        self.assertEqual(410, self.open(made["path"] + "/data").status_code, "a disabled maker's link ends")

    def wren_and_the_admin_listed(self):
        reply = self.warden.get("/library/api/accounts", base_url=REMOTE)
        self.assertEqual(200, reply.status_code)
        return reply.get_json()["people"]

    def test_a_sharer_reaches_only_their_own_collections_and_links(self):
        self.assertEqual(200, self.allow("wren", True)[0])
        _token, owners = self.link()                       # this PC's owner's link of the Beach
        self.assertEqual(404, self.make(self.wren, collection=self.beach, base_url=REMOTE)[0], "another's collection")
        self.assertEqual(404, self.wren.post("/library/api/shares/update", base_url=REMOTE, headers=SIGNED,
                                             json={"id": owners["id"]}).status_code)
        self.assertEqual(404, self.wren.get("/api/shares/address", base_url=REMOTE,
                                            query_string={"id": owners["id"]}).status_code, "another's address")
        self.assertEqual(404, self.wren.post("/api/shares/revoke", base_url=REMOTE, headers=SIGNED,
                                             json={"id": owners["id"]}).status_code, "another's link")
        self.assertEqual(200, self.open(owners["path"] + "/data").status_code, "the owner's link still lives")
        kites = self.made(self.wren, "Kites")
        self.post(self.wren, "/add", {"id": kites, "photos": [self.ids["Garden/rose.jpg"]]})
        mine = self.make(self.wren, collection=kites, base_url=REMOTE)[1]
        self.assertEqual(1, self.wren.post("/api/shares/revoke", base_url=REMOTE, headers=SIGNED,
                                           json={"id": mine["id"]}).get_json()["changed"], "their own")
        self.assertEqual(410, self.open(mine["path"] + "/data").status_code)

    def test_a_sharer_signed_in_at_the_public_door_shares_and_the_switch_is_the_admins(self):
        self.assertEqual(200, self.allow("wren", True)[0])
        wren_away = self.signed_in("wren", app=self.app(public=True))[0]
        kites = self.made(wren_away, "Kites")
        self.post(wren_away, "/add", {"id": kites, "photos": [self.ids["Garden/rose.jpg"]]})
        self.assertEqual(200, self.make(wren_away, collection=kites, base_url=REMOTE)[0],
                         "only the admin is capped there, never a person the admin allowed")
        self.assertEqual(403, self.allow("tern", True, client=self.wren)[0], "a sharer sets no switch")
        public_admin = self.signed_in("warden", app=self.app(public=True))[0]
        self.assertEqual(403, self.allow("tern", True, client=public_admin)[0], "nor the capped admin")
        self.assertEqual(400, self.allow("warden", False)[0], "an admin always may")
        self.assertEqual(400, self.allow("tern", "yes")[0], "true or false only")
        self.assertFalse(accounts.person_by_identity(self.accounts, login="tern").may_share)

    def test_an_empty_collection_and_a_length_not_offered_are_refused(self):
        empty = self.made(self.local, "Empty", base_url=LOCAL)
        self.assertEqual((400, share_links.NOTHING_TO_SHARE), (lambda s, b: (s, b["error"]))(*self.make(collection=empty)))
        self.assertEqual(400, self.make(days=3)[0])


if __name__ == "__main__":
    unittest.main()
