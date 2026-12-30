"""The owner approves what a gathering's senders sent and imports it into the event folder (scenario F17; docs/plans/
event-gathering.md, F2): a photo and a video land in the folder with their approved tags, the photo's caption and the
name each was sent under, each with its provenance; the same file arriving twice at once is held once and is one
candidate, and one sent again after its import is not held again; a share that stops answering part way leaves the
rest approved and nothing half written; a folder renamed away is refused in one sentence, and an import cut off before
it was renamed carries on in it once the owner chooses it again, its copy adopted, never copied twice (cut off after
its write, by the stamp its write left in its row; a file edited meanwhile is another's, refused); a name taken gets a
suffix.
An import cut off at any step, two imports at once, a placed file gone, a share that misses one look and an index that
begins to cover the folder part way each end in one file at one name, never a second copy at `name (2)`; a name
Windows refuses is made one it takes, the name as sent kept. A held file a release left behind (held open by another
program, or a crash between the release's commit and its removal) is swept by the next release or the server's start,
with what was made of it; a file a candidate wants is never swept. A library in a home of its own, its folder held through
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
from test_file_journal import write_outside  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core import fields as core_fields, paths  # noqa: E402
from tagpup.files import containers, field_values, holding, in_place, names, shares, xmp_packet  # noqa: E402
from tagpup.services import gather_import, gatherings  # noqa: E402
from tagpup.store import gather, gather_imports, photos  # noqa: E402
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

    def import_now(self, indexing=None):
        with field_values.opened() as fields:
            return gatherings.save(self.vl.library, self.vl.home.data, self.gathering, fields, indexing=indexing)

    def cut_off(self, where, owner):
        """An import cut off (a crash, the app closed) where `owner.where` is called."""
        with mock.patch.object(owner, where, side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.import_now()

    def rows(self):
        """The rows of the event folder's photos, beside the row that holds it (photo_rows.hold)."""
        return photos.count_under(self.vl.conn, self.folder) - 1

    def provenance(self):
        return gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT photo_id, candidate_id FROM provenance ORDER BY id").fetchall())

    def candidate(self, candidate_id):
        return gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT status, imported_photo_id, held_name FROM candidates WHERE id = ?", (candidate_id,)).fetchone())

    def in_folder(self):
        return sorted(os.listdir(self.folder))

    def held(self):
        folder = gather_import.holding_folder(self.gather_path)
        return sorted(name for name in os.listdir(folder) if name != holding.PARTS)


class APhotoAndAVideoLandInTheEventFolder(AGathering):

    # A photo and a video landing with their tags, caption, sent name and provenance, the index owing each
    # its vector: the guest's whole journey, tests/test_an_event_gathered_from_every_source.py (I42).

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

    def test_one_sent_again_after_its_import_is_not_held_again(self):
        path = self.sent_photo("IMG_0611.jpg")
        photo = self.take_in(path)
        self.approve(photo)
        self.assertEqual(1, self.import_now().changed)
        with open(path, "rb") as handle:
            again = gather_import.take_in(self.gather_path, self.gathering, self.sender, "drop",
                                          io.BytesIO(handle.read()), "IMG_0611.jpg", at=AT)
        self.assertEqual((photo, False), (again.details["candidate"], again.details["new"]))
        self.assertEqual([], self.held(), "the file sent again is not held: its candidate wants it no more")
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


