"""A Smart Rename stopped part way is finished by the next start, and the index follows the files (scenarios F1, F24).

The owner renames a folder's photos; the process is killed between the plan and the rows being moved, the share lets go
of a file, or a copy of a photo lands where one is to go. What is left is settled by what each file is: the next start
finishes the rename, a copy is not mistaken for the photo (a file is known by its file id as well as its size and modified
time: #269), a rename of the case alone settles (#283), and every row -- with its faces named by hand and its vector --
is where its file is, including in a renumbered run, a swap, and a name moved aside. A photo saved after its rename is
still the photo once the Save is undone, and its rename is undone too; a file another program put in its place is not,
saved or not (#1952); nor is it after the index gives it an identity, a write outside the journal (#1957). A rename
on a volume that gives no file id is refused with a sentence before anything is written (owner decision 2026-10-15: no weaker recognition by size
and modified time; 791 of 791 rename plans in the three live libraries carry an id, counted that day). Real JPEGs made
here, the rows seeded as the indexer stores them; a crash is a BaseException at a step of the rename.

Off Windows a move is a link then an unlink (names.move; F24): a kill between the two leaves one file under two names,
and the next start finishes it -- in either pass, and moving a file aside -- leaving no temporary name behind for the
index to take for another photo; of two renames to one name the first wins and the second is refused, its photo put
back. Run here on NTFS, which links too, with the move made as off Windows (names.BY_LINK). The three kills fail on the
_settle_renames before L2 of linux-install: a tmp_rename_ name is left beside the photo (either pass), and a file under
both names is a conflict (the move aside).

Lifted: test_rename_settle_knows_a_copy (its two plans-without-file-ids tests are deleted: no live plan lacks an id),
test_a_case_only_rename_settles (#283), test_smart_rename_stays_put and test_rename_keeps_the_index (15 tests of
store.photos.move_rows_in, the unit under every real rename here; #298 is its route guard, which inspected source and is
deleted: the real renames show the rows move). Each was broken in a scratch copy and this file fails: _holds knowing a
file by size and modified time alone with a file under both names no longer a conflict (the copy tests: the copy is taken
for the photo); _settle_renames without its case-only branch (both case-only tests); move_rows_in treating a name another
rename is leaving as taken (the renumbered run and the name moved aside); smart_rename joining every new name to the first
photo's folder (the subfolder test); rename() not refusing a volume that gives no file id (the refusal).
"""
import os
import shutil
import sys
import unittest
from unittest import mock

from click.testing import CliRunner

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baked_files  # noqa: E402
from stand_in_models import Hold, RefusableFaces  # noqa: E402
from face_rows import FACES_WITH_PATHS, VECTORS_WITH_PATHS, add_face, add_vector  # noqa: E402
from test_file_journal import Crash, FilesCase, crash_at, field_of, keywords_of, write_outside  # noqa: E402
from test_a_file_holds_what_exiftool_kept import rewritten  # noqa: E402

import tagpup_cli  # noqa: E402
from tagpup.files import field_values  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import names as file_names  # noqa: E402
import page_writes  # noqa: E402
from tagpup.services import file_changes, file_only, tagging, photos as photo_actions  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import sync  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402

FORMAT = "{grouping} - {index} - {caption}"
NEW_NAME = "Regatta - 1 - Start.jpg"
ASIDE = "Regatta - 1 - Start_conflict_1.jpg"
VECTOR = b"an-embedding"


