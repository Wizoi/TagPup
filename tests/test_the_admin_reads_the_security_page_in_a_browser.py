"""The admin reads Admin > Security in a real browser (Integration, I131; docs/plans/security-page.md, SP2): at this PC
the overview's fifth card, Security, is opened and every group of GET /api/activity/security is a section, every value a
row in the reply's order, each with its words, its default and where it is set -- a length and a limit in the reply's
own sentence, a number of bytes as web/common/sizes.js says it, no number typed by the page. What Settings, This PC no
longer holds (the sign-in events' and the looked-at days) is here, once. A read that fails says so, with Try again, and a
server handing over to a new version while the page asks is waited through. At the private address the admin, on a
desktop and on a phone, opens the same card; the public address's admin, held to contributor, is offered no Admin and
asks for none of it. At 1440x900 and at 390x844, nothing scrolling sideways. What jsdom cannot see: the layout, the
pages' own imports.

The admin changes a value there (I136; SP4c): at this PC a session's length is typed in hours and saved, pressed twice
one change, through a server handing over to a new version; the row says what the server wrote and that the phone was
not told, and a reload shows it kept, set in the security file (the page once failed on every row once a value was set
there); one past its bounds is refused in the server's words and nothing changes; Back to default puts the code's back.
What a hand-edited file holds but does not set is said at the top. Through a proxy on this PC every row is Locked. At
the private address, on a desktop and a phone, the admin who signed in more than 10 minutes ago confirms it's them in
the box first, and then the change is taken.

Chromium (Playwright) loads the pages, every request answered by the app through Flask's test client: no port, no
thread, in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each place at each width is saved there.
Fictional names only.
"""
import datetime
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

from test_the_remote_door import PASSWORD  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, security_settings  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

WORKBENCH = "/library/workbench/"
SECURITY = "/api/activity/security"
SET = "/api/activity/security/set"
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
    rows = page.eval_on_selector_all(".security-page .settings-row", "rows => rows.map(row => ({key: row.dataset.key, "
                                     "text: row.innerText, fields: row.querySelectorAll('.security-field').length, "
                                     "marks: [...row.querySelectorAll('.settings-label .settings-lock')].map(mark => mark.textContent)}))")
    values = {value["key"]: value for group in said["groups"] for value in group["values"]}
    for row in rows:
        value = values[row["key"]]
        test.assertIn("Default: ", row["text"])
        if value["editable"] is None:
            test.assertIn("Fixed in the code.", row["text"])
        field = bool(value["editable"]) and said["may_edit"]
        test.assertEqual(([] if field else ["Locked"], int(field)), (row["marks"], row["fields"]),
                         "a field where it may be changed, else Locked: %s" % row["key"])
    test.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)
    return said


def row_of(page, key):
    return page.locator('.security-page .settings-row[data-key="%s"]' % key)


def said_in(page, key, words):
    """The row of `key` says `words` in its answer's line."""
    row_of(page, key).locator(".security-said", has_text=words).wait_for(timeout=SETTLED_MS)


#: A server handing over to a new version, as it refuses a request meanwhile.
UPDATING = (503, {"X-TagPup-Updating": "1", "Retry-After": "0"}, {"success": False, "error": "TagPup is updating"})


