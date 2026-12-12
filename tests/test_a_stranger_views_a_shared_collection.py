"""A stranger views a shared collection (Integration, I35; docs/plans/public-share-links.md, cut 2, "The viewer"): the
admin makes a link at this PC and a stranger on a phone opens its page at the public door: the band, the title, who
shared it when the link says so, the count and the grid; the page's data holds no key the link's options did not allow;
its Open Graph card is the pup, never a photo or the title; it loads nothing outside /s/ and the door's /common/ theme;
an ended link's page says it ended. Each in a home of its own through Flask's test client; fictional names only.
"""
import io
import os
import re
import sys
import unittest

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_opens_a_public_link import PublicLinks  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.files import images  # noqa: E402
from tagpup.services import share_links  # noqa: E402

PHONE = {"X-Forwarded-For": "203.0.113.40",
         "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"}
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def page_text(name):
    with open(os.path.join(WEB, "share", name), encoding="utf-8") as handle:
        return handle.read()


class AStrangerViewsASharedCollection(PublicLinks):
    def set_option(self, share_id, column, value):
        share_links.collections_store.write(
            share_links.collections_store.file_in(self.home.data),
            lambda conn: conn.execute("UPDATE shares SET %s = ? WHERE id = ?" % column, (value, share_id)))

    def test_a_stranger_on_a_phone_sees_the_band_the_title_and_the_grid(self):
        token, made = self.link(title="Beach days")
        page = self.open(made["path"], headers=PHONE)
        self.assertEqual((200, "text/html"), (page.status_code, page.mimetype))
        html = page.get_data(as_text=True)
        self.assertIn('name="viewport"', html)
        self.assertIn('<meta name="robots" content="noindex', html)
        self.assertIn('id="share-grid"', html)
        self.assertNotIn("Beach days", html, "the page is the same for every link: a preview server reads no title")
        for name in ("share.js", "share.css"):
            self.assertEqual(200, self.open("/s/" + name, headers=PHONE).status_code)
        told = self.open(made["path"] + "/data", headers=PHONE).get_json()
        self.assertEqual({"success": True, "title": "Beach days", "count": 3, "shared_by": "Ada Warden"}, told)
        grid = self.open("/s/%s/t/1" % token, headers=PHONE)
        large = self.open("/s/%s/i/1" % token, headers=PHONE)
        self.assertEqual((200, 200), (grid.status_code, large.status_code))
        with Image.open(io.BytesIO(grid.data)) as small:
            self.assertLessEqual(max(small.size), images.PUBLIC_GRID_SIDE)
        self.assertEqual("private, max-age=3600", grid.headers["Cache-Control"])
        self.assertEqual(404, self.open("/s/%s/t/4" % token, headers=PHONE).status_code, "no item past the end")

    def test_the_pages_data_holds_no_key_the_links_options_did_not_allow(self):
        token, made = self.link(title="Beach days")
        self.set_option(made["id"], "show_name", 0)
        told = self.open(made["path"] + "/data").get_json()
        self.assertEqual({"success", "title", "count"}, set(told), "no name when the link does not show it")
        self.set_option(made["id"], "show_name", 1)
        said = self.open(made["path"] + "/data").get_data(as_text=True)
        for kept in ["library", "Shore", "dune", "warden", "xmp.did"] + [str(i) for i in self.kept]:
            self.assertNotIn(kept, said.replace('"count":3', ""), "nothing of the library, its paths, ids or logins")

    def test_the_link_preview_card_is_the_pup_and_photos_shared_with_you(self):
        _token, made = self.link(title="Beach days")
        html = self.open(made["path"]).get_data(as_text=True)
        self.assertIn('<meta property="og:image" content="%s/common/icons/tagpup-mark.png">' % REMOTE, html)
        self.assertIn('<meta property="og:title" content="Photos shared with you">', html)
        self.assertNotIn("/s/%s" % _token, html, "the card names no picture of the link")

    def test_the_page_loads_nothing_outside_s_and_the_common_theme(self):
        html = page_text("index.html")
        loaded = re.findall(r'\b(?:src|href)="([^"]+)"', html)
        self.assertTrue(loaded)
        self.assertEqual([], [url for url in loaded if not url.startswith(("/s/", "/common/"))])
        script = page_text("share.js")
        imported = re.findall(r"^import .* from '([^']+)';", script, re.M)
        self.assertEqual(["../common/dom.js", "../common/swipe.js"], imported)
        for name in imported:
            with open(os.path.join(WEB, "share", *name.split("/")), encoding="utf-8") as handle:
                self.assertNotRegex(handle.read(), r"(?m)^import ", "a common module it loads loads nothing more")
        self.assertEqual([], [url for url in re.findall(r"""url\("([^"]+)"\)""", page_text("share.css"))
                              if not url.startswith("../common/")])

    def test_an_ended_link_shows_ended_and_a_guess_the_plain_404(self):
        _token, made = self.link()
        reply = self.local.post("/api/shares/revoke", base_url=LOCAL, headers=SIGNED, json={"id": made["id"]})
        self.assertEqual(1, reply.get_json()["changed"])
        ended = self.open(made["path"], headers=PHONE)
        self.assertEqual((410, "text/html"), (ended.status_code, ended.mimetype))
        self.assertIn('id="share-ended"', ended.get_data(as_text=True))
        self.assertEqual(410, self.open(made["path"] + "/data").status_code, "the page's data says it ended")
        guess = self.open("/s/" + "Q" * 43)
        self.assertEqual((404, "text/plain", share_links.NO_SUCH), (guess.status_code, guess.mimetype, guess.get_data(as_text=True)))

    def test_the_private_address_serves_no_page(self):
        _token, made = self.link()
        reply = self.app().test_client().get(made["path"], base_url=REMOTE)
        self.assertNotEqual(200, reply.status_code, "the private address has no /s/")
        self.assertNotIn(b"share-grid", reply.data)
        self.assertEqual(200, self.local.get(made["path"], base_url=LOCAL).status_code, "this PC previews it")


if __name__ == "__main__":
    unittest.main()
