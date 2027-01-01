"""The admin reads Admin > Security in a real browser (Integration, I131; docs/plans/security-page.md, SP2): at this PC
the overview's fifth card, Security, is opened and every group of GET /api/activity/security is a section, every value a
row in the reply's order, each with its words, its default and where it is set -- a length and a limit in the reply's
own sentence, a number of bytes as web/common/sizes.js says it, no number typed by the page. What Settings, This PC no
longer holds (the sign-in events' and the looked-at days) is here, once. A read that fails says so, with Try again, and a
server handing over to a new version while the page asks is waited through. At the private address the admin, on a
desktop and on a phone, opens the same card; the public address's admin, held to contributor, is offered no Admin and
asks for none of it. At 1440x900 and at 390x844, nothing scrolling sideways. What jsdom cannot see: the layout, the
pages' own imports.

Chromium (Playwright) loads the pages, every request answered by the app through Flask's test client: no port, no
thread, in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each place at each width is saved there.
Fictional names only.
"""
import json
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_admin_at_the_private_door_opens_status_in_a_browser as private  # noqa: E402
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import LOCAL, WIDTHS, StatusInABrowser  # noqa: E402
from test_signing_in_with_a_passkey import admin_by_passkey  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

WORKBENCH = "/library/workbench/"
SECURITY = "/api/activity/security"
#: Values moved from Settings, This PC to this page (home_status._fixed's old keys -> the catalogue's).
MOVED = {"sign_in_events_days": "events_kept", "looked_at_days": "detail_days"}


def drawn(test, page, viewport):
    """The Security page drawn from the server's reply: a section a group, a row a value, in its order, each saying its
    default and where it is set, within the window. The reply, as the page asked it."""
    page.locator("#tab-security[aria-selected=true]").wait_for(timeout=SETTLED_MS)
    page.locator(".security-page .settings-group").first.wait_for(timeout=SETTLED_MS)
    said = page.evaluate("fetch('%s').then(res => res.json())" % SECURITY)
    test.assertEqual([group["id"] for group in said["groups"]],
                     page.eval_on_selector_all(".security-page .settings-group", "all => all.map(each => each.dataset.group)"))
    for group in said["groups"]:
        section = page.locator('.security-page .settings-group[data-group="%s"]' % group["id"])
        test.assertEqual(group["title"], section.locator("h3").inner_text())
        test.assertEqual([value["key"] for value in group["values"]],
                         section.locator(".settings-row").evaluate_all("rows => rows.map(row => row.dataset.key)"))
    rows = page.eval_on_selector_all(".security-page .settings-row", "rows => rows.map(row => row.innerText)")
    test.assertTrue(all("Default: " in row and "Fixed in the code." in row for row in rows), rows[:3])
    marks = page.eval_on_selector_all(".security-page .settings-row", "rows => rows.map(row => "
                                      "[...row.querySelectorAll('.settings-label .settings-lock')].map(mark => mark.textContent))")
    test.assertEqual([["Locked"]] * len(rows), marks, "each row says it is not changed here")
    test.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)
    return said


def row_of(page, key):
    return page.locator('.security-page .settings-row[data-key="%s"]' % key)


