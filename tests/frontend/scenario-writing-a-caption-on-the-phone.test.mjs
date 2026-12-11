/**
 * Scenario V36: on the phone page (web/tagpup/mobile.html) the owner writes a photo's caption, the longer text beside its
 * title, from the Edit sheet (web/tagpup/mobile-edit.js; docs/plans/photo-caption-field.md, cut 4; DECISIONS 2026-12-04,
 * THE CAPTION FIELD).
 *
 * A photo holding a caption opens the box under the Caption toggle and shows it, and is not an edit -- its caption stored
 * with CRLF either (#3720): Close asks nothing, Save sends nothing. A caption typed is sent with the caption read as its
 * base, exactly as the record holds it; a title saved alone leaves the caption as the file holds it (#3752). A file changed
 * on the PC is refused twice, and the text typed is kept, its box open. Back keeps a caption typed as a draft, and the
 * photo's Edit puts it back with its box open; the toggle does not close the box over it; Close asks. A clip, whose
 * `writes` leave the caption out, has no toggle. The phone checks nothing before sending: a caption with no title, and a
 * title cleared under a caption, are refused by the server in its words (save_replies.json `caption_needs_title`,
 * `title_under_caption`), which the sheet shows, the text kept (#3753); emptying both is saved. Text typed while a Save is
 * out is kept (#3754). Only what was typed is kept: a field left as it was read takes what the file holds when it is read
 * again (a Save refused twice, Back and Edit, a Save answered after Back), so another program's caption or title is never
 * sent back over it; a caption typed still wins.
 *
 * The fake server keeps the file as the real one does: a save naming another stamp, tags, title or caption read than the
 * file's is refused (409); its replies are the real entry point's (harness.mjs saved, changedOnDisk, SAVE_REPLIES). Every
 * name is made up.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, click, closeAllApps, answerDialogs, PEOPLE_ROUTE, PHOTO_WRITES, CLIP_WRITES, SAVE, SAVE_REPLIES, answer,
  lastSave, saveCalls, saved, changedOnDisk, testClock } from "./harness.mjs";
import { PHONE_PAGE, el, settle, phoneCard, phoneLayout, loadOnLibrary } from "./phone-page.mjs";

const PATH = "D:\\Photos\\Wren's Meet\\Wren's Meet 1.jpg";
const STORED = "Gulls over the slipway\r\nat low tide";    // as the file holds it: a CRLF (photo_index holds one so)
const SHOWN = "Gulls over the slipway\nat low tide";       // as a textarea gives it
const KEYWORDS = { keywords: [{ tag: "Events", name: "Events", parent: null, count: 20 }], untagged: 0 };

afterEach(() => closeAllApps());

/**
 * The page on a library of 20 photos, the first the file `file` (its title, caption as fields.caption_of reads it, stamp)
 * which the fake writes as the real entry point does, refusing as it refuses; `ctx.write` is that save, for a test that
 * holds it.
 */
async function phone(t, file = {}) {
  const server = new FakeServer();
  const held = Object.assign({ path: PATH, tags: ["Trips/Coast"], title: "Harbour Day", caption: STORED,
    taken: "2024:06:01 10:00:00", mtime: 1718000000.5, size: 204800, writes: PHOTO_WRITES, media: "photo" }, file);
  const record = () => ({ id: 1, ...held, filename: held.path.split("\\").pop(), tags: held.tags.slice(), people: [], raw_metadata: {} });
  const write = (url, sent) => {
    const body = lastSave(server);
    const caption = typeof body.caption === "string" ? body.caption : null;
    if (body.stamp.mtime !== held.mtime || JSON.stringify(body.base.tags) !== JSON.stringify(held.tags)
      || body.base.title !== held.title || (caption !== null && body.base.caption !== held.caption)) {
      return changedOnDisk("The file changed on disk.")();
    }
    if (!body.title.trim() && (caption ?? held.caption).trim()) {    // tagging.save_photo's two refusals
      const refusal = caption !== null && caption.trim() ? "caption_needs_title" : "title_under_caption";
      return answer(SAVE_REPLIES.status[refusal], SAVE_REPLIES[refusal]);
    }
    held.title = body.title;
    if (caption !== null) held.caption = caption.trim();
    held.mtime += 1;
    return saved({ mtime: held.mtime, size: held.size, base: { tags: held.tags.slice(), title: held.title, caption: held.caption } })(url, sent);
  };
  server
    .on("/api/databases", { databases: ["alpha"] })
    .on("/api/library/navigator?section=keywords", KEYWORDS)
    .on("/api/library/ids", { ids: Array.from({ length: 20 }, (_, i) => i + 1), total: 20, of: 20, videos: [] })
    .on("/api/library/cards", (url) => ({
      cards: decodeURIComponent((url.match(/ids=([^&]+)/) || [])[1] || "").split(",").map((id) => phoneCard(Number(id), {}, "Wren's Meet")) }))
    .on("/api/library/photo", () => ({ photo: record() }))
    .on("/api/tags", ["Trips/Coast"])
    .on(PEOPLE_ROUTE, [])
    .on(SAVE, write);
  testClock(t);
  const ctx = await loadOnLibrary({ t, server, url: PHONE_PAGE });
  phoneLayout(ctx);
  const dialogs = answerDialogs(ctx, false);
  Object.defineProperty(ctx, "asked", { get: () => dialogs.asked.map((question) => question.text) });
  return Object.assign(ctx, { held, write });
}

