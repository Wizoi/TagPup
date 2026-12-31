"""tagpup.services.photos.page_copy and face_crop: the images the pages show.

Both servers had a copy of each. The photos here are real, if small: what is checked
is the picture that comes back, and what the library keeps of it.
"""
import io
import os
import sys
import unittest
from unittest import mock

from PIL import Image, JpegImagePlugin

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from service_fixture import TempLibrary  # noqa: E402

from face_rows import FACE_MODEL, add_face  # noqa: E402

from tagpup.core import clustering  # noqa: E402
from tagpup.core.result import NotFound, Refused  # noqa: E402
from tagpup.services import faces as face_service, identify, photos  # noqa: E402
from tagpup.store import db  # noqa: E402

#: EXIF Orientation 6: the stored pixels are shown turned a quarter clockwise.
TURNED_RIGHT = 6


def size_of(jpeg):
    with Image.open(io.BytesIO(jpeg)) as img:
        return img.size


class APhotoForAPage(unittest.TestCase):
    def setUp(self):
        self.lib = TempLibrary(self)
        # Stored 60 wide and 30 high, and shown turned: 30 wide and 60 high.
        self.photo = self.lib.photo("lake.jpg", b"")
        exif = Image.Exif()
        exif[0x0112] = TURNED_RIGHT
        Image.new("RGB", (60, 30), (200, 40, 40)).save(self.photo, exif=exif)

    def test_the_file_itself_without_a_size(self):
        content, content_type, whole = photos.page_copy(self.photo)
        with open(self.photo, "rb") as f:
            self.assertEqual(content, f.read())
        self.assertEqual((content_type, whole), ("image/jpeg", True))

    def test_a_copy_turned_upright_as_a_person_sees_it(self):
        content, content_type, whole = photos.page_copy(self.photo, 1000, upright=True)
        self.assertEqual((size_of(content), content_type, whole), ((30, 60), "image/jpeg", True),
                         "every pixel kept: the photo whole, re-encoded")

    def test_a_copy_as_stored_for_boxes_drawn_in_the_stored_pixels(self):
        content, _, _ = photos.page_copy(self.photo, 1000, upright=False)
        self.assertEqual(size_of(content), (60, 30))

    def test_a_copy_no_larger_than_asked(self):
        content, _, whole = photos.page_copy(self.photo, 20, upright=True)
        self.assertEqual((size_of(content), whole), ((10, 20), False))

    def test_a_large_photo_is_read_at_the_size_its_copy_needs_and_turned_as_shown(self):
        # Home's stage asks a 1,600 px copy of photos up to 27 MP: decoded from every pixel it took twice as long (#4105).
        # Stored 2400 x 1600, red on its left half and blue on its right, shown turned: red on top.
        scan = self.lib.photo("scan.jpg", b"")
        stored = Image.new("RGB", (2400, 1600), (200, 30, 30))
        stored.paste((30, 30, 200), (1200, 0, 2400, 1600))
        exif = Image.Exif()
        exif[0x0112] = TURNED_RIGHT
        stored.save(scan, exif=exif)
        decoded = []
        load = JpegImagePlugin.JpegImageFile.load

        def decode(img):
            decoded.append(img.size)
            return load(img)

        with mock.patch.object(JpegImagePlugin.JpegImageFile, "load", decode):
            content, _, _ = photos.page_copy(scan, 600, upright=True)
        self.assertLess(max(decoded[0]), 2 * 600, "decoded at a quarter, not from every pixel")
        with Image.open(io.BytesIO(content)) as copy:
            self.assertEqual(copy.size, (400, 600))
            top, bottom = copy.getpixel((200, 100)), copy.getpixel((200, 500))
        self.assertGreater(top[0], top[2], "the stored left half, red, is on top")
        self.assertGreater(bottom[2], bottom[0], "the stored right half, blue, is below")

    def test_a_png_goes_out_as_a_png(self):
        png = self.lib.photo("chart.png", b"")
        Image.new("RGB", (8, 8)).save(png)
        self.assertEqual(photos.page_copy(png)[1], "image/png")

    def test_a_copy_that_cannot_be_made_falls_back_to_the_file(self):
        broken = self.lib.photo("broken.jpg", b"not a picture")
        self.assertEqual(photos.page_copy(broken, 100), (b"not a picture", "image/jpeg", True), "the file itself: whole")

    def test_a_file_that_is_not_a_photo_is_refused(self):
        secret = self.lib.photo("secret.txt", b"private")
        with self.assertRaises(Refused):
            photos.page_copy(secret)

    def test_a_photo_that_is_not_there_is_not_found(self):
        with self.assertRaises(NotFound):
            photos.page_copy(os.path.join(self.lib.photos, "ghost.jpg"))