class RenameCase(FilesCase):
    def setUp(self):
        super().setUp()
        # It keeps its name already: the crash is the rename's, not that write's.
        self.a = self.make("IMG_0001.jpg", caption="Start", preserved="IMG_0001.jpg")
        self.new = os.path.join(self.folder, NEW_NAME)
        self.photo = self.photo_id(self.a)
        conn = db.connect(self.library.path)
        try:
            add_vector(conn, self.a, VECTOR)
            add_face(conn, self.a, name="Rowan Thackeray")
            add_face(conn, self.a)
            conn.commit()
        finally:
            conn.close()

    def names(self):
        return sorted(os.listdir(self.folder))

    def path_of_row(self):
        return self.rows("SELECT path FROM photos WHERE id = ?", (self.photo,))[0][0]

    def state_of(self, change, path):
        return dict(self.rows("SELECT path, state FROM change_files WHERE change_id = ?", (change,))).get(path)

    def faces_at(self, path):
        return sorted(name or "" for (name,) in self.rows("SELECT f.name FROM " + FACES_WITH_PATHS + " WHERE p.path = ?",
                                                          (path,)))

    def vector_at(self, path):
        found = self.rows("SELECT e.vector FROM " + VECTORS_WITH_PATHS + " WHERE p.path = ?", (path,))
        return found[0][0] if found else None

    def crash_smart_rename(self, step, before=None):
        def reached(name):
            if before:
                before(name)
            crash_at(step)(name)

        with mock.patch.object(file_changes, "_reached", side_effect=reached):
            with self.assertRaises(Crash):
                photo_actions.smart_rename(self.library, [self.a], "Regatta", FORMAT, field_values.opened())
        return self.last_change()


class AKilledRename(RenameCase):
    def assert_finished_at_the_next_start(self, step):
        change = self.crash_smart_rename(step)
        self.assertEqual(1, self.settle())
        self.assertEqual([NEW_NAME], self.names())
        self.assertEqual(self.new, self.path_of_row())
        self.assertEqual(["", "Rowan Thackeray"], self.faces_at(self.new), "a name given by hand was lost")
        self.assertEqual(VECTOR, self.vector_at(self.new))
        self.assertEqual([], self.faces_at(self.a))
        self.assertEqual(("applied", ["done"]), (self.status(change), self.states(change)))
        self.assertEqual(0, self.settle(), "a settled change was settled again")

    def test_killed_before_the_files_move_is_finished_at_the_next_start(self):
        self.assert_finished_at_the_next_start("file writing")

    def test_killed_after_they_moved_is_recorded_at_the_next_start(self):
        self.assert_finished_at_the_next_start("file written")

    def assert_case_only_settles(self, step):
        old = os.path.join(self.folder, "IMG_0002.JPG")
        lower = os.path.join(self.folder, "img_0002.jpg")
        os.rename(self.a, old)
        self.execute("UPDATE photos SET path = ? WHERE id = ?", (old, self.photo))
        self.assertTrue(paths.spelled_as(old))
        self.assertFalse(paths.spelled_as(lower))
        with mock.patch.object(file_changes, "_reached", side_effect=crash_at(step)):
            with self.assertRaises(Crash):
                file_changes.rename(self.library, "smart rename", {old: lower}, {}, field_values.opened())
        change = self.last_change()
        self.assertEqual(1, self.settle())
        self.assertEqual(("applied", ["done"]), (self.status(change), self.states(change)))
        self.assertEqual(["img_0002.jpg"], self.names())
        self.assertEqual(lower, self.path_of_row())

    def test_a_case_only_rename_killed_before_it_settles_by_the_name_the_disk_lists(self):
        self.assert_case_only_settles("file writing")

    def test_a_case_only_rename_killed_after_it_is_recorded(self):
        self.assert_case_only_settles("file written")

    def test_a_volume_that_gives_no_file_id_is_refused_before_anything_is_written(self):
        real = os.stat

        def without_file_id(path, *args, **kwargs):
            found = real(path, *args, **kwargs)
            return os.stat_result((found.st_mode, 0) + tuple(found)[2:])

        before = self.rows("SELECT COUNT(*) FROM changes")[0][0]
        with mock.patch.object(file_changes.os, "stat", side_effect=without_file_id):
            result = photo_actions.smart_rename(self.library, [self.a], "Regatta", FORMAT, field_values.opened())
        self.assertFalse(result.ok)
        self.assertIn("no file id", result.message())
        self.assertEqual((before, ["IMG_0001.jpg"], self.a), (self.rows("SELECT COUNT(*) FROM changes")[0][0],
                                                              self.names(), self.path_of_row()))


