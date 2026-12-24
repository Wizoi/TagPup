"""An HEVC clip this browser does not decode plays from its playable copy, in a real browser (scenario C13, the page's
side; docs/plans/hevc-playable-copy.md, H3; the panel's dead end of #5489).

What the owner lives through: a Pixel's HEVC clip opens in the photo panel of a Chrome that decodes HEVC only on the
graphics card and has no hardware decode for it: its sound plays and no picture shows, with no error. The panel asks what
the clip needs (/api/clip/convert-plan says `copy`), says what this browser cannot decode and offers Make a playable copy,
never Convert, nor Make smaller while it shows no picture (DECISIONS 2026-12-23). The click asks the server for the copy and asks
again while it is made; once it is ready the player plays the H.264 copy, its picture shown (videoWidth above 0). At both
widths: 1440x900, and 390x844, where the page is the Desktop view squeezed (the phone's own page has no photo panel, and a
phone decodes HEVC itself).

Beside the offer, "Why won't this play?" (docs/plans/video-help.md): its click opens the Help at this PC's door, on the
entry that says how to turn the graphics card's decoding on, in a tab of its own; it goes once the copy plays. The phone's
own page, in the same Chrome at 390x844, links the same entry beside its sentence for the HEVC clip and asks the clip's
plan once. A clip that fails for another reason (an MPEG-4 Part 2 picture, which needs converting) links it on neither.

The INSTALLED Google Chrome (Playwright's channel "chrome"; Playwright's own Chromium plays neither HEVC nor H.264) with
a user-data-dir of its own and --disable-accelerated-video-decode, as the owner's Chrome was measured: never the owner's
own browser or profile. Skipped where Chrome or ffmpeg is absent. Every request is answered by the app through Flask's
test client (no port, no thread of ours: the making is the app's own); real clips made by the machine's ffmpeg, recorded
as the indexer records a read, in a home of the test's own. With TAGPUP_SCREENSHOTS naming a folder, each step of each
width is saved there. Fictional names only.
"""
import os
import sys
import tempfile
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS  # noqa: E402
from test_an_hevc_clip_played_from_its_copy import PIXEL, TOOLS  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.files import thumbs  # noqa: E402
from tagpup.services import clip_makings  # noqa: E402

