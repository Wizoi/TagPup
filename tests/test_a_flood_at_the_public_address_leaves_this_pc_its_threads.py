"""I100: a flood of slow requests at the public address leaves this PC its threads, and a relative's own page still
loads whole (Integration; docs/plans/door-hardening.md, DH6a). The server as the host runs it: this PC's door, the
private address and the public address, one app each, served by `web.server` (this PC's door's Waitress server and the
remote doors') on three loopback ports of a home of its own (tests/test_the_remote_door.py's accounts and library). Each
request sent together is on a connection of its own, as the proxy in front sends a page's requests at once, and the
proxy keeps its connections between waves. A request held is one slow inside the app (a share that reads slowly, a
decode): Waitress buffers a body it is handed, so a slow phone reading never held a thread; slow work does.

While the requests waiting their turn at the public address and remote browsers' idle connections fill every
connection the remote doors' server holds, this PC's page answers at once: its door's connections are its own. The
doors stop together: an interrupt (Ctrl+C, the update's switch) or one loop failing ends every door's, and no listening
socket is left open.

A relative opens a page at a remote door: its module scripts (as many as the desktop page imports at once), a desktop
grid's screen of covers, its JSON, all asked at once, and as a browser asks over six connections, are every one
answered, the requests past a share waiting their turn: every request the server holds a connection for has a thread to
wait on, so none is refused for arriving with the others. An invited relative's sixteen slow requests at the public
address are worked on a handful at a time, the rest waiting, while every one of this PC's requests is answered, a
second relative there gets the door's remainder and one at the private address that address's own share. Only past the
wait is a request told plainly the server is busy (503, Retry-After, never as an update). A request answered, closed
half read or failing frees its place at once. Fictional names only.
"""
import _thread
import collections
import concurrent.futures
import http.client
import json
import logging
import os
import sys
import threading
import unittest
from unittest import mock

from flask import request
from werkzeug.test import Client

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_remote_door import HOST, PASSWORD, REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup.services import accounts  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, lifecycle as lifecycles, security  # noqa: E402

#: A remote door's share of the threads with two remote doors (web.by_port).
DOOR_SHARE = (web.THREADS - web.LOCAL_SHARE) // 2
#: Of it, what the requests nobody is signed in for hold at most: a place is left for a person there.
STRANGERS_SHARE = DOOR_SHARE - 1
#: How long a test waits for the server to do a thing it should do at once.
PROMPTLY = 30
#: The desktop page's main.js, whose static imports a browser asks for together once it has parsed it.
MAIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "tagpup", "main.js")


def widest_wave():
    """How many files the desktop page asks at once: main.js's static imports, counted from the page itself, so a page
    that grows is asked as it is."""
    with open(MAIN, encoding="utf-8") as script:
        return sum(1 for line in script if line.startswith("import "))


class Holds:
    """A before_request hook on each app: a request carrying X-Hold stays inside the app, as slow work does, until
    let go, counted by the header's value (whose it is) while it is inside."""

    def __init__(self):
        self.turn = threading.Condition()
        self.inside, self.most = collections.Counter(), collections.Counter()
        self.let_go = False

    def hold(self):
        whose = request.headers.get("X-Hold")
        if whose is None:
            return
        with self.turn:
            self.inside[whose] += 1
            self.most[whose] = max(self.most[whose], self.inside[whose])
            self.turn.notify_all()
            self.turn.wait_for(lambda: self.let_go, PROMPTLY)
            self.inside[whose] -= 1

    def until(self, whose, count):
        """Wait until `count` of `whose` requests are inside the app."""
        with self.turn:
            if not self.turn.wait_for(lambda: self.inside[whose] >= count, PROMPTLY):
                raise AssertionError("%d of %s's requests inside, not %d" % (self.inside[whose], whose, count))

    def release(self):
        with self.turn:
            self.let_go = True
            self.turn.notify_all()


