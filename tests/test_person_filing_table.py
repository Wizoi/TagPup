"""A person Suggest names is filed, or left out, as a click on their chip does: one table for both.

The page's rule is resolveTagOrPerson and photoAlreadyHas (web/tagpup/tags.js, web/common/vocabulary.js); the
server's is tagpup.core.vocabulary.person_tag and same_person, expressed once and used by Apply All (held and
not held). tests/fixtures/person_filing.json is the table both are fed -- here Apply All of a real photo with real
ExifTool, in tests/frontend/person-filing-table.test.mjs a click on the chip -- so they cannot drift (#555).
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import damaged_photos  # noqa: E402
import library_dump  # noqa: E402
import own_home  # noqa: E402

from tagpup.files import field_values  # noqa: E402
from tagpup.core import fields  # noqa: E402
from tagpup.core import vocabulary  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tests import oracle  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import tagging  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import taxonomy as store_taxonomy  # noqa: E402

TABLE = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "person_filing.json"),
                       encoding="utf-8"))


def tags_in(path):
    with oracle.session() as et:
        return fields.field_values(et.get_tags([path], tags=["XMP:Subject"])[0].get("XMP:Subject"))


class ApplyAllFilesAPersonAsTheChipDoes(unittest.TestCase):
    def library_with(self, number, case):
        path = self.home.library("case%d.db" % number)
        library_actions.create(path)
        conn = db.connect(path)
        try:
            conn.execute("DELETE FROM tag_taxonomy")
            for name, has_face in case["roots"]:
                store_taxonomy.add_node(conn, name, root_has_face=has_face)
            for node in case["paths"]:
                store_taxonomy.add_node(conn, node)
            conn.commit()
        finally:
            conn.close()
        return Library(path)

    @staticmethod
    def tree(library):
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            return sorted(store_taxonomy.tags(conn))
        finally:
            conn.close()

    def test_the_table_for_a_folder_the_library_does_not_hold(self):
        self.run_table(held=False)

    def test_the_table_for_a_folder_it_holds(self):
        self.run_table(held=True)

    def run_table(self, held):
        self.home = own_home.for_test(self)
        for number, case in enumerate(TABLE["cases"]):
            with self.subTest(case["why"]):
                library = self.library_with(number, case)
                photo = os.path.join(self.home.root, "Share", "Case %d" % number, "wren.jpg")
                damaged_photos.whole_jpeg(photo, seed=number + 1)
                if held:
                    library_actions.record_added(library, [os.path.dirname(photo)])
                if case["file"]:
                    with oracle.session() as et:
                        et.set_tags([photo], tags={"XMP:Subject": case["file"]}, params=["-overwrite_original"])
                before = library_dump.dump(library.path)
                self.tree_before = self.tree(library)
                entry = {"tags": [], "people": [{"name": TABLE["name"], "score": 0.9}]}
                result = tagging.apply_suggestions(library, {photo: entry}, field_values.opened())
                if case["expect"] == "ask":
                    # With nobody to ask, Apply All refuses before it writes: it wrote the bare name, which names nobody.
                    self.assertTrue(result.refused, "written without asking")
                    self.assertIn(TABLE["name"], result.refused)
                    self.assertEqual(case["file"], tags_in(photo))
                else:
                    self.assertFalse(result.refused, result.refused)
                    wanted = case["file"] if case["expect"] == "already" else case["file"] + [case["expect"]]
                    self.assertEqual(wanted, tags_in(photo))
                if not held:   # a held write has its journal and rows, and the tag it wrote its node
                    self.assertEqual(before, library_dump.dump(library.path), "the library was changed")
                self.assertEqual(self.tree(library), self.tree_after(held, case["expect"]))

    def tree_after(self, held, expect):
        """The tree once Apply All has written: a tag written to a held photo that the tree lacks is given its node, and
        every missing level above it (tagging.give_nodes, DECISIONS 2026-10-11: every tag has an id); a folder the library
        does not hold, a refusal or a person already there leaves the tree as it was."""
        if not held or expect in ("ask", "already"):
            return self.tree_before
        return sorted(set(self.tree_before) | set(vocabulary.lineage(expect)))

    def test_a_photo_that_already_has_one_of_two_people_called_alike_asks_nothing(self):
        # #1409: the refusal of a name filed twice asked "add them on a photo, choosing which" of a photo that had, and
        # refused again. A photo whose file names one of those people has them.
        self.home = own_home.for_test(self)
        case = {"roots": [["People", 1], ["Family", 1]], "paths": ["People/Wren Okafor", "Family/Wren Okafor"]}
        library = self.library_with(0, case)
        photo = os.path.join(self.home.root, "Share", "Held", "wren.jpg")
        damaged_photos.whole_jpeg(photo, seed=7)
        with oracle.session() as et:
            et.set_tags([photo], tags={"XMP:Subject": ["Family/Wren Okafor"]}, params=["-overwrite_original"])
        library_actions.record_added(library, [os.path.dirname(photo)])
        entry = {"tags": [], "people": [{"name": TABLE["name"], "score": 0.9}]}
        result = tagging.apply_suggestions(library, {photo: entry}, field_values.opened())
        self.assertFalse(result.refused, result.refused)
        self.assertEqual(["Family/Wren Okafor"], tags_in(photo))


if __name__ == "__main__":
    unittest.main()
