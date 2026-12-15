"""The owner approves what a gathering's senders sent and imports it into the event folder (scenario F17; docs/plans/
event-gathering.md, F2): a photo and a video land in the folder with their approved tags, the photo's caption and the
name each was sent under, each with its provenance; the same file arriving twice at once is held once and is one
candidate; a share that stops answering part way leaves the rest approved and nothing half written; a folder renamed
away is refused in one sentence; a name taken gets a suffix. A library in a home of its own, its folder held through
tests/photo_rows.py; real files, read back through the library's own reader.
"""
import io
import json
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import photo_rows  # noqa: E402
from test_a_clip_patched_in_place import TOOLS  # noqa: E402
from test_file_journal import write_outside  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup.core import fields as core_fields, paths  # noqa: E402
from tagpup.files import field_values, holding, names, shares  # noqa: E402
from tagpup.services import gather_import  # noqa: E402
from tagpup.services import settings  # noqa: E402
from tagpup.store import gather, gather_imports, photo_fingerprints, photos  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402

AT = "2026-12-15T09:30:00Z"


def preserved(path):
    """The name the file says it had before (PreservedFileName), read by the library's own reader."""
    with field_values.opened() as reader:
        return names.preserved_name(reader.read([path], [core_fields.PRESERVED_NAME])[paths.key(path)])


class AGathering(unittest.TestCase):
    """A library holding the event folder `Harbour Day`, and a gathering of it with one sender."""

    def setUp(self):
        self.vl = ViewLibrary(self, "harbour")
        self.folder = os.path.join(self.vl.pictures, "Harbour Day")
        os.makedirs(self.folder)
        photo_rows.hold(self.vl.conn, self.folder)
        self.vl.conn.commit()
        self.gather_path = gather.file_in(self.vl.home.data)
        row_folder = store_roots.to_row(self.vl.conn, self.folder)
        self.gathering = gather.write(self.gather_path, lambda conn: gather.add_gathering(
            conn, self.vl.library.file_key, row_folder, "2026-12-14T00:00:00Z", "2026-12-15T00:00:00Z",
            "Europe/London", ["drop"], 1, AT))
        self.sender = gather.write(self.gather_path, lambda conn: gather.add_contributor(
            conn, self.gathering, "Wren Ashby", "drop", AT))
        self.sources = os.path.join(self.vl.home.root, "sent")

    def sent_photo(self, name, shade=(90, 110, 130), title=None):
        path = make_jpeg(os.path.join(self.sources, name), shade=shade, size=(32, 32))
        if title:
            write_outside(path, {"XMP:Title": title})
        return path

    def take_in(self, path, name=None):
        with open(path, "rb") as handle:
            taken = gather_import.take_in(self.gather_path, self.gathering, self.sender, "drop",
                                          io.BytesIO(handle.read()), name or os.path.basename(path), at=AT)
        self.assertTrue(taken.ok, taken.message())
        return taken.details["candidate"]

    def approve(self, candidate_id, tags=(), caption=None, title=None):
        gather.write(self.gather_path, lambda conn: conn.execute(
            "UPDATE candidates SET status = ?, tags = ?, title = ?, caption = ? WHERE id = ?",
            (gather.APPROVED, json.dumps(list(tags)), title, caption, candidate_id)))

    def import_now(self):
        with field_values.opened() as fields:
            return gather_import.import_approved(self.vl.library, fields, self.gather_path, self.gathering)

    def candidate(self, candidate_id):
        return gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT status, imported_photo_id, held_name FROM candidates WHERE id = ?", (candidate_id,)).fetchone())

    def in_folder(self):
        return sorted(os.listdir(self.folder))

    def held(self):
        folder = gather_import.holding_folder(self.gather_path)
        return sorted(name for name in os.listdir(folder) if name != holding.PARTS)


