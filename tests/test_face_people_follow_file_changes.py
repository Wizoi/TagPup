"""Review of a1821cf (docs/findings.md, #950-#956): what a change of photo files really did to the people on its photos decides what
happens to their faces (one place: tagpup.services.face_people.follow_change); a tag put back names the face the removal unnamed;
(a bulk assignment's own undo is the change's, tests/test_bulk_faces_and_tags.py). An undo stopped part-way follows the files it
put back, and the settle that finishes it the rest (#4216). A bulk edit stopped part-way -- Cancel, a share that stops
answering, a kill settled at the next start -- follows the files it wrote, and only those (#4222).
"""
import os
import socket
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import files_table  # noqa: E402
from test_faces_and_tags_in_step import PEOPLE, InStep  # noqa: E402
from test_organize_faces import ODA, WREN  # noqa: E402

from tests import page_writes  # noqa: E402
from tagpup.files import field_values  # noqa: E402
from tagpup.core import paths  # noqa: E402
from tagpup.services import batches, bulk_edit, face_people, file_changes, tagging, tags_from_faces  # noqa: E402
from tagpup.services import faces as faces_service  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.store import added_folders, db, faces, file_journal, suggestions  # noqa: E402

UNNAMED = "face unnamed for a person taken off the photo"
RENAMED = "face named again for a person put back on the photo"
#: A process of this machine that has ended: the owner of a change a kill left.
GONE = "%s:%d:1" % (socket.gethostname(), 0x7FFFFFF0)


class Killed(BaseException):
    """The process stopping at a step: not an Exception, so nothing catches it."""


class Case(InStep):
    def save(self, photo, tags):
        reply = self.client.post("/library/api/photos/write", json=page_writes.save(self.library, **{"path": photo, "title": "", "tags": list(tags)}))
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    def bulk_tags(self, paths_, add=(), remove=()):
        reply = self.client.post("/library/api/photos/write",
                                 json={"op": "tags", "changes": {photo: {"add": add, "remove": remove} for photo in paths_}})
        self.assertEqual((200, True), (reply.status_code, reply.get_json()["success"]), reply.get_json())
        return reply.get_json()

    def change_ids(self, operation):
        return [row[0] for row in self.look("SELECT id FROM changes WHERE operation = ? ORDER BY id", (operation,))]


class OnlyWhatReallyChangedIsFollowed(Case):
    def photos(self):
        has = self.held("lost_has.jpg", [PEOPLE + WREN, "Regatta"])
        lacks = self.held("lost_lacks.jpg", ["Regatta"])
        return has, self.face(has, name=WREN, name_source="manual"), lacks, self.face(lacks, name=WREN, name_source="manual")

    def test_a_selection_taking_a_person_off_leaves_the_hand_named_face_of_a_photo_that_never_held_the_tag(self):
        has, on_has, lacks, on_lacks = self.photos()
        reply = self.bulk_tags([has, lacks], remove=[PEOPLE + WREN])
        self.assertEqual((None, "manual"), self.row(on_has)[:2], "the photo that held the tag lost the person")
        self.assertEqual((WREN, "manual"), self.row(on_lacks)[:2], "a hand-named face of a photo that never held the tag was unnamed")
        self.assertEqual([{"id": on_has, "name": WREN}], reply["unnamed_faces"])

    def test_the_bulk_edit_is_held_to_the_same(self):
        has, on_has, lacks, on_lacks = self.photos()
        ids = [row[0] for row in self.look("SELECT id FROM photos ORDER BY id")]
        edit = bulk_edit.prepare(self.library, bulk_edit.TAGS, {"remove": [PEOPLE + WREN]})
        out = bulk_edit.run(self.library, edit, ids, field_values.opened())
        self.assertEqual(1, out.changed)
        self.assertEqual((None, "manual"), self.row(on_has)[:2])
        self.assertEqual((WREN, "manual"), self.row(on_lacks)[:2])


