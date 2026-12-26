/**
 * The Status page's Resources tab (I55; docs/plans/resource-health.md, RH8): after the phone says "no longer
 * connected", the owner opens Status and sees the Tcpip mark beside TagPup's flat socket line. Unopened, it asks nothing;
 * opened, it asks at once and draws a graph a figure, a line a writer (a hand-over's two servers two lines, the second
 * dashed), the events that warn as ticks under the time axis and listed, a dismissed one said so; each graph says its
 * scale, its ceiling, where it warns and whether the week was normal (#5848); a layer chosen, or how far up the graphs
 * reach, redraws from what was read, its button keeping the focus; the limits in force say which come from this PC's ceilings.json and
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

/** The page on its Resources tab, or as it opens. */
function open(t, world, tab = "#resources") {
  const server = statusServer(world);
  return loadApp("activity", { t, server, url: `http://localhost:8090/activity/?every=5000${tab}` })
    .then((ctx) => ({ ...ctx, server }));
}

const tabOf = (document, id) => document.getElementById(`tab-${id}`);
const asked = (server) => server.calls.filter((call) => call.url.includes("/api/activity/resources")).length;
const graphs = (document) => [...document.querySelectorAll("#resources-body .rs-graph")];
const graphOf = (document, figure) => document.querySelector(`#resources-body .rs-graph[data-figure="${figure}"]`);
const layerButton = (document, layer) => document.querySelector(`#resources-layers button[data-layer="${layer}"]`);

const reachButton = (document, reach) => document.querySelector(`#resources-reach button[data-reach="${reach}"]`);
const saidOf = (graph) => graph.querySelector(".rs-said").textContent;
const drawingOf = (graph) => graph.querySelector("svg.rs-drawing");
const labelsOf = (graph, kind = "") => [...graph.querySelectorAll(`.rs-label${kind && `-${kind}`}`)].map((each) => each.textContent);
const limitsOf = (graph) => [...graph.querySelectorAll(".rs-drawing .rs-limit")].map((each) => each.getAttribute("class").split("rs-limit-")[1]);

/** The y of each point of a path's `d` ("M1 2h0.5L3 4..."). */
function ysOf(d) {
  return [...d.matchAll(/[ML]([\d.]+) ([\d.]+)/g)].map((match) => Number(match[2]));
}