class APhotoAndAVideoLandInTheEventFolder(AGathering):

    def test_each_lands_with_its_tags_caption_and_provenance(self):
        photo = self.take_in(self.sent_photo("IMG_0412.jpg", title="Boats at noon"))
        clip_path = corpus.clip(os.path.join(self.sources, "VID_0007.mp4"), [
            "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10", "-t", "1",
            "-pix_fmt", "yuv420p"], TOOLS.ffmpeg)
        clip = self.take_in(clip_path)
        self.approve(photo, ["Trips/Harbour", "People/Wren Ashby"], "The boats coming in")
        self.approve(clip, ["Trips/Harbour"], "Waves")

        result = self.import_now()

        self.assertEqual(2, result.changed, result)
        self.assertEqual(["IMG_0412.jpg", "VID_0007.mp4"], self.in_folder())
        # The video's caption is said, not written: TagPup writes no video's caption.
        self.assertEqual([("candidate %d" % clip, gather_import.CAPTION_OF_A_CLIP)], result.skipped)
        photo_path, clip_target = (os.path.join(self.folder, name) for name in self.in_folder())
        photo_read, clip_read = photo_rows.read_whole([photo_path, clip_target])
        self.assertEqual(["People/Wren Ashby", "Trips/Harbour"], sorted(photo_read["tags"]))
        self.assertEqual("The boats coming in", core_fields.caption_of(photo_read["raw_metadata"]))
        self.assertEqual("IMG_0412.jpg", preserved(photo_path))
        self.assertEqual(["Trips/Harbour"], clip_read["tags"])
        self.assertEqual("VID_0007.mp4", preserved(clip_target))
        for candidate_id in (photo, clip):
            status, photo_id, _held = self.candidate(candidate_id)
            self.assertEqual(gather.IMPORTED, status)
            self.assertEqual(result.details["imported"][candidate_id], photo_id)
            senders = gather.read(self.gather_path, lambda conn, photo_id=photo_id: gather_imports.provenance_of(
                conn, self.vl.library.file_key, photo_id))
            self.assertEqual([(self.sender, "drop", os.path.basename(photos.path_and_kind(
                self.vl.conn, photo_id)[0]), 1)], senders)
        # The rows are the library's, and the index owes each its vector (and the photo its look for faces).
        on_disk = {paths.key(path): (path,) + shares.known_stamp(path) for path in (photo_path, clip_target)}
        owed = photo_fingerprints.owed(self.vl.conn, settings.photo_key_on(self.vl.conn), None, on_disk)
        self.assertEqual(set(result.details["imported"].values()), set(owed))
        self.assertEqual([], self.held(), "an imported file is taken out of holding")
        self.assertEqual(0, self.import_now().changed, "a second import finds nothing approved")

    def test_a_caption_on_a_photo_with_no_title_is_said_and_kept(self):
        photo = self.take_in(self.sent_photo("IMG_0500.jpg"))
        self.approve(photo, ["Trips/Harbour"], "Ropes on the quay")
        result = self.import_now()
        self.assertEqual(1, result.changed)
        self.assertEqual([("candidate %d" % photo, gather_import.CAPTION_UNTITLED)], result.skipped)
        read = photo_rows.read_whole([os.path.join(self.folder, "IMG_0500.jpg")])[0]
        self.assertEqual("", core_fields.caption_of(read["raw_metadata"]) or "")

    def test_a_title_given_in_review_is_written_and_carries_the_caption(self):
        photo = self.take_in(self.sent_photo("IMG_0510.jpg"))
        self.approve(photo, ["Trips/Harbour"], "Ropes on the quay", title="The quay at dusk")
        result = self.import_now()
        self.assertEqual((1, []), (result.changed, result.skipped), result)
        raw = photo_rows.read_whole([os.path.join(self.folder, "IMG_0510.jpg")])[0]["raw_metadata"]
        self.assertEqual("The quay at dusk", core_fields.own_title(raw))
        self.assertEqual("Ropes on the quay", core_fields.caption_of(raw))