class ATakenOffPersonIsNobodyOnTheirFace(Case):
    """A person's tag taken off a photo (the pill, a selection, History's Undo of an add) unnames the faces that carried them, as
    a decision ("nobody": name_source 'manual', name NULL), one journaled change; a file that was not written unnames nothing.

    Lifted: test_taking_a_person_off_unnames_the_face.py (#908; 18 tests, deleted). Break that fails these and the old tests:
    unname_for_removed_tags in tagpup/services/face_people.py returns at once, before it reads a face. Not kept, as imagined: a
    bare keyword spelled like the person, a face named for a branch (DECISIONS 2026-10-11)."""

    def test_the_pill_unnames_every_face_of_the_person_and_history_gives_them_back_as_they_were(self):
        photo = self.held("pill_001.jpg", [PEOPLE + WREN, PEOPLE + ODA, "Regatta"])
        sure = self.face(photo, name=WREN, name_source="manual")
        guessed = self.face(photo, box=(70, 10, 110, 60), name=WREN)          # clustering's or the tag's guess
        oda = self.face(photo, box=(130, 10, 170, 60), name=ODA, name_source="manual")
        self.assertNotIn("unnamed_faces", self.save(photo, [PEOPLE + WREN, PEOPLE + ODA]), "another tag taken off")
        self.assertEqual([], self.change_ids(UNNAMED))
        reply = self.save(photo, [PEOPLE + ODA, "Regatta"])
        self.assertEqual([(None, "manual"), (None, "manual"), (ODA, "manual")], [self.row(f)[:2] for f in (sure, guessed, oda)])
        self.assertEqual([{"id": sure, "name": WREN}, {"id": guessed, "name": WREN}],
                         sorted(reply["unnamed_faces"], key=lambda each: each["id"]))
        self.assertEqual([ODA], [name for name, _source in self.indexed_people()], "the library lists the one left")
        (change,) = self.change_ids(UNNAMED)
        undone = journal_service.undo(self.library, change, apply=True)
        self.assertEqual([], undone.errors, undone.errors)
        self.assertEqual([(WREN, "manual"), (WREN, None)], [self.row(sure)[:2], self.row(guessed)[:2]])

    def test_a_selection_unnames_the_faces_of_the_files_written_and_only_those(self):
        written, also, failing = (self.held("sel_%d.jpg" % n, [PEOPLE + WREN, "Regatta"]) for n in range(3))
        gone = self.face(written, name=WREN, name_source="manual")
        guessed = self.face(also, name=WREN)
        kept = self.face(failing, name=WREN, name_source="manual")
        self.files.fails.add(paths.key(failing))
        with mock.patch("tagpup.services.tagging.logger"):
            self.client.post("/library/api/photos/write",
                             json={"op": "tags", "changes": {photo: {"remove": [PEOPLE + WREN]}
                                               for photo in [written, also, failing]}})
        self.assertEqual([(None, "manual"), (None, "manual"), (WREN, "manual")], [self.row(f)[:2] for f in (gone, guessed, kept)],
                         "the person is on the photo whose file was not written still")

    def test_a_face_renamed_between_the_read_and_the_write_is_left_alone(self):
        photo = self.held("pill_009.jpg", [PEOPLE + WREN])
        face = self.face(photo, name=WREN, name_source="manual")
        real = face_people._faces_to_unname

        def read_then_somebody_renames(library, removed):
            found = real(library, removed)
            faces_service.name_face(library, face, ODA)       # in the Faces page, at that moment
            return found

        with mock.patch.object(face_people, "_faces_to_unname", read_then_somebody_renames):
            reply = self.save(photo, [])
        self.assertEqual((ODA, "manual"), self.row(face)[:2], "the owner's newer decision stands")
        self.assertNotIn("unnamed_faces", reply, "it reports what it changed, not what it planned")

    def test_history_undoing_an_add_the_file_has_since_changed_unnames_nothing(self):
        photo = self.held("hist_003.jpg")
        face = self.face(photo)
        self.faces_post("face/match", {"face_id": face, "person_name": WREN})
        added = self.change_ids("person added for a named face")[0]
        self.files.keep_tags(photo, [PEOPLE + WREN, "Added since, elsewhere"])     # another program changed the file
        journal_service.undo(self.library, added, apply=True, fields=field_values.opened())
        self.assertEqual((WREN, "manual"), self.row(face)[:2])
        self.assertEqual([], self.change_ids(UNNAMED))


