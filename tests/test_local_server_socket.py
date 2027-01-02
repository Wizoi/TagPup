"""The socket the server listens on, and the two seconds it used to cost per click.

`http://localhost:8080/` is the address in the browser's bar. On Windows `localhost`
resolves to `::1` before `127.0.0.1`, and both old servers bound an IPv4 socket only --
so every request the browser made went first to an address nothing was listening on
and waited for Windows to give up. Measured against the running server: 2.05s per
request, before any work at all. A grid of 24,000 face crops pays it on every new
connection. That is the whole finding. It is not a database problem and no amount of
indexing touches it; it is the listening socket, which tagpup.web.app.bind now makes.

The apps answer this PC only *(owner, 2026-09-26)*: bind listens on 127.0.0.1 and ::1,
one socket each, and nothing off the machine can connect. In a container TagPup has a network of its own, and there
the remote and public doors listen on its one fixed address alone (DECISIONS 2027-01-01; I137).
"""
import errno
import http.client
import ipaddress
import os
import socket
import sys
import threading
import time
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)

from tagpup.core import serving  # noqa: E402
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


class InAContainer(unittest.TestCase):
    """The owner's server in a container (the owner's "a" on L9's B-7/B-11): TagPup has a network namespace of its own,
    so no Tailscale sidecar shares the loopback this PC's door answers on with no sign-in. The remote and public doors
    listen on TagPup's fixed address in the compose network alone, never 0.0.0.0 and never loopback; this PC's door
    stays on 127.0.0.1 and ::1; outside a container nothing changes. The addresses are asserted as chosen: no test here
    listens on an address this PC lacks."""

    def setUp(self):
        self.asked = []

    def outside(self):
        environ = dict(os.environ)
        environ.pop(serving.CONTAINER, None)
        return mock.patch.dict(os.environ, environ, clear=True)

    def inside(self):
        return mock.patch.dict(os.environ, {serving.CONTAINER: "1"})

    def listening(self, fail=None):
        """web._listening as a record of the addresses asked for, each a socket that is not bound; `fail` raised for
        TagPup's container address."""
        def listening(family, host, port):
            if fail is not None and host == serving.CONTAINER_ADDRESS:
                raise fail
            made = mock.Mock(name="%s:%d" % (host, port))
            made.getsockname.return_value = (host, port)
            self.asked.append((family, host, port, made))
            return made
        return mock.patch.object(web, "_listening", side_effect=listening)

    def addresses(self):
        return [(family, host, port) for family, host, port, _made in self.asked]

    def test_outside_a_container_every_door_listens_on_this_pcs_loopback(self):
        with self.outside():
            sockets = web.bind_all([0], remote=[0, 0])
        try:
            addresses = {sock.getsockname()[0] for sock in sockets}
        finally:
            for sock in sockets:
                sock.close()
        self.assertLessEqual(addresses, TestThisPcOnly.LOOPBACK, "a door listens beyond this PC: %s" % sorted(addresses))
        self.assertIn("127.0.0.1", addresses)

    def test_in_a_container_this_pcs_door_stays_on_loopback_and_the_remote_doors_on_tagpups_address_alone(self):
        with self.inside(), self.listening():
            sockets = web.bind_all([8090], remote=[8091, 8092])
        self.assertEqual([(socket.AF_INET, "127.0.0.1", 8090), (socket.AF_INET6, "::1", 8090),
                          (socket.AF_INET, serving.CONTAINER_ADDRESS, 8091),
                          (socket.AF_INET, serving.CONTAINER_ADDRESS, 8092)]
                         if socket.has_ipv6 else
                         [(socket.AF_INET, "127.0.0.1", 8090), (socket.AF_INET, serving.CONTAINER_ADDRESS, 8091),
                          (socket.AF_INET, serving.CONTAINER_ADDRESS, 8092)], self.addresses())
        self.assertEqual(len(self.asked), len(sockets))
        # The three addresses the compose file gives: distinct, each a host of the one private network, none its
        # gateway (Docker takes the first address for the machine it runs on).
        network = ipaddress.ip_network(serving.CONTAINER_NETWORK)
        named = [serving.CONTAINER_ADDRESS, serving.TAILNET_SIDECAR, serving.FUNNEL_SIDECAR]
        self.assertEqual(3, len(set(named)))
        self.assertTrue(network.is_private)
        for address in named:
            self.assertIn(ipaddress.ip_address(address), list(network.hosts())[1:], address)

    def test_a_container_set_on_a_machine_without_tagpups_address_starts_nothing(self):
        """serving.CONTAINER set by mistake, or the image run without its compose network: the bind fails and every
        socket already bound is closed; not as ports another server holds, which a start would wait for."""
        for fail in (OSError(errno.EADDRNOTAVAIL, "Cannot assign requested address"),
                     OSError(10049, "The requested address is not valid in its context")):
            with self.subTest(fail=fail):
                self.asked = []
                with self.inside(), self.listening(fail=fail), self.assertRaises(web.NotInItsNetwork) as refused:
                    web.bind_all([8090], remote=[8091])
                self.assertNotIsInstance(refused.exception, OSError)
                self.assertIn(serving.CONTAINER_ADDRESS, str(refused.exception))
                for *_address, made in self.asked:
                    made.close.assert_called_once_with()

    def test_an_update_s_new_server_finds_the_old_ones_port_on_tagpups_address_taken_as_on_loopback(self):
        """The hand-over: the new server binds while the old still holds the ports. On TagPup's address that is the
        OSError a port held on loopback is, which the start waits out (tagpup_web: tried again, or PORTS_TAKEN)."""
        with self.inside(), self.listening(fail=OSError(errno.EADDRINUSE, "Address already in use")), \
                self.assertRaises(OSError) as taken:
            web.bind_all([8090], remote=[8091])
        self.assertEqual(errno.EADDRINUSE, taken.exception.errno)
        for *_address, made in self.asked:
            made.close.assert_called_once_with()


class ThePeerIsTheSocketsOwn(unittest.TestCase):
    """A container's remote and public doors know their sidecar by REMOTE_ADDR alone (security.own_proxy), so no header
    may name the peer: a process reaching a door directly and forwarding a sidecar's address is still itself. Asked
    through Waitress as the server makes it: a trusted_proxy given there would rewrite REMOTE_ADDR."""

    def test_a_forwarded_for_header_does_not_change_who_is_asking_at_any_door(self):
        def door(kind):
            def app(environ, start_response):
                body = environ["REMOTE_ADDR"].encode("ascii")
                start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", str(len(body)))])
                return [body]
            app.config = {"DOOR": kind}
            return app

        apps, sockets = {}, []
        for kind in (security.LOCAL_DOOR, security.REMOTE_DOOR):
            with mock.patch.object(socket, "has_ipv6", False):
                bound = web.bind(0)
            sockets += bound
            apps[bound[0].getsockname()[1]] = door(kind)
        server = web.server(apps, sockets)
        running = threading.Thread(target=server.run, daemon=True)
        running.start()
        self.addCleanup(running.join, 30)
        self.addCleanup(server.close)
        for port, app in apps.items():
            with self.subTest(door=app.config["DOOR"]):
                asking = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
                self.addCleanup(asking.close)
                asking.request("GET", "/", headers={"X-Forwarded-For": serving.TAILNET_SIDECAR,
                                                    "Forwarded": "for=%s" % serving.TAILNET_SIDECAR})
                self.assertEqual("127.0.0.1", asking.getresponse().read().decode("ascii"))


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
