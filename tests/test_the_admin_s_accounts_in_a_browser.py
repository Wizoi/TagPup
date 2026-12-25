"""The admin's accounts on a gathering's Select step, in a real browser (Integration, I59; docs/plans/connections-per-admin.md,
C2; DECISIONS 2026-12-19, #5383): what jsdom cannot see, because it lays nothing out and applies no stylesheet.

The owner at this PC opens a gathering, on the desktop (1440 x 900) and on a phone that chose the desktop page (390 x
844): the gear, Your accounts, sits beside the source cards, and pressed it opens the dialog whole on screen with their
Google and OneDrive accounts, each row and its buttons within the dialog; a family member's name typed before and after
the page is given the focus back (the list read again, the dialog drawn again) keeps every keystroke; Escape puts it
away. A second admin, signed
in at the remote door, opens the same gathering: each of its sources on the owner's connections is a card of its own
with its result and no verb, named "Google account, connected by <the owner>" (the account's address never on the
page), and their own gear lists none of the owner's accounts. An hour after signing in, the second admin sets the owner's
email on the Users page: "Confirm it's you" opens over it, their password confirms, and the email is set (I61). A photo
an iCloud shared album brought in (I62) carries the album's logo on its card, and its details name the contributor Apple
names, the album it came from and the admin who pasted its link.

Two admins as tests/test_a_connection_is_its_admins_own (TwoAdmins) makes them, Google and Microsoft faked at
tagpup.services.https_json (Apple at its opener, as tests/test_a_gathering_fetches_a_shared_album_by_its_link
fakes it). Chromium (Playwright) loads each door's page, every request answered by the app through
Flask's test client of that door: no port, no thread. A home of its own; fictional names. With TAGPUP_SCREENSHOTS naming
a folder, each width's Select step, its dialog and the second admin's cards are saved there.
"""
import datetime
import os
import sys
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_connection_is_its_admins_own import ADDRESS, NAME, PASSWORD, REMOTE, TwoAdmins  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import LOCAL, SIGNED, jpeg  # noqa: E402
from test_a_gathering_fetches_a_shared_album_by_its_link import LINK, REAL_ASK, REAL_DOWNLOAD, TOKEN, FakeApple  # noqa: E402
from test_a_gathering_s_cards_in_a_browser import inside  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402

from tagpup.services import accounts, https_json  # noqa: E402
from tagpup.services.sources import icloud_link  # noqa: E402