class AtThisPC(StatusInABrowser):

    def served(self):
        app, self.home = web_client.app_for(self)
        self.refusing = []   # what the security route answers next, first first, before the app does
        return app

    def answer(self, route):
        if urlsplit(route.request.url).path == SECURITY and self.refusing:
            status, headers, body = self.refusing.pop(0)
            route.fulfill(status=status, headers={"Content-Type": "application/json", **headers}, body=json.dumps(body))
            return
        super().answer(route)

    def test_the_fifth_card_opens_every_group_and_each_value_is_said_from_the_reply(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                page = self.opened(LOCAL + WORKBENCH + "#admin", viewport)
                card = page.locator(".admin-card[data-page=security]")
                card.wait_for(timeout=SETTLED_MS)
                counted = page.evaluate("fetch('/api/activity/overview').then(res => res.json())")["security"]
                facts = card.locator(".admin-facts").inner_text()
                self.assertIn(str(counted["groups"]), facts)
                self.assertIn("{:,}".format(counted["values"]), facts)
                self.look(page, "security-overview-" + name)
                card.locator("h3 a").click()
                said = drawn(self, page, viewport)
                self.assertEqual(LOCAL + WORKBENCH + "#admin/security", page.url)
                self.assertEqual(counted["values"], sum(len(group["values"]) for group in said["groups"]))
                values = {value["key"]: value for group in said["groups"] for value in group["values"]}
                for key in ("account_limit", "short_session", "link_lifetimes", *MOVED.values()):
                    self.assertIn(values[key]["said"], row_of(page, key).inner_text(), "the reply's own sentence")
                for key in ("most_file", "most_body"):
                    words = page.evaluate("n => import('./common/sizes.js').then(sizes => sizes.sizeSaid(n))",
                                          values[key]["value"])
                    self.assertTrue(words)
                    self.assertEqual(words, row_of(page, key).locator(".settings-fixed").inner_text())
                self.assertEqual(", ".join("{:,}".format(size) for size in values["page_sizes"]["value"]),
                                 row_of(page, "page_sizes").locator(".settings-fixed").inner_text())
                self.look(page, "security-page-" + name)

                page.locator(".page-trail a").click()
                page.locator(".admin-card[data-page=settings] .admin-tabs a", has_text="This PC").click()
                page.locator('[data-group="pc"] .settings-row[data-key="snapshots_kept"]').get_by_text(
                    "Fixed in the code.").wait_for(timeout=SETTLED_MS)
                here = page.eval_on_selector_all('[data-group="pc"] .settings-row', "rows => rows.map(row => row.dataset.key)")
                self.assertEqual([], [key for key in MOVED if key in here], "shown in one place, Security")
        self.assertEqual([], self.errors)

    def test_a_read_that_fails_says_so_and_one_asked_while_the_server_hands_over_is_waited_through(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                self.refusing[:] = [(500, {}, {"success": False, "error": "The accounts file is locked."})]
                page = self.opened(LOCAL + WORKBENCH + "#admin/security", viewport)
                problem = page.locator(".security-page .validation-error")
                problem.get_by_text("The security values could not be read: The accounts file is locked.").wait_for(
                    timeout=SETTLED_MS)
                self.assertEqual(0, page.locator(".security-page .settings-row").count(), "none guessed")
                self.look(page, "security-unread-" + name)
                self.refusing[:] = [(503, {"X-TagPup-Updating": "1", "Retry-After": "0"},
                                     {"success": False, "error": "TagPup is updating"})] * 2
                problem.get_by_role("button", name="Try again").click()
                drawn(self, page, viewport)
                self.assertEqual([], self.refusing, "asked again through the hand-over")
                self.assertEqual("", problem.inner_text())
        self.assertEqual([], self.errors)


class AtTheOtherDoors(private.ThePrivateDoorInABrowser):

    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_PUBLIC_HOST": private.HOST}))
        super().setUp()

    def test_the_admin_at_the_private_address_reads_it_on_a_desktop_and_a_phone(self):
        for name, viewport, phone in (("desktop", DESKTOP, False), ("phone", PHONE, True)):
            with self.subTest(width=name):
                page = self.page(viewport, phone=phone)
                page.goto(private.REMOTE + WORKBENCH + "#admin")
                page.locator(".admin-card[data-page=security] h3 a").click()
                drawn(self, page, viewport)
                self.saved(page, "security-private-%s.png" % name)

    def test_the_public_addresss_capped_admin_is_offered_none_of_it(self):
        public = web.create_app(startup=Library(self.home.library("library.db")), runtime=Runtime(),
                                door=security.REMOTE_DOOR, public=True)
        public.testing = True
        self.who = admin_by_passkey(self.admin, public.test_client(), private.REMOTE)
        for name, viewport, phone in (("desktop", DESKTOP, False), ("phone", PHONE, True)):
            with self.subTest(width=name):
                page = self.page(viewport, phone=phone)
                asked = []
                page.on("request", lambda request, into=asked: into.append(urlsplit(request.url).path))
                page.goto(private.REMOTE + WORKBENCH + "#admin/security")
                page.locator(".view-missing").wait_for(timeout=SETTLED_MS)
                self.assertFalse(page.locator('.rail [data-rail="admin"]').is_visible())
                self.assertEqual(0, page.locator(".admin-card, .security-page").count())
                self.assertEqual([], [path for path in asked if path.startswith("/api/activity/")])
                self.saved(page, "security-public-%s.png" % name)


if __name__ == "__main__":
    unittest.main()
