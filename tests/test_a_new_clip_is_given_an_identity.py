"""A new clip is given its identity by its folder's bake (DECISIONS 2026-11-28, A CLIP CARRIES AN IDENTITY;
docs/plans/clip-identity.md, stage K; scenario F3, beside the bake's): the owner adds clips and indexes their folder,
and runs no command.

What the owner lives through, each clip laid out as the live ones are (tests/corpus.py's captured headers, the bare
self-closing Description of 39 live clips, an Adobe packet, a free run after the XMP box, a camera's zeros after the
last box; every text fictional):
- each clip the index recorded this run whose row records no DocumentID is given one, `xmp.did:` as a photo's, by an
  in-place patch
  of its XMP (appended, grown at the end, or over its free run): its old bytes kept, its row holding the id and the
  stamp of the file written; one holding an id already is written nothing. An old clip of the folder the index did not
  record this run is written nothing (DECISIONS 2026-11-28, clips minted by the index: only those it recorded).
  History lists nothing, and no record is left; the line says "clips given an identity N, left N (layout), held N";
- a clip the patch does not place (a tail that is not zeros, two XMP boxes, no moov) is written nothing and counted
  left, every index; a clip another program holds open is counted held and written nothing, keeps no id through a bake
  that does not hand it (the next index of its folder, the clip unchanged, does not try it again), and is given it by a
  bake that hands it again;
- one run holding a clip whose boxes the patch does not place at its write (its mdat running to the end), one held open
  and one given its id after both in the same chunk: counted left, held and given by the type of the writer's refusal,
  the same when every error's sentence is reworded (#3516); a share that stops answering at a clip's write is counted
  not answered, never left or held;
- a second index gives none, and writes no clip;
- a share that does not answer the look at a clip's boxes ends the run, nothing written; a bake that hands it again
  gives it its id;
- a clip the index recorded and the owner deleted in Explorer before its folder's bake is counted gone (a sync's to
  remove), not failed, and the run goes on to give the folder's other clip its id;
- the index killed at each step of a clip's write: the next open settles it by its bytes, and the clip ends holding
  one id, in its file and its row;
- a clip given an id by another library's bake between this bake's plan and its write keeps that one, its row
  following;
- a user's later tag save edits the packet and keeps the id; a clip moved and renamed outside TagPup is paired by its
  id in sync;
- a clip of a folder holding no photo is given its id by the CLI's index of that folder (its folder is the bake's);
- Convert and Make smaller carry the id into the copy, and the row keeps it.
"""
import io
import os
import struct
import sys
import unittest
from unittest import mock

from click.testing import CliRunner

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import own_home  # noqa: E402
import photo_rows  # noqa: E402
import test_xmp_packet_edits_what_it_owns as shapes  # noqa: E402
from test_a_clip_converted import AnOldClipInTheLibrary, make_clip, make_mov  # noqa: E402
from test_a_clip_is_indexed_as_a_video import FIVE  # noqa: E402
from test_an_index_reads_the_next_photos_ahead import StandIns  # noqa: E402
from stand_in_models import NewFaces  # noqa: E402
from test_file_journal import Crash, crash_at  # noqa: E402

import tagpup_cli  # noqa: E402
from tagpup import config  # noqa: E402
from tagpup.core import fields, paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import containers, field_values, identity, in_place, segment_edits, video_frames  # noqa: E402
from tagpup.services import bake_after_index, baking, convert, file_changes, sync, tagging  # noqa: E402
from tagpup.services import faces as face_service  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db, file_journal, photos  # noqa: E402

DOCUMENT_ID = identity.DOCUMENT_ID_FIELD
DETECTOR = face_service.detector_of(NewFaces())
#: A clip as the live ones' headers lie (corpus.SHAPES): ftyp, moov, then mdat.
BASE = corpus.clip_of(corpus.ZERO_HEADERS)
MDAT = BASE[-72:]   # corpus.clip_of's mdat, 64 zero bytes
WRAPPED = (shapes.BEGIN + b"\n" + shapes.BARE + b" " * 200 + b"\n" + shapes.END)


