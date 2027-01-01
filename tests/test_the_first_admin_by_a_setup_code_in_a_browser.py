"""The owner pastes the setup code at the private address's /signin#setup in a real browser and signs in as the admin
it made (Integration, I91; docs/plans/linux-install.md, "The setup code").

What the Flask tests cannot see: the page opened at the address the start printed asks for the code, a login, a name and
a password, and asks nothing of the door but its own files while nobody has an account (the providers and the passkey,
which would be 503, are not asked), each answered; the notes for signing in are not shown, and the footer's pages open;
a wrong code is told in the server's sentence and the form stays; the right one
shows the sign-in form with the login filled in, and signing in goes on to the site. At a desk's width and a phone's.
The printed address opened again after the admin was made (the line stays in the container's log) shows the sign-in
form, saying the admin is made already, not a form that can never work.
Chromium (Playwright) loads the page, every request answered by the private door through Flask's test client: no port,
no thread. Each in a home of its own; fictional names and example.org only.
"""
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_first_admin_by_a_setup_code import HOST, PASSWORD, PRIVATE_URL, AContainersFirstStart  # noqa: E402

from tagpup.services import accounts  # noqa: E402


class TheSetupPageInABrowser(AContainersFirstStart):
    def setUp(self):
        super().setUp()
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        self.client = self.private.test_client()
        self.asked, self.answered = [], []

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != HOST:
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        request = route.request
        self.asked.append((request.method, where.path))
        headers = {name: value for name, value in request.headers.items()
                   if name.lower() in ("content-type", "x-tagpup", "origin", "cookie")}
        reply = self.client.open(asked, method=request.method, base_url=PRIVATE_URL, headers=headers,
                                 data=request.post_data_buffer)
        kept = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        self.answered.append((request.method, where.path, reply.status_code))
        route.fulfill(status=reply.status_code, headers=kept, body=reply.get_data())

    def page(self, viewport):
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        page.goto(PRIVATE_URL + "/signin#setup")
        page.locator("#setup-form").wait_for(timeout=SETTLED_MS)
        return page

    def shot(self, page, name):
        scratch = os.environ.get("TAGPUP_SHOTS")
        if scratch:
            page.screenshot(path=os.path.join(scratch, name), full_page=True)

    def walk(self, viewport, login):
        code = self.start()
        page = self.page(viewport)
        self.assertFalse(page.locator("#signin").is_visible(), "the sign-in form waits for the admin")
        self.assertFalse(page.get_by_text("Forgot your password?").is_visible(), "nobody was invited yet")
        self.assertFalse(page.get_by_text("Having trouble with a passkey?").is_visible(), "the admin is made by password")
        self.shot(page, "setup-%d.png" % viewport["width"])
        footer = page.eval_on_selector_all(".door-footer a", "links => links.map(link => link.href)")
        self.assertEqual(4, len(footer))
        opened = page.evaluate("links => Promise.all(links.map(async link => (await fetch(link)).status))", footer)
        self.assertEqual([200] * 4, opened, "About, Privacy, Terms and Help open while the admin is made")
        page.fill("#setup-code", "not-the-code")
        page.fill("#setup-login", login)
        page.fill("#setup-name", "Ada Warden")
        page.fill("#setup-password", PASSWORD)
        page.click("#setup-form button[type=submit]")
        page.wait_for_function("() => document.getElementById('setup-said').textContent", timeout=SETTLED_MS)
        self.assertEqual(accounts.SETUP_CODE_REFUSED, page.locator("#setup-said").text_content())
        page.fill("#setup-code", code)
        page.fill("#setup-password", PASSWORD)
        setting_up = [path for _method, path in self.asked]
        self.assertNotIn("/api/signin/providers", setting_up, "nothing but the page's files while nobody has one")
        self.assertNotIn("/api/signin/passkey/options", setting_up)
        self.assertEqual([], [asked for asked in self.answered if asked[2] >= 500], "every file the page asked answered")
        page.click("#setup-form button[type=submit]")
        page.locator("#signin-form").wait_for(timeout=SETTLED_MS)
        self.assertFalse(page.locator("#setup").is_visible())
        self.assertEqual(login, page.input_value("#signin-login"), "the login the admin was made with")
        self.assertEqual("The admin account is made. Sign in with it.", page.locator("#signin-said").text_content())
        self.assertEqual("", page.evaluate("() => location.hash"))
        self.shot(page, "setup-made-%d.png" % viewport["width"])
        page.fill("#signin-password", PASSWORD)
        with page.expect_navigation(timeout=SETTLED_MS):
            page.click("#signin-form button[type=submit]")
        self.assertIn(("POST", "/api/signin"), self.asked)
        self.assertEqual([login], [person["login"] for person in accounts.people(self.accounts)])

    def test_at_a_desks_width_the_owner_pastes_the_code_makes_the_admin_and_signs_in(self):
        self.walk(DESKTOP, "warden")

    def test_at_a_phones_width_the_owner_pastes_the_code_makes_the_admin_and_signs_in(self):
        self.walk(PHONE, "rook")

    def test_the_printed_address_opened_after_the_admin_is_made_shows_the_sign_in_form(self):
        code = self.start()
        self.assertEqual(200, self.claim(code, login="rook").status_code)
        page = self.page(PHONE)
        page.fill("#setup-code", code)
        page.fill("#setup-login", "warden")
        page.fill("#setup-name", "Ada Warden")
        page.fill("#setup-password", PASSWORD)
        page.click("#setup-form button[type=submit]")
        page.locator("#signin-form").wait_for(timeout=SETTLED_MS)
        self.assertIn(("POST", "/api/accounts/first-admin", 404), self.answered)
        self.assertFalse(page.locator("#setup").is_visible())
        self.assertEqual("The admin account is made already. Sign in with it.",
                         page.locator("#signin-said").text_content())
        self.assertEqual("", page.input_value("#signin-login"))
        self.assertEqual("", page.evaluate("() => location.hash"))
        self.shot(page, "setup-after-the-admin-%d.png" % PHONE["width"])
        self.assertEqual(["rook"], [person["login"] for person in accounts.people(self.accounts)])

del AContainersFirstStart  # the import is the harness, not tests of this file

if __name__ == "__main__":
    unittest.main()
