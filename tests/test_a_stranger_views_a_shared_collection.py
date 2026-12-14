"""A stranger views a shared collection (Integration, I35; docs/plans/public-share-links.md, cut 2, "The viewer"): the
admin makes a link at this PC and a stranger on a phone opens its page at the public door: the band, the title, who
shared it when the link says so, the count and the grid; the page's data holds no key the link's options did not allow;
its Open Graph card is the pup, never a photo or the title; it loads nothing outside /s/ and the door's /common/ theme;
an ended link's page says it ended. A passcode link's data and pictures answer 401 until its passcode is given: a
relative typing it wrong five times locks it for their address alone, the sixth refused even when right; strangers it
was forwarded to lock it for everyone only at twenty-five wrong; ten tries at one link from one address, right or wrong, refuse that
address there alone, forty relatives with the right passcode all let in; the pass is a cookie good for its own link, two links held in one browser, a ninth pushing out the oldest, a
forged entry ignored; past the server's most live passes a new one is refused, never a viewer's let go. Each in a home of its own through Flask's test client; fictional names only.
"""
import io
import os
import re
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_opens_a_public_link import ANOTHER, PublicLinks  # noqa: E402
from test_the_remote_door import HOST, REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.files import images  # noqa: E402
from tagpup.services import accounts, link_tokens, share_links  # noqa: E402
from tagpup.web import share_routes  # noqa: E402

PHONE = {"X-Forwarded-For": "203.0.113.40",
         "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"}
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def page_text(name):
    with open(os.path.join(WEB, "share", name), encoding="utf-8") as handle:
        return handle.read()


class AStrangerViewsASharedCollection(PublicLinks):
    def test_a_stranger_on_a_phone_sees_the_band_the_title_and_the_grid(self):
        token, made = self.link(title="Beach days", show_name=True)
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
        _token, made = self.link(title="Beach days")
        told = self.open(made["path"] + "/data").get_json()
        self.assertEqual({"success", "title", "count"}, set(told), "no name unless the sharer asked for it")
        _token, made = self.link(title="Beach days", show_name="yes", collection=self.another_beach())
        self.assertNotIn("shared_by", self.open(made["path"] + "/data").get_json(), "only true shows it")
        _token, made = self.link(title="Beach days", show_name=True, collection=self.another_beach())
        said = self.open(made["path"] + "/data").get_data(as_text=True)
        self.assertIn('"shared_by":"Ada Warden"', said)
        for kept in ["library", "Shore", "dune", "warden", "xmp.did"] + [str(i) for i in self.kept]:
            self.assertNotIn(kept, said.replace('"count":3', ""), "nothing of the library, its paths, ids or logins")

    def test_the_link_preview_card_is_the_pup_and_photos_shared_with_you(self):
        _token, made = self.link(title="Beach days")
        html = self.open(made["path"]).get_data(as_text=True)
        self.assertIn('<meta property="og:image" content="%s/common/icons/tagpup-share.png">' % REMOTE, html)
        behind_funnel = self.public.get(made["path"], base_url="http://" + HOST).get_data(as_text=True)
        self.assertIn('content="https://%s/common/icons/tagpup-share.png"' % HOST, behind_funnel,
                      "the proxy asks over http: the card is still the door's https address")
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
        self.assertEqual((404, "text/plain", link_tokens.NO_SUCH), (guess.status_code, guess.mimetype, guess.get_data(as_text=True)))

    def test_the_private_address_serves_no_page(self):
        token, made = self.link()
        private = self.app()
        for client in (private.test_client(), self.signed_in("wren", app=private)[0]):
            for path in (made["path"], made["path"] + "/i/1", "/library" + made["path"], "/s/"):
                reply = client.get(path, base_url=REMOTE)
                with self.subTest(path=path):
                    self.assertEqual((404, "text/plain"), (reply.status_code, reply.mimetype), "the plain 404, never the sign-in")
                    self.assertNotIn("Location", reply.headers)
                    self.assertNotIn(token, reply.get_data(as_text=True))
        self.assertEqual(200, self.local.get(made["path"], base_url=LOCAL).status_code, "this PC previews it")


