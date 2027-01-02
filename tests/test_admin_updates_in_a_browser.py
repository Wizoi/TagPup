"""The admin at the private door holds updates and checks for one, on Status in a real browser (Integration, I79;
docs/plans/server-install-and-updates.md, U5c): Now's Updates says the release staged and what it waits for; Hold
updates turns into Resume updates with Check now waiting until updates go on, a double click on Check now starts one
check; on a phone the section fits the screen; the owner's installed copy says its updates are installed by hand and
offers no button. Chromium (Playwright), launched by the test in its own profile, every request answered by the app
through Flask's test client with the admin's session: no port, no thread of a server. A home of its own, the installed
folder the test's, the runner a real one whose update check is a stand-in (GitHub is never asked). With
TAGPUP_SCREENSHOTS naming a folder, each width's page is saved there to be looked at.
"""
import os
import sys
import threading
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS  # noqa: E402
from test_the_admin_at_the_private_door_opens_status_in_a_browser import ThePrivateDoorInABrowser  # noqa: E402
from test_the_admin_holds_or_checks_for_updates import ENDS_WITHIN, V1, V2, taken_first, write_state  # noqa: E402
from test_the_remote_door import REMOTE  # noqa: E402

from tagpup.core.result import Result  # noqa: E402
from tagpup.deploy import attestation, updater  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.web import activity_routes  # noqa: E402

CHECK = "/api/activity/updates/check"
STAGED = dict(checked="2026-12-27T10:00:00", running=V1, found=V2, taking=V2, staged=V2,
              waits_for=updater.WAITS_FOR_SWITCH, failure=None, failures=0)


class UpdatesOnStatusInABrowser(ThePrivateDoorInABrowser):
    def setUp(self):
        super().setUp()
        self.installed = os.path.join(self.home.root, "installed")
        os.makedirs(os.path.join(self.installed, updater.VERSIONS, V2))
        self.enterContext(mock.patch.object(updater, "installed_of", lambda code_root=None: self.installed))
        self.checks, self.posted = [], []
        registry = recurring.Registry()
        recurring.register_updates(registry)
        self.runner = recurring.Runner(lambda: [], registry=registry, given={recurring.UPDATES: self.check})
        self.enterContext(mock.patch.object(activity_routes, "recurring_runner", lambda: self.runner))
        self.addCleanup(self.ended)

    def check(self, stopping):
        """The stand-in check: it finds nothing newer than what is staged, and says when it looked."""
        self.checks.append(stopping)
        write_state(self.installed, **dict(STAGED, checked="2026-12-27T10:05:00"))
        return Result(attempted=1)

    def ended(self):
        for thread in [each for each in threading.enumerate() if each.name == "RunNowThread"]:
            thread.join(ENDS_WITHIN)

    def answer(self, route):
        if route.request.method == "POST":
            self.posted.append(urlsplit(route.request.url).path)
        super().answer(route)

    def status(self, viewport, phone=False):
        page = self.page(viewport, phone=phone)
        page.goto(REMOTE + "/activity/")
        page.locator("#updates-body .card, #updates-body .detail").first.wait_for(timeout=SETTLED_MS)
        return page

    def test_at_a_desktops_width_the_admin_holds_updates_then_checks_once(self):
        write_state(self.installed, **STAGED)
        page = self.status(DESKTOP)
        body = page.locator("#updates-body")
        self.assertIn(V2, body.inner_text())
        self.assertIn("the switch to it", body.inner_text())
        page.locator("#updates-hold").scroll_into_view_if_needed()
        self.saved(page, "updates-desktop.png")

        page.locator("#updates-hold").click()
        page.locator("#updates-hold", has_text="Resume updates").wait_for(timeout=SETTLED_MS)
        self.assertTrue(page.locator("#updates-check").is_disabled(), "Check now offered while updates are held")
        self.assertTrue(updater.state(self.installed)["held"])
        self.assertIn(V2, body.inner_text(), "held, the staged release stays")
        self.assertIn(updater.WAITS_FOR_HOLD, body.inner_text())
        self.assertNotIn(updater.WAITS_FOR_SWITCH, body.inner_text(), "Held beside: waits for the switch")
        self.saved(page, "updates-held-desktop.png")
        page.locator("#updates-hold").click()
        page.locator("#updates-hold", has_text="Hold updates").wait_for(timeout=SETTLED_MS)
        self.assertFalse(updater.state(self.installed)["held"])

        page.locator("#updates-check").dblclick()
        page.locator("#updates-said", has_text="A check has started").wait_for(timeout=SETTLED_MS)
        self.ended()
        self.assertEqual((1, 1), (self.posted.count(CHECK), len(self.checks)), "a double click started two checks")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), DESKTOP["width"])

    def test_at_a_phones_width_a_failing_check_is_said_and_the_section_fits(self):
        write_state(self.installed, **dict(STAGED, staged=None, waits_for=None, failures=updater.SAY_AFTER,
                                           failure="the release source did not answer: timed out"))
        page = self.status(PHONE, phone=True)
        body = page.locator("#updates-body")
        self.assertIn("3 checks in a row failed", body.inner_text())
        page.locator("#updates-check").scroll_into_view_if_needed()
        box = page.locator("#updates-hold").bounding_box()
        self.assertLessEqual(box["x"] + box["width"], PHONE["width"], "Hold updates is past the screen's edge")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), PHONE["width"], "wider than the screen")
        self.saved(page, "updates-phone.png")

    def test_in_a_container_the_newest_needing_a_newer_image_says_so_beside_the_one_taken_first(self):
        """The check took an older release first because the newest needs a newer image: at both widths the page says
        why, and the fix, and fits the screen."""
        state = taken_first(self.home.root)
        write_state(self.installed, **state)
        for viewport, phone, name in ((DESKTOP, False, "updates-taken-first-desktop.png"),
                                      (PHONE, True, "updates-taken-first-phone.png")):
            page = self.status(viewport, phone=phone)
            said = page.locator("#updates-body dd", has_text="before " + state["found"]).inner_text()
            self.assertIn(state["taking"], said)
            self.assertIn(attestation.NEWER_IMAGE, said)
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"],
                                 "wider than the screen")
            self.saved(page, name)

    def test_the_owners_installed_copy_installs_its_updates_by_hand(self):
        with mock.patch.object(activity_routes, "recurring_runner", lambda: None):
            page = self.status(DESKTOP)
            self.assertEqual("Updates are installed by hand on this machine.", page.locator("#updates-body").inner_text())
            self.assertEqual(0, page.locator("#updates-body button").count())


if __name__ == "__main__":
    unittest.main()
