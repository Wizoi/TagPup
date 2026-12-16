"""A guest opens a drop link's page (Views, V56; docs/plans/event-gathering.md, D2): the address the owner sent, opened on
a phone at the public door, answers the guest's page, its script and its stylesheet, under the public door's
Content-Security-Policy, with no script of its own inline and nothing of the library; the same at this PC's door, for the
owner's preview; a token no link has and a link the owner closed answer the same plain 404, and the private door has no
/s/ at all. What the page does with the answers it is given is tests/frontend/scenario-a-guest-drops-files.test.mjs.
Each in a home of its own through Flask's test client; fictional names only.
"""
import datetime
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.services import link_tokens  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import auth, security  # noqa: E402

PHONE = {"X-Forwarded-For": "203.0.113.40"}


def soon(days=7):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class AGuestOpensTheDropPage(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.public = self.app(public=True).test_client()
        self.local = self.app(door=security.LOCAL_DOOR).test_client()
        self.gathering = gather.write(gather.file_in(self.home.data), lambda conn: gather.add_gathering(
            conn, "library.db", "Events/Orchard supper", "2026-08-01T16:00:00Z", "2026-08-01T23:00:00Z",
            "Europe/Dublin", ("drop",), self.admin, "2026-07-28T09:00:00Z"))

    def admin_post(self, path, body):
        reply = self.local.post(path, base_url=LOCAL, headers=SIGNED, json=body)
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    def test_a_live_links_page_is_served_with_its_files_under_the_public_doors_policy(self):
        made = self.admin_post("/api/drop/make", {"gathering": self.gathering, "closes_at": soon()})
        self.assertEqual("/s/%s/drop" % made["token"], made["path"])
        page = self.public.get(made["path"], base_url=REMOTE, headers=PHONE)
        self.assertEqual(200, page.status_code)
        self.assertTrue(page.content_type.startswith("text/html"))
        for header, value in auth.HARDENING:
            self.assertEqual(value, page.headers.get(header), header)
        self.assertIn("no-store", page.headers["Cache-Control"])
        html = page.get_data(as_text=True)
        scripts = re.findall(r"<script\b([^>]*)>", html)
        self.assertEqual(['type="module" src="/s/drop.js"'], [attrs.strip() for attrs in scripts],
                         "one module from its own path, nothing inline")
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", html), "no inline handler: the policy refuses one")
        self.assertNotIn("{{origin}}", html)
        self.assertNotIn("Orchard", html, "nothing of the gathering or its folder")
        for name, kind in (("drop.js", "application/javascript"), ("drop.css", "text/css"), ("share.css", "text/css")):
            served = self.public.get("/s/" + name, base_url=REMOTE, headers=PHONE)
            self.assertEqual(200, served.status_code, name)
            self.assertTrue(served.content_type.startswith(kind), (name, served.content_type))
        self.assertEqual(200, self.local.get(made["path"], base_url=LOCAL).status_code, "the owner's preview at this PC")

    def test_an_unknown_or_closed_link_is_the_same_plain_404_and_the_private_door_has_none(self):
        made = self.admin_post("/api/drop/make", {"gathering": self.gathering, "closes_at": soon()})
        unknown = self.public.get("/s/%s/drop" % ("A" * 43), base_url=REMOTE, headers=PHONE)
        self.assertEqual((404, link_tokens.NO_SUCH), (unknown.status_code, unknown.get_data(as_text=True)))
        private = self.app().test_client().get(made["path"], base_url=REMOTE, headers=PHONE)
        self.assertEqual(404, private.status_code, "the private door answers no /s/")
        self.assertEqual(1, self.admin_post("/api/drop/close", {"gathering": self.gathering})["changed"])
        closed = self.public.get(made["path"], base_url=REMOTE, headers=PHONE)
        self.assertEqual((404, link_tokens.NO_SUCH), (closed.status_code, closed.get_data(as_text=True)))
        self.assertTrue(closed.content_type.startswith("text/plain"))
        self.assertEqual(410, self.public.get(made["path"] + "/data", base_url=REMOTE, headers=PHONE).status_code,
                         "an open page asking its data is told the link closed")


if __name__ == "__main__":
    unittest.main()
