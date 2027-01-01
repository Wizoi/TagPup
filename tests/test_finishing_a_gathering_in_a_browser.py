"""The owner finishes a gathering at its step 4 in a real browser (Integration, I52; docs/plans/gather-redesign.md, Y10;
DECISIONS 2026-12-19, "A GATHERING ENDS AT ITS STEP 4, FINISH, WITH ONE BUTTON"): what jsdom cannot see, because it
applies no stylesheet and lays nothing out. Two of three photos kept: the step strip shows 4 Finish current, its four steps
on one line and within the window, the one button "Save 2 and finish" within the window, and Back to Approve takes the
strip to step 3. Pressed, the gathering ends: the step says it finished, the strip shows step 4 done, nothing said in
error, both kept ones saved once. On the phone (Desktop view chosen: the phone's own page has no step 4) the owner
presses it twice, quickly: one finish is sent and each kept one saved once. A Save the share cuts short after the first
leaves it open, the step saying what was saved, what waits and why (in the danger colour, the step's size: it showed as
plain larger text), its button now "Save 1 and finish"; pressed again it finishes. A guest's photo told "Sent." and not
yet taken in as the owner presses (DECISIONS 2026-12-31): the step says, as a problem within the window at both
widths, that it is being taken in and that the guest link is closed, the gathering stays open; with no further press the
step reads again once it is in the review, and counts it among the undecided ones; the next press finishes.

Chromium (Playwright) loads this PC's TagPup page, every request answered by the app through Flask's test client: no
port, no thread. A library in a home of its own, Google faked (the I39 file's AGathering). Fictional names only. With
TAGPUP_SCREENSHOTS naming a folder, each width's step 4 is saved there before and after the finish, to be looked at.
"""
import os
import sys
import threading
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_gathering_saved_and_finished_at_its_step_4 import AGatheringAtItsStep4  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import LOCAL  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser, until  # noqa: E402

from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import gather_import, gatherings  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402

FINISHED = "Finished: nothing more is saved into it."
#: The boxes of an element, its parent and the gathering's head, as the page has them drawn in one task (null: not
#: laid out): every read of the view draws step 4 again, and an element one call found may be gone by the next.
BOXES = """found => [found, found.parentElement, document.querySelector('#gather-head')].map(one => {
    const box = one && one.getClientRects().length ? one.getBoundingClientRect() : null;
    return box && { x: box.x, y: box.y, width: box.width, height: box.height };
})"""
#: Keeps every sentence the status line says from here on: the next one replaces it (an index's end, "Ready" after
#: 6 s), and Playwright looks for a locator at gaps, so one no longer there may never be seen.
KEEP_WHAT_IS_SAID = """() => {
    const line = document.querySelector('#status-text');
    window.said = [];
    new MutationObserver(() => window.said.push(line.textContent)).observe(line, { childList: true, subtree: true });
}"""