class APasscodeLink(PublicLinks):
    def unlock(self, path, passcode, headers=PHONE, client=None):
        return (client or self.public).post(path + "/passcode", base_url=REMOTE, headers=dict(headers, **SIGNED),
                                            json={"passcode": passcode})

    def test_its_data_and_pictures_answer_401_until_its_passcode_and_the_pass_is_a_days_cookie(self):
        token, made = self.link(passcode="gull point")
        self.assertTrue(made["passcode"])
        with open(share_links.collections_store.file_in(self.home.data), "rb") as handle:
            self.assertNotIn(b"gull point", handle.read(), "the file holds its scrypt alone")
        self.assertEqual(200, self.open(made["path"]).status_code, "the page itself asks the passcode")
        for path in (made["path"] + "/data", "/s/%s/t/1" % token, "/s/%s/i/1" % token):
            reply = self.open(path)
            self.assertEqual((401, share_links.NEEDS_PASSCODE), (reply.status_code, reply.get_data(as_text=True)))
        wrong = self.unlock(made["path"], "gull pond")
        self.assertEqual((401, share_links.WRONG_PASSCODE), (wrong.status_code, wrong.get_data(as_text=True)))
        right = self.unlock(made["path"], "gull point")
        self.assertEqual(200, right.status_code)
        cookie = right.headers["Set-Cookie"]
        self.assertTrue(cookie.startswith(share_routes.PASS_COOKIE + "="))
        for flag in ("HttpOnly", "Secure", "SameSite=Lax", "Path=/", "Max-Age=86400"):
            self.assertIn(flag, cookie)
        self.assertNotIn(token, cookie, "the pass is not the link's token")
        self.assertEqual((200, 200, 200), tuple(self.open(path).status_code for path in (
            made["path"] + "/data", "/s/%s/t/1" % token, "/s/%s/i/1" % token)))
        later = share_links._tick() + share_links.PASS_SECONDS + 1
        with mock.patch.object(share_links, "_tick", return_value=later):
            self.assertEqual(401, self.open(made["path"] + "/data").status_code, "a day later it asks again")
        self.assertEqual(400, self.make(passcode="gulls")[0], "a passcode of 5 characters is refused")
        self.assertFalse(self.link(passcode="", collection=self.another_beach())[1]["passcode"], "an empty passcode is none")

    def test_a_relative_typing_it_wrong_five_times_locks_their_address_and_the_sixth_is_refused_even_when_right(self):
        _token, made = self.link(passcode="gull point")
        tick = [7000.0]
        with mock.patch.object(accounts, "_tick", lambda: tick[0]):
            self.assertEqual([401] * 5, [self.unlock(made["path"], "gull pond").status_code for _ in range(5)])
            self.assertEqual(429, self.unlock(made["path"], "gull point").status_code, "the sixth, right, refused")
            self.assertEqual(401, self.open(made["path"] + "/data").status_code)
            self.assertEqual(200, self.unlock(made["path"], "gull point", headers=ANOTHER).status_code,
                             "another address is not locked out by one relative's typing")
            tick[0] += share_links.PASSCODE_LIMIT.lock + 1
            self.assertEqual(200, self.unlock(made["path"], "gull point").status_code, "fifteen minutes later")

    def test_strangers_it_was_forwarded_to_lock_it_for_everyone_only_at_twenty_five_wrong(self):
        _token, made = self.link(passcode="gull point")
        tick = [7000.0]
        strangers = [{"X-Forwarded-For": "203.0.113.%d" % n} for n in range(50, 55)]
        with mock.patch.object(accounts, "_tick", lambda: tick[0]):
            for stranger in strangers[:4]:
                self.assertEqual([401] * 5, [self.unlock(made["path"], "gull pond", stranger).status_code
                                             for _ in range(5)])
            self.assertEqual(200, self.unlock(made["path"], "gull point").status_code, "twenty wrong: still open")
            self.assertEqual([401] * 5, [self.unlock(made["path"], "gull pond", strangers[4]).status_code
                                         for _ in range(5)])
            self.assertEqual(429, self.unlock(made["path"], "gull point", headers=ANOTHER).status_code,
                             "twenty-five wrong: locked for everyone")
            tick[0] += share_links.LINK_PASSCODE_LIMIT.lock + 1
            self.assertEqual(200, self.unlock(made["path"], "gull point", headers=ANOTHER).status_code)

    def test_ten_tries_at_one_link_from_one_address_right_or_wrong_refuse_that_address_there_alone(self):
        _token, made = self.link(passcode="gull point")
        other = self.link(passcode="heron cove", collection=self.another_beach())[1]["path"]
        self.assertEqual([200] * 9, [self.unlock(made["path"], "gull point").status_code for _ in range(9)],
                         "the right passcode is a try too: each is a hash and a pass")
        self.assertEqual(401, self.unlock(made["path"], "gull pond").status_code, "the tenth")
        refused = self.unlock(made["path"], "gull point")
        self.assertEqual((429, share_links.TOO_MANY), (refused.status_code, refused.get_data(as_text=True)))
        self.assertEqual(200, self.unlock(other, "heron cove").status_code, "another link is not refused")
        self.assertEqual(200, self.unlock(made["path"], "gull point", headers=ANOTHER).status_code)

    def test_forty_relatives_with_the_right_passcode_are_all_let_in_at_one_link(self):
        _token, made = self.link(passcode="gull point")
        tick = [7000.0]
        with mock.patch.object(accounts, "_tick", lambda: tick[0]):
            got = [self.unlock(made["path"], "gull point", {"X-Forwarded-For": "203.0.113.%d" % n}).status_code
                   for n in range(100, 140)]
        self.assertEqual([200] * 40, got)

    def test_one_household_address_opens_twelve_passcode_links_in_a_quarter_hour(self):
        paths = [self.link(passcode="gull point", collection=self.another_beach())[1]["path"] for _ in range(12)]
        self.assertEqual([200] * 12, [self.unlock(path, "gull point").status_code for path in paths])

    def test_the_pass_opens_its_own_link_alone_and_two_links_live_in_one_browser(self):
        first_token, first = self.link(passcode="gull point")
        _second_token, second = self.link(passcode="heron cove", collection=self.another_beach())
        _open_token, plain = self.link(collection=self.another_beach())
        self.assertEqual(200, self.unlock(first["path"], "gull point").status_code)
        self.assertEqual((200, 401), (self.open(first["path"] + "/data").status_code,
                                      self.open(second["path"] + "/data").status_code), "the pass is for its link")
        self.assertEqual(401, self.unlock(second["path"], "gull point").status_code, "nor its passcode another's")
        self.assertEqual(200, self.unlock(second["path"], "heron cove").status_code)
        self.assertEqual((200, 200, 200), tuple(self.open(link["path"] + "/data").status_code
                                                for link in (first, second, plain)), "both held in one browser")
        stranger = self.app(public=True).test_client()
        self.assertEqual(401, self.open("/s/%s/i/1" % first_token, client=stranger).status_code)
        reply = self.local.post("/api/shares/revoke", base_url=LOCAL, headers=SIGNED, json={"id": first["id"]})
        self.assertEqual(1, reply.get_json()["changed"])
        self.assertEqual(410, self.open("/s/%s/i/1" % first_token).status_code, "revoked while open: the next ends it")


    def test_a_ninth_link_pushes_out_the_oldest_pass_a_forged_one_is_ignored_and_the_server_refuses_past_its_most(self):
        links = [self.link(passcode="gull point %d" % n, collection=self.another_beach())[1]["path"] for n in range(share_routes.MOST_HELD + 1)]
        for n, path in enumerate(links):
            self.assertEqual(200, self.unlock(path, "gull point %d" % n).status_code)
        self.assertEqual([401] + [200] * share_routes.MOST_HELD, [self.open(path + "/data").status_code for path in links],
                         "one browser keeps its newest eight passes")
        given = self.unlock(links[0], "gull point 0", headers=ANOTHER, client=self.app(public=True).test_client())
        real = re.search(share_routes.PASS_COOKIE + r"=([^;]+)", given.headers["Set-Cookie"]).group(1)
        forged = self.app(public=True).test_client(use_cookies=False)   # the Cookie header as written

        def held(value):
            return self.open(links[0] + "/data", headers={"Cookie": "%s=%s" % (share_routes.PASS_COOKIE, value)},
                             client=forged).status_code
        self.assertEqual(200, held("not-a-pass." + "A" * 43 + "." + real), "a forged entry beside a real pass")
        self.assertEqual(401, held("A" * 43 + ".." + "<b>x</b>"), "forged entries alone open nothing")
        tick = [share_links._tick()]
        with mock.patch.object(share_links, "MOST_PASSES", 2), mock.patch.object(share_links, "_passes", {}), \
                mock.patch.object(share_links, "_tick", lambda: tick[0]):
            browsers = [self.app(public=True).test_client() for _ in range(3)]
            replies = [self.unlock(links[1], "gull point 1", headers={"X-Forwarded-For": "198.51.100.%d" % n},
                                   client=browser) for n, browser in enumerate(browsers, 20)]
            self.assertEqual([200, 200, 429], [reply.status_code for reply in replies])
            self.assertEqual(share_links.PASSES_FULL, replies[2].get_data(as_text=True))
            self.assertEqual(200, self.open(links[1] + "/data", client=browsers[0]).status_code,
                             "the first viewer's pass is kept")
            tick[0] += share_links.PASS_SECONDS + 1
            self.assertEqual(200, self.unlock(links[1], "gull point 1", headers={"X-Forwarded-For": "198.51.100.30"},
                                              client=browsers[2]).status_code, "a pass over makes room")

if __name__ == "__main__":
    unittest.main()
