/**
 * Owner scenario (V57): the owner reviews a Takeout backfill of years a month at a time in the Gather view
 * (web/workbench/gather-months.js; docs/plans/event-gathering.md, T2), over GET /api/gather/months and the queue's
 * `taken_from`, `taken_before` and `undated` (docs/SPEC_TAGPUP_GUI.md). The months are listed by year with how many each
 * holds, the undated apart; a month opened asks its candidates a page at a time and offers only the suggested folders of
 * its days; Next and Previous go month by month, the selection cleared; the month's pending are selected, loaded or
 * not, and approved; a month switched while a page of the first loads shows only the second; a finished gathering keeps
 * its months to look at with nothing to select.
 *
 * The months reply is the real route's (gather_month_replies.json, made by
 * tests/test_a_backfill_reviewed_month_by_month.py); the fake counts its rows into those months. Fictional names.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { loadApp, FakeServer, flush, click, closeAllApps } from "./harness.mjs";

const REPLY = JSON.parse(fs.readFileSync(new URL("./fixtures/gather_month_replies.json", import.meta.url), "utf8")).months;

afterEach(() => closeAllApps());

const AT = "http://localhost:8090/harbour/workbench/#gather?id=1";

function candidate(id, taken_at, own = {}) {
  return { id, contributor_id: 1, contributor: "Wren Ashby", source: "takeout", original_name: `IMG_${id}.jpg`, kind: "photo",
    size: 1000, width: 400, height: 300, taken_at, out_of_window: false, status: "pending", stack: null, duplicate_of: null,
    duplicate_of_photo_id: null, compressed: false, tags: [], title: null, caption: null, imported_photo_id: null, ...own };
}

/** The rows the fixture's months were counted from: two in December 2018 (one late on New Year's Eve), January, March, one undated. */
const rowsOf = () => [candidate(1, "2018-12-24T18:00:00Z"), candidate(2, "2019-01-01T05:30:00Z"), candidate(3, "2019-01-02T18:00:00Z"),
  candidate(4, "2019-03-09T18:00:00Z"), candidate(5, null)];

/** {status: how many} of `rows`. */
function countsOf(rows) {
  const made = { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0 };
  rows.forEach((row) => { made[row.status] += 1; });
  return made;
}

/** The fixture's months with `rows` counted into them, as the route counts them. */
function monthsOf(rows) {
  const counts = (found) => {
    const made = { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0 };
    found.forEach((row) => { made[row.status] += 1; });
    return { total: found.length, counts: made };
  };
  const months = REPLY.months.map((month) => ({ ...month,
    ...counts(rows.filter((row) => row.taken_at && row.taken_at >= month.from && row.taken_at < month.before)) }));
  return { ...REPLY, months, undated: counts(rows.filter((row) => !row.taken_at)) };
}

function read(rows, asked) {
  let found = rows;
  if (asked.get("status")) found = found.filter((row) => row.status === asked.get("status"));
  if (asked.get("undated")) found = found.filter((row) => !row.taken_at);
  if (asked.get("taken_from")) found = found.filter((row) => row.taken_at && row.taken_at >= asked.get("taken_from"));
  if (asked.get("taken_before")) found = found.filter((row) => row.taken_at && row.taken_at < asked.get("taken_before"));
  const offset = Number(asked.get("offset") || 0);
  const limit = Math.min(Number(asked.get("limit") || 200), 1000);
  return { success: true, candidates: structuredClone(found.slice(offset, offset + limit)), total: found.length, offset };
}

