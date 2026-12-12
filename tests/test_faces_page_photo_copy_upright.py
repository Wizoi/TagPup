"""/api/photo-file serves a turned photo upright, and as stored when the Faces page asks `stored=1` (#31, found in
review).

The Tags view's cards asked for a small copy (size=300) once they stopped loading the original, and the copy was made
as stored, so a photo carrying an Orientation showed sideways, where the browser had turned the original by itself.
Every page but the Faces page's face views draws no boxes and is served upright, kept a day; the face views draw boxes
in the stored pixels' coordinates (#1), so they ask `stored=1`, kept by nothing (web/common/file-addresses.js
photoFileUrl). It was two routes, one an app's each, until the Faces page became a page of TagPup's.
"""
import io
import os
import sys
import unittest
import urllib.parse

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

ORIENTATION = 0x0112
TURNED_RIGHT = 6   # stored on its side: seen upright, width and height swap


class APhotoCopyUprightOrAsStored(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        folder = os.path.join(self.home.root, "Photos", "Harbour Walk")
        os.makedirs(folder)
        self.photo = os.path.join(folder, "lighthouse.jpg")
        exif = Image.Exif()
        exif[ORIENTATION] = TURNED_RIGHT
        Image.new("RGB", (60, 30), (200, 40, 40)).save(self.photo, "JPEG", exif=exif)

    def served(self, query=""):
        """(the copy's size, its Cache-Control)."""
        reply = self.client.get("/library/api/photo-file?path=%s&size=300%s"
                                % (urllib.parse.quote(self.photo), query))
        self.assertEqual(200, reply.status_code, reply.data[:200])
        with Image.open(io.BytesIO(reply.data)) as img:
            return img.size, reply.headers.get("Cache-Control", "")

    def test_asked_plainly_the_copy_is_turned_and_kept_a_day(self):
        size, cached = self.served()
        self.assertEqual((30, 60), size)
        self.assertIn("max-age=86400", cached)

    def test_asked_stored_the_copy_is_as_stored_for_the_face_boxes_and_kept_by_nothing(self):
        size, cached = self.served("&stored=1")
        self.assertEqual((60, 30), size)
        self.assertEqual("private, no-store", cached, "the stored pixels may be kept by the browser or a proxy")


if __name__ == "__main__":
    unittest.main()
