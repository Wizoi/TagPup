"""The follow-up review's findings #528-#531 (docs/findings.md).

#528  A photo of a folder the library does not hold is written as the held path writes it: whatever follows the end
      of the picture (no file is checked before a write since DECISIONS 2026-10-15).
#529, #530  (goes_to_bin, the long name, the true reason of a permanent delete: tests/test_delete_a_photo.py.)
#531  (a failure after the held part of a rename: gone with the mixed rename, Smart Rename being one folder's,
      DECISIONS 2026-12-08; a folder is held or not, so no rename has a held part and a Just-look part.)
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import damaged_photos  # noqa: E402
import test_just_look_edits as jl  # noqa: E402

from tests import oracle, page_writes  # noqa: E402


def whole_jpeg_bytes(path, seed=3):
    return damaged_photos.whole_jpeg(path, seed=seed)


class TheCheckIsAtParityWithTheHeldPath(jl.Base):
    """Each variant is a photo that decodes in Pillow and that the held path writes without any check."""

    def variants(self):
        """{name: path}, each made in the Lighthouse folder from a whole JPEG or PNG."""
        from PIL import Image
        made = {}

        def jpeg(name, tail=b"", **save):
            path = os.path.join(self.lighthouse, name)
            if save:
                Image.frombytes("RGB", (160, 120), random.Random(5).randbytes(160 * 120 * 3)).save(path, "JPEG", **save)
            else:
                whole_jpeg_bytes(path, seed=len(made) + 40)
            with open(path, "ab") as handle:
                handle.write(tail)
            made[name] = path

        jpeg("samsung trailer.jpg", b"\x00\x00\x00SEFH\x00\x00\x00\x01" + b"SEFT" * 40 + b"\x01\x02\x03")
        jpeg("motion photo.jpg", random.Random(9).randbytes(3 * 1024 * 1024) + b"ftypmp42")
        jpeg("ff padding.jpg", b"\xff" * 700)
        jpeg("zeros 4097.jpg", bytes(4097))
        jpeg("zeros 65535.jpg", bytes(65535))
        jpeg("progressive.jpg", progressive=True, quality=90)
        png = os.path.join(self.lighthouse, "trailing bytes.png")
        Image.new("RGB", (32, 32), "blue").save(png)
        with open(png, "ab") as handle:
            handle.write(b"trailer written by a camera app")
        made["trailing bytes.png"] = png
        return made

    def test_every_one_is_written(self):
        for name, path in self.variants().items():
            reply = self.post("/photos/write", page_writes.save(self.library, **{"path": path, "title": "x", "tags": ["A/B"]}))
            self.assertEqual((200, True), (reply.status_code, reply.get_json()["success"]), (name, reply.data))
            self.assertEqual(["A/B"], jl.tags_in(path), name)
        self.assert_library_unchanged()

    def test_a_jpeg_with_an_exif_thumbnail(self):
        from PIL import Image
        thumb = os.path.join(self.home.root, "thumb.jpg")
        Image.new("RGB", (16, 12), "red").save(thumb, "JPEG")
        photo = self.loose[0]
        with oracle.session() as et:
            et.execute("-ThumbnailImage<=" + thumb, "-overwrite_original", photo)
            held = et.get_tags([photo], tags=["ThumbnailImage"])[0]
        self.assertIn("ThumbnailImage", " ".join(held), "the fixture holds no thumbnail")
        self.assertEqual(200, self.post("/photos/write", page_writes.save(self.library, **{"path": photo, "title": "x", "tags": []})).status_code)


if __name__ == "__main__":
    unittest.main()
