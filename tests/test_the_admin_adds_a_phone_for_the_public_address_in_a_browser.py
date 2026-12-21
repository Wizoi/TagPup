"""The admin adds a phone for the public address in a real browser (Integration, I60; docs/plans/add-a-phone-passkey.md):
at the desk, at a desktop's width, My account at the private address offers "Add a phone for the public address";
pressed, the link and its QR code are drawn in the page, within the screen. On the phone, at a phone's width, the link
opens the public address's page, and reloaded (a phone that put the tab away) it still holds its token; Add a passkey
makes one through Chromium's virtual authenticator (CDP WebAuthn, a platform passkey with the user verified, as Face ID
gives) and the phone lands on the photos, signed in capped. The same phone given a second link, at either width, makes
no second passkey and is told it may have been added before. Chromium (Playwright) loads each door's pages, every request answered by its app through
Flask's test client, the desk's with the admin's session, the phone's with its own: no port, no thread. Each in a home
of its own; fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's page is saved there to be looked at.
"""
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

NAME = "photos.example.org:8443"
REMOTE = "https://" + NAME
POND_NAME = "pond.example.org"
POND = "https://" + POND_NAME
SIGNED = {"X-TagPup": "1"}
PASSWORD = "a long meadow walk"


def tearDownModule():
    Browser.stop()


class TheAdminAddsAPhoneInABrowser(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME + ", " + POND_NAME,
                                                       "TAGPUP_PUBLIC_HOST": POND_NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        library_actions.create(self.home.library("library.db"))
        self.accounts = accounts.file_in(self.home.data)
        self.admin = accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD).details["person_id"]
        runtime, startup = Runtime(), Library(self.home.library("library.db"))
        private = web.create_app(startup=startup, runtime=runtime, door=security.REMOTE_DOOR)
        self.public = web.create_app(startup=startup, runtime=runtime, door=security.REMOTE_DOOR, public=True)
        private.testing = self.public.testing = True
        self.desk = private.test_client()
        reply = self.desk.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                               json={"login": "warden", "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    @staticmethod
    def forwarded(client, base):
        """A route handler answering the browser's requests for `base`'s name by `client`, the door's app with the
        session the client keeps (the only identity sent, as the browser's cookie would be); anything else aborted."""
        def answer(route):
            where = urlsplit(route.request.url)
            if where.netloc != urlsplit(base).netloc:
                route.abort()
                return
            asked = where.path + ("?" + where.query if where.query else "")
            headers = {name: value for name, value in route.request.headers.items() if name.lower() != "cookie"}
            if route.request.method == "POST":
                reply = client.post(asked, base_url=base, headers=headers, data=route.request.post_data_buffer)
            else:
                reply = client.get(asked, base_url=base, headers=headers)
            kept = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
            route.fulfill(status=reply.status_code, headers=kept, body=reply.get_data())
        return answer

    def page(self, viewport, handler, phone=False):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", handler)
        return page

    def saved(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name), full_page=True)

    def within(self, page, width):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width,
                             "the page is wider than the screen")

    def test_at_a_desktops_width_my_account_makes_the_link_and_draws_its_qr_code(self):
        page = self.page(DESKTOP, self.forwarded(self.desk, REMOTE))
        page.goto(REMOTE + "/account")
        make = page.locator("#account-phone-make")
        make.wait_for(state="visible", timeout=SETTLED_MS)
        make.click()
        page.locator("#account-phone-made").wait_for(state="visible", timeout=SETTLED_MS)
        link = page.locator("#account-phone-link").input_value()
        self.assertTrue(link.startswith(POND + "/add-phone#"), link)
        code = page.locator("#account-phone-qr svg.qr-code")
        box = code.bounding_box()
        self.assertGreaterEqual(min(box["width"], box["height"]), 150, "a QR code a phone's camera reads")
        self.assertTrue(page.locator("text=Good for 10 minutes, once.").is_visible())
        self.within(page, DESKTOP["width"])
        self.saved(page, "phone-link-desktop.png")

    def made(self):
        """A new link My account makes at the desk."""
        return self.desk.post("/api/account/phone-link", base_url=REMOTE, headers=SIGNED).get_json()["link"]

    def phone_page(self, viewport):
        """A phone's browser at the public address with a passkey authenticator, as Face ID gives: (page, its client)."""
        phone = self.public.test_client()
        page = self.page(viewport, self.forwarded(phone, POND), phone=viewport is PHONE)
        authenticator = page.context.new_cdp_session(page)
        authenticator.send("WebAuthn.enable")
        authenticator.send("WebAuthn.addVirtualAuthenticator", {"options": {
            "protocol": "ctap2", "transport": "internal", "hasResidentKey": True, "hasUserVerification": True,
            "isUserVerified": True, "automaticPresenceSimulation": True}})
        return page, phone

    def opened(self, page, link):
        page.goto(link)
        button = page.locator("#signin-passkey")
        button.wait_for(state="visible", timeout=SETTLED_MS)
        return button

    def test_at_a_phones_width_the_link_makes_a_passkey_and_lands_on_the_photos_capped(self):
        link = self.made()
        page, phone = self.phone_page(PHONE)
        self.opened(page, link)
        self.assertEqual(link, page.url, "the token stays in the fragment")
        page.reload()   # the phone put the tab away while the owner looked elsewhere
        button = page.locator("#signin-passkey")
        button.wait_for(state="visible", timeout=SETTLED_MS)
        self.within(page, PHONE["width"])
        self.saved(page, "phone-link-phone.png")
        button.click()
        page.wait_for_url(lambda url: "/add-phone" not in url, timeout=SETTLED_MS)
        self.assertEqual([accounts.PUBLIC_DOOR], [key["door"] for key in accounts.passkeys_of(self.accounts, self.admin)])
        me = phone.get("/api/me", base_url=POND).get_json()
        self.assertEqual((False, True), (me["admin"], me["capped"]), "a contributor at the public address")
        page.wait_for_load_state("load", timeout=SETTLED_MS)
        self.saved(page, "phone-link-phone-landed.png")

    def test_a_phone_added_already_is_told_so_by_a_second_link_at_either_width(self):
        for name, viewport in (("desktop", DESKTOP), ("phone", PHONE)):
            with self.subTest(name):
                page, _phone = self.phone_page(viewport)
                self.opened(page, self.made()).click()
                page.wait_for_url(lambda url: "/add-phone" not in url, timeout=SETTLED_MS)
                held = len(accounts.passkeys_of(self.accounts, self.admin))
                self.opened(page, self.made()).click()
                said = page.locator("#signin-said")
                said.filter(has_text="added before").wait_for(state="visible", timeout=SETTLED_MS)
                self.assertIn("If this phone was added before, it signs in here", said.inner_text())
                self.assertEqual(held, len(accounts.passkeys_of(self.accounts, self.admin)), "no second passkey")
                self.within(page, viewport["width"])
                self.saved(page, "phone-link-added-already-%s.png" % name)
                page.locator("#add-phone-open").click()
                page.wait_for_url(lambda url: "/add-phone" not in url, timeout=SETTLED_MS)


if __name__ == "__main__":
    unittest.main()