class Full(logging.Handler):
    """Set once Waitress says a server holds as many connections as it may (the waitress logger's own warning)."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.reached = threading.Event()

    def emit(self, record):
        if "connection limit" in record.getMessage():
            self.reached.set()


class TheDoorsServed(RemoteDoor):
    """The three doors on a real server, as tagpup_web serves them."""

    def setUp(self):
        super().setUp()
        self.tern = self.person("tern", {"library.db": accounts.VIEWER})
        self.lark = self.person("lark", {"library.db": accounts.VIEWER})
        self.holds = Holds()
        self.pool = concurrent.futures.ThreadPoolExecutor(128)
        self.addCleanup(self.pool.shutdown)
        self.full = Full()
        waitress_log = logging.getLogger("waitress")
        waitress_log.addHandler(self.full)
        self.addCleanup(waitress_log.removeHandler, self.full)

    def serve(self, running=True):
        """The three doors' server, run on a thread of its own unless `running` is False (then the caller runs it)."""
        lifecycle = lifecycles.Lifecycle(version="test", runtime=self.runtime)
        apps, sockets = {}, []
        for door, public in ((security.LOCAL_DOOR, False), (security.REMOTE_DOOR, False), (security.REMOTE_DOOR, True)):
            bound = web.bind(0)
            made = self.app(door=door, lifecycle=lifecycle, public=public)
            made.before_request(self.holds.hold)
            apps[bound[0].getsockname()[1]] = made
            sockets += bound
        self.this_pc, self.private, self.public = apps
        self.sockets = sockets
        server = web.server(apps, sockets)
        self.addCleanup(self.holds.release)
        if not running:
            self.addCleanup(server.close)
            return server
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        self.addCleanup(thread.join, PROMPTLY)
        self.addCleanup(server.close)
        self.addCleanup(self.holds.release)   # first, so the server's threads end as it closes
        return server

    def connections(self, port, count):
        """`count` connections at `port`, kept open between requests as the proxy keeps them, closed at the end."""
        kept = [http.client.HTTPConnection("127.0.0.1", port, timeout=PROMPTLY * 2) for _ in range(count)]
        for connection in kept:
            self.addCleanup(connection.close)
        return kept

    def ask(self, port, path, cookie=None, method="GET", body=None, hold=None, connection=None):
        """One request at `port`, on a connection of its own unless `connection` is given: (status, headers, body)."""
        headers = {"Host": "localhost:%d" % port if port == self.this_pc else HOST}
        if cookie:
            headers["Cookie"] = cookie
        if hold:
            headers["X-Hold"] = hold
        if method != "GET":
            headers.update(SIGNED, **{"Content-Type": "application/json"})
        own = connection is None
        connection = connection or http.client.HTTPConnection("127.0.0.1", port, timeout=PROMPTLY * 2)
        try:
            connection.request(method, path, body=body, headers=headers)
            reply = connection.getresponse()
            return reply.status, dict(reply.getheaders()), reply.read()
        finally:
            if own:
                connection.close()

    def signed_in_at(self, port, login):
        """The session cookie of `login`, signed in at `port` (a session is its door's)."""
        status, headers, body = self.ask(port, "/api/signin", method="POST",
                                         body=json.dumps({"login": login, "password": PASSWORD}))
        self.assertEqual(200, status, body)
        return headers["Set-Cookie"].split(";")[0]

    def at_once(self, times, port, path, kept=(), **kwargs):
        """`times` requests sent together, each on its own connection, the first on the `kept` connections and the rest
        on new ones closed once answered: the futures of their answers."""
        return [self.pool.submit(self.ask, port, path, connection=kept[n] if n < len(kept) else None, **kwargs)
                for n in range(times)]

    def answered(self, futures):
        return [future.result(PROMPTLY * 2)[0] for future in futures]

    def assertBusy(self, answer):
        status, headers, body = answer
        self.assertEqual(503, status)
        self.assertEqual({"success": False, "error": web.BUSY}, json.loads(body))
        self.assertEqual("2", headers["Retry-After"])
        self.assertNotIn(lifecycles.UPDATING_HEADER, headers, "a page would wait it out as an update")
        self.assertEqual(dict(auth.HARDENING)["X-Frame-Options"], headers["X-Frame-Options"])