class TheSameFileArrivesTwiceAtOnce(AGathering):

    def test_it_is_held_once_and_is_one_candidate(self):
        with open(self.sent_photo("IMG_0601.jpg"), "rb") as handle:
            data = handle.read()
        both = threading.Barrier(2)
        real_receive, taken = holding.receive, []

        def whole_together(folder, stream):
            part = real_receive(folder, stream)
            both.wait(5)   # both parts are whole before either is claimed
            return part

        def arrive():
            taken.append(gather_import.take_in(self.gather_path, self.gathering, self.sender, "drop",
                                               io.BytesIO(data), "IMG_0601.jpg", at=AT))
        with mock.patch.object(holding, "receive", whole_together):
            arrivals = [threading.Thread(target=arrive) for _ in range(2)]
            for each in arrivals:
                each.start()
            for each in arrivals:
                each.join(30)
        self.assertEqual([True, True], [each.ok for each in taken], [each.message() for each in taken])
        self.assertEqual(1, len({each.details["candidate"] for each in taken}))
        self.assertEqual([True, False], sorted((each.details["new"] for each in taken), reverse=True))
        self.assertEqual(1, gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT COUNT(*) FROM candidates").fetchone()[0]))
        self.assertEqual(1, len(self.held()))
        self.assertEqual([], os.listdir(os.path.join(gather_import.holding_folder(self.gather_path), holding.PARTS)))


class AShareStopsAnsweringPartWay(AGathering):

    def test_those_before_are_imported_the_rest_stay_approved_nothing_half_written(self):
        first = self.take_in(self.sent_photo("IMG_0701.jpg", shade=(10, 20, 30)))
        second = self.take_in(self.sent_photo("IMG_0702.jpg", shade=(200, 20, 30)))
        third = self.take_in(self.sent_photo("IMG_0703.jpg", shade=(10, 200, 30)))
        for each in (first, second, third):
            self.approve(each, ["Trips/Harbour"])
        real_copy, real_stamp = holding.copy_into, shares.stamp_of

        def stops_at_the_second(folder, name, target, tag):
            if tag == second:
                with open(holding.part_beside(target, tag), "wb") as part:
                    part.write(b"half")
                raise OSError(64, "The specified network name is no longer available")
            return real_copy(folder, name, target, tag)

        with mock.patch.object(holding, "copy_into", stops_at_the_second), \
                mock.patch.object(shares, "stamp_of", side_effect=lambda path: shares.UNANSWERED
                                  if os.path.basename(path) == "Harbour Day" else real_stamp(path)):
            result = self.import_now()
        self.assertEqual(1, result.changed)
        self.assertEqual([first], list(result.details["imported"]))
        self.assertEqual(sorted([second, third]), sorted(result.details["not_imported"]))
        self.assertEqual(gather.APPROVED, self.candidate(second)[0])
        self.assertIsNone(self.candidate(second)[1], "nothing placed")
        self.assertFalse(os.path.exists(os.path.join(self.folder, "IMG_0702.jpg")))

        again = self.import_now()   # the share back: the rest imported, the cut-off part gone
        self.assertEqual(2, again.changed, again)
        self.assertEqual(["IMG_0701.jpg", "IMG_0702.jpg", "IMG_0703.jpg"], self.in_folder())

    def test_an_import_cut_off_after_its_copy_carries_on_without_a_second_copy(self):
        photo = self.take_in(self.sent_photo("IMG_0801.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        with mock.patch.object(gather_import.file_changes, "write_fields", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.import_now()
        self.assertEqual(gather.APPROVED, self.candidate(photo)[0])
        again = self.import_now()
        self.assertEqual(1, again.changed, again)
        self.assertEqual(["IMG_0801.jpg"], self.in_folder())


class TheFolderRenamedAway(AGathering):

    def test_the_import_is_refused_in_one_sentence_and_nothing_moves(self):
        photo = self.take_in(self.sent_photo("IMG_0901.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        os.rename(self.folder, self.folder + " (old)")
        result = self.import_now()
        self.assertEqual(gather_import.FOLDER_GONE, result.refused)
        self.assertEqual(0, result.changed)
        self.assertEqual((gather.APPROVED, None), self.candidate(photo)[:2])
        self.assertEqual(1, len(self.held()))


class ANameTaken(AGathering):

    def test_the_second_gets_a_suffix_and_the_first_is_left_alone(self):
        make_jpeg(os.path.join(self.folder, "IMG_1001.jpg"), shade=(1, 2, 3), size=(32, 32))
        with open(os.path.join(self.folder, "IMG_1001.jpg"), "rb") as handle:
            before = handle.read()
        photo = self.take_in(self.sent_photo("IMG_1001.jpg", shade=(250, 240, 230)))
        self.approve(photo, ["Trips/Harbour"])
        result = self.import_now()
        self.assertEqual(1, result.changed, result)
        self.assertEqual(["IMG_1001 (2).jpg", "IMG_1001.jpg"], self.in_folder())
        with open(os.path.join(self.folder, "IMG_1001.jpg"), "rb") as handle:
            self.assertEqual(before, handle.read())
        self.assertEqual(os.path.join(self.folder, "IMG_1001 (2).jpg"),
                         photos.path_and_kind(self.vl.conn, result.details["imported"][photo])[0])


if __name__ == "__main__":
    unittest.main()
