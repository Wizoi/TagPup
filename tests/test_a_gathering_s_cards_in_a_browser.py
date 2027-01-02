"""A gathering's cards in TagPup's grid, in a real browser (Views, V73; docs/plans/gather-redesign.md, Y8; DECISIONS
2026-12-19, "A CANDIDATE'S CARD SHOWS ITS SOURCE AND AN INFO BUTTON"): what jsdom cannot see, because it lays nothing out
and applies no stylesheet. The owner approves a gathering in its grid on the desktop (1440 x 900) and on a phone that
chose the desktop page (390 x 844): no two marks of one card lie one over the other at a real card's size (the select
box, a stacked candidate's Near match, the source's logo and its (i), the decision, a video's play mark, the pencil, the
folder's own photo's In folder, heart and "changed on disk"), each within its picture, at each card size the owner picks
(S, M, L); a video's play mark and a stacked pair's Near match show; the (i) of the card by the window's right edge opens
its details whole on screen, presses on two cards' (i) in quick succession leave the last one's open, and Escape or a
press outside puts them away.

The gathering is made through the routes, its candidates taken in and settled as a fetch takes them in
(gather_import.take_in, gather_fetch.arrive: a near pair stacked by the duplicate check), from the guest link, Google
Photos and OneDrive; one kept and one skipped through the decide route. The folder holds a clip of its own, indexed and
changed on disk since, the card with the most marks in one corner pair. Chromium (Playwright) loads this PC's page,
every request answered by the app through Flask's test client: no port, no thread. A home of its own; fictional names.
With TAGPUP_SCREENSHOTS naming a folder, each width's grid, and the grid with the details open, are saved there.
"""
import collections
import io
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import photo_rows  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_gathered_duplicates_are_stacked_and_credited import a_scene  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.files import field_values  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, gather_fetch, gather_import, gatherings  # noqa: E402
from tagpup.services.clip_makings import Made  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import app as web  # noqa: E402

LOCAL = "http://localhost:8090"
SIGNED = {"X-TagPup": "1"}
ZONE = "Europe/London"
AT = "2026-12-19T09:00:00Z"
FOLDER_CLIP = "VID_0100.mp4"
HeldClip = Made

#: Resolves once the browser has drawn again: what follows a change or a scroll is laid out by then.
DRAWN_AGAIN = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))"

#: Each card's marks and its picture, as the browser lays them out.
CARDS_LAID_OUT = """() => {
    const box = (el) => { const r = el.getBoundingClientRect(); return { x: r.left, y: r.top, width: r.width, height: r.height }; };
    const shown = (el) => getComputedStyle(el).display !== 'none' && el.getBoundingClientRect().width > 0;
    return [...document.querySelectorAll('.thumbnail-card')].map((card) => ({
        name: card.dataset.name,
        picture: box(card.querySelector('.thumbnail-img-wrapper')),
        marks: [...card.querySelectorAll('.card-corner > *')].filter(shown)
            .map((mark) => Object.assign({ kind: mark.className.split(' ')[0] }, box(mark))),
    }));
}"""


def jpeg_of(img, quality=90):
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality)
    return out.getvalue()


def overlap(one, other):
    """The area two boxes ({x, y, width, height}, as Playwright gives them) share."""
    across = min(one["x"] + one["width"], other["x"] + other["width"]) - max(one["x"], other["x"])
    down = min(one["y"] + one["height"], other["y"] + other["height"]) - max(one["y"], other["y"])
    return max(0, across) * max(0, down)


def inside(box, room, slack=0.5):
    return (box["x"] >= room["x"] - slack and box["y"] >= room["y"] - slack
            and box["x"] + box["width"] <= room["x"] + room["width"] + slack
            and box["y"] + box["height"] <= room["y"] + room["height"] + slack)


def window_of(viewport):
    return {"x": 0, "y": 0, "width": viewport["width"], "height": viewport["height"]}


