"""The admin adds a phone for the public address in a real browser (Integration, I60; docs/plans/add-a-phone-passkey.md):
at the desk, at a desktop's width, My account at the private address offers "Add a phone for the public address";
pressed, the link and its QR code are drawn in the page, within the screen. On the phone, at a phone's width, the link
opens the public address's page, and reloaded (a phone that put the tab away) it still holds its token; Add a passkey
makes one through Chromium's virtual authenticator (CDP WebAuthn, a platform passkey with the user verified, as Face ID
gives) and the phone lands on the photos, signed in capped. The same phone given a second link, at either width, makes
no second passkey and is told it may have been added before. An hour after signing in (the accounts' clock moved on,
I61; docs/plans/confirm-in-place.md), Add a passkey and Add a phone open "Confirm it's you" over the page, at each width
and within a 360px phone's with its gutter: the password typed, the passkey is made and listed, or the link drawn, with
no signing out. Chromium (Playwright) loads each door's pages, every request answered by its app through
Flask's test client, the desk's with the admin's session, the phone's with its own: no port, no thread. Each in a home
of its own; fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's page is saved there to be looked at.
"""
import datetime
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
#: The narrowest phone the box is laid out for: a 16px gutter each side (docs/plans/confirm-in-place.md).
NARROW = {"width": 360, "height": 740}
GUTTER = 16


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
        # confirmed it's them just now, as a passkey or a phone link is made after (accounts._passkeys_proven)
        reply = self.desk.post("/api/account/confirm", base_url=REMOTE, headers=SIGNED, json={"password": PASSWORD})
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

    def an_hour_later(self):
        """The accounts' clock an hour on from where it was: the desk's session was proven longer than 10 minutes ago,
        and so was any confirm before."""
        if not hasattr(self, "hours_on"):
            self.hours_on, real = 0, accounts._now
            self.enterContext(mock.patch.object(
                accounts, "_now", lambda: real() + datetime.timedelta(hours=self.hours_on)))
        self.hours_on += 1

    def desk_with_a_passkey_authenticator(self, viewport):
        """The desk's browser at the private address with a platform authenticator, as Windows Hello gives."""
        page = self.page(viewport, self.forwarded(self.desk, REMOTE), phone=viewport is not DESKTOP)
        authenticator = page.context.new_cdp_session(page)
        authenticator.send("WebAuthn.enable")
        authenticator.send("WebAuthn.addVirtualAuthenticator", {"options": {
            "protocol": "ctap2", "transport": "internal", "hasResidentKey": True, "hasUserVerification": True,
            "isUserVerified": True, "automaticPresenceSimulation": True}})
        return page

    def confirmed_in_the_box(self, page, viewport, shot=None):
        """"Confirm it's you" over the page, whole on the screen with its gutter; the password typed and confirmed."""
        box = page.locator(".confirm-box")
        box.wait_for(state="visible", timeout=SETTLED_MS)
        self.assertIn("Confirm it's you", box.inner_text())
        page.wait_for_timeout(250)   # the dialog's own scale-in
        frame = box.locator(".modal-container").bounding_box()
        gutter = GUTTER if viewport["width"] <= 2 * GUTTER + 420 else 0
        self.assertGreaterEqual(frame["x"], gutter - 0.5, ("the box within the screen's gutter", viewport, frame))
        self.assertLessEqual(frame["x"] + frame["width"], viewport["width"] - gutter + 0.5, (viewport, frame))
        for n in range(box.locator("button").count()):
            button = box.locator("button").nth(n).bounding_box()
            self.assertLessEqual(button["x"] + button["width"], frame["x"] + frame["width"] + 0.5, (viewport, n, button))
        self.within(page, viewport["width"])
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if shot and folder:
            page.screenshot(path=os.path.join(folder, shot))   # the screen as seen: the box is fixed over it
        box.locator(".confirm-box-password").fill(PASSWORD)
        box.locator('[data-choice="password"]').click()
        box.wait_for(state="detached", timeout=SETTLED_MS)

    def test_an_hour_after_signing_in_add_a_passkey_asks_confirm_its_you_and_the_passkey_follows(self):
        self.an_hour_later()
        page = self.desk_with_a_passkey_authenticator(DESKTOP)
        page.goto(REMOTE + "/passkeys")
        add = page.locator("#signin-passkey")
        add.wait_for(state="visible", timeout=SETTLED_MS)
        add.click()
        self.confirmed_in_the_box(page, DESKTOP, "confirm-passkey-desktop.png")
        page.locator("#passkeys-list li", has_text="added").wait_for(timeout=SETTLED_MS)
        self.assertEqual([None], [key["door"] for key in accounts.passkeys_of(self.accounts, self.admin)],
                         "a passkey of the private address, with no other step")
        self.assertEqual("", page.locator("#signin-said").inner_text())
        self.saved(page, "confirm-passkey-listed-desktop.png")

    def test_an_hour_after_signing_in_add_a_phone_asks_confirm_its_you_at_each_width_and_the_link_follows(self):
        for name, viewport in (("desktop", DESKTOP), ("phone", PHONE), ("narrow", NARROW)):
            with self.subTest(name):
                self.an_hour_later()   # each width's press meets the box: the last confirm is an hour old
                page = self.page(viewport, self.forwarded(self.desk, REMOTE), phone=viewport is not DESKTOP)
                page.goto(REMOTE + "/account")
                make = page.locator("#account-phone-make")
                make.wait_for(state="visible", timeout=SETTLED_MS)
                make.click()
                self.confirmed_in_the_box(page, viewport, None if viewport is NARROW else "confirm-phone-%s.png" % name)
                page.locator("#account-phone-made").wait_for(state="visible", timeout=SETTLED_MS)
                self.assertTrue(page.locator("#account-phone-link").input_value().startswith(POND + "/add-phone#"))
                self.assertEqual("", page.locator("#account-phone-said").inner_text())

    def test_at_a_desktops_width_my_account_makes_the_link_and_draws_its_qr_code(self):
        page = self.page(DESKTOP, self.forwarded(self.desk, REMOTE))
        page.goto(REMOTE + "/account")
        make = page.locator("#account-phone-make")
        make.wait_for(state="visible", timeout=SETTLED_MS)
        with page.expect_response(lambda response: response.url.endswith("/api/account/phone-link")) as made:
            make.click()
        page.locator("#account-phone-made").wait_for(state="visible", timeout=SETTLED_MS)
        link = page.locator("#account-phone-link").input_value()
        self.assertTrue(link.startswith(POND + "/add-phone#"), link)
        code = page.locator("#account-phone-qr svg.qr-code")
        box = code.bounding_box()
        self.assertGreaterEqual(min(box["width"], box["height"]), 150, "a QR code a phone's camera reads")
        ends = made.value.json()["expires_at"]   # the server's PHONE_LINK_LIFETIME, never a length typed here
        self.assertEqual("Good once, until %s UTC." % ends.replace("T", " ")[:16],
                         page.locator("#account-phone-ends").inner_text())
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

    def test_a_phone_that_will_not_save_its_passkey_taps_the_link_and_reads_the_entry_at_the_narrow_width(self):
        page, _phone = self.phone_page(NARROW)
        self.opened(page, self.made())
        link = page.locator("a:has-text('Having trouble with a passkey?')")
        link.wait_for(state="visible", timeout=SETTLED_MS)
        box = link.bounding_box()
        self.assertGreaterEqual(box["x"], 16 - 0.5, box)
        self.assertLessEqual(box["x"] + box["width"], NARROW["width"] - 16 + 0.5, box)
        self.assertEqual(POND + "/help#passkey-will-not-save", page.evaluate("document.querySelector('a[href^=\"help#\"]').href"))
        page.goto(POND + "/help#passkey-will-not-save")
        entry = page.locator("#passkey-will-not-save")
        entry.wait_for(state="visible", timeout=SETTLED_MS)
        self.assertTrue(page.locator("text=Preferred service").first.is_visible())
        self.within(page, NARROW["width"])
        self.saved(page, "passkey-help-narrow.png")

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
