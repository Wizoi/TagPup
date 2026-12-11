"""A file of no format the library reads, added to a folder beside photos, is indexed and its fields refused (owner,
2026-12-07; docs/plans/metadata-step-x.md, X2): a WebP, a BigTIFF and a file of zeros named as a JPEG, each beside two
JPEGs, indexed through the CLI.

What the owner lives through: the index ends as any other (exit code 0), no ExifTool started; the log says of each of
the three why its fields were not read, with the reader's one sentence (field_values.NOT_A_PHOTO_READ). The WebP, whose
picture decodes, is listed with the photos: its row recorded holding nothing, stamped, so the next index does not read
its fields again (a lasting refusal, not a read each run). The BigTIFF and the zeros do not decode, so they are not indexed, as any
photo that does not decode is not (tests/test_no_writes_to_damaged_photos.py). The two JPEGs beside them are indexed and
baked as ever.
"""
import json
import os
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_index_writes_the_bake as harness  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import field_values  # noqa: E402
from tests import oracle  # noqa: E402

#: A BigTIFF's first bytes ("II", 43, the offset size, 0) and an IFD offset the library never reads.
BIG_TIFF = b"II+\x00\x08\x00\x00\x00" + bytes(56)


class AFileOfNoFormatTheLibraryReads(unittest.TestCase):
    setUp = harness.TheIndexWritesTheBake.setUp
    picture = harness.TheIndexWritesTheBake.picture
    index = harness.TheIndexWritesTheBake.index
    query = harness.TheIndexWritesTheBake.query
    fingerprint_row = harness.TheIndexWritesTheBake.fingerprint_row
    assertBaked = harness.TheIndexWritesTheBake.assertBaked

    def put(self, name, body):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as handle:
            handle.write(body)
        return path

    def rows(self):
        return {paths.key(path): (mtime, size, json.loads(raw or "{}"))
                for path, mtime, size, raw in self.query("SELECT path, mtime, size, raw_metadata FROM photos")}

    def test_a_webp_a_bigtiff_and_zeros_named_a_jpeg_are_listed_stamped_and_refused_once(self):
        a, b = self.picture("a.jpg", (200, 40, 40)), self.picture("b.jpg", (40, 200, 40))
        webp = os.path.join(self.folder, "harbour.webp")
        Image.new("RGB", harness.SIZE, (40, 40, 200)).save(webp, "WEBP")
        undecoded = [self.put("scan.tif", BIG_TIFF), self.put("blank.jpg", bytes(4096))]

        with oracle.no_exiftool(), \
                self.assertLogs(field_values.logger, "ERROR") as said:
            first = self.index()
        rows = self.rows()
        self.assertEqual({paths.key(path) for path in (a, b, webp)}, set(rows), "a file that does not decode is not indexed")
        mtime, size, raw = rows[paths.key(webp)]
        self.assertEqual(({}, os.path.getsize(webp)), (raw, size))
        self.assertIsNotNone(mtime, "a lasting refusal is stamped")
        self.assertEqual({paths.key(path) for path in [webp] + undecoded},
                         {paths.key(path) for path in [webp] + undecoded
                          if any(field_values.NOT_A_PHOTO_READ in line and path in line for line in said.output)},
                         said.output)
        self.assertIn("Bake: 2 file(s) written", " ".join(first.output.split()))
        self.assertBaked(a, 1)
        self.assertBaked(b, 0)

        with mock.patch.object(field_values.Fields, "whole", autospec=True, side_effect=field_values.Fields.whole) as read:
            self.index()
        self.assertNotIn(paths.key(webp), {paths.key(path) for call in read.call_args_list for path in call.args[1]},
                         "a file refused for good is not read again")
        self.assertEqual(rows, self.rows())


if __name__ == "__main__":
    unittest.main()