class APersonPutBackNamesNoFaceByItself(Case):
    """Round two: a decision made since is not in the journal, so a tag put back by hand never names a face from an old record;
    History's Undo of the removal is the one exact inverse, and the rules that name faces only block on the record."""

    def two_faces(self):
        photo = self.held("back_001.jpg", [PEOPLE + WREN, "Regatta"])
        return photo, self.face(photo, name=WREN, name_source="manual"), self.face(photo, box=(70, 10, 110, 60))

    def test_the_pill_off_and_on_names_no_face_and_the_rule_does_not_name_the_other(self):
        photo, wren, other = self.two_faces()
        self.save(photo, ["Regatta"])
        self.assertEqual((None, "manual"), self.row(wren)[:2])
        reply = self.save(photo, ["Regatta", PEOPLE + WREN])
        self.assertEqual((None, "manual"), self.row(wren)[:2], "a face was named from an old record")
        self.assertEqual((None, None), self.row(other)[:2], "the tag alone named the face that was never anybody's")
        self.assertNotIn("renamed_faces", reply)

    def test_control_z_in_tagpup_names_no_face_either(self):
        photo, wren, other = self.two_faces()
        self.bulk_tags([photo], remove=[PEOPLE + WREN])
        self.bulk_tags([photo], add=[PEOPLE + WREN])          # web/tagpup/undo.js: the undo re-adds through op tags
        self.assertEqual([(None, "manual"), (None, None)], [self.row(wren)[:2], self.row(other)[:2]])

    def test_tagpups_order_save_then_match_ends_with_the_other_face_the_person(self):
        photo, wren, other = self.two_faces()
        self.save(photo, ["Regatta"])
        self.save(photo, ["Regatta", PEOPLE + WREN])           # the page writes the tag first ...
        reply = self.post("face/match", {"face_id": other, "person_name": WREN, "page_writes_tags": True})   # ... then names
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertEqual([(None, "manual"), (WREN, "manual")], [self.row(wren)[:2], self.row(other)[:2]])

    def test_faces_page_orders_the_server_writes_the_tag_then_names_the_face(self):
        photo, wren, other = self.two_faces()
        self.save(photo, ["Regatta"])
        reply = self.faces_post("face/match", {"face_id": other, "person_name": WREN})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertEqual([(None, "manual"), (WREN, "manual")], [self.row(wren)[:2], self.row(other)[:2]])

    def test_naming_jobs_only_block_on_the_record(self):
        from tagpup.services import faces as faces_service
        from tagpup.services import faces_from_tags, identify
        reference = self.held("ref.jpg", [PEOPLE + WREN])
        self.face(reference, degrees=0, name=WREN, name_source="manual")
        photo, wren, other = self.two_faces()
        self.save(photo, ["Regatta"])
        self.save(photo, ["Regatta", PEOPLE + WREN])
        self.assertNotIn(other, faces_from_tags.plan(self.library).ids["faces"])
        proposed = faces_service.automatch_folder(self.library, self.folder, lambda: identify.decided_faces(self.library)[1])
        self.assertEqual(0, proposed.details["faces"], "Re-examine named a face as the person the owner took off this photo")
        self.assertEqual((None, None), self.row(other)[:2])
        self.assertEqual(0, tags_from_faces.plan(self.library, guesses=True).details["counts"]["people_to_write"],
                         "a tag is written for a named face: the photo's person was not put back")

    def test_historys_undo_of_the_removal_is_the_exact_inverse_and_names_the_face(self):
        photo, wren, other = self.two_faces()
        self.save(photo, ["Regatta"])
        removal = self.change_ids("save photo")[-1]
        unnamed = self.change_ids(UNNAMED)[-1]
        undone = journal_service.undo(self.library, removal, apply=True, fields=field_values.opened())
        self.assertEqual([], undone.errors, undone.errors)
        self.assertEqual({PEOPLE + WREN, "Regatta"}, set(self.tags(photo)))
        self.assertEqual([(WREN, "manual"), (None, None)], [self.row(wren)[:2], self.row(other)[:2]])
        self.assertEqual([{"id": wren, "name": WREN}], undone.details["renamed_faces"])
        self.assertTrue(journal_service.undo(self.library, unnamed, apply=True).refused, "undone twice")

    def test_a_decision_made_since_stops_the_inverse(self):
        photo, wren, other = self.two_faces()
        self.save(photo, ["Regatta"])
        removal = self.change_ids("save photo")[-1]
        db.write_with_connection(self.path, lambda conn: faces.name(conn, [wren], ODA))       # by hand, not journaled
        undone = journal_service.undo(self.library, removal, apply=True, fields=field_values.opened())
        self.assertEqual(ODA, self.row(wren)[0], "the owner's newer decision was overwritten")
        self.assertEqual({PEOPLE + WREN, "Regatta"}, set(self.tags(photo)), "the tag itself went back")
        self.assertIn("changed since", undone.details["faces_problem"])