/** Keywords, Events, Show these photos, a tap on the first card, and Edit. */
async function openSheet(ctx) {
  click(ctx.window, ctx.document.querySelector('[data-section="keywords"]'));
  await settle(ctx);
  click(ctx.window, [...el(ctx, "browse-rows").querySelectorAll(".browse-item")].find((r) => r.textContent.includes("Events")));
  await settle(ctx);
  click(ctx.window, el(ctx, "browse-show"));
  await settle(ctx, 80);
  await openEdit(ctx);
}

async function openEdit(ctx) {
  click(ctx.window, [...el(ctx, "grid-cards").querySelectorAll(".phone-card[data-id]")].find((c) => c.dataset.id === "1"));
  await settle(ctx);
  click(ctx.window, el(ctx, "photo-edit"));
  await settle(ctx);
}

function type(ctx, id, value) {
  el(ctx, id).value = value;
  el(ctx, id).dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
}

const said = (ctx) => (el(ctx, "edit-problem").classList.contains("hidden") ? "" : el(ctx, "edit-problem").textContent);
const sheetOpen = (ctx) => !el(ctx, "edit-sheet").classList.contains("hidden");
const box = (ctx) => el(ctx, "edit-caption");
const boxOpen = (ctx) => !box(ctx).classList.contains("hidden") && el(ctx, "edit-caption-toggle").getAttribute("aria-expanded") === "true";
const boxSays = (ctx) => box(ctx).value.replace(/\r\n/g, "\n");
const toggleOffered = (ctx) => !el(ctx, "edit-caption-toggle").classList.contains("hidden");

/** Would the browser ask before the page goes (beforeunload)? */
function leaving(ctx) {
  const event = new ctx.window.Event("beforeunload", { cancelable: true });
  ctx.window.dispatchEvent(event);
  return event.defaultPrevented;
}

async function save(ctx) {
  click(ctx.window, el(ctx, "edit-save"));
  await settle(ctx);
}

/** The next Save held: `release()` writes it as the fake server does and answers. */
function holdSave(ctx) {
  const hold = {};
  ctx.server.first(SAVE, (url, body) => {
    ctx.server.routes.shift();
    return new Promise((resolve) => { hold.release = () => resolve(ctx.write(url, body)); });
  });
  return hold;
}