class ARelativesPageAtARemoteDoor(TheDoorsServed):
    def test_a_page_asked_all_at_once_is_answered_whole(self):
        self.serve()
        wren = self.signed_in_at(self.private, "wren")
        thumb = "/library/api/photo-thumb?id=%d" % self.photo_id
        wave = widest_wave()
        self.assertGreaterEqual(wave, 62, "the desktop page's own first wave, counted 2026-12-30")
        kept = self.connections(self.private, wave)   # what the proxy keeps from one wave to the next
        for path in ("/common/api.js", thumb, "/library/api/tags"):
            for together in (24, wave, 100):
                answers = collections.Counter(self.answered(self.at_once(together, self.private, path, cookie=wren,
                                                                         kept=kept)))
                self.assertEqual({200: together}, dict(answers),
                                 "%s: a page's files and a screen of covers through the proxy, every one answered" % path)

    def test_a_page_asked_while_strangers_hold_its_address_waits_and_is_answered_whole(self):
        self.serve()
        lark = self.signed_in_at(self.private, "lark")
        strangers = self.at_once(STRANGERS_SHARE, self.public, "/signin", hold="stranger")
        self.holds.until("stranger", STRANGERS_SHARE)
        wave = self.at_once(widest_wave(), self.public, "/signin", hold="stranger")
        self.assertEqual(200, self.ask(self.private, "/library/api/photo-file?id=%d" % self.photo_id,
                                       cookie=lark)[0], "the private address answers through it")
        self.assertEqual(200, self.ask(self.this_pc, "/library/api/tags")[0])
        self.holds.release()
        self.assertEqual([200] * STRANGERS_SHARE, self.answered(strangers))
        self.assertEqual({200: len(wave)}, dict(collections.Counter(self.answered(wave))), "each waited, none refused")
        self.assertEqual(STRANGERS_SHARE, self.holds.most["stranger"], "a place left for a person")

    def test_a_browsers_six_connections_asking_again_and_again_are_each_answered(self):
        self.serve()
        tern = self.signed_in_at(self.public, "tern")
        photo = "/library/api/photo-file?id=%d&size=300" % self.photo_id

        def browser_connection():
            connection = http.client.HTTPConnection("127.0.0.1", self.public, timeout=PROMPTLY * 2)
            try:
                return [self.ask(self.public, photo, cookie=tern, connection=connection)[0] for _ in range(10)]
            finally:
                connection.close()
        answers = [future.result(PROMPTLY * 2) for future in [self.pool.submit(browser_connection) for _ in range(6)]]
        self.assertEqual([[200] * 10] * 6, answers, "a folder's grid at the public address, every picture shown")


class ThisPCWhileTheRemoteDoorsAreFull(TheDoorsServed):
    #: Remote browsers' connections left open between requests at the private address.
    IDLE = 10

    def test_this_pcs_page_answers_at_once_while_the_remote_doors_connections_are_full(self):
        self.serve()
        tern = self.signed_in_at(self.private, "tern")
        idle = self.connections(self.private, self.IDLE)
        self.assertEqual([200] * self.IDLE, self.answered(self.at_once(self.IDLE, self.private, "/library/api/tags",
                                                                       cookie=tern, kept=idle)), "left open, idle")
        with mock.patch.object(web, "WAIT_SECONDS", PROMPTLY * 2):   # none of the waiters gives up meanwhile
            strangers = self.at_once(STRANGERS_SHARE, self.public, "/signin", hold="stranger")
            self.holds.until("stranger", STRANGERS_SHARE)
            waiting = self.at_once(web.CONNECTIONS, self.public, "/signin")
            self.assertTrue(self.full.reached.wait(PROMPTLY), "the remote doors' connections were never full")

            self.assertEqual(200, self.ask(self.this_pc, "/library/api/tags")[0])
            self.assertEqual(0, sum(future.done() for future in waiting),
                             "this PC's page answered while every one of the public address's waiters still waits")
            self.assertEqual(STRANGERS_SHARE, self.holds.inside["stranger"])
            self.holds.release()
            self.assertEqual([200] * STRANGERS_SHARE, self.answered(strangers))
            self.assertEqual({200: web.CONNECTIONS}, dict(collections.Counter(self.answered(waiting))),
                             "each waited its turn, those past the connections in the listening socket's queue")


class TheDoorsStopTogether(TheDoorsServed):
    def answering(self):
        return (self.ask(self.this_pc, "/library/api/tags")[0], self.ask(self.private, "/signin")[0],
                self.ask(self.public, "/signin")[0])

    def assertClosed(self):
        self.assertEqual([-1] * len(self.sockets), [sock.fileno() for sock in self.sockets], "a port left held")
        self.assertEqual([], [thread.name for thread in threading.enumerate() if thread.name == "TagPup remote addresses"])

    def test_an_interrupt_ends_every_doors_loop(self):
        server = self.serve(running=False)
        seen = []

        def then_interrupt():
            """Once all three answer, this PC's door's loop is running on the main thread, where the interrupt lands."""
            try:
                seen.append(self.answering())
            finally:
                _thread.interrupt_main()   # as Ctrl+C at the window and the update's switch end the serve
        threading.Thread(target=then_interrupt, daemon=True).start()
        server.run()
        self.assertEqual([(200, 200, 200)], seen)
        self.assertClosed()

    def test_a_loop_that_fails_ends_every_door(self):
        made, real = [], web.waitress.create_server

        def recorded(*args, **kwargs):
            made.append(kwargs["map"])
            return real(*args, **kwargs)
        with mock.patch.object(web.waitress, "create_server", side_effect=recorded):
            server = self.serve(running=False)
        failing, failed = threading.Event(), []

        class Fails:
            """A socket of the remote doors' loop that fails it once told to."""
            accepting = False

            def readable(self):
                if failing.is_set():
                    raise RuntimeError("the remote doors' loop failed")
                return False

            def writable(self):
                return False

            def close(self):
                pass
        made[-1][-1] = Fails()

        def running():
            try:
                server.run()
            except RuntimeError as error:
                failed.append(error)
        thread = threading.Thread(target=running, daemon=True)
        thread.start()
        self.assertEqual((200, 200, 200), self.answering())
        with self.assertLogs(web.logger, "ERROR"):
            failing.set()
            thread.join(PROMPTLY)
        self.assertFalse(thread.is_alive(), "this PC's door served on alone")
        self.assertEqual(["the remote doors' loop failed"], [str(error) for error in failed])
        self.assertClosed()


