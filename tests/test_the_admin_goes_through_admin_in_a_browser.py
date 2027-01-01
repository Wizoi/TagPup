"""The admin goes through Admin in a real browser (Integration, I65; docs/plans/admin-redesign.md, AR6): opening the
workbench, sees the overview -- what needs attention, counted on the rail too, and a card a page -- goes into each page
and tab and Back, one step a card; every old bookmark opens the tab its view became, its query kept, and a library just
made still opens Manage folders at its root. A setting not saved is asked of at a tab as at a view: Stay puts the address
back; then an old #history?... bookmark, then another library chosen on the overview, which stays the overview. A
contributor and a viewer see no Admin; the contributor is told #admin and each old address is not open to their role, and
the viewer, whom the server refuses the whole workbench page, that their role does not allow it; nothing of the admin's
asked. At 1440x900 and at 390x844, nothing scrolling sideways. What jsdom cannot see: the layout, Back.

Chromium (Playwright) loads the pages, every request answered by the app through Flask's test client: no port, no
thread, in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each place at each width is saved there. Fictional
names only.
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_admin_at_the_private_door_opens_status_in_a_browser as private  # noqa: E402
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import SETTLED_MS  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import LOCAL, TABS, WIDTHS, StatusInABrowser  # noqa: E402

from tagpup.core import resources  # noqa: E402
from tagpup.resource_records import KILL, Writer  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import auth  # noqa: E402

WORKBENCH = LOCAL + "/library/workbench/"

#: Each page of Admin and its tabs, as the overview's cards give them.
PLACES = {"people": ["people", "sharing"], "activity": ["changes", "looked"], "settings": ["library", "home", "pc"],
          "security": ["security"]}

#: Each address a view had before it was a tab, and the tab's.
BOOKMARKS = {"#settings": "#admin/settings/library", "#users": "#admin/people",
             "#links": "#admin/people/sharing", "#usage?days=7": "#admin/activity/looked?days=7",
             "#history?what=rotate&by=wren": "#admin/activity/changes?what=rotate&by=wren"}


def address(page, tab):
    return "#admin/%s" % page + ("" if tab == page else "/" + tab)


class TheAdminGoesThroughAdmin(StatusInABrowser):

    def served(self):
        app, self.home = web_client.app_for(self)
        library_actions.create(self.home.library("meadow.db"))
        Writer(resources.PROD, "8090").write(
            KILL, tree={"pid": 4242, "what": "python"}, limit="handles", value=24000, ceiling=20000, ended=[4242],
            asked_to_stop_first=True, said="The index child held 24000 handles, past 20000: stopped.")
        return app

    def fits(self, page, viewport):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)

    def overview(self, page, viewport, library="library"):
        page.locator(".admin-card[data-page=settings]").wait_for(timeout=SETTLED_MS)
        self.assertEqual((LOCAL + "/%s/workbench/#admin" % library, "TagPup - Admin"), (page.url, page.title()))
        self.fits(page, viewport)

    def at(self, page, place, tab, viewport, hash_=None):
        """The page `place` of Admin on its tab `tab`: its address, its trail, the tab marked, its view drawn alone."""
        page.locator("#tab-%s[aria-selected=true]" % tab).wait_for(timeout=SETTLED_MS)
        page.wait_for_function("id => document.getElementById(id).childElementCount > 0", arg="pane-" + tab, timeout=SETTLED_MS)
        self.assertEqual(WORKBENCH + (hash_ or address(place, tab)), page.url)
        self.assertEqual([tab], [each for each in PLACES[place] if page.locator("#pane-" + each).is_visible()])
        self.assertEqual(["admin"], page.eval_on_selector_all(".rail [aria-current=page]", "all => all.map(a => a.dataset.rail)"))
        self.fits(page, viewport)

    def test_the_overview_each_page_each_tab_and_back(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                page = self.opened(WORKBENCH, viewport)
                self.overview(page, viewport)
                item = page.locator(".admin-item")
                self.assertEqual(1, item.count())
                self.assertIn("The index child held 24000 handles", item.inner_text())
                count = page.locator('.rail [data-rail="admin"] .rail-count')
                count.wait_for(timeout=SETTLED_MS)
                self.assertEqual("1", count.inner_text())
                self.assertFalse(page.locator('.rail [data-rail="history"]').is_visible(), "an admin's History is in Admin")
                self.assertEqual(TABS, page.eval_on_selector_all(
                    ".admin-card[data-page=status] .admin-tabs a", "all => all.map(a => a.hash.slice(1))"), "Status's own tabs")
                self.look(page, "admin-overview-" + name)
                for place, tabs in PLACES.items():
                    page.locator('.admin-card[data-page="%s"] h3 a' % place).click()
                    self.at(page, place, tabs[0], viewport)
                    for tab in reversed(tabs):
                        page.locator("#tab-" + tab).click()
                        self.at(page, place, tab, viewport)
                        self.look(page, "admin-%s-%s-%s" % (place, tab, name))
                    page.go_back()   # one step: the card, whatever tabs were chosen after it
                    self.overview(page, viewport)
                page.locator(".admin-card[data-page=activity] .admin-tabs a", has_text="Looked at").click()
                self.at(page, "activity", "looked", viewport)
                page.locator(".page-trail a").click()
                self.overview(page, viewport)
                page.locator(".admin-card[data-page=status] h3 a").click()
                self.on(page, "now", viewport)
                waiting = page.locator("#waiting")
                waiting.get_by_text("1 thing needs attention.").wait_for(timeout=SETTLED_MS)
                waiting.locator("a").click()
                self.overview(page, viewport)
        self.assertEqual([], self.errors)

    def test_each_old_bookmark_opens_what_it_named_and_an_address_naming_nothing_the_nearest(self):
        for name, viewport in WIDTHS:
            for old, now in BOOKMARKS.items():
                with self.subTest(width=name, bookmark=old):
                    page = self.opened(WORKBENCH + old, viewport)
                    place, tab = (now.split("?")[0].split("/")[1:] * 2)[:2]
                    self.at(page, place, tab, viewport, now)
                    page.context.close()
            for old, now in (("#admin/no-such-page", "#admin"), ("#admin/activity/no-such-tab", "#admin/activity/changes")):
                with self.subTest(width=name, address=old):
                    page = self.opened(WORKBENCH + old, viewport)
                    page.wait_for_url(WORKBENCH + now, timeout=SETTLED_MS)
                    page.context.close()
        self.assertEqual([], self.errors)

    def test_a_setting_not_saved_then_an_old_bookmark_then_another_library(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                page = self.opened(WORKBENCH + "#settings", viewport)
                field = page.locator('[data-setting="candidates.tags"]')
                field.wait_for(timeout=SETTLED_MS)
                field.fill("Barn")
                question = page.locator(".settings-leave-modal")
                for leave in (lambda: page.locator(".page-trail a").click(),
                              lambda: page.evaluate("window.location.hash = '#history?by=wren'")):
                    leave()
                    question.locator("[data-choice=stay]").click()
                    self.at(page, "settings", "library", viewport)
                    self.assertEqual("Barn", field.input_value())
                self.look(page, "admin-settings-stayed-" + name)
                page.evaluate("window.location.hash = '#history?by=wren'")
                question.locator("[data-choice=discard]").click()
                self.at(page, "activity", "changes", viewport, "#admin/activity/changes?by=wren")
                page.locator(".page-trail a").click()
                self.overview(page, viewport)
                page.locator("#chrome .chrome-pill-button").click()
                page.locator("#chrome-libraries [role=option]", has_text="meadow").click()
                page.wait_for_url(LOCAL + "/meadow/**", timeout=SETTLED_MS)
                self.overview(page, viewport, "meadow")
        self.assertEqual([], self.errors)

    def test_a_library_just_made_opens_manage_folders_at_its_root(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                photos = tempfile.mkdtemp(prefix="orchard_")
                self.addCleanup(shutil.rmtree, photos, True)
                page = self.opened(WORKBENCH, viewport)
                self.overview(page, viewport)
                page.locator("#chrome .chrome-pill-button").click()
                page.locator("#chrome-libraries [role=option]", has_text="New library...").click()
                modal = page.locator("#new-library-modal")
                modal.locator("input[aria-label='Library name']").fill("orchard-" + name)
                modal.locator("input[aria-label=\"Root's name\"]").fill("orchard-" + name)
                modal.locator("input[aria-label=\"Root's folder\"]").fill(photos)
                modal.locator(".btn-primary").click()
                page.wait_for_url(LOCAL + "/orchard-%s/workbench/#admin/settings/library" % name, timeout=SETTLED_MS)
                page.locator(".folder-manager-parent", has_text=os.path.basename(photos)).wait_for(timeout=SETTLED_MS)
        self.assertEqual([], self.errors)


class WhoIsNoAdminSeesNone(private.ThePrivateDoorInABrowser):

    def test_a_contributor_and_a_viewer_are_told_it_is_not_theirs(self):
        for login, role in (("tern", accounts.CONTRIBUTOR), ("wren", accounts.VIEWER)):
            self.signed_in(login, role)
            for name, viewport in WIDTHS:
                with self.subTest(role=role, width=name):
                    page = self.page(viewport)
                    asked = []
                    page.on("request", lambda request, into=asked: into.append(request.url))
                    page.goto(private.REMOTE + "/library/workbench/")
                    if role == accounts.VIEWER:
                        self.assertIn(auth.NOT_YOUR_ROLE, page.locator("body").inner_text())
                        self.saved(page, "admin-refused-%s-%s.png" % (role, name))
                        page.goto(private.REMOTE + "/library/")
                        page.locator('.rail [data-rail="home"]').wait_for(timeout=SETTLED_MS)
                        self.assertFalse(page.locator('.rail [data-rail="admin"]').is_visible())
                        self.assertEqual([], [url for url in asked if "/api/activity/attention" in url])
                        continue
                    page.wait_for_url("**/#history", timeout=SETTLED_MS)
                    self.assertEqual("TagPup - History", page.title(), "the page's first view that is theirs")
                    self.assertTrue(page.locator('.rail [data-rail="history"]').is_visible())
                    self.assertFalse(page.locator('.rail [data-rail="admin"]').is_visible())
                    for old, title in (("#admin", "Admin"), ("#admin/people", "Admin"), ("#settings", "Settings"),
                                       ("#users", "Users"), ("#links", "Public links"), ("#usage", "Usage")):
                        page.evaluate("hash => { window.location.hash = hash; }", old)
                        page.locator(".view-missing", has_text="%s is not open to your role in this library." % title).wait_for(
                            timeout=SETTLED_MS)
                        self.assertTrue(page.url.endswith("/workbench/" + old), page.url)
                    self.saved(page, "admin-refused-%s-%s.png" % (role, name))
                    self.assertEqual([], [url for url in asked if "/api/activity" in url or "/api/settings" in url])


if __name__ == "__main__":
    unittest.main()