describe("Scenario V36: writing a caption on the phone", () => {
  test("a captioned photo opens the box showing its caption, CRLF and all no edit: Close asks nothing, Save sends nothing", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    assert.ok(toggleOffered(ctx) && boxOpen(ctx), "a photo holding a caption shows it");
    assert.equal(boxSays(ctx), SHOWN);
    await save(ctx);
    assert.equal(saveCalls(ctx.server).length, 0, "nothing typed: nothing sent");
    click(ctx.window, el(ctx, "edit-close"));
    await settle(ctx);
    assert.deepEqual(ctx.asked, [], "a CRLF caption shown with LF is not an edit");
    assert.equal(sheetOpen(ctx), false);
  });

  test("a photo with no caption: the box is closed; the toggle opens it, and does not close it over a caption typed", async (t) => {
    const ctx = await phone(t, { caption: "" });
    await openSheet(ctx);
    assert.ok(toggleOffered(ctx));
    assert.equal(boxOpen(ctx), false, "closed by default");
    click(ctx.window, el(ctx, "edit-caption-toggle"));
    assert.ok(boxOpen(ctx));
    type(ctx, "edit-caption", "Rowan's first race");
    click(ctx.window, el(ctx, "edit-caption-toggle"));
    click(ctx.window, el(ctx, "edit-caption-toggle"));
    assert.ok(boxOpen(ctx), "tapped twice over the text: still open");
    assert.equal(box(ctx).value, "Rowan's first race");
  });

  test("a caption typed is saved with the caption read as its base, exactly as the record held it", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    type(ctx, "edit-caption", "Gulls over the slipway\nat low tide, the boats out  ");
    await save(ctx);
    assert.equal(said(ctx), "Saved.");
    const sent = lastSave(ctx.server);
    assert.equal(sent.caption, "Gulls over the slipway\nat low tide, the boats out", "sent trimmed, as the PC sends it");
    assert.equal(sent.base.caption, STORED, "the caption read, its CRLF kept");
    assert.equal(ctx.held.caption, "Gulls over the slipway\nat low tide, the boats out");
    assert.ok(boxOpen(ctx));
    click(ctx.window, el(ctx, "edit-close"));
    await settle(ctx);
    assert.deepEqual(ctx.asked, [], "saved: nothing left to ask about");
  });

  test("a title saved alone sends no caption and leaves the caption as the file holds it", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    type(ctx, "edit-title", "Harbour Day, morning");
    await save(ctx);
    assert.equal(said(ctx), "Saved.");
    const sent = lastSave(ctx.server);
    assert.equal("caption" in sent, false);
    assert.equal(sent.base.caption, undefined, "no caption sent, none named as read");
    assert.equal(ctx.held.caption, STORED);
    assert.equal(boxSays(ctx), SHOWN, "the caption still shown");
    assert.ok(boxOpen(ctx));
    click(ctx.window, el(ctx, "edit-close"));
    await settle(ctx);
    assert.deepEqual(ctx.asked, []);
  });

  test("a caption changed on the PC since the sheet read it: refused twice, the text typed kept, its box open", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    ctx.held.caption = "Terns on the breakwater";    // written by another program, its stamp kept
    type(ctx, "edit-caption", "Gulls at dusk");
    await save(ctx);
    assert.equal(saveCalls(ctx.server).length, 2, "read again and sent once more");
    assert.deepEqual(saveCalls(ctx.server).map((c) => c.body.base.caption), [STORED, STORED], "both naming the caption first read");
    assert.match(said(ctx), /^Not saved: this photo changed on the PC/);
    assert.equal(box(ctx).value, "Gulls at dusk");
    assert.ok(boxOpen(ctx));
    assert.equal(ctx.held.caption, "Terns on the breakwater", "the other program's caption is not written over");
  });

  test("Back keeps a caption typed: the photo's Edit puts it back with its box open; Close asks", async (t) => {
    const ctx = await phone(t, { caption: "" });
    await openSheet(ctx);
    click(ctx.window, el(ctx, "edit-caption-toggle"));
    type(ctx, "edit-caption", "Rowan's first race");
    ctx.window.history.back();
    await settle(ctx);
    assert.equal(sheetOpen(ctx), false);
    click(ctx.window, el(ctx, "photo-edit"));
    await settle(ctx);
    assert.equal(box(ctx).value, "Rowan's first race");
    assert.ok(boxOpen(ctx), "the draft's box is open");
    assert.match(said(ctx), /^Not saved yet/);
    click(ctx.window, el(ctx, "edit-close"));
    await settle(ctx);
    assert.deepEqual(ctx.asked, ["Close without saving the title, caption and date?"]);
    assert.ok(sheetOpen(ctx), "kept open when the owner says no");
  });

  test("a clip has no caption toggle", async (t) => {
    const ctx = await phone(t, { path: "D:\\Photos\\Wren's Meet\\Wren's Meet 1.mp4", media: "video", writes: CLIP_WRITES, caption: "" });
    await openSheet(ctx);
    assert.equal(toggleOffered(ctx), false);
    assert.equal(boxOpen(ctx), false);
  });

  test("a caption with no title, and a title cleared under a caption: the server's sentences shown, the text kept", async (t) => {
    const ctx = await phone(t, { caption: "" });
    await openSheet(ctx);
    type(ctx, "edit-title", "");
    click(ctx.window, el(ctx, "edit-caption-toggle"));
    type(ctx, "edit-caption", "Rowan's first race");
    await save(ctx);
    assert.equal(said(ctx), `Not saved: ${SAVE_REPLIES.caption_needs_title.error}`, "the phone checks nothing before sending");
    assert.equal(box(ctx).value, "Rowan's first race");
    assert.equal(ctx.held.title, "Harbour Day");

    const other = await phone(t);
    await openSheet(other);
    type(other, "edit-title", "");
    await save(other);
    assert.equal(said(other), `Not saved: ${SAVE_REPLIES.title_under_caption.error}`, "now doable on the phone: clear the caption too");
    assert.equal(other.held.title, "Harbour Day");
  });

  test("text typed while a Save is out is kept, a field left as sent shows the file's (#3754)", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    const hold = holdSave(ctx);
    type(ctx, "edit-title", "Harbour Day, morning");
    type(ctx, "edit-caption", "Gulls at dusk  ");
    await save(ctx);
    type(ctx, "edit-title", "Harbour Day, morning tide");      // typed on before "Saved."
    type(ctx, "edit-date", "2024-06-05");
    hold.release();
    await settle(ctx);
    assert.equal(said(ctx), "Saved.");
    assert.deepEqual([ctx.held.title, ctx.held.caption], ["Harbour Day, morning", "Gulls at dusk"], "what was sent is written");
    assert.equal(el(ctx, "edit-title").value, "Harbour Day, morning tide", "the title typed after Save is kept");
    assert.equal(el(ctx, "edit-date").value, "2024-06-05", "the date typed after Save is kept");
    assert.equal(box(ctx).value, "Gulls at dusk", "the caption left as sent shows the file's");
    click(ctx.window, el(ctx, "edit-close"));
    await settle(ctx);
    assert.equal(ctx.asked.length, 1, "Close asks: the text typed is not saved");

    const later = await phone(t);
    await openSheet(later);
    const held = holdSave(later);
    type(later, "edit-caption", "Gulls at dusk");
    await save(later);
    type(later, "edit-caption", "Gulls at dusk, the tide out");
    later.window.history.back();                              // the sheet goes before the Save is answered
    await settle(later);
    held.release();
    await settle(later);
    click(later.window, el(later, "photo-edit"));
    await settle(later);
    assert.equal(later.held.caption, "Gulls at dusk");
    assert.equal(box(later).value, "Gulls at dusk, the tide out", "the draft typed after Save is put back");
    assert.ok(boxOpen(later));
  });

  test("a Save refused twice: the caption left as read takes the PC's, the title typed is kept, and Save again keeps the PC's caption", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    Object.assign(ctx.held, { title: "Harbour Day (PC)", caption: "Terns on the breakwater" });    // another program, its stamp kept
    type(ctx, "edit-title", "Harbour Day, morning");
    await save(ctx);
    assert.match(said(ctx), /^Not saved: this photo changed on the PC/);
    assert.equal(el(ctx, "edit-title").value, "Harbour Day, morning", "the title typed is kept");
    assert.equal(box(ctx).value, "Terns on the breakwater", "the caption not touched shows the PC's");
    assert.ok(boxOpen(ctx));
    await save(ctx);
    assert.equal(said(ctx), "Saved.");
    assert.equal("caption" in lastSave(ctx.server), false, "no caption sent over the PC's");
    assert.deepEqual([ctx.held.title, ctx.held.caption], ["Harbour Day, morning", "Terns on the breakwater"]);
  });

  test("Back keeps only what was typed: a caption the PC changed meanwhile is shown at Edit, not the one read before", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    type(ctx, "edit-title", "Harbour Day, morning");
    ctx.window.history.back();
    await settle(ctx);
    Object.assign(ctx.held, { caption: "Terns on the breakwater", mtime: ctx.held.mtime + 5 });
    click(ctx.window, el(ctx, "photo-edit"));
    await settle(ctx);
    assert.equal(el(ctx, "edit-title").value, "Harbour Day, morning", "the title typed is back");
    assert.equal(box(ctx).value, "Terns on the breakwater");
    await save(ctx);
    assert.equal(said(ctx), "Saved.");
    assert.equal("caption" in lastSave(ctx.server), false);
    assert.deepEqual([ctx.held.title, ctx.held.caption], ["Harbour Day, morning", "Terns on the breakwater"]);
  });

  test("a caption typed still wins over the PC's: Back, the PC changes it, Edit puts the typed one back and Save writes it", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    type(ctx, "edit-caption", "Gulls at dusk");
    ctx.window.history.back();
    await settle(ctx);
    Object.assign(ctx.held, { caption: "Terns on the breakwater", mtime: ctx.held.mtime + 5 });
    click(ctx.window, el(ctx, "photo-edit"));
    await settle(ctx);
    assert.equal(box(ctx).value, "Gulls at dusk");
    await save(ctx);
    assert.equal(said(ctx), "Saved.");
    assert.equal(lastSave(ctx.server).base.caption, "Terns on the breakwater", "named against the caption read now");
    assert.equal(ctx.held.caption, "Gulls at dusk");
  });

  test("a draft kept by Back while a Save is out keeps only what was typed after it: the PC's caption is not sent back", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    const hold = holdSave(ctx);
    type(ctx, "edit-title", "Harbour Day, morning");
    await save(ctx);
    type(ctx, "edit-title", "Harbour Day, morning tide");
    ctx.window.history.back();
    await settle(ctx);
    hold.release();
    await settle(ctx);
    Object.assign(ctx.held, { caption: "Terns on the breakwater", mtime: ctx.held.mtime + 5 });
    click(ctx.window, el(ctx, "photo-edit"));
    await settle(ctx);
    assert.equal(el(ctx, "edit-title").value, "Harbour Day, morning tide");
    assert.equal(box(ctx).value, "Terns on the breakwater");
    await save(ctx);
    assert.equal("caption" in lastSave(ctx.server), false);
    assert.deepEqual([ctx.held.title, ctx.held.caption], ["Harbour Day, morning tide", "Terns on the breakwater"]);
  });

  test("a draft put back and changed, then saved from its open sheet, is let go: leaving asks nothing", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    type(ctx, "edit-caption", "Gulls at dusk");
    ctx.window.history.back();
    await settle(ctx);
    click(ctx.window, el(ctx, "photo-edit"));
    await settle(ctx);
    type(ctx, "edit-caption", "Gulls at dusk, the tide out");
    await save(ctx);
    assert.equal(said(ctx), "Saved.");
    assert.equal(ctx.held.caption, "Gulls at dusk, the tide out");
    assert.equal(leaving(ctx), false, "nothing unsaved: a reload asks nothing");
  });

  test("emptying the title and the caption together is saved", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    type(ctx, "edit-title", "");
    type(ctx, "edit-caption", "");
    await save(ctx);
    assert.equal(said(ctx), "Saved.");
    assert.deepEqual([lastSave(ctx.server).title, lastSave(ctx.server).caption], ["", ""]);
    assert.deepEqual([ctx.held.title, ctx.held.caption], ["", ""]);
  });
  test("a draft Back kept while a Save was out holds only what the Save did not write (#3754)", async (t) => {
    const ctx = await phone(t);
    await openSheet(ctx);
    const hold = holdSave(ctx);
    type(ctx, "edit-caption", "Gulls at dusk");
    await save(ctx);
    type(ctx, "edit-title", "Harbour Day, morning");     // typed after the Save was tapped, before the reply
    ctx.window.history.back();                            // Back: a draft of both
    await settle(ctx);
    hold.release();
    await settle(ctx);
    assert.equal(ctx.held.caption, "Gulls at dusk", "the Save wrote the caption");
    Object.assign(ctx.held, { caption: "Terns on the breakwater", mtime: ctx.held.mtime + 5 });   // the PC changes it
    click(ctx.window, el(ctx, "photo-edit"));
    await settle(ctx);
    assert.equal(box(ctx).value, "Terns on the breakwater", "the caption the Save wrote is not put back over the PC's");
    assert.equal(el(ctx, "edit-title").value, "Harbour Day, morning", "the title typed after the Save is put back");
    await save(ctx);
    assert.equal(ctx.held.caption, "Terns on the breakwater", "the PC's caption is not written over");
    assert.equal(typeof lastSave(ctx.server).caption, "undefined", "no caption is sent");
  });
});
