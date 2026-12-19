/**
 * Owner scenario (V53): the owner reviews an event's gathering on the desktop (/<library>/workbench/#gather?id=N;
 * web/workbench/gather*.js; docs/plans/event-gathering.md, F6) over the gathering routes (docs/SPEC_TAGPUP_GUI.md,
 * `/api/gather`). Each card says who sent it, by what, and whether it is out of the window; a near-match stack is drawn
 * together, the larger first, and kept to one; rapid clicks on Approve and Reject end as the last click said, sent one
 * at a time; a reject the server refuses (a candidate placed in the event folder) is said by name; tags and a caption
 * are given before import; an import cut off half way says what happened to each photo; another gathering opened
 * while the first loads shows only its own; two tabs see each other's writes when they read again. Each card shows its
 * picture by the candidate's id, a video's poster being made said and asked for again, and the details play a video
 * through a decision; each source says its state and why it stopped, Fetch again goes on and the gathering is read
 * while it is fetched; Finish asks first, says the server's refusal, then the files and bytes let go. A finished
 * gathering is listed apart and opened read-only; one finished in another tab mid-review says so at the refusal.
 *
 * The server is a fake holding the gather file's rows, answering as tagpup.services.gatherings does: its write replies
 * are the real routes' shapes (write-replies.mjs, gather_replies.json). Fictional names.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { loadApp, FakeServer, flush, click, closeAllApps, answer, testClock, advance, answerDialogs } from "./harness.mjs";

/** The keys of the reads the real routes answer (gather_replies.json, read_keys; tests/test_a_gathering_fetched_reviewed_and_imported.py). */
const READ_KEYS = JSON.parse(fs.readFileSync(new URL("./fixtures/gather_replies.json", import.meta.url), "utf8")).read_keys;
/** Create folder's replies as the real route made them (tests/test_an_event_gathered_from_every_source.py). */
const NEW_FOLDER = JSON.parse(fs.readFileSync(new URL("./fixtures/gather_new_folder_replies.json", import.meta.url), "utf8"));

afterEach(() => closeAllApps());

const LIBRARY = "harbour";
const at = (id) => `http://localhost:8090/${LIBRARY}/workbench/#gather${id ? `?id=${id}` : ""}`;

function candidate(id, own = {}) {
  return { id, contributor_id: 1, contributor: "Wren Ashby", source: "google_picker", original_name: `IMG_${id}.jpg`,
    kind: "photo", size: 1000 * id, width: 400, height: 300, taken_at: `2026-11-22T1${id % 10}:00:00Z`, out_of_window: false,
    status: "pending", stack: null, duplicate_of: null, duplicate_of_photo_id: null, compressed: false, tags: [], title: null,
    caption: null, imported_photo_id: null, late: false, ...own };
}

/** A source of a gathering (the contract's Source), as GET /api/gather/one's `added` holds it. */
function source(own = {}) {
  return { source: "google_picker", account_id: 3, state: "waiting", said: null, fetched: 0, seen: 0, failed: 0,
    updated_at: "2026-11-24T00:00:00Z", folder: null, folder_name: null, ...own };
}

/** The gathering `id` of the gather file's `g` as GET /api/gather/one answers it. */
function gatheringOf(id, g) {
  const counts = { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0 };
  g.rows.forEach((row) => { counts[row.status] += 1; });
  return { id, folder: "folder" in g ? g.folder : `D:\\Pictures\\${g.folder_name}`, folder_name: g.folder_name, window_start: "2026-11-22T00:00:00Z",
    window_end: "2026-11-23T00:00:00Z", zone: "Europe/London", sources: ["google_picker"], counts, created_at: "2026-11-24T00:00:00Z",
    contributors: [{ id: 1, display_name: "Wren Ashby", person_id: null, source: "google_picker", account_id: 3 },
      { id: 2, display_name: "Ada Warden", person_id: null, source: "drop", account_id: null }], added: g.added || [],
    finished_at: g.finished_at || null, cancelled_at: g.cancelled_at || null, planned: g.planned || null,
    open: g.open ?? !g.finished_at };
}

/** GET /api/gather/candidates of `rows` as `asked` (URLSearchParams) filters and pages them; the route gives at most 1000. */
function candidatesRead(rows, asked) {
  let found = rows;
  if (asked.get("status")) found = found.filter((row) => row.status === asked.get("status"));
  if (asked.get("out_of_window")) found = found.filter((row) => row.out_of_window === (asked.get("out_of_window") === "1"));
  if (asked.get("contributor")) found = found.filter((row) => row.contributor_id === Number(asked.get("contributor")));
  if (asked.get("stack")) found = found.filter((row) => row.stack === Number(asked.get("stack")));
  const offset = Number(asked.get("offset") || 0);
  const limit = Math.min(Number(asked.get("limit") || 200), 1000);
  return { success: true, candidates: structuredClone(found.slice(offset, offset + limit)), total: found.length, offset };
}

/**
 * A gather file of `gatherings` {id: {folder_name, rows}} answered as the routes answer; `placed` ids are not moved;
 * `hold(url)`, a promise the reply waits for (made when it is let go); `instead(url, body)`, a reply (or a promise of
 * one) given instead of the route's, or null for the route's.
 */