def uuid_box(packet):
    return struct.pack(">I", 24 + len(packet)) + b"uuid" + containers.XMP_UUID + packet


def free_box(size):
    return struct.pack(">I", 8 + size) + b"free" + bytes(size)


#: {name: (bytes, given)}: each class of clip, and whether the bake gives it its identity. "no xmp", counted read-only
#: 2026-11-28 among the clips whose row records no id: photo_index 0 of 2,851 (the clip one-offs of 2026-11-09..14 gave
#: each an XMP), ridge-track 5 of 5, dance_school 0 of 4.
LAYOUTS = {
    "no xmp.mp4": (BASE, True),                                                  # ridge-track's 5: appended
    "bare description.mp4": (BASE + uuid_box(shapes.BARE), True),                # 39 live: grown at the end
    "free run.mp4": (BASE[:-72] + uuid_box(WRAPPED) + free_box(512) + MDAT, True),  # 31 live: over its run
    "camera zeros.mp4": (BASE + bytes(9556), True),                              # a Canon's padding: written over it
    # 0 live (C1 cut 1b, every live clip read): bytes after its last box that are no zeros: unreadable, its boxes
    # not all read (clip_fields.CUT), so its write's read refuses it and the bake counts it failed, nothing written.
    "tail.mp4": (BASE + b"\x00\x00\x00\x10\x01\x02\x03\x04" + bytes(8), False),
    "two xmp.mp4": (BASE + uuid_box(shapes.BARE) + uuid_box(shapes.BARE), False),  # TagPup's box beside ExifTool's
    "no moov.mp4": (BASE[:BASE.index(b"moov") - 4] + MDAT, False),
}


#: A clip whose mdat runs to the end of the file (size 0): its boxes are understood (clip_patch.understood), so the bake
#: plans its id, but no XMP box can be appended after it, so its write is refused (field_values.NotPatched).
TO_END = BASE[:-72] + struct.pack(">I", 0) + b"mdat" + bytes(64)


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