LOCAL = "http://localhost:8090"
#: Chrome as the owner's was measured: HEVC is decoded only on the graphics card, and here not at all.
NO_HARDWARE_DECODE = ["--disable-accelerated-video-decode"]
#: How long the copy may take to be made and to start playing, in ms (a 2 s clip; ffmpeg on a busy machine).
MADE_MS = 120000
#: How long the clip may take to load and its plan to be read (ffprobe, bounded), in ms.
OFFERED_MS = 30000
HEVC = "This video is HEVC"
WHY = "Why won't this play?"
#: A clip whose picture no browser plays (MPEG-4 Part 2): sound and no picture in Chrome, no error; its plan is REENCODE.
MPEG4 = ["-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x48:rate=10:duration=1", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=1", "-c:v", "mpeg4", "-c:a", "pcm_mulaw"]
OFFER = "Make a playable copy to watch it here: the original stays as it is."
PLAYING = """() => {
    const video = document.getElementById('main-video');
    return video.getAttribute('src').includes('copy=playable') && video.readyState >= 2 && video.videoWidth > 0;
}"""


class InstalledChrome:
    """The machine's Playwright, started once for the file's tests. It stops itself when the module ends, as
    Browser does: a test file never stops it."""
    playwright = None

    @classmethod
    def start(cls):
        if cls.playwright is None:
            from playwright.sync_api import sync_playwright
            cls.playwright = sync_playwright().start()
            unittest.addModuleCleanup(cls.stop)
        return cls.playwright

    @classmethod
    def stop(cls):
        if cls.playwright is not None:
            cls.playwright.stop()
            cls.playwright = None


@unittest.skipIf(TOOLS.problem, "ffmpeg is not installed on this machine")
class AnHevcClipPlaysFromItsCopyInABrowser(unittest.TestCase):

    def setUp(self):
        clip_makings.reopen()   # a test that drained in this process leaves the makings halted
        self.addCleanup(clip_makings.reopen)
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        folder = os.path.join(self.vl.pictures, "Ferry")
        os.makedirs(folder)
        # One clip for each width, so each is offered a copy and makes it.
        self.clips = {}
        for width, stamp, document in (("desktop", "101500123", "5d1f0c3a-7e2b-4c11-9a6e-2f0d8b4c7a91"),
                                       ("phone", "101900456", "8e2a4b6c-1d3f-4a5b-9c7d-3e1f0a2b4c6d")):
            path = corpus.clip(os.path.join(folder, "PXL_20261220_%s.mp4" % stamp), PIXEL, TOOLS.ffmpeg)
            self.clips[width] = self.vl.photo("Ferry", os.path.basename(path), fields={"XMP:DocumentID": "xmp.did:" + document})
        path = corpus.clip(os.path.join(folder, "Regatta 2009.mov"), MPEG4, TOOLS.ffmpeg)
        self.clips["mpeg4"] = self.vl.photo("Ferry", os.path.basename(path))
        self.asked = []
        self.errors = []
        try:
            self.playwright = InstalledChrome.start()
        except Exception as error:  # noqa: BLE001 -- no Playwright here: say so, never a pass
            self.skipTest("no Playwright here: %s" % error)

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        self.asked.append((route.request.method, where.path))
        if route.request.method == "POST":
            reply = self.client.post(asked, base_url=LOCAL, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            # A page's file at the door's root (the Help's /common/theme.css) is redirected to the startup library's
            # (tagpup.web.libraries): Chrome follows the server's redirect, but not one a route fulfils, so it is followed here.
            reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers,
                                    follow_redirects=route.request.resource_type != "document")
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def chrome(self, viewport, phone):
        """The installed Chrome, a profile of the test's own, no hardware video decode."""
        profile = self.enterContext(tempfile.TemporaryDirectory(prefix="tagpup-chrome-", ignore_cleanup_errors=True))
        try:
            context = self.playwright.chromium.launch_persistent_context(
                profile, channel="chrome", headless=True, args=NO_HARDWARE_DECODE, viewport=viewport,
                is_mobile=phone, has_touch=phone)
        except Exception as error:  # noqa: BLE001 -- no Google Chrome installed: say so, never a pass
            self.skipTest("no installed Google Chrome here (Playwright's channel 'chrome'): %s" % error)
        self.addCleanup(context.close)
        return context

    def look(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"))

    def opened(self, viewport, phone, path):
        """A tab of the installed Chrome at `path` of this PC's door, every tab of its window answered by the app."""
        context = self.chrome(viewport, phone)
        context.route("**/*", self.answer)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.goto(LOCAL + path)
        return context, page

    def phone_clip(self, clip):
        """The phone's own page at 390x844, on the Photo screen of `clip`."""
        _, page = self.opened(PHONE, True, "/library/mobile.html?view=all")
        card = page.locator('#grid-cards .phone-card[data-id="%d"]' % clip)
        card.wait_for(timeout=SETTLED_MS)
        card.dispatch_event("click")
        page.locator("#photo-clip").wait_for(state="visible", timeout=SETTLED_MS)
        return page

    def test_the_panel_offers_a_copy_makes_it_on_the_click_and_plays_its_picture(self):
        for name, viewport, phone in (("desktop", DESKTOP, False), ("phone", PHONE, True)):
            clip = self.clips[name]
            del self.asked[:]
            context = self.chrome(viewport, phone)
            context.route("**/*", self.answer)   # the Help's tab too
            page = context.new_page()
            page.on("pageerror", lambda error: self.errors.append(str(error)))
            page.goto("%s/library/?%sview=all" % (LOCAL, "desktop=1&" if phone else ""))
            card = page.locator('#thumbnails-grid [data-id="%d"]' % clip)
            card.wait_for(timeout=SETTLED_MS)
            card.locator(".btn-thumbnail-detail").dispatch_event("click")

            offer = page.locator("#btn-clip-copy")
            offer.wait_for(state="visible", timeout=OFFERED_MS)
            video = page.locator("#main-video")
            self.assertEqual(0, video.evaluate("v => v.videoWidth"), "%s: this Chrome shows no picture of the HEVC clip" % name)
            said = page.locator("#status-text").inner_text()
            self.assertIn(HEVC, said, name)
            self.assertIn(OFFER, said, name)
            self.assertFalse(page.locator("#btn-clip-convert").is_visible() or page.locator("#btn-clip-shrink").is_visible(),
                             "%s: the original is never offered to be replaced" % name)
            self.assertNotIn(("POST", "/library/api/clip/playable-copy"), self.asked, "%s: nothing made before the click" % name)
            why = page.locator("#clip-help")
            self.assertTrue(why.is_visible(), "%s: the Help is linked beside the offer" % name)
            self.assertEqual(WHY, why.inner_text().strip(), name)
            offer.scroll_into_view_if_needed()
            self.look(page, "hevc-offer-" + name)

            with context.expect_page() as opened:
                # At 390 px the squeezed Desktop view's sidebar lies over the row (as for the offer's dispatched clicks).
                why.click() if not phone else why.dispatch_event("click")
            help_tab = opened.value
            help_tab.wait_for_load_state()
            self.assertEqual(LOCAL + "/help#video-will-not-play", help_tab.url, "%s: the Help at this PC's door" % name)
            entry = help_tab.locator("#video-will-not-play")
            self.assertTrue(entry.is_visible(), name)
            self.assertIn("Use graphics acceleration when available", help_tab.locator("main").inner_text(), name)
            self.assertIn("IBM Plex Sans", help_tab.evaluate("() => getComputedStyle(document.body).fontFamily"),
                          "%s: the Help wears the theme at this PC's door" % name)
            self.assertEqual([], [sheet for sheet in help_tab.evaluate("() => [...document.styleSheets].map(s => s.cssRules.length)") if not sheet],
                             "%s: every style the Help names is there" % name)
            self.look(help_tab, "hevc-help-" + name)
            help_tab.close()

            offer.dispatch_event("click")
            offer.dispatch_event("click")   # a second click while it is asked sends nothing more
            page.locator("#clip-convert-note").wait_for(state="visible", timeout=SETTLED_MS)
            self.assertIn("Making a playable copy", page.locator("#clip-convert-note").inner_text(), name)
            self.look(page, "hevc-making-" + name)

            page.wait_for_function(PLAYING, timeout=MADE_MS)
            self.assertGreater(video.evaluate("v => v.videoWidth"), 0, "%s: the copy's picture is shown" % name)
            self.assertFalse(offer.is_visible() or page.locator("#btn-clip-shrink").is_visible(),
                             "%s: the copy playing offers nothing more" % name)
            self.assertFalse(page.locator("#clip-help").is_visible(), "%s: the copy plays: no Help linked" % name)
            asks = self.asked.count(("POST", "/library/api/clip/playable-copy"))
            self.assertGreaterEqual(asks, 1, name)
            video.scroll_into_view_if_needed()
            self.look(page, "hevc-copy-playing-" + name)
        self.assertEqual([], self.errors)

    def test_a_copy_gone_from_the_cache_while_the_panel_keeps_it_offers_the_copy_again_with_its_button(self):
        for name, viewport, phone in (("desktop", DESKTOP, False), ("phone", PHONE, True)):
            clip = self.clips[name]
            page = self.chrome(viewport, phone).new_page()
            page.on("pageerror", lambda error: self.errors.append(str(error)))
            page.route("**/*", self.answer)
            page.goto("%s/library/?%sview=all" % (LOCAL, "desktop=1&" if phone else ""))
            card = page.locator('#thumbnails-grid [data-id="%d"]' % clip)
            card.wait_for(timeout=SETTLED_MS)
            card.locator(".btn-thumbnail-detail").dispatch_event("click")
            offer = page.locator("#btn-clip-copy")
            offer.wait_for(state="visible", timeout=OFFERED_MS)
            offer.dispatch_event("click")
            page.wait_for_function(PLAYING, timeout=MADE_MS)

            # The library's cache loses the copy (the folder is cleaned) while the panel still holds it.
            document = "xmp.did:" + ("5d1f0c3a-7e2b-4c11-9a6e-2f0d8b4c7a91" if name == "desktop" else "8e2a4b6c-1d3f-4a5b-9c7d-3e1f0a2b4c6d")
            os.remove(thumbs.copy_path(self.vl.library.playable, clip, document))
            page.evaluate("() => { const v = document.getElementById('main-video'); v.src = v.getAttribute('src') + '&again=1'; }")

            offer.wait_for(state="visible", timeout=OFFERED_MS)
            self.assertNotIn("copy=playable", page.locator("#main-video").get_attribute("src"), name)
            said = page.locator("#status-text").inner_text()
            self.assertIn(OFFER, said, name)
            self.assertTrue(offer.is_visible(), "%s: an offer is never left without its button" % name)
            offer.scroll_into_view_if_needed()
            self.look(page, "hevc-copy-gone-" + name)
        self.assertEqual([], self.errors)

    def test_the_phone_page_links_the_help_beside_an_hevc_clip_that_shows_no_picture_and_asks_its_plan_once(self):
        page = self.phone_clip(self.clips["phone"])
        why = page.locator("#photo-problem a")
        why.wait_for(state="visible", timeout=OFFERED_MS)
        self.assertEqual(0, page.locator("#photo-clip").evaluate("v => v.videoWidth"), "this Chrome shows no picture of the HEVC clip")
        self.assertEqual(WHY, why.inner_text().strip())
        self.assertEqual("/help#video-will-not-play", why.get_attribute("href"))
        self.assertIn("This clip will not play here.", page.locator("#photo-problem").inner_text())
        page.wait_for_timeout(500)
        self.assertEqual(1, self.asked.count(("GET", "/library/api/clip/convert-plan")), "its plan asked once: one ffprobe")
        self.look(page, "hevc-phone-help")
        self.assertEqual([], self.errors)

    def test_a_clip_that_needs_converting_links_no_help_on_either_page(self):
        clip = self.clips["mpeg4"]
        _, page = self.opened(DESKTOP, False, "/library/?view=all")
        card = page.locator('#thumbnails-grid [data-id="%d"]' % clip)
        card.wait_for(timeout=SETTLED_MS)
        card.locator(".btn-thumbnail-detail").dispatch_event("click")
        page.locator("#btn-clip-convert").wait_for(state="visible", timeout=OFFERED_MS)
        self.assertIn("mpeg4", page.locator("#status-text").inner_text())
        self.assertFalse(page.locator("#clip-help").is_visible(), "a clip that needs converting is not sent to the graphics card's help")
        self.look(page, "mpeg4-no-help-desktop")

        del self.asked[:]
        page = self.phone_clip(clip)
        page.wait_for_function("() => document.getElementById('photo-clip').readyState >= 2", timeout=OFFERED_MS)
        page.wait_for_timeout(1000)
        self.assertEqual(1, self.asked.count(("GET", "/library/api/clip/convert-plan")), "no picture: its plan asked")
        self.assertEqual(0, page.locator("#photo-problem a").count(), "and it is no HEVC: no Help linked")
        self.look(page, "mpeg4-no-help-phone")
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
