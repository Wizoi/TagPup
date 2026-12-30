"""I100: a flood of slow requests at the public address leaves this PC its threads (Integration; docs/plans/
door-hardening.md, DH6a). The server as the host runs it: this PC's door, the private address and the public address,
one app each, served through the one `by_port` on one pool of web.THREADS threads (tests/test_the_remote_door.py's
accounts and library, each test in a home of its own). A request held in flight is one whose full-size photo has not
been sent yet (a WSGI client's unread body, as a slow phone's is): no port, no thread, no sleep.

An invited relative asks for sixteen full-size photos at once at the public address while the owner works at this PC:
the relative is answered a handful at a time, the rest told plainly the server is busy (503, Retry-After, never as an
update), and every one of this PC's requests is answered; a second relative at the public address still gets the
door's remainder, and a third at the private address that door's own share. Strangers flooding the public address's
sign-in page take its share and no more. A request answered, closed half read or failing, frees its place at once.
Fictional names only.
"""
import os
import sys
import unittest

from flask import request
from werkzeug.test import Client

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_remote_door import PASSWORD, REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup.services import accounts  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, lifecycle as lifecycles, security  # noqa: E402

THIS_PC, PRIVATE, PUBLIC = 8090, 8091, 8092
LOCAL = "http://localhost"
#: A remote door's share of the threads with two remote doors (web.by_port).
DOOR_SHARE = (web.THREADS - web.LOCAL_SHARE) // 2


class AFloodAtThePublicAddress(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.tern = self.person("tern", {"library.db": accounts.VIEWER})
        self.lark = self.person("lark", {"library.db": accounts.VIEWER})
        lifecycle = lifecycles.Lifecycle(version="test", runtime=self.runtime)
        self.served = web.by_port({
            THIS_PC: self.app(door=security.LOCAL_DOOR, lifecycle=lifecycle),
            PRIVATE: self.app(lifecycle=lifecycle),
            PUBLIC: self.app(public=True, lifecycle=lifecycle)})
        self.held = []
        self.addCleanup(self.let_go)

    def let_go(self):
        while self.held:
            self.held.pop().close()

    def client(self, login=None, port=PUBLIC):
        """A browser at `port`, signed in as `login` there (a session is its door's)."""
        browser = Client(self.served)
        if login is not None:
            reply = self.ask(browser, "/api/signin", port, method="POST", headers=SIGNED,
                             json={"login": login, "password": PASSWORD})
            self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return browser

    @staticmethod
    def ask(browser, path, port, buffered=True, **kwargs):
        """`browser`'s request at `port`, read whole and closed unless `buffered` is False (held in flight)."""
        return browser.open(path, base_url=LOCAL if port == THIS_PC else REMOTE,
                            environ_overrides={"SERVER_PORT": str(port)}, buffered=buffered, **kwargs)

    def full_size(self, browser, port=PUBLIC, times=16):
        """`times` full-size photos asked at once, each photo held in flight until let go, a refusal read at once as
        the server sends its few bytes: the replies."""
        replies = [self.held_open(browser, "/library/api/photo-file", port, query_string={"id": self.photo_id})
                   for _ in range(times)]
        return replies

    def held_open(self, browser, path, port, **kwargs):
        reply = self.ask(browser, path, port, buffered=False, **kwargs)
        if reply.status_code == 200:
            self.held.append(reply)
        else:
            reply.get_data()
            reply.close()
        return reply

    def test_a_relatives_sixteen_photos_at_once_leave_this_pc_answering(self):
        relative, second = self.client("wren"), self.client("tern")
        flood = self.full_size(relative)
        answered = [reply for reply in flood if reply.status_code == 200]
        self.assertEqual(web.PERSON_SHARE, len(answered), [reply.status_code for reply in flood])
        for refused in [reply for reply in flood if reply.status_code != 200]:
            self.assertEqual(503, refused.status_code)
            self.assertEqual({"success": False, "error": web.BUSY}, refused.get_json())
            self.assertEqual("2", refused.headers["Retry-After"])
            self.assertNotIn(lifecycles.UPDATING_HEADER, refused.headers, "a page would wait it out as an update")
            self.assertEqual(dict(auth.HARDENING)["X-Frame-Options"], refused.headers["X-Frame-Options"])

        owner = self.full_size(Client(self.served), port=THIS_PC)
        self.assertEqual([200] * 16, [reply.status_code for reply in owner], "this PC's pages answer")

        second = self.full_size(second)
        self.assertEqual(DOOR_SHARE - web.PERSON_SHARE, sum(reply.status_code == 200 for reply in second),
                         "the public address's remainder")
        private = self.full_size(self.client("lark", port=PRIVATE), port=PRIVATE)
        self.assertEqual(web.PERSON_SHARE, sum(reply.status_code == 200 for reply in private),
                         "the private address has a share of its own")
        self.assertLessEqual(DOOR_SHARE * 2, web.THREADS - web.LOCAL_SHARE)

        self.let_go()
        again = self.full_size(relative, times=1)
        self.assertEqual(200, again[0].status_code, "each place is free once its photo is sent or dropped")
        self.assertTrue(b"".join(again[0].response), "the photo itself")

    def test_strangers_flooding_the_sign_in_page_take_the_doors_share_and_no_more(self):
        relative = self.client("lark", port=PRIVATE)
        strangers = [self.held_open(self.client(), "/signin", PUBLIC) for _ in range(16)]
        self.assertEqual(DOOR_SHARE, sum(reply.status_code == 200 for reply in strangers))
        self.assertTrue(all(reply.status_code in (200, 503) for reply in strangers))
        (photo,) = self.full_size(relative, port=PRIVATE, times=1)
        self.assertEqual(200, photo.status_code, "the private address answers through it")
        owner = self.full_size(Client(self.served), port=THIS_PC, times=1)
        self.assertEqual(200, owner[0].status_code)

    def test_a_photo_closed_half_read_or_a_request_that_fails_frees_its_place(self):
        relative = self.client("wren")
        for _ in range(web.PERSON_SHARE + 1):
            (reply,) = self.full_size(relative, times=1)
            self.assertEqual(200, reply.status_code)
            next(iter(reply.response))   # the phone reads a little, then the tab is closed
            self.let_go()
        failing = self.app(public=True)

        @failing.before_request
        def _fails():
            if "X-Share-Away" in request.headers:
                raise RuntimeError("the share went away mid-read")
        failing.testing = False
        visitor = Client(web.by_port({PUBLIC: failing}))
        with self.assertLogs(level="ERROR"):
            for _ in range(web.THREADS):
                self.assertEqual(500, self.ask(visitor, "/signin", PUBLIC, headers={"X-Share-Away": "1"}).status_code)
        self.assertEqual(200, self.ask(visitor, "/signin", PUBLIC).status_code)


if __name__ == "__main__":
    unittest.main()
