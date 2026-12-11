/**
 * The photo write queue's status, bottom right (web/tagpup/write-queue.js).
 *
 * Writes to photos go one at a time, and on a network share each takes seconds. Three
 * clicks queued three writes and nothing said whether they were done, waiting or had
 * failed. The status says "Saving 2 of 3..." while the queue works, "1 failed" when a
 * write failed, "All changes saved" when it is done; its list names each write, its
 * state and a failure's reason, and a failed one can be retried or dismissed. Closing the tab asks
 * while a write waits in the page, not for a write already sent (the server finishes it).
 *
 * The writes are the open photo's pills taken off (edits.js removePhotoTags: one write of the photo each, in the queue; a
 * selection's edit is the bulk edit's, bulk-run.js, never this queue's). The server's tag changes are held here until the
 * test releases them, each answered as the real entry point does (harness tagFiles).
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, click, openFolder, closeAllApps, TAGS, tagFiles } from "./harness.mjs";

const OFFERED = ["Cross Country", "Harbourside", "Fernwick"];

const PHOTOS = [
  photoRecord({ filename: "a.jpg", tags: OFFERED.slice(), people: [] }),
  photoRecord({ filename: "b.jpg", tags: [], people: [] }),
];

const REFUSED = "ExifTool: Error: Temporary file already exists: <file>_exiftool_tmp (exit status 1)";

/** The folder open on a.jpg, which holds the three tags; every tag write held until the test answers it. */
async function loadOpen(t) {
  const held = [];
  const files = tagFiles(PHOTOS);
  // A file ExifTool refuses `why` for: every photo of the write among its `errors`, nothing written.
  const refusing = (body, why) => ({ fails: Object.fromEntries(Object.keys(body.changes).map((path) => [path, why])) });
  const server = new FakeServer()
    .on("/api/tags", OFFERED)
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", () => PHOTOS.map((p) => ({ ...p, tags: p.tags.slice(), people: [] })))
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on(TAGS, (url, body) => new Promise((resolve) => held.push((why) => resolve(files.reply(body, why ? refusing(body, why) : {})))))
    .on("/api/folder/suggest-status", { status: "idle" });
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/", server });
  await openFolder(ctx, "D:/Library/2020");
  click(ctx.window, ctx.document.querySelector(`li[data-path="${PHOTOS[0].path.replace(/\\/g, "\\\\")}"]`));
  await flush(ctx.window, 8);
  return { ...ctx, held };
}

const pill = (ctx, name) => [...ctx.document.querySelectorAll("#detail-tags .tag-pill")].find((p) => p.textContent === name);
/** Take `name` off the open photo by its pill, as the owner clicks it. */
async function takeOff(ctx, name) {
  click(ctx.window, pill(ctx, name));
  await flush(ctx.window, 8);
}
const box = (ctx) => ctx.document.getElementById("write-queue");
const said = (ctx) => box(ctx).querySelector(".write-queue-status").textContent;
const rows = (ctx) => [...box(ctx).querySelectorAll(".write-queue-entry")];
const sent = (ctx) => ctx.server.calls.filter((c) => TAGS(c.url, c.body));

/** Answer the write waiting longest: every photo written, or with `why` ExifTool refusing each. */
async function answer(ctx, why = null) {
  assert.ok(ctx.held.length, "no request was waiting for an answer");
  ctx.held.shift()(why);
  await flush(ctx.window, 8);
}

function leaving(ctx) {
  const event = new ctx.window.Event("beforeunload", { cancelable: true });
  ctx.window.dispatchEvent(event);
  return event.defaultPrevented;
}

afterEach(() => closeAllApps());

describe("the status", () => {
  test("is hidden until something is written", async (t) => {
    const ctx = await loadOpen(t);
    assert.equal(box(ctx).hidden, true);
  });

  test("counts through the writes, and says one failed", async (t) => {
    const ctx = await loadOpen(t);
    // A pill taken off while a write is out waits in the queue as its own write, queued at the click.
    await takeOff(ctx, OFFERED[0]);
    await takeOff(ctx, OFFERED[1]);
    assert.equal(box(ctx).hidden, false);
    assert.equal(said(ctx), "Saving 1 of 2...");
    await answer(ctx);
    assert.equal(said(ctx), "Saving 2 of 2...");
    await answer(ctx, REFUSED);
    assert.equal(said(ctx), "1 failed");
    assert.ok(box(ctx).classList.contains("write-queue-failed"), "a failure is not marked");
  });

  test("says all is saved when every write went through", async (t) => {
    const ctx = await loadOpen(t);
    await takeOff(ctx, "Cross Country");
    await answer(ctx);
    assert.equal(said(ctx), "All changes saved");
    assert.ok(box(ctx).classList.contains("write-queue-idle"));
  });
});