class ANewClipIsGivenAnIdentity(unittest.TestCase):

    def setUp(self):
        self.home = own_home.for_test(self, prefix="clip_identity_")
        self.db_path = self.home.library("quay.db")
        self.assertEqual(1, library_actions.create(self.db_path).changed)
        self.library = Library(self.db_path)
        self.folder = paths.stored(os.path.join(self.home.root, "Quay"))
        os.makedirs(self.folder)
        self.handed = {}

    def laid(self, name, data=None):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as handle:
            handle.write(LAYOUTS[name][0] if data is None else data)
        return path

    def recorded(self, *clip_paths, this_run=True):
        """Each of `clip_paths` recorded as the indexer reads it (Fields.whole, record_indexed), and handed to the bake as
        the CLI's index hands each clip it recorded (tagpup_cli._index_clips); not `this_run`, an earlier index's."""
        records = photo_rows.read_whole(list(clip_paths))

        def record(conn):
            for each in records:
                photo_rows.added(conn, each["path"])
                photos.record_indexed(conn, each["path"], each)
        db.write_with_connection(self.db_path, record)
        if this_run:
            self.handed.update({paths.key(each["path"]): ((each["mtime"], each["size"]), None, None) for each in records})

    def bake(self):
        with field_values.opened() as fields:
            return bake_after_index.bake_folders(self.library, fields, DETECTOR, [self.folder], dict(self.handed))

    def row_of(self, path):
        """(document_id, mtime, size) the clip's row holds."""
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            found = photos.stamps_of(conn, [path])[paths.key(path)]
            (held,) = photos.rows_of(conn, [path])[paths.key(path)][2:]
        finally:
            conn.close()
        return held, found[2], found[3]

    def photo_id(self, path):
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            return photos.rows_of(conn, [path])[paths.key(path)][0]
        finally:
            conn.close()

    def held_id(self, path):
        return fields.read_document_id(photo_rows.read_whole([path])[0]["raw_metadata"])

    def assertGiven(self, path, before):
        held = self.held_id(path)
        self.assertTrue(str(held).startswith("xmp.did:"), path)
        stat = os.stat(path)
        self.assertEqual((held, stat.st_size), (self.row_of(path)[0], self.row_of(path)[2]), "the row follows the file")
        self.assertTrue(photos.same_mtime(self.row_of(path)[1], stat.st_mtime), "the row's stamp follows the file")
        after = bytes_of(path)
        with open(path, "rb") as handle:
            (_, box), = containers.read(handle).xmp
        self.assertEqual(before[:min(box.offset, len(before))], after[:min(box.offset, len(before))],
                         "a byte before the XMP box moved")
        # Every other box the clip held (its mdat after a free run among them) is where it was, byte for byte.
        kept = [each for each in containers.read(io.BytesIO(before)).boxes
                if not each.is_xmp and each.type not in containers.FREE_TYPES]
        self.assertTrue(any(each.type == "mdat" for each in kept), "the clip's mdat was not found")
        self.assertEqual([before[each.offset:each.end] for each in kept], [after[each.offset:each.end] for each in kept],
                         "a box other than the XMP and its free run changed or moved")
        return held

    def assertNothingListed(self):
        listed = journal_service.history(self.library, limit=100)["changes"]
        self.assertEqual([], [entry for entry in listed if entry["operation"] == baking.INDEX_OPERATION])
        self.assertEqual([], file_journal.unfinished(self.db_path), "a mint left its record")

    def test_each_clip_class_is_given_its_identity_or_left_by_its_layout_and_a_second_index_gives_none(self):
        made = {name: self.laid(name) for name in LAYOUTS}
        premiere = self.laid("adobe.mp4", BASE + uuid_box(corpus.PREMIERE))   # 41 live: holds its own id
        self.recorded(premiere, *made.values())
        before = {name: bytes_of(path) for name, path in made.items()}
        adobe = bytes_of(premiere)

        baked = self.bake()

        self.assertEqual((4, 2, 0, 1), (baked.clips_given, baked.clips_left, baked.clips_held, baked.failed), baked)
        self.assertIn("clips given an identity 4, left 2 (layout), held 0", baked.said())
        given = {name: self.assertGiven(path, before[name]) for name, path in made.items() if LAYOUTS[name][1]}
        self.assertEqual(4, len(set(given.values())), "two clips given one id")
        for name, path in made.items():
            if not LAYOUTS[name][1]:
                self.assertEqual(before[name], bytes_of(path), "%s was written" % name)
                self.assertIsNone(self.row_of(path)[0])
        self.assertEqual((adobe, "xmp.did:7c2d0e4a"), (bytes_of(premiere), self.row_of(premiere)[0]))
        self.assertNothingListed()

        written = {name: bytes_of(path) for name, path in made.items()}
        again = self.bake()
        self.assertEqual((0, 2, 1), (again.clips_given, again.clips_left, again.failed), again)
        self.assertEqual(written, {name: bytes_of(path) for name, path in made.items()}, "a second index wrote a clip")

    def test_an_index_gives_only_the_clips_it_recorded(self):
        new = self.laid("no xmp.mp4")
        old = self.laid("bare description.mp4")
        self.recorded(old, this_run=False)   # an earlier index's, before a clip carried an identity
        self.recorded(new)
        before = bytes_of(old)

        baked = self.bake()

        self.assertEqual((1, 0), (baked.clips_given, baked.clips_left), baked)
        self.assertGiven(new, LAYOUTS["no xmp.mp4"][0])
        self.assertEqual((before, None), (bytes_of(old), self.row_of(old)[0]), "an index wrote a clip it did not record")

    @unittest.skipUnless(os.name == "nt", "a file open elsewhere is refused by Windows' sharing")
    def test_a_clip_another_program_holds_open_is_counted_held_written_nothing_and_given_its_id_by_a_bake_that_hands_it(self):
        path = self.laid("no xmp.mp4")
        self.recorded(path)
        with open(path, "rb"):
            baked = self.bake()
        self.assertEqual((0, 0, 1), (baked.clips_given, baked.clips_left, baked.clips_held), baked)
        self.assertEqual(LAYOUTS["no xmp.mp4"][0], bytes_of(path))
        self.assertIsNone(self.row_of(path)[0], "a clip not written was given an id in its row")
        handed, self.handed = self.handed, {}   # the next index of the folder: the clip unchanged, it records nothing
        later = self.bake()
        self.assertEqual((0, 0), (later.clips_given, later.clips_held), later)
        self.assertEqual((LAYOUTS["no xmp.mp4"][0], None), (bytes_of(path), self.row_of(path)[0]),
                         "a bake that did not hand the clip gave it an id")
        self.handed = handed   # a bake that hands it: an index after the file changed
        self.assertEqual(1, self.bake().clips_given)
        self.assertGiven(path, LAYOUTS["no xmp.mp4"][0])

    @unittest.skipUnless(os.name == "nt", "a file open elsewhere is refused by Windows' sharing")
    def test_a_clip_left_at_its_write_and_one_held_open_are_counted_by_their_refusal_not_by_its_sentence(self):
        held = self.laid("a held.mp4", BASE)
        to_end = self.laid("b to end.mp4", TO_END)
        given = self.laid("c given.mp4", BASE)
        self.recorded(held, to_end, given)
        failed = Result.fail

        def reworded(result, what, _error):   # a later wording of every sentence a write fails with
            failed(result, what, "TagPup left this one as it was.")
        with open(held, "rb"):
            baked = self.bake()
            # The given clip is written after both refusals in its chunk; its id kept, the next run does not try it.
            self.assertEqual((1, 1, 1, 0), (baked.clips_given, baked.clips_left, baked.clips_held, baked.failed), baked)
            self.assertIn("clips given an identity 1, left 1 (layout), held 1", baked.said())
            self.assertGiven(given, BASE)
            with mock.patch.object(Result, "fail", reworded):
                again = self.bake()
            self.assertEqual((0, 1, 1, 0), (again.clips_given, again.clips_left, again.clips_held, again.failed), again)
        self.assertEqual((BASE, TO_END), (bytes_of(held), bytes_of(to_end)), "a refused clip was written")
        self.assertEqual((None, None), (self.row_of(held)[0], self.row_of(to_end)[0]), "a refused clip's row holds an id")
        self.assertNothingListed()

    def test_a_share_that_stops_answering_at_a_clips_write_is_counted_not_answered_not_left_or_held(self):
        path = self.laid("no xmp.mp4")
        self.recorded(path)
        with mock.patch.object(in_place, "_opened_to_patch", side_effect=in_place.Away("asleep")):
            baked = self.bake()
        self.assertEqual((0, 0, 0, 1), (baked.clips_given, baked.clips_left, baked.clips_held, baked.not_answered), baked)
        self.assertTrue(baked.stalled, baked)
        self.assertEqual((LAYOUTS["no xmp.mp4"][0], None), (bytes_of(path), self.row_of(path)[0]))

    def test_a_share_that_does_not_answer_the_look_at_a_clip_ends_the_run_with_nothing_written_and_a_bake_that_hands_it_gives_it(self):
        path = self.laid("no xmp.mp4")
        self.recorded(path)
        with mock.patch.object(in_place, "layout_held", side_effect=in_place.Away("asleep")):
            baked = self.bake()
        self.assertEqual((True, 1, 0), (baked.stalled, baked.not_answered, baked.clips_given), baked)
        self.assertEqual(LAYOUTS["no xmp.mp4"][0], bytes_of(path))
        self.assertEqual(1, self.bake().clips_given, "a bake that hands it again gives it")

    def test_a_clip_deleted_outside_the_app_before_its_bake_is_counted_gone_not_failed_and_the_run_goes_on(self):
        gone = self.laid("a gone.mp4", BASE)
        kept = self.laid("b kept.mp4", BASE)
        self.recorded(gone, kept)
        os.remove(gone)   # deleted in Explorer between the index's record and its bake

        baked = self.bake()

        self.assertEqual((1, 0, 1, False), (baked.clips_gone, baked.failed, baked.clips_given, baked.stalled), baked)
        self.assertIn("1 clip(s) gone from their folder (a sync's to remove)", baked.said())
        self.assertGiven(kept, BASE)
        self.assertIsNone(self.row_of(gone)[0], "a gone clip's row was given an id")

    def test_a_kill_at_each_step_of_a_clips_write_is_settled_by_its_bytes_and_it_ends_with_one_id(self):
        for n, step in enumerate((file_changes.STEPS[1], file_changes.PATCH_SAVED, file_changes.STEPS[4])):
            with self.subTest(step=step):
                path = self.laid("no xmp.mp4")
                os.replace(path, os.path.join(self.folder, "kill %d.mp4" % n))
                path = os.path.join(self.folder, "kill %d.mp4" % n)
                self.recorded(path)
                with mock.patch.object(file_changes, "_reached", side_effect=crash_at(step)):
                    with self.assertRaises(Crash):
                        self.bake()
                with mock.patch.object(file_changes, "SCRATCH_STALE", 0):
                    file_changes.settle(self.library, field_values.opened())
                # Settled, with no bake after it: the settle's own write (the bake's, `minting`) gave the id.
                held = self.assertGiven(path, LAYOUTS["no xmp.mp4"][0])
                self.assertNothingListed()
                written = bytes_of(path)
                self.assertEqual(0, self.bake().clips_given)
                self.assertEqual((written, held), (bytes_of(path), self.held_id(path)))

    def test_a_clip_given_an_id_by_another_librarys_bake_since_the_plan_keeps_it_and_its_row_follows(self):
        path = self.laid("no xmp.mp4")
        self.recorded(path)
        real = bake_after_index._write

        def another_library_first(library, fields_, stored, to_bake, *args, **kwargs):
            in_place.patch_clip(path, lambda old: segment_edits.new_packet(old, {DOCUMENT_ID: ["xmp.did:another-bake"]}),
                                lambda _record, _before: None)
            return real(library, fields_, stored, to_bake, *args, **kwargs)
        with mock.patch.object(bake_after_index, "_write", side_effect=another_library_first):
            baked = self.bake()
        self.assertEqual(0, baked.clips_given, baked)
        self.assertEqual(("xmp.did:another-bake", "xmp.did:another-bake"), (self.held_id(path), self.row_of(path)[0]))

    def test_a_tag_save_keeps_the_id_and_a_clip_moved_and_renamed_outside_tagpup_is_paired_by_it(self):
        path = self.laid("bare description.mp4")
        self.recorded(path)
        self.bake()
        held = self.held_id(path)
        saved = file_changes.write_fields(self.library, "save", field_values.opened(), [path],
                                          list(tagging.KEYWORD_READ),
                                          tagging.keywords_planner(self.library, lambda _p, _h: (["Trips/Quay"], ())))
        self.assertEqual(1, saved.changed, saved.message())
        self.assertEqual(held, self.held_id(path), "a tag save dropped the clip's id")
        photo_id = self.photo_id(path)

        # Moved to another folder of the library and renamed there: neither name nor folder is the row's, so only the
        # id pairs it (relink_photos.pair).
        elsewhere = paths.stored(os.path.join(self.home.root, "Harbour"))
        os.makedirs(elsewhere)
        db.write_with_connection(self.db_path, lambda conn: photo_rows.hold(conn, elsewhere))
        moved = os.path.join(elsewhere, "harbour at dusk.mp4")
        os.replace(path, moved)
        with field_values.opened() as fields_:
            result = sync.sync(self.library, apply=True, fields=fields_)
        self.assertEqual(1, result.details["counts"]["moved"], result.details["counts"])
        self.assertEqual((photo_id, held), (self.photo_id(moved), self.row_of(moved)[0]))


