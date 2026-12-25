"""The admin answers someone asking to join and manages a person, in a real browser (Data, D18;
docs/plans/admin-redesign.md, AR8): what jsdom cannot see, because it lays nothing out.

On a desktop (1440 x 900) and a phone (390 x 844), at the private door: Rowan, asking to join, is let in as a viewer
from the head of People; a new person is invited, the link shown, and it is gone from the page once left; Wren is
opened from their row, their lost tablet signed out while the PC stays in, a passkey removed; they are turned off,
and on again from their row in the list, the question naming their public link that opens again; last, the admin signs out the browser they ask from and is at sign-in. No
page runs off the side of the screen. Each press is checked against the accounts file.

And what a person reads says "address", never "door" (#5840): the admin signs their own old tablet out in My account, then
opens Sign-in and addresses by its old link and by its tab, where that event and those written before the change read alike.

Two admins as tests/test_a_connection_is_its_admins_own (TwoAdmins) makes them, the page's requests answered through
Flask's test client. Fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's pages are saved there.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import test_the_admin_s_accounts_in_a_browser as doors  # noqa: E402
from test_a_connection_is_its_admins_own import PASSWORD, REMOTE, TwoAdmins  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402

from tagpup.services import accounts, collections, share_links  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import security  # noqa: E402

CHROME = "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0"
TABLET = "Mozilla/5.0 (Linux; Android 10; K) %s Safari/537.36" % CHROME
PC = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) %s Safari/537.36" % CHROME


class TheAdminManagesAPerson(TwoAdmins):
    answer = doors.TheAdminsAccountsInABrowser.answer

    def setUp(self):
        super().setUp()
        self.wren = accounts.add_person(self.accounts, "wren", "Wren Ashdown", grants={"harbour.db": "viewer"}).details["person_id"]
        token = accounts.invite(self.accounts, self.wren).details["token"]
        self.assertTrue(accounts.accept_invite(self.accounts, token, PASSWORD, security.REMOTE_DOOR, user_agent=PC).ok)
        self.assertTrue(accounts.sign_in(self.accounts, "wren", PASSWORD, security.REMOTE_DOOR, user_agent=TABLET).ok)
        store.write(self.accounts, lambda conn: store.add_passkey(conn, self.wren, b"key-1", b"public", 0, "Old tablet",
                                                                  accounts._text(accounts._now())))
        accounts._ask_to_join(self.accounts, "google", "Google", {}, "rowan.pike@example.org", "Rowan Pike", "google 1078",
                              "203.0.113.9", security.REMOTE_DOOR, False)
        self.assertEqual(1, accounts.set_may_share(self.accounts, self.wren, True).changed)
        photo = photo_rows.add_read(self.vl.conn, os.path.join(self.folder, "boats.jpg"),
                                    {"XMP-xmpMM:DocumentID": "xmp.did:boats"})
        self.vl.conn.commit()
        harvest = collections.create(self.vl.library, "wren", "Harvest")["id"]
        collections.add(self.vl.library, "wren", harvest, photo_ids=[photo])
        share_links.make(self.vl.library, "wren", harvest, days=None)
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def person(self, login):
        return next(person for person in accounts.people(self.accounts) if person["login"] == login)

    def said(self, page, words):
        page.locator(".users-status", has_text=words).wait_for(timeout=SETTLED_MS)

    def seen(self, page, name):
        # The viewport asked for, never window.innerWidth: a phone's grows with a page too wide for it.
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), page.viewport_size["width"],
                             "nothing off the side of the screen: %s" % name)
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)

    def manages(self, viewport, phone, label):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)
        page.goto(REMOTE + "/harbour/workbench/#admin/people")

        def press(where, **named):
            target = page.locator(where, **named)
            (target.tap if phone else target.click)(timeout=SETTLED_MS)

        page.locator(".users-asker select").first.select_option("viewer", timeout=SETTLED_MS)
        self.seen(page, label + "-people")
        press(".users-asker button", has_text="Let in")
        self.said(page, "rowan.pike@example.org is let in.")
        page.locator(".users-body", has_text="No one is asking to join.").wait_for(timeout=SETTLED_MS)
        self.assertEqual({"harbour.db": "viewer"}, self.person("rowan.pike")["grants"])

        press("button", has_text="New person")
        page.locator('.users-flow input[name="display_name"]').fill("Juniper Oakes")
        press(".users-flow button", has_text="Next")
        page.locator('.users-flow input[name="invite"]').check()
        press(".users-flow button", has_text="Next")
        press(".users-flow button", has_text="Add Juniper Oakes")
        link = page.locator(".users-link-text").input_value(timeout=SETTLED_MS)
        self.assertIn("/welcome#", link)
        press(".users-flow a", has_text="Open their page")
        page.locator(".person-page h2", has_text="Juniper Oakes").wait_for(timeout=SETTLED_MS)
        press(".page-trail a", has_text="People & access")

        press('tr[data-person="%d"] a' % self.wren)
        page.locator(".person-sessions tbody tr").nth(1).wait_for(timeout=SETTLED_MS)
        self.assertNotIn(link.partition("#")[2], page.content(), "the link is shown once")
        self.seen(page, label + "-person")
        press(".person-sessions tr button", has=page.locator("xpath=ancestor::tr[contains(., 'Chrome on Android')]"))
        self.said(page, "Chrome on Android is signed out.")
        self.assertEqual([PC], [s["user_agent"] for s in accounts.sessions_of(self.accounts, self.wren)])
        press(".person-passkeys button", has_text="Remove")
        press(".page-question .btn-primary")
        self.said(page, 'The passkey "Old tablet" is removed.')
        self.assertEqual([], accounts.passkeys_of(self.accounts, self.wren))

        press('[data-part="turn-off"] button')
        press(".page-question .btn-primary")
        self.said(page, "Wren Ashdown is turned off.")
        self.assertTrue(self.person("wren")["disabled"])
        page.locator('[data-part="sharing"] li', has_text="Harvest: paused").wait_for(timeout=SETTLED_MS)
        self.seen(page, label + "-turned-off")
        press(".page-trail a", has_text="People & access")
        press('tr[data-person="%d"] button' % self.wren, has_text="Turn on")
        page.locator(".page-question", has_text='if they may still share: "Harvest".').wait_for(timeout=SETTLED_MS)
        self.assertIn("what they had: Viewer in 1.", page.locator(".page-question").inner_text())
        self.seen(page, label + "-turn-on")
        press(".page-question .btn-primary")
        self.said(page, "Wren Ashdown is turned on.")
        self.assertIsNone(self.person("wren")["disabled"])

        press('tr[data-person="%d"] a' % self.second)
        press(".person-sessions button", has_text="Sign out here")
        page.wait_for_url("**/signin?next=**", timeout=SETTLED_MS)

    def reads_the_addresses(self, viewport, phone, label):
        self.assertTrue(accounts.sign_in(self.accounts, "tamsin", PASSWORD, security.REMOTE_DOOR, user_agent=TABLET).ok)
        for day, detail in (("2026-01-05", "door public"),
                            ("2026-01-06", "by themselves, another device, signed in at the public address"),
                            ("2026-01-04", "the admin, by password at door public")):
            store.write(self.accounts, lambda conn: store.add_event(conn, day + "T08:00:00+00:00", self.wren, "signed out",
                                                                    None, detail))
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)

        page.goto(REMOTE + "/account")
        tablet = page.locator(".account-device", has_text="Chrome on Android")
        self.assertIn("at the private address", tablet.inner_text(timeout=SETTLED_MS))
        self.assertNotIn("door", page.locator("body").inner_text().lower())
        self.seen(page, label + "-account")
        tablet.get_by_role("button").click()
        page.locator("#account-devices-said", has_text="Chrome on Android is signed out.").wait_for(timeout=SETTLED_MS)

        page.goto(REMOTE + "/harbour/workbench/#admin/people")
        page.locator("#tab-people[aria-selected=true]").wait_for(timeout=SETTLED_MS)
        for way in ("tab", "old link"):
            if way == "old link":
                page.goto("about:blank")
                page.goto(REMOTE + "/harbour/workbench/#admin/people/signin")
            else:
                page.get_by_role("tab", name="Sign-in and addresses").click()
            with self.subTest(way=way):
                page.locator("#tab-signin[aria-selected=true]", has_text="Sign-in and addresses").wait_for(timeout=SETTLED_MS)
                page.locator(".signin-doors tr[data-door]").first.wait_for(timeout=SETTLED_MS)
                events = page.locator(".signin-events tbody tr", has_text="signed out")
                events.first.wait_for(timeout=SETTLED_MS)
                said = [events.nth(n).locator("td").last.inner_text().removeprefix("What").strip() for n in range(events.count())]
                self.assertEqual(["by themselves, another device, signed in at the private address",
                                  "the admin, by password at the public address",
                                  "by themselves, another device, signed in at the public address", "public address"],
                                 [each.partition(", from ")[0] for each in said])
                self.assertNotIn("door", page.locator("body").inner_text().lower())
        self.assertTrue(page.url.endswith("#admin/people/signin"), "its address is as it was")
        self.seen(page, label + "-signin-and-addresses")

        page.goto(REMOTE + "/activity/")
        page.locator("#doors-body tr[data-door=private]", has_text="Private address").wait_for(timeout=SETTLED_MS)
        self.assertNotIn("door", page.locator("body").inner_text().lower())
        self.seen(page, label + "-status")

    def test_on_the_desktop_every_place_says_address(self):
        self.reads_the_addresses(DESKTOP, False, "desktop")

    def test_on_a_phone_every_place_says_address(self):
        self.reads_the_addresses(PHONE, True, "phone")

    def test_on_the_desktop(self):
        self.manages(DESKTOP, False, "desktop")

    def test_on_a_phone(self):
        self.manages(PHONE, True, "phone")


if __name__ == "__main__":
    unittest.main()
