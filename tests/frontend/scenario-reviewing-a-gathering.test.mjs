/**
 * Owner scenario (V53): the owner reviews an event's gathering on the desktop (/<library>/workbench/#gather?id=N;
 * web/workbench/gather*.js; docs/plans/event-gathering.md, F6) over the gathering routes (docs/SPEC_TAGPUP_GUI.md,
 * `/api/gather`). Each card says who sent it, by what, and whether it is out of the window; a near-match stack is drawn
 * together, the larger first, and kept to one; rapid clicks on Approve and Reject end as the last click said, sent one
 * at a time; a reject the server refuses (a candidate placed in the event folder) is said by name; tags and a caption
 * are given before import; an import cut off half way says what happened to each photo; another gathering opened
 * while the first loads shows only its own; two tabs see each other's writes when they read again.
 *
 * The server is a fake holding the gather file's rows, answering as tagpup.services.gatherings does. Fictional names.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, answer } from "./harness.mjs";

afterEach(() => closeAllApps());

const LIBRARY = "harbour";
const at = (id) => `http://localhost:8090/${LIBRARY}/workbench/#gather${id ? `?id=${id}` : ""}`;

function candidate(id, own = {}) {
  return { id, contributor_id: 1, contributor: "Wren Ashby", source: "google_picker", original_name: `IMG_${id}.jpg`,
    kind: "photo", size: 1000 * id, width: 400, height: 300, taken_at: `2026-11-22T1${id % 10}:00:00Z`, out_of_window: false,
    status: "pending", stack: null, duplicate_of: null, duplicate_of_photo_id: null, compressed: false, tags: [], title: null,
    caption: null, imported_photo_id: null, ...own };
}

/** A gather file of `gatherings` {id: {folder_name, rows}} answered as the routes answer; `placed` ids are not moved. */
function gatherServer(gatherings, { placed = new Set(), hold = null } = {}) {
  const server = new FakeServer().on("/api/databases", { databases: [LIBRARY] });
  const idOf = (url) => Number(new URL(url, "http://x").searchParams.get("id"));
  const shown = (id) => {
    const g = gatherings[id];
    const counts = { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0 };
    g.rows.forEach((row) => { counts[row.status] += 1; });
    return { id, folder: g.folder ?? `D:\\Pictures\\${g.folder_name}`, folder_name: g.folder_name, window_start: "2026-11-22T00:00:00Z",
      window_end: "2026-11-23T00:00:00Z", zone: "Europe/London", sources: ["google_picker"], counts, created_at: "2026-11-24T00:00:00Z",
      contributors: [{ id: 1, display_name: "Wren Ashby", person_id: null, source: "google_picker", account_id: 3 },
        { id: 2, display_name: "Ada Warden", person_id: null, source: "drop", account_id: null }], added: [] };
  };
  const later = (url, reply) => {
    const waiting = hold && hold(url);
    return waiting ? waiting.then(() => reply()) : reply();
  };
  server
    .on(/\/api\/gather\/one\?/, (url) => later(url, () => ({ success: true, gathering: shown(idOf(url)), fetching: false })))
    .on(/\/api\/gather\/candidates\?/, (url) => later(url, () => {
      const asked = new URL(url, "http://x").searchParams;
      let rows = gatherings[idOf(url)].rows;
      if (asked.get("status")) rows = rows.filter((row) => row.status === asked.get("status"));
      if (asked.get("out_of_window")) rows = rows.filter((row) => row.out_of_window === (asked.get("out_of_window") === "1"));
      if (asked.get("contributor")) rows = rows.filter((row) => row.contributor_id === Number(asked.get("contributor")));
      if (asked.get("stack")) rows = rows.filter((row) => row.stack === Number(asked.get("stack")));
      return { success: true, candidates: structuredClone(rows), total: rows.length, offset: 0 };
    }))
    .on(/\/api\/gather\/suggestions\?/, (url) => ({ success: true, gathering: idOf(url), suggestions: gatherings[idOf(url)].suggestions || [] }))
    .on(/\/api\/gather\/decide$/, (url, body) => later(url, () => {
      const moved = [];
      for (const id of body.candidates) {
        const row = gatherings[body.id].rows.find((each) => each.id === id);
        if (!row || row.status === "imported" || row.status === body.status || placed.has(id)) continue;
        row.status = body.status;
        moved.push(id);
      }
      return { success: true, changed: moved.length, unchanged: body.candidates.filter((id) => !moved.includes(id)), released: 0 };
    }))
    .on(/\/api\/gather\/describe$/, (url, body) => {
      const row = gatherings[body.id].rows.find((each) => each.id === body.candidate);
      if (row.status !== "pending") {
        return { success: true, changed: 0, skipped: [[`candidate ${row.id}`, "Only a pending candidate's tags, title and caption change: move it back to pending first."]] };
      }
      Object.assign(row, { tags: body.tags, title: body.title || null, caption: body.caption || null });
      return { success: true, changed: 1, skipped: [] };
    })
    .on(/\/api\/gather(\?|$)/, () => ({ success: true, gatherings: Object.keys(gatherings).map((id) => shown(Number(id))) }));
  return server;
}