class AFloodAtThePublicAddress(TheDoorsServed):
    def test_a_relatives_sixteen_slow_requests_leave_this_pc_and_the_others_answered(self):
        self.serve()
        wren, tern = self.signed_in_at(self.public, "wren"), self.signed_in_at(self.public, "tern")
        lark = self.signed_in_at(self.private, "lark")
        photo = "/library/api/photo-file?id=%d" % self.photo_id
        flood = self.at_once(16, self.public, photo, cookie=wren, hold="wren")
        self.holds.until("wren", web.PERSON_SHARE)

        owner = self.at_once(16, self.this_pc, photo)
        self.assertEqual([200] * 16, self.answered(owner), "this PC's pages answer while the flood is held")
        second = self.at_once(DOOR_SHARE - web.PERSON_SHARE, self.public, photo, cookie=tern, hold="tern")
        self.holds.until("tern", DOOR_SHARE - web.PERSON_SHARE)
        private = self.at_once(web.PERSON_SHARE, self.private, photo, cookie=lark, hold="lark")
        self.holds.until("lark", web.PERSON_SHARE)
        self.assertEqual(web.PERSON_SHARE, self.holds.inside["wren"], "the rest of the relative's requests wait")

        self.holds.release()
        self.assertEqual([200] * 16, self.answered(flood), "each waited its turn, none refused")
        self.assertEqual([200] * len(second), self.answered(second))
        self.assertEqual([200] * len(private), self.answered(private))
        self.assertEqual(web.PERSON_SHARE, self.holds.most["wren"], "a handful at a time")
        self.assertLessEqual(DOOR_SHARE * 2, web.THREADS - web.LOCAL_SHARE)

    def test_a_request_waiting_past_the_wait_is_told_it_is_busy(self):
        self.serve()
        self.at_once(STRANGERS_SHARE, self.public, "/signin", hold="stranger")
        self.holds.until("stranger", STRANGERS_SHARE)
        with mock.patch.object(web, "WAIT_SECONDS", 0.2):
            self.assertBusy(self.ask(self.public, "/signin"))


class APlaceFreed(RemoteDoor):
    """Through a WSGI client, by_port alone: a place is freed once its body is sent, closed half read, or failed."""

    def test_a_photo_closed_half_read_or_a_request_that_fails_frees_its_place(self):
        served = web.by_port({8092: self.app(public=True)})
        relative = Client(served)
        reply = relative.post("/api/signin", base_url=REMOTE, headers=SIGNED, environ_overrides={"SERVER_PORT": "8092"},
                              json={"login": "wren", "password": PASSWORD})
        self.assertEqual(200, reply.status_code)
        with mock.patch.object(web, "WAIT_SECONDS", 0):
            for _ in range(web.THREADS):
                reply = relative.get("/library/api/photo-file", base_url=REMOTE, buffered=False,
                                     environ_overrides={"SERVER_PORT": "8092"}, query_string={"id": self.photo_id})
                self.assertEqual(200, reply.status_code)
                next(iter(reply.response))   # the phone reads a little, then the tab is closed
                reply.close()
            failing = self.app(public=True)

            @failing.before_request
            def _fails():
                if "X-Share-Away" in request.headers:
                    raise RuntimeError("the share went away mid-read")
            failing.testing = False
            visitor = Client(web.by_port({8092: failing}))
            with self.assertLogs(level="ERROR"):
                for _ in range(web.THREADS):
                    self.assertEqual(500, visitor.get("/signin", base_url=REMOTE, headers={"X-Share-Away": "1"},
                                                      buffered=True,
                                                      environ_overrides={"SERVER_PORT": "8092"}).status_code)
            self.assertEqual(200, visitor.get("/signin", base_url=REMOTE,
                                              environ_overrides={"SERVER_PORT": "8092"}).status_code)


if __name__ == "__main__":
    unittest.main()
