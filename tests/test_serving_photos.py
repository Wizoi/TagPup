"""GET /api/photo-file, as each page asks it (tagpup.web.responses.photo).

One route, asked two ways on purpose. Every page but the Faces page is served a photo
upright, which the browser keeps for a day. The Faces page draws face boxes over its
photos in the stored pixels' coordinates, so it asks `stored=1` (web/common/file-addresses.js
photoFileUrl), and is served them as stored, kept by nothing. Each test asks as "tagpup" (a
page asking plainly) or "faces" (the Faces page, asking stored=1).

A photo is named by its id, a row of the library the URL names; by its path only by this
PC's own browser (a folder's photo no library holds), never by the phone through
`tailscale serve` or anything else a proxy forwards (#4293).
"""
import http.client
import io
import os
import shutil
import sys
import tempfile
import threading
import urllib.parse
import unittest
from unittest import mock

from PIL import Image

from tagpup.files import images
from tagpup.store import db
from tagpup.web import app as web

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import web_client  # noqa: E402

#: The name the owner's phone reaches this PC by through `tailscale serve` (DECISIONS 2026-11-14), as a test spells it.
PHONE_HOST = "desk.example-tailnet.ts.net"


class ServingAPhoto(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="serving_photos_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        # Stored 60 wide and 30 high; its Orientation (6) shows it 30 wide and 60 high.
        self.photo = os.path.join(self.dir, "lake.jpg")
        exif = Image.Exif()
        exif[0x0112] = 6
        Image.new("RGB", (60, 30)).save(self.photo, exif=exif)
        self.clients = {}

    #: What each kind of page adds to its ask.
    ASKS = {"tagpup": {}, "faces": {"stored": "1"}}

    def client(self, kind):
        if kind not in self.clients:
            app, home = web_client.app_for(self)
            self.clients[kind] = app.test_client()
            self.library_path = home.library("library.db")
        return self.clients[kind]

    def get(self, kind, path, size=None, **headers):
        query = {"path": path, **self.ASKS[kind]}
        if size is not None:
            query["size"] = size
        return self.client(kind).get("/library/api/photo-file", query_string=query, headers=headers)

    def recorded(self, kind):
        """The id of the photo's row in the library `kind`'s client's app names, recorded as the indexer records it."""
        self.client(kind)
        conn = db.connect(self.library_path)
        try:
            photo_id = photo_rows.add_read(conn, self.photo, {})
            conn.commit()
        finally:
            conn.close()
        return photo_id

    def shown_size(self, reply):
        with Image.open(io.BytesIO(reply.data)) as img:
            return img.size

    def test_a_page_is_served_it_upright_and_the_browser_keeps_it(self):
        reply = self.get("tagpup", self.photo, "300")
        self.assertEqual((reply.status_code, self.shown_size(reply)), (200, (30, 60)))
        # private: a proxy between (a tunnel's edge, phase two of docs/plans/logins-roles-and-public-access.md)
        # keeps no copy of a photo to hand to the next person who asks (#4293).
        self.assertEqual(reply.headers["Cache-Control"], "private, max-age=86400")

    def test_the_faces_page_is_served_it_as_stored_and_keeps_nothing(self):
        reply = self.get("faces", self.photo, "300")
        self.assertEqual((reply.status_code, self.shown_size(reply)), (200, (60, 30)))
        self.assertEqual(reply.headers["Cache-Control"], "private, no-store")

    def test_a_camera_s_comment_is_in_no_picture_made_from_the_photo(self):
        # A camera or app may write a JPEG comment (its COM segment), and a comment can hold a name. A smaller copy is
        # a picture made from the pixels: what TagPup sends any page, and what a public link will send a stranger
        # (docs/plans/public-share-links.md), so it carries none of it; nor does a face's crop.
        commented = os.path.join(self.dir, "commented.jpg")
        Image.new("RGB", (60, 30), (200, 120, 40)).save(commented, comment=b"Rowan Thackeray at home")
        for kind in ("tagpup", "faces"):
            reply = self.get(kind, commented, "300")
            self.assertEqual(reply.status_code, 200, kind)
            self.assertNotIn(b"Thackeray", reply.data, kind)
        with Image.open(commented) as photo:
            self.assertNotIn(b"Thackeray", images.crop_jpeg(photo.crop((0, 0, 30, 30))))

    def test_the_file_itself_without_a_size(self):
        for kind in ("tagpup", "faces"):
            reply = self.get(kind, self.photo)
            with open(self.photo, "rb") as f:
                self.assertEqual(reply.data, f.read(), kind)
            self.assertEqual(reply.headers["Content-Type"], "image/jpeg", kind)
            self.assertEqual(reply.headers["Content-Length"], str(os.path.getsize(self.photo)), kind)

    def test_a_copy_is_made_only_at_a_size_the_pages_ask(self):
        # A copy at any other size, a number or not, is refused before anything is decoded: the copies a person can
        # have made of a photo are the pages' few (photos.PAGE_SIZES), each kept by the browser a day.
        with mock.patch.object(images, "smaller_copy", side_effect=AssertionError("decoded")):
            for size in ("big", "100", "301", "0", "-300", "300.0"):
                reply = self.get("tagpup", self.photo, size)
                self.assertEqual(400, reply.status_code, size)
                self.assertIn(b"only at the sizes the pages", reply.data, size)

    def test_what_is_refused_and_what_is_not_found(self):
        secret = os.path.join(self.dir, "secret.txt")
        with open(secret, "w") as f:
            f.write("private")
        for kind in ("tagpup", "faces"):
            self.assertEqual(self.get(kind, secret).status_code, 400, kind)
            self.assertEqual(self.get(kind, os.path.join(self.dir, "ghost.jpg")).status_code, 404, kind)
            reply = self.clients[kind].get("/library/api/photo-file")
            self.assertEqual(reply.status_code, 400, kind)
            self.assertIn(b"one of the two", reply.data, kind)
            for wanted in ("x", "0", "99"):
                reply = self.clients[kind].get("/library/api/photo-file", query_string={"id": wanted})
                self.assertEqual(reply.status_code, 400 if wanted == "x" else 404, (kind, wanted))

    def test_a_photo_of_the_library_is_served_by_its_id(self):
        for kind in ("tagpup", "faces"):
            photo_id = self.recorded(kind)
            reply = self.client(kind).get("/library/api/photo-file",
                                          query_string={"id": photo_id, "size": 300, **self.ASKS[kind]})
            self.assertEqual(reply.status_code, 200, kind)
            self.assertEqual(self.shown_size(reply), (30, 60) if kind == "tagpup" else (60, 30), kind)

    def test_the_phone_asks_by_id_and_is_refused_any_path(self):
        # The phone through `tailscale serve`: this PC's address, the tailnet name as its Host. A path names any image
        # this PC opens, so it is refused (#4293); the library's photo by its id is served. The name set after each home is
        # made: a home of its own names no door (tagpup.config.own_home_environment).
        with mock.patch.dict(os.environ):
            for kind in ("tagpup", "faces"):
                photo_id = self.recorded(kind)
                os.environ["TAGPUP_ALLOWED_HOSTS"] = PHONE_HOST
                refused = self.get(kind, self.photo, "300", Host=PHONE_HOST)
                self.assertEqual(refused.status_code, 403, kind)
                self.assertIn(b"asked for by its id", refused.data, kind)
                served = self.client(kind).get("/library/api/photo-file", query_string={"id": photo_id},
                                               headers={"Host": PHONE_HOST})
                self.assertEqual(served.status_code, 200, kind)

    def test_a_proxy_that_says_localhost_is_still_refused_a_path(self):
        # A proxy that rewrites the Host to localhost still adds what it forwards for: not this PC's own browser.
        for header, value in (("X-Forwarded-For", "100.64.0.7"), ("Tailscale-User-Login", "someone@example.org"),
                              ("Cf-Connecting-Ip", "203.0.113.9"), ("Forwarded", "for=203.0.113.9")):
            reply = self.get("tagpup", self.photo, "300", **{header: value})
            self.assertEqual(reply.status_code, 403, header)
        self.assertEqual(self.get("tagpup", self.photo, "300").status_code, 200, "this PC's own browser")

    def test_the_running_server_hands_a_proxy_s_headers_to_the_check(self):
        # Over a real socket, as the server runs: Waitress strips X-Forwarded-* from a request through no proxy it
        # trusts unless told not to, and a test client never meets Waitress (the security review of cut 1).
        self.client("tagpup")
        app, _home = web_client.app_for(self)
        sockets = web.bind(0)
        port = sockets[0].getsockname()[1]
        server = web.server({port: app}, sockets, threads=2)
        threading.Thread(target=server.run, daemon=True).start()
        self.addCleanup(server.close)
        address = "/library/api/photo-file?" + urllib.parse.urlencode({"path": self.photo, "size": 300})

        def status(**headers):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                conn.request("GET", address, headers={"Host": "localhost", **headers})
                return conn.getresponse().status
            finally:
                conn.close()
        self.assertEqual(200, status(), "this PC's own browser")
        for header, value in (("X-Forwarded-For", "203.0.113.9"), ("X-Forwarded-Host", "photos.example.org"),
                              ("Forwarded", "for=203.0.113.9")):
            self.assertEqual(403, status(**{header: value}), header)


if __name__ == "__main__":
    unittest.main()
