"""The owner, on Status at the private address, closes the public address during a flood and later opens it again
(Integration, I113; docs/plans/door-hardening.md, DH5b). Under Addresses the line says Open, beside it whether phone
alerts are set; Close the public address is asked first and pressed twice sends one close; the line then says Closed
and the public address answers its short sentence. Open the public address is asked first, and of an admin who signed
in more than 10 minutes ago it asks that they confirm it's them. A real browser (Chromium), a desk's width and a
phone's, the app answering through Flask's test client: no port, no thread. Fictional names. With
TAGPUP_SCREENSHOTS naming a folder, each width's page is saved there to be looked at.
"""
import datetime
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS  # noqa: E402
from test_the_admin_at_the_private_door_opens_status_in_a_browser import ThePrivateDoorInABrowser  # noqa: E402
from test_the_remote_door import HOST, PASSWORD, REMOTE  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, alerts, public_door  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

CLOSE, OPEN = "/api/activity/public-address/close", "/api/activity/public-address/open"


class TheOwnerClosesItFromStatus(ThePrivateDoorInABrowser):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST + ",public." + HOST,
                                                      "TAGPUP_PUBLIC_HOST": "public." + HOST}))
        self.enterContext(mock.patch.object(alerts, "tell", lambda kind, n=None: True))

    def status(self, viewport, phone=False):
        page = self.page(viewport, phone=phone)
        self.posts = []
        page.on("request", lambda request: self.posts.append(request.url[len(REMOTE):])
                if request.method == "POST" and "/public-address/" in request.url else None)
        page.goto(REMOTE + "/activity/")
        page.locator("#public-address-button").wait_for(timeout=SETTLED_MS)
        return page

    def says(self, page, state, button):
        page.wait_for_function(
            "([state, button]) => { const line = document.querySelector('#public-address-line');"
            " const pressed = document.querySelector('#public-address-button');"
            " return line && line.textContent.includes(state) && pressed.textContent === button && !pressed.disabled; }",
            arg=["Public address: " + state, button], timeout=SETTLED_MS)

    def closes_and_opens(self, viewport, width, phone, name):
        page = self.status(viewport, phone)
        self.says(page, "Open", "Close the public address")
        self.assertIn("Phone alerts: not set", page.locator("#address-body").inner_text())

        # Pressed twice before the question is answered: one question, one close.
        page.evaluate("() => { const b = document.querySelector('#public-address-button'); b.click(); b.click(); }")
        question = page.locator(".page-question")
        question.wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual(1, question.count())
        self.assertEqual([], self.posts, "nothing is sent before the answer")
        question.locator("button", has_text="Close the public address").click()
        self.says(page, "Closed", "Open the public address")
        self.assertEqual([CLOSE], self.posts)
        self.assertTrue(public_door.closed(self.home.data))
        self.assertEqual("", page.locator("#public-address-said").inner_text())
        self.assertNotIn("door", page.locator("#pane-now #address-body").inner_text().lower())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width, "wider than the screen")
        self.saved(page, "public-address-closed-%s.png" % name)

        # Later than the sign-in's 10 minutes: opening asks the admin to confirm it's them.
        later = accounts._now() + datetime.timedelta(minutes=30)
        with mock.patch.object(accounts, "_now", lambda: later):
            page.locator("#public-address-button").click()
            page.locator(".page-question button", has_text="Open the public address").click()
            box = page.locator(".confirm-box")
            box.wait_for(state="visible", timeout=SETTLED_MS)
            self.assertTrue(public_door.closed(self.home.data), "not opened before the confirm")
            self.saved(page, "public-address-confirm-%s.png" % name)
            box.locator(".confirm-box-password").fill(PASSWORD)
            box.locator("button", has_text="Confirm").last.click()
            self.says(page, "Open", "Close the public address")
        self.assertEqual([CLOSE, OPEN, OPEN], self.posts, "refused once for the confirm, then sent once more")
        self.assertFalse(public_door.closed(self.home.data))
        self.saved(page, "public-address-open-%s.png" % name)

    def test_at_a_desktops_width_the_owner_closes_it_and_opens_it_with_a_confirm(self):
        self.closes_and_opens(DESKTOP, DESKTOP["width"], False, "desktop")

    def test_at_a_phones_width_the_owner_closes_it_and_opens_it_with_a_confirm(self):
        self.closes_and_opens(PHONE, PHONE["width"], True, "phone")

    def test_through_a_proxy_on_this_pc_status_offers_no_button_and_says_where_to_press(self):
        made = web.create_app(startup=Library(self.home.library("library.db")), runtime=Runtime(),
                              door=security.LOCAL_DOOR)
        made.testing = True
        local = made.test_client()

        def proxied(route):
            where = urlsplit(route.request.url)
            if where.hostname != "localhost":
                route.abort()
                return
            asked = where.path + ("?" + where.query if where.query else "")
            reply = local.get(asked, base_url="http://localhost", headers={"X-Forwarded-For": "203.0.113.7"})
            kept = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
            route.fulfill(status=reply.status_code, headers=kept, body=reply.get_data())

        for viewport, phone, name in ((DESKTOP, False, "desktop"), (PHONE, True, "phone")):
            with self.subTest(name):
                context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
                self.addCleanup(context.close)
                page = context.new_page()
                page.route("**/*", proxied)
                page.goto("http://localhost/activity/")
                line = page.locator("#public-address-line")
                line.wait_for(timeout=SETTLED_MS)
                self.assertIn("To close it, open this page on this PC at 127.0.0.1", line.inner_text())
                self.assertEqual(0, page.locator("#public-address-button").count())
                self.assertIn("Phone alerts: not set", page.locator("#address-body").inner_text())
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"])
                self.saved(page, "public-address-proxied-%s.png" % name)

    def test_a_question_answered_cancel_changes_nothing(self):
        page = self.status(PHONE, True)
        page.locator("#public-address-button").click()
        page.locator(".page-question button", has_text="Cancel").click()
        self.says(page, "Open", "Close the public address")
        self.assertEqual([], self.posts)
        self.assertFalse(public_door.closed(self.home.data))


if __name__ == "__main__":
    unittest.main()
