"""The socket the server listens on, and the two seconds it used to cost per click.

`http://localhost:8080/` is the address in the browser's bar. On Windows `localhost`
resolves to `::1` before `127.0.0.1`, and both old servers bound an IPv4 socket only --
so every request the browser made went first to an address nothing was listening on
and waited for Windows to give up. Measured against the running server: 2.05s per
request, before any work at all. A grid of 24,000 face crops pays it on every new
connection. That is the whole finding. It is not a database problem and no amount of
indexing touches it; it is the listening socket, which tagpup.web.app.bind now makes.

The apps answer this PC only *(owner, 2026-09-26)*: bind listens on 127.0.0.1 and ::1,
one socket each, and nothing off the machine can connect.
"""
import os
import socket
import sys
import time
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)

from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402


class Bound:
    """A listening socket on a free port, closed on the way out. A listening socket
    accepts a connection at the TCP level without anyone calling accept()."""

    def __init__(self, port=0):
        self.wanted = port

    def __enter__(self):
        self.sockets = web.bind(self.wanted)
        self.port = self.sockets[0].getsockname()[1]
        return self

    def families(self):
        return {sock.family for sock in self.sockets}

    def __exit__(self, *exc):
        for sock in self.sockets:
            sock.close()


class TestTheServerAnswersOnBothStacks(unittest.TestCase):
    """Whichever address `localhost` resolves to first has to be a live one."""

    def test_it_answers_on_ipv4(self):
        with Bound() as s:
            socket.create_connection(("127.0.0.1", s.port), timeout=5).close()

    @unittest.skipUnless(socket.has_ipv6, "no IPv6 on this machine")
    def test_it_answers_on_ipv6(self):
        with Bound() as s:
            if socket.AF_INET6 not in s.families():
                self.skipTest("no IPv6 loopback; fell back to IPv4")
            try:
                socket.create_connection(("::1", s.port), timeout=5).close()
            except OSError as e:
                self.fail("nothing was listening on ::1, which is where `localhost`"
                          " goes first on Windows: %s" % e)

    @unittest.skipUnless(socket.has_ipv6, "no IPv6 on this machine")
    def test_connecting_by_name_does_not_stall(self):
        """The symptom as it was actually felt: a wait before any work is done.

        A failed IPv6 attempt costs about two seconds on Windows before the fall back
        to IPv4. A generous ceiling here, because this is a timing test on a shared
        machine and the thing it is catching is not subtle.
        """
        with Bound() as s:
            start = time.time()
            socket.create_connection(("localhost", s.port), timeout=10).close()
            elapsed = time.time() - start
        self.assertLess(
            elapsed, 1.0,
            "a connection to localhost took %.2fs before doing anything; the server is"
            " not listening on the address localhost resolves to first" % elapsed,
        )


class TestAPortInUseIsRefused(unittest.TestCase):
    """Two servers must never share a port.

    On Windows SO_REUSEADDR let a second server bind a port a live one held, and the
    two then took each other's connections. Two test runs did that at once: one run's
    request reached the other run's server, where the folder picker was not mocked,
    and it opened on the desktop of the person using the app.
    """

    def test_a_second_server_on_the_same_port_fails_to_start(self):
        with Bound() as s:
            try:
                second = web.bind(s.port)
            except OSError:
                return
            for sock in second:
                sock.close()
            self.fail("a second server bound port %d while the first was listening"
                      " on it; requests would go to either" % s.port)