class ACopyOfThePhoto(RenameCase):
    """A copy that keeps the size and modified time -- Explorer's, robocopy's, shutil.copy2's -- is not the photo."""

    def test_made_while_the_rename_was_under_way_is_not_taken_for_it(self):
        def copy_lands(step):
            if step == "plan committed":
                shutil.copy2(self.a, self.new)
                self.ids = {path: os.stat(path).st_ino for path in (self.a, self.new)}

        change = self.crash_smart_rename("file writing", before=copy_lands)
        self.settle()
        self.assertEqual(["IMG_0001.jpg", NEW_NAME], self.names())
        self.assertEqual(self.ids, {path: os.stat(path).st_ino for path in (self.a, self.new)})
        self.assertEqual(self.a, self.path_of_row())
        self.assertEqual(("conflict", "applied"), (self.state_of(change, self.a), self.status(change)))

    def test_in_the_way_when_planned_is_moved_aside_and_the_photo_renamed(self):
        shutil.copy2(self.a, self.new)
        ids = {path: os.stat(path).st_ino for path in (self.a, self.new)}
        renames = {self.a: self.new}
        with mock.patch.object(file_changes, "_reached", side_effect=crash_at("file writing")):
            with self.assertRaises(Crash):
                file_changes.rename(self.library, "smart rename", renames, file_names.aside_for(renames))
        change = self.last_change()
        self.settle()
        self.assertEqual([NEW_NAME, ASIDE], self.names())
        self.assertEqual(ids[self.a], os.stat(self.new).st_ino, "the photo is not under its new name")
        self.assertEqual(ids[self.new], os.stat(os.path.join(self.folder, ASIDE)).st_ino)
        self.assertEqual((self.new, "applied"), (self.path_of_row(), self.status(change)))


