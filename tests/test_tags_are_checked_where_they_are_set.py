"""A tag or a name that breaks the rules is refused where it is set, by both servers.

Nothing stopped one before. A tag holding "|" was written into a photo file, where
some programs read it as a break between levels and others as part of a name. The
rules themselves are tagpup.core.validation's, tested with the cases the pages share
(test_validation.py); this checks that every way in asks them, and that a refusal
writes nothing.

Only what is being set is checked. A photo already holding a bad tag from another
program still saves, and can lose it.

The photo is a real JPEG holding the keywords each test names, a copy of one made once (tests/corpus.py), and what a
write left in it is read back by ExifTool, the oracle: a JPEG's write is the library's own (docs/plans/
own-metadata-library.md, J3c), so a stand-in ExifTool would see nothing of it.
"""
import os
import sys
import unittest
from unittest.mock import patch

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.join(WORKSPACE_DIR, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import corpus  # noqa: E402
from face_rows import add_face  # noqa: E402
from handler_harness import Library  # noqa: E402
import page_writes  # noqa: E402
import faces_client  # noqa: E402
from test_file_journal import EXIFTOOL, field_of  # noqa: E402

from tagpup.store import db as tagpup_db  # noqa: E402

PIPE = 'A tag cannot contain "|": other programs read it as a break between levels. Use "/" instead.'


def subjects_of(path):
    """The photo's XMP:Subject as ExifTool reads it, in its order."""
    held = field_of(path, "XMP:Subject")
    return [] if held is None else held if isinstance(held, list) else [held]


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


class TagPupCase(unittest.TestCase):
    def setUp(self):
        self.lib = Library(self, "rules")
        self.db_path = self.lib.db_path
        self.lib.hold(self.lib.root)
        self.photo = os.path.join(self.lib.root, "IMG_0100.jpg")

    def holding(self, holds):
        """The photo, its keywords `holds` as another program wrote them; returns its bytes."""
        corpus.jpeg(self.photo, {"XMP:Subject": list(holds)} if holds else {"EXIF:Make": "TestCam"}, EXIFTOOL)
        return bytes_of(self.photo)

    def call(self, path, body):
        """Ask one route as the page would; return (status, what it sent: the JSON of a request that succeeded, or the
        sentence the page shows of one that did not: page_writes.why)."""
        status, reply = self.lib.post(path, body)
        return status, reply if reply.get("success") else page_writes.why(reply)

    def save(self, holds, title, tags):
        """The photo's save as its panel makes it (page_writes.save), and the answer (call): the panel's record read
        `holds` and no title, as the photo holds (holding)."""
        return self.call(page_writes.ROUTE, page_writes.save(self.lib.db_path, self.photo, title=title, tags=tags,
                                                             base={"tags": holds, "title": ""}))

    def tag(self, change):
        """The tag queue's chunk of the photo's `change` ({"add": [...], "remove": [...]}), and the answer (call)."""
        return self.call(page_writes.ROUTE, page_writes.tags({self.photo: change}))

    def assertWrote(self, status, reply):
        self.assertEqual(200, status, reply)
        self.assertIsInstance(reply, dict, "the write did not succeed: %s" % reply)

    def rows(self, sql, *params):
        return self.lib.rows(sql, params)


class TagPupRefuses(TagPupCase):
    def test_saving_a_photo_with_a_new_bad_tag_writes_nothing(self):
        before = self.holding(["Places/Harbour"])
        status, reply = self.save(["Places/Harbour"], "Harbour at dusk", ["Places/Harbour", "People|Rowan Thackeray"])
        self.assertEqual((status, reply), (400, PIPE))
        self.assertEqual(before, bytes_of(self.photo), "the refused save wrote the photo")

    def test_a_bad_tag_the_photo_already_holds_does_not_stop_a_save(self):
        # From another program. Refusing it would leave the photo unsaveable.
        self.holding(["Legacy|Keyword"])
        with patch("tagpup.files.metadata.title_filename", side_effect=lambda p, *rest: p):
            status, reply = self.save(["Legacy|Keyword"], "Harbour at dusk", ["Legacy|Keyword", "Places/Harbour"])
        self.assertWrote(status, reply)
        self.assertEqual(["Legacy|Keyword", "Places/Harbour"], subjects_of(self.photo))

    def test_adding_a_bad_tag_to_many_photos_writes_nothing(self):
        before = self.holding([])
        status, reply = self.tag({"add": ["Places//Harbour"]})
        self.assertEqual(status, 400)
        self.assertIn("empty level", reply)
        self.assertEqual(before, bytes_of(self.photo), "the refused tagging wrote the photo")

    def test_removing_a_bad_tag_is_still_allowed(self):
        self.holding(["Legacy|Keyword", "Places/Harbour"])
        status, reply = self.tag({"remove": ["Legacy|Keyword"]})
        self.assertWrote(status, reply)
        self.assertEqual(["Places/Harbour"], subjects_of(self.photo))

    def test_creating_a_bad_tag_creates_nothing(self):
        status, reply = self.call("/api/taxonomy/create", {"name": "People/Rowan\tThackeray"})
        self.assertEqual(status, 400)
        self.assertIn("control character", reply)
        self.assertEqual(self.rows("SELECT tag FROM tag_taxonomy"), [])

    def test_renaming_a_tag_takes_one_level(self):
        status, _ = self.call("/api/taxonomy/create", {"name": "Activity/Hiking"})
        self.assertEqual(status, 200)
        (node_id,), = self.rows("SELECT id FROM tag_taxonomy WHERE tag = 'Activity/Hiking'")

        status, reply = self.call("/api/taxonomy/rename", {"tag_id": node_id, "new_name": "Trail/Running"})
        self.assertEqual((status, reply),
                         (400, 'A name cannot contain "/": it separates the levels of a tag.'))
        self.assertEqual(sorted(t for (t,) in self.rows("SELECT tag FROM tag_taxonomy")),
                         ["Activity", "Activity/Hiking"])


LONG_TAG = "A tag cannot be longer than 500 bytes."
LONG_NAME = "A name cannot be longer than 500 bytes."


class ATagMadeOfItsLevelsHasASize(TagPupCase):
    """A tag's size is of its whole path: a name joined under a parent, or a branch renamed, made one of any length."""

    def tree(self):
        return sorted(t for (t,) in self.rows("SELECT tag FROM tag_taxonomy"))

    def make(self, name, parent=None):
        status, reply = self.call("/api/taxonomy/create", {"name": name, "parent_id": parent})
        self.assertEqual(200, status, reply)
        return reply["id"]

    def test_a_tag_added_under_a_long_one_is_refused(self):
        parent = self.make("Places/" + "q" * 480)
        before = self.tree()
        status, reply = self.call("/api/taxonomy/create", {"name": "r" * 100, "parent_id": parent})
        self.assertEqual((400, LONG_TAG), (status, reply))
        self.assertEqual(before, self.tree())

    def test_a_rename_that_grows_a_branch_past_the_size_writes_nothing(self):
        self.make("Places/Harbour wall")
        (node_id,), = self.rows("SELECT id FROM tag_taxonomy WHERE tag = 'Places'")
        before = self.holding(["Places/Harbour wall"]), self.tree()
        status, reply = self.call("/api/taxonomy/rename", {"tag_id": node_id, "new_name": "p" * 495})
        self.assertEqual((400, LONG_TAG), (status, reply))
        status, reply = self.call("/api/taxonomy/rename", {"tag_id": node_id, "new_name": "p" * 100000})
        self.assertEqual((400, LONG_NAME), (status, reply))
        self.assertEqual(before, (bytes_of(self.photo), self.tree()))


class ANewTagIsWrittenInItsOneSpelling(TagPupCase):
    """As the tag tree spells it. A typed "People / Rowan" was written with its spaces,
    beside the tree's People/Rowan -- two tags where there should be one."""

    def test_a_photo_save(self):
        self.holding(["Places/Harbour"])
        with patch("tagpup.files.metadata.title_filename", side_effect=lambda p, *rest: p):
            status, reply = self.save(["Places/Harbour"], "", ["Places/Harbour", "People / Rowan Thackeray"])
        self.assertWrote(status, reply)
        self.assertEqual(["Places/Harbour", "People/Rowan Thackeray"], subjects_of(self.photo))

    def test_a_tag_the_photo_already_holds_is_left_as_it_is(self):
        # Rewriting what another program wrote is not this save's business.
        self.holding(["Legacy / Keyword"])
        with patch("tagpup.files.metadata.title_filename", side_effect=lambda p, *rest: p):
            status, reply = self.save(["Legacy / Keyword"], "Harbour at dusk", ["Legacy / Keyword", "Places/Harbour"])
        self.assertWrote(status, reply)
        self.assertEqual(["Legacy / Keyword", "Places/Harbour"], subjects_of(self.photo))

    def test_adding_to_many_photos(self):
        self.holding([])
        status, reply = self.tag({"add": [" Places / Harbour "]})
        self.assertWrote(status, reply)
        self.assertEqual(["Places/Harbour"], subjects_of(self.photo))


class FacesPageCase(unittest.TestCase):
    """The same rules asked of the Faces page's app, on the same scratch library."""

    def setUp(self):
        self.lib = Library(self, "rules")
        self.db_path = self.lib.db_path
        self.lib.hold(self.lib.root)
        self.photo = os.path.join(self.lib.root, "IMG_0100.jpg")
        with open(self.photo, "wb") as f:
            f.write(b"not really a jpeg")
        self.requests = faces_client.Requests(faces_client.app_on(self.db_path))
        self.addCleanup(faces_client.forget, self.db_path)

    def call(self, path, body):
        """Ask one route as the page would; return (status, what it sent: the JSON, or
        an error's message)."""
        status, reply = self.requests.post(path, body)
        return status, reply["error"] if status != 200 and isinstance(reply, dict) else reply

    def rows(self, sql, *params):
        return self.lib.rows(sql, params)


class ANewTagIsWrittenInItsOneSpellingByFaces(FacesPageCase):
    def test_merging_into_a_tag(self):
        status, plan = self.call("/api/tags/merge", {"from": "Fernwick", "into": "School / Fernwick"})
        self.assertEqual(status, 200, plan)
        self.assertEqual(plan["into"], "School/Fernwick")


class FacesRefuses(FacesPageCase):
    def seed_face(self, name=None):
        conn = tagpup_db.connect(self.db_path)
        try:
            face_id = add_face(conn, os.path.abspath(self.photo), box="[]", name=name, prob=1.0)
            conn.commit()
        finally:
            conn.close()
        return face_id

    def test_naming_a_face_with_a_path_names_nobody(self):
        face_id = self.seed_face()
        status, reply = self.call("/api/face/match", {"face_id": face_id, "person_name": "People/Rowan Thackeray"})
        self.assertEqual(status, 400)
        self.assertIn('contain "/"', reply)
        self.assertEqual(self.rows("SELECT name FROM faces WHERE id = ?", face_id), [(None,)])

    def test_naming_many_faces_is_held_to_the_same_rule(self):
        face_id = self.seed_face()
        status, reply = self.call("/api/faces/match-bulk", {"face_ids": [face_id], "person_name": "Rowan|Thackeray"})
        self.assertEqual(status, 400)
        self.assertIn('contain "|"', reply)
        self.assertEqual(self.rows("SELECT name FROM faces WHERE id = ?", face_id), [(None,)])

    def test_renaming_a_person_is_held_to_the_same_rule(self):
        face_id = self.seed_face("Rowan Thackeray")
        status, reply = self.call("/api/person/rename",
                                  {"old_name": "Rowan Thackeray", "new_name": "Rowan\nThackeray"})
        self.assertEqual(status, 400)
        self.assertIn("control character", reply)
        self.assertEqual(self.rows("SELECT name FROM faces WHERE id = ?", face_id),
                         [("Rowan Thackeray",)])

    def test_a_face_named_with_a_name_past_the_size_names_nobody(self):
        # A name of a few hundred bytes is within a name's size and past a tag's once filed under People.
        face_id = self.seed_face()
        for name, why in (("y" * 100000, LONG_NAME), ("y" * 495, LONG_TAG)):
            for path, body in (("/api/face/match", {"face_id": face_id}),
                               ("/api/faces/match-bulk", {"face_ids": [face_id]})):
                status, reply = self.call(path, dict(body, person_name=name))
                self.assertEqual((400, why), (status, reply), path)
        self.assertEqual(self.rows("SELECT name FROM faces WHERE id = ?", face_id), [(None,)])
        self.assertEqual([], self.rows("SELECT tag FROM tag_taxonomy WHERE length(tag) > 500"))

    def test_merging_into_a_bad_tag_is_refused_before_the_plan(self):
        status, reply = self.call("/api/tags/merge", {"from": "Activity/Hiking", "into": "Activity|Trail"})
        self.assertEqual((status, reply), (400, PIPE))


if __name__ == "__main__":
    unittest.main()
