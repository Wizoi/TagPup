"""The admin opens Status > Resources to see why the disk is filling, on the PC and on a phone at the private door
(Integration, I110; docs/plans/storage-view.md, SV4): the Storage section, below the limits and above the graphs, shows a
row for every folder TagPup fills on its own, in the server's order and words, each with its path, size, files, oldest
item and its disk's free space; a folder not made yet says so; the write audit, which cannot be read, says why and never
0; the holding row opens to each gathering a held file waits for, the one whose library is gone said so with no link, and
a gathering's link opens it in its library; Look again double-clicked asks once, its button disabled while it is on its
way; the tab's half-minute poll asks again only while the page has no whole answer -- a Look again the server did not
answer, or one given the last look while another tab's was under way -- and then shows the new look; a look cut short
says "at least" and why (its bound or a share that did not answer, what could not be read, files not on this disk), a
trace file on a share that did not answer "not reached", the recycle copies under OneDrive "not looked at" with why; a
page newer than its server says to reload after the update; a long name wraps, never widening the page; at a phone's
width each row is a block.

Chromium (Playwright) loads this PC's pages, every request answered by the app through Flask's test client: no port, no
thread. The gatherings and their held files made as the gather writers make them, in a home of its own. With
TAGPUP_SCREENSHOTS naming a folder, each width's section is saved there. Fictional names only.
"""
import io
import os
import sys
import threading
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_admin_sees_what_tagpup_keeps_on_disk import AT, ORDER, Marked, jpeg, put  # noqa: E402
import web_client  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.files import recycle_bin, shares  # noqa: E402
from tagpup.services import gather_import, storage  # noqa: E402
from tagpup.store import gather  # noqa: E402

LOCAL = "http://localhost:8090"
STORAGE = "/api/activity/storage"
ROW = '#storage-body tr[data-folder="%s"]'
OLDER = "This server is older than the page: reload after the update."
UNANSWERED = "The server did not answer: it is asked again with the next refresh of the tab."
#: A folder of copies before a repair, named long: it wraps in its row.
LONG = "before-repair-" + "the-photos-of-the-lakeside-regatta-and-the-harbour-picnic-" * 3 + "20261201"