/** A backfill of `rows`; `hold(asked)` a promise a candidates reply waits for, or null. */
function backfillServer(rows, { finished = false, hold = () => null } = {}) {
  const server = new FakeServer().on("/api/databases", { databases: ["harbour"] })
    .on("/api/folder/indexed", { success: true, folders: [] });   // Create folder's place offers the library's folders
  const gathering = () => ({ id: 1, folder: null, folder_name: null, window_start: "2017-01-01T06:00:00Z", window_end: "2020-01-01T06:00:00Z",
    zone: "America/Chicago", sources: ["takeout"], counts: countsOf(rows), created_at: "2026-12-18T00:00:00Z",
    finished_at: finished ? "2026-12-18T01:00:00Z" : null, contributors: [{ id: 1, display_name: "Wren Ashby", person_id: null, source: "takeout", account_id: null }], added: [] });
  const suggestions = [
    { first: "2018-12-24T18:00:00Z", last: "2019-01-01T05:30:00Z", candidates: [1, 2], photos: 2, videos: 0, people: 1, sentence: "Dec 24, 2018: the holidays. Add to Holidays?", folder: "D:\\Pictures\\Holidays", folder_name: "Holidays" },
    { first: "2019-03-09T18:00:00Z", last: "2019-03-09T18:00:00Z", candidates: [4], photos: 1, videos: 0, people: 1, folder: null, folder_name: null, sentence: "Mar 9, 2019: a walk. Create folder?" }];
  server
    .on(/\/api\/gather\/one\?/, () => ({ success: true, gathering: gathering(), fetching: false }))
    .on(/\/api\/gather\/months\?/, () => ({ success: true, ...structuredClone(monthsOf(rows)) }))
    .on(/\/api\/gather\/candidates\?/, (url) => {
      const asked = new URL(url, "http://x").searchParams;
      const waiting = hold(asked);
      return waiting ? waiting.then(() => read(rows, asked)) : read(rows, asked);
    })
    .on(/\/api\/gather\/suggestions\?/, () => ({ success: true, gathering: 1, suggestions }))
    .on(/\/api\/gather\/decide$/, (url, body) => {
      const moved = body.candidates.filter((id) => {
        const row = rows.find((each) => each.id === id);
        if (!row || row.status === body.status) return false;
        row.status = body.status;
        return true;
      });
      return { success: true, changed: moved.length, unchanged: body.candidates.filter((id) => !moved.includes(id)) };
    });
  return server;
}

async function backfillPage(t, server) {
  const ctx = await loadApp("workbench", { t, url: AT, server });
  await flush(ctx.window, 10);
  const doc = ctx.document;
  ctx.months = () => [...doc.querySelectorAll(".gather-months .gather-month")].map((b) => b.textContent);
  ctx.month = (key) => click(ctx.window, doc.querySelector(`.gather-month[data-month="${key}"]`));
  ctx.button = (start) => click(ctx.window, [...doc.querySelectorAll(".gather-months button")].find((b) => b.textContent.startsWith(start)));
  ctx.ids = () => [...doc.querySelectorAll(".gather-card")].map((c) => Number(c.dataset.candidate));
  ctx.suggested = () => [...doc.querySelectorAll(".gather-suggestion span")].map((s) => s.textContent);
  ctx.asked = () => server.calls.filter((c) => c.url.includes("/api/gather/candidates?")).map((c) => new URL(c.url, "http://x").searchParams);
  return ctx;
}