class AMoveKilledBetweenItsLinkAndItsUnlink(RenameCase):
    """Rapid Smart Renames of a folder, off Windows, the server killed part way through one."""

    def setUp(self):
        super().setUp()
        off_windows = mock.patch.object(file_names, "BY_LINK", True)   # the kill and the next start alike
        off_windows.start()
        self.addCleanup(off_windows.stop)

    def killed_at_unlink(self, nth, renames=None, files_only=False):
        """A Smart Rename of the photo (or file_changes.rename of `renames`, asides worked out; file_only.rename of them,
        `files_only`) killed the `nth` time a move of a file in the folder has linked its new name and not yet unlinked
        its old."""
        real, calls = os.unlink, []

        def unlink(path, *args, **kwargs):
            if os.path.dirname(str(path)) == self.folder:
                calls.append(path)
                if len(calls) == nth:
                    raise Crash("killed between the link and the unlink")
            return real(path, *args, **kwargs)

        with mock.patch.object(file_names.os, "unlink", unlink):
            with self.assertRaises(Crash):
                if renames is None:
                    photo_actions.smart_rename(self.library, [self.a], "Regatta", FORMAT, field_values.opened())
                elif files_only:
                    file_only.rename(renames, {})
                else:
                    file_changes.rename(self.library, "smart rename", renames, file_names.aside_for(renames))
        return self.last_change()

    def inodes(self):
        return {name: os.stat(os.path.join(self.folder, name)).st_ino for name in self.names()}

    def assert_renamed_at_the_next_start(self, change, left):
        self.assertEqual(left, len(self.names()), self.names())
        self.assertEqual(1, len(set(self.inodes().values())), "a kill there leaves one file under two names")
        self.assertEqual(1, self.settle())
        self.assertEqual([NEW_NAME], self.names(), "a second name was left for the index to take for another photo")
        self.assertEqual((self.new, "applied"), (self.path_of_row(), self.status(change)))
        self.assertEqual(["", "Rowan Thackeray"], self.faces_at(self.new), "a name given by hand was lost")
        self.assertEqual(VECTOR, self.vector_at(self.new))

    def test_killed_in_the_first_pass_is_renamed_at_the_next_start(self):
        ino = os.stat(self.a).st_ino
        change = self.killed_at_unlink(1)
        self.assertEqual(2, sum(name.startswith("tmp_rename_") or name == "IMG_0001.jpg" for name in self.names()))
        self.assert_renamed_at_the_next_start(change, 2)
        self.assertEqual(ino, os.stat(self.new).st_ino, "the photo was copied, not moved")

    def test_killed_in_the_second_pass_is_recorded_at_the_next_start(self):
        change = self.killed_at_unlink(2)
        self.assertIn(NEW_NAME, self.names())
        self.assert_renamed_at_the_next_start(change, 2)

    def assert_a_sync_before_the_settle_finds_nothing(self, nth):
        """The watcher's sync runs between the kill and the next start: the names the rename holds are neither new nor
        missing (#6707), so no row is added for the temporary name and none removed or held as a copy."""
        change = self.killed_at_unlink(nth)
        before = self.rows("SELECT id, path FROM photos ORDER BY id")
        queued = []

        def queue(folders, new=False):
            queued.append(folders)
            result = file_changes.Result()
            result.changed = len(folders)
            return result
        result = sync.sync(self.library, apply=True, queue=queue)
        self.assertTrue(result.ok, result.message())
        counts = result.details["counts"]
        self.assertEqual((0, 0, 0, 0), (counts["new"], counts["ambiguous_rows"], counts["missing"],
                                        result.details["changed"]["removed"]), counts)
        self.assertEqual([], queued, counts)
        # Killed in the first pass: the photo's name and the temporary one, the row at its name. In the second: the
        # temporary name and the new, the row at the old name missing from the disk and held.
        self.assertEqual({1: 1, 2: 3}[nth], counts["renaming"], counts)
        self.assertFalse(result.details["in_step"], "a rename not finished is work left")
        self.assertEqual(before, self.rows("SELECT id, path FROM photos ORDER BY id"))
        # The owner runs `sync` to see why: it names the held names and what settles them, never a share.
        said = CliRunner().invoke(tagpup_cli.cli, ["--db", self.library.path, "sync"])
        self.assertEqual(0, said.exit_code, said.output)
        self.assertIn("%d name(s) held by a rename not finished" % counts["renaming"], " ".join(said.output.split()))
        self.assertIn("--apply brings the rest in step.", said.output)
        if "held back" in said.output:     # the index's work owed in the folder waits for the rename too
            self.assertIn("or a rename not finished holds a name there", " ".join(said.output.split()))
        self.assert_renamed_at_the_next_start(change, 2)

    def test_a_sync_killed_in_the_first_pass_finds_no_new_photo_and_removes_none(self):
        self.assert_a_sync_before_the_settle_finds_nothing(1)

    def test_a_sync_killed_in_the_second_pass_finds_no_new_photo_and_removes_none(self):
        self.assert_a_sync_before_the_settle_finds_nothing(2)

    def test_killed_moving_aside_the_file_in_its_way_both_are_where_they_go(self):
        shutil.copy2(self.a, self.new)
        ids = {path: os.stat(path).st_ino for path in (self.a, self.new)}
        change = self.killed_at_unlink(1, renames={self.a: self.new})
        self.assertEqual(["IMG_0001.jpg", NEW_NAME, ASIDE], self.names())
        self.settle()
        self.assertEqual([NEW_NAME, ASIDE], self.names())
        self.assertEqual(ids[self.a], os.stat(self.new).st_ino, "the photo is not under its new name")
        self.assertEqual(ids[self.new], os.stat(os.path.join(self.folder, ASIDE)).st_ino)
        self.assertEqual((self.new, "applied"), (self.path_of_row(), self.status(change)))

    def test_in_a_folder_no_library_holds_killed_in_either_pass_the_next_smart_rename_renames_it_once(self):
        # No journal there, so nothing settles the kill: the owner's remedy is Smart Rename again (file_only.rename).
        for nth in (1, 2):
            for temporary_first in (False, True):
                with self.subTest(nth=nth, temporary_first=temporary_first):
                    photo = self.make("P%d%d.jpg" % (nth, temporary_first))
                    new = os.path.join(self.folder, "Regatta %d%d.jpg" % (nth, temporary_first))
                    ino = os.stat(photo).st_ino
                    self.killed_at_unlink(nth, {photo: new}, files_only=True)
                    left = [os.path.join(self.folder, name) for name in self.names()
                            if os.stat(os.path.join(self.folder, name)).st_ino == ino]
                    self.assertEqual(2, len(left), "a kill there leaves one file under two names")
                    # The folder read again: each of its names planned, the one it keeps first or its temporary one.
                    left.sort(key=lambda path: os.path.basename(path).startswith("tmp_rename_") != temporary_first)
                    again = {path: file_names.numbered(new, 2) if os.path.basename(path).startswith("tmp_rename_")
                             else new for path in left}
                    file_only.rename(again, {})
                    self.assertEqual([new], [os.path.join(self.folder, name) for name in self.names()
                                             if os.stat(os.path.join(self.folder, name)).st_ino == ino])
                    self.assertEqual(1, os.stat(new).st_nlink, "the photo under a second name still")

    def test_two_renames_to_one_name_the_first_wins_and_the_second_is_refused(self):
        for by_link in (False, True):
            with self.subTest(by_link=by_link), mock.patch.object(file_names, "BY_LINK", by_link):
                b = self.make("b%d.jpg" % by_link, preserved="b%d.jpg" % by_link)
                target = os.path.join(self.folder, "Regatta - %d.jpg" % by_link)
                ino = os.stat(self.a).st_ino
                # Both planned before either ran: neither saw a file in its way.
                file_names.rename_all({self.a: target}, aside={})
                with self.assertRaises(file_names.RenameFailed) as refused:
                    file_names.rename_all({b: target}, aside={})
                self.assertIn("Every photo was put back", refused.exception.message())
                self.assertTrue(os.path.isfile(b), "the second photo is not back under its name")
                self.assertEqual((ino, 1), (os.stat(target).st_ino, os.stat(target).st_nlink), "the second landed on it")
                self.assertFalse([name for name in self.names() if name.startswith("tmp_rename_")])
                file_names.rename_all({target: self.a}, aside={})


