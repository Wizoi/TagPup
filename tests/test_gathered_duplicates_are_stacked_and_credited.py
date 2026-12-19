"""Gathered duplicates are stacked and their senders credited (tagpup.services.gather_duplicates; docs/plans/
event-gathering.md, F3; the keep rule, owner 2026-12-15).

What the owner lives through as the sources send in an event's photos: two guests send one photo, one at full size and
one compressed by a messenger, in either order: the two are stacked, the larger first, and both wait for the owner's
review, each with its own; two frames of a burst from one sender are stacked the same way, neither lost; the same file
sent twice is one candidate; a Google pick of a photo the library has already is
never imported again and its sender is added to the photo's provenance, once; two shots a second apart that are
different pictures stay two; the same Google item picked again in a later session is not fetched again; two arrivals
settled in either order make one stack; a library that cannot be read stops the check before anything is written.

The pictures are real decodes (made here with Pillow and decoded by images.opened, as the holding area's are); the
library's photo is a row as a whole index leaves it (photo_rows.add_indexed: its fingerprint from its decode). Each test
runs in a home of its own. Fictional names only.
"""
import hashlib
import io
import os
import sqlite3
import sys
import unittest
from unittest import mock

from PIL import Image, ImageDraw

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import photo_rows  # noqa: E402
from test_gathered_files_imported_into_the_event_folder import AGathering  # noqa: E402
from view_library import make_jpeg  # noqa: E402

from tagpup.files import images  # noqa: E402
from tagpup.services import gather_duplicates as duplicates  # noqa: E402
from tagpup.services import gather_import  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db, gather, gather_imports, gather_review  # noqa: E402
from tagpup.store import gather_duplicates as gather_duplicates_store  # noqa: E402

AT = "2026-12-15T09:30:00Z"
LIBRARY = "photo_index.db"
FOLDER = "@Pictures/2026/2026-11-22 Harbour picnic"
ADMIN = 1
TAKEN_AT = "2026-11-22T20:04:05Z"
TAKEN = "2026:11:22 15:04:05"