class AFolderOfClipsIndexedByTheCli(unittest.TestCase):
    """ffmpeg stood in for at its seam (video_frames.frames), as tests/test_a_clip_is_indexed_as_a_video.py does."""

    def setUp(self):
        self.home = own_home.for_test(self, prefix="clip_identity_cli_")
        self.models = StandIns(self)
        self.db_path = self.home.library("slipway.db")
        self.assertEqual(1, library_actions.create(self.db_path).changed)
        self.folder = os.path.join(self.home.root, "Slipway")
        os.makedirs(self.folder)
        for patcher in (mock.patch.object(video_frames, "frames", lambda tools, path, count, *a, **k: video_frames.Frames(FIVE[:count], None)),
                        mock.patch.object(config, "ffmpeg_problem", return_value=None),
                        mock.patch.object(config, "locate_ffmpeg", return_value=config.Ffmpeg("ffmpeg", "ffprobe", None))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_clip_of_a_folder_with_no_photo_is_given_its_id_by_the_index_and_an_old_one_is_written_nothing(self):
        old = os.path.join(self.folder, "slipway.mp4")
        with open(old, "wb") as handle:
            handle.write(BASE)
        with mock.patch.object(bake_after_index, "_give_clips"):   # an index from before a clip carried an identity
            result = CliRunner().invoke(tagpup_cli.cli, ["--db", self.db_path, "index", self.folder])
        self.assertEqual(0, result.exit_code, result.output)
        path = os.path.join(self.folder, "launch.mp4")
        with open(path, "wb") as handle:
            handle.write(BASE)
        result = CliRunner().invoke(tagpup_cli.cli, ["--db", self.db_path, "index", self.folder])
        self.assertEqual(0, result.exit_code, result.output)
        self.assertIn("clips given an identity 1, left 0 (layout), held 0", " ".join(result.output.split()))
        self.assertEqual(BASE, bytes_of(old), "the index wrote a clip it did not record")
        held = fields.read_document_id(photo_rows.read_whole([path])[0]["raw_metadata"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            self.assertEqual(held, photos.rows_of(conn, [path])[paths.key(path)][2])
        finally:
            conn.close()
        self.assertTrue(str(held).startswith("xmp.did:"))


class ConvertAndMakeSmallerKeepTheId(AnOldClipInTheLibrary):

    def test_the_copy_holds_the_clips_id_and_its_row_keeps_it(self):
        for name, reason in (("dock.mp4", convert.OLD_FORMAT), ("harbour.mov", convert.SMALLER)):
            with self.subTest(name):
                path = os.path.join(self.folder, name)
                path = make_mov(path, 0) if name.endswith(".mov") else make_clip(path, "Gulls")
                photo_id = self.index(path)[0]
                stamp, = self.vl.rows("SELECT mtime, size FROM photos WHERE id = ?", photo_id)
                with field_values.opened() as fields_:   # the bake of the index that recorded the clip
                    baked = bake_after_index.bake_folders(self.vl.library, fields_, DETECTOR,
                                                          [paths.stored(self.folder)],
                                                          {paths.key(path): (tuple(stamp), None, None)})
                self.assertEqual(1, baked.clips_given, baked)
                held = fields.read_document_id(self.held(path, DOCUMENT_ID))
                result = self.convert(path, reason=reason)
                self.assertEqual((1, True), (result.changed, result.ok), result.message())
                target = result.details["path"]
                self.assertEqual(held, fields.read_document_id(self.held(target, DOCUMENT_ID)), "the copy lost the id")
                (row_id,), = self.vl.rows("SELECT document_id FROM photos WHERE id = ?", photo_id)
                self.assertEqual(held, row_id)


if __name__ == "__main__":
    unittest.main()
