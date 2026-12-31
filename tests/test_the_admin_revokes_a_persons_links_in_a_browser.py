"""The admin ends a person's sessions and is told the public links they leave open, and revokes one, on the person's
page in a real browser (Integration, I105; docs/plans/door-hardening.md, DV5).

A session ended leaves a person's public links open (the owner's decision of 2026-12-30: no automatic revoke), so on
a desktop (1440 x 900) and a phone (390 x 844), at the public address: the admin opens Wren, signs them out
everywhere, and the answer names "Harvest", still open, and where to revoke it; Revoke on its line under Sharing,
asked first, ends it for everyone, and the page reads "No public link."; a new invite then names no link. Each press
is checked against the accounts file and the links. No page runs off the side of the screen.

TheAdminManagesAPerson's two admins and Wren, her Harvest link made as this PC makes one; Flask's test client answers
the page. Fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's pages are saved there.
"""
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_admin_manages_a_person_in_a_browser as person_page  # noqa: E402 -- its fixture, none of its tests run here
from test_a_connection_is_its_admins_own import REMOTE  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS  # noqa: E402

from tagpup.config import data_dir  # noqa: E402
from tagpup.services import accounts, share_links  # noqa: E402

STILL_OPEN = 'Their public links still open: "Harvest". Revoke them under Sharing.'


class TheAdminRevokesAPersonsLinks(person_page.TheAdminManagesAPerson):
    test_on_the_desktop_every_place_says_address = test_on_a_phone_every_place_says_address = None

    def revokes(self, viewport, phone, label):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)
        page.goto(REMOTE + "/harbour/workbench/#admin/people/person?id=%d" % self.wren)

        def press(where, **named):
            target = page.locator(where, **named)
            (target.tap if phone else target.click)(timeout=SETTLED_MS)

        sharing = page.locator('[data-part="sharing"] li', has_text="Harvest")
        sharing.wait_for(timeout=SETTLED_MS)
        press('[data-part="sessions"] button', has_text="Sign out everywhere")
        press(".page-question .btn-primary")
        self.said(page, "Wren Ashdown: 2 session(s) ended. " + STILL_OPEN)
        self.assertEqual([], accounts.sessions_of(self.accounts, self.wren))
        self.assertEqual([True], [link["live"] for link in share_links.listed(data_dir())["shares"]],
                         "a session ended leaves the link open")
        self.seen(page, label + "-links-still-open")

        press('[data-part="sharing"] li button', has_text="Revoke")
        page.locator(".page-question", has_text="Revoke the public link to Harvest?").wait_for(timeout=SETTLED_MS)
        press(".page-question .btn-primary")
        self.said(page, "The link to Harvest is revoked.")
        page.locator('[data-part="sharing"]', has_text="No public link.").wait_for(timeout=SETTLED_MS)
        self.assertEqual([False], [link["live"] for link in share_links.listed(data_dir())["shares"]])
        self.seen(page, label + "-link-revoked")

        press('[data-part="ways"] button', has_text="New invite link")
        self.said(page, "A new invite for Wren Ashdown")
        self.assertNotIn("still open", page.locator(".users-status").inner_text(), "no link left to name")

    def signs_out_before_their_links_are_read(self, viewport, phone, fails):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, held, holding = context.new_page(), [], [True]
        page.route("**/*", self.answer)

        def links(route):
            if fails:
                route.fulfill(status=503, content_type="application/json", body='{"error": "The links are busy."}')
            elif holding[0]:
                held.append(route)
            else:
                self.answer(route)

        page.route(lambda url: urlsplit(url).path.endswith("/api/shares"), links)
        page.goto(REMOTE + "/harbour/workbench/#admin/people/person?id=%d" % self.wren)

        def press(where, **named):
            target = page.locator(where, **named)
            (target.tap if phone else target.click)(timeout=SETTLED_MS)

        press('[data-part="sessions"] button', has_text="Sign out everywhere")
        press(".page-question .btn-primary")
        ended = "Wren Ashdown: 2 session(s) ended. "
        if fails:
            self.said(page, ended + "Their public links could not be read: any they made stay open.")
        else:
            self.said(page, ended + "Reading their public links...")
            holding[0] = False
            for route in held:
                self.answer(route)
            self.said(page, ended + STILL_OPEN)
        self.seen(page, ("phone" if phone else "desktop") + "-signed-out-before-the-links")

    def test_a_press_before_their_links_are_drawn_still_names_them(self):
        self.signs_out_before_their_links_are_read(DESKTOP, False, fails=False)

    def test_on_a_phone_links_that_cannot_be_read_are_said(self):
        self.signs_out_before_their_links_are_read(PHONE, True, fails=True)

    def test_on_the_desktop(self):
        self.revokes(DESKTOP, False, "desktop")

    def test_on_a_phone(self):
        self.revokes(PHONE, True, "phone")


if __name__ == "__main__":
    unittest.main()
