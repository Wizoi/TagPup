/**
 * Owner scenario I49, the page's half: the Select step's cards say who holds what a fetch skipped, from the server's own replies
 * (gather_held_replies.json, made by tests/test_a_fetch_names_who_holds_what_it_skipped.py). The event's Google card names the open
 * backfill holding its picks and how many, never "sent before"; OneDrive's count offers only the photos that would come in and says
 * who holds the rest; the backfill ended, the Google card says so and which press brings them in. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { closeAllApps, testClock } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const HELD = JSON.parse(fs.readFileSync(new URL("./fixtures/gather_held_replies.json", import.meta.url), "utf8"));
const ACCOUNTS = [
  { id: 2, service: "google", account_name: "wren.ashby@example.net", for_name: null, status: "connected" },
  { id: 1, service: "microsoft", account_name: "wren.ashby@example.org", for_name: null, status: "connected" },
];
const gathering = (added) => ({
  id: 1, folder: "D:\\Pictures\\Harbour Day", folder_name: "Harbour Day", planned: null, window_start: "2026-11-22T00:00:00Z",
  window_end: "2026-11-23T00:00:00Z", zone: "Europe/London", sources: [], counts: { pending: 0, approved: 0, rejected: 0, imported: 0,
    duplicate: 0 }, created_at: "2026-12-19T09:00:00Z", finished_at: null, cancelled_at: null, open: true, contributors: [], added,
});
const waitingDrive = { source: "onedrive", account_id: 1, folder: "", folder_name: "", state: "waiting", said: null, fetched: 0, seen: 0,
  failed: 0, updated_at: "2026-12-19T09:30:00Z", held: { library: 0, here: 0, gatherings: [] } };

/** The TagPup page on the gathering whose sources are `added`, its OneDrive count answered `count`. */
async function open(t, added, count = HELD.count_held_open) {
  const ctx = await loadViewPage(t, {
    search: "?view=gathering&value=1",
    onIds: () => ({ source: {}, total: 0, ids: [], videos: [], complete: true, of: 0, months: [], undated: 0 }),
    onCards: (asked) => ({ cards: asked.map((each) => cardOf(each)) }),
  });
  ctx.server.first("/api/gather/one", () => ({ success: true, gathering: gathering(added), fetching: false }))
    .first("/api/connected", { success: true, accounts: ACCOUNTS, said: null, can_return: true, no_address: "" })
    .first(/\/api\/drop$/, () => ({ success: true, links: [] }))
    .first("/api/gather/sources/count", () => ({ success: true, ...count }));
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(100);
  ctx.card = (kind) => ctx.document.querySelector(`.gather-card-${kind}`);
  return ctx;
}

describe("a fetch names who holds what it skipped", () => {
  test("the Google card names the open backfill holding its picks; OneDrive offers only the photos that would come in", async (t) => {
    const ctx = await open(t, [HELD.google_held_open, waitingDrive]);
    const google = ctx.card("google").querySelector(".gather-card-line").textContent;
    assert.equal(google, "Brought in 1; 4 are held by an open backfill");
    assert.doesNotMatch(ctx.card("google").textContent, /sent before/);
    assert.match(ctx.card("onedrive").textContent, /Found 1 in the dates; 3 are held by an open backfill\. Nothing is copied until you press Bring in\./);
    assert.ok([...ctx.card("onedrive").querySelectorAll("button")].some((b) => b.textContent === "Bring in 1"), "only the unheld offered");
  });

  test("the backfill ended: the Google card says so and which press brings its picks in", async (t) => {
    const ctx = await open(t, [HELD.google_held_ended]);
    assert.equal(ctx.card("google").querySelector(".gather-card-line").textContent,
      "Brought in 1; 4 were held by a backfill, ended since: Pick more in Google Photos brings in any it let go");
  });
});