async function gatherPage(t, server, id = 1) {
  const ctx = await loadApp("workbench", { t, url: at(id), server });
  await flush(ctx.window, 10);
  ctx.card = (cid) => ctx.document.querySelector(`.gather-card[data-candidate="${cid}"]`);
  ctx.press = (cid, act) => click(ctx.window, ctx.card(cid).querySelector(`button[data-act="${act}"]`));
  ctx.tool = (text) => click(ctx.window, [...ctx.document.querySelectorAll(".gather-toolbar button")].find((b) => b.textContent === text));
  ctx.said = () => ctx.document.querySelector(".gather-status-line").textContent;
  ctx.names = () => [...ctx.document.querySelectorAll(".gather-card .gather-name")].map((n) => n.textContent);
  return ctx;
}

const decisions = (server) => server.calls.filter((c) => c.url.endsWith("/api/gather/decide")).map((c) => [c.body.candidates, c.body.status]);

describe("reviewing a gathering on the desktop", () => {
  test("each card says who sent it, by what, out of the window at the end; the filters ask the server", async (t) => {
    const rows = [candidate(1), candidate(2, { contributor_id: 2, contributor: "Ada Warden", source: "drop", kind: "video", compressed: true }),
      candidate(3, { out_of_window: true, taken_at: "2026-11-20T15:00:00Z" })];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } });
    const ctx = await gatherPage(t, server);
    assert.equal(ctx.document.title, "TagPup - Gather");
    assert.equal(ctx.document.querySelector(".gather-page h2").textContent, "Harbour Day");
    assert.deepEqual(ctx.names(), ["IMG_1.jpg", "IMG_2.jpg", "IMG_3.jpg"]);
    assert.match(ctx.card(1).textContent, /From Wren Ashby, by Google Photos/);
    assert.match(ctx.card(2).textContent, /From Ada Warden, by the drop link.*Video · Compressed copy/s);
    assert.ok(ctx.card(3).classList.contains("gather-out"), "dimmed");
    assert.match(ctx.card(3).textContent, /Out of the window/);
    assert.ok(ctx.card(2).querySelector(".gather-no-picture"), "no poster from the server: the kind of file is shown");
    const show = ctx.document.querySelector(".gather-select");
    show.value = "out";
    show.dispatchEvent(new ctx.window.Event("change"));
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.names(), ["IMG_3.jpg"]);
    const from = ctx.document.querySelectorAll(".gather-select")[1];
    show.value = "";
    show.dispatchEvent(new ctx.window.Event("change"));
    from.value = "2";
    from.dispatchEvent(new ctx.window.Event("change"));
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.names(), ["IMG_2.jpg"]);
    assert.match(server.urls().at(-1), /contributor=2/);
  });

  test("rapid clicks on Approve and Reject are sent one at a time, in order, and end as the last click said", async (t) => {
    const rows = [candidate(1)];
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    let first = true;
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } }, {
      hold: (url) => (url.endsWith("/decide") && first ? ((first = false), held) : null) });
    const ctx = await gatherPage(t, server);
    ctx.press(1, "approved");
    await flush(ctx.window, 2);
    assert.match(ctx.card(1).textContent, /Approved, saving/);
    ctx.press(1, "rejected");
    await flush(ctx.window, 2);
    ctx.press(1, "approved");
    ctx.press(1, "approved");
    await flush(ctx.window, 2);
    assert.equal(decisions(server).length, 1, "one decision in flight at a time");
    release();
    await flush(ctx.window, 16);
    assert.deepEqual(decisions(server), [[[1], "approved"], [[1], "rejected"], [[1], "approved"]],
      "the press repeating the status already pressed is not sent");
    assert.equal(rows[0].status, "approved");
    assert.match(ctx.card(1).textContent, /Approved$|Approved[^,]/);
    assert.doesNotMatch(ctx.card(1).textContent, /saving/);
  });

  test("a reject the server refuses (placed in the event folder) is said by name, and the card stays approved", async (t) => {
    const rows = [candidate(1, { status: "approved" }), candidate(2)];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } }, { placed: new Set([1]) });
    const ctx = await gatherPage(t, server);
    click(ctx.window, ctx.card(1));
    click(ctx.window, ctx.card(2));
    ctx.tool("Reject");
    await flush(ctx.window, 16);
    assert.deepEqual(decisions(server), [[[1, 2], "rejected"]]);
    assert.match(ctx.said(), /Not moved: IMG_1\.jpg\. An imported one, or one whose import has begun, keeps its place\./);
    assert.match(ctx.card(1).querySelector(".gather-status").textContent, /^Approved$/);
    assert.match(ctx.card(2).querySelector(".gather-status").textContent, /^Rejected$/);
  });

  test("a near-match stack is drawn together, the larger first, and kept to one: the others rejected before it is approved", async (t) => {
    const rows = [candidate(1, { stack: 3, width: 200, height: 150 }), candidate(2), candidate(3, { stack: 3, width: 4000, height: 3000 }),
      candidate(4, { stack: 3, status: "approved", width: 800, height: 600 })];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } });
    const ctx = await gatherPage(t, server);
    const stack = ctx.document.querySelector(".gather-stack");
    assert.deepEqual([...stack.querySelectorAll(".gather-name")].map((n) => n.textContent), ["IMG_3.jpg", "IMG_4.jpg", "IMG_1.jpg"]);
    assert.match(stack.textContent, /Near matches: 3/);
    assert.equal(ctx.card(2).querySelector('[data-act="keep"]'), null, "a photo in no stack offers no Keep");
    ctx.press(1, "keep");
    await flush(ctx.window, 16);
    assert.deepEqual(decisions(server), [[[3, 4], "rejected"], [[1], "approved"]]);
    assert.deepEqual(rows.map((row) => row.status), ["approved", "pending", "rejected", "rejected"]);
  });

  test("tags, a title and a caption are given while pending; one the server refuses is said as it says it", async (t) => {
    const rows = [candidate(1), candidate(2, { status: "approved" }), candidate(3, { status: "rejected" })];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } });
    const ctx = await gatherPage(t, server);
    click(ctx.window, ctx.card(1));
    await flush(ctx.window, 2);
    const details = ctx.document.querySelector(".gather-details");
    details.querySelector(".gather-tags").value = "Events/Harbour Day\n\nPeople/Wren Ashby";
    details.querySelector(".gather-tags").dispatchEvent(new ctx.window.Event("input"));
    details.querySelector(".gather-caption").value = "Out past the wall";
    click(ctx.window, details.querySelector(".gather-save"));
    await flush(ctx.window, 10);
    assert.deepEqual(server.lastBody("/api/gather/describe"), { id: 1, candidate: 1, tags: ["Events/Harbour Day", "People/Wren Ashby"], title: "", caption: "Out past the wall" });
    assert.deepEqual(rows[0].tags, ["Events/Harbour Day", "People/Wren Ashby"]);
    assert.match(ctx.said(), /Saved the tags, title and caption of IMG_1\.jpg/);
    click(ctx.window, ctx.card(2));
    await flush(ctx.window, 2);
    click(ctx.window, ctx.document.querySelector(".gather-details .gather-save"));
    await flush(ctx.window, 10);
    assert.match(ctx.said(), /Only a pending candidate's tags/, "the server's refusal, as it says it");
    click(ctx.window, ctx.card(3));
    await flush(ctx.window, 2);
    assert.equal(ctx.document.querySelector(".gather-details .gather-save"), null, "a rejected one offers no editor");
  });

  test("an import cut off half way says what happened to each photo, and that Import again carries on", async (t) => {
    const rows = [candidate(1, { status: "approved" }), candidate(2, { status: "approved" }), candidate(3, { status: "approved" })];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } });
    let refuse = true;
    server.first(/\/api\/gather\/import$/, () => {
      if (refuse) {
        refuse = false;
        return answer(409, { success: false, error: "The folder is being indexed: import again once it is done." });
      }
      rows[0].status = "imported";
      return { success: true, changed: 1, imported: { 1: 50 }, not_imported: [2, 3], files_written: 1,
        skipped: [], errors: [["candidate 2", "Its share stopped answering: the import stopped here."], ["candidate 3", "Not copied: the import stopped."]], indexing: true };
    });
    const ctx = await gatherPage(t, server);
    const importButton = () => ctx.document.querySelector(".gather-import");
    assert.equal(importButton().textContent, "Import 3 approved");
    click(ctx.window, importButton());
    await flush(ctx.window, 10);
    assert.equal(ctx.said(), "The folder is being indexed: import again once it is done.");
    click(ctx.window, importButton());
    click(ctx.window, importButton());
    await flush(ctx.window, 10);
    assert.equal(server.calls.filter((c) => c.url.endsWith("/api/gather/import")).length, 2, "a second press while one is sent posts nothing");
    const results = ctx.document.querySelector(".gather-results").textContent;
    assert.match(results, /Imported 1\. 2 left approved: Import again carries on where it stopped\. The folder is being indexed\./);
    assert.match(results, /IMG_1\.jpg: imported/);
    assert.match(results, /IMG_2\.jpg: not imported: Its share stopped answering/);
    assert.match(results, /IMG_3\.jpg: not imported: Not copied/);
    assert.equal(importButton().textContent, "Import 2 approved", "the gathering read again");
  });

  test("the out-of-window shots' suggested folders are shown, and Select these selects them", async (t) => {
    const rows = [candidate(1), candidate(7, { out_of_window: true }), candidate(8, { out_of_window: true })];
    const suggestions = [{ first: "2026-11-20T14:10:00Z", last: "2026-11-20T17:40:00Z", candidates: [7, 8], photos: 2, videos: 0, people: 2,
      folder: null, folder_name: null, sentence: "Nov 20, 2:10 to 5:40 PM: 2 photos, from 2 people. Create folder?" }];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows, suggestions } });
    const ctx = await gatherPage(t, server);
    const offered = ctx.document.querySelector(".gather-suggestion");
    assert.match(offered.textContent, /Nov 20, 2:10 to 5:40 PM: 2 photos, from 2 people\. Create folder\?/);
    click(ctx.window, [...offered.querySelectorAll("button")].find((b) => b.textContent === "Select these 2"));
    await flush(ctx.window, 2);
    assert.deepEqual([...ctx.document.querySelectorAll(".gather-selected")].map((c) => c.dataset.candidate), ["7", "8"]);
  });

  test("another gathering opened while the first loads shows only its own", async (t) => {
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows: [candidate(1)] }, 2: { folder_name: "Orchard Party", rows: [candidate(9)] } },
      { hold: (url) => (/candidates\?id=1\b/.test(url) ? held : null) });
    const ctx = await loadApp("workbench", { t, url: at(1), server });
    await flush(ctx.window, 6);
    ctx.window.location.hash = "#gather?id=2";
    await flush(ctx.window, 10);
    release();
    await flush(ctx.window, 10);
    assert.equal(ctx.document.querySelector(".gather-page h2").textContent, "Orchard Party");
    assert.deepEqual([...ctx.document.querySelectorAll(".gather-card .gather-name")].map((n) => n.textContent), ["IMG_9.jpg"]);
  });

  test("two tabs: one imports, the other's reject of that photo is said, and its read shows it imported", async (t) => {
    const rows = [candidate(1, { status: "approved" })];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } });
    server.first(/\/api\/gather\/import$/, () => {
      rows[0].status = "imported";
      return { success: true, changed: 1, imported: { 1: 50 }, not_imported: [], files_written: 1, skipped: [], errors: [], indexing: true };
    });
    const one = await gatherPage(t, server);
    const two = await gatherPage(t, server);
    click(one.window, one.document.querySelector(".gather-import"));
    await flush(one.window, 10);
    two.press(1, "rejected");
    await flush(two.window, 16);
    assert.match(two.said(), /Not moved: IMG_1\.jpg/);
    assert.match(two.card(1).querySelector(".gather-status").textContent, /^Imported$/);
    assert.equal(two.card(1).querySelector("button[data-act]"), null, "an imported one offers no decision");
  });

  test("#gather lists the library's gatherings, each opening its queue", async (t) => {
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows: [candidate(1)] } });
    const ctx = await loadApp("workbench", { t, url: at(0), server });
    await flush(ctx.window, 8);
    const link = ctx.document.querySelector(".gather-list a");
    assert.equal(link.textContent, "Harbour Day");
    assert.equal(link.getAttribute("href"), "#gather?id=1");
    assert.match(ctx.document.querySelector(".gather-list").textContent, /1 pending/);
  });
});