class TheIndexFollowsTheFiles(RenameCase):
    """Rows carry vectors and faces named by hand: each goes with its file, and none is merged into another."""

    def seed(self, name, vector, *face_names):
        path = self.make(name, preserved=name)
        conn = db.connect(self.library.path)
        try:
            add_vector(conn, path, vector)
            for face in face_names:
                add_face(conn, path, name=face)
            conn.commit()
        finally:
            conn.close()
        return path

    def test_a_renumbered_run_and_a_swap_move_every_row_to_its_own_file(self):
        one, two = self.seed("Run - 1.jpg", b"one", "Rowan Thackeray"), self.seed("Run - 2.jpg", b"two", "Ada Marchetti")
        three = os.path.join(self.folder, "Run - 3.jpg")
        done = file_changes.rename(self.library, "smart rename", {one: two, two: three}, {})
        self.assertEqual(2, done.moved)
        self.assertEqual((b"one", b"two", None), (self.vector_at(two), self.vector_at(three), self.vector_at(one)))
        self.assertEqual((["Rowan Thackeray"], ["Ada Marchetti"]), (self.faces_at(two), self.faces_at(three)))
        file_changes.rename(self.library, "smart rename", {two: three, three: two}, {})
        self.assertEqual((b"two", b"one"), (self.vector_at(two), self.vector_at(three)))
        self.assertEqual((["Ada Marchetti"], ["Rowan Thackeray"]), (self.faces_at(two), self.faces_at(three)))

    def test_a_file_moved_aside_takes_its_rows_and_a_name_the_index_holds_is_reported_not_merged_into(self):
        occupant = self.seed("Regatta - 1 - Start.jpg", b"occupant", "Ada Marchetti")
        renames = {self.a: occupant}
        done = file_changes.rename(self.library, "smart rename", renames, file_names.aside_for(renames))
        aside = os.path.join(self.folder, ASIDE)
        self.assertEqual({occupant: aside}, done.moved_aside)
        self.assertEqual((b"occupant", VECTOR), (self.vector_at(aside), self.vector_at(occupant)))
        self.assertEqual((["Ada Marchetti"], ["", "Rowan Thackeray"]), (self.faces_at(aside), self.faces_at(occupant)))
        # A name only the index holds (its file is gone): the file is renamed, both rows stay as they were.
        ghost = self.seed("Ghost.jpg", b"ghost", "Tobias Wren")
        os.remove(ghost)
        taken = file_changes.rename(self.library, "smart rename", {occupant: ghost}, {})
        self.assertEqual((0, [(occupant, ghost)]), (taken.moved, taken.skipped))
        self.assertEqual((["Tobias Wren"], ["", "Rowan Thackeray"]), (self.faces_at(ghost), self.faces_at(occupant)))
        self.assertEqual((b"ghost", VECTOR), (self.vector_at(ghost), self.vector_at(occupant)))


