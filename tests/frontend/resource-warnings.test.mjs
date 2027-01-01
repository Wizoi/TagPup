/**
 * What waits reaches the admin (I55, I65; docs/plans/admin-redesign.md, AR6): Needs attention on Admin's overview draws
 * this PC's resource warnings, the one place a warning shows, with Dismiss -- once a click, what waits asked again, the
 * warning gone from the next answer -- or says the records could not be read. An action that starts work asks first, in
 * its place. A part that could not be read says so, the others drawn; an answer that does not come leaves the last one
 * and says it is from before. Every answer is the real routes' (tests/test_resource_warnings_reach_the_owner.py writes
 * fixtures/resource_warnings.json). Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { loadApp, FakeServer, closeAllApps, click, flush, answer, lookAway } from "./harness.mjs";

afterEach(() => closeAllApps());

const SERVED = JSON.parse(fs.readFileSync(new URL("./fixtures/resource_warnings.json", import.meta.url), "utf8"));
const KILL = "resource:kill|prod|python: handles";

/** Admin's overview, the server answering `world.said` (attention its own, and the count's). */
async function overview(t, world) {
  const server = new FakeServer().on("/api/activity/resources/dismiss", () => SERVED.dismissed)
    .on("/api/activity/jobs/run", () => world.ran)
    .on("/api/activity/overview", () => world.now || world.said)
    .on("/api/activity/attention", () => (world.said.attention.error ? answer(503, { success: false, error: "locked" }) : { success: true, ...world.said.attention }));
  const ctx = await loadApp("workbench", { t, server, url: "http://localhost:8090/library/workbench/#admin" });
  await flush(ctx.window, 8);
  const { document, window } = ctx;
  return {
    ...ctx, server, item: (key) => document.querySelector(`.admin-item[data-key="${key}"]`),
    items: () => [...document.querySelectorAll(".admin-item")],
    press: async (el) => { click(window, el); await flush(window, 8); },
    button: (key, text) => [...document.querySelector(`.admin-item[data-key="${key}"]`).querySelectorAll("button")].find((b) => b.textContent === text),
    sent: (path) => server.calls.filter((call) => call.url.endsWith(path)).map((call) => call.body),
    attention: () => document.querySelector(".admin-attention").textContent, badge: () => document.querySelector(".rail-count").textContent,
  };
}

describe("Needs attention on Admin's overview", () => {
  test("each warning says what, how often and what to do; Dismiss is one a double click, and it is gone from the list and the count", async (t) => {
    const world = { said: SERVED.overview };
    const ctx = await overview(t, world);
    assert.deepEqual([ctx.items().length, ctx.badge()], [8, "8"]);
    const kill = SERVED.overview.attention.items.find((each) => each.key === KILL);
    for (const said of [kill.title, kill.why, kill.next, "Waiting"]) assert.ok(ctx.item(KILL).textContent.includes(said), said);
    assert.equal(ctx.item(KILL).querySelector("a").getAttribute("href"), "/activity/#resources");
    world.said = { ...SERVED.overview, attention: SERVED.attention_after };
    const dismiss = ctx.button(KILL, "Dismiss");
    click(ctx.window, dismiss);
    await ctx.press(dismiss);
    assert.deepEqual(ctx.sent("/api/activity/resources/dismiss"), [{ key: "kill|prod|python: handles" }]);
    assert.deepEqual([ctx.items().length, ctx.item(KILL), ctx.badge()], [7, null, "7"]);
  });

  test("records that could not be read are said, never 'Nothing needs you.', and the badge is no 0", async (t) => {
    const ctx = await overview(t, { said: { ...SERVED.overview, attention: SERVED.attention_unread } });
    assert.match(ctx.attention(), /TagPup could not read its resource records/);
    assert.doesNotMatch(ctx.attention(), /Nothing needs you\./);
    assert.equal(ctx.badge(), "?");
  });

  test("an action that starts work asks first, in its place: Cancel sends nothing, Confirm once, and what it said is shown", async (t) => {
    const action = { label: "Run sync of harbour now", post: "/api/activity/jobs/run", body: { job: "sync", library: "harbour" }, confirm: true };
    const item = { key: "failed:error:harbour:sync", severity: "urgent", title: "<b>harbour</b>: sync failed", why: "It failed.", next: "Run it.", actions: [action] };
    const world = { said: { ...SERVED.overview, attention: { items: [item], count: 1, stale: [] } }, ran: { success: true, started: false, why: "already running" } };
    const ctx = await overview(t, world);
    assert.ok(ctx.item(item.key).textContent.includes("<b>harbour</b>: sync failed"), "text, never markup");
    await ctx.press(ctx.button(item.key, action.label));
    await ctx.press(ctx.button(item.key, "Cancel"));
    assert.deepEqual(ctx.sent("/jobs/run"), []);
    await ctx.press(ctx.button(item.key, action.label));
    const confirm = ctx.button(item.key, "Confirm");
    click(ctx.window, confirm);
    await ctx.press(confirm);
    assert.deepEqual(ctx.sent("/jobs/run"), [action.body]);
    assert.equal(ctx.document.querySelector(".admin-said").textContent, "Asked: already running.");
  });

  test("a part that could not be read says so, the others drawn; no answer leaves the last one, said to be from before", async (t) => {
    const error = "database is locked";
    const { status } = SERVED.overview;
    const world = { said: { ...SERVED.overview, attention: { error }, people: { error }, status: { ...status, doors: { error } } } };
    const ctx = await overview(t, world);
    const card = (page) => ctx.document.querySelector(`.admin-card[data-page="${page}"]`).textContent;
    assert.match(ctx.attention(), /could not be read: database is locked/);
    assert.match(card("people"), /Not read ?database is locked/);
    assert.match(card("status"), /Addresses ?Not read: database is locked/);
    assert.match(card("status"), /Running now ?Nothing/);
    assert.match(card("settings"), /9 values/);
    world.now = answer(503, { success: false, error: "TagPup is updating" });
    await lookAway(ctx.window);
    assert.match(ctx.document.querySelector(".admin-status").textContent, /what is shown was read before.*Try again/);
    assert.match(card("settings"), /9 values/, "the last answer is kept");
  });
});
