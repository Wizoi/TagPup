"""Adding a folder, the owner is told which of the library's roots holds it, or that none does (docs/plans/
set-roots-for-a-library.md, design 6; tagpup.services.roots.placer, through the real routes).

Manage folders lists a parent's subfolders (/api/folder/subfolders) and the Add dialog asks what the library holds of a
folder (/api/folder/membership); each answer carries `root`, `over_root` and the sentence the pages print, `root_said`.
A folder under no root may still be added (the owner's answer, 2026-12-03): it is said, not refused. The library here is
shaped like the owner's map: an outer root `pictures`, and `cross-country` and `parkrun` set inside it, where a folder
under an inner root is the deeper root's. A list of many folders reads the roots once, a folder on a share that does not
answer is placed without asking the share, and a library with no root says nothing of roots. Test libraries in a home
of their own.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402
from tagpup.web import app as web  # noqa: E402

WINDOWS = os.name == "nt"
OVER_BOTH = ["cross-country", "parkrun"]


@unittest.skipUnless(WINDOWS, "spellings below are Windows paths")
class AddingAFolderSaysItsRoot(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="folder_root_")
        self.base = os.path.join(self.home.root, "Photos")
        self.pictures = os.path.join(self.base, "Pictures")
        self.running = os.path.join(self.pictures, "Running")
        self.cross_country = os.path.join(self.running, "Cross Country")
        self.season = os.path.join(self.cross_country, "Season 2024")
        self.parkrun = os.path.join(self.running, "Parkrun")
        self.holidays = os.path.join(self.pictures, "Holidays")
        self.scans = os.path.join(self.base, "Scans")
        for folder in (self.season, self.parkrun, self.holidays, self.scans):
            os.makedirs(folder)
        made = library_actions.create(self.home.library("club.db"), root=("pictures", self.pictures),
                                      machine=runtimes.machine())
        self.assertFalse(made.refused, made.refused)
        library_actions.create(self.home.library("plain.db"))
        self.library = Library(self.home.library("club.db"))
        app = web.create_app("tagpup", startup=self.library, runtime=runtimes.Runtime())
        app.testing = True
        self.client = app.test_client()
        for name, place in (("cross-country", self.cross_country), ("parkrun", self.parkrun)):
            reply = self.client.post("/club/api/roots/add", json={"root": name, "location": place, "dry_run": False})
            self.assertEqual(200, reply.status_code, reply.get_json())

    def subfolders(self, parent, library="club"):
        reply = self.client.get("/%s/api/folder/subfolders" % library, query_string={"path": parent})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    def membership(self, folder, library="club"):
        reply = self.client.get("/%s/api/folder/membership" % library, query_string={"path": folder})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    @staticmethod
    def said(answer):
        return answer["root"], answer["over_root"], answer["root_said"]

    def test_manage_folders_says_each_folders_root_the_deeper_one_inside_another(self):
        above = self.subfolders(self.base)
        self.assertEqual((None, ["cross-country", "parkrun", "pictures"],
                          "over the root cross-country, over the root parkrun, over the root pictures"), self.said(above))
        rows = {row["name"]: self.said(row) for row in above["folders"]}
        self.assertEqual({
            "Pictures": ("pictures", OVER_BOTH, "under pictures, over the root cross-country, over the root parkrun"),
            "Scans": (None, [], "outside every root"),
        }, rows)

        running = self.subfolders(self.running)
        self.assertEqual(("pictures", OVER_BOTH, "under pictures, over the root cross-country, over the root parkrun"),
                         self.said(running))
        self.assertEqual({"Cross Country": ("cross-country", [], "under cross-country"),
                          "Parkrun": ("parkrun", [], "under parkrun")},
                         {row["name"]: self.said(row) for row in running["folders"]})

        # A folder at a root is that root's; one under the inner root is the inner's, not the outer's.
        at_root = self.subfolders(self.cross_country)
        self.assertEqual(("cross-country", [], "under cross-country"), self.said(at_root))
        self.assertEqual([("cross-country", [], "under cross-country")], [self.said(r) for r in at_root["folders"]])
        self.assertEqual([("pictures", [], "under pictures")],
                         [self.said(r) for r in self.subfolders(self.pictures)["folders"] if r["name"] == "Holidays"])

    def test_the_add_dialog_is_told_the_same(self):
        self.assertEqual((None, [], "outside every root"), self.said(self.membership(self.scans)))
        self.assertEqual(("cross-country", [], "under cross-country"), self.said(self.membership(self.season)))
        self.assertEqual(("pictures", OVER_BOTH, "under pictures, over the root cross-country, over the root parkrun"),
                         self.said(self.membership(self.running)))
        # Said as a warning under no root or over another root's place, as a note under one alone: the server's choice.
        self.assertEqual([True, False, True], [self.membership(folder)["root_warns"]
                                               for folder in (self.scans, self.season, self.running)])
        self.assertFalse(self.membership(self.scans, library="plain")["root_warns"], "no root, nothing to warn of")

    def test_a_library_with_no_root_says_nothing_of_roots(self):
        listed = self.subfolders(self.base, library="plain")
        self.assertEqual([(None, [], None)] * 3, [self.said(listed)] + [self.said(row) for row in listed["folders"]])
        self.assertEqual((None, [], None), self.said(self.membership(self.scans, library="plain")))

    def test_a_list_of_many_folders_reads_the_roots_once(self):
        for n in range(40):
            os.makedirs(os.path.join(self.holidays, "Trip %02d" % n))
        with mock.patch.object(store_roots, "roots_for", wraps=store_roots.roots_for) as reads:
            listed = self.subfolders(self.holidays)["folders"]
        self.assertEqual([("pictures", [], "under pictures")] * 40, [self.said(row) for row in listed])
        # The request's gate and the library's folders read them too, a few times, whatever the list's length.
        self.assertLess(reads.call_count, 10, "a read of the roots for each folder listed")

    def test_a_folder_on_a_share_that_does_not_answer_is_placed_without_asking_it(self):
        where = roots_service.placer(self.library)

        def asked(*args, **kwargs):
            raise AssertionError("the share was asked")
        with mock.patch.object(shares, "folder_state", asked), mock.patch.object(shares, "there", asked), \
                mock.patch.object(shares, "listing", asked), mock.patch.object(os, "stat", asked):
            self.assertEqual({"root": None, "over_root": [], "root_said": "outside every root", "root_warns": True},
                             where(r"\\nas\photos\Running"))
        # The pages' requests for it are answered at once with the share's sentence, as before.
        with mock.patch.object(shares, "folder_state", lambda *args, **kwargs: "unanswered"):
            listed = self.client.get("/club/api/folder/subfolders", query_string={"path": r"\\nas\photos\Running"})
            looked = self.membership(r"\\nas\photos\Running")
        self.assertEqual(503, listed.status_code)
        self.assertEqual((True, "the network share is away"), (looked["could_not_check"], looked["why"]))


if __name__ == "__main__":
    unittest.main()