describe("reviewing a backfill month by month", () => {
  test("the months by year with how many each holds; a month opened asks only its own, Next goes on, its folders alone", async (t) => {
    const ctx = await backfillPage(t, backfillServer(rowsOf()));
    assert.deepEqual(ctx.months(), ["Dec 2", "Jan 1", "Mar 1", "Undated 1"]);
    assert.deepEqual([...ctx.document.querySelectorAll(".gather-year-label")].map((s) => s.textContent), ["2018", "2019", ""]);
    assert.deepEqual(ctx.ids(), [1, 2, 3, 4, 5], "every month until one is opened");
    ctx.month("2018-12");
    await flush(ctx.window, 10);
    const asked = ctx.asked().at(-1);
    assert.deepEqual([asked.get("taken_from"), asked.get("taken_before")], ["2018-12-01T06:00:00Z", "2019-01-01T06:00:00Z"]);
    assert.deepEqual(ctx.ids(), [1, 2], "the shot late on New Year's Eve in Chicago is December's");
    assert.deepEqual(ctx.suggested(), ["Dec 24, 2018: the holidays. Add to Holidays?"]);
    assert.match(ctx.document.querySelector(".gather-month-open").textContent, /Dec 2018.*2 in all, 2 pending/);
    const selected = () => ctx.document.querySelector(".gather-card[data-candidate=\"1\"]").getAttribute("aria-selected");
    click(ctx.window, ctx.document.querySelector(".gather-card[data-candidate=\"1\"]"));
    await flush(ctx.window, 5);
    assert.equal(selected(), "true");
    ctx.button("Next: Jan 2019");
    await flush(ctx.window, 10);
    assert.deepEqual(ctx.ids(), [3]);
    ctx.button("Previous: Dec 2018");
    await flush(ctx.window, 10);
    assert.equal(selected(), "false", "the selection cleared by another month");
    ctx.button("Next: Jan 2019");
    ctx.button("Next: Mar 2019");
    ctx.button("Next: Undated");
    await flush(ctx.window, 10);
    assert.equal(ctx.asked().at(-1).get("undated"), "1");
    assert.deepEqual(ctx.ids(), [5]);
    assert.deepEqual(ctx.suggested(), [], "the undated are never clustered");
    ctx.button("All months");
    await flush(ctx.window, 10);
    assert.deepEqual(ctx.ids(), [1, 2, 3, 4, 5]);
  });

  test("the month's pending selected, loaded or not, and approved; the months read again say so", async (t) => {
    const rows = rowsOf();
    for (let id = 6; id < 1300; id += 1) rows.push(candidate(id, `2018-12-${String(1 + (id % 27)).padStart(2, "0")}T18:00:00Z`));
    const server = backfillServer(rows);
    const ctx = await backfillPage(t, server);
    ctx.month("2018-12");
    await flush(ctx.window, 10);
    assert.equal(ctx.ids().length, 200, "a page of the month, not the month whole");
    ctx.button("Select the month's 1,296 pending");
    await flush(ctx.window, 20);
    const reads = ctx.asked().filter((q) => q.get("status") === "pending");
    assert.deepEqual(reads.map((q) => [q.get("offset"), q.get("limit")]), [["0", "1000"], ["1000", "1000"]], "the route's most a read");
    assert.match(ctx.document.querySelector(".gather-status-line").textContent, /1296 selected/);
    click(ctx.window, [...ctx.document.querySelectorAll(".gather-deciding button")].find((b) => b.textContent === "Approve"));
    await flush(ctx.window, 20);
    const sent = server.calls.filter((c) => c.url.endsWith("/api/gather/decide")).map((c) => c.body);
    assert.equal(sent.length, 1);
    assert.equal(sent[0].candidates.length, 1296);
    assert.ok(!sent[0].candidates.includes(3), "nothing of another month");
    assert.match(ctx.document.querySelector(".gather-month-open").textContent, /1,296 in all, 0 pending/);
    assert.equal(ctx.document.querySelector(".gather-month[data-month=\"2018-12\"]").classList.contains("gather-month-done"), true);
  });

  test("a month switched while a page of the first loads shows only the second", async (t) => {
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const hold = (asked) => (asked.get("taken_from") === "2018-12-01T06:00:00Z" ? held : null);
    const ctx = await backfillPage(t, backfillServer(rowsOf(), { hold }));
    ctx.month("2018-12");
    await flush(ctx.window, 5);
    ctx.month("2019-03");
    await flush(ctx.window, 10);
    assert.deepEqual(ctx.ids(), [4]);
    release();
    await flush(ctx.window, 10);
    assert.deepEqual(ctx.ids(), [4], "December's late page dropped");
    assert.equal(ctx.document.querySelector(".gather-month[aria-pressed=\"true\"]").dataset.month, "2019-03");
  });

  test("a folder picked from a month's suggestions is forgotten by the next month; the Import line says it is every month's", async (t) => {
    const rows = rowsOf();
    rows[0].status = "approved";
    rows[3].status = "approved";
    const server = backfillServer(rows);
    const ctx = await backfillPage(t, server);
    const into = () => ctx.document.querySelector(".gather-into").textContent;
    ctx.month("2018-12");
    await flush(ctx.window, 10);
    click(ctx.window, [...ctx.document.querySelectorAll(".gather-suggestion button")].find((b) => b.textContent === "Import into this folder"));
    await flush(ctx.window, 5);
    assert.match(into(), /Into D:\\Pictures\\Holidays\. 1 of them is of other months than Dec 2018: Import takes every month's approved\./);
    ctx.button("Next: Jan 2019");
    await flush(ctx.window, 10);
    assert.match(into(), /A backfill: pick its folder from the suggested folders\. 2 of them are of other months than Jan 2019/);
    click(ctx.window, ctx.document.querySelector(".gather-import"));
    await flush(ctx.window, 10);
    assert.equal(server.calls.filter((c) => c.url.endsWith("/api/gather/import")).length, 0, "nothing imported into December's folder");
    assert.match(ctx.document.querySelector(".gather-status-line").textContent, /Pick the folder this backfill is imported into/);
  });

  test("a finished gathering keeps its months to look at, with nothing to select", async (t) => {
    const ctx = await backfillPage(t, backfillServer(rowsOf(), { finished: true }));
    ctx.month("2018-12");
    await flush(ctx.window, 10);
    assert.deepEqual(ctx.ids(), [1, 2]);
    const buttons = [...ctx.document.querySelectorAll(".gather-month-open button")].map((b) => b.textContent);
    assert.ok(!buttons.some((text) => text.startsWith("Select")), buttons.join(", "));
  });
});