class AFacesCrop(unittest.TestCase):
    """Lifted: tests/test_tagpup_server_api.py's (now test_tagpup_routes) TestTagPupFaceCrop (a crop served and kept; its 404 and 400 are test_tagpup_routes').
    Broken in a scratch copy and test_one_not_kept_is_cut_from_the_photo_and_kept fails: face_crop not keeping the crop."""

    def setUp(self):
        self.lib = TempLibrary(self)
        self.photo = self.lib.photo("party.jpg", b"")
        Image.new("RGB", (400, 300), (10, 120, 10)).save(self.photo)
        self.lib.add_row(self.photo)

    def crop(self, face_id):
        return photos.face_crop(self.lib.library, face_id)

    def kept(self, face_id):
        return self.lib.rows("SELECT (SELECT jpeg FROM face_crops c WHERE c.face_id = faces.id) FROM faces WHERE id = ?", (face_id,))[0][0]

    def test_a_kept_crop_is_served_as_it_is(self):
        face = self.lib.add_face(self.photo, [10, 10, 50, 50], crop=b"kept crop")
        self.assertEqual(self.crop(face), b"kept crop")

    def test_one_not_kept_is_cut_from_the_photo_and_kept(self):
        face = self.lib.add_face(self.photo, [10, 20, 60, 100], crop=None)
        crop = self.crop(face)
        self.assertEqual(size_of(crop), (50, 80))
        self.assertEqual(self.kept(face), crop)

    def test_a_large_face_is_cut_no_larger_than_face_detection_cuts_them(self):
        big = self.lib.photo("big.jpg", b"")
        Image.new("RGB", (1200, 1000)).save(big)
        face = self.lib.add_face(big, [0, 0, 1000, 800], crop=None)
        self.assertEqual(size_of(self.crop(face)), (256, 205))

    def test_a_box_outside_the_picture_gives_a_grey_square(self):
        face = self.lib.add_face(self.photo, [500, 500, 600, 600], crop=None)
        self.assertEqual(size_of(self.crop(face)), (100, 100))

    def test_a_box_that_cannot_be_read_is_an_error_and_nothing_is_kept(self):
        face = self.lib.add_face(self.photo, [1, 2], crop=None)
        with self.assertRaises(ValueError):
            self.crop(face)
        self.assertIsNone(self.kept(face))

    def test_a_face_that_is_not_there_is_not_found(self):
        with self.assertRaises(NotFound):
            self.crop(999999)

    def test_a_face_whose_photo_is_gone_is_not_found(self):
        face = self.lib.add_face(self.photo, [10, 10, 50, 50], crop=None)
        os.remove(self.photo)
        with self.assertRaises(NotFound):
            self.crop(face)

    def test_asking_of_a_library_that_is_not_there_does_not_create_it(self):
        from tagpup.core.library import Library
        missing = Library(os.path.join(self.lib.root, "missing.db"))
        with self.assertRaises(NotFound):
            photos.face_crop(missing, 1)
        self.assertFalse(os.path.exists(missing.path))


def unit(*xs):
    import numpy as np
    vec = np.array(xs + (0,) * (512 - len(xs)), dtype="float32")
    return (vec / np.linalg.norm(vec)).tobytes()


class APhotosFacePanel(unittest.TestCase):
    """The faces on one photo for the strip and the boxes: faces.panel, as /api/photo-faces answers.

    Lifted: tests/test_tagpup_server_api.py's (now test_tagpup_routes) TestPhotoFaces (nine tests), which carried finding #75. Broken in a scratch copy and this
    fails: panel's `cuts.is_offered(alike)` dropped (the strangers row, #75), store.faces.for_named_matrix reading
    excluded faces (an excluded face a source of names), panel's sort by name dropped (named first), `unmatched` counting
    an excluded face.
    """

    def setUp(self):
        self.lib = TempLibrary(self)

    def panel(self, photo):
        return face_service.panel(self.lib.library, photo, lambda: identify.named_faces(self.lib.library)[1])

    def face(self, photo, vector, **columns):
        return db.write_with_connection(self.lib.library.path, lambda conn: add_face(
            conn, photo, box=(0, 0, 50, 50), embedding=vector, prob=0.99, **columns))

    def test_a_face_is_named_first_and_offered_a_name_only_by_a_face_alike_enough_and_not_excluded(self):
        known, target, other = (self.lib.photo(name) for name in ("known.jpg", "target.jpg", "other.jpg"))
        for photo in (known, target, other):
            self.lib.add_row(photo)
        self.face(known, unit(1), name="Jane Doe")
        self.face(known, unit(0, 0, 1), name="Mo Park", excluded=1, excluded_reason="stranger")
        alike = self.face(target, unit(1, 0.01))
        strangers = self.face(target, unit(0.25, 0.97))       # 0.25 alike Jane's: as alike as strangers are (#75)
        self.face(target, unit(0, 0, 0, 1), name="Sam Hart")
        aside = self.face(other, unit(0, 0, 1))                # alike only Mo Park's excluded face
        left_out = self.face(other, unit(0, 0, 1), excluded=1, excluded_reason="stranger")

        shown = self.panel(target)
        by_id = {each["id"]: each for each in shown["faces"]}
        self.assertEqual("Sam Hart", shown["faces"][0]["name"], "an unidentified face sorted first")
        self.assertEqual(("Jane Doe", None), (by_id[alike]["suggestion"], by_id[strangers]["suggestion"]))
        self.assertGreater(by_id[alike]["similarity"], 0.9)
        self.assertLess(0.25 / (0.25 ** 2 + 0.97 ** 2) ** 0.5, clustering.cuts_of(FACE_MODEL).offer_a_name)
        self.assertEqual((3, 2), (shown["total"], shown["unmatched"]))
        elsewhere = self.panel(other)
        by_id = {each["id"]: each for each in elsewhere["faces"]}
        self.assertIsNone(by_id[aside]["suggestion"], "an excluded face is never the source of a name")
        self.assertEqual((True, "stranger"), (by_id[left_out]["excluded"], by_id[left_out]["excluded_reason"]))
        self.assertEqual((2, 1), (elsewhere["total"], elsewhere["unmatched"]), "an excluded face is no work to do")
        self.assertEqual({"faces": [], "total": 0, "unmatched": 0}, self.panel("D:/nope.jpg"))


if __name__ == "__main__":
    unittest.main()
