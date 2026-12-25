"""The admin finds who shares what, stops a link and reads a refused sign-in, in a real browser (Data, D19;
docs/plans/admin-redesign.md, AR9): what jsdom cannot see, because it lays nothing out.

On a desktop (1440 x 900) and a phone (390 x 844), at the private door: Sharing lists Wren's public link and the
collection Wren shares, never the one Wren keeps private; the link is stopped, and Wren's collection still stands, on
the page and in the store; another, stopped by Wren meanwhile, is said to have ended and goes. In Sign-in and doors the
public door is chosen and the sign-in refused there is read, with since when events hold their door; an event from
before that is under Any door alone. No page runs off the side of the screen.

Two admins as tests/test_a_connection_is_its_admins_own (TwoAdmins) makes them, the page's requests answered through
Flask's test client. Fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's pages are saved there.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import test_the_admin_s_accounts_in_a_browser as doors  # noqa: E402
from test_a_connection_is_its_admins_own import REMOTE, TwoAdmins  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402

from tagpup.services import accounts, collections, share_links  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402


class TheAdminSeesWhoSharesWhat(TwoAdmins):
    answer = doors.TheAdminsAccountsInABrowser.answer

    def setUp(self):
        super().setUp()
        self.wren = accounts.add_person(self.accounts, "wren", "Wren Ashdown",
                                        grants={"harbour.db": "contributor"}).details["person_id"]
        self.assertEqual(1, accounts.set_may_share(self.accounts, self.wren, True).changed)
        photo = photo_rows.add_read(self.vl.conn, os.path.join(self.folder, "boats.jpg"),
                                    {"XMP-xmpMM:DocumentID": "xmp.did:boats"})
        self.vl.conn.commit()
        self.kept = {}
        for name in ("Harvest", "Orchard days", "Wren's diary"):
            self.kept[name] = collections.create(self.vl.library, "wren", name)["id"]
            collections.add(self.vl.library, "wren", self.kept[name], photo_ids=[photo])
        self.assertEqual(1, collections.set_member(self.vl.library, "wren", self.kept["Harvest"], self.second, "view")["changed"])
        self.links = {name: share_links.make(self.vl.library, "wren", self.kept[name], days=None)
                      for name in ("Harvest", "Orchard days")}
        self.assertFalse(accounts.sign_in(self.accounts, "wren", "not it", accounts.PUBLIC_DOOR, address="203.0.113.9").ok)
        # An event as one from before the door was kept apart was written: its door in its text alone.
        store.write(self.accounts, lambda conn: store.add_event(conn, "2026-01-05T08:00:00+00:00", self.wren, "signed in",
                                                                None, "door public"))
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def seen(self, page, name):
        # The viewport asked for, never window.innerWidth: a phone's grows with a page too wide for it.
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), page.viewport_size["width"],
                             "nothing off the side of the screen: %s" % name)
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)

    def finds(self, viewport, phone, label):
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

        def said(words):
            page.locator(".users-status", has_text=words).wait_for(timeout=SETTLED_MS)

        press('[role="tab"]', has_text="Sharing")
        harvest, orchard = ('tr[data-share="link|%d"]' % self.links[name]["id"] for name in ("Harvest", "Orchard days"))
        shared = 'tr[data-share="collection|%d"]' % self.kept["Harvest"]
        for row, words in ((harvest, "Harvest"), (orchard, "Orchard days"), (shared, "Tamsin Holloway")):
            page.locator(row, has_text=words).wait_for(timeout=SETTLED_MS)
        self.assertIn("Wren Ashdown", page.locator(harvest).inner_text())
        text = page.content()
        self.assertNotIn("diary", text, "a private one is nobody's to read of")
        for link in self.links.values():
            self.assertNotIn(link["token"], text)
        self.seen(page, label + "-sharing")

        press(harvest + " button", has_text="Revoke")
        page.locator(".page-question", has_text="The collection stays as it is").wait_for(timeout=SETTLED_MS)
        press(".page-question .btn-primary")
        said("The link to Harvest is revoked.")
        self.assertEqual(0, page.locator(harvest).count())
        self.assertTrue(page.locator(shared).is_visible(), "Wren's collection is shared still")
        self.assertEqual(1, collections.opened(self.vl.library, "wren", self.kept["Harvest"])["total"])

        self.assertEqual(1, share_links.revoke(self.home.data, self.links["Orchard days"]["id"], "wren")["changed"])
        press(orchard + " button", has_text="Revoke")
        press(".page-question .btn-primary")
        said("The link to Orchard days had ended already.")
        self.assertEqual(0, page.locator(orchard).count())
        press(".sharing-ended button")
        page.locator(harvest, has_text="Revoked").wait_for(timeout=SETTLED_MS)

        press('[role="tab"]', has_text="Sign-in and addresses")
        before = page.locator(".signin-events tr", has_text="2026-01-05")
        before.wait_for(timeout=SETTLED_MS)
        self.assertIn("public address", before.inner_text())
        page.locator(".activity-filter-door").select_option("public")
        page.locator('[data-part="events"]', has_text="hold an address, since").wait_for(timeout=SETTLED_MS)
        rows = page.locator(".signin-events tr[data-event]")
        self.assertEqual(1, rows.count(), "the public door's alone, none of those from before")
        for words in ("Wren Ashdown", "failed", "at the public address", "203.0.113.9"):
            self.assertIn(words, rows.first.inner_text())
        page.locator(".signin-doors tr[data-door]").first.wait_for(timeout=SETTLED_MS)
        press(".connected-client summary")   # its return addresses, long and in one word
        self.seen(page, label + "-signin")

    def test_on_the_desktop(self):
        self.finds(DESKTOP, False, "desktop")

    def test_on_a_phone(self):
        self.finds(PHONE, True, "phone")


if __name__ == "__main__":
    unittest.main()