def a_scene(seed, size=(1200, 900)):
    """A picture with structure, different for each `seed`: what a camera's frame is to a difference hash."""
    img = Image.new("RGB", size, (30 + seed * 40 % 200, 90, 160))
    draw = ImageDraw.Draw(img)
    width, height = size
    for n in range(6):
        x = (seed * 97 + n * 173) % width
        y = (seed * 61 + n * 131) % height
        draw.ellipse((x, y, x + width // 4, y + height // 3), fill=((seed * 50 + n * 40) % 255, (n * 70) % 255, 40))
    draw.rectangle((0, height * 2 // 3, width, height), fill=(200 - seed * 30 % 150, 180, 120))
    return img


class Gathering(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="gather_dups_")
        self.path = gather.file_in(self.home.data)
        self.holding = os.path.join(self.home.root, "holding")
        os.makedirs(self.holding)
        self.decoded = []
        self.gathering = gather.write(self.path, lambda conn: gather.add_gathering(
            conn, LIBRARY, FOLDER, "2026-11-22T14:00:00Z", "2026-11-22T23:00:00Z", "America/Toronto",
            ("drop", "google_picker"), ADMIN, AT))

    def sender(self, name, source="drop", gathering=None, person_id=None):
        return gather.write(self.path, lambda conn: gather.add_contributor(
            conn, gathering or self.gathering, name, source, AT, person_id=person_id))

    def held(self, img, name, size=None, quality=92, comment=b""):
        """A file in the holding area of `img` (made `size` and saved at `quality`): its name, SHA-256 and bytes."""
        if size is not None:
            img = img.resize(size)
        path = os.path.join(self.holding, name)
        img.save(path, "JPEG", quality=quality, comment=comment)
        with open(path, "rb") as handle:
            data = handle.read()
        return name, hashlib.sha256(data).hexdigest(), len(data)

    def picture_of(self, held):
        """{candidate id: Picture, or None for a file that does not decode} of held files, decoded as the holding
        area's are."""
        self.decoded.extend(held)
        found = {}
        for candidate_id, name in held.items():
            try:
                img = images.opened(os.path.join(self.holding, name), upright=True)
            except OSError:   # Pillow's for a file cut short or not a picture
                found[candidate_id] = None
                continue
            found[candidate_id] = duplicates.picture(img)
        return found

    def arrive(self, sender, held, source="drop", remote_id=None, account_id=0, taken_at=TAKEN_AT, gathering=None,
               library_photo=None, kind="photo"):
        """A file a source sent: added as a source adds it, then settled. (candidate id, Verdict, Resolved)."""
        name, sha256, size = held
        candidate_id = gather.write(self.path, lambda conn: gather.add_candidate(
            conn, gathering or self.gathering, sender, source, name, sha256, size, kind, AT, remote_id=remote_id,
            account_id=account_id, taken_at=taken_at))
        its_picture = self.picture_of({candidate_id: name})[candidate_id]
        verdict, resolved = duplicates.settle(self.path, candidate_id, its_picture, library_photo, self.picture_of)
        return candidate_id, verdict, resolved

    def cut_short(self, name, img):
        """A held file a sender's upload cut short: the first 600 bytes of a JPEG of `img`."""
        whole_name, _, _ = self.held(img, "whole_" + name)
        with open(os.path.join(self.holding, whole_name), "rb") as handle:
            data = handle.read(600)
        with open(os.path.join(self.holding, name), "wb") as handle:
            handle.write(data)
        return name, hashlib.sha256(data).hexdigest(), len(data)

    def a_clip(self, name):
        """A held clip: bytes Pillow does not decode (a frame of it is Media's, F8)."""
        data = b"\x00\x00\x00\x18ftypmp42" + name.encode() * 40
        with open(os.path.join(self.holding, name), "wb") as handle:
            handle.write(data)
        return name, hashlib.sha256(data).hexdigest(), len(data)

    def candidate_sender(self, candidate_id):
        return gather.read(self.path, lambda cur: cur.execute(
            "SELECT contributor_id FROM candidates WHERE id = ?", (candidate_id,)).fetchone()[0])

    def candidate(self, candidate_id):
        return gather.read(self.path, lambda cur: cur.execute(
            "SELECT status, duplicate_of, duplicate_of_photo_id, tags, caption, stack FROM candidates WHERE id = ?",
            (candidate_id,)).fetchone())

    def senders(self, kept_id):
        return [(sender.contributor_id, sender.photographer)
                for sender in gather.read(self.path, lambda cur: duplicates.senders(cur, kept_id))]

    def provenance(self, photo_id):
        return gather.read(self.path, lambda cur: cur.execute(
            "SELECT contributor_id, photographer FROM provenance WHERE library = ? AND photo_id = ?"
            " ORDER BY id", (LIBRARY, photo_id)).fetchall())


class TwoGuestsSendOnePhoto(Gathering):
    def test_the_two_are_stacked_the_full_size_one_first_in_either_order(self):
        for first_full in (True, False):
            with self.subTest(full_size_first=first_full):
                scene = a_scene(3 if first_full else 4)
                tag = "a" if first_full else "b"
                full = self.held(scene, "full_%s.jpg" % tag)
                small = self.held(scene, "small_%s.jpg" % tag, size=(600, 450), quality=50)
                full_sender, small_sender = self.sender("Marisol Venn"), self.sender("Theo Brannock")
                order = [(full_sender, full), (small_sender, small)]
                if not first_full:
                    order.reverse()
                (first_id, first, _), (second_id, verdict, resolved) = [self.arrive(*arrival) for arrival in order]
                full_id, small_id = (first_id, second_id) if first_full else (second_id, first_id)
                self.assertEqual(duplicates.NEW, first.kind)
                self.assertEqual(duplicates.NEAR, verdict.kind)
                self.assertEqual((None, (), 0), resolved[:3], "nothing marked a duplicate, nobody credited")
                self.assertEqual({full_id, small_id}, set(resolved.stacked))
                for candidate_id in (full_id, small_id):
                    self.assertEqual((gather.PENDING, full_id), self.candidate(candidate_id)[::5],
                                     "both wait for review, stacked under the larger")

    def test_each_copy_keeps_the_owners_review_of_it(self):
        scene = a_scene(5)
        small_id, _, _ = self.arrive(self.sender("Theo Brannock"), self.held(scene, "small.jpg", (600, 450), 50))
        gather.write(self.path, lambda conn: conn.execute(
            "UPDATE candidates SET status = ?, tags = ?, caption = ? WHERE id = ?",
            (gather.APPROVED, '["Events/Harbour picnic"]', "The boats at noon", small_id)))
        full_id, _, resolved = self.arrive(self.sender("Marisol Venn"), self.held(scene, "full.jpg"))
        self.assertEqual({full_id, small_id}, set(resolved.stacked))
        self.assertEqual((gather.APPROVED, None, None, '["Events/Harbour picnic"]', "The boats at noon", full_id),
                         self.candidate(small_id))
        self.assertEqual((gather.PENDING, None, None, None, None, full_id), self.candidate(full_id))

    def test_the_same_file_sent_twice_is_one_candidate_each_person_listed_once(self):
        scene = a_scene(7)
        marisol = self.sender("Marisol Venn", person_id=7)
        first_id, _, _ = self.arrive(marisol, self.held(scene, "one.jpg"))
        again_id, verdict, resolved = self.arrive(self.sender("Theo Brannock"), self.held(scene, "one.jpg"))
        self.assertEqual((duplicates.SAME_FILE, (first_id,)), verdict[:2])
        self.assertEqual((first_id, (again_id,), 0, ()), tuple(resolved))
        self.arrive(self.sender("Marisol Venn", "google_picker", person_id=7), self.held(scene, "one.jpg"),
                    source="google_picker", remote_id="media-3", account_id=2)
        self.assertEqual([marisol, self.candidate_sender(again_id)], [who for who, _ in self.senders(first_id)],
                         "Marisol by the drop link and from Google is one sender")

    def test_the_kept_copy_keeps_its_own_review_or_takes_the_duplicates(self):
        for kept_reviewed in (True, False):
            with self.subTest(kept_reviewed=kept_reviewed):
                scene = a_scene(20 if kept_reviewed else 21)
                name = "one_%d.jpg" % kept_reviewed
                first_id, _, _ = self.arrive(self.sender("Marisol Venn"), self.held(scene, name))
                held_name, sha256, size = self.held(scene, name)
                theo = self.sender("Theo Brannock")

                def reviewed_before_its_settle(conn):   # a stop between its arrival and its settle
                    if kept_reviewed:
                        conn.execute("UPDATE candidates SET tags = ? WHERE id = ?", ('["Events/Harbour picnic"]',
                                                                                     first_id))
                    again = gather.add_candidate(conn, self.gathering, theo, "drop", held_name, sha256, size, "photo",
                                                 AT, taken_at=TAKEN_AT)
                    conn.execute("UPDATE candidates SET tags = ?, caption = ? WHERE id = ?",
                                 ('["Events/Regatta"]', "The far boat", again))
                    return again
                again_id = gather.write(self.path, reviewed_before_its_settle)
                duplicates.settle(self.path, again_id, self.picture_of({again_id: held_name})[again_id], None,
                                  self.picture_of)
                expected = ('["Events/Harbour picnic"]', None) if kept_reviewed else ('["Events/Regatta"]',
                                                                                       "The far boat")
                self.assertEqual((gather.PENDING,) + expected, self.candidate(first_id)[:1] + self.candidate(first_id)[3:5])
                self.assertEqual((gather.DUPLICATE, first_id), self.candidate(again_id)[:2])


class ABurstFromOneSender(Gathering):
    def test_two_frames_of_one_scene_both_wait_for_review_stacked(self):
        scene = a_scene(16)
        frame = Image.new("RGB", scene.size, scene.getpixel((0, 0)))
        frame.paste(scene, (9, 5))   # the camera moved a little between the two
        marisol = self.sender("Marisol Venn")
        first_id, _, _ = self.arrive(marisol, self.held(scene, "IMG_0101.jpg"))
        second_id, verdict, resolved = self.arrive(marisol, self.held(frame, "IMG_0102.jpg"),
                                                   taken_at="2026-11-22T20:04:06Z")
        self.assertEqual(duplicates.NEAR, verdict.kind, "alike as a compressed copy is")
        self.assertEqual((), resolved.duplicates)
        top = self.candidate(first_id)[5]
        self.assertIn(top, (first_id, second_id))
        self.assertEqual([(gather.PENDING, None, top)] * 2,
                         [self.candidate(n)[:2] + self.candidate(n)[5:] for n in (first_id, second_id)],
                         "neither frame lost: both pending, one stack")


class AGooglePickOfAPhotoInTheLibrary(Gathering):
    def setUp(self):
        super().setUp()
        self.library_path = self.home.library(LIBRARY)
        library_actions.create(self.library_path)
        folder = os.path.join(self.home.root, "Pictures", "2026-11-22 Harbour picnic")
        os.makedirs(folder)
        self.scene = a_scene(8)
        photo_path = os.path.join(folder, "IMG_2201.jpg")
        self.scene.save(photo_path, "JPEG", quality=90)
        conn = db.connect(self.library_path)
        try:
            self.photo_id = photo_rows.add_indexed(conn, photo_path, {"EXIF:DateTimeOriginal": TAKEN})
            conn.commit()
        finally:
            conn.close()

    def pick(self, sender, name, remote_id, account_id, comment=b"picked"):
        """A Google pick: the same picture as the library's file, its bytes not (the service drops a field)."""
        held = self.held(self.scene, name, quality=90, comment=comment)
        img = images.opened(os.path.join(self.holding, name), upright=True)
        found = duplicates.in_library(self.library_path, duplicates.picture(img).fingerprint, TAKEN)
        return self.arrive(sender, held, source="google_picker", remote_id=remote_id, account_id=account_id,
                           library_photo=found)

    def test_it_is_never_imported_again_and_its_sender_is_credited_once(self):
        marisol = self.sender("Marisol Venn", "google_picker")
        candidate_id, verdict, resolved = self.pick(marisol, "pick.jpg", "media-1", 3)
        self.assertEqual((duplicates.IN_LIBRARY, self.photo_id), (verdict.kind, verdict.photo))
        self.assertEqual((None, (candidate_id,), 1, ()), tuple(resolved))
        self.assertEqual((gather.DUPLICATE, None, self.photo_id), self.candidate(candidate_id)[:3])
        self.assertEqual([(marisol, 0)], self.provenance(self.photo_id))
        self.assertEqual([], gather.read(self.path, lambda cur: gather.queue(cur, self.gathering)),
                         "nothing of it waits for review")

        theo = self.sender("Theo Brannock", "google_picker")
        _, _, by_theo = self.pick(theo, "pick_theo.jpg", "media-9", 5)
        _, again, by_marisol = self.pick(marisol, "pick_again.jpg", "media-2", 3, comment=b"again")
        on_her_phone = self.sender("Marisol Venn", person_id=7)
        gather.write(self.path, lambda conn: conn.execute("UPDATE contributors SET person_id = 7 WHERE id = ?",
                                                          (marisol,)))
        _, _, by_her_phone = self.pick(on_her_phone, "drop_again.jpg", None, 0, comment=b"again")
        self.assertEqual(1, by_theo.credited)
        self.assertEqual((duplicates.IN_LIBRARY, 0, 0), (again.kind, by_marisol.credited, by_her_phone.credited),
                         "a person is credited once, by any source")
        ines = self.sender("Ines Okafor")
        _, _, by_ines = self.pick(ines, "drop_ines.jpg", None, 0, comment=b"again")
        self.assertEqual([(marisol, 0), (theo, 0), (ines, 0)], self.provenance(self.photo_id),
                         "the library's photo, whichever earlier copy these bytes match")

    def test_a_library_that_cannot_be_read_stops_the_check(self):
        name, _, _ = self.held(self.scene, "pick.jpg")
        img = images.opened(os.path.join(self.holding, name), upright=True)
        with self.assertRaises(sqlite3.OperationalError):
            duplicates.in_library(self.home.library("gone.db"), images.fingerprint(img), TAKEN)


class ImportedGathering(AGathering):
    """The import of F2 (gather_import), in a library of its own: what it leaves is what the check meets next."""

    def picture_of(self, held):
        self.decoded = getattr(self, "decoded", []) + list(held)
        folder = gather_import.holding_folder(self.gather_path)
        return {candidate_id: duplicates.picture(images.opened(os.path.join(folder, name), upright=True))
                for candidate_id, name in held.items()}

    def send(self, contributor, path, source="drop", remote_id=None, library_photo=None):
        with open(path, "rb") as handle:
            taken = gather_import.take_in(self.gather_path, self.gathering, contributor, source,
                                          io.BytesIO(handle.read()), os.path.basename(path), remote_id=remote_id,
                                          account_id=0, taken_at=TAKEN_AT, at=AT)
        candidate_id = taken.details["candidate"]
        held_name = gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT held_name FROM candidates WHERE id = ?", (candidate_id,)).fetchone()[0])
        return candidate_id, duplicates.settle(self.gather_path, candidate_id,
                                               self.picture_of({candidate_id: held_name})[candidate_id],
                                               library_photo, self.picture_of)


class AStackImported(ImportedGathering):
    def test_each_person_is_credited_once_and_a_later_copy_is_stacked_with_it(self):
        def contributor(name, source, person_id=None):
            return gather.write(self.gather_path, lambda conn: gather.add_contributor(
                conn, self.gathering, name, source, AT, person_id=person_id))
        ida, ida_on_google = contributor("Ida Marsh", "drop", 9), contributor("Ida Marsh", "google_picker", 9)
        photo = make_jpeg(os.path.join(self.sources, "IMG_1701.jpg"), shade=(40, 90, 150), size=(64, 48))
        kept_id, _ = self.send(ida, photo)
        _, (by_google, _) = self.send(ida_on_google, photo, "google_picker", "media-4")
        _, (by_wren, _) = self.send(self.sender, photo)
        self.assertEqual([duplicates.SAME_FILE] * 2, [by_google.kind, by_wren.kind])
        self.approve(kept_id)
        self.assertEqual(1, self.import_now().changed)
        photo_id = self.candidate(kept_id)[1]
        credited = gather.read(self.gather_path, lambda conn: gather_imports.provenance_of(
            conn, self.vl.library.file_key, photo_id))
        self.assertEqual([(ida, 1), (self.sender, 0)], [(who, photographer) for who, _s, _n, photographer in credited],
                         "Ida by the drop link and from Google is one sender")

        self.decoded = []
        smaller = make_jpeg(os.path.join(self.sources, "IMG_1701 small.jpg"), shade=(40, 90, 150), size=(32, 24))
        copy_id, (verdict, resolved) = self.send(contributor("Ines Okafor", "drop"), smaller)
        self.assertEqual([copy_id], self.decoded, "no held file the import released is read")
        self.assertEqual((duplicates.NEAR, (), 0), (verdict.kind, resolved.duplicates, resolved.credited))
        self.assertEqual((gather.PENDING, kept_id), gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT status, stack FROM candidates WHERE id = ?", (copy_id,)).fetchone()), "the owner decides on it")
        self.assertEqual(credited, gather.read(self.gather_path, lambda conn: gather_imports.provenance_of(
            conn, self.vl.library.file_key, photo_id)), "nothing in the library replaced")


class ACopyTaggedWhileItsKeptOneIsImported(ImportedGathering):
    def test_the_approved_one_takes_no_review_its_import_did_not_read(self):
        photo = make_jpeg(os.path.join(self.sources, "IMG_1701.jpg"), shade=(40, 90, 150), size=(64, 48))
        kept_id, _ = self.send(self.sender, photo)
        ines = gather.write(self.gather_path, lambda conn: gather.add_contributor(
            conn, self.gathering, "Ines Okafor", "drop", AT))
        with open(photo, "rb") as handle:   # the copy arrives, its settle cut off; the owner tags it while pending
            copy_id = gather_import.take_in(self.gather_path, self.gathering, ines, "drop", io.BytesIO(handle.read()),
                                            "copy.jpg", taken_at=TAKEN_AT, at=AT).details["candidate"]
        gather.write(self.gather_path, lambda conn: conn.execute(
            "UPDATE candidates SET tags = ? WHERE id = ?", ('["Events/Regatta"]', copy_id)))
        self.approve(kept_id)   # approved untagged
        gather.write(self.gather_path, lambda conn: conn.execute(
            "UPDATE candidates SET tags = NULL WHERE id = ?", (kept_id,)))
        held_name = gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT held_name FROM candidates WHERE id = ?", (copy_id,)).fetchone()[0])
        place = gather_import._place

        def settled_meanwhile(*args, **kwargs):   # the pending ones settled again while this import begins
            duplicates.settle(self.gather_path, copy_id, self.picture_of({copy_id: held_name})[copy_id], None,
                              self.picture_of)
            return place(*args, **kwargs)
        with mock.patch.object(gather_import, "_place", settled_meanwhile):
            self.assertEqual(1, self.import_now().changed)
        self.assertEqual((gather.IMPORTED, None), gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT status, tags FROM candidates WHERE id = ?", (kept_id,)).fetchone()),
            "the row says what its import wrote into the file")


class ACopyCreditedBeforeTheImportEnds(ImportedGathering):
    def test_its_sender_is_one_person_on_the_photo_the_photographer(self):
        ida = gather.write(self.gather_path, lambda conn: gather.add_contributor(
            conn, self.gathering, "Ida Marsh", "drop", AT, person_id=9))
        ida_on_google = gather.write(self.gather_path, lambda conn: gather.add_contributor(
            conn, self.gathering, "Ida Marsh", "google_picker", AT, person_id=9))
        photo = make_jpeg(os.path.join(self.sources, "IMG_1701.jpg"), shade=(40, 90, 150), size=(64, 48))
        kept_id, _ = self.send(ida, photo)
        self.approve(kept_id)
        self.cut_off("_ended", gather_import)   # placed and written; its end cut off
        photo_id = self.candidate(kept_id)[1]
        _, (verdict, resolved) = self.send(ida_on_google, photo, "google_picker", "media-1", library_photo=photo_id)
        self.assertEqual((duplicates.IN_LIBRARY, 1), (verdict.kind, resolved.credited))
        self.assertEqual(1, self.import_now().changed)
        credited = gather.read(self.gather_path, lambda conn: gather_imports.provenance_of(
            conn, self.vl.library.file_key, photo_id))
        self.assertEqual([(ida, "drop", 1)], [(who, source, photographer) for who, source, _n, photographer in credited])


class TwoShotsASecondApart(Gathering):
    def test_different_pictures_do_not_stack(self):
        marisol = self.sender("Marisol Venn")
        first_id, _, _ = self.arrive(marisol, self.held(a_scene(1), "IMG_0001.jpg"))
        second_id, verdict, resolved = self.arrive(marisol, self.held(a_scene(2), "IMG_0002.jpg"),
                                                   taken_at="2026-11-22T20:04:06Z")
        self.assertIn(first_id, self.decoded, "the earlier shot was looked at")
        self.assertEqual((duplicates.NEW, (None, (), 0, ())), (verdict.kind, tuple(resolved)))
        self.assertEqual([gather.PENDING, gather.PENDING], [self.candidate(n)[0] for n in (first_id, second_id)])

    def test_a_burst_frame_a_few_seconds_apart_is_a_near_match_and_one_far_apart_is_not(self):
        scene = a_scene(9)
        first_id, _, _ = self.arrive(self.sender("Marisol Venn"), self.held(scene, "full.jpg"))
        for name, taken_at, kind in (("selfie.jpg", "2026-11-22T20:04:08Z", duplicates.NEAR),   # the 2.35 s pair, seconds kept
                                     ("burst.jpg", "2026-11-22T20:04:10Z", duplicates.NEAR),
                                     ("later.jpg", "2026-11-22T20:04:30Z", duplicates.NEW)):
            with self.subTest(name):
                _, verdict, _ = self.arrive(self.sender("Theo Brannock"), self.held(scene, name, (4 * (150 + ord(name[0])), 3 * (150 + ord(name[0]))), 50),
                                            taken_at=taken_at)
                self.assertEqual(kind, verdict.kind)
                if kind == duplicates.NEAR:
                    self.assertIn(first_id, verdict.candidates, "shown as a pair with the first, neither hidden")


class TheSameItemPickedAgainLater(Gathering):
    def test_it_is_seen_before_it_is_fetched(self):
        marisol = self.sender("Marisol Venn", "google_picker")
        first_id, _, _ = self.arrive(marisol, self.held(a_scene(10), "pick.jpg"), source="google_picker",
                                     remote_id="media-7", account_id=3)

        def seen(account_id=3, library_key=LIBRARY):
            return gather.read(self.path, lambda cur: getattr(duplicates.seen(
                cur, library_key, "google_picker", account_id, "media-7"), "candidate_id", None))
        self.assertEqual(first_id, seen(), "a later session of the gathering: not fetched again")
        later = gather.write(self.path, lambda conn: gather.add_gathering(
            conn, LIBRARY, "@Pictures/2026/2026-11-23 Brunch", "2026-11-23T14:00:00Z", "2026-11-23T20:00:00Z",
            "America/Toronto", ("google_picker",), ADMIN, AT))
        self.assertNotEqual(self.gathering, later)
        self.assertEqual(first_id, seen(), "nor in another gathering of the library")
        self.assertIsNone(seen(account_id=4), "another account's item of that id is its own")
        self.assertIsNone(seen(library_key="other-library.db"), "another library has not seen it")
        with self.assertRaises(sqlite3.IntegrityError):   # what fetching it again would meet
            self.arrive(marisol, self.held(a_scene(10), "pick2.jpg"), source="google_picker", remote_id="media-7",
                        account_id=3)

    def test_a_finished_gatherings_rejected_item_is_fetched_again_but_an_open_ones_and_an_imported_ones_are_not(self):
        marisol = self.sender("Marisol Venn", "google_picker")
        ids = {name: self.arrive(marisol, self.held(a_scene(20 + n), name + ".jpg"), source="google_picker",
                                 remote_id=name, account_id=3, taken_at="2026-11-22T20:%02d:05Z" % (10 + n * 5))[0]
               for n, name in enumerate(("rejected", "pending", "imported", "inlibrary"))}

        def seen(name):
            return gather.read(self.path, lambda cur: getattr(duplicates.seen(cur, LIBRARY, "google_picker", 3, name),
                                                              "candidate_id", None))

        def change(work):
            return gather.write(self.path, work)
        change(lambda conn: gather.set_status(conn, ids["rejected"], gather.REJECTED))
        change(lambda conn: gather.set_status(conn, ids["imported"], gather.IMPORTED, by_import=True))
        change(lambda conn: gather_duplicates_store.mark_in_library(conn, ids["inlibrary"], 7))
        self.assertEqual([ids["rejected"], ids["pending"], ids["imported"], ids["inlibrary"]], [seen(n) for n in ids],
                         "the gathering is open: it holds all four")
        self.assertTrue(change(lambda conn: gather_review.finish(conn, self.gathering, AT)))
        self.assertEqual([None, None, ids["imported"], ids["inlibrary"]], [seen(n) for n in ids],
                         "finished: the rejected and the pending are let go, the imported and the library's copy are not")
        new = change(lambda conn: gather.add_gathering(
            conn, LIBRARY, "@Pictures/2026/2026-11-23 Brunch", "2026-11-23T14:00:00Z", "2026-11-23T20:00:00Z",
            "America/Toronto", ("google_picker",), ADMIN, AT))
        again = self.arrive(marisol, self.held(a_scene(20), "again.jpg"), source="google_picker", remote_id="rejected",
                            account_id=3, gathering=new)[0]
        self.assertEqual(again, seen("rejected"), "fetched into the new gathering, which holds it now")
        self.assertEqual(gather.PENDING, self.candidate(again)[0], "a new candidate, not a duplicate of the let-go one")
        self.assertEqual(ids["imported"], seen("imported"), "an imported item is never fetched again")


class TwoArrivalsAtOnce(Gathering):
    def test_settled_in_either_order_they_make_one_stack(self):
        for later_first in (True, False):
            with self.subTest(later_settled_first=later_first):
                scene = a_scene(11 if later_first else 12)
                tag = "a" if later_first else "b"
                name, sha256, size = self.held(scene, "small_%s.jpg" % tag, (600, 450), 50)
                full_name, full_sha, full_size = self.held(scene, "full_%s.jpg" % tag)
                marisol, theo = self.sender("Marisol Venn"), self.sender("Theo Brannock")

                def add(conn):   # both added before either is settled
                    return [gather.add_candidate(conn, self.gathering, who, "drop", held, digest, length, "photo", AT,
                                                 taken_at=TAKEN_AT)
                            for who, held, digest, length in ((theo, name, sha256, size),
                                                              (marisol, full_name, full_sha, full_size))]
                small_id, full_id = gather.write(self.path, add)
                pictures = self.picture_of({small_id: name, full_id: full_name})
                order = [full_id, small_id] if later_first else [small_id, full_id]
                for candidate_id in order:
                    duplicates.settle(self.path, candidate_id, pictures[candidate_id], None, self.picture_of)
                for candidate_id in (small_id, full_id):
                    self.assertEqual((gather.PENDING, full_id), self.candidate(candidate_id)[::5])


class AStopBetweenArrivalAndSettle(Gathering):
    def test_a_later_arrival_decodes_nothing_but_itself(self):
        scene = a_scene(15)
        self.arrive(self.sender("Theo Brannock"), self.held(scene, "small.jpg", (600, 450), 50))
        self.decoded.clear()
        full_id, verdict, _ = self.arrive(self.sender("Marisol Venn"), self.held(scene, "full.jpg"))
        self.assertEqual(duplicates.NEAR, verdict.kind)
        self.assertEqual([full_id], self.decoded, "the earlier one's picture read from its row")

    def test_the_larger_is_told_by_pixels_when_the_earlier_was_never_settled(self):
        scene = a_scene(19)
        theo, marisol = self.sender("Theo Brannock"), self.sender("Marisol Venn")
        full_name, full_sha, full_size = self.held(scene, "full.jpg", quality=10)
        full_id = gather.write(self.path, lambda conn: gather.add_candidate(   # added; the process stopped there
            conn, self.gathering, marisol, "drop", full_name, full_sha, full_size, "photo", AT, taken_at=TAKEN_AT))
        small = self.held(scene, "small.jpg", (600, 450), quality=100, comment=b"x" * 60000)
        self.assertGreater(small[2], full_size, "the smaller picture is the larger file")
        small_id, verdict, resolved = self.arrive(theo, small)
        self.assertEqual(duplicates.NEAR, verdict.kind)
        self.assertEqual((full_id, full_id), (self.candidate(full_id)[5], self.candidate(small_id)[5]),
                         "the full-size one first: its size kept when it was decoded")

    def test_one_rejected_before_its_settle_is_not_decoded_again(self):
        scene = a_scene(22)
        name, sha256, size = self.held(scene, "full.jpg")
        marisol = self.sender("Marisol Venn")

        def rejected(conn):   # added, the process stopped, the owner rejected it (its held file is released)
            rejected_id = gather.add_candidate(conn, self.gathering, marisol, "drop", name, sha256, size, "photo", AT,
                                               taken_at=TAKEN_AT)
            gather.set_status(conn, rejected_id, gather.REJECTED)
            return rejected_id
        gather.write(self.path, rejected)
        os.remove(os.path.join(self.holding, name))
        small_id, verdict, _ = self.arrive(self.sender("Theo Brannock"), self.held(scene, "small.jpg", (600, 450), 50))
        self.assertEqual(([small_id], duplicates.NEW), (self.decoded, verdict.kind))

    def test_settling_the_pending_ones_again_changes_nothing_settled(self):
        scene = a_scene(14)
        small_id, _, _ = self.arrive(self.sender("Theo Brannock"), self.held(scene, "small.jpg", (600, 450), 50))
        full_id, _, _ = self.arrive(self.sender("Marisol Venn"), self.held(scene, "full.jpg"))
        before = [self.candidate(n) for n in (small_id, full_id)]
        for candidate_id in (small_id, full_id):   # a restart settles every pending one again
            name = "small.jpg" if candidate_id == small_id else "full.jpg"
            its_picture = self.picture_of({candidate_id: name})[candidate_id]
            verdict, resolved = duplicates.settle(self.path, candidate_id, its_picture, None, self.picture_of)
            self.assertEqual(((), ()), (resolved.duplicates, resolved.stacked))
        self.assertEqual(duplicates.NEAR, verdict.kind, "the later one is like the earlier, stacked already")
        self.assertEqual(before, [self.candidate(n) for n in (small_id, full_id)])


class AClipAndAFileCutShortAmongThePhotos(Gathering):
    def test_neither_is_decoded_again_by_a_later_arrival(self):
        scene = a_scene(17)
        marisol = self.sender("Marisol Venn")
        cut_id, cut, _ = self.arrive(marisol, self.cut_short("IMG_0201.jpg", scene))
        clip_id, clip, _ = self.arrive(marisol, self.a_clip("MOV_0202.mp4"), kind="video")
        self.assertEqual((duplicates.NEW, duplicates.NEW), (cut.kind, clip.kind))
        self.decoded.clear()
        photo_id, verdict, _ = self.arrive(marisol, self.held(scene, "IMG_0203.jpg"))
        self.assertEqual([photo_id], self.decoded, "the cut-short file was settled with no picture; a clip is never near")
        self.assertEqual(duplicates.NEW, verdict.kind)
        self.assertEqual([gather.PENDING] * 3, [self.candidate(n)[0] for n in (cut_id, clip_id, photo_id)])


class TheMeasure(unittest.TestCase):
    def test_a_compressed_copy_is_similar_and_another_shot_is_not(self):
        one = duplicates.picture(a_scene(12))
        copy = duplicates.picture(a_scene(12).resize((300, 225)))
        other = duplicates.picture(a_scene(13))
        turned = duplicates.picture(a_scene(12).rotate(90, expand=True))
        self.assertTrue(duplicates.similar(one, copy))
        self.assertFalse(duplicates.similar(one, other))
        self.assertFalse(duplicates.similar(one, turned), "another shape")
        self.assertFalse(duplicates.similar(one, None), "no picture: a clip")


if __name__ == "__main__":
    unittest.main()