class AnUndoStoppedPartWayFollowsTheFilesItPutBack(Case):
    """Apply All puts a person on two photos, each face named by the one-face rule; Ctrl+Z stops after the first file is put
    back (an error once it began: a share gone, ExifTool failing, file_changes.undo). The faces follow the files really put
    back: the first photo's at once, the second's when the library's settle puts its file back and finishes the undo --
    never while that settle meets the share away again, and never a face its photo names the person on again since.

    Break that fails it (#4216, run against the old code): tagpup/services/journal.py followed the faces only when the undo
    was not refused, and file_changes._finish never followed them."""

    def setUp(self):
        super().setUp()
        self.first, self.second = self.held("stop_001.jpg", ["Regatta"]), self.held("stop_002.jpg", ["Regatta"])
        self.on_first, self.on_second = self.face(self.first), self.face(self.second)
        self.change = self.apply_all([self.first, self.second], WREN)
        self.assertEqual([WREN, WREN], [self.row(face)[0] for face in (self.on_first, self.on_second)], "the one-face rule")

    def apply_all(self, photos, person):
        """Apply All of what a Suggest run offered (`person` on each of `photos`, kept as Suggest keeps it), through the page's
        route: the id of its change."""
        def offered(conn):
            added_folders.record(conn, self.folder, subfolders=False)
            for photo in photos:
                suggestions.put(conn, photo, {"tags": [], "people": [{"name": person, "score": 0.9}]})
        db.write_with_connection(self.path, offered)
        reply = self.client.post("/library/api/folder/auto-apply", json={"folder_path": self.folder, "photo_paths": photos})
        self.assertEqual((200, True), (reply.status_code, reply.get_json()["success"]), reply.get_json())
        return reply.get_json()["change"]

    def ctrl_z_stopping_after_the_first_file(self):
        """TagPup's Ctrl+Z (its one apply POST, web/tagpup/undo.js), the second file's put back failing on an error."""
        real, carried = file_changes._carry, []

        def the_share_goes(*args, **kwargs):
            carried.append(args[2].path)
            if len(carried) == 2:
                raise OSError("the share went away")
            return real(*args, **kwargs)

        with mock.patch.object(file_changes, "_carry", the_share_goes), self.assertLogs("tagpup", "ERROR"):
            reply = self.client.post("/library/api/history/%d/undo" % self.change, json={"apply": True})
        answer = reply.get_json()
        self.assertEqual((400, True, 1), (reply.status_code, answer["begun"], answer["changed"]), answer)
        put, left = carried
        self.assertEqual({paths.key(self.first), paths.key(self.second)}, {paths.key(put), paths.key(left)})
        return (self.on_first, self.on_second) if paths.key(put) == paths.key(self.first) else (self.on_second, self.on_first)

    def away(self, photo):
        """The share of `photo` stops answering its reads."""
        def read(path, _n):
            if paths.key(path) == paths.key(photo):
                raise files_table.away()
        self.files.on_read = read

    def settle(self):
        return file_changes.settle(self.library, field_values.opened())

    def test_the_face_of_the_file_put_back_is_unnamed_at_once_and_the_others_when_the_settle_finishes_the_undo(self):
        put, left = self.ctrl_z_stopping_after_the_first_file()
        self.assertEqual((None, "manual"), self.row(put)[:2], "the face of the file put back is still the person")
        self.assertEqual(WREN, self.row(left)[0], "the face of a file not put back was unnamed")
        self.assertEqual(1, len(self.change_ids(UNNAMED)))
        self.away(self.second if left == self.on_second else self.first)
        self.assertEqual(0, self.settle(), "a settle meeting the share away again finished the undo")
        self.assertEqual(WREN, self.row(left)[0], "the face of a file the settle could not put back was unnamed")
        self.files.on_read = None
        self.assertEqual(1, self.settle())
        self.assertEqual("undone", file_journal.change(self.path, self.change).status)
        self.assertEqual([(None, "manual"), (None, "manual")], [self.row(face)[:2] for face in (put, left)])
        self.assertEqual(2, len(self.change_ids(UNNAMED)), "the face unnamed at the stop was unnamed again by the settle")

    def test_a_person_put_back_on_the_first_photo_before_the_settle_stays_on_its_face(self):
        put, left = self.ctrl_z_stopping_after_the_first_file()
        self.away(self.second if left == self.on_second else self.first)
        named = self.faces_post("face/match", {"face_id": put, "person_name": WREN})   # the owner, in the Faces page
        self.assertEqual(200, named.status_code, named.get_json())
        self.assertEqual(WREN, self.row(put)[0])
        self.assertEqual("planned", file_journal.change(self.path, self.change).status, "the undo was finished meanwhile")
        self.files.on_read = None
        self.assertEqual(1, self.settle())
        self.assertEqual(((WREN, "manual"), (None, "manual")), (self.row(put)[:2], self.row(left)[:2]),
                         "the settle took the person the owner put back off their face, or left the other named")