class TheStorageSectionInABrowser(unittest.TestCase):

    def setUp(self):
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        app, self.home = web_client.app_for(self)
        self.client = app.test_client()
        self.errors = []
        self.asked = []      # every storage request's query, as the page sent it
        self.held = []       # Look again's requests held unanswered, while a test says so
        self.holding = False
        self.older = False   # the server is one before the storage route
        self.dropped = False   # no storage request gets an answer (the server restarting, the connection gone)
        storage.forget()
        self.addCleanup(storage.forget)
        caches = mock.patch.dict(os.environ, {"TORCH_HOME": os.path.join(self.home.root, "torch"),
                                              "HF_HUB_CACHE": os.path.join(self.home.root, "hub")})
        caches.start()
        self.addCleanup(caches.stop)
        at_once = mock.patch.object(storage, "AGAIN_SECONDS", 0.0)   # each Look again walks: the test counts what is sent
        at_once.start()
        self.addCleanup(at_once.stop)
        self.data = self.home.data
        self.library = Library(self.home.library("library.db"))
        self.picnic, self.regatta, self.gone = (self.gathering("library.db"), self.gathering("library.db"),
                                                self.gathering("moved.db"))
        shared, own = jpeg(10), jpeg(120)
        self.sent(self.picnic, "Marisol Venn", shared, "IMG_0412.jpg")
        self.sent(self.regatta, "Ida Marsh", shared, "DSC_1001.jpg")   # the same photo, another gathering
        self.sent(self.picnic, "Theo Brannock", own, "IMG_0413.jpg")
        self.sent(self.gone, "Theo Brannock", own, "IMG_0413.jpg")
        put(os.path.join(self.data, "backups", "library", "daily", "library-20261228.db"), 3000)
        put(os.path.join(self.data, "backups", LONG, "IMG_0001.jpg"), 700)
        put(os.path.join(self.library.thumbs, "00", "photo0.jpg"), 100)
        put(os.path.join(self.library.audit, "library-1.audit"), 10)
        real = shares.listing

        def listing(folder):
            if folder == self.library.audit:
                raise PermissionError(13, "Access is denied")
            return real(folder)
        unreadable = mock.patch.object(shares, "listing", listing)
        unreadable.start()
        self.addCleanup(unreadable.stop)

    def gathering(self, library):
        return gather.write(gather.file_in(self.data), lambda conn: gather.add_gathering(
            conn, library, None, "2026-12-27T14:00:00Z", "2026-12-27T23:00:00Z", "America/Toronto", ("drop",), 1, AT))

    def sent(self, gathering_id, sender, data, name):
        path = gather.file_in(self.data)
        contributor = gather.write(path, lambda conn: gather.add_contributor(conn, gathering_id, sender, "drop", AT))
        taken = gather_import.take_in(path, gathering_id, contributor, "drop", io.BytesIO(data), name, at=AT)
        self.assertTrue(taken.ok, taken)

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        if where.path == STORAGE:
            self.asked.append(where.query)
            if self.dropped:
                route.abort()
                return
            if self.older:
                route.fulfill(status=404, headers={"Content-Type": "application/json"},
                              body='{"success": false, "error": "Not found"}')
                return
            if self.holding:
                self.held.append(route)
                return
        self.fulfil(route)

    def fulfil(self, route):
        where = urlsplit(route.request.url)
        asked = where.path + ("?" + where.query if where.query else "")
        reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def opened(self, viewport, every=None):
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.route("**/*", self.answer)
        page.goto(LOCAL + "/activity/" + ("?every=%d" % every if every else "") + "#resources")
        return page

    def settled(self, page):
        page.locator(ROW % "holding").wait_for(timeout=SETTLED_MS)
        page.locator("#storage-again:enabled").wait_for(timeout=SETTLED_MS)

    def look(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:   # the section on the whole page, so the header kept at the top covers none of it
            box = page.evaluate("(() => { const r = document.getElementById('resources-storage').getBoundingClientRect(); "
                                "return {x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height}; })()")
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True, clip=box)

    def cells(self, page, key):
        return [text.strip() for text in page.locator(ROW % key + " > td").all_inner_texts()]

    def test_every_folder_is_a_row_and_the_holding_row_opens_to_its_gatherings_at_either_width(self):
        for name, viewport in (("desktop", DESKTOP), ("phone", PHONE)):
            with self.subTest(name):
                page = self.opened(viewport)
                self.settled(page)
                keys = page.locator("#storage-body tr[data-folder]").evaluate_all("rows => rows.map(r => r.dataset.folder)")
                self.assertEqual(ORDER, keys)
                section = page.locator("#resources-storage").bounding_box()
                limits = page.locator("#resources-limits").bounding_box()
                graphs = page.locator("#resources-body").bounding_box()
                self.assertTrue(limits["y"] + limits["height"] <= section["y"] <= graphs["y"], (limits, section, graphs))
                self.assertRegex(page.locator("#storage-at").inner_text(), r"^as of \d{4}-\d\d-\d\d \d\d:\d\d:\d\d")

                audit = self.cells(page, "audit")
                self.assertIn("could not read", audit[0])
                self.assertEqual(["not read", "", ""], audit[1:4], "a folder not read is never 0")
                self.assertEqual(["not made yet", ""], self.cells(page, "incoming")[1:3], "said once")
                backups = self.cells(page, "backups")
                self.assertIn(LONG, backups[0])
                self.assertRegex(backups[4], r"free of")

                held = page.locator(ROW % "holding")
                opener = held.locator("button.open-held")
                self.assertEqual("Waiting for 3 gatherings", opener.inner_text())
                opener.click()
                self.assertEqual("true", opener.get_attribute("aria-expanded"))
                lines = held.locator(".storage-gatherings li")
                self.assertEqual(3, lines.count())
                links = held.locator(".storage-gatherings a")
                self.assertEqual(["/library/?view=gathering&value=%d" % each for each in (self.picnic, self.regatta)],
                                 links.evaluate_all("links => links.map(a => a.getAttribute('href'))"))
                gone = lines.filter(has_text="Gathering %d" % self.gone)
                self.assertIn("library gone", gone.inner_text())
                self.assertEqual(0, gone.locator("a").count(), "no link to a library no longer in the home")
                self.assertIn("1 also in another gathering", lines.filter(has_text="Gathering %d" % self.regatta).inner_text())

                width = page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
                self.assertLessEqual(width[0], width[1], "a long name widened the page")
                shown = held.evaluate("row => getComputedStyle(row).display")
                self.assertEqual("block" if viewport is PHONE else "table-row", shown)
                self.look(page, "storage-" + name)
        self.assertEqual([], self.errors)

    def test_a_gatherings_link_opens_it_in_its_library(self):
        page = self.opened(DESKTOP)
        self.settled(page)
        page.locator(ROW % "holding" + " button.open-held").click()
        page.locator(ROW % "holding" + " a", has_text="Gathering %d" % self.picnic).click()
        page.wait_for_url("**/library/?view=gathering&value=%d" % self.picnic, timeout=SETTLED_MS)
        page.locator("#gather-steps").wait_for(timeout=SETTLED_MS)
        self.assertEqual([], self.errors)

    def test_look_again_double_clicked_asks_once_and_the_poll_never_asks(self):
        page = self.opened(DESKTOP, every=100)   # the tab's poll every second
        self.settled(page)
        self.assertEqual([""], self.asked, "the tab's first showing asks once")
        self.holding = True
        page.locator("#storage-again").dblclick()
        self.assertTrue(page.locator("#storage-again").is_disabled(), "disabled while its look is on its way")
        self.assertEqual("looking...", page.locator("#storage-at").inner_text())
        self.holding = False
        for route in self.held:
            self.fulfil(route)
        page.locator("#storage-again:enabled").wait_for(timeout=SETTLED_MS)
        for _ in range(2):   # two more of the tab's polls, answered
            with page.expect_response(lambda response: "/api/activity/resources?" in response.url, timeout=SETTLED_MS):
                pass
        self.assertEqual(["", "again=1"], self.asked, "a double click sent one Look again; the poll asked nothing")
        self.assertEqual([], self.errors)

    def test_a_look_again_with_no_answer_is_asked_again_by_the_poll(self):
        page = self.opened(DESKTOP, every=100)   # the tab's poll every second
        self.settled(page)
        before = self.cells(page, "logs")[1]
        put(os.path.join(self.data, "logs", "tagpup_web.log"), 5000)
        self.dropped = True
        page.locator("#storage-again").click()
        page.locator("#storage-status", has_text=UNANSWERED).wait_for(timeout=SETTLED_MS)   # stays while nothing answers
        self.assertEqual(["again=1", "again=1"], self.asked[1:3], "Look again, sent again while nothing answered")
        with page.expect_event("requestfailed", lambda request: request.url.endswith(STORAGE), timeout=SETTLED_MS):
            pass   # the tab's poll asks too, and is not answered either
        self.assertEqual(UNANSWERED, page.locator("#storage-status").inner_text())
        self.assertEqual(before, self.cells(page, "logs")[1], "the answer before it is kept")
        unanswered = len(self.asked)
        self.dropped = False
        page.wait_for_function("() => !document.getElementById('storage-status').textContent", timeout=SETTLED_MS)
        self.assertIn("", self.asked[unanswered:], "the poll asked once more, as the sentence said")
        self.assertEqual([], self.errors)

    def test_a_look_again_given_the_last_look_while_another_walks_is_asked_again_until_that_walk_is_shown(self):
        page = self.opened(DESKTOP, every=100)
        self.settled(page)
        walking = threading.Lock()
        walking.acquire()   # another tab's walk, under way
        with mock.patch.object(storage, "_walking", walking), mock.patch.object(storage, "WAIT_SECONDS", 0.01):
            page.locator("#storage-again").click()
            page.locator("#storage-status", has_text=storage.UNDER_WAY).wait_for(timeout=SETTLED_MS)
            with page.expect_response(lambda response: response.url.endswith(STORAGE), timeout=SETTLED_MS):
                pass   # the poll asks while that walk is on its way, and is told so again
            self.assertEqual(storage.UNDER_WAY, page.locator("#storage-status").inner_text())
            put(os.path.join(self.data, "logs", "tagpup_web.log"), 5000)
            walking.release()
            self.client.get(STORAGE + "?again=1", base_url=LOCAL)   # that walk ends, and is kept
        page.wait_for_function("() => !document.getElementById('storage-status').textContent", timeout=SETTLED_MS)
        self.assertIn("4.9 KB", self.cells(page, "logs")[1], "the walk that was under way is shown")
        self.assertEqual([], self.errors)

    def test_a_look_cut_short_says_at_least_and_why(self):
        traces = self.library.face_trace_file
        put(traces, 10)
        put(os.path.join(self.data, "backups", "away.db"), 20)
        put(os.path.join(self.data, "backups", "kept", "library-1.db"), 30)
        put(os.path.join(self.data, "backups", "locked", "library-2.db"), 40)
        mirror = os.path.join(self.home.root, "OneDrive", "Downloads", recycle_bin.MIRROR_FOLDER)
        os.makedirs(mirror)
        real = shares.listing

        def listing(folder):
            if folder == traces:
                raise NotADirectoryError(20, "Not a directory")
            if folder == os.path.dirname(traces):
                return shares.UNANSWERED   # the trace file's folder is on a share that did not answer
            if folder.endswith("locked"):
                raise PermissionError(13, "Access is denied")
            found = real(folder)
            return [Marked(entry, 0x400000) if entry.name == "away.db" else entry for entry in found]
        with mock.patch.object(shares, "listing", listing), mock.patch.object(recycle_bin, "mirror_root", lambda: mirror), \
                mock.patch.dict(os.environ, {"OneDrive": os.path.join(self.home.root, "OneDrive")}):
            page = self.opened(DESKTOP)
            self.settled(page)
        backups = self.cells(page, "backups")
        self.assertTrue(backups[1].startswith("at least ") and backups[2].startswith("at least "), backups)
        self.assertIn("1 could not be read.", backups[0])
        self.assertIn("1 file not on this disk (OneDrive's on demand): not counted.", backups[0])
        trace = self.cells(page, "traces")
        self.assertEqual("not reached", trace[1], "a file on a share that did not answer was not reached, not 'not made yet'")
        self.assertIn("The look stopped at its bound", trace[0])
        recycle = self.cells(page, "recycle")
        self.assertEqual("not looked at", recycle[1])
        self.assertIn("Under OneDrive", recycle[0])
        self.look(page, "storage-cut-short")
        self.assertEqual([], self.errors)

    def test_a_page_newer_than_its_server_says_to_reload_after_the_update(self):
        self.older = True
        page = self.opened(PHONE)
        page.locator("#storage-status", has_text=OLDER).wait_for(timeout=SETTLED_MS)
        self.assertEqual(0, page.locator("#storage-body tr").count())
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
