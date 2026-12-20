/**
 * A resource warning reaches the owner (I55; docs/plans/resource-health.md, RH7): Needs you on the Status page draws this
 * PC's resource warnings, a layer in place of a library, with Dismiss -- once a click, the jobs asked again, the warning
 * gone from the next answer -- or says the records could not be read; the batch strip on a library page carries one line,
 * "TagPup needs you: N resource warnings", and Status, asked again once a minute while the page is in view, so it comes
 * and goes on a page left open. Every answer is the real routes' (tests/test_resource_warnings_reach_the_owner.py writes
 * fixtures/resource_warnings.json). Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { advance, loadApp, FakeServer, closeAllApps, click, testClock } from "./harness.mjs";

afterEach(() => closeAllApps());

const SERVED = JSON.parse(fs.readFileSync(new URL("./fixtures/resource_warnings.json", import.meta.url), "utf8"));
const ACTIVITY = JSON.parse(fs.readFileSync(new URL("./fixtures/activity.json", import.meta.url), "utf8")).quiet;

/** The Status page's server: the quiet morning, its jobs' Needs you the resource warnings `world.jobs` names. */
function statusServer(world) {
  return new FakeServer()
    .on("/api/activity/resources/dismiss", () => SERVED.dismissed)
    .on("/api/activity/now", ACTIVITY.now)
    .on("/api/activity/jobs", () => ({ ...ACTIVITY.jobs, needs_you: SERVED[world.jobs].needs_you }))
    .on("/api/activity/sync", { watching: false, libraries: [] })
    .on("/api/activity/snapshots", { bytes: 0, libraries: [] })
    .on("/api/activity/server", { version: "v", taking_work: true, busy: [], background: [] })
    .on("/api/activity/timeline", ACTIVITY.timeline)
    .on("/api/activity/logs", ACTIVITY.logs);
}

/** Until `done()` holds, failing after `ms`: never hangs the run. */
async function settled(done, what, ms = 5000) {
  const end = Date.now() + ms;
  while (!done()) {
    if (Date.now() > end) assert.fail(`gave up waiting: ${what}`);
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
}

const warnings = (document) => [...document.querySelectorAll('#needs-body .need[data-kind="resources"]')];

describe("Needs you on the Status page", () => {
  test("each warning is a block: the layer and what, what happened, what to do, how often, and Dismiss once a click", async (t) => {
    const world = { jobs: "jobs" };
    const fake = statusServer(world);
    const { document, window } = await loadApp("activity", { t, server: fake, url: "http://localhost:8090/activity/?every=5000" });
    await settled(() => warnings(document).length === 8, "eight warnings drawn");
    const kill = warnings(document).find((block) => block.dataset.key === "kill|prod|python: handles");
    assert.equal(kill.querySelector("h3 span").textContent, "This PC's server: python: handles");
    assert.deepEqual([...kill.querySelectorAll("dt")].map((dt) => dt.textContent), ["What happened", "What it means", "What to do", "How often"]);
    const item = SERVED.jobs.needs_you.at(-1).items.find((each) => each.kind === "kill");
    for (const said of [item.sentence, item.next_step, `3 times since ${item.since}, the last at ${item.last}`]) {
      assert.ok(kill.textContent.includes(said), `${said} not in ${kill.textContent}`);
    }
    const dismiss = kill.querySelector("button");
    assert.equal(dismiss.textContent, "Dismiss");
    world.jobs = "jobs_after";
    click(window, dismiss);
    click(window, dismiss);    // a double click: one dismissal sent
    await settled(() => warnings(document).length === 7, "the jobs asked again, the dismissed one gone");
    const sent = fake.calls.filter((call) => call.url.endsWith("/api/activity/resources/dismiss"));
    assert.deepEqual(sent.map((call) => call.body), [{ key: "kill|prod|python: handles" }]);
    assert.equal(warnings(document).filter((block) => block.dataset.key === "kill|prod|python: handles").length, 0);
  });

  test("records that could not be read are said, never 'Nothing needs you.'", async (t) => {
    const { document } = await loadApp("activity", { t, server: statusServer({ jobs: "jobs_unread" }),
                                                   url: "http://localhost:8090/activity/?every=5000" });
    await settled(() => warnings(document).length === 1, "one block");
    assert.match(warnings(document)[0].textContent, /TagPup could not read its resource records/);
    assert.doesNotMatch(document.getElementById("needs-body").textContent, /Nothing needs you/);
  });
});

describe("the batch strip's one line on a library page", () => {
  /** A library page whose batches answer is `world.batches`, its slow clocks a hundred times faster: a minute is 600 ms. */
  async function open(t, world, server = new FakeServer().on("/api/activity/batches", () => SERVED[world.batches])) {
    testClock(t);
    const before = (window) => {
      const real = window.setTimeout.bind(window);
      window.setTimeout = (fn, ms, ...rest) => real(fn, ms >= 1000 ? ms / 100 : ms, ...rest);
    };
    const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/library/", server, before });
    await advance(ctx.window, 40);
    return ctx;
  }
  const strip = (ctx) => ctx.document.querySelector(".batch-strip");
  const line = (ctx) => strip(ctx).querySelector(".batch-strip-warnings");

  test("comes with the warnings and goes when none is left, on a page left open, without a write", async (t) => {
    const world = { batches: "batches" };
    const ctx = await open(t, world);
    assert.equal(strip(ctx).hidden, false);
    assert.equal(line(ctx).querySelector(".batch-strip-sentence").textContent, "TagPup needs you: 8 resource warnings");
    assert.equal(line(ctx).querySelector("button").textContent, "Status");
    world.batches = "batches_none";
    await advance(ctx.window, 650);
    assert.equal(line(ctx), null);
    assert.equal(strip(ctx).hidden, true, "nothing else to say: the strip hides");
    world.batches = "batches_after";
    await advance(ctx.window, 650);
    assert.equal(line(ctx).querySelector(".batch-strip-sentence").textContent, "TagPup needs you: 7 resource warnings");
  });

  test("at the remote door, which refuses the batches, it asks once at load and not every minute", async (t) => {
    const server = new FakeServer()
      .on("/api/me", { success: true, this_pc: false, display_name: "Wren Halloway", role: "contributor", can: ["view", "contribute"] })
      .on("/api/activity/batches", { success: false, error: "This is done at this PC." }, { status: 403 });
    const ctx = await open(t, {}, server);
    await advance(ctx.window, 650 * 3);
    assert.equal(server.calls.filter((call) => call.url.endsWith("/api/activity/batches")).length, 1);
    assert.equal(line(ctx), null);
  });

  test("records that could not be read are said on the line", async (t) => {
    const ctx = await open(t, { batches: "batches_unread" });
    assert.equal(line(ctx).querySelector(".batch-strip-sentence").textContent,
                 "TagPup needs you: its resource records could not be read");
  });
});
