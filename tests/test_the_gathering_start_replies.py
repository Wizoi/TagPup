"""The replies the Gather view's way in answers from (tests/frontend/fixtures/gather_start_replies.json; Views, V55;
docs/plans/event-gathering.md, N1), made here by the real routes: a gathering created, a second Create of a folder
that has one not finished (409 with its id), a Create refused; a planned folder's first Save finding a folder at its
name (409 `folder`), and that folder, made in Explorer and held by nothing, chosen as the gathering's (Choose the folder:
added to the library and pointed at); OneDrive added by the gathering's dates and by a chosen
folder, and the account connected again refused the folder its first connection scans, then that connection removed
(the card's Remove this connection); a Google Picker session made, and refused for a connection to sign in again (409 `sign_in_again`); a drop link
made. Held to the file by tests/page_fixtures.py; the times, the tokens and the folder's path are the only parts made
the same each run. Fictional names and example.org only.
"""
import datetime
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_fixtures  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import LOCAL, SIGNED, AGathering  # noqa: E402

from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import connected_accounts  # noqa: E402

REPLIES = page_fixtures.path_of("gather_start_replies.json")
TIMES = ("created_at", "updated_at", "last_used_at", "closes_at", "window_start", "window_end")
AT = "2026-12-16T09:30:00Z"
STEADY = {"token": "t0k3n", "passcode": "K7mPq9RsTv2W", "session": "picker-1",
          "picker_uri": "https://photos.example.org/picker/picker-1"}


class TheGatherViewsWayInReplies(AGathering):

    def steady(self, reply):
        """`reply` with its times one instant, its tokens one made-up value, the folder's path one made-up path."""
        if isinstance(reply, dict):
            return {key: (AT if key in TIMES and value else STEADY[key] if key in STEADY and value
                          else self.steady(value)) for key, value in reply.items()}
        if isinstance(reply, list):
            return [self.steady(each) for each in reply]
        if isinstance(reply, str) and self.vl.pictures in reply:   # a path, or a sentence naming one
            return reply.replace(self.vl.pictures, "D:\\Pictures")
        if isinstance(reply, str) and "/s/" in reply and reply.endswith("/drop"):
            return reply[:reply.index("/s/")] + "/s/t0k3n/drop"
        return reply

    def held(self, replies, name, route, expect=200, **body):
        reply = self.client.post(route, base_url=LOCAL, headers=SIGNED, json=body)
        self.assertEqual(expect, reply.status_code, reply.get_data(as_text=True))
        replies[name] = {"status": expect, "reply": reply.get_json()}
        return replies[name]["reply"]

    def test_the_replies_the_way_in_answers_from(self):
        replies = {}
        window = {"window_start": "2026-12-01T00:00:00Z", "window_end": "2026-12-02T00:00:00Z", "zone": "Europe/London"}
        night = self.held_folder("Harbour Night")
        made = self.held(replies, "create", "/harbour/api/gather/create", folder=night, sources=[], **window)["gathering"]
        again = self.held(replies, "create_open", "/harbour/api/gather/create", 409, folder=self.folder, sources=[],
                          **window)
        self.assertEqual(self.gathering, again["gathering"], "the folder's gathering not finished, by its id")
        self.held(replies, "create_refused", "/harbour/api/gather/create", 400,
                  folder=os.path.join(self.home.root, "not held"), sources=[], **window)
        there = self.held(replies, "create_folder_there", "/harbour/api/gather/create", 409, folder=os.path.dirname(night),
                          new_folder="Harbour Night", sources=[], **window)
        self.assertEqual(os.path.normcase(night), os.path.normcase(there["folder"]),
                         "a new folder's name a folder holds already: that folder offered, by its path")
        planned = self.held(replies, "create_planned", "/harbour/api/gather/create", folder=os.path.dirname(night),
                            new_folder="Regatta Morning", sources=[], **window)["gathering"]
        os.makedirs(os.path.join(os.path.dirname(night), "Regatta Morning"))   # made in Explorer before the first Save
        taken = self.held(replies, "save_planned_there", "/harbour/api/gather/import", 409, id=planned["id"])
        self.assertEqual(os.path.normcase(os.path.join(os.path.dirname(night), "Regatta Morning")),
                         os.path.normcase(taken["folder"]), "the folder standing at the planned name offered, by its path")
        chosen = self.held(replies, "choose_planned_there", "/harbour/api/gather/folder", id=planned["id"],
                           folder=taken["folder"])
        self.assertEqual((1, taken["folder"], None), (chosen["changed"], chosen["gathering"]["folder"],
                                                      chosen["gathering"]["planned"]), "the offer taken, not refused")
        onedrive = self.connect("microsoft", "m-1", "wren@example.org")
        google = self.connect("google", "g-1", "wren@example.org")
        with mock.patch.object(fetch_job.Fetcher, "ask"):   # the fetches are the fetch tests'; here only the replies
            chosen = self.held(replies, "onedrive_choose", "/harbour/api/gather/onedrive/choose", account=onedrive,
                               folder="b!drive7:f-shared", folder_name="/Shared regatta")
            self.assertEqual(("b!drive7:f-shared", "/Shared regatta"),
                             (chosen["account"]["folder"], chosen["account"]["folder_name"]))
            self.held(replies, "onedrive_choose_kept", "/harbour/api/gather/onedrive/choose", 400, account=onedrive,
                      folder="", folder_name="")
            self.held(replies, "onedrive_bring_in", "/harbour/api/gather/fetch", id=made["id"], source="onedrive",
                      account=onedrive, again=True)
            again = self.connect("microsoft", "m-1", "wren@example.org")   # connected again: its folder still to choose
            self.assertNotEqual(onedrive, again)
            self.held(replies, "onedrive_choose_same", "/harbour/api/gather/onedrive/choose", 400, account=again,
                      folder="b!drive7:f-shared", folder_name="/Shared regatta")
            gone = self.held(replies, "onedrive_let_go", "/api/connected/remove", id=again)
            self.assertEqual(1, gone["changed"])
            self.assertEqual([onedrive], [row["id"] for row in connected_accounts.listed(self.home.data, self.admin)
                                          if row["service"] == "microsoft"], "the first connection kept")
            self.held(replies, "google_session", "/harbour/api/gather/google/session", gathering=made["id"],
                      account=google)
            connected_accounts.refused_by_service(self.home.data, google)
            refused = self.held(replies, "google_sign_in_again", "/harbour/api/gather/google/session", 409,
                                gathering=made["id"], account=google)
            self.assertTrue(refused["sign_in_again"])
        soon = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
        link = self.held(replies, "drop_make", "/api/drop/make", gathering=made["id"], closes_at=soon)
        self.assertEqual("/s/%s/drop" % link["token"], link["path"], "the guest's page, D2's /s/<token>/drop")
        text = json.dumps(self.steady(replies), indent=1, sort_keys=True) + "\n"
        page_fixtures.hold_to(self, REPLIES, text, "tests.test_the_gathering_start_replies", "the Gather view's way in")


if __name__ == "__main__":
    unittest.main()
