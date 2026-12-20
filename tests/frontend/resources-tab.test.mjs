/**
 * The Status page's Resources section (I55; docs/plans/resource-health.md, RH8): after the phone says "no longer
 * connected", the owner opens Status and sees the Tcpip mark beside TagPup's flat socket line. Folded, it asks nothing;
 * opened, it asks at once and draws a graph a figure, a line a writer (a hand-over's two servers two lines, the second
 * dashed), the events that warn marked on the time axis and listed, a dismissed one said so; a layer chosen redraws
 * from what was read, its button keeping the focus; the limits in force say which come from this PC's ceilings.json and
 * where that file is; no records says why; records that could not be read, or a read cut at its bound, are said; a
 * reply that fails is said under the heading as the other sections say it. Every answer is the real route's
 * (tests/test_a_week_of_resource_records_on_the_status_page.py writes fixtures/resources.json). Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { answer, loadApp, FakeServer, closeAllApps, click, pageExports } from "./harness.mjs";

afterEach(() => closeAllApps());

const SERVED = JSON.parse(fs.readFileSync(new URL("./fixtures/resources.json", import.meta.url), "utf8"));
const ACTIVITY = JSON.parse(fs.readFileSync(new URL("./fixtures/activity.json", import.meta.url), "utf8")).quiet;
const OPEN = "tagpup_activity_open";

/** The Status page's server on a quiet morning, its Resources answer what `world.resources` names. */
function statusServer(world) {
  return new FakeServer()
    .on("/api/activity/resources", () => (typeof world.resources === "string" ? SERVED[world.resources] : world.resources))
    .on("/api/activity/now", ACTIVITY.now)
    .on("/api/activity/jobs", ACTIVITY.jobs)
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

/** The page with Resources opened (as the browser remembers it), or folded. */
function open(t, world, { opened = true } = {}) {
  const server = statusServer(world);
  const before = (window) => window.localStorage.setItem(OPEN, JSON.stringify(opened ? ["resources"] : []));
  return loadApp("activity", { t, server, before, url: "http://localhost:8090/activity/?every=5000" })
    .then((ctx) => ({ ...ctx, server }));
}

const asked = (server) => server.calls.filter((call) => call.url.includes("/api/activity/resources")).length;
const graphs = (document) => [...document.querySelectorAll("#resources-body .rs-graph")];
const graphOf = (document, figure) => document.querySelector(`#resources-body .rs-graph[data-figure="${figure}"]`);
const layerButton = (document, layer) => document.querySelector(`#resources-layers button[data-layer="${layer}"]`);

/** The y of each point of a path's `d` ("M1 2h0.5L3 4..."). */
function ysOf(d) {
  return [...d.matchAll(/[ML]([\d.]+) ([\d.]+)/g)].map((match) => Number(match[2]));
}

describe("the Resources section", () => {
  test("folded it asks nothing; opened it asks at once and draws each figure's graph, a line a writer", async (t) => {
    const ctx = await open(t, { resources: "week" }, { opened: false });
    const { document, window, server } = ctx;
    await settled(() => document.getElementById("jobs-folded").textContent !== "Asking...", "the page drawn");
    assert.equal(asked(server), 0, "folded: not asked");
    assert.match(document.getElementById("resources-folded").textContent, /graphs the last 7 days/);
    click(window, document.querySelector('#resources summary'));
    await settled(() => graphs(document).length === 7, "seven graphs drawn");
    assert.equal(asked(server), 1);
    assert.deepEqual(graphs(document).map((each) => each.dataset.figure), SERVED.week.figures);
    const tcp = graphOf(document, "tcp");
    assert.equal(tcp.querySelectorAll("path.rs-line").length, 9, "two servers, six test runs, the sweep");
    assert.equal(tcp.querySelector("svg").getAttribute("role"), "img");
    assert.deepEqual([...document.querySelectorAll("#resources-body .rs-legend li")].map((li) => li.dataset.layer),
                     ["prod", "prod", "test", "dev"], "the two servers, the six test runs in one line, the sweep");
    assert.match(document.querySelector('#resources-body .rs-legend li[data-layer="test"]').textContent, /Testing: 6 writers/);
    assert.match(document.getElementById("resources-folded").textContent, /9 writers over 7 days; 3 marked, 3 not dismissed/);
  });

  test("the Tcpip mark sits on the time axis beside TagPup's flat socket line, and is listed", async (t) => {
    const { document, window } = await open(t, { resources: "week" });
    await settled(() => graphs(document).length === 7, "graphs drawn");
    click(window, layerButton(document, "prod"));
    const tcp = graphOf(document, "tcp");
    const [old, newer] = tcp.querySelectorAll("path.rs-line");
    assert.match(old.getAttribute("class"), /rs-layer-prod rs-dash-0/);
    assert.match(newer.getAttribute("class"), /rs-layer-prod rs-dash-1/, "the hand-over's new server dashed");
    assert.equal(new Set(ysOf(old.getAttribute("d"))).size, 1, "TagPup's socket line is flat");
    const mark = tcp.querySelector("line.rs-mark-exhaustion");
    assert.ok(mark, "the Tcpip mark");
    const xs = [old, newer].flatMap((line) => [...line.getAttribute("d").matchAll(/[ML]([\d.]+) /g)])
      .map((match) => Number(match[1]));
    assert.ok(Number(mark.getAttribute("x1")) >= Math.min(...xs) && Number(mark.getAttribute("x1")) <= Math.max(...xs) + 1,
              "among the server's looks");
    assert.match(mark.querySelector("title").textContent, /Windows ran out of ports: Windows ran out of TCP ports/);
    const listed = [...document.querySelectorAll("#resources-body .rs-marks li[data-kind]")];
    assert.deepEqual(listed.map((each) => each.dataset.kind), ["exhaustion", "kill", "port"], "newest first");
    assert.match(listed[0].textContent, /This PC's server/);
  });

  test("a layer chosen redraws from what was read, its button keeping the focus; Every layer brings them back", async (t) => {
    const { document, window, server } = await open(t, { resources: "week" });
    await settled(() => graphs(document).length === 7, "graphs drawn");
    const testing = layerButton(document, "test");
    assert.equal(testing.textContent, "Testing");
    testing.focus();
    click(window, testing);
    assert.equal(document.activeElement, testing, "the focus stays on the button");
    assert.equal(testing.getAttribute("aria-pressed"), "true");
    assert.equal(layerButton(document, "all").getAttribute("aria-pressed"), "false");
    const lines = [...graphOf(document, "children").querySelectorAll("path.rs-line")];
    assert.equal(lines.length, 6);
    assert.ok(lines.every((line) => /rs-layer-test/.test(line.getAttribute("class"))));
    assert.equal(graphOf(document, "children").querySelectorAll("line.rs-mark").length, 0, "the marks are the server's");
    assert.match(document.querySelector("#resources-body .rs-marks + *, #resources-body p.none")?.textContent || "",
                 /Nothing was marked/);
    click(window, layerButton(document, "dev"));
    click(window, layerButton(document, "all"));
    assert.equal(graphOf(document, "tcp").querySelectorAll("path.rs-line").length, 9);
    assert.equal(asked(server), 1, "a layer chosen asks nothing");
  });

  test("a mark dismissed in Needs you is drawn dashed and said so", async (t) => {
    const { document } = await open(t, { resources: "dismissed" });
    await settled(() => graphs(document).length === 7, "graphs drawn");
    const port = document.querySelector('#resources-body .rs-marks li[data-kind="port"]');
    assert.match(port.textContent, /dismissed/);
    assert.ok(graphOf(document, "tcp").querySelector("line.rs-mark-port.rs-dismissed"));
    assert.equal(graphOf(document, "tcp").querySelectorAll("line.rs-dismissed").length, 1);
    assert.match(document.getElementById("resources-folded").textContent, /3 marked, 2 not dismissed/);
  });

  test("the limits in force say which come from this PC's file, what of it was ignored, and where it is", async (t) => {
    const { document } = await open(t, { resources: "week" });
    await settled(() => document.querySelector("#resources-body .rs-limits tbody tr"), "limits drawn");
    const limits = document.querySelector("#resources-body .rs-limits");
    assert.ok(limits.textContent.includes("C:\\Users\\Wren\\AppData\\Local\\TagPup\\resources\\ceilings.json"));
    assert.match(limits.textContent, /No limit 'handels': ignored\./);
    assert.deepEqual([...limits.querySelectorAll("th")].map((th) => th.textContent),
                     ["Limit", "This PC's server", "Testing", "Development"]);
    const row = (name) => limits.querySelector(`tr[data-limit="${name}"]`);
    assert.deepEqual([...row("tcp_held").querySelectorAll("td")].slice(1).map((td) => td.textContent),
                     ["3,000 from the file", "3,000 from the file", "3,000 from the file"]);
    assert.deepEqual([...row("seconds").querySelectorAll("td")].map((td) => td.textContent), ["seconds", "-", "600", "3,600"]);
    assert.match(row("system_udp_ephemeral").textContent, /warns only/);
  });

  test("no records yet says why and where they are written, the limits still shown", async (t) => {
    const { document } = await open(t, { resources: "empty" });
    await settled(() => document.querySelector("#resources-body p.none"), "the empty state");
    assert.match(document.getElementById("resources-body").textContent,
                 /No resource records in the last 7 days\. The server writes one a minute while it runs/);
    assert.ok(document.getElementById("resources-body").textContent.includes("C:\\Users\\Wren\\AppData\\Local\\TagPup\\resources."));
    assert.equal(document.getElementById("resources-layers").hidden, true);
    assert.equal(graphs(document).length, 0);
    assert.ok(document.querySelector("#resources-body .rs-limits tbody tr"));
  });

  test("records that could not be read, or a read cut at its bound, are said", async (t) => {
    const unread = await open(t, { resources: "unread" });
    await settled(() => unread.document.querySelector("#resources-body p.error"), "the failure said");
    assert.match(unread.document.querySelector("#resources-body p.error").textContent, /TagPup could not read its resource records/);
    assert.doesNotMatch(unread.document.getElementById("resources-body").textContent, /No resource records/);
    const cut = await open(t, { resources: "cut" });
    await settled(() => graphs(cut.document).length === 7, "graphs drawn");
    assert.match(cut.document.getElementById("resources-body").textContent, /reached the 64 MB the page reads: the oldest are left out/);
  });

  test("a poll that brings only a later moment leaves the drawing, and a mark's title under the pointer, alone", async (t) => {
    const world = { resources: "week" };
    const { document, window } = await open(t, world);
    await settled(() => graphs(document).length === 7, "graphs drawn");
    const mark = document.querySelector("#resources-body line.rs-mark-exhaustion");
    world.resources = { ...SERVED.week, now: SERVED.week.now + 30 };
    await pageExports(window, "web/common/poll.js").askAgain("resources");
    await new Promise((resolve) => setTimeout(resolve, 20));
    assert.ok(mark.isConnected, "the same mark: nothing was rebuilt");
    world.resources = { ...SERVED.week, now: SERVED.week.now + 60, marks: SERVED.week.marks.slice(1) };
    await pageExports(window, "web/common/poll.js").askAgain("resources");
    await settled(() => !mark.isConnected, "a changed reply drawn again");
  });

  test("a reply that fails is said under the heading, and the next answer clears it", async (t) => {
    const world = { resources: answer(503, { success: false, error: "TagPup is updating" }) };
    const { document, window } = await open(t, world);
    await settled(() => document.getElementById("resources-status").textContent, "the failure said");
    assert.match(document.getElementById("resources-status").textContent, /^Resources could not be refreshed; asking again at/);
    world.resources = "week";
    click(window, document.querySelector('#resources summary'));   // folded
    await new Promise((resolve) => setTimeout(resolve, 20));
    click(window, document.querySelector('#resources summary'));   // opened again: asked at once
    await settled(() => graphs(document).length === 7, "graphs drawn");
    assert.equal(document.getElementById("resources-status").textContent, "");
  });
});
