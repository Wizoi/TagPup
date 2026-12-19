"""The owner reopens a gathering whose folder the library holds (docs/plans/gather-redesign.md, V1; Views scenario V59):
TagPup's own grid lists the gathering through /api/library/ids and /api/library/cards, kind `gathering`. The folder's
photos are in it, marked `in_folder`, a candidate imported from it once, as the library photo it became; the new
candidates beside them, each by its id negated; no id twice; one total order across equal times, either way; Show and
Set aside narrow it on the server, a candidate the library has or taken outside the dates under its Set aside alone. A gathering finished while its view is open still answers what it held (no picture);
another library's gathering, a union or a search holding one, and an order but Date Taken are refused; a home with no
gather file yet is an empty view. A library in a home of its own, Flask's test client."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.runtime import Runtime  # noqa: E402
from tagpup.store import gather, gather_duplicates, gather_imports, gather_review, photos  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402
from tagpup.web import app as web  # noqa: E402

LOCAL = "http://localhost:8090"
SIGNED = {"X-TagPup": "1"}
AT = "2026-11-22T09:00:00Z"
#: The party's day in Chicago, as UTC instants: 2026-11-21 00:00 to 23:59:59 local.
START, END = "2026-11-21T06:00:00Z", "2026-11-22T05:59:59Z"


class ReopeningAGathering(unittest.TestCase):
    def setUp(self):
        self.vl = ViewLibrary(self, "harbour")
        self.folder = os.path.join(self.vl.pictures, "Harbour Day")
        os.makedirs(self.folder)
        photo_rows.hold(self.vl.conn, self.folder)
        self.vl.conn.commit()
        self.gather_path = gather.file_in(self.vl.home.data)
        app = web.create_app(startup=self.vl.library, runtime=Runtime())
        app.testing = True
        self.client = app.test_client()

    # ---- what the owner has: a folder of photos, a gathering of it, candidates in every state ----

    def seed(self):
        # 10:00 in Chicago is 16:00 UTC: the first photo and two candidates share that time exactly.
        self.cake = self.vl.photo("Harbour Day", "cake.jpg", taken="2026:11:21 10:00:00")
        self.boats = self.vl.photo("Harbour Day", "boats.jpg", taken="2026:11:21 12:30:00")
        self.saved = self.vl.photo("Harbour Day", "saved.jpg", taken="2026:11:21 09:00:00")   # imported from the gathering
        self.undated_photo = self.vl.photo("Harbour Day", "scan.jpg")
        row_folder = store_roots.to_row(self.vl.conn, self.folder)

        def work(conn):
            gid = gather.add_gathering(conn, self.vl.library.file_key, row_folder, START, END, "America/Chicago",
                                       ["drop"], 1, AT)
            guest = gather.add_contributor(conn, gid, "Wren Halloway", "drop", AT)

            def sent(name, taken_at, kind="photo"):
                cid = gather.add_candidate(conn, gid, guest, "drop", "held-" + name, "sha-" + name, 1000, kind, AT,
                                           taken_at=taken_at)
                conn.execute("UPDATE candidates SET original_name = ? WHERE id = ?", (name, cid))
                return cid
            ids = {
                "pending": sent("a.jpg", "2026-11-21T16:00:00Z"),
                "pending_tie": sent("b.jpg", "2026-11-21T16:00:00Z"),
                "kept": sent("c.jpg", "2026-11-21T17:00:00Z"),
                "rejected": sent("d.jpg", "2026-11-21T18:00:00Z", "video"),
                "outside": sent("e.jpg", "2026-11-25T18:00:00Z"),
                "in_library": sent("f.jpg", "2026-11-21T19:00:00Z"),
                "near": sent("g.jpg", "2026-11-21T19:00:01Z"),
                "undated": sent("h.jpg", None),
                "imported": sent("saved.jpg", "2026-11-21T15:00:00Z"),
                "twin": sent("a-again.jpg", "2026-11-21T16:00:00Z"),
            }
            gather.set_status(conn, ids["kept"], gather.APPROVED)
            gather.set_status(conn, ids["rejected"], gather.REJECTED)
            self.assertEqual(1, gather_duplicates.mark_in_library(conn, ids["in_library"], self.boats))
            self.assertTrue(gather_duplicates.mark_duplicate(conn, ids["twin"], ids["pending"]))
            gather_duplicates.restack(conn, (ids["near"], ids["kept"]), ids["near"])
            gather.set_status(conn, ids["imported"], gather.APPROVED)
            self.assertTrue(gather_imports.placed(conn, ids["imported"], self.vl.library.file_key, self.saved))
            self.assertEqual((self.vl.library.file_key, self.saved), gather_imports.imported(conn, ids["imported"], AT))
            other = gather.add_gathering(conn, "another-library.db", None, START, END, "UTC", ["drop"], 1, AT)
            return gid, ids, other
        self.gid, self.c, self.other = gather.write(self.gather_path, work)

    def ids(self, expect=200, **query):
        reply = self.client.get("/harbour/api/library/ids", base_url=LOCAL,
                                query_string=dict({"kind": "gathering", "value": self.gid}, **query))
        self.assertEqual(expect, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def cards(self, ids, gathering=None, expect=200):
        reply = self.client.get("/harbour/api/library/cards", base_url=LOCAL, query_string={
            "kind": "gathering", "value": gathering or self.gid, "ids": ",".join(str(each) for each in ids)})
        self.assertEqual(expect, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    # ---- the scenarios ----

    def test_reopened_its_folder_photos_and_the_new_candidates_each_once_in_one_total_order(self):
        self.seed()
        c = self.c
        oldest = self.ids(order="taken")
        # By the time in UTC; at 16:00 the library photo first, then the candidates by id; the undated after.
        # Not the candidate the library has nor the one taken outside the dates: they are set aside.
        dated = [self.saved, self.cake, -c["pending"], -c["pending_tie"], -c["kept"], -c["rejected"], self.boats,
                 -c["near"]]
        # The folder's undated rows (holding the folder made one too), by id, then the undated candidate.
        undated = sorted(row[0] for row in self.vl.rows("SELECT id FROM photos WHERE taken IS NULL")) + [-c["undated"]]
        self.assertIn(self.undated_photo, undated)
        self.assertEqual(dated + undated, oldest["ids"])
        self.assertEqual(len(oldest["ids"]), len(set(oldest["ids"])), "no id twice")
        self.assertNotIn(-c["imported"], oldest["ids"], "an imported candidate is shown as the library photo it became")
        total = len(dated) + len(undated)
        self.assertEqual((total, total, True, len(undated)),
                         (oldest["total"], oldest["of"], oldest["complete"], oldest["undated"]))
        self.assertEqual([{"month": "2026-11", "count": 8}], oldest["months"])
        self.assertEqual([-c["rejected"]], oldest["videos"])
        newest = self.ids()   # no order: newest first, the undated still after, each part the other way
        self.assertEqual(dated[::-1] + undated[::-1], newest["ids"])

        cards = {card["id"]: card for card in self.cards(oldest["ids"][:6])["cards"]}
        self.assertTrue(cards[self.cake]["in_folder"])
        self.assertEqual("cake.jpg", cards[self.cake]["name"])
        candidate = cards[-c["pending"]]
        self.assertEqual({"id": -c["pending"], "candidate": c["pending"], "name": "a.jpg", "path": "",
                          "taken": "2026:11:21 10:00:00", "media": "photo", "status": "pending", "source": "drop",
                          "contributor": "Wren Halloway", "in_folder": False, "out_of_window": False,
                          "thumb": "/api/gather/picture?candidate=%d&view=thumb" % c["pending"], "caption": "",
                          "describable": True},
                         {key: candidate[key] for key in ("id", "candidate", "name", "path", "taken", "media", "status",
                                                          "source", "contributor", "in_folder", "out_of_window", "thumb",
                                                          "caption", "describable")})
        self.assertNotIn("tags", candidate, "the grid edits no tag: its card carries none to send back")
        self.assertEqual(c["near"], cards[-c["kept"]]["stack"])
        # The pencil follows the server's one rule (gather_review._DESCRIBABLE): a kept one is described, a rejected one not.
        self.assertEqual((True, False), (cards[-c["kept"]]["describable"], cards[-c["rejected"]]["describable"]))

    def test_show_and_set_aside_narrow_it_on_the_server(self):
        self.seed()
        c = self.c
        said = lambda **query: self.ids(order="taken", **query)["ids"]   # noqa: E731
        self.assertEqual([-c["pending"], -c["pending_tie"], -c["near"], -c["undated"]], said(show="undecided"),
                         "the one taken outside the dates is set aside, not undecided")
        self.assertEqual([-c["kept"]], said(show="kept"))
        self.assertEqual([-c["rejected"]], said(show="rejected"))
        self.assertEqual([self.saved], said(show="saved"), "the photo its import became: no candidate, no folder photo")
        self.assertEqual([-c["in_library"]], said(aside="library"))
        self.assertEqual([-c["outside"]], said(aside="dates"))
        self.assertEqual([-c["outside"]], said(show="undecided", aside="dates"))
        self.assertEqual([-c["kept"], -c["near"]], said(aside="near"))
        self.assertEqual([-c["near"]], said(show="undecided", aside="near"))
        self.assertEqual([-c["rejected"]], said(media="video"))
        # What no Set aside leaves out is counted for the page to name, whatever the Show, of the kind shown.
        for show in ("all", "kept"):
            self.assertEqual({"library": 1, "dates": 1}, self.ids(order="taken", show=show)["set_aside"])
        self.assertEqual({"library": 0, "dates": 0}, self.ids(order="taken", media="video")["set_aside"])
        for show in ("all", "undecided", "kept", "rejected"):
            for aside in ("", "library", "dates", "near"):
                self.assertNotIn(-c["twin"], said(show=show, aside=aside), "a duplicate of a candidate shown is not")
        self.ids(expect=400, show="maybe")
        self.ids(expect=400, order="name")
        reply = self.client.get("/harbour/api/library/ids", base_url=LOCAL,
                                query_string={"kind": "folder", "folder": self.folder, "show": "kept"})
        self.assertEqual(400, reply.status_code, "Show is a gathering's alone")
        photos.forget_photo(self.vl.path, self.vl.path_of(self.saved))   # deleted from the library since its Save
        self.assertEqual([], said(show="saved"), "a saved photo the library no longer has is not listed")

    def test_a_copy_taken_outside_the_dates_is_set_aside_once(self):
        self.seed()
        c = self.c

        def work(conn):
            guest = conn.execute("SELECT id FROM contributors WHERE gathering_id = ?", (self.gid,)).fetchone()[0]
            cid = gather.add_candidate(conn, self.gid, guest, "drop", "held-both", "sha-both", 1000, "photo", AT,
                                       taken_at="2026-11-25T19:00:00Z")
            self.assertEqual(1, gather_duplicates.mark_in_library(conn, cid, self.cake))
            return cid
        both = gather.write(self.gather_path, work)
        reply = self.ids(order="taken")
        self.assertEqual({"library": 2, "dates": 1}, reply["set_aside"], "counted in one bucket: the library's")
        self.assertEqual(sorted([-c["in_library"], -both]), sorted(self.ids(order="taken", aside="library")["ids"]))
        self.assertEqual([-c["outside"]], self.ids(order="taken", aside="dates")["ids"])
        # Every candidate is shown, or counted once: the numbers add up to the gathering's.
        self.assertEqual(3, sum(reply["set_aside"].values()))

    def test_finished_while_its_view_is_open_it_answers_what_it_held(self):
        self.seed()
        before = self.ids()
        gather.write(self.gather_path, lambda conn: gather_review.finish(conn, self.gid, AT))
        after = self.ids()
        self.assertEqual(before["ids"], after["ids"])
        cards = {card["id"]: card for card in self.cards(after["ids"])["cards"]}
        self.assertEqual(len(after["ids"]), len(cards))
        self.assertIsNone(cards[-self.c["pending"]]["thumb"], "its held file was let go: no picture to ask for")
        self.assertTrue(cards[self.cake]["thumb"])

    def test_another_librarys_gathering_a_union_and_a_search_are_refused(self):
        self.seed()
        reply = self.client.get("/harbour/api/library/ids", base_url=LOCAL,
                                query_string={"kind": "gathering", "value": self.other})
        self.assertEqual(404, reply.status_code)
        self.cards([-1], gathering=self.other, expect=404)
        member = {"kind": "gathering", "value": str(self.gid)}
        for body in ({"kind": "any_of", "value": [member, {"kind": "year", "value": "2026"}]},
                     {"kind": "search", "value": {"all_of": [member], "words": "cake"}}):
            reply = self.client.post("/harbour/api/library/ids", base_url=LOCAL, headers=SIGNED, json=body)
            self.assertEqual(400, reply.status_code, body["kind"])
        reply = self.client.post("/harbour/api/library/selection/tally", base_url=LOCAL, headers=SIGNED,
                                 json={"source": member, "excluded": []})
        self.assertEqual(400, reply.status_code, "a gathering is no selection of the library's photos")

    def test_no_gather_file_yet_is_an_empty_view(self):
        self.gid = 1
        self.assertFalse(os.path.exists(self.gather_path))
        reply = self.ids()
        self.assertEqual(([], 0, {"library": 0, "dates": 0}), (reply["ids"], reply["total"], reply["set_aside"]))
        self.assertEqual([], self.cards([-1])["cards"])


if __name__ == "__main__":
    unittest.main()