class SmartRenameStaysPut(RenameCase):
    def test_a_folder_and_its_subfolder_are_two_sequences_and_refused_with_nothing_renamed(self):
        # One sequence is one folder's (DECISIONS 2026-12-08, SMART RENAME IS ONE FOLDER'S): a photo in a subfolder
        # with one of the folder is refused before anything is read or renamed.
        os.makedirs(os.path.join(self.folder, "Heats"))
        inner = self.make(os.path.join("Heats", "b.jpg"), preserved="b.jpg")
        result = photo_actions.smart_rename(self.library, [self.a, inner], "Regatta", "{grouping} - {index}", field_values.opened())
        self.assertEqual(photo_actions.ONE_FOLDER % 2, result.refused)
        self.assertTrue(os.path.exists(self.a) and os.path.exists(inner))

    def test_a_failure_part_way_puts_every_photo_back(self):
        others = [self.make(name, preserved=name) for name in ("b.jpg", "c.jpg")]
        before = self.names()
        real, calls = file_names.move, []

        def rename(src, dst):
            calls.append(src)
            # The second pass, a temporary name onto its final one: fail the second.
            if "tmp_rename_" in os.path.basename(src) and sum("tmp_rename_" in os.path.basename(s) for s in calls) == 2:
                raise PermissionError("the file is open in another program")
            return real(src, dst)

        with mock.patch.object(file_names, "move", side_effect=rename):
            result = photo_actions.smart_rename(self.library, [self.a] + others, "Regatta", "{grouping} - {index}",
                                                field_values.opened())
        self.assertFalse(result.ok)
        self.assertEqual(before, self.names(), "photos were left under temporary names or new ones")
        self.assertEqual(self.a, self.path_of_row())