class AnImportCutOffIsCarriedOnAtItsName(AGathering):
    """A crash, or the app closed, at each step of placing; the next import ends it in one file at the sent name."""

    def assert_one_file(self, photo, name):
        self.assertEqual([name], self.in_folder())
        self.assertEqual(1, self.rows(), "one row of the photo")
        status, photo_id, _held = self.candidate(photo)
        self.assertEqual(gather.IMPORTED, status)
        self.assertEqual(os.path.join(self.folder, name), photos.path_and_kind(self.vl.conn, photo_id)[0])
        self.assertEqual([(photo_id, photo)], self.provenance())

    def test_a_crash_between_the_row_and_the_placed_record(self):
        photo = self.take_in(self.sent_photo("IMG_1101.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("placed", gather_imports)
        self.assertEqual((gather.APPROVED, None), self.candidate(photo)[:2])
        again = self.import_now()
        self.assertEqual(1, again.changed, again)
        self.assert_one_file(photo, "IMG_1101.jpg")

    def test_a_crash_after_the_rename_then_an_index_makes_the_row(self):
        photo = self.take_in(self.sent_photo("IMG_1102.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("ensure_row", photos)
        self.assertEqual(["IMG_1102.jpg"], self.in_folder())
        photo_rows.add_read(self.vl.conn, os.path.join(self.folder, "IMG_1102.jpg"), {})   # the watcher's index
        self.vl.conn.commit()
        again = self.import_now()
        self.assertEqual(1, again.changed, again)
        self.assert_one_file(photo, "IMG_1102.jpg")
        self.assertEqual(["Trips/Harbour"], photo_rows.read_whole([os.path.join(self.folder, "IMG_1102.jpg")])[0]["tags"])

    def test_a_copy_written_by_another_program_before_its_row_is_adopted(self):
        photo = self.take_in(self.sent_photo("IMG_1105.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("ensure_row", photos)
        write_outside(os.path.join(self.folder, "IMG_1105.jpg"), {"XMP:Title": "Edited meanwhile"})
        again = self.import_now()
        self.assertEqual(1, again.changed, again)
        self.assert_one_file(photo, "IMG_1105.jpg")

    def test_a_strangers_file_at_its_name_after_its_row_went_is_left_alone(self):
        photo = self.take_in(self.sent_photo("IMG_1106.jpg", shade=(10, 10, 10)))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("write_fields", gather_import.file_changes)
        target = os.path.join(self.folder, "IMG_1106.jpg")
        os.remove(target)
        photos.forget_photo(self.vl.library.path, target)   # sync took its row
        stranger = self.sent_photo("another camera.jpg", shade=(200, 50, 50))
        with open(stranger, "rb") as source, open(target, "wb") as out:   # another camera's IMG_1106.jpg
            before = source.read()
            out.write(before)
        again = self.import_now()
        self.assertEqual(1, again.changed, again)
        self.assertEqual(["IMG_1106 (2).jpg", "IMG_1106.jpg"], self.in_folder())
        with open(target, "rb") as handle:
            self.assertEqual(before, handle.read(), "the stranger's file is left as it was")
        self.assertEqual(os.path.join(self.folder, "IMG_1106 (2).jpg"),
                         photos.path_and_kind(self.vl.conn, again.details["imported"][photo])[0])

    def test_a_placed_file_gone_is_placed_again_at_its_name(self):
        photo = self.take_in(self.sent_photo("IMG_1103.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("write_fields", gather_import.file_changes)
        placed_as = self.candidate(photo)[1]
        self.assertIsNotNone(placed_as)
        os.remove(os.path.join(self.folder, "IMG_1103.jpg"))   # taken away outside TagPup before the import ended
        again = self.import_now()
        self.assertEqual({photo: placed_as}, again.details["imported"], again)
        self.assert_one_file(photo, "IMG_1103.jpg")

    def test_a_share_that_misses_one_look_is_never_taken_as_gone(self):
        photo = self.take_in(self.sent_photo("IMG_1104.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("write_fields", gather_import.file_changes)
        target, real_stamp, missed = os.path.join(self.folder, "IMG_1104.jpg"), shares.stamp_of, []

        def misses_once(path):
            if paths.key(path) == paths.key(target) and not missed:
                missed.append(path)
                return shares.UNANSWERED
            return real_stamp(path)
        with mock.patch.object(shares, "stamp_of", misses_once):
            blinked = self.import_now()
        self.assertEqual(0, blinked.changed, blinked)
        self.assertEqual([("candidate %d" % photo, gather_import.NOT_LOOKED_AT % "its share did not answer")],
                         blinked.errors)
        self.assertEqual([photo], blinked.details["not_imported"])
        self.assertEqual(gather.APPROVED, self.candidate(photo)[0])
        self.assertEqual(["IMG_1104.jpg"], self.in_folder(), "nothing copied again")
        again = self.import_now()
        self.assertEqual(1, again.changed, again)
        self.assert_one_file(photo, "IMG_1104.jpg")


class AWriteRefusedIsSavedAgainOnceItReads(AGathering):
    """#5314, as the owner met it: gathering 4's Save wrote 34 of 65, its Pixel motion photos that came through Google
    Photos (their extension's GUID in lowercase) refused by the reader, each placed in the folder and left approved, "to
    import again". Once the reader reads them, Save again writes each where it was placed: one file at one name, its
    row holding its fields, both its extension segments kept whole."""

    def test_a_save_refused_on_its_layout_is_placed_once_and_written_by_the_next_save(self):
        sent = corpus.of("google_photos_extended", self.sources, None)
        photo = self.take_in(sent, "PXL_20240714_154208.MP.jpg")
        self.approve(photo, ["Trips/Harbour"])
        joined = xmp_packet.joined

        def as_before(named, parts):   # the reader before #5314: a GUID in lowercase named no part
            if named is not None and named != named.upper():
                return containers.Refusal(xmp_packet.EXTENSION_NOT_WHOLE)
            return joined(named, parts)
        with mock.patch.object(xmp_packet, "joined", side_effect=as_before):
            refused = self.import_now()
        self.assertEqual((0, [("candidate %d" % photo, )]), (refused.changed, [each[:1] for each in refused.errors]))
        target = os.path.join(self.folder, "PXL_20240714_154208.MP.jpg")
        placed = photos.ensure_row(self.vl.conn, target)
        self.assertEqual((gather.APPROVED, placed), self.candidate(photo)[:2], "it stays approved, to import again")
        self.assertEqual(["PXL_20240714_154208.MP.jpg"], self.in_folder())

        again = self.import_now()
        self.assertEqual((1, []), (again.changed, again.errors), again)
        self.assertEqual(["PXL_20240714_154208.MP.jpg"], self.in_folder(), "no second copy")
        self.assertEqual((gather.IMPORTED, placed), self.candidate(photo)[:2])
        (tags, raw, taken), = self.vl.conn.execute("SELECT tags, raw_metadata, taken FROM photos WHERE id = ?",
                                                   (placed,)).fetchall()
        self.assertEqual((["Trips/Harbour"], "2024:07:14 15:42:08", "2024:07:14 15:42:08"),
                         (json.loads(tags), json.loads(raw).get("EXIF:DateTimeOriginal"), taken))
        _kind, layout, header = in_place.header_held(target)
        guids = {header[each.offset + 4 + len(containers.XMP_EXTENSION_HEAD):][:32]
                 for each in layout.of_kind("xmp-extension")}
        self.assertEqual((2, 1, True), (len(layout.of_kind("xmp-extension")), len(guids), guids.pop().islower()),
                         "its extension kept byte for byte, its GUID in lowercase")


class AStackKeptAndImported(AGathering):

    def test_its_duplicates_held_files_go_with_it(self):
        kept = self.take_in(self.sent_photo("IMG_1601.jpg", shade=(10, 20, 30)))
        other = gather.write(self.gather_path, lambda conn: gather.add_contributor(
            conn, self.gathering, "Ida Marsh", "drop", AT))
        with open(self.sent_photo("IMG_1602.jpg", shade=(12, 20, 30)), "rb") as handle:
            near = gather_import.take_in(self.gather_path, self.gathering, other, "drop", io.BytesIO(handle.read()),
                                         "IMG_1602.jpg", at=AT).details["candidate"]
        def found_a_duplicate(conn):   # as the duplicate check (F3) marks one: its status through set_status
            conn.execute("UPDATE candidates SET duplicate_of = ? WHERE id = ?", (kept, near))
            self.assertTrue(gather.set_status(conn, near, gather.DUPLICATE))
        gather.write(self.gather_path, found_a_duplicate)
        self.approve(kept)
        self.assertEqual(2, len(self.held()))
        self.assertEqual(1, self.import_now().changed)
        self.assertEqual([], self.held())


class TwoImportsAtOnce(AGathering):

    def test_one_file_one_row_one_provenance(self):
        photo = self.take_in(self.sent_photo("IMG_1201.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        both, real_approved, results = threading.Barrier(2), gather_imports.approved, []

        def read_together(conn, gathering_id):
            rows = real_approved(conn, gathering_id)
            both.wait(10)   # each has read the candidate approved and unplaced before either places it
            return rows

        def run():
            results.append(self.import_now())
        with mock.patch.object(gather_imports, "approved", read_together):
            imports = [threading.Thread(target=run) for _ in range(2)]
            for each in imports:
                each.start()
            for each in imports:
                each.join(60)
        self.assertEqual(2, len(results))
        self.assertEqual([0, 1], sorted(each.changed for each in results), [each.errors for each in results])
        self.assertEqual([[], []], [each.errors for each in results])
        self.assertEqual(["IMG_1201.jpg"], self.in_folder())
        self.assertEqual(1, self.rows())
        status, photo_id, _held = self.candidate(photo)
        self.assertEqual((gather.IMPORTED, [(photo_id, photo)]), (status, self.provenance()))
        self.assertEqual(["Trips/Harbour"], photo_rows.read_whole([os.path.join(self.folder, "IMG_1201.jpg")])[0]["tags"])


    def test_one_set_aside_while_it_is_copied_leaves_no_copy(self):
        photo = self.take_in(self.sent_photo("IMG_1202.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        real_copy = holding.copy_into

        def set_aside_meanwhile(folder, name, target, tag):
            real_copy(folder, name, target, tag)
            gather.write(self.gather_path, lambda conn: conn.execute(   # the review, while the copy ran
                "UPDATE candidates SET status = ? WHERE id = ?", (gather.REJECTED, photo)))
        with mock.patch.object(holding, "copy_into", set_aside_meanwhile):
            result = self.import_now()
        self.assertEqual((0, [("candidate %d" % photo, gather_import.SETTLED)]), (result.changed, result.skipped))
        self.assertEqual([], result.details["not_imported"])
        self.assertEqual([], self.in_folder(), "its own copy removed")
        self.assertEqual(0, self.rows())
        self.assertEqual((gather.REJECTED, None), self.candidate(photo)[:2])


class TheReviewCannotTakeBackOneBeingImported(AGathering):

    def test_a_placed_candidate_stays_approved_until_its_import_ends_it(self):
        photo = self.take_in(self.sent_photo("IMG_1501.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("write_fields", gather_import.file_changes)
        self.assertIsNotNone(self.candidate(photo)[1], "placed")
        for status in (gather.REJECTED, gather.PENDING, gather.DUPLICATE):
            self.assertFalse(gather.write(self.gather_path, lambda conn, status=status: gather.set_status(
                conn, photo, status)), status)
        self.assertEqual(gather.APPROVED, self.candidate(photo)[0])
        again = self.import_now()
        self.assertEqual(1, again.changed, again)
        self.assertEqual((gather.IMPORTED, ["IMG_1501.jpg"]), (self.candidate(photo)[0], self.in_folder()))

    def test_one_whose_copy_failed_is_set_aside_its_name_forgotten(self):
        photo = self.take_in(self.sent_photo("IMG_1503.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        with mock.patch.object(holding, "copy_into", side_effect=OSError(13, "Access is denied")):
            self.assertEqual(0, self.import_now().changed)
        self.assertEqual([], self.in_folder())
        self.assertTrue(gather.write(self.gather_path, lambda conn: gather.set_status(conn, photo, gather.REJECTED)))
        self.assertEqual((gather.REJECTED, None), gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT status, import_name FROM candidates WHERE id = ?", (photo,)).fetchone()))

    def test_one_not_yet_placed_is_set_aside_as_before(self):
        photo = self.take_in(self.sent_photo("IMG_1502.jpg"))
        self.approve(photo)
        self.assertTrue(gather.write(self.gather_path, lambda conn: gather.set_status(conn, photo, gather.REJECTED)))
        self.assertEqual(0, self.import_now().changed)
        self.assertEqual([], self.in_folder())


class AnIndexBeginsPartWay(AGathering):

    class Queue:
        """The library's index queue, as import_approved asks it: a job of the folder begins after `after` asks."""

        def __init__(self, after):
            self.after, self.asked = after, 0

        def covering(self, folder):
            self.asked += 1
            return {"status": "running", "message": "", "folder": folder} if self.asked > self.after else None

    def test_the_rest_stay_approved_and_nothing_is_written_under_it(self):
        first = self.take_in(self.sent_photo("IMG_1301.jpg", shade=(10, 20, 30)))
        second = self.take_in(self.sent_photo("IMG_1302.jpg", shade=(200, 20, 30)))
        for each in (first, second):
            self.approve(each, ["Trips/Harbour"])
        result = self.import_now(indexing=self.Queue(after=2))   # the refusal's ask and the first's pass
        self.assertEqual(0, result.changed, result)
        self.assertEqual(sorted([first, second]), sorted(result.details["not_imported"]))
        self.assertEqual({gather_import.INDEXED_NOW}, {why for _label, why in result.errors})
        self.assertEqual([gather.APPROVED, gather.APPROVED], [self.candidate(each)[0] for each in (first, second)])
        self.assertEqual([], photo_rows.read_whole([os.path.join(self.folder, "IMG_1301.jpg")])[0]["tags"],
                         "no field written while the index covers the folder")
        again = self.import_now(indexing=self.Queue(after=99))
        self.assertEqual(2, again.changed, again)
        self.assertEqual(["IMG_1301.jpg", "IMG_1302.jpg"], self.in_folder())


class ANameWindowsRefuses(AGathering):

    def test_a_long_name_is_cut_to_leave_room_for_a_write_and_a_number(self):
        sent = "Harbour day " * 30 + ".jpg"
        photo = self.take_in(self.sent_photo("long.jpg"), sent)
        name = gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT file_name FROM candidates WHERE id = ?", (photo,)).fetchone()[0])
        self.assertTrue(name.endswith(".jpg") and name.startswith("Harbour day"), name)
        self.assertLessEqual(len(name) + gather_import.NAME_ROOM, 255)

    def test_a_name_the_cut_makes_a_devices_is_given_its_underscore(self):
        photo = self.take_in(self.sent_photo("device.jpg"), "CON" + " " * 300 + ".jpg")
        self.assertEqual("CON_.jpg", gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT file_name FROM candidates WHERE id = ?", (photo,)).fetchone()[0]))

    def test_it_is_made_one_windows_takes_and_the_name_as_sent_is_kept(self):
        sent = {"Boats?.jpg": "Boats_.jpg", "Quay|West.jpg": "Quay_West.jpg", "IMG:1401.jpg": "IMG_1401.jpg",
                "CON.jpg": "CON_.jpg", "IMG_1402.jpg.": "IMG_1402.jpg",
                "COM¹.jpg": "COM¹_.jpg", "com².jpg": "com²_.jpg", "LPT³.jpg": "LPT³_.jpg",
                "COM0.jpg": "COM0_.jpg", "LPT0.jpg": "LPT0_.jpg",
                "CONIN$.jpg": "CONIN$_.jpg", "conout$.jpg": "conout$_.jpg"}
        ids = {}
        for n, name in enumerate(sent):
            ids[name] = self.take_in(self.sent_photo("source%d.jpg" % n, shade=(n * 20, 30, 60)), name)
            self.approve(ids[name])
        real_numbered, tried = names.numbered, []

        def numbered(name, n):
            tried.append(n)
            if n > 50:   # an import that finds no free name would ask for ever, under the lock of every write
                raise AssertionError("no free name after 50 numbers")
            return real_numbered(name, n)
        with mock.patch.object(gather_import.names, "numbered", numbered):
            result = self.import_now()
        self.assertEqual(len(sent), result.changed, result)
        self.assertEqual(sorted(sent.values()), self.in_folder())
        for name, safe in sent.items():
            self.assertEqual(name, gather.read(self.gather_path, lambda conn, cid=ids[name]: conn.execute(
                "SELECT original_name FROM candidates WHERE id = ?", (cid,)).fetchone()[0]))
            self.assertEqual(name, preserved(os.path.join(self.folder, safe)), "the name as sent is kept in the file")


class AHeldFileAReleaseLeftBehind(AGathering):

    # A rejected candidate still wants its held file (a reject is undone), so a release these tests make is of an
    # imported one: what no candidate wants any more.
    def reject(self, candidate_id):
        gather.write(self.gather_path, lambda conn: gather.set_status(conn, candidate_id, gather.IMPORTED, by_import=True))

    def test_one_held_open_at_its_release_is_removed_by_the_next_release(self):
        first = self.take_in(self.sent_photo("IMG_0910.jpg", shade=(10, 20, 30)))
        second = self.take_in(self.sent_photo("IMG_0911.jpg", shade=(200, 20, 30)))
        kept = self.take_in(self.sent_photo("IMG_0912.jpg", shade=(10, 200, 30)))
        folder = gather_import.holding_folder(self.gather_path)
        self.reject(first)
        with open(holding.path_of(folder, self.candidate(first)[2]), "rb"), \
                self.assertLogs("tagpup.services.gather_import", "WARNING") as said:
            # Held open by another program (a scanner, a preview): Windows removes no file a program has open.
            self.assertEqual(0, gather_import.release(self.gather_path, [self.candidate(first)[2]]))
        self.assertEqual([gather_import.STILL_READ % 1], [record.getMessage() for record in said.records])
        self.assertEqual(3, len(self.held()))

        self.reject(second)
        self.assertEqual(2, gather_import.release(self.gather_path, [self.candidate(second)[2]]), "its own and the one left before")
        self.assertEqual([self.candidate(kept)[2]], self.held())

    def test_one_left_by_a_crash_between_the_commit_and_its_removal_is_swept_as_the_server_starts(self):
        left = self.take_in(self.sent_photo("IMG_0913.jpg", shade=(10, 20, 30)))
        wanted = self.take_in(self.sent_photo("IMG_0914.jpg", shade=(200, 20, 30)))
        folder = gather_import.holding_folder(self.gather_path)
        name = self.candidate(left)[2]
        os.makedirs(os.path.join(folder, holding.MADE))
        holding.keep_made(holding.made_path(folder, name, holding.POSTER), b"a poster")
        self.reject(left)   # committed; the process ended before its release removed the file

        sweep = runtimes.sweep_holding()
        sweep.join(30)

        self.assertFalse(sweep.is_alive())
        self.assertEqual([self.candidate(wanted)[2]], [name for name in self.held() if name != holding.MADE])
        self.assertEqual([], os.listdir(os.path.join(folder, holding.MADE)), "what was made of it goes with it")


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

    def test_a_folder_named_and_gone_is_said_as_not_there_and_choose_the_folder_is_not_offered(self):
        photo = self.take_in(self.sent_photo("IMG_0902.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        named = os.path.join(self.vl.pictures, "2026-08-15")   # a suggested folder, or one Create folder made
        os.makedirs(named)
        photo_rows.hold(self.vl.conn, named)
        self.vl.conn.commit()
        os.rename(named, named + " (old)")
        with field_values.opened() as fields:
            result = gatherings.save(self.vl.library, self.vl.home.data, self.gathering, fields, folder=named)
        self.assertEqual(gather_import.NAMED_GONE % named, result.refused,
                         "the event folder is where it was: Choose the folder would point it at another")
        self.assertEqual((gather.APPROVED, None), self.candidate(photo)[:2])

    def renamed_and_chosen_again(self, indexed):
        """The event folder renamed in Explorer, added to the library (its file indexed, `indexed`, or not yet) and
        chosen for the gathering again (Choose the folder's one write, store.gather.point_at)."""
        renamed = self.folder + " (old)"
        os.rename(self.folder, renamed)
        self.folder = renamed
        photo_rows.hold(self.vl.conn, renamed)
        if indexed:
            for name in os.listdir(renamed):
                photo_rows.add_read(self.vl.conn, os.path.join(renamed, name), {})
        self.vl.conn.commit()
        row_folder = store_roots.to_row(self.vl.conn, renamed)
        self.assertEqual(1, gather.write(self.gather_path, lambda conn: gather.point_at(conn, self.gathering, row_folder, AT)))

    def assert_imported_once(self, photo, name):
        self.assertEqual([name], self.in_folder(), "one copy, the one the cut-off import made")
        status, photo_id, _held = self.candidate(photo)
        self.assertEqual(gather.IMPORTED, status)
        self.assertEqual(os.path.join(self.folder, name), photos.path_and_kind(self.vl.conn, photo_id)[0])
        self.assertEqual(["Trips/Harbour"], photo_rows.read_whole([os.path.join(self.folder, name)])[0]["tags"])
        self.assertEqual([(photo_id, photo)], self.provenance())

    def cut_off_between_its_copy_and_its_write_then_renamed(self, name, indexed):
        photo = self.take_in(self.sent_photo(name))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("write_fields", gather_import.file_changes)
        self.assertEqual([name], self.in_folder())
        self.renamed_and_chosen_again(indexed)
        again = self.import_now()
        self.assertEqual(1, again.changed, again)
        self.assert_imported_once(photo, name)

    def test_cut_off_between_its_copy_and_its_write_then_renamed_it_is_imported_once_in_the_folder_chosen(self):
        self.cut_off_between_its_copy_and_its_write_then_renamed("IMG_0911.jpg", indexed=False)

    def test_the_same_when_the_renamed_folder_was_indexed_before_the_import_again(self):
        self.cut_off_between_its_copy_and_its_write_then_renamed("IMG_0912.jpg", indexed=True)

    def test_cut_off_after_its_write_before_its_end_then_renamed_it_is_imported_once_in_the_folder_chosen(self):
        photo = self.take_in(self.sent_photo("IMG_0913.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("imported", gather_imports)
        placed_as = self.candidate(photo)[1]
        self.assertIsNotNone(photos.stamps_of(self.vl.conn, [os.path.join(self.folder, "IMG_0913.jpg")]).popitem()[1][2],
                             "the write left the file's stamp in its row")
        for indexed in (False, True):
            with self.subTest(indexed=indexed):
                if indexed:   # a second photo cut off alike, the renamed folder indexed before the import again
                    photo = self.take_in(self.sent_photo("IMG_0914.jpg", shade=(160, 40, 70)))
                    self.approve(photo, ["Trips/Harbour"])
                    self.cut_off("imported", gather_imports)
                else:
                    self.assertIsNotNone(placed_as)
                self.renamed_and_chosen_again(indexed)
                again = self.import_now()
                self.assertEqual(1, again.changed, again)
                name = "IMG_0914.jpg" if indexed else "IMG_0913.jpg"
                self.assertIn(name, self.in_folder())
                self.assertEqual(gather.IMPORTED, self.candidate(photo)[0])
                self.assertEqual(os.path.join(self.folder, name),
                                 photos.path_and_kind(self.vl.conn, self.candidate(photo)[1])[0])
        self.assertEqual(["IMG_0913.jpg", "IMG_0914.jpg"], self.in_folder(), "each once, never at a (2)")

    def test_cut_off_after_its_write_then_edited_and_renamed_it_is_refused_as_another_file(self):
        photo = self.take_in(self.sent_photo("IMG_0915.jpg"))
        self.approve(photo, ["Trips/Harbour"])
        self.cut_off("imported", gather_imports)
        write_outside(os.path.join(self.folder, "IMG_0915.jpg"), {"XMP:Title": "Edited meanwhile"})
        self.renamed_and_chosen_again(indexed=False)
        again = self.import_now()
        self.assertEqual((0, [("candidate %d" % photo, gather_import.NAME_HELD)]), (again.changed, again.errors))
        self.assertEqual(["IMG_0915.jpg"], self.in_folder(), "nothing copied beside it")
        self.assertEqual(gather.APPROVED, self.candidate(photo)[0])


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
