"""A script pulls a public link's pictures past the day's mark; the owner's phone says "Somebody"; the admin opens Admin,
Sign-in and addresses and reads, in the events' Who column, which link it was and the name of who made it, never "Someone
unknown" (Integration, I104; docs/plans/door-hardening.md, DV4), and how long an event is kept, as the events' reply
says accounts.EVENTS_KEPT (I133; docs/plans/security-page.md, SP3b). In a real browser at 1440x900 and at 390x844,
nothing scrolling sideways: what jsdom cannot see is the table laid out on a phone.

The link is made as the product makes one (share_links.make) and its pictures are asked at the public door, whose
after_request writes the event (usage.served, accounts.mark_event). Chromium (Playwright) loads this PC's page, every
request answered by the app through Flask's test client: no port, no thread, in a home of its own. With
TAGPUP_SCREENSHOTS naming a folder, each width is saved there. Fictional names only.
"""
import datetime
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_person_keeps_collections import Collections  # noqa: E402
from test_a_stranger_opens_a_public_link import STRANGER  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_remote_door import REMOTE  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.services import accounts, alerts, security_settings, share_links, usage  # noqa: E402

SIGNIN = "/library/workbench/#admin/people/signin"


class TheAdminReadsWhichLinkPassedAMark(Collections):

    def setUp(self):
        super().setUp()
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        for patched in (mock.patch.object(usage, "_taken", usage._Taken()), mock.patch.object(security_settings, "MOST_FULL", 1),
                        mock.patch.object(usage._Writer, "_start", return_value="not started"),
                        mock.patch.object(alerts, "tell", return_value=True),
                        mock.patch.object(accounts, "EVENTS_KEPT", datetime.timedelta(days=30))):
            patched.start()
            self.addCleanup(patched.stop)
        self.errors = []

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        reply = self.local.open(where.path + ("?" + where.query if where.query else ""), base_url=LOCAL,
                                method=route.request.method, data=route.request.post_data, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def opened(self, viewport):
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        context.on("page", lambda page: page.on("pageerror", lambda error: self.errors.append(str(error))))
        context.route("**/*", self.answer)
        page = context.new_page()
        page.goto(LOCAL + SIGNIN)
        return page

    def test_the_events_name_the_link_and_its_maker_and_say_how_long_they_are_kept(self):
        trip = self.made(self.warden, "Lake trip")
        kites = [self.add_photo("Lake/%s.jpg" % name, {"XMP-xmpMM:DocumentID": "xmp.did:" + name}) for name in ("kite", "sail")]
        self.assertEqual(2, self.post(self.warden, "/add", {"id": trip, "photos": kites})[1]["added"])
        made = share_links.make(self.library, "warden", trip)
        public = self.app(public=True).test_client()
        for n in (1, 2):
            self.assertEqual(200, public.get("%s/i/%d" % (made["path"], n), base_url=REMOTE, headers=STRANGER).status_code)
        for name, viewport in (("desktop", DESKTOP), ("phone", PHONE)):
            with self.subTest(width=name):
                page = self.opened(viewport)
                rows = page.locator("tr[data-event]")
                rows.first.wait_for(timeout=SETTLED_MS)
                said = [rows.nth(at).locator("td").all_inner_texts() for at in range(rows.count())]
                marks = [cells for cells in said if cells[2] == accounts.MARK_PASSED]
                self.assertEqual([["Link %d, made by Ada Warden" % made["id"]]], [cells[1:2] for cells in marks], said)
                self.assertIn("through link %d, made by warden" % made["id"], marks[0][3])
                self.assertIn("Each is kept 30 days.", page.locator('[data-part="events"]').inner_text(),
                              "the length the server keeps, as its reply said it")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)
                folder = os.environ.get("TAGPUP_SCREENSHOTS")
                if folder:
                    page.screenshot(path=os.path.join(folder, "link-mark-%s.png" % name), full_page=True)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