describe("the list", () => {
  test("a write queued behind one that fails still goes; the failed one keeps its Retry", async (t) => {
    const ctx = await loadOpen(t);
    await takeOff(ctx, OFFERED[0]);
    await takeOff(ctx, OFFERED[1]);
    await answer(ctx, REFUSED);
    assert.equal(ctx.held.length, 1, "the write queued behind the failed one did not go");
    await answer(ctx);
    const states = rows(ctx).map((r) => [r.querySelector(".write-queue-label").textContent, r.dataset.status]);
    assert.deepEqual(states, [[`Take ${OFFERED[1]} off a.jpg`, "done"], [`Take ${OFFERED[0]} off a.jpg`, "failed"]]);
    click(ctx.window, rows(ctx).find((r) => r.dataset.status === "failed").querySelector(".write-queue-retry"));
    await flush(ctx.window, 8);
    assert.equal(ctx.held.length, 1, "Retry sent nothing");
  });

  test("names each write, its state, and a failure's reason", async (t) => {
    const ctx = await loadOpen(t);
    await takeOff(ctx, OFFERED[0]);
    await takeOff(ctx, OFFERED[1]);
    const states = () => rows(ctx).map((r) => r.dataset.status);
    const labels = () => rows(ctx).map((r) => r.querySelector(".write-queue-label").textContent);
    // Newest first: the second click's write waits in the queue from the click.
    assert.deepEqual(states(), ["waiting", "writing"]);
    assert.deepEqual(labels(), [`Take ${OFFERED[1]} off a.jpg`, `Take ${OFFERED[0]} off a.jpg`]);
    await answer(ctx);
    assert.deepEqual(states(), ["writing", "done"]);
    await answer(ctx, REFUSED);
    assert.deepEqual(states(), ["failed", "done"]);
    const failed = rows(ctx)[0];
    assert.match(failed.querySelector(".write-queue-state").textContent, /Temporary file already exists/);
    assert.ok(failed.querySelector(".write-queue-retry") && failed.querySelector(".write-queue-dismiss"));
    assert.equal(rows(ctx)[1].querySelector(".write-queue-retry"), null, "a done write offers Retry");
  });

  test("Retry sends the failed write again, and Dismiss lets it go", async (t) => {
    const ctx = await loadOpen(t);
    await takeOff(ctx, "Harbourside");
    await answer(ctx, REFUSED);
    assert.equal(sent(ctx).length, 1);
    assert.ok(pill(ctx, "Harbourside"), "a removal that failed: the file still holds the tag, its pill stays");

    click(ctx.window, rows(ctx)[0].querySelector(".write-queue-retry"));
    await flush(ctx.window, 8);
    assert.equal(sent(ctx).length, 2, "Retry sent nothing");
    assert.deepEqual(sent(ctx)[1].body, sent(ctx)[0].body, "Retry is the same change");
    assert.equal(said(ctx), "Saving 1 of 1...");
    await answer(ctx, REFUSED);
    assert.equal(said(ctx), "1 failed", "the retried entry is listed once, not twice");

    click(ctx.window, rows(ctx).find((r) => r.dataset.status === "failed").querySelector(".write-queue-dismiss"));
    await flush(ctx.window, 2);
    assert.equal(said(ctx), "All changes saved");
    assert.equal(rows(ctx).filter((r) => r.dataset.status === "failed").length, 0);
    assert.equal(sent(ctx).length, 2, "dismissed, nothing more is sent");
  });

  test("opens on a click, for a touch screen", async (t) => {
    const ctx = await loadOpen(t);
    await takeOff(ctx, "Cross Country");
    click(ctx.window, box(ctx).querySelector(".write-queue-status"));
    assert.ok(box(ctx).classList.contains("open"));
    assert.equal(box(ctx).querySelector(".write-queue-status").getAttribute("aria-expanded"), "true");
    await answer(ctx);
  });
});

describe("closing the tab", () => {
  test("asks only while a write waits in the page, not for a write already sent", async (t) => {
    const ctx = await loadOpen(t);
    assert.equal(leaving(ctx), false, "asked with nothing to write");
    await takeOff(ctx, "Cross Country");
    assert.equal(leaving(ctx), false, "asked about a write already sent, which the server finishes");
    await takeOff(ctx, "Harbourside");
    assert.equal(leaving(ctx), true, "did not ask while a write waited in the page");
    await answer(ctx);
    assert.equal(leaving(ctx), false, "asked once the write waiting was sent");
    await answer(ctx);
    assert.equal(leaving(ctx), false, "still asked once everything was written");
  });

  test("asks while a failed write waits for Retry; dismissed, it asks nothing", async (t) => {
    const ctx = await loadOpen(t);
    await takeOff(ctx, "Cross Country");
    await answer(ctx, REFUSED);
    assert.equal(leaving(ctx), true, "closing would lose the write a failure keeps for Retry, unasked");
    click(ctx.window, rows(ctx).find((r) => r.dataset.status === "failed").querySelector(".write-queue-dismiss"));
    await flush(ctx.window, 2);
    assert.equal(leaving(ctx), false, "a dismissed failure is let go");
  });
});
