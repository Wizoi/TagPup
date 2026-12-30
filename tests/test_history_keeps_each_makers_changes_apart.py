"""History keeps each maker's changes apart (Data, D29; docs/plans/door-hardening.md, DC1;
tagpup.services.journal.lines).

The writes of one action sent in chunks carry one token and are one line of History, undone together. A token is the
page's own, whatever the request sends, so a line is the token AND who made it: a contributor whose chunks carry the
token the admin's page used has a line of their own, under their own name, holding their writes alone, which they undo
without touching the admin's; the admin's line is the admin's, its maker the admin, whichever of the two wrote last; a
change made with no one signed in under the same token (a change before accounts) is a line of its own too. A line whose
older writes are past what History read at once is completed with its own maker's alone. Each test in a home of its own,
through Flask's test client, the changes made through the route the page posts to; the names are fictional.
"""
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup.files import field_values  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import tagging  # noqa: E402
from tagpup.store import db  # noqa: E402

TOKEN = "drain-7"


class OneTokenTwoMakers(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        self.tern, _ = self.signed_in("tern")
        self.warden, _ = self.signed_in("warden")
        # The contributor's own photo beside the admin's: neither's undo waits on the other's newer write of a file.
        self.theirs = os.path.join(self.home.root, "pier.jpg")
        shutil.copyfile(self.photo, self.theirs)
        conn = db.connect(self.library.path)
        try:
            self.theirs_id = photo_rows.add_read(conn, self.theirs, {})
            conn.commit()
        finally:
            conn.close()
        # Under the token, oldest first: a change with no one signed in, then the admin's and the contributor's in turn.
        self.nobodys = tagging.change_tags(self.library, [self.photo], ["Meadow"], [], field_values.opened(),
                                           group=TOKEN).details["change"]
        self.admins = [self.tag(self.warden, self.photo, self.photo_id, "Harbour")]
        self.mine = [self.tag(self.tern, self.theirs, self.theirs_id, "Kite")]
        self.admins.insert(0, self.tag(self.warden, self.photo, self.photo_id, "Quay"))
        self.mine.insert(0, self.tag(self.tern, self.theirs, self.theirs_id, "Pier"))

    def tag(self, client, photo, photo_id, tag):
        """`client` writes a chunk under TOKEN, as the page posts it; the change's id."""
        reply = client.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED,
                            json={"op": "tags", "group": TOKEN, "changes": {photo: {"id": photo_id, "add": [tag]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return self.rows("SELECT MAX(id) FROM changes")[0][0]

    def rows(self, sql, params=()):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def lines(self, client, query=""):
        reply = client.get("/library/api/history" + query, base_url=REMOTE)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()["changes"]

    def shown(self, lines):
        """Each line as (its id, who made it, the ids its Undo posts: its members, or its own id)."""
        return [(line["id"], line["actor"], [m["id"] for m in line["members"]] if "members" in line else [line["id"]])
                for line in lines]

    def undo_line(self, client, line):
        """The line's Undo, as the dialog makes it: each of its members posted newest first; each answer's (status, success)."""
        answers = []
        for member in line.get("members") or [{"id": line["id"]}]:
            reply = client.post("/library/api/history/%d/undo" % member["id"], base_url=REMOTE, headers=SIGNED,
                                json={"apply": True})
            answers.append((reply.status_code, reply.get_json()["success"]))
        return answers

    def tags_of(self, photo_id):
        return self.rows("SELECT tags FROM photos WHERE id = ?", (photo_id,))[0][0] or ""

    def test_the_admin_sees_one_line_for_each_maker_under_the_token_each_under_its_own_name(self):
        self.assertEqual([(self.mine[0], "Tern Holloway", self.mine), (self.admins[0], "Ada Warden", self.admins),
                          (self.nobodys, None, [self.nobodys])], self.shown(self.lines(self.warden))[:3])
        theirs, admins = self.lines(self.warden)[:2]
        self.assertEqual((TOKEN, 2, TOKEN, 2), (theirs["group"], theirs["writes"], admins["group"], admins["writes"]))
        self.assertEqual([(self.mine[0], "Tern Holloway", self.mine)], self.shown(self.lines(self.warden, "?by=tern")))

    def test_a_contributor_sees_their_own_line_alone_and_undoes_it_leaving_the_admins(self):
        listed = self.lines(self.tern)
        self.assertEqual([(self.mine[0], "Tern Holloway", self.mine)], self.shown(listed))
        self.assertEqual([(200, True), (200, True)], self.undo_line(self.tern, listed[0]))
        self.assertNotIn("Kite", self.tags_of(self.theirs_id))
        self.assertNotIn("Pier", self.tags_of(self.theirs_id))
        self.assertIn("Harbour", self.tags_of(self.photo_id), "the admin's writes under the token are not undone")
        admins = self.lines(self.warden)[1]
        self.assertEqual((self.admins[0], "Ada Warden", "applied", True, 2),
                         (admins["id"], admins["actor"], admins["status"], admins["undoable"], admins["writes"]))
        self.assertEqual([(200, True), (200, True)], self.undo_line(self.warden, admins))
        self.assertNotIn("Harbour", self.tags_of(self.photo_id))
        self.assertIn("Meadow", self.tags_of(self.photo_id), "the change with no one signed in is its own line, left")

    def test_a_line_completed_past_what_was_read_takes_its_own_makers_writes_alone(self):
        with mock.patch.object(journal_service, "READ_AT_ONCE", 2):
            self.assertEqual([(self.mine[0], "Tern Holloway", self.mine)], self.shown(self.lines(self.warden, "?limit=1")))
            self.assertEqual([(self.mine[0], "Tern Holloway", self.mine), (self.admins[0], "Ada Warden", self.admins)],
                             self.shown(self.lines(self.warden, "?limit=2")))


if __name__ == "__main__":
    unittest.main()
