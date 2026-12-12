"""Who made each change, and a contributor's own History and Undo (Data, D2; docs/plans/logins-roles-and-public-access.md,
"Who made a change", "A contributor undoes only their own", cut 4).

The family sign in at the remote door and tag a photo; the owner tags it at this PC, which acts as the admin
(docs/plans/collections.md). Each change records who made it
(changes.actor: the login, never the display name), and History names them by the name the accounts file holds now. A
contributor lists only their own changes and undoes only their own: a change by the admin, or by this PC or before
accounts (no actor), is refused with a sentence and nothing changed. The admin and this PC see and undo every one. A
viewer reaches neither. Each test in a home of its own, through Flask's test client; the names are fictional.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup.core import actor  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.web import security  # noqa: E402


class TheFamilyTagAPhoto(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.contributor = self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        self.tern, _ = self.signed_in("tern")
        self.warden, _ = self.signed_in("warden")
        self.local = self.app(security.LOCAL_DOOR).test_client()
        self.mine = self.tag(self.tern, "Kite")
        self.admins = self.tag(self.warden, "Harbour")
        self.this_pcs = self.tag(self.local, "Meadow", remote=False)

    def tag(self, client, tag, remote=True):
        """`client` tags the photo; the change's id."""
        reply = client.post("/library/api/photos/write", base_url=REMOTE if remote else "http://localhost",
                            headers=SIGNED, json={"op": "tags", "group": tag,
                                                  "changes": {self.photo: {"id": self.photo_id, "add": [tag]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return self.newest()

    def newest(self):
        return self.rows("SELECT MAX(id) FROM changes")[0][0]

    def rows(self, sql, params=()):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def listed(self, client, remote=True):
        reply = client.get("/library/api/history", base_url=REMOTE if remote else "http://localhost")
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return {change["id"]: change for change in reply.get_json()["changes"]}

    def undo(self, client, change_id, apply=True, remote=True):
        return client.post("/library/api/history/%d/undo" % change_id, base_url=REMOTE if remote else "http://localhost",
                           headers=SIGNED, json={"apply": apply})

    def tags(self):
        (held,) = self.rows("SELECT tags FROM photos WHERE id = ?", (self.photo_id,))[0]
        return held

    def test_each_change_records_who_made_it_by_login_and_history_names_them(self):
        self.assertEqual([("tern",), ("warden",), ("warden",)], self.rows(
            "SELECT actor FROM changes WHERE id IN (?, ?, ?) ORDER BY id", (self.mine, self.admins, self.this_pcs)))
        listed = self.listed(self.warden)
        self.assertEqual(["Tern Holloway", "Ada Warden", "Ada Warden"],
                         [listed[change]["actor"] for change in (self.mine, self.admins, self.this_pcs)])
        self.assertEqual(listed, self.listed(self.local, remote=False), "this PC sees what the admin sees")

    def test_a_contributor_lists_and_undoes_only_their_own(self):
        listed = self.listed(self.tern)
        self.assertEqual([self.mine], list(listed))
        self.assertNotEqual(journal_service.NOT_YOURS, listed[self.mine]["why_not"], "theirs (a newer write of the file is first)")
        for theirs in (self.admins, self.this_pcs):
            with self.subTest(change=theirs):
                before = (self.tags(), self.rows("SELECT status, undone FROM changes ORDER BY id"))
                for apply in (False, True):
                    reply = self.undo(self.tern, theirs, apply)
                    self.assertEqual(400, reply.status_code)
                    self.assertIn(journal_service.NOT_YOURS, reply.get_json()["refused"])
                self.assertEqual(before, (self.tags(), self.rows("SELECT status, undone FROM changes ORDER BY id")),
                                 "nothing changed")
        # Their own, newest first: the two changes after it are undone by the admin, then theirs by them.
        for change in (self.this_pcs, self.admins):
            self.assertEqual(200, self.undo(self.warden, change).status_code)
        reply = self.undo(self.tern, self.mine)
        self.assertEqual((200, True), (reply.status_code, reply.get_json()["success"]), reply.get_json())
        self.assertNotIn("Kite", self.tags() or "")
        again = self.undo(self.tern, self.mine)   # a second tab's Undo of the same change
        self.assertEqual(400, again.status_code)
        self.assertNotIn(journal_service.NOT_YOURS, again.get_json()["refused"], "refused as undone, not as another's")

    def test_a_refusal_names_no_change_of_someone_else_to_a_contributor(self):
        """Their Kite change is refused because the admin's and this PC's came after it: they are told so, not which."""
        theirs = self.listed(self.tern)[self.mine]["why_not"]
        self.assertEqual(journal_service.ANOTHERS_WRITE, theirs)
        self.assertNotIn("change %d" % self.admins, theirs)
        self.assertIn("change %d" % self.admins, self.listed(self.warden)[self.mine]["why_not"], "the admin is told which")
        refused = self.undo(self.tern, self.mine).get_json()["refused"]
        self.assertNotIn("change %d" % self.admins, str(refused))

    def test_the_admin_undoes_a_contributors_change(self):
        for change in (self.this_pcs, self.admins, self.mine):
            reply = self.undo(self.warden, change)
            self.assertEqual((200, True), (reply.status_code, reply.get_json()["success"]), reply.get_json())

    def test_a_disabled_persons_changes_still_show_their_name(self):
        self.assertEqual(1, accounts.disable(self.accounts, self.contributor, by=self.admin).changed)
        self.assertEqual(401, self.tern.get("/library/api/history", base_url=REMOTE).status_code)
        self.assertEqual("Tern Holloway", self.listed(self.local, remote=False)[self.mine]["actor"])

    def test_a_contributor_opens_the_workbench_page_for_their_history_and_a_viewer_does_not(self):
        """History is a view of the workbench page: its files are a contributor's, each view's data its own need."""
        viewer, _ = self.signed_in("wren")
        for page in ("/library/workbench/", "/library/workbench/history.js", "/library/workbench/common/me.js"):
            with self.subTest(page=page):
                self.assertEqual(200, self.tern.get(page, base_url=REMOTE).status_code)
                self.assertEqual(403, viewer.get(page, base_url=REMOTE).status_code)
        self.assertEqual(403, self.tern.get("/library/api/settings", base_url=REMOTE).status_code, "Settings' data")

    def test_a_viewer_reaches_neither(self):
        viewer, _ = self.signed_in("wren")
        self.assertEqual(403, viewer.get("/library/api/history", base_url=REMOTE).status_code)
        self.assertEqual(403, self.undo(viewer, self.mine).status_code)
        self.assertIsNone(actor.current(), "no request leaves its person behind on the thread")


if __name__ == "__main__":
    unittest.main()