class ALaterWriteOfTheRenamedPhoto(RenameCase):
    """Smart Rename, then Save of the renamed photo: a field write, which the library's rewrite makes beside the file
    and renames over it (a save whose change does not fit the photo's segments: `rewritten`), so the file
    id, size and modified time the rename knows it by are new; a save the own writer patches keeps the file id
    (AnIdentityTheIndexGivesTheRenamedPhotos.test_a_save_between_the_rename_and_the_mint_is_undone_and_then_the_rename
    is that case). The journal has the Save undone first (a
    newer change of the same file); the rename then is offered in History, rehearsed exact and undone: the photo goes
    back to its old name holding what it held before the Save, its row, faces and vector with it. A file another program
    put under the new name is not the photo: saved, and the Save undone, the rename's undo still refuses it, and it
    stays where it is (#1952)."""

    def setUp(self):
        super().setUp()
        # A folder the library holds: Save there is a change of the journal, not a write of the file alone.
        library_actions.record_added(self.library, [self.folder])

    def rename(self):
        renamed = photo_actions.smart_rename(self.library, [self.a], "Regatta", FORMAT, field_values.opened())
        self.assertTrue(renamed.ok, renamed.message())
        self.assertEqual([NEW_NAME], self.names())
        return renamed.details["change"]

    def save(self):
        """Save on the photo panel: a tag added, the caption as it was (so the name it gives is the one it has)."""
        saved = tagging.save_photo(self.library, self.new, "Start", ["Beach", "Harbour"], None, field_values.opened(), FORMAT,
                                   base=page_writes.base(self.library, self.new))
        self.assertEqual([NEW_NAME], self.names())
        self.assertTrue(saved.changed, saved.message())
        return saved.details["change"]

    def offered(self, change):
        """What History shows instead of the Undo button, or None."""
        return journal_service.refusals(self.library, [{"id": change}])[change]

    def test_undone_after_the_save_is_undone_the_photo_goes_back_to_its_old_name_as_it_was(self):
        held = field_of(self.a, "XMP:Subject")
        rename = self.rename()
        known = os.stat(self.new).st_ino
        # The Save is the rewrite (its file id new); its undo, back to what fitted before, is the own writer's patch.
        with rewritten():
            saved = self.save()
        self.assertNotEqual(known, os.stat(self.new).st_ino, "the Save did not write the file anew")
        self.assertIn("undo it first", str(self.undo(rename).refused))
        self.assertFalse(self.undo(saved).refused)
        self.assertIsNone(self.offered(rename))
        rehearsed = self.undo(rename, apply=False)
        self.assertFalse(rehearsed.refused)
        self.assertTrue(rehearsed.details["rehearsal"]["exact"], rehearsed.details["rehearsal"])
        undone = self.undo(rename)
        self.assertEqual((None, 1), (undone.refused or None, undone.changed), undone.message())
        self.assertEqual((["IMG_0001.jpg"], self.a), (self.names(), self.path_of_row()))
        self.assertEqual(held, field_of(self.a, "XMP:Subject"))
        self.assertEqual((["", "Rowan Thackeray"], VECTOR), (self.faces_at(self.a), self.vector_at(self.a)))
        self.assertEqual("undone", self.status(rename))

    def test_a_file_put_in_its_place_is_not_renamed_back_saved_or_not(self):
        from PIL import Image

        rename = self.rename()
        os.remove(self.new)
        Image.new("RGB", (40, 30), (200, 30, 10)).save(self.new, "JPEG")
        write_outside(self.new, {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"], "XMP:Description": "Start"})
        stranger = os.stat(self.new).st_ino
        refused = self.undo(rename, apply=False)
        self.assertIn("not found under the name the change gave it", refused.message())
        saved = self.save()
        self.assertFalse(self.undo(saved).refused)
        stranger = os.stat(self.new).st_ino
        undone = self.undo(rename)
        self.assertEqual(0, undone.changed)
        self.assertIn("not found under the name the change gave it", undone.message())
        self.assertEqual(([NEW_NAME], self.new, stranger), (self.names(), self.path_of_row(), os.stat(self.new).st_ino))


class AnIdentityTheIndexGivesTheRenamedPhotos(FilesCase):
    """Smart Rename of three photos that carry no DocumentID (58,688 of photo_index's 59,523 rows have none, counted
    2026-10-29), then an index of their folder: it decodes them, and its bake mints each its identity, a journaled write
    of the folder's (bake_after_index, under baking.INDEX_OPERATION) that gives the file a new file id, size and modified
    time (live, when the mint was the index's own write: photo_index change 34, three files grown 84 bytes, #1954). The
    journal carries the rename's fingerprint over its own writes (file_changes._follow_rename), the bake's among them, so
    History offers the rename's Undo and it puts every photo back under its old name (#1957). Before, the Undo was
    offered and its rehearsal refused each photo "not found under the name the change gave it". Real ExifTool and the
    real index; CLIP and the face model are stood in for, after each picture has decoded, so the bake runs."""

    def setUp(self):
        super().setUp()
        library_actions.record_added(self.library, [self.folder])
        self.old = [self.make("IMG_000%d.jpg" % n, caption="Start", preserved="IMG_000%d.jpg" % n) for n in (1, 2, 3)]
        self.ids = [self.photo_id(path) for path in self.old]
        detector = RefusableFaces({}, vector=baked_files.face_vector)
        for patcher in (mock.patch.object(Runtime, "gpu_turn", lambda runtime, what, *args, **kwargs: Hold()),
                        mock.patch.object(runtimes, "on_the_card", return_value=True),
                        mock.patch.object(Runtime, "faces", lambda runtime, library, settings=None: detector)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def rename(self):
        renamed = photo_actions.smart_rename(self.library, self.old, "Regatta", FORMAT, field_values.opened())
        self.assertTrue(renamed.ok, renamed.message())
        self.new = [renamed.details["updated_paths"][path] for path in self.old]
        self.assertEqual(sorted(os.path.basename(path) for path in self.new), sorted(os.listdir(self.folder)))
        return renamed.details["change"]

    def index(self):
        """The index of the folder, as the queue runs it; the mint is its bake's (bake_after_index)."""
        known = {path: os.stat(path).st_ino for path in self.new}
        with mock.patch("tagpup.ml.clip.ClipModel._init_model"), \
                mock.patch("tagpup.ml.clip.ClipModel.picture_input"), \
                mock.patch("tagpup.ml.clip.ClipModel.embed_input", return_value=baked_files.unit(1152, 99).tolist()):
            result = CliRunner().invoke(tagpup_cli.cli, ["--db", self.library.path, "index", self.folder])
        self.assertEqual(0, result.exit_code, result.output)
        for path in self.new:
            self.assertTrue(str(field_of(path, "XMP-xmpMM:DocumentID") or "").startswith("xmp.did:"), "no identity minted")
            self.assertNotEqual(known[path], os.stat(path).st_ino, "the mint did not write the file anew")

    def photo_rows_at(self, photo_paths):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return store_roots.photo_ids_at(conn, photo_paths)
        finally:
            conn.close()

    def assert_undone(self, rename):
        self.assertIsNone(journal_service.refusals(self.library, [{"id": rename}])[rename], "History offers no Undo")
        rehearsed = self.undo(rename, apply=False)
        self.assertFalse(rehearsed.refused, rehearsed.message())
        self.assertTrue(rehearsed.details["rehearsal"]["exact"], rehearsed.details["rehearsal"])
        undone = self.undo(rename)
        self.assertEqual((None, 3), (undone.refused or None, undone.changed), undone.message())
        self.assertEqual(["IMG_0001.jpg", "IMG_0002.jpg", "IMG_0003.jpg"], sorted(os.listdir(self.folder)))
        self.assertEqual(3, len(self.photo_rows_at(self.old)))
        self.assertEqual("undone", self.status(rename))

    def test_minted_after_the_rename_the_rename_is_undone(self):
        rename = self.rename()
        self.index()
        self.assert_undone(rename)

    def test_a_rename_recorded_before_the_roots_were_adopted_is_undone(self):
        # photo_index's nine done rename files hold their new names in native spelling, recorded before its roots were
        # adopted (counted 2026-10-29); _row reads either spelling, and so does the carry.
        rename = self.rename()
        import roots_library
        roots_library.convert_to_root(self.library.path, self.folder)
        conn = db.connect(self.library.path)
        try:
            roots = store_roots.roots_for(conn)
            for file_id, new_path in conn.execute("SELECT id, new_path FROM change_files WHERE change_id = ?",
                                                  (rename,)).fetchall():
                self.assertTrue(new_path.startswith(paths.ROOT_MARK), "the library is not held under its root")
                conn.execute("UPDATE change_files SET new_path = ? WHERE id = ?", (paths.from_row(new_path, roots), file_id))
            conn.commit()
        finally:
            conn.close()
        self.index()
        self.assert_undone(rename)

    def test_their_rows_made_again_with_new_ids_the_rename_is_undone(self):
        # Live, all nine rows at change 34's new names carry other photo ids than the journal's: a rename knows its
        # file by the file, not by the row.
        rename = self.rename()
        self.execute("DELETE FROM photos WHERE path IN (?, ?, ?)", tuple(self.new))
        self.index()
        again = [self.photo_id(path) for path in self.new]
        self.assertFalse(set(again) & set(self.ids), "the rows were not made again")
        self.assert_undone(rename)

    def test_a_save_between_the_rename_and_the_mint_is_undone_and_then_the_rename(self):
        # Two writers of one photo, both journaled: the Save's and then the bake's with its mint. Each carries the rename
        # over its own write, the bake from what the Save left.
        rename = self.rename()
        saved = tagging.save_photo(self.library, self.new[0], "Start", ["Beach", "Harbour"], None, field_values.opened(), FORMAT,
                                   base=page_writes.base(self.library, self.new[0]))
        self.assertTrue(saved.changed, saved.message())
        self.index()
        self.assertIn("undo it first", str(self.undo(rename).refused))
        unsaved = self.undo(saved.details["change"])
        self.assertFalse(unsaved.refused, unsaved.message())
        self.assert_undone(rename)
        self.assertEqual(["Beach"], keywords_of(self.old[0]), "the Save's undo did not put the keywords back")


if __name__ == "__main__":
    unittest.main()