class AtThisPC(StatusInABrowser):

    def served(self):
        app, self.home = web_client.app_for(self)
        self.enterContext(accounts.cheap_hashing_for_tests())
        self.accounts = accounts.file_in(self.home.data)
        accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD)   # the file a change is kept beside
        self.refusing = []   # what the security route answers next, first first, before the app does
        self.refusing_a_change = []   # the same of the change's route
        self.changes, self.proxied = [], False
        return app

    def answer(self, route):
        path = urlsplit(route.request.url).path
        waiting = {SECURITY: self.refusing, SET: self.refusing_a_change}.get(path)
        if path == SET:
            self.changes.append(route.request.post_data)
        if waiting:
            status, headers, body = waiting.pop(0)
            route.fulfill(status=status, headers={"Content-Type": "application/json", **headers}, body=json.dumps(body))
            return
        if self.proxied:   # as `tailscale serve` or a tunnel on this PC passes the request on: from this PC, proxied
            where = urlsplit(route.request.url)
            reply = self.client.open(where.path + ("?" + where.query if where.query else ""), base_url=LOCAL,
                                     method=route.request.method, data=route.request.post_data,
                                     headers={**route.request.headers, "X-Forwarded-For": "203.0.113.9"})
            route.fulfill(status=reply.status_code, body=reply.get_data(), headers={
                name: value for name, value in reply.headers.items() if name.lower() != "content-length"})
            return
        super().answer(route)

    def short_session(self):
        return {value["key"]: value for group in self.client.get(SECURITY).get_json()["groups"]
                for value in group["values"]}["short_session"]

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

    def test_the_admin_shortens_a_session_sees_it_kept_after_a_reload_and_is_refused_past_its_bounds(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                del self.changes[:]
                page = self.opened(LOCAL + WORKBENCH + "#admin/security", viewport)
                said = drawn(self, page, viewport)
                self.assertTrue(said["may_edit"])
                field = page.locator("#security-short_session")
                self.assertEqual("12", field.input_value(), "typed in hours, the unit of its step")
                self.assertIn("kept in " + said["file"], page.locator(".security-notes").inner_text())

                # Pressed twice while the server hands over to a new version: one change, once it answers.
                self.refusing_a_change[:] = [UPDATING]
                field.fill("2")
                page.evaluate("() => { const save = [...document.querySelectorAll("
                              "'.settings-row[data-key=short_session] .security-field button')][0]; save.click(); save.click(); }")
                said_in(page, "short_session", "Changed to 2 hours. The phone was not told.")
                self.assertEqual(2, len(self.changes), "refused once by the hand-over, then sent once more")
                self.assertEqual(([], 2 * 3600, "security file"),
                                 (self.refusing_a_change, self.short_session()["value"], self.short_session()["set_in"]))
                self.look(page, "security-changed-" + name)

                page.reload()
                drawn(self, page, viewport)
                self.assertEqual("2", field.input_value(), "kept, read again from the server")
                row = row_of(page, "short_session").inner_text()
                self.assertIn("Set in the security file.", row)
                self.assertIn("Now: 2 hours.", row)

                field.fill("13")
                row_of(page, "short_session").get_by_role("button", name="Save").click()
                refused = self.client.post(SET, json={"key": "short_session", "value": 13 * 3600}).get_json()["error"]
                said_in(page, "short_session", refused)
                self.assertEqual(("13", 2 * 3600), (field.input_value(), self.short_session()["value"]),
                                 "the value typed kept, nothing changed")
                self.look(page, "security-refused-" + name)

                # By keyboard: the row's button is gone once at its default, so its field takes the keyboard; another
                # row's typed value stays.
                page.locator("#security-long_session").fill("20")
                row_of(page, "short_session").get_by_role("button", name="Back to default").press("Enter")
                said_in(page, "short_session", "Back to its default, 12 hours. The phone was not told.")
                self.assertEqual("security-short_session", page.evaluate("document.activeElement.id"))
                self.assertEqual("20", page.locator("#security-long_session").input_value(), "typed, not saved")
                self.assertEqual("code", self.short_session()["set_in"], "a value at its default is not in the file")
                self.assertFalse(row_of(page, "short_session").get_by_role("button", name="Back to default").is_visible())
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"])
        self.assertEqual([], self.errors)

    def test_a_hand_edited_files_entries_are_said_at_the_top_and_through_a_proxy_every_row_is_locked(self):
        with open(security_settings.beside(self.accounts), "w", encoding="utf-8") as handle:
            json.dump({"version": security_settings.VERSION, "short_session": 99 * 3600, "shortest_walk": 3,
                       "long_session": 10 * 86400}, handle)
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                self.proxied = False
                page = self.opened(LOCAL + WORKBENCH + "#admin/security", viewport)
                said = drawn(self, page, viewport)
                notes = page.locator(".security-notes").inner_text()
                self.assertIn("holds 2 entries that set nothing", notes)
                for ignored in said["ignored"]:
                    self.assertIn("%s: %s" % (ignored["key"], ignored["why"]), notes)
                self.assertEqual(("12", "10"), (page.locator("#security-short_session").input_value(),
                                                page.locator("#security-long_session").input_value()))
                self.look(page, "security-hand-edited-" + name)

                self.proxied = True
                page = self.opened(LOCAL + WORKBENCH + "#admin/security", viewport)
                said = drawn(self, page, viewport)
                self.assertFalse(said["may_edit"])
                self.assertEqual(0, page.locator(".security-field").count())
                self.assertIn("10 days", row_of(page, "long_session").inner_text())
                self.look(page, "security-proxied-" + name)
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

    def test_the_admin_at_the_private_address_confirms_first_then_the_change_is_taken(self):
        for (name, viewport, phone), minutes, days in (
                (("desktop", DESKTOP, False), 30, 3), (("phone", PHONE, True), 60, 2)):
            with self.subTest(width=name):
                changes = []
                page = self.page(viewport, phone=phone)
                page.on("request", lambda request, into=changes: into.append(request.url)
                        if request.method == "POST" and request.url.endswith(SET) else None)
                page.goto(private.REMOTE + WORKBENCH + "#admin/security")
                drawn(self, page, viewport)
                # Later than the sign-in's (or the last confirm's) 10 minutes: a change asks the admin to confirm first.
                later = accounts._now() + datetime.timedelta(minutes=minutes)
                with mock.patch.object(accounts, "_now", lambda: later):
                    page.locator("#security-invite_lifetime").fill(str(days))
                    row_of(page, "invite_lifetime").get_by_role("button", name="Save").click()
                    box = page.locator(".confirm-box")
                    box.wait_for(state="visible", timeout=SETTLED_MS)
                    self.assertEqual(7 if name == "desktop" else 3, self.invite_lifetime(), "nothing changed before the confirm")
                    folder = os.environ.get("TAGPUP_SCREENSHOTS")
                    if folder:   # the box over the window, as the admin sees it, not the whole page under it
                        page.screenshot(path=os.path.join(folder, "security-confirm-%s.png" % name))
                    box.locator(".confirm-box-password").fill(PASSWORD)
                    box.locator("button", has_text="Confirm").last.click()
                    said_in(page, "invite_lifetime", "Changed to %d days. The phone was not told." % days)
                self.assertEqual((2, days), (len(changes), self.invite_lifetime()), "refused once for the confirm, then sent once more")
                self.saved(page, "security-private-changed-%s.png" % name)

    def invite_lifetime(self):
        said = self.admin.get(SECURITY, base_url=private.REMOTE).get_json()
        return {value["key"]: value for group in said["groups"] for value in group["values"]}["invite_lifetime"]["value"]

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
