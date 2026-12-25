"""The admin watches the graphics card and follows a log in a real browser (V82; docs/plans/admin-redesign.md, AR4): on
Resources, while an index has the card and a suggestion holds the models, the card's tile says whose turn it is, the
connections stand near their ceiling and a figure no look read says so; Unload models now is refused, naming the
suggestion, and lets the models go once it has ended; the index over, the card is no one's. On Logs each log says how
many errors it holds; one followed shows the line written since, as text, and says when it was rolled over. At 1440x900
and at 390x844, nothing scrolling sideways.

The turn is a real one (tagpup.ml.gpu.Card, in the test's folder), the runtime the real one with a model that loads
nothing, the records written as the server's watch writes them; every request is answered as
test_going_through_status_s_tabs_in_a_browser answers them. Fictional names only.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from test_a_week_of_resource_records_on_the_status_page import Clock, sample  # noqa: E402
from test_activity_routes import a_line  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import SETTLED_MS, STATUS, WIDTHS, StatusInABrowser  # noqa: E402

from tagpup import resource_records  # noqa: E402
from tagpup.core import resources  # noqa: E402
from tagpup.ml import gpu  # noqa: E402

INDEX = "indexing Regatta (harbour)"
SUGGEST = "Suggest Lighthouse (harbour)"


class Model:
    """A model in memory, loading nothing."""
    device = "cuda"

    def __init__(self):
        self.there = True

    def loaded(self):
        return self.there

    def unload(self):
        self.there = False


class TheAdminWatchesTheCardAndFollowsALog(StatusInABrowser):

    def served(self):
        app, self.home = web_client.app_for(self)
        self.runtime = app.config["RUNTIME"]
        clock = Clock(datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(minutes=12))
        with mock.patch.object(resource_records, "datetime", clock.module):
            server = resource_records.Writer(resources.PROD, "8090")
            for _ in range(10):
                sample(server, tcp={"LISTENING": 6, "ESTABLISHED": 1240}, udp=None,
                       gpu={"used_mb": 7373, "total_mb": 10240})
        self.folder = os.path.join(self.home.data, "logs")
        os.makedirs(self.folder, exist_ok=True)
        return app

    def write(self, *lines, mode="a"):
        with open(os.path.join(self.folder, "tagpup_web.log"), mode, encoding="utf-8", newline="\n") as handle:
            handle.write("".join(lines))

    def within(self, page, viewport):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], "no sideways scroll")

    def says(self, page, where, words):
        page.locator(where).get_by_text(words).first.wait_for(timeout=SETTLED_MS)

    def test_the_card_in_use_the_models_let_go_and_a_log_followed(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                self.the_admin_watches(name, viewport)
        self.assertEqual([], self.errors)

    def the_admin_watches(self, name, viewport):
        card = gpu.Card(gpu.folder())
        self.addCleanup(card.close)
        index = card.hold(INDEX)
        model = Model()
        self.runtime._clips["a model"] = model
        lease = mock.Mock(what=SUGGEST)
        self.runtime._leases.append(lease)
        self.write(a_line("2026-12-20 09:00:00", "INFO", "started"),
                   a_line("2026-12-20 09:00:01", "ERROR", "The job snapshots for harbour failed"),
                   "Traceback (most recent call last):\n", "OSError: the disk is full\n", mode="w")

        page = self.opened(STATUS + "?every=200#resources", viewport)
        self.on(page, "resources", viewport)
        self.says(page, "#card-turn", "Its turn: " + INDEX)
        self.assertIn("7.2 of 10.0 GB", page.locator("#resources-card").inner_text())
        held = page.locator('#resources-tiles .tile[data-limit="tcp_held"]')
        self.assertIn("1,246", held.inner_text())
        self.assertIn("Near its ceiling", held.inner_text())
        self.assertIn("not read", page.locator('#resources-tiles .tile[data-limit="udp"]').inner_text())
        self.assertIn("At half its ceiling", page.locator('#resources-limits tr[data-limit="tcp_held"]').inner_text())
        order = page.evaluate("['resources-card', 'resources-limits', 'resources-body'].map(id => "
                              "document.getElementById(id).getBoundingClientRect().top)")
        self.assertEqual(sorted(order), order, "tiles, limits, then graphs")
        self.within(page, viewport)
        self.look(page, "card-in-use-" + name)

        unload = page.get_by_role("button", name="Unload models now")
        unload.focus()
        page.keyboard.press("Enter")
        self.says(page, "#unload-models-said", "In use by %s: they are let go when it ends." % SUGGEST)
        self.assertEqual("unload-models", self.focused(page), "the keyboard keeps its place")
        self.assertTrue(model.there, "let go under the suggestion")
        self.runtime._leases.remove(lease)
        index.release()
        card.close()
        unload.click()
        self.says(page, "#unload-models-said", "Unloaded CLIP; the graphics card is free.")
        self.assertFalse(model.there)
        self.says(page, "#card-turn", "Its turn: no one.")
        self.assertTrue(unload.is_disabled())
        self.within(page, viewport)
        self.look(page, "card-free-" + name)

        page.locator("#tab-logs").click()
        self.on(page, "logs", viewport)
        web = page.locator('button.log-file[data-log="tagpup_web.log"]')
        self.says(page, 'button.log-file[data-log="tagpup_web.log"]', "1 error in this file")
        self.look(page, "logs-counted-" + name)
        web.click()
        page.locator("#log-follow").check()
        self.write(a_line("2026-12-20 09:00:02", "WARNING", "<b>slow</b>: GET /api/tags took 1.20s"))
        self.says(page, "#log-view", "<b>slow</b>: GET /api/tags took 1.20s")
        log = os.path.join(self.folder, "tagpup_web.log")
        os.replace(log, log + ".1")
        self.write(a_line("2026-12-20 09:00:03", "INFO", "after"), mode="w")
        self.says(page, "#log-rolled", "rolled over while it was followed")
        self.says(page, "#log-view table", "after")
        self.assertNotIn("slow", page.locator("#log-view table").inner_text())
        self.within(page, viewport)
        self.look(page, "log-rolled-over-" + name)


if __name__ == "__main__":
    unittest.main()