class APersonPutOnAPhotoSaysTheFaceItNamed(Case):
    """The one-face rule (#788): a person put on a photo whose one face is still to be named names that face, and the reply of
    the save says which (`named_faces`, [{"id", "name"}]), as it says the faces a removal unnamed. The page reads the photo's
    faces again only when a reply lists one (web/tagpup/photo.js facesFollowReply): a keyword's lists none.

    Break that fails it: tagpup/store/photos.py follow_fields drops face_tags.name_photos' return."""

    def test_the_pill_and_the_undo_say_the_face_the_person_named_and_a_keyword_says_none(self):
        photo = self.held("one_001.jpg", ["Regatta"])
        face = self.face(photo)
        reply = self.save(photo, ["Regatta", "Trips/Lake"])
        self.assertNotIn("named_faces", reply, "a keyword named no face")
        reply = self.save(photo, ["Regatta", "Trips/Lake", PEOPLE + WREN])     # Add person on the open photo
        self.assertEqual(WREN, self.row(face)[0])
        self.assertEqual([{"id": face, "name": WREN}], reply["named_faces"])
        other = self.held("one_002.jpg", ["Regatta"])
        on_other = self.face(other)
        reply = self.bulk_tags([other], add=[PEOPLE + ODA])                    # web/tagpup/undo.js puts a person back so
        self.assertEqual([{"id": on_other, "name": ODA}], reply["named_faces"])