describe("the Resources tab", () => {
  test("unopened it asks nothing; opened it asks at once and draws each figure's graph, a line a writer", async (t) => {
    const ctx = await open(t, { resources: "week" }, "");
    const { document, window, server } = ctx;
    await settled(() => !/Asking/.test(document.getElementById("now-body").textContent), "the page drawn");
    assert.equal(asked(server), 0, "not its tab: not asked");
    click(window, tabOf(document, "resources"));
    await settled(() => graphs(document).length === 7, "seven graphs drawn");
    assert.equal(asked(server), 1);
    assert.deepEqual(graphs(document).map((each) => each.dataset.figure), SERVED.week.figures.map((each) => each.figure));
    assert.match(graphs(document)[0].textContent, /Network connections held open/, "titled in the reply's words");
    const tcp = graphOf(document, "tcp");
    assert.equal(tcp.querySelectorAll("path.rs-line").length, 9, "two servers, six test runs, the sweep");
    assert.equal(tcp.querySelector("svg").getAttribute("role"), "img");
    assert.deepEqual([...document.querySelectorAll("#resources-body .rs-legend li")].map((li) => li.dataset.layer),
                     ["prod", "prod", "test", "dev"], "the two servers, the six test runs in one line, the sweep");
    assert.match(document.querySelector('#resources-body .rs-legend li[data-layer="test"]').textContent, /Testing: 6 writers/);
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
    assert.match(mark.querySelector("title").textContent, /Windows logged a port shortage: Windows ran out of TCP ports/);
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

  test("each graph says its scale, its ceiling, where it warns and whether the week was normal, in words", async (t) => {
    const { document, window } = await open(t, { resources: "week" });
    await settled(() => graphs(document).length === 7, "graphs drawn");
    const tcp = () => graphOf(document, "tcp");
    assert.equal(saidOf(tcp()), "Most 8 of 3,000: normal");
    assert.deepEqual(labelsOf(tcp()), ["ceiling 3,000", "warns at 1,500", "0", "1,000", "2,000"]);
    assert.deepEqual(limitsOf(tcp()), ["ceiling", "warns"], "one pair: the layers agree");
    assert.equal(tcp().querySelector(".rs-key"), null);
    assert.equal(drawingOf(tcp()).getAttribute("aria-label"),
                 "Network connections held open, the last 7 days: Most 8 of 3,000: normal", "what the caption says");
    assert.equal(saidOf(graphOf(document, "listening")), "Most 3, no ceiling");
    assert.deepEqual(labelsOf(graphOf(document, "listening")), ["0", "1", "2", "3"], "none repeated, none a fraction");
    assert.equal(saidOf(graphOf(document, "card_mb")), "Most 4.7 of 10.0 GB");
    assert.deepEqual(labelsOf(graphOf(document, "card_mb")).slice(0, 2), ["10.0 GB", "0.0 GB"], "its top is the card's size");
    click(window, layerButton(document, "test"));
    assert.deepEqual(limitsOf(tcp()), ["ceiling"], "nothing warns a test run at half");
    click(window, layerButton(document, "dev"));
    assert.equal(saidOf(tcp()), "not read");
    assert.deepEqual([...tcp().querySelectorAll("path.rs-line")].map((line) => line.getAttribute("d")), [""], "no line at 0");
  });

  test("up to the readings shows the line's shape, the ceiling said and not drawn, through a layer chosen and a poll", async (t) => {
    const world = { resources: "week" };
    const { document, window, server } = await open(t, world);
    await settled(() => graphs(document).length === 7, "graphs drawn");
    const handles = () => graphOf(document, "handles");
    const flat = () => { const ys = ysOf(handles().querySelector("path.rs-layer-prod").getAttribute("d")); return Math.max(...ys) - Math.min(...ys); };
    click(window, layerButton(document, "prod"));
    assert.ok(flat() < 0.2, "814 to 820 of 40,000 is flat");
    const zoom = reachButton(document, "readings");
    zoom.focus();
    click(window, zoom);
    assert.equal(document.activeElement, zoom);
    assert.equal(zoom.getAttribute("aria-pressed"), "true");
    assert.ok(flat() > 0.5, "its shape seen");
    assert.deepEqual([limitsOf(handles()), labelsOf(handles(), "ceiling")], [[], []], "a line above the view is not at its top edge");
    assert.match(saidOf(handles()), /^Most 820 of 40,000: normal$/);
    assert.deepEqual(labelsOf(graphOf(document, "children")), ["0", "1", "2"]);
    assert.deepEqual(labelsOf(graphOf(document, "udp")), ["0", "1"], "none in use");
    click(window, layerButton(document, "dev"));
    assert.equal(saidOf(graphOf(document, "udp")), "not read");
    assert.deepEqual(labelsOf(graphOf(document, "udp"), "ceiling"), ["ceiling 200"], "no reading to reach up to");
    world.resources = { ...SERVED.week, now: SERVED.week.now + 60, marks: SERVED.week.marks.slice(1) };
    const before = handles();
    await pageExports(window, "web/common/poll.js").askAgain("resources");
    await settled(() => !before.isConnected, "drawn again");
    assert.equal(document.activeElement, zoom);
    assert.equal(zoom.getAttribute("aria-pressed"), "true");
    click(window, layerButton(document, "all"));
    click(window, reachButton(document, "ceiling"));
    assert.deepEqual(limitsOf(handles()), ["ceiling", "warns"]);
    assert.equal(asked(server), 2, "a choice asks nothing");
  });

  test("a ceiling set for the server alone: every value its line and its layers' names, the peak past it inside", async (t) => {
    const { document, window } = await open(t, { resources: "past" });
    await settled(() => graphs(document).length === 7, "graphs drawn");
    const tcp = () => graphOf(document, "tcp");
    assert.equal(saidOf(tcp()), "This PC's server: most 8 of 5: past its ceiling");
    assert.deepEqual([...tcp().querySelectorAll(".rs-key li")].map((li) => li.textContent),
                     ["ceiling 5: This PC's server", "warns at 3: This PC's server", "ceiling 2,000: Testing, Development"]);
    assert.equal(limitsOf(tcp()).length, 3);
    const tops = [...tcp().querySelectorAll(".rs-label")].map((label) => parseFloat(label.style.top)).sort((a, b) => a - b);
    assert.ok(tops.every((top, i) => !i || top - tops[i - 1] >= 13.9), `labels apart: ${tops}`);
    click(window, layerButton(document, "prod"));
    assert.equal(saidOf(tcp()), "Most 8 of 5: past its ceiling");
    assert.deepEqual([limitsOf(tcp()), tcp().querySelector(".rs-key")], [["ceiling", "warns"], null]);
    const ys = ysOf(tcp().querySelector("path.rs-line").getAttribute("d"));
    assert.ok(Math.min(...ys) > 4, "past the ceiling, and inside the drawing");
    click(window, reachButton(document, "readings"));
    assert.deepEqual(limitsOf(tcp()), ["ceiling", "warns"], "below the readings: still in view");
  });

  test("events at the week's first and last minute stay whole in their strip, and 25 of them leave the line alone", async (t) => {
    const { now, days, marks: [mark] } = SERVED.week;
    const marks = Array.from({ length: 25 }, (_, i) => ({ ...mark, key: `${mark.key} ${i}`, t: now - days * 86400 + (i * days * 86400) / 24 }));
    const { document } = await open(t, { resources: { ...SERVED.week, marks } });
    await settled(() => graphs(document).length === 7, "graphs drawn");
    const tcp = graphOf(document, "tcp");
    assert.equal(drawingOf(tcp).querySelectorAll("line").length, 0, "nothing of them among the readings");
    const xs = [...tcp.querySelectorAll(".rs-strip line.rs-mark")].map((line) => Number(line.getAttribute("x1")));
    assert.equal(xs.length, 25);
    assert.deepEqual([Math.min(...xs), Math.max(...xs)], [2, 598]);
  });

  test("a mark dismissed in Needs you is drawn shorter and said so", async (t) => {
    const { document } = await open(t, { resources: "dismissed" });
    await settled(() => graphs(document).length === 7, "graphs drawn");
    const port = document.querySelector('#resources-body .rs-marks li[data-kind="port"]');
    assert.match(port.textContent, /dismissed/);
    assert.ok(graphOf(document, "tcp").querySelector("line.rs-mark-port.rs-dismissed"));
    assert.equal(graphOf(document, "tcp").querySelectorAll("line.rs-dismissed").length, 1);
    assert.deepEqual([...graphOf(document, "tcp").querySelectorAll("line.rs-mark")].map((line) => line.getAttribute("y1")), ["6", "0", "0"]);
  });

  test("the limits in force say which come from this PC's file, what of it was ignored, and where it is", async (t) => {
    const { document } = await open(t, { resources: "week" });
    await settled(() => document.querySelector("#resources-limits tbody tr"), "limits drawn");
    const limits = document.getElementById("resources-limits");
    assert.ok(limits.textContent.includes("C:\\Users\\Wren\\AppData\\Local\\TagPup\\resources\\ceilings.json"));
    assert.match(limits.textContent, /No limit 'handels': ignored\./);
    assert.deepEqual([...limits.querySelectorAll("th")].map((th) => th.textContent),
                     ["What is watched", "Now", "Ceiling", "When it warns"]);
    const cells = (name) => [...limits.querySelectorAll(`tr[data-limit="${name}"] td`)].map((td) => td.textContent.trim());
    assert.deepEqual(cells("tcp_held").slice(0, 3), ["Network connections held open tcp_held", "8", "3,000 from the file"]);
    assert.match(cells("tcp_held")[3], /^At half its ceiling\./);
    assert.deepEqual(cells("private_mb").slice(1, 3), ["58 MB", "This PC's server: 24,576 MBTesting: 8,192 MB"]);
    assert.deepEqual(cells("seconds").slice(1, 3), ["-", "Testing: 600 sDevelopment: 3,600 s"], "no limit of the server's");
    assert.equal(cells("system_udp_ephemeral")[1], "not read", "never 0");
    assert.match(cells("system_udp_ephemeral")[3], /^Never by itself/);
  });

  test("the tiles say what is used now beside its ceiling, one near it said so, one not read never 0", async (t) => {
    const limits = SERVED.week.ceilings.limits.map((each) => ({ tcp_held: { ...each, now: 2400, stands: "Near its ceiling" },
                                                                 udp: { ...each, now: null } }[each.limit] || each));
    const world = { resources: { ...SERVED.week, ceilings: { ...SERVED.week.ceilings, limits },
                                 turn: "Its turn: indexing Regatta (harbour), since 2026-12-20 08:58." } };
    const { document, window } = await open(t, world);
    const tile = (name) => document.querySelector(`#resources-tiles .tile[data-limit="${name}"]`);
    await settled(() => tile("tcp_held"), "the tiles drawn");
    assert.match(tile("tcp_held").textContent, /^Network connections held open2,400 ceiling 3,000Near its ceiling$/);
    assert.match(tile("udp").textContent, /not read/);
    assert.equal(tile("udp").querySelector("meter"), null, "no bar for what was not read");
    assert.match(document.getElementById("resources-card").textContent, /^2\.8 of 10\.0 GBIts turn: indexing Regatta \(harbour\), since/);
    const mark = document.querySelector("#resources-body line.rs-mark");
    world.resources = { ...world.resources, turn: "Its turn: no one." };
    await pageExports(window, "web/common/poll.js").askAgain("resources");
    await settled(() => /no one/.test(document.getElementById("resources-card").textContent), "the turn let go");
    assert.ok(mark.isConnected, "the graphs drawn again for whose turn it is");
    world.resources = { ...world.resources, card: { used_mb: null, total_mb: null } };
    await pageExports(window, "web/common/poll.js").askAgain("resources");
    await settled(() => /^not read/.test(document.getElementById("resources-card").textContent), "a card not read, never 0");
  });

  test("no records yet says why and where they are written, the limits still shown", async (t) => {
    const { document } = await open(t, { resources: "empty" });
    await settled(() => document.querySelector("#resources-body p.none"), "the empty state");
    assert.match(document.getElementById("resources-body").textContent,
                 /No resource records in the last 7 days\. The server writes one a minute while it runs/);
    assert.ok(document.getElementById("resources-body").textContent.includes("C:\\Users\\Wren\\AppData\\Local\\TagPup\\resources."));
    assert.equal(document.getElementById("resources-layers").hidden, true);
    assert.equal(graphs(document).length, 0);
    assert.ok(document.querySelector("#resources-limits tbody tr"));
    assert.match(document.getElementById("resources-looked").textContent, /has written no look/);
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
    assert.match(document.getElementById("resources-status").textContent, /^Not read yet: TagPup is updating\. Asking again at/);
    world.resources = "week";
    click(window, tabOf(document, "now"));
    await new Promise((resolve) => setTimeout(resolve, 20));
    click(window, tabOf(document, "resources"));   // come back to: asked at once
    await settled(() => graphs(document).length === 7, "graphs drawn");
    assert.equal(document.getElementById("resources-status").textContent, "");
  });

  test("a card read only as 0 MB is drawn on a scale, no NaN in its line or its labels", async (t) => {
    const week = structuredClone(SERVED.week);
    for (const peak of Object.values(week.figures.find((each) => each.figure === "card_mb").peaks)) peak.most = 0;
    const world = { resources: week };
    const { document, window } = await open(t, world);
    await settled(() => graphs(document).length === 7, "graphs drawn");
    click(window, reachButton(document, "readings"));
    const card = graphOf(document, "card_mb");
    assert.doesNotMatch(card.innerHTML, /NaN/);
  });
});
