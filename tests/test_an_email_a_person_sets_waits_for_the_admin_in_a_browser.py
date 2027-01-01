"""An email a person sets themselves waits for the admin, in a real browser (Data, D27; docs/plans/door-hardening.md, DV1).

Wren, a viewer with a password, changes their email on My account: the page says Google signs them in by it once the
admin sets it. The admin opens Wren's page in Admin, People: it says Wren set the address themselves and Google does not
sign them in by it, and "Make it their Google way in", asked with a yes or no naming the address, makes it one. Tamsin,
who has no password, reads her email on My account but cannot change it: the page says it is the admin's. On a desktop
(1440 x 900) and a phone (390 x 844), nothing runs off the side of the screen; each press is checked against the
accounts file.

Chromium (Playwright) loads the pages, each browser's requests answered by its door's app through Flask's test client
with that browser's session: no port, no thread. The home and its people as tests/test_managing_your_own_account makes
them. Fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's pages are saved there.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_managing_your_own_account as mine  # noqa: E402
import test_the_admin_adds_a_phone_for_the_public_address_in_a_browser as doors  # noqa: E402
from test_a_lost_device_is_signed_out_from_my_account_in_a_browser import IPHONE  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_admin_manages_a_person_in_a_browser import PC  # noqa: E402

from tagpup.services import accounts  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402

THEIR_OWN = "wren.elsewhere@example.net"


class AnEmailAPersonSetsWaitsForTheAdmin(unittest.TestCase):
    device = mine.ManagingYourOwnAccount.device

    def setUp(self):
        mine.ManagingYourOwnAccount.setUp(self)
        self.wren = accounts.person_by_identity(self.accounts, login="wren").id
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def page(self, device, viewport, address):
        client, _token, base = device
        phone = viewport is PHONE
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", doors.TheAdminAddsAPhoneInABrowser.forwarded(client, base))
        page.goto(base + address)
        return page

    def seen(self, page, name):
        # The viewport asked for, never window.innerWidth: a phone's grows with a page too wide for it.
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), page.viewport_size["width"],
                             "nothing off the side of the screen: %s" % name)
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)

    def theirs(self, person_id):
        return store.read(self.accounts, lambda cur: (store.person(cur, person_id=person_id)["email"],
                                                      store.subject_of(cur, person_id)))

    def lives_it(self, viewport, label):
        phone = viewport is PHONE
        press = (lambda target: target.tap(timeout=SETTLED_MS)) if phone else (lambda target: target.click(timeout=SETTLED_MS))
        wren = self.device("wren", "public", IPHONE) if phone else self.device("wren", "remote", PC)
        mine_page = self.page(wren, viewport, "/account")
        # the page's first read of the account answered and drawn: it writes the saved email into the field
        mine_page.locator("#account-who", has_text="You sign in as").wait_for(timeout=SETTLED_MS)
        email = mine_page.locator("#account-email")
        email.fill(THEIR_OWN, timeout=SETTLED_MS)
        mine_page.locator("#account-email-password").fill(mine.PASSWORD)
        press(mine_page.locator("#account-details button[type=submit]"))
        mine_page.locator("#account-details-said", has_text="Google signs you in by it once the admin sets it.").wait_for(
            timeout=SETTLED_MS)
        self.assertEqual((THEIR_OWN, store.SET_BY_THEMSELVES), self.theirs(self.wren))
        self.seen(mine_page, label + "-my-account-saved")

        admin = self.page(self.device("warden", "remote", PC), viewport,
                          "/library/workbench/#admin/people/person?id=%d" % self.wren)
        row = admin.locator(".users-email")
        row.filter(has_text="They set %s themselves" % THEIR_OWN).wait_for(timeout=SETTLED_MS)
        self.assertIn("Google does not sign them in by it", row.inner_text())
        self.seen(admin, label + "-person-their-own-email")
        press(admin.get_by_role("button", name="Make it their Google way in"))
        question = admin.locator(".page-question")
        question.filter(has_text="Make %s Wren Holloway's Google way in?" % THEIR_OWN).wait_for(timeout=SETTLED_MS)
        self.seen(admin, label + "-person-asked")
        press(question.locator(".btn-primary"))
        admin.locator(".users-status", has_text="Wren Holloway's email is their Google way in.").wait_for(timeout=SETTLED_MS)
        row.filter(has_text="Google, by %s" % THEIR_OWN).wait_for(timeout=SETTLED_MS)
        self.assertEqual((THEIR_OWN, None), self.theirs(self.wren), "the admin's now: a Google way in")

        tamsin = accounts.person_by_identity(self.accounts, login="tamsin").id
        self.assertTrue(accounts.invite(self.accounts, tamsin).ok, "a new invite: no password now")
        theirs_page = self.page(self.device("tamsin", "remote", PC, way="google"), viewport, "/account")
        theirs_page.locator("#account-email-hint", has_text="Only the admin can change your email").wait_for(
            timeout=SETTLED_MS)
        self.assertTrue(theirs_page.locator("#account-email").evaluate("field => field.readOnly"))
        self.assertEqual("tamsin@example.org", theirs_page.locator("#account-email").input_value())
        self.seen(theirs_page, label + "-my-account-no-password")

    def test_on_the_desktop(self):
        self.lives_it(DESKTOP, "desktop")

    def test_on_a_phone(self):
        self.lives_it(PHONE, "phone")


if __name__ == "__main__":
    unittest.main()