class ABulkEditStoppedPartWayFollowsTheFilesItWrote(Case):
    """A person taken off four selected photos in chunks of two (batches.CHUNK), stopped after the first chunk: by Cancel, by
    the share that stops answering, or killed and settled at the next start. The change is applied and undoable with the
    files it wrote, and the faces follow those files: a photo whose file lost the tag loses the person on its face, one not
    written keeps them (or, killed, the settle writes it and its face follows then). A second follow of the change unnames
    nothing; a follow that fails leaves the files written and says so; a save that renames its photo follows it too.

    Break that fails it (#4222, run against the old code): tagging.change_tags_of followed the faces only when the write
    was not refused, and file_changes._finish never followed a forward change it settled."""

    def setUp(self):
        super().setUp()
        chunk = mock.patch.object(batches, "CHUNK", 2)
        chunk.start()
        self.addCleanup(chunk.stop)
        self.photos = [self.held("part_%d.jpg" % n, [PEOPLE + WREN, "Regatta"]) for n in range(4)]
        self.on = [self.face(photo, name=WREN, name_source="manual") for photo in self.photos]

    def take_wren_off(self):
        """The bulk edit's tag write of the selection (POST /api/photos/write, op `tags`): its reply."""
        reply = self.client.post("/library/api/photos/write", json={
            "op": "tags", "changes": {photo: {"remove": [PEOPLE + WREN]} for photo in self.photos}})
        return reply.get_json()

    def names(self):
        return [self.row(face)[0] for face in self.on]

    def assert_followed(self, reply, n):
        """`n` of the four files were written, and the faces of those photos, and only those, lost the person."""
        written = [PEOPLE + WREN not in self.tags(photo) for photo in self.photos]
        self.assertEqual(n, sum(written), reply)
        self.assertEqual([None if each else WREN for each in written], self.names(),
                         "the faces did not follow the files the change wrote")
        self.assertEqual(sorted(face for face, each in zip(self.on, written) if each),
                         sorted(each["id"] for each in reply.get("unnamed_faces", [])), "the reply")

    def follows_once(self, change):
        """A second follow of `change`, and a settle, name and unname nothing."""
        names = self.names()
        again = face_people.follow_change(self.library, change)
        self.assertEqual((0, [], []), (again.changed, again.details["unnamed"], again.errors), "a second follow")
        self.assertEqual(0, file_changes.settle(self.library, field_values.opened()))
        self.assertEqual((names, 1), (self.names(), len(self.change_ids(UNNAMED))))

    def test_cancel_after_the_first_chunk(self):
        def cancel(_path, n):
            if n == 2:
                batches.current().stop.set()       # the owner's Cancel, as the first chunk's second file is written
        self.files.on_write = cancel
        reply = self.take_wren_off()
        self.assertEqual(({"after": 2, "of": 4}, 2), (reply["stopped"], reply["changed"]), reply)
        self.assertEqual("applied", file_journal.change(self.path, reply["change"]).status)
        self.assert_followed(reply, 2)
        self.follows_once(reply["change"])

    def test_a_share_that_stops_answering_after_the_first_chunk(self):
        carried = []

        def read(path, n):
            if n == 2:   # the write's own read of the file; the first was the plan's
                carried.append(path)
                if len(carried) == 3:
                    raise files_table.away()
        self.files.on_read = read
        reply = self.take_wren_off()
        self.assertEqual((False, 2), (reply["success"], reply["changed"]), reply)
        self.assertEqual("applied", file_journal.change(self.path, reply["change"]).status)
        self.assert_followed(reply, 2)
        self.follows_once(reply["change"])

    def test_killed_part_way_and_settled_at_the_next_start(self):
        seen = []

        def killed(step):
            if step == "file written":
                seen.append(step)
                if len(seen) == 3:
                    raise Killed(step)
        with mock.patch.object(file_changes, "_reached", side_effect=killed), self.assertRaises(Killed):
            tagging.change_tags_of(self.library, {photo: ([], [PEOPLE + WREN]) for photo in self.photos},
                                   field_values.opened(), stop_at_first_error=False)
        (change,) = self.change_ids(tagging.ADD_TO_ALL)
        db.write_with_connection(self.path, lambda conn: conn.execute("UPDATE changes SET owner = ? WHERE id = ?",
                                                                      (GONE, change)))
        self.assertEqual([WREN] * 4, self.names(), "the faces followed a change that is not finished")
        with self.assertLogs(file_changes.logger, "INFO"):
            self.assertEqual(1, file_changes.settle(self.library, field_values.opened()))
        self.assertEqual("applied", file_journal.change(self.path, change).status)
        self.assert_followed({"unnamed_faces": [{"id": face} for face in self.on]}, 4)
        self.follows_once(change)

    def test_a_follow_that_fails_leaves_the_files_written_and_says_so(self):
        with mock.patch.object(face_people, "follow_change", side_effect=RuntimeError("the faces are locked")), \
                self.assertLogs("tagpup", "WARNING"):
            reply = self.take_wren_off()
        self.assertEqual((True, 4), (reply["success"], reply["changed"]), reply)
        self.assertIn("could not be followed", reply["faces_problem"])
        self.assertEqual([WREN] * 4, self.names())

    def test_a_save_that_renames_its_photo_takes_the_person_off_its_face(self):
        photo = self.files.hold(self.photo("Regatta - 1.jpg", [PEOPLE + WREN, "Regatta"]), **{"XMP-xmpMM__PreservedFileName": ["IMG_0001.jpg"]})
        self.files.keep_tags(photo, [PEOPLE + WREN, "Regatta"])          # Smart-Renamed: its caption renames it
        face = self.face(photo, name=WREN, name_source="manual")
        result = tagging.save_photo(self.library, photo, "Start", ["Regatta"], None, field_values.opened(),
                                    "{grouping} - {index} - {caption}", base=page_writes.base(self.library, photo))
        self.assertEqual((True, []), (result.details.get("renamed"), result.errors), (result.refused, result.message()))
        self.assertEqual(((None, "manual"), [(paths.key(result.details["new_path"]),)]),
                         (self.row(face)[:2], [(paths.key(path),) for (path,) in self.look(
                             "SELECT p.path FROM faces f JOIN photos p ON p.id = f.photo_id WHERE f.id = ?", (face,))]))
        self.assertEqual([{"id": face, "name": WREN}], result.details["unnamed_faces"])


class TheQueryIsFast(Case):
    def test_a_photos_named_faces_are_not_found_through_the_index_of_every_named_face(self):
        photo = self.held("plan.jpg")
        self.face(photo, name=WREN)
        statements = []
        conn = db.connect(db.readonly_uri(self.path), uri=True)
        self.addCleanup(conn.close)
        conn.set_trace_callback(statements.append)
        faces.named_in_photo(conn, photo)
        faces.nobody_in_photo(conn, photo)
        conn.set_trace_callback(None)
        self.assertTrue(statements)
        for sql in statements:
            if sql.lstrip().upper().startswith(("SELECT", "WITH")):
                plan = " ".join(str(row[3]) for row in conn.execute("EXPLAIN QUERY PLAN " + sql))
                self.assertNotIn("idx_faces_identify", plan, sql)


if __name__ == "__main__":
    unittest.main()