class TestThisPcOnly(unittest.TestCase):
    """The apps answer this PC only until phase 10 adds logins *(owner, 2026-09-26)*: they
    bound every interface ("::" and ""), so anyone on the network could reach a library of
    photographs of children, stopped only by the Host check."""

    LOOPBACK = {"127.0.0.1", "::1"}

    def test_every_socket_is_bound_to_a_loopback_address(self):
        with Bound() as s:
            addresses = {sock.getsockname()[0] for sock in s.sockets}
            ports = {sock.getsockname()[1] for sock in s.sockets}
        self.assertTrue(addresses, "bind returned no socket")
        self.assertLessEqual(addresses, self.LOOPBACK, "a socket listens beyond this PC: %s" % sorted(addresses))
        self.assertIn("127.0.0.1", addresses)
        self.assertEqual(len(ports), 1, "the IPv4 and IPv6 sockets must share the port")

    def test_serve_binds_this_pc_by_default(self):
        import inspect
        self.assertEqual(web.LOCAL, inspect.signature(web.serve).parameters["listen"].default)
        self.assertEqual(web.LOCAL, inspect.signature(web.bind).parameters["listen"].default)

    def test_an_unknown_listen_is_refused(self):
        with self.assertRaises(ValueError):
            web.bind(0, listen="everywhere")

    def test_the_launcher_listens_locally_unless_told(self):
        with open(os.path.join(WORKSPACE_DIR, "tagpup_web.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn('"--listen", choices=web.LISTEN, default=web.LOCAL', source)
        self.assertIn("listen=args.listen", source)


class TestHostParsing(unittest.TestCase):
    """`[::1]:8080` is a host and a port, not a host called `[`."""

    def test_a_bracketed_ipv6_host_is_recognised(self):
        self.assertEqual("::1", security.hostname_of("[::1]:8080"))
        self.assertEqual("::1", security.hostname_of("[::1]"))

    def test_ordinary_hosts_still_parse(self):
        self.assertEqual("localhost", security.hostname_of("localhost:8080"))
        self.assertEqual("127.0.0.1", security.hostname_of("127.0.0.1:8080"))
        self.assertEqual("localhost", security.hostname_of("LocalHost"))
        self.assertEqual("", security.hostname_of(""))


class TestTheTailnetName(unittest.TestCase):
    """The owner's phone reaches the app through `tailscale serve`, which keeps the host name the phone used. That one
    name, set in TAGPUP_ALLOWED_HOSTS, is accepted as a Host and an Origin; every other name is still refused."""

    NAME = "desktop-pc.example-tailnet.ts.net"

    def refusal(self, host, origin=None, allowed=NAME):
        with mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": allowed}):
            return security.refusal(host, origin)

    def test_only_the_named_host_is_let_in(self):
        self.assertIsNone(self.refusal(self.NAME), "the name the owner gave")
        self.assertIsNone(self.refusal(self.NAME.upper() + ":8080", "https://" + self.NAME))
        self.assertIsNotNone(self.refusal("other.example-tailnet.ts.net"))
        self.assertIsNotNone(self.refusal("evil.example.com", "https://evil.example.com"))
        self.assertIsNotNone(self.refusal(self.NAME, "https://evil.example.com"), "a page of another site")

    def test_without_the_setting_nothing_changes(self):
        self.assertIsNotNone(self.refusal(self.NAME, allowed=""))
        self.assertIsNone(self.refusal("localhost:8080", allowed=""))


#: Every route whose bytes a page's <img> or <video> shows: an embed of any of them by another site answers load or
#: error, which says what the library holds (#3724, #4295).
FILE_ROUTES = ("/api/photo-file", "/api/video-file", "/api/photo-thumb", "/api/clip", "/api/face-crop")


class TestAPageOfAnotherSiteCannotEmbedAFile(unittest.TestCase):
    """A web page the owner opens can put `<img src="http://localhost:8080/api/photo-file?path=...">` or a <video> on the
    same route in itself: no Origin header goes with it, so only Sec-Fetch-Site says whose page asked (#3724)."""

    def test_a_file_asked_for_by_another_site_is_refused(self):
        for route in FILE_ROUTES:
            self.assertTrue(security.cross_site(route, "cross-site"), route)

    def test_our_own_pages_and_programs_still_get_files(self):
        for route in FILE_ROUTES:
            for site in ("same-origin", "same-site", "none", None):
                self.assertFalse(security.cross_site(route, site), (route, site))

    def test_other_routes_are_not_this_checks(self):
        self.assertFalse(security.cross_site("/api/tags", "cross-site"))


if __name__ == "__main__":
    unittest.main()
