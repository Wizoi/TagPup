"""The owner hides a person from Today and then merges them into another person, in the tag tree or in TagTuner (#3937): Today
still hides that set of photos, since the list of hidden people now names the person kept, once, written in the transaction
of the tree edit that joins the two (tagpup.services.tags._retag, tagpup.services.today.follow_merge). Its History line
undoes as any change of the settings does: the list as it was, and refused, nothing written, when a later hide changed the
list since. A merge of a person nobody hid writes no line; a merge into a person already hidden lists them once; a merge cut
off part-way leaves the tree and the list both as they were. On the code before it the merged-away id stayed in the list,
hiding nobody, and the photos came back.

Photos are rows as the indexer records them (tests/view_library.py, tests/photo_rows.py add_read); the keyword writer is
stood in for as tests/test_people_by_id_tree.py stands in for it (the index told what each file holds), since what is
checked is the tree edit and the list; fictional names only.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from test_people_by_id_tree import stand_in_for_the_files  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.files import field_values  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import settings as settings_service  # noqa: E402
from tagpup.services import tags as tags_service  # noqa: E402
from tagpup.services import today  # noqa: E402
from tagpup.web import app as web  # noqa: E402

#: The same person filed twice (the merge the owner makes), and another.
RO, ROWAN, IVY = "People/Ro Thackeray", "People/Rowan Thackeray", "People/Ivy Brennock"
HIDDEN_PEOPLE = today.HIDDEN[today.PERSON]


class AMergeKeepsWhoTodayHides(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.path = self.vl.path
        stand_in_for_the_files(self)
        self.vl.tree(RO, ROWAN, IVY, face_root="People")
        self.ro, self.rowan, self.ivy = (self.vl.rows("SELECT id FROM tag_taxonomy WHERE tag = ?", tag)[0][0]
                                         for tag in (RO, ROWAN, IVY))
        self.ro_alone = self.vl.photo("2019", "ro.jpg", "2019:06:14 09:00:00", tags=[RO])
        self.group = self.vl.photo("2019", "both.jpg", "2019:06:14 11:00:00", tags=[RO, IVY])
        self.rowan_alone = self.vl.photo("2018", "rowan.jpg", "2018:06:14 10:00:00", tags=[ROWAN])
        self.ivy_alone = self.vl.photo("2017", "ivy.jpg", "2017:06:14 10:00:00", tags=[IVY])
        self.beach = self.vl.photo("2016", "beach.jpg", "2016:06:14 10:00:00")

    def shown(self):
        reply = self.client.get("/library/api/today", query_string={"md": "06-14", "year": "2026", "scope": "day"})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return {pick["id"] for card in reply.get_json()["years"] for pick in card["picks"]}

    def hide(self, person):
        reply = self.client.post("/library/api/today/hide", json={"person": person})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    def listed(self):
        return settings_service.read(self.vl.library).values[HIDDEN_PEOPLE]

    def lines(self):
        """The History lines of the library's settings, the newest first."""
        return [entry for entry in journal_service.history(self.vl.library, limit=100)["changes"]
                if entry["operation"] == settings_service.CHANGE]

    def merge_in_the_tree(self, source, target):
        """The tag tree's merge: the person's node deleted with "move" onto the other person's tag."""
        reply = self.client.post("/library/api/taxonomy/delete-confirm",
                                 json={"tag_id": source, "action": "move", "target_tag": target})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertTrue(reply.get_json()["success"], reply.get_json())

    def merge_in_tagtuner(self, source, target):
        tuner = web.create_app("tuner", startup=Library(self.vl.path), runtime=Runtime())
        tuner.testing = True
        reply = tuner.test_client().post("/library/api/tags/merge", json={"from": source, "into": target, "apply": True})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertTrue(reply.get_json()["applied"], reply.get_json())

    def test_a_hidden_person_merged_in_the_tree_stays_hidden_and_the_undo_puts_the_list_back(self):
        self.hide(self.ro)
        self.assertEqual({self.rowan_alone, self.ivy_alone, self.beach}, self.shown())

        self.merge_in_the_tree(self.ro, ROWAN)
        self.assertEqual([], self.vl.rows("SELECT id FROM tag_taxonomy WHERE id = ?", self.ro), "the two are one person")
        self.assertEqual(str(self.rowan), self.listed(), "the list names the person kept")
        self.assertEqual({self.ivy_alone, self.beach}, self.shown(), "their photos stay out of Today, the group photo too")
        self.assertEqual([{"id": self.rowan, "name": "Rowan Thackeray", "tag": ROWAN}],
                         self.client.get("/library/api/today/hidden").get_json()["people"])

        carried, hid = self.lines()
        self.assertEqual(({"settings": [HIDDEN_PEOPLE], "joined": 1}, {"settings": [HIDDEN_PEOPLE]}),
                         (carried["summary"], hid["summary"]), "History tells the merge's carry from the owner's hide")
        undone = self.client.post("/library/api/history/%d/undo" % carried["id"], json={"apply": True})
        self.assertEqual(200, undone.status_code, undone.get_json())
        self.assertEqual(str(self.ro), self.listed(), "undone from History, the list is as it was")

    def test_merged_in_tagtuner_into_a_person_already_hidden_they_are_listed_once(self):
        self.hide(self.ro)
        self.hide(self.ivy)
        self.hide(self.rowan)
        self.merge_in_tagtuner(RO, ROWAN)
        self.assertEqual("%d,%d" % (self.ivy, self.rowan), self.listed(), "the person kept once, where they were")
        self.assertEqual({self.beach}, self.shown())

    def test_a_merge_of_a_person_nobody_hid_writes_nothing_to_the_list(self):
        self.hide(self.ivy)
        before = len(self.lines())
        self.merge_in_tagtuner(RO, ROWAN)
        self.assertEqual((str(self.ivy), before), (self.listed(), len(self.lines())), "no History line, the list untouched")

    def test_the_undo_is_refused_once_a_later_hide_changed_the_list(self):
        self.hide(self.ro)
        self.merge_in_the_tree(self.ro, ROWAN)
        carried = self.lines()[0]["id"]
        self.hide(self.ivy)
        undone = journal_service.undo(self.vl.library, carried, apply=True, fields=field_values.opened())
        self.assertTrue(undone.refused, "a later change of the list refuses the undo")
        self.assertEqual("%d,%d" % (self.rowan, self.ivy), self.listed(), "nothing written")

    def test_a_merge_cut_off_in_its_tree_edit_leaves_the_tree_and_the_list_as_they_were(self):
        self.hide(self.ro)
        carry = today.follow_merge

        def carried_then_cut_off(conn, joined):
            carry(conn, joined)
            raise RuntimeError("the process ends")

        with mock.patch.object(today, "follow_merge", side_effect=carried_then_cut_off):
            with self.assertRaises(RuntimeError):
                tags_service.merge(self.vl.library, RO, ROWAN, field_values.opened(), apply=True)
        self.assertEqual([(self.ro,)], self.vl.rows("SELECT id FROM tag_taxonomy WHERE id = ?", self.ro))
        self.assertEqual((str(self.ro), 1), (self.listed(), len(self.lines())), "the list and its History as they were")

        self.assertTrue(tags_service.merge(self.vl.library, RO, ROWAN, field_values.opened(), apply=True).ok,
                        "made again, the merge finishes")
        self.assertEqual(str(self.rowan), self.listed())
        self.assertEqual({self.ivy_alone, self.beach}, self.shown())


if __name__ == "__main__":
    unittest.main()