function gatherServer(gatherings, { placed = new Set(), hold = null, instead = () => null } = {}) {
  const server = new FakeServer().on("/api/databases", { databases: [LIBRARY] })
    .on("/api/folder/indexed", { success: true, folders: [] });
  const idOf = (url) => Number(new URL(url, "http://x").searchParams.get("id"));
  const shown = (id) => gatheringOf(id, gatherings[id]);
  const later = (url, reply, body = null) => {
    const other = instead(url, body);
    if (other) return other;
    const waiting = hold && hold(url);
    return waiting ? waiting.then(() => reply()) : reply();
  };
  server
    .on(/\/api\/gather\/one\?/, (url) => later(url, () => ({ success: true, gathering: shown(idOf(url)), fetching: Boolean(gatherings[idOf(url)].fetching) })))
    .on(/\/api\/gather\/candidates\?/, (url) => later(url, () => candidatesRead(gatherings[idOf(url)].rows, new URL(url, "http://x").searchParams)))
    .on(/\/api\/gather\/suggestions\?/, (url) => ({ success: true, gathering: idOf(url), suggestions: gatherings[idOf(url)].suggestions || [] }))
    .on(/\/api\/gather\/decide$/, (url, body) => later(url, () => {
      const moved = [];
      for (const id of body.candidates) {
        const row = gatherings[body.id].rows.find((each) => each.id === id);
        if (!row || row.status === "imported" || row.status === body.status || placed.has(id)) continue;
        row.status = body.status;
        moved.push(id);
      }
      return { success: true, changed: moved.length, unchanged: body.candidates.filter((id) => !moved.includes(id)) };
    }, body))
    .on(/\/api\/gather\/describe$/, (url, body) => later(url, () => {
      const row = gatherings[body.id].rows.find((each) => each.id === body.candidate);
      if (!(row.status === "pending" || (row.status === "approved" && !placed.has(row.id)))) {
        return { success: true, changed: 0, skipped: [[`candidate ${row.id}`, "This candidate's tags, title and caption no longer change: only a pending one, or an approved one not yet being imported, does."]] };
      }
      Object.assign(row, { tags: body.tags, title: body.title || null, caption: body.caption || null });
      return { success: true, changed: 1, skipped: [] };
    }, body))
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
  test("the fake answers the reads with the real routes' keys, and pages the queue as the route does", () => {
    const keys = (made) => Object.keys(made).sort();
    const g = { folder_name: "Harbour Day", rows: [1, 2, 3].map((id) => candidate(id)), added: [source()] };
    const one = { success: true, gathering: gatheringOf(1, g), fetching: false };
    assert.deepEqual(keys(one), READ_KEYS.one);
    assert.deepEqual(keys(one.gathering), READ_KEYS.gathering);
    assert.deepEqual(keys(one.gathering.contributors[0]), READ_KEYS.contributor);
    assert.deepEqual(keys(source()), READ_KEYS.source);
    const read = candidatesRead(g.rows, new URLSearchParams({ offset: 1, limit: 1 }));
    assert.deepEqual(keys(read), READ_KEYS.candidates);
    assert.deepEqual(keys(read.candidates[0]), READ_KEYS.candidate);
    assert.deepEqual([read.candidates.map((each) => each.id), read.total, read.offset], [[2], 3, 1]);
  });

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
    assert.match(ctx.card(1).querySelector("img.gather-picture").getAttribute("src"), /api\/gather\/picture\?candidate=1&view=thumb$/);
    assert.ok(ctx.card(2).querySelector(".gather-play"), "a video's poster is marked a video");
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

  test("the focus stays on the card and the button it was on while the queue is drawn again", async (t) => {
    const rows = [candidate(1), candidate(2)];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } });
    const ctx = await gatherPage(t, server);
    const approve = () => ctx.card(2).querySelector('button[data-act="approved"]');
    approve().focus();
    click(ctx.window, approve());
    await flush(ctx.window, 16);
    assert.equal(rows[1].status, "approved");
    assert.equal(ctx.document.activeElement, approve(), "on the same card's Approve, drawn again");
    ctx.card(1).focus();
    ctx.press(2, "rejected");
    await flush(ctx.window, 16);
    assert.equal(ctx.document.activeElement, ctx.card(1), "on the card it was on");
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

  test("a near-match stack is drawn together, the larger first, and kept to one: it approved, then the others rejected", async (t) => {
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
    assert.deepEqual(decisions(server), [[[1], "approved"], [[3, 4], "rejected"]]);
    assert.deepEqual(rows.map((row) => row.status), ["approved", "pending", "rejected", "rejected"]);
  });

  test("Keep this one refused half way: a refused approve sends no reject; a refused reject stops the act and is left said", async (t) => {
    const rows = [candidate(1, { stack: 1, status: "approved", width: 800, height: 600 }), candidate(2, { stack: 1 })];
    const BUSY = "The gather file was busy.";
    let refuse = "approved";
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } },
      { instead: (url, body) => (body && body.status === refuse ? ((refuse = null), answer(500, { success: false, error: BUSY })) : null) });
    const ctx = await gatherPage(t, server);
    ctx.press(2, "keep");
    await flush(ctx.window, 30);
    assert.deepEqual(decisions(server), [[[2], "approved"]], "the approve refused: the others are not rejected");
    assert.deepEqual(rows.map((row) => row.status), ["approved", "pending"]);
    assert.equal(ctx.said(), BUSY);
    refuse = "rejected";
    ctx.press(2, "keep");
    await flush(ctx.window, 30);
    assert.deepEqual(decisions(server).slice(1), [[[2], "approved"], [[1], "rejected"]], "the kept one first, the reject once it was taken");
    assert.deepEqual(rows.map((row) => row.status), ["approved", "approved"]);
    assert.equal(ctx.said(), BUSY, "the refused part is said, and stays said once the queue is read again");
  });

  test("a refused decision stays said over the success of a press made before it was shown; a press after it says its own", async (t) => {
    const rows = [candidate(1), candidate(2)];
    const BUSY = "The gather file was busy.";
    let refuse = true;
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } },
      { instead: (url) => (url.endsWith("/decide") && refuse ? ((refuse = false), answer(500, { success: false, error: BUSY })) : null) });
    const ctx = await gatherPage(t, server);
    ctx.press(1, "approved");
    ctx.press(2, "rejected");
    await flush(ctx.window, 30);
    assert.deepEqual(decisions(server), [[[1], "approved"], [[2], "rejected"]]);
    assert.equal(ctx.said(), BUSY, "the reject pressed before the refusal was shown does not say over it");
    ctx.press(1, "approved");
    await flush(ctx.window, 30);
    assert.equal(ctx.said(), "1 approved.");
  });

  test("tags, a title and a caption are given while pending; one the server refuses is said as it says it", async (t) => {
    const rows = [candidate(1), candidate(2, { status: "approved" }), candidate(3, { status: "rejected" })];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } }, { placed: new Set([2]) });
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
    assert.match(ctx.said(), /no longer change: only a pending one, or an approved one not yet being imported/,
      "an approved one its import has placed: the server's refusal, as it says it");
    click(ctx.window, ctx.card(3));
    await flush(ctx.window, 2);
    assert.equal(ctx.document.querySelector(".gather-details .gather-save"), null, "a rejected one offers no editor");
  });

  test("tags typed and not saved: another photo opened asks first; text typed while a save is sent stays unsaved", async (t) => {
    const rows = [candidate(1), candidate(2)];
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } }, { hold: (url) => (url.endsWith("/describe") ? gate : null) });
    const ctx = await gatherPage(t, server);
    const asked = answerDialogs(ctx, false);
    const tags = () => ctx.document.querySelector(".gather-details .gather-tags");
    const type = (text) => {
      tags().value = text;
      tags().dispatchEvent(new ctx.window.Event("input"));
    };
    click(ctx.window, ctx.card(1));
    await flush(ctx.window, 2);
    type("Events/Harbour Day");
    click(ctx.window, ctx.card(2));
    await flush(ctx.window, 4);
    assert.match(asked.asked[0].message, /without saving the tags, title and caption typed/);
    assert.equal(ctx.document.querySelector(".gather-details h3").textContent, "IMG_1.jpg", "stayed: the typed text kept");
    assert.equal(tags().value, "Events/Harbour Day");
    click(ctx.window, ctx.document.querySelector(".gather-details .gather-save"));
    await flush(ctx.window, 2);
    type("Events/Harbour Day\nPeople/Wren Ashby");
    release();
    await flush(ctx.window, 16);
    assert.deepEqual(rows[0].tags, ["Events/Harbour Day"]);
    assert.equal(tags().value, "Events/Harbour Day\nPeople/Wren Ashby", "typed after the save was sent: kept, still not saved");
    asked.answer = true;
    click(ctx.window, ctx.card(2));
    await flush(ctx.window, 4);
    assert.equal(asked.asked.length, 2, "asked again: still not saved");
    assert.equal(ctx.document.querySelector(".gather-details h3").textContent, "IMG_2.jpg");
  });

  test("tags typed in a gathering finished in another tab turn read-only, kept to be copied", async (t) => {
    const g = { folder_name: "Harbour Day", rows: [candidate(1), candidate(2)] };
    const server = gatherServer({ 1: g }, { instead: (url, body) => (body && url.endsWith("/decide") && g.finished_at
      ? answer(400, { success: false, error: "This gathering is finished: its held files were let go." }) : null) });
    const ctx = await gatherPage(t, server);
    click(ctx.window, ctx.card(1));
    await flush(ctx.window, 2);
    const tags = ctx.document.querySelector(".gather-details .gather-tags");
    tags.value = "Events/Harbour Day";
    tags.dispatchEvent(new ctx.window.Event("input"));
    g.finished_at = "2026-11-25T11:00:00Z";
    ctx.press(2, "approved");
    await flush(ctx.window, 16);
    const shown = ctx.document.querySelector(".gather-details .gather-tags");
    assert.equal(shown.value, "Events/Harbour Day");
    assert.ok(shown.readOnly, "read-only");
    assert.equal(ctx.document.querySelector(".gather-details .gather-save"), null, "nothing to save it to");
    assert.match(ctx.document.querySelector(".gather-details").textContent, /finished elsewhere: what is typed here is not saved/);
  });

  test("an import that finds the event folder gone offers Choose the folder, and the import lands in the folder chosen", async (t) => {
    const rows = [candidate(1, { status: "approved" })];
    const g = { folder_name: "Harbour Day", rows };
    const server = gatherServer({ 1: g });
    server.first("/api/folder/indexed", () => ({ success: true, folders: [{ path: "D:\\Pictures\\Harbour Day (old)", own_photos: 3 }] }));
    const gone = "The event folder is not where it was: it may have been renamed or moved outside TagPup. Choose the folder where it is now, then import.";
    server.first(/\/api\/gather\/import$/, (_url, body) => (body && g.folder === "D:\\Pictures\\Harbour Day (old)"
      ? (rows[0].status = "imported", { success: true, changed: 1, imported: { 1: 50 }, not_imported: [], files_written: 1, skipped: [], errors: [], indexing: true })
      : answer(400, { success: false, error: gone, folder_gone: true })));
    let pointing = 0;
    server.first(/\/api\/gather\/folder$/, (_url, body) => {
      pointing += 1;
      g.folder = body.folder;
      g.folder_name = "Harbour Day (old)";
      return { success: true, changed: 1, gathering: gatheringOf(1, g) };
    });
    const ctx = await gatherPage(t, server);
    const chooser = () => ctx.document.querySelector(".gather-choose-folder");
    assert.equal(chooser(), null, "nothing to choose before an import says the folder is gone");
    click(ctx.window, ctx.document.querySelector(".gather-import"));
    await flush(ctx.window, 12);
    assert.equal(ctx.said(), gone);
    assert.ok(chooser(), "Choose the folder is offered where the import said the folder is gone");
    assert.deepEqual([...chooser().querySelectorAll("datalist option")].map((o) => o.value), ["D:\\Pictures\\Harbour Day (old)"],
      "the library's folders offered, as the New gathering form offers them");
    click(ctx.window, chooser().querySelector(".gather-choose"));
    await flush(ctx.window, 4);
    assert.equal(ctx.said(), "Choose the folder where the event folder is now.");
    chooser().querySelector("input").value = "D:\\Pictures\\Harbour Day (old)";
    click(ctx.window, chooser().querySelector(".gather-choose"));
    click(ctx.window, chooser().querySelector(".gather-choose"));
    assert.equal(ctx.said(), "The folder chosen is being sent: wait for it.");
    await flush(ctx.window, 12);
    assert.equal(pointing, 1, "a second press while the choice is sent sends nothing");
    assert.deepEqual(server.calls.filter((c) => c.url.endsWith("/api/gather/folder")).map((c) => c.body),
      [{ id: 1, folder: "D:\\Pictures\\Harbour Day (old)" }]);
    assert.equal(chooser(), null, "the chooser goes once the folder is chosen");
    assert.doesNotMatch(ctx.document.querySelector(".gather-results").textContent, /not where it was/,
      "and so does the import's sentence that the folder was gone");
    assert.match(ctx.document.querySelector(".gather-into").textContent, /Into Harbour Day \(old\)\./);
    click(ctx.window, ctx.document.querySelector(".gather-import"));
    await flush(ctx.window, 12);
    assert.match(ctx.document.querySelector(".gather-results").textContent, /Imported 1\./);
  });

  test("a gathering named with a new folder is titled with it, and Import sends no folder: its first Save makes it", async (t) => {
    const rows = [candidate(1, { status: "approved" })];
    const server = gatherServer({ 1: { folder: null, folder_name: "Harbour Night", planned: "D:\\Pictures\\Harbour Night", rows } });
    server.first(/\/api\/gather\/import$/, () => (rows[0].status = "imported",
      { success: true, changed: 1, imported: { 1: 50 }, not_imported: [], files_written: 1, skipped: [], errors: [], indexing: true }));
    const ctx = await gatherPage(t, server);
    assert.ok([...ctx.document.querySelectorAll("h2")].some((h) => h.textContent === "Harbour Night"), "not 'A backfill'");
    assert.match(ctx.document.querySelector(".gather-into").textContent, /Into Harbour Night, a new folder this import makes\./);
    click(ctx.window, ctx.document.querySelector(".gather-import"));
    await flush(ctx.window, 12);
    assert.deepEqual(server.calls.filter((c) => c.url.endsWith("/api/gather/import")).map((c) => c.body), [{ id: 1 }],
      "no folder picked: the server makes the planned one");
    assert.match(ctx.document.querySelector(".gather-results").textContent, /Imported 1\./);
  });

  test("an import cut off half way says what happened to each photo, and that Import again carries on", async (t) => {
    const rows = [candidate(1, { status: "approved" }), candidate(2, { status: "approved" }), candidate(3, { status: "approved" })];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } });
    let refuse = true;
    server.first(/\/api\/gather\/import$/, () => {
      if (refuse) {
        refuse = false;
        return answer(409, { success: false, error: "The folder is being indexed: import again when the index has finished." });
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
    assert.equal(ctx.said(), "The folder is being indexed: import again when the index has finished.");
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

  test("Import waits for the decisions pressed before it; an import in one gathering refuses none in another, and its results stay with it", async (t) => {
    const gatherings = { 1: { folder_name: "Harbour Day", rows: [candidate(1, { status: "approved" }), candidate(2)] },
      2: { folder_name: "Orchard Party", rows: [candidate(9, { status: "approved" })] } };
    let releaseDecide;
    const decided = new Promise((resolve) => { releaseDecide = resolve; });
    const server = gatherServer(gatherings, { hold: (url) => (url.endsWith("/decide") ? decided : null) });
    let releaseImport;
    const imported = new Promise((resolve) => { releaseImport = resolve; });
    server.on(/\/api\/gather\/import$/, (url, body) => {
      const approved = gatherings[body.id].rows.filter((row) => row.status === "approved");
      const reply = () => {
        approved.forEach((row) => { row.status = "imported"; });
        return { success: true, changed: approved.length, imported: Object.fromEntries(approved.map((row) => [row.id, 50 + row.id])),
          not_imported: [], files_written: approved.length, skipped: [], errors: [], indexing: true };
      };
      return body.id === 1 ? imported.then(reply) : reply();
    });
    const ctx = await gatherPage(t, server);
    const importButton = () => ctx.document.querySelector(".gather-import");
    const results = () => ctx.document.querySelector(".gather-results").textContent;
    const posts = () => server.calls.filter((c) => /\/api\/gather\/(decide|import)$/.test(c.url)).map((c) => `${c.url.split("/").at(-1)} ${c.body.id}`);
    ctx.press(2, "approved");
    await flush(ctx.window, 2);
    click(ctx.window, importButton());
    await flush(ctx.window, 6);
    assert.deepEqual(posts(), ["decide 1"], "the import waits for the decision pressed before it");
    releaseDecide();
    await flush(ctx.window, 16);
    assert.deepEqual(posts(), ["decide 1", "import 1"]);
    ctx.window.location.hash = "#gather?id=2";
    await flush(ctx.window, 10);
    assert.equal(importButton().textContent, "Import 1 approved", "the other gathering's import does not hold this one");
    click(ctx.window, importButton());
    await flush(ctx.window, 12);
    assert.deepEqual(posts(), ["decide 1", "import 1", "import 2"]);
    assert.match(results(), /IMG_9\.jpg: imported/);
    releaseImport();
    await flush(ctx.window, 12);
    assert.match(results(), /^Imported 1\..*IMG_9\.jpg: imported$/, "the first gathering's results are not drawn here");
    ctx.window.location.hash = "#gather?id=1";
    await flush(ctx.window, 12);
    assert.match(results(), /^Imported 2\..*IMG_1\.jpg: imported.*IMG_2\.jpg: imported/, "they are its own, shown when it is opened");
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

  test("a gathering named with a new folder is an event: a suggestion with a home is imported into it, not picked as the folder", async (t) => {
    const rows = [candidate(1, { status: "approved" }), candidate(21, { status: "approved", out_of_window: true })];
    const suggestion = { first: "2026-11-23T13:00:00Z", last: "2026-11-23T14:45:00Z", candidates: [21], photos: 1, videos: 0, people: 1,
      folder: "D:\\Pictures\\Pier Walk", folder_name: "Pier Walk", sentence: "Nov 23, 1:00 to 2:45 PM: 1 photo, from 1 person. Add to Pier Walk?",
      new_name: null, parent: null };
    const server = gatherServer({ 1: { folder: null, folder_name: "Harbour Night", planned: "D:\\Pictures\\Harbour Night", rows, suggestions: [suggestion] } });
    const ctx = await gatherPage(t, server);
    const offered = ctx.document.querySelector(".gather-suggestion");
    assert.equal(offered.querySelector(".gather-into-folder").textContent, "Import into Pier Walk");
    assert.ok(![...offered.querySelectorAll("button")].some((b) => b.textContent === "Import into this folder"), "not a backfill's pick");
  });

  test("an event's afternoon offered to another folder is imported into it alone, once however often pressed", async (t) => {
    const ids = [21, 22, 23, 24, 25, 26, 27, 28];
    const rows = [candidate(1, { status: "approved" }), ...ids.map((id) => candidate(id, { status: "approved", out_of_window: true }))];
    const suggestion = { first: "2026-11-23T13:00:00Z", last: "2026-11-23T14:45:00Z", candidates: ids, photos: 8, videos: 0, people: 1,
      folder: "D:\\Pictures\\Pier Walk", folder_name: "Pier Walk", sentence: "Nov 23, 1:00 to 2:45 PM: 8 photos, from 1 person. Add to Pier Walk?",
      new_name: null, parent: null };
    const g = { folder_name: "Harbour Day", rows, suggestions: [suggestion] };
    const server = gatherServer({ 1: g });
    server.first(/\/api\/gather\/import$/, () => {
      rows.slice(1).forEach((row) => { row.status = "imported"; });
      g.suggestions = [];
      return { success: true, changed: 8, imported: Object.fromEntries(ids.map((id) => [id, id + 100])), not_imported: [], files_written: 8, skipped: [], errors: [], indexing: true };
    });
    const ctx = await gatherPage(t, server);
    const row = () => ctx.document.querySelector(".gather-suggestion");
    const into = row().querySelector(".gather-into-folder");
    assert.equal(into.textContent, "Import into Pier Walk");
    click(ctx.window, into);
    click(ctx.window, into);
    assert.equal(ctx.said(), "An import is under way: wait for it to finish.");
    await flush(ctx.window, 16);
    assert.deepEqual(server.calls.filter((c) => c.url.endsWith("/api/gather/import")).map((c) => c.body),
      [{ id: 1, folder: "D:\\Pictures\\Pier Walk", candidates: ids }], "the cluster alone, into its folder; two presses send one");
    assert.match(ctx.document.querySelector(".gather-results").textContent, /^Imported 8\./);
    assert.equal(row(), null, "the suggestions read again: the afternoon is filed");
  });

  test("Create folder makes the suggested folder and files its cluster, once however often pressed; one made elsewhere is imported into", async (t) => {
    const ids = [9, 10, 11, 12, 13, 14, 15, 16];
    const rows = ids.map((id) => candidate(id, { status: "approved", out_of_window: true }));
    const suggestion = { first: "2026-08-15T13:00:00Z", last: "2026-08-15T14:45:00Z", candidates: ids, photos: 8, videos: 0, people: 1,
      folder: null, folder_name: null, sentence: "Aug 15, 2:00 to 3:45 PM: 8 photos, from 1 person. Create folder?",
      new_name: "2026-08-15", parent: null };
    const g = { folder: null, folder_name: null, rows, suggestions: [suggestion] };
    const server = gatherServer({ 1: g });
    let replies = [NEW_FOLDER.taken, NEW_FOLDER.made];
    server.first(/\/api\/gather\/import$/, () => {
      const { status, reply } = replies.shift();
      if (status !== 200) return answer(status, structuredClone(reply));
      rows.forEach((row) => { row.status = "imported"; });
      g.suggestions = [];
      return structuredClone(reply);
    });
    const ctx = await gatherPage(t, server);
    const row = () => ctx.document.querySelector(".gather-suggestion");
    const posts = () => server.calls.filter((c) => c.url.endsWith("/api/gather/import")).map((c) => c.body);
    assert.equal(row().querySelector("input").value, "2026-08-15", "named for its day");
    click(ctx.window, row().querySelector(".gather-create-folder"));
    assert.equal(ctx.said(), "Choose where the new folder is made.", "a backfill of a library with no root: the owner picks");
    row().querySelector(".gather-field-row input").value = "D:\\Pictures";
    click(ctx.window, row().querySelector(".gather-create-folder"));
    click(ctx.window, row().querySelector(".gather-create-folder"));
    await flush(ctx.window, 12);
    assert.deepEqual(posts(), [{ id: 1, folder: "D:\\Pictures", new_folder: "2026-08-15", candidates: ids }], "two presses send one");
    assert.equal(ctx.said(), NEW_FOLDER.taken.reply.error);
    const into = row().querySelector(".gather-into-folder");
    assert.equal(into.textContent, "Import into 2026-08-15", "the folder there, from another tab, offered");
    click(ctx.window, into);
    await flush(ctx.window, 16);
    assert.deepEqual(posts()[1], { id: 1, folder: "D:\\Pictures\\2026-08-15", candidates: ids }, "nothing made the second time");
    assert.match(ctx.document.querySelector(".gather-results").textContent, /^Imported 8\./);
    assert.equal(row(), null, "the suggestions read again: the afternoon is filed");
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

  test("a card's picture is asked by its id; a video's poster being made says so and is asked again; the details play it through a decision", async (t) => {
    testClock(t);
    const rows = [candidate(1), candidate(2, { kind: "video", original_name: "MOV_2.mp4" }), candidate(3, { status: "imported", imported_photo_id: 40 })];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } });
    let making = true;
    server.on(/\/api\/gather\/picture\?/, (url) => (/candidate=2&view=thumb/.test(url) && making ? answer(202, { success: true, under_way: true })
      : answer(400, { success: false, error: "This video cannot be played." })));
    const ctx = await gatherPage(t, server);
    assert.equal(ctx.card(3).querySelector("img"), null, "an imported one's file is no longer held: not asked");
    const poster = ctx.card(2).querySelector("img.gather-picture");
    poster.dispatchEvent(new ctx.window.Event("error"));
    await flush(ctx.window, 8);
    assert.ok(poster.parentElement.classList.contains("gather-making"), "being made: said on the card");
    making = false;
    await advance(ctx.window, 3000);
    assert.match(poster.getAttribute("src"), /candidate=2&view=thumb&again=1$/, "asked for again");
    click(ctx.window, ctx.card(2));
    await flush(ctx.window, 4);
    const video = ctx.document.querySelector(".gather-details video.gather-full");
    assert.match(video.getAttribute("src"), /candidate=2&view=full$/);
    ctx.press(1, "approved");
    await flush(ctx.window, 16);
    assert.equal(ctx.document.querySelector(".gather-details video.gather-full"), video, "a decision leaves the video playing");
    video.dispatchEvent(new ctx.window.Event("error"));
    await flush(ctx.window, 8);
    assert.match(ctx.document.querySelector(".gather-details .gather-no-picture").textContent, /This video cannot be played\./);
  });

  test("each source says its state and why it stopped; Fetch again goes on, and the gathering is read while it is fetched", async (t) => {
    testClock(t);
    const g = { folder_name: "Harbour Day", rows: [candidate(1)], added: [
      source({ state: "stopped", said: "Google's links ran out: pick the rest again.", fetched: 12, seen: 3 }),
      source({ source: "onedrive", account_id: 4, state: "done", fetched: 5, failed: 1 })] };
    const server = gatherServer({ 1: g });
    server.on(/\/api\/gather\/fetch$/, () => {
      g.fetching = true;
      g.added[0].state = "fetching";
      return { success: true, fetching: true };
    });
    const ctx = await gatherPage(t, server);
    const sources = () => ctx.document.querySelector(".gather-sources").textContent;
    assert.match(sources(), /Google Photos, from Wren Ashby: Stopped\. 12 taken in, 3 sent before\. Google's links ran out: pick the rest again\./);
    assert.match(sources(), /OneDrive · photos from these dates: Done\. 5 taken in, 1 could not be read\./);
    const fetchAgain = () => [...ctx.document.querySelectorAll(".gather-sources-part button")].find((b) => b.textContent === "Fetch again");
    click(ctx.window, fetchAgain());
    click(ctx.window, fetchAgain());
    await flush(ctx.window, 12);
    assert.deepEqual(server.calls.filter((c) => c.url.endsWith("/api/gather/fetch")).map((c) => c.body),
      [{ id: 1, source: "google_picker", account: 3, folder: "" }], "one press sent, naming its own source alone");
    assert.match(sources(), /Google Photos, from Wren Ashby: Fetching\./);
    assert.equal(fetchAgain(), undefined, "no Fetch again while it is fetched");
    const reads = () => server.calls.filter((c) => /\/api\/gather\/one\?/.test(c.url)).length;
    const before = reads();
    g.fetching = false;
    g.added[0].state = "done";
    await advance(ctx.window, 5000);
    await flush(ctx.window, 8);
    assert.equal(reads(), before + 1, "read again while it was fetched");
    assert.match(sources(), /Google Photos, from Wren Ashby: Done\./);
  });

  test("Finish this gathering asks first, says the server's refusal, then the files and bytes let go and its drop link closed", async (t) => {
    const g = { folder_name: "Harbour Day", rows: [candidate(1, { status: "approved" }), candidate(2, { status: "rejected" })] };
    const server = gatherServer({ 1: g });
    server.on(/\/api\/gather\/finish$/, () => {
      if (g.rows.some((row) => row.status === "approved")) {
        return answer(409, { success: false, still_approved: 1, error: "1 approved ones are not imported yet: import them, or move them back, then finish the gathering." });
      }
      g.finished_at = "2026-11-25T10:00:00Z";
      return { success: true, changed: 1, files: 1, bytes: 1572864, link_closed: 1, uploads: 0, fetching: false };
    });
    const ctx = await gatherPage(t, server);
    const finishButton = () => [...ctx.document.querySelectorAll(".gather-sources-part button")].find((b) => b.textContent === "Finish this gathering");
    const asked = answerDialogs(ctx, false);
    click(ctx.window, finishButton());
    await flush(ctx.window, 8);
    assert.match(asked.asked[0].message, /Finish this gathering\?/);
    assert.equal(server.calls.filter((c) => c.url.endsWith("/api/gather/finish")).length, 0, "cancelled: nothing sent");
    asked.answer = true;
    click(ctx.window, finishButton());
    await flush(ctx.window, 12);
    assert.equal(ctx.said(), "1 approved ones are not imported yet: import them, or move them back, then finish the gathering.");
    g.rows[0].status = "pending";
    click(ctx.window, finishButton());
    await flush(ctx.window, 12);
    assert.equal(ctx.said(), "Finished. 1 held files let go, 1.5 MB. Its drop link is closed.");
    assert.match(ctx.document.querySelector(".gather-finished").textContent, /^Finished .*: its held files were let go, and nothing more is fetched into it or decided in it\.$/);
    assert.equal(finishButton(), undefined, "a finished gathering offers no Finish");
    assert.equal(ctx.card(2).querySelector("img"), null, "its held files let go: no picture asked");
  });

  test("whether a gathering is finished is the reply's open, whatever finished_at holds", async (t) => {
    const g = { folder_name: "Harbour Day", rows: [candidate(1)], open: false };
    const kept = { folder_name: "Orchard Party", rows: [candidate(9)], finished_at: "2026-11-25T10:00:00Z", open: true };
    const server = gatherServer({ 1: g, 2: kept });
    const list = await loadApp("workbench", { t, url: at(0), server });
    await flush(list.window, 8);
    assert.deepEqual([...list.document.querySelectorAll(".gather-list:not(.gather-list-finished) a")].map((a) => a.textContent), ["Orchard Party"]);
    assert.deepEqual([...list.document.querySelectorAll(".gather-list-finished a")].map((a) => a.textContent), ["Harbour Day"]);
    const shut = await gatherPage(t, server, 1);
    assert.ok(shut.document.querySelector(".gather-deciding").hidden, "open: false is finished: nothing to decide");
    assert.equal(shut.card(1).querySelector("button[data-act]"), null, "no Approve or Reject on a card");
  });

  test("a finished gathering is listed apart and opened read-only; one finished in another tab says so at the next refusal", async (t) => {
    const FINISHED = "This gathering is finished: its held files were let go.";
    const g = { folder_name: "Harbour Day", rows: [candidate(1), candidate(2, { status: "approved" })] };
    const done = { folder_name: "Orchard Party", rows: [candidate(9)], finished_at: "2026-11-25T10:00:00Z" };
    const server = gatherServer({ 1: g, 2: done }, { instead: (url, body) => (body && url.endsWith("/decide") && (body.id === 2 || g.finished_at)
      ? answer(400, { success: false, error: FINISHED }) : null) });
    const list = await loadApp("workbench", { t, url: at(0), server });
    await flush(list.window, 8);
    assert.deepEqual([...list.document.querySelectorAll(".gather-list:not(.gather-list-finished) a")].map((a) => a.textContent), ["Harbour Day"]);
    assert.deepEqual([...list.document.querySelectorAll(".gather-list-finished a")].map((a) => a.textContent), ["Orchard Party"]);

    const shut = await gatherPage(t, server, 2);
    const readOnly = (ctx, cid) => {
      assert.match(ctx.document.querySelector(".gather-finished").textContent, /^Finished .*nothing more is fetched into it or decided in it\.$/);
      assert.equal(ctx.card(cid).querySelector("button[data-act]"), null, "no Approve or Reject on a card");
      assert.ok(ctx.document.querySelector(".gather-deciding").hidden, "no Approve, Reject or Back to pending for a selection");
      assert.equal(ctx.document.querySelector(".gather-import"), null, "no Import");
      assert.equal([...ctx.document.querySelectorAll(".gather-sources-part button")].length, 0, "no Fetch again or Finish");
      click(ctx.window, ctx.card(cid));
      assert.equal(ctx.document.querySelector(".gather-details .gather-save"), null, "no editor");
      assert.match(ctx.document.querySelector(".gather-details").textContent, /This gathering is finished: nothing more changes in it\./);
    };
    readOnly(shut, 9);

    const one = await gatherPage(t, server, 1);
    assert.ok(one.card(1).querySelector("button[data-act]"), "an open gathering is decided in");
    g.finished_at = "2026-11-25T11:00:00Z";   // finished in another tab
    one.press(1, "approved");
    await flush(one.window, 16);
    assert.equal(one.said(), FINISHED, "the refusal, as the server says it");
    readOnly(one, 1);
  });

  test("a read of a gathering being fetched that fails keeps the cards, says why, and is tried again, each wait longer, up to 30 s", async (t) => {
    testClock(t);
    const g = { folder_name: "Harbour Day", rows: [candidate(1), candidate(2)], fetching: true, added: [source({ state: "fetching", fetched: 1 })] };
    let down = false;
    const server = gatherServer({ 1: g }, { instead: (url) => (down && /\/api\/gather\/one\?/.test(url) ? answer(503, { success: false, error: "The server is starting." }) : null) });
    const ctx = await gatherPage(t, server);
    const reads = () => server.calls.filter((c) => /\/api\/gather\/one\?/.test(c.url)).length;
    const tick = async (ms) => { await advance(ctx.window, ms); await flush(ctx.window, 10); };
    const first = reads();
    down = true;
    await tick(5000);
    assert.equal(reads(), first + 1);
    assert.deepEqual(ctx.names(), ["IMG_1.jpg", "IMG_2.jpg"], "the cards are kept");
    assert.equal(ctx.said(), "The server is starting.");
    await tick(5000);
    assert.equal(reads(), first + 1, "the next read waits twice as long");
    await tick(5000);
    assert.equal(reads(), first + 2);
    await tick(20000);
    assert.equal(reads(), first + 3, "then 20 s");
    await tick(29000);
    assert.equal(reads(), first + 3);
    await tick(1000);
    assert.equal(reads(), first + 4, "then no more than 30 s");
    down = false;
    await tick(30000);
    assert.equal(reads(), first + 5);
    assert.equal(ctx.said(), "", "read again: the problem is no longer said");
    await tick(5000);
    assert.equal(reads(), first + 6, "every 5 s again after a read that came back");
  });

  test("Select these keeps every id selected when some are not loaded; a read keeps them, and Approve sends them all", async (t) => {
    testClock(t);
    const rows = [...Array.from({ length: 200 }, (_, i) => candidate(i + 1)), candidate(301, { out_of_window: true }), candidate(302, { out_of_window: true })];
    const suggestions = [{ first: "2026-11-20T15:00:00Z", last: "2026-11-20T16:00:00Z", candidates: [301, 302], photos: 2, videos: 0, people: 1,
      folder: null, folder_name: null, sentence: "20 November: 2 photos, from Wren Ashby. Create folder?" }];
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows, suggestions, fetching: true } });
    const ctx = await gatherPage(t, server);
    assert.equal(ctx.names().length, 200, "a page loaded");
    click(ctx.window, [...ctx.document.querySelectorAll(".gather-suggestion button")].find((b) => b.textContent === "Select these 2"));
    await flush(ctx.window, 3);
    const picked = () => ctx.document.querySelector(".gather-toolbar span.gather-muted").textContent;
    assert.equal(picked(), "2 selected, 2 of them not shown");
    await advance(ctx.window, 5000);
    await flush(ctx.window, 10);
    assert.equal(picked(), "2 selected, 2 of them not shown", "the read of the gathering being fetched keeps them");
    ctx.tool("Approve");
    await flush(ctx.window, 12);
    assert.deepEqual(decisions(server), [[[301, 302], "approved"]]);
  });

  test("a decision answered after All gatherings is pressed reads nothing again on the list", async (t) => {
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows: [candidate(1)] } }, { hold: (url) => (url.endsWith("/decide") ? gate : null) });
    const ctx = await gatherPage(t, server);
    ctx.press(1, "approved");
    await flush(ctx.window, 3);
    ctx.window.location.hash = "#gather";
    await flush(ctx.window, 10);
    release();
    await flush(ctx.window, 20);
    assert.deepEqual(server.calls.filter((c) => /\/api\/gather\/one\?/.test(c.url)).map((c) => c.url.split("?")[1]), ["id=1"], "no read of a gathering 0");
    assert.deepEqual([...ctx.document.querySelectorAll(".gather-list a")].map((a) => a.textContent), ["Harbour Day"]);
  });

  test("Show more and a read of the queue from its start do not cancel each other; the read asks as many as are loaded", async (t) => {
    const rows = Array.from({ length: 450 }, (_, i) => candidate(i + 1));
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    const server = gatherServer({ 1: { folder_name: "Harbour Day", rows } }, { hold: (url) => (/candidates\?.*offset=200/.test(url) ? gate : null) });
    const ctx = await gatherPage(t, server);
    assert.equal(ctx.names().length, 200);
    click(ctx.window, [...ctx.document.querySelectorAll(".gather-page button")].find((b) => b.textContent === "Show more"));
    await flush(ctx.window, 3);
    ctx.press(1, "approved");
    await flush(ctx.window, 16);
    release();
    await flush(ctx.window, 16);
    assert.equal(ctx.names().length, 400, "the page Show more asked, and the read from the start, both kept");
    assert.equal(new Set(ctx.names()).size, 400, "none twice");
    ctx.press(2, "approved");
    await flush(ctx.window, 16);
    assert.equal(ctx.names().length, 400, "a read from the start asks as many as are loaded");
  });

  test("a read of the gathering answered after a later one is dropped: the counts shown are the later read's", async (t) => {
    testClock(t);
    const g = { folder_name: "Harbour Day", rows: [candidate(1), candidate(2)], fetching: true, added: [source({ state: "fetching" })] };
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    let holding = false;
    const server = gatherServer({ 1: g }, { instead: (url) => {
      if (!holding || !/\/api\/gather\/one\?/.test(url)) return null;
      holding = false;
      const then = { success: true, gathering: gatheringOf(1, g), fetching: true };   // the file as it is now, answered late
      return gate.then(() => then);
    } });
    const ctx = await gatherPage(t, server);
    holding = true;
    await advance(ctx.window, 5000);
    await flush(ctx.window, 4);
    ctx.press(1, "approved");
    await flush(ctx.window, 16);
    const facts = () => ctx.document.querySelector(".gather-page > p.gather-muted").textContent;
    assert.match(facts(), /1 pending, 1 approved/);
    release();
    await flush(ctx.window, 16);
    assert.match(facts(), /1 pending, 1 approved/, "the poll's read, asked before the decision's, is dropped");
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