class AGatheringAtStep4InABrowser(AGatheringAtItsStep4):
    """The step 4 gathering (two kept, one undecided) opened on this PC's TagPup page in Chromium."""

    def setUp(self):
        super().setUp()
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        self.asked = []   # (method, path) of every request the page made
        self.errors = []  # what the page threw

    def answer(self, route):
        """This PC's page: every request answered by the app, as from this PC."""
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        self.asked.append((route.request.method, where.path))
        if route.request.method == "POST":
            reply = self.client.post(asked, base_url=LOCAL, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def at_step_4(self, viewport, phone=False):
        """The gathering opened by its address and its strip's Finish pressed: the page, at step 4."""
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.route("**/*", self.answer)
        chosen = "desktop=1&" if phone else ""   # the phone's Desktop view (web/common/phone-early.js)
        page.goto("%s/harbour/?%sview=gathering&value=%d" % (LOCAL, chosen, self.gathering))
        page.locator("#gather-steps").wait_for(timeout=SETTLED_MS)
        self.assertEqual("/harbour/", urlsplit(page.url).path, "the desktop page, not sent to the phone's")
        page.locator("#btn-gather-step-finish").click()
        page.locator("#btn-gather-finish-now").wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(100)   # the frame the step is laid out in
        page.evaluate(KEEP_WHAT_IS_SAID)
        return page

    def wait_said(self, page, sentence):
        """Until the status line has said `sentence` since step 4 was opened, whether or not it still does."""
        page.wait_for_function("sentence => window.said.some(one => one.includes(sentence))", arg=sentence,
                               timeout=SETTLED_MS)

    def current(self, page):
        """The step the strip marks current."""
        return [page.locator("#btn-gather-step-%s" % step).get_attribute("aria-current")
                for step in ("name", "select", "approve", "finish")].index("true")

    def within(self, page, selector, viewport):
        """The element `selector`, laid out inside the gathering's head and the window: its box and its parent's."""
        page.locator(selector).wait_for(state="visible")
        box, parent, head = page.eval_on_selector(selector, BOXES)
        self.assertIsNotNone(box, selector + " is laid out")
        self.assertTrue(head["x"] <= box["x"] and box["x"] + box["width"] <= min(head["x"] + head["width"], viewport["width"]),
                        (selector, box, head))
        return box, parent

    def strip_laid_out(self, page, viewport, rows):
        """The four steps in reading order on `rows` lines inside the head, none broken inside itself (the line between
        steps above its button, the strip wider than the head, as the phone showed it before)."""
        steps = ("name", "select", "approve", "finish")
        boxes, items = zip(*(self.within(page, "#btn-gather-step-%s" % step, viewport) for step in steps))
        boxes = list(boxes)
        for step, box, item in zip(steps, boxes, items):
            self.assertLess(item["height"] - box["height"], 2, "step %s on one line: %s, its button %s" % (step, item, box))
        self.assertEqual(rows, len({round(box["y"]) for box in boxes}), "the steps on %d line(s): %s" % (rows, boxes))
        self.assertEqual(boxes, sorted(boxes, key=lambda box: (round(box["y"]), box["x"])), "in reading order")

    def step_says(self, page):
        return page.locator("#gather-finish").inner_text()

    def no_error_shown(self, page):
        self.assertEqual([], self.errors, "nothing thrown")
        self.assertEqual(0, page.locator("#gather-finish .gather-problem").count(), self.step_says(page))
        self.assertNotIn("error", page.locator("#status-dot").get_attribute("class"))

    def finishes_sent(self):
        return [path for method, path in self.asked if method == "POST" and path.endswith("/api/gather/finish")]

    def look(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)


class FinishingAGatheringInABrowser(AGatheringAtStep4InABrowser):

    def test_on_the_desktop_step_4_names_the_kept_ones_goes_back_and_finishes(self):
        page = self.at_step_4(DESKTOP)
        self.assertEqual(3, self.current(page), "4 Finish current")
        self.strip_laid_out(page, DESKTOP, rows=1)
        button = page.locator("#btn-gather-finish-now")
        self.assertEqual("Save 2 and finish", button.inner_text())
        self.within(page, "#btn-gather-finish-now", DESKTOP)
        self.assertIn("2 kept, not saved yet.", self.step_says(page))
        self.assertIn("1 undecided will be let go.", self.step_says(page))
        self.look(page, "desktop-step4-before")
        page.locator("#gather-finish button", has_text="Back to Approve").click()
        self.assertEqual(2, self.current(page), "Back to Approve shows step 3")
        self.assertFalse(page.locator("#gather-finish").is_visible())
        page.locator("#btn-gather-step-finish").click()
        button.click()
        self.wait_said(page, "Saved 2 to “Harbour Day”. " + FINISHED)
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], self.saved_files())
        self.assertFalse(self.shown()["open"])
        # Finish goes to the folder just added (owner, 2026-12-19): its library view, not the gathering
        page.wait_for_url(lambda url: parse_qs(urlsplit(url).query).get("view") == ["folder"])
        query = parse_qs(urlsplit(page.url).query)
        self.assertEqual(["folder"], query.get("view"), page.url)
        self.assertEqual([self.folder], query.get("value"), page.url)
        self.assertFalse(page.locator("#gather-finish").is_visible(), "the gathering's step is left")
        self.assertEqual(0, page.locator("#btn-gather-finish-now").count(), "a finished gathering offers no press")
        self.no_error_shown(page)
        self.assertEqual(1, len(self.finishes_sent()))
        self.look(page, "desktop-step4-after")

    def test_on_the_phone_two_quick_presses_send_one_finish_and_save_each_once(self):
        page = self.at_step_4(PHONE, phone=True)
        self.assertEqual(3, self.current(page), "4 Finish current")
        self.strip_laid_out(page, PHONE, rows=2)   # too narrow for four
        self.assertEqual("Save 2 and finish", page.locator("#btn-gather-finish-now").inner_text())
        self.within(page, "#btn-gather-finish-now", PHONE)
        self.within(page, "#gather-finish button >> text=Back to Approve", PHONE)
        self.look(page, "phone-step4-before")
        page.locator("#btn-gather-finish-now").dblclick()
        self.wait_said(page, FINISHED)
        page.wait_for_timeout(300)   # a second finish, had one been sent, answered
        self.assertEqual(1, len(self.finishes_sent()), "two presses, one finish")
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], self.saved_files(), "each kept one saved once")
        self.assertEqual({"imported": 2, "pending": 1}, self.counts())
        self.no_error_shown(page)
        self.look(page, "phone-step4-after")

    def test_a_save_cut_short_leaves_it_open_says_what_waits_and_the_next_press_finishes(self):
        page = self.at_step_4(PHONE, phone=True)
        real_place = gather_import._place

        def stops(library, gather_path, folder, candidate, *rest):
            if candidate.id == self.second:
                raise gather_import._Stopped("Its share stopped answering: the import stopped here.")
            return real_place(library, gather_path, folder, candidate, *rest)
        with mock.patch.object(gather_import, "_place", stops):
            page.locator("#btn-gather-finish-now").click()
            page.locator("#btn-gather-finish-now", has_text="Save 1 and finish").wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(100)
        said = self.step_says(page)
        self.assertIn("1 saved", said)
        self.assertIn("1 kept, not saved yet.", said)
        problem = page.locator("#gather-finish .gather-problem")
        self.assertIn("Its share stopped answering", problem.inner_text())
        colour, danger, size, own = page.evaluate(   # one drawing: a read of the view draws the step again
            "() => { const e = document.querySelector('#gather-finish .gather-problem');"
            " const p = document.createElement('span'); p.style.color = 'var(--danger)'; document.body.append(p);"
            " const danger = getComputedStyle(p).color; p.remove();"
            " const text = document.querySelector('#gather-finish .gather-card-text');"
            " return [getComputedStyle(e).color, danger, getComputedStyle(e).fontSize, getComputedStyle(text).fontSize]; }")
        self.assertEqual((danger, own), (colour, size), "why it stopped said as a problem, in the step's own size")
        self.assertNotIn(FINISHED, said)
        self.assertEqual(3, self.current(page), "still at step 4")
        self.assertEqual(["gathering"], parse_qs(urlsplit(page.url).query).get("view"), "a Save cut short stays on the gathering")
        self.within(page, "#btn-gather-finish-now", PHONE)
        self.assertTrue(self.shown()["open"])
        self.look(page, "phone-step4-cut-short")
        page.locator("#btn-gather-finish-now").click()
        self.wait_said(page, FINISHED)
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], self.saved_files())
        self.assertEqual(0, page.locator("#gather-finish .gather-problem").count(), "why it stopped is gone once it finished")
        self.assertEqual(2, len(self.finishes_sent()))

    def refused_while_taken_in(self, viewport, phone=False):
        """A guest's photo waiting as Save 2 and finish is pressed, its take-in held back until `self.taken.set()`, so the
        step is first drawn before it: the page, its step saying it is being taken in."""
        self.taken = threading.Event()
        real = drop.take_in_whole

        def held(*args):
            self.taken.wait(30)
            return real(*args)
        patched = mock.patch.object(drop, "take_in_whole", held)
        patched.start()
        self.addCleanup(patched.stop)
        self.addCleanup(fetch_job.FETCHER.wait, 30)
        self.addCleanup(self.taken.set)   # cleanups run last first: let go, waited for, unpatched
        self.a_guests_photo_waiting()
        page = self.at_step_4(viewport, phone)
        page.locator("#btn-gather-finish-now").click()
        problem = page.locator("#gather-finish .gather-problem", has_text="being taken in")
        problem.wait_for(timeout=SETTLED_MS)
        self.assertEqual(gatherings.TAKING_IN[1] + " Its guest link is closed.", problem.inner_text())
        self.within(page, "#gather-finish .gather-problem", viewport)
        self.assertNotIn(FINISHED, self.step_says(page))
        self.assertIn("1 undecided will be let go.", self.step_says(page), "read before the take-in")
        self.assertTrue(self.shown()["open"], "nothing ended by the first press")
        self.assertEqual([], self.errors, "nothing thrown")
        return page

    def test_a_guests_photo_being_taken_in_is_said_and_the_next_press_finishes(self):
        page = self.refused_while_taken_in(DESKTOP)
        # the index the Save queued ends and reads the view again too: let go once that read is answered (its grid's
        # cards, the last it asks after the index's end is heard), so only the step's own read tells
        self.wait_said(page, "Folder indexed.")
        until(page, self.view_read_since_indexed, "the view read again once its index ended")
        self.taken.set()
        page.locator("#gather-finish", has_text="2 undecided will be let go.").wait_for(timeout=SETTLED_MS)
        self.assertEqual({"imported": 2, "pending": 2}, self.counts(), "the guest's photo in the review")
        self.assertEqual(1, len(self.finishes_sent()), "no press made the step read again")
        self.look(page, "desktop-step4-taking-in")
        page.locator("#btn-gather-finish-now").click()
        self.wait_said(page, FINISHED)
        self.assertFalse(self.shown()["open"])
        self.assertEqual(2, len(self.finishes_sent()))
        self.assertEqual([], self.errors, "nothing thrown")

    def view_read_since_indexed(self):
        heard = [at for at, (_method, path) in enumerate(self.asked) if path.endswith("/api/folder/index-status")]
        return bool(heard) and ("GET", "/harbour/api/library/cards") in self.asked[heard[-1]:]

    def test_on_the_phone_a_guests_photo_being_taken_in_is_said_within_the_window(self):
        page = self.refused_while_taken_in(PHONE, phone=True)
        self.look(page, "phone-step4-taking-in")


if __name__ == "__main__":
    unittest.main()