class TheAdminsAccountsInABrowser(TwoAdmins):
    def setUp(self):
        super().setUp()   # the owner's Google and OneDrive (Camera Roll) connected; the second admin signed in at the door
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        self.picks(1)
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-1")
        self.onedrive_added(self.onedrive, "")

    def answer(self, route):
        """Each door's page: this PC's requests answered by its app, the private door's by the second admin's session."""
        where = urlsplit(route.request.url)
        if where.netloc == NAME:
            client, base = self.remote, REMOTE
        elif where.hostname == "localhost":
            client, base = self.client, LOCAL
        else:
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        if route.request.method == "POST":
            reply = client.post(asked, base_url=base, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            reply = client.get(asked, base_url=base, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def gathering_page(self, door, viewport, phone):
        """The gathering's page at `door` and `viewport` (on a phone, the desktop page it chose), no error in it."""
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)
        page.goto(door + "/harbour/?view=gathering&value=%d" % self.gathering + ("&desktop=1" if phone else ""))
        return page

    def select_step(self, door, viewport, phone):
        """The gathering's Select step at `door` and `viewport`, its cards drawn (on a phone, the desktop page it chose)."""
        page = self.gathering_page(door, viewport, phone)
        page.locator(".gather-card-google").first.wait_for(timeout=SETTLED_MS)
        page.locator(".gather-card-onedrive").first.wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(200)   # the frame the step is laid out in
        return page

    def shot(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"))

    def press(self, target, phone):
        (target.tap if phone else target.click)()

    def the_owner_opens_their_accounts(self, viewport, phone, label):
        page = self.select_step(LOCAL, viewport, phone)
        gear = page.locator(".gather-accounts-gear")
        gear.wait_for(timeout=SETTLED_MS)
        room = {"x": 0, "y": 0, "width": viewport["width"], "height": viewport["height"]}
        self.assertTrue(inside(gear.bounding_box(), room), ("the gear on screen", viewport, gear.bounding_box()))
        cards = page.locator("#gather-select-cards").bounding_box()
        self.assertLessEqual(gear.bounding_box()["y"] + gear.bounding_box()["height"], cards["y"] + 0.5, "beside, above, the cards")
        each = page.locator("#gather-select-cards > .gather-card")
        for n in range(each.count()):   # at a phone's width one card a row, none running off the screen
            box = each.nth(n).bounding_box()
            self.assertLessEqual(box["x"] + box["width"], viewport["width"] + 0.5, (viewport, n, box))
            self.assertGreaterEqual(box["width"], min(300, viewport["width"] / 4), ("a card's width its words can be read at", viewport, n, box))
        self.shot(page, label + "-select")
        self.press(gear, phone)
        dialog = page.locator(".accounts-dialog .modal-container")
        page.locator(".accounts-dialog .connected-account").first.wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(250)   # the dialog's own scale-in
        box = dialog.bounding_box()
        self.assertTrue(inside(box, room), ("the dialog whole on screen", viewport, box))
        rows = page.locator(".accounts-dialog .connected-account")
        self.assertEqual(2, rows.count(), "the owner's Google and OneDrive accounts")
        self.assertEqual([ADDRESS, ADDRESS], [rows.nth(n).locator("strong").inner_text() for n in range(2)])
        for n in range(rows.count()):
            rows.nth(n).scroll_into_view_if_needed()   # the dialog's body scrolls when the rows outgrow a phone's height
            row = rows.nth(n).bounding_box()
            self.assertTrue(inside(row, box), ("a row within the dialog", viewport, row, box))
            buttons = rows.nth(n).locator("button")
            self.assertEqual(["Sign in again", "Remove"], [buttons.nth(k).inner_text() for k in range(buttons.count())])
            for k in range(buttons.count()):
                self.assertTrue(inside(buttons.nth(k).bounding_box(), row), ("a button within its row", viewport, k))
        self.assertIn("Scans Camera Roll", rows.nth(1).inner_text())
        self.a_name_typed_across_a_read_again_keeps_every_keystroke(page, phone)
        self.shot(page, label + "-accounts")
        page.keyboard.press("Escape")
        self.assertEqual(0, page.locator(".accounts-dialog").count(), "Escape puts it away")

    def a_name_typed_across_a_read_again_keeps_every_keystroke(self, page, phone):
        """Back from another tab, where the owner looked the name up: the page's focus reads the list again and draws the
        dialog again while they type."""
        box = page.locator('.accounts-dialog .connected-service[data-service="microsoft"] .connected-add')
        self.press(box.locator('input[value="family"]'), phone)
        name = box.locator(".connected-whose-name")
        self.press(name, phone)
        page.keyboard.type("Plo")
        name.evaluate("field => { field.dataset.before = 'yes'; }")
        with page.expect_response(lambda reply: urlsplit(reply.url).path.endswith("/api/connected")):
            page.evaluate("window.dispatchEvent(new FocusEvent('focus'))")
        page.wait_for_timeout(100)   # the reply drawn
        self.assertIsNone(name.get_attribute("data-before"), "the dialog drawn again: a new field")
        page.keyboard.type("ver Dunn")
        self.assertEqual("Plover Dunn", name.input_value(), "every keystroke in the field")

    def the_second_admin_opens_the_owners_gathering(self, viewport, phone, label):
        page = self.select_step(REMOTE, viewport, phone)
        google = page.locator('.gather-card-google[aria-label="Google Photos, Google account, connected by Ada Warden"]')
        google.wait_for(timeout=SETTLED_MS)
        self.assertEqual("Google account, connected by Ada Warden", google.locator(".gather-card-account").inner_text())
        self.assertEqual("Waiting for your picks.", google.locator(".gather-card-line").inner_text())
        self.assertNotIn("Look in Google Photos", google.inner_text(), "no verb on another admin's source")
        drive = page.locator('.gather-card-onedrive[aria-label="OneDrive, Microsoft account, connected by Ada Warden"]')
        self.assertEqual(0, drive.locator("button").count(), "no verb on another admin's source")
        self.assertNotIn(ADDRESS, page.content(), "the owner's account never on the second admin's page")
        self.shot(page, label + "-another-admin")
        self.press(page.locator(".gather-accounts-gear"), phone)
        page.locator(".accounts-dialog .connected-service").first.wait_for(timeout=SETTLED_MS)
        self.assertEqual(0, page.locator(".accounts-dialog .connected-account").count(), "none of the owner's accounts")
        self.assertIn("The accounts Tamsin Holloway connected", page.locator(".accounts-dialog").inner_text())

    def an_albums_photo_shows_its_mark(self, viewport, phone, label):
        """The owner pastes an album's link and fetches it; the photo it brought in is a card in the grid whose mark is
        the album's logo, and whose details say who Apple names as its sender and where it came from."""
        apple = FakeApple()
        apple.add(0, jpeg(self.sent, "album-0.jpg", (60, 140, 90)), sender="Ava Lindqvist")
        with mock.patch.object(https_json, "_OPENER", apple), mock.patch.object(https_json, "ask", REAL_ASK), \
                mock.patch.object(https_json, "download", REAL_DOWNLOAD):
            self.post("sources/add", id=self.gathering, source="icloud_link", link=LINK)
            self.post("fetch", id=self.gathering, source="icloud_link", account=0, folder=icloud_link.place_of(TOKEN))
            self.wait()
        page = self.gathering_page(LOCAL, viewport, phone)
        info = page.locator(".thumbnail-card .gather-info").first
        info.wait_for(timeout=SETTLED_MS)
        logo = page.locator(".thumbnail-card .gather-source-logo").first
        self.assertEqual("common/icons/icloud.svg", logo.get_attribute("src"))
        page.wait_for_function("(img) => img.complete && img.naturalWidth > 0", arg=logo.element_handle(),
                               timeout=SETTLED_MS)
        self.assertTrue(logo.is_visible(), "the album's logo drawn on its card")
        self.assertEqual("Details: from an iCloud shared album", info.get_attribute("aria-label"))
        self.press(info, phone)
        details = page.locator("#candidate-info")
        details.wait_for(timeout=SETTLED_MS)
        self.assertIn("Sent by Ava Lindqvist to Beach Week, added by Ada Warden", details.inner_text())
        self.assertNotIn(TOKEN[3:], page.content(), "the link never on the page")
        self.shot(page, label + "-album-photo")

    def test_on_the_desktop_an_albums_photo_carries_its_logo_and_its_sender(self):
        self.an_albums_photo_shows_its_mark(DESKTOP, False, "desktop")

    def test_on_a_phone_an_albums_photo_carries_its_logo_and_its_sender(self):
        self.an_albums_photo_shows_its_mark(PHONE, True, "phone")

    def test_an_hour_after_signing_in_an_email_is_set_on_the_users_page_after_confirming_its_you(self):
        real = accounts._now
        self.enterContext(mock.patch.object(accounts, "_now", lambda: real() + datetime.timedelta(hours=1)))
        context = self.browser.new_context(viewport=DESKTOP)
        self.addCleanup(context.close)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)
        page.goto(REMOTE + "/harbour/workbench/#users")
        line = page.locator('li[data-person="%d"] .users-person-head' % self.admin)
        line.wait_for(timeout=SETTLED_MS)
        line.click()
        page.locator('li[data-person="%d"] .users-actions button' % self.admin, has_text="Email").click()
        asked = page.locator(".page-question")
        asked.locator(".page-question-field").fill("ada.warden@example.org")
        asked.locator(".btn-primary").click()
        box = page.locator(".confirm-box")
        box.wait_for(state="visible", timeout=SETTLED_MS)
        self.assertIn("an email is set only in the 10 minutes", box.inner_text(), "the server's sentence says why")
        page.wait_for_timeout(250)   # the dialog's own scale-in
        self.shot(page, "desktop-users-confirm")
        box.locator(".confirm-box-password").fill(PASSWORD)
        box.locator('[data-choice="password"]').click()
        page.locator(".users-status", has_text="Ada Warden's email is set.").wait_for(timeout=SETTLED_MS)
        self.assertEqual(0, page.locator(".confirm-box").count())
        self.assertEqual("ada.warden@example.org", next(p["email"] for p in accounts.people(self.accounts) if p["id"] == self.admin))

    def the_admin_reads_which_door_a_way_in_came_by(self, viewport, phone, label):
        """Tamsin signed in at the remote door (setUp, the real sign-in) and was then refused there: her events say which door."""
        refused = self.remote.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": "tamsin", "password": "not it"})
        self.assertEqual(400, refused.status_code)
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)
        page.goto(REMOTE + "/harbour/workbench/#users")
        line = page.locator('li[data-person="%d"] .users-person-head' % self.second)
        line.wait_for(timeout=SETTLED_MS)
        self.press(line, phone)
        events = page.locator('li[data-person="%d"] .users-person-events li' % self.second)
        events.first.wait_for(timeout=SETTLED_MS)
        said = [events.nth(n).inner_text() for n in range(events.count())]
        self.shot(page, label + "-users-door")
        self.assertTrue(any("signed in" in s and "at the remote door" in s for s in said), said)
        self.assertTrue(any("failed" in s and "wrong password" in s and "at the remote door" in s for s in said), said)

    def test_on_the_desktop_the_admin_reads_which_door_a_way_in_came_by(self):
        self.the_admin_reads_which_door_a_way_in_came_by(DESKTOP, False, "desktop")

    def test_on_a_phone_the_admin_reads_which_door_a_way_in_came_by(self):
        self.the_admin_reads_which_door_a_way_in_came_by(PHONE, True, "phone")

    def test_on_the_desktop_the_gear_opens_the_owners_accounts_whole_on_screen(self):
        self.the_owner_opens_their_accounts(DESKTOP, False, "desktop")

    def test_on_a_phone_the_gear_opens_the_owners_accounts_whole_on_screen(self):
        self.the_owner_opens_their_accounts(PHONE, True, "phone")

    def test_on_the_desktop_a_second_admin_sees_the_owners_sources_by_whom_with_no_verb(self):
        self.the_second_admin_opens_the_owners_gathering(DESKTOP, False, "desktop")

    def test_on_a_phone_a_second_admin_sees_the_owners_sources_by_whom_with_no_verb(self):
        self.the_second_admin_opens_the_owners_gathering(PHONE, True, "phone")


if __name__ == "__main__":
    import unittest
    unittest.main()