class AGatheringsCardsInABrowser(unittest.TestCase):
    def setUp(self):
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        self.vl = ViewLibrary(self, "harbour")
        self.home = self.vl.home
        self.folder = os.path.join(self.vl.pictures, "Harbour Day")
        os.makedirs(self.folder)
        photo_rows.hold(self.vl.conn, self.folder)
        self.vl.conn.commit()
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden", "a long meadow walk")
        made = web.create_app(startup=self.vl.library, runtime=Runtime())
        made.testing = True
        self.client = made.test_client()
        self.gathering = self.post("create", folder=self.folder, window_start="2026-11-22T00:00:00Z",
                                   window_end="2026-11-23T00:00:00Z", zone=ZONE, sources=[])["gathering"]["id"]
        self.gather_path = gather.file_in(self.home.data)
        self.seed()

    # ---- the gathering, as its sources send it in -----------------------------------------------------------------

    def post(self, name, **body):
        reply = self.client.post("/harbour/api/gather/" + name, base_url=LOCAL, headers=SIGNED, json=body)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def sender(self, name, source):
        return gather.write(self.gather_path, lambda conn: gather.add_contributor(conn, self.gathering, name, source, AT))

    def arrive(self, sender, source, name, data, kind, hour, reader):
        """A file a source sent, taken in and settled as a fetch takes it in (gather_fetch._Run._take). Its id."""
        taken = "2026-11-22T%02d:00:00Z" % hour
        taken_in = gather_import.take_in(self.gather_path, self.gathering, sender, source, io.BytesIO(data), name,
                                         kind=kind, remote_id=None if source == "drop" else "remote-" + name,
                                         taken_at=taken)
        self.assertTrue(taken_in.details.get("new"), taken_in.refused)
        gather_fetch.arrive(self.vl.library, self.gather_path, taken_in.details["candidate"], taken_in.details["sha256"],
                            kind, taken, ZONE, False, reader)
        return taken_in.details["candidate"]

    def seed(self):
        """Twelve candidates from the three sources: from the guest link a photo, from Google Photos a clip and a near
        pair (one at full size, one compressed by a messenger: stacked), from OneDrive eight photos, of which one kept
        and one skipped."""
        guest, google, onedrive = (self.sender("Wren Ashby", "drop"), self.sender("Theo Brannock", "google_picker"),
                                   self.sender("Marisol Venn", "onedrive"))
        with field_values.opened() as reader:
            self.arrive(guest, "drop", "IMG_0001.jpg", jpeg_of(a_scene(1, (800, 600))), "photo", 9, reader)
            self.video = self.arrive(google, "google_picker", "VID_0002.mov", corpus.clip_of(next(iter(corpus.SHAPES))),
                                     "video", 10, reader)
            pair = a_scene(2, (800, 600))
            self.arrive(google, "google_picker", "IMG_0003.jpg", jpeg_of(pair), "photo", 11, reader)
            self.arrive(google, "google_picker", "IMG_0003-small.jpg", jpeg_of(pair.resize((400, 300)), 50), "photo", 11,
                        reader)
            drive = [self.arrive(onedrive, "onedrive", "IMG_%04d.jpg" % (10 + n), jpeg_of(a_scene(3 + n, (800, 600))),
                                 "photo", 12 + n, reader) for n in range(8)]
        self.post("decide", id=self.gathering, candidates=[drive[0]], status="approved")
        self.post("decide", id=self.gathering, candidates=[drive[1]], status="rejected")
        held = gather.read(self.gather_path, lambda conn: conn.execute(
            "SELECT source, kind, stack IS NOT NULL, status FROM candidates WHERE gathering_id = ?",
            (self.gathering,)).fetchall())
        self.assertEqual(({"drop": 1, "google_picker": 3, "onedrive": 8}, 1, 2),
                         (dict(collections.Counter(row[0] for row in held)), sum(row[1] == "video" for row in held),
                          sum(row[2] for row in held)), "the gathering the scenario needs")
        self.assertEqual({"approved": 1, "rejected": 1, "pending": 10}, dict(collections.Counter(row[3] for row in held)))
        # The folder's own clip, indexed, then written over on disk (a phone's export copied in again): drawn among the
        # candidates with its play mark and In folder at its lower left, its heart and "changed on disk" at its lower right.
        clip = os.path.join(self.folder, FOLDER_CLIP)
        with open(clip, "wb") as handle:
            handle.write(corpus.clip_of(next(iter(corpus.SHAPES))))
        photo_rows.add_read(self.vl.conn, clip, {})
        self.vl.conn.commit()
        with open(clip, "ab") as handle:
            handle.write(bytes(64))
        # A clip's poster is held_clips' to make (ffmpeg): one already made, as the second look at a clip finds it.
        poster = os.path.join(self.home.root, "poster.jpg")
        with open(poster, "wb") as handle:
            handle.write(jpeg_of(a_scene(20, (640, 360))))
        self.enterContext(mock.patch.object(gatherings.held_clips, "ask", lambda folder, name, extension, find_ffmpeg:
                                            HeldClip(poster, poster, "video/mp4", True, False, None)))

    # ---- the page ------------------------------------------------------------------------------------------------

    def answer(self, route):
        """This PC's page: every request answered by the app, as from this PC."""
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        if route.request.method == "POST":
            reply = self.client.post(asked, base_url=LOCAL, headers=route.request.headers,
                                     data=route.request.post_data_buffer)
        else:
            reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def grid(self, viewport, phone=False):
        """The gathering's grid at `viewport`, its cards drawn; on a phone, the desktop page it chose (?desktop=1, the
        phone page's Desktop view)."""
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)
        page.goto(LOCAL + "/harbour/?view=gathering&value=%d" % self.gathering + ("&desktop=1" if phone else ""))
        page.locator(".thumbnail-card .gather-info").first.wait_for(timeout=SETTLED_MS)
        page.wait_for_function("() => [...document.querySelectorAll('.thumbnail-card img')].every((img) => img.complete)",
                               timeout=SETTLED_MS)
        page.wait_for_timeout(200)   # the frame the grid is laid out again in
        return page

    def shot(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"))

    def no_mark_over_another(self, page, viewport):
        cards = page.evaluate(CARDS_LAID_OUT)
        self.assertGreaterEqual(len(cards), 2 if viewport is PHONE else 12, "the cards drawn")
        for card in cards:
            kinds = [mark["kind"] for mark in card["marks"]]
            if "gather-source" in kinds:   # a candidate's (the folder's own photo has no source)
                source = card["marks"][kinds.index("gather-source")]
                self.assertLessEqual(source["height"], 30, ("the source's logo and its (i), a mark's size, not the picture's",
                                                      viewport, card["name"], source))
            for n, mark in enumerate(card["marks"]):
                self.assertTrue(inside(mark, card["picture"]), (viewport, card["name"], mark, card["picture"]))
                for other in card["marks"][n + 1:]:
                    self.assertEqual(0, overlap(mark, other), (viewport, card["name"], mark, other))
        return cards

    def press(self, page, target, phone):
        (target.tap if phone else target.click)()

    def details_whole_on_screen(self, page, viewport):
        box = page.locator("#candidate-info").bounding_box()
        self.assertTrue(inside(box, window_of(viewport)), (viewport, box))
        return box

    def rightmost_infos(self, page):
        """The (i) buttons of the cards drawn, the one nearest the right edge first, then the higher."""
        infos = page.locator(".thumbnail-card .gather-info")
        boxes = [(infos.nth(n).bounding_box(), n) for n in range(infos.count())]
        return [infos.nth(n) for box, n in sorted(boxes, key=lambda pair: (-pair[0]["x"], pair[0]["y"]))]

    def seen(self, page, mark, viewport):
        """`mark` scrolled to, as the owner scrolls the grid to its card: shown, whole in the window."""
        mark.scroll_into_view_if_needed()
        page.wait_for_timeout(100)   # the grid drawn again where it scrolled to
        self.assertTrue(mark.is_visible())
        box = mark.bounding_box()
        self.assertTrue(inside(box, window_of(viewport)), (viewport, box))

    def the_owner_reads_the_cards(self, viewport, phone, label):
        page = self.grid(viewport, phone)
        self.no_mark_over_another(page, viewport)
        self.seen(page, page.locator('.thumbnail-card[data-name="VID_0002.mov"] .thumbnail-play-mark'), viewport)   # the clip's
        for name in ("IMG_0003.jpg", "IMG_0003-small.jpg"):   # the stacked pair, each marked
            self.seen(page, page.locator('.thumbnail-card[data-name="%s"] .gather-near-mark' % name), viewport)
            self.no_mark_over_another(page, viewport)
        page.evaluate("document.getElementById('folder-view-main').scrollTop = 0")
        page.wait_for_timeout(100)
        self.shot(page, label + "-grid")
        first, second = self.rightmost_infos(page)[:2]
        self.press(page, second, phone)
        self.press(page, first, phone)   # in quick succession: the last one's details alone
        page.locator("#candidate-info").wait_for(timeout=SETTLED_MS)
        self.assertEqual(1, page.locator(".candidate-info").count())
        self.assertEqual(first.get_attribute("data-candidate"), page.locator("#candidate-info").get_attribute("data-candidate"))
        self.details_whole_on_screen(page, viewport)
        self.no_mark_over_another(page, viewport)
        self.shot(page, label + "-details")
        page.keyboard.press("Escape")
        self.assertEqual(0, page.locator(".candidate-info").count(), "Escape puts them away")
        self.assertIn("view=gathering", page.url, "and leaves no view")
        self.press(page, first, phone)
        self.details_whole_on_screen(page, viewport)
        outside = page.locator("#folder-view-top")   # the grid's header, beside the cards
        (outside.tap if phone else outside.click)(position={"x": 4, "y": 4})
        self.assertEqual(0, page.locator(".candidate-info").count(), "a press outside puts them away")

    def at_each_size(self, viewport, phone, label):
        """The grid at each card size the owner picks: no mark over another on any card, the folder's clip among them
        with its four marks."""
        page = self.grid(viewport, phone)
        for size in ("small", "medium", "large"):
            self.press(page, page.locator("#btn-size-" + size), phone)
            scroller = "document.getElementById('folder-view-main')"
            page.evaluate(scroller + ".scrollTop = " + scroller + ".scrollHeight")   # the undated clip: the view's last
            page.locator('.thumbnail-card[data-name="%s"] .thumbnail-stale' % FOLDER_CLIP).wait_for(timeout=SETTLED_MS)
            page.wait_for_function(DRAWN_AGAIN, timeout=SETTLED_MS)   # the grid laid out again at this size
            if size == "small":
                self.shot(page, label + "-small")
            with self.subTest(size=size):
                cards = self.no_mark_over_another(page, viewport)
                clip = next(card for card in cards if card["name"] == FOLDER_CLIP)
                self.assertEqual({"thumbnail-checkbox-container", "thumbnail-play-mark", "in-folder-mark", "thumbnail-heart",
                                  "thumbnail-stale"},
                                 {mark["kind"] for mark in clip["marks"]}, (size, clip))

    def test_on_the_desktop_at_each_card_size_no_mark_meets_another(self):
        self.at_each_size(DESKTOP, False, "desktop")

    def test_on_a_phone_at_each_card_size_no_mark_meets_another(self):
        self.at_each_size(PHONE, True, "phone")

    def test_on_the_desktop_each_cards_marks_lie_apart_and_the_details_open_whole_by_the_right_edge(self):
        self.the_owner_reads_the_cards(DESKTOP, False, "desktop")

    def test_on_a_phone_each_cards_marks_lie_apart_and_the_details_open_whole_on_screen(self):
        self.the_owner_reads_the_cards(PHONE, True, "phone")


if __name__ == "__main__":
    unittest.main()
