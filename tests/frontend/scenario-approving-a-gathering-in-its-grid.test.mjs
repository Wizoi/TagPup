/**
 * Owner scenario: approving a gathering in TagPup's own grid (docs/plans/gather-redesign.md, V2; DECISIONS 2026-12-18, step
 * 3). `?view=gathering&value=3` opens gathering 3's view: each candidate card carries its decision mark (kept a check,
 * rejected an x and dimmed, undecided a ring) and its (i) says who sent it, from where, when and its size (V70); the folder's own
 * photos are greyed and marked In folder; Showing is in the strip above the photos, and Sort by offers Date Taken alone.
 * A candidate is no photo of the library: its card has no path, no heart, no face mark, asks no /api/photo-file, and opened
 * it is its own picture shown large in the library's zoom, never a tab (DECISIONS 2026-12-19), a video's clip playing over
 * its poster (the poster alone, and said, while its playable copy is being made): the arrows step to the shown
 * candidates either side, the folder's photos stepped over and nothing past either end, one decided out of the Show while it
 * is open stepped from its place, a clip stopped as it is stepped from; Escape, Close or leaving the view put it away; the
 * open photo's zoom is as before (F hearts the photo under it) -- no negative id reaches a library route. Keep, Reject and Undo of the selection (a row shown only
 * while candidates are selected, and K, X, U) and a press of a mark are sent in the order pressed, the last press winning and
 * none lost, and the view is read again from the server after: a selection of 30 kept while a fetch adds candidates keeps the
 * 30; a refusal says the server's sentence and shows the cards as the server holds them; a finished gathering's cards are
 * shown, its decisions refused and said; a decision pressed before the owner leaves for another view still goes to its own
 * gathering. A bulk decision of a gathering longer than the window says nothing false of a candidate below it already in
 * the status pressed, and still names one the server would not move. With one of the folder's own photos open, the arrows
 * step over the candidates to the next photo the panel opens (a candidate is its own picture, never a tab per press), as a
 * delete's next photo does. The fake server answers a candidate's card only when the gathering's are asked (kind), as the
 * server does. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { click, closeAllApps, answer, testClock } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const SENDERS = ["Wren Halloway", "Rowan Ashdown", "Hazel Gantry"];

/** A gathering as the gather file holds it: candidates by id with their status, and the folder's photos (library ids). */
function gathering({ candidates = 6, folder = [101, 102], finished = false } = {}) {
  const held = new Map();
  for (let n = 1; n <= candidates; n++) held.set(n, n === 2 ? "approved" : n === 3 ? "rejected" : "pending");
  // `order` the view's ids when given (the folder's photos and the candidates by Date Taken), `importing` candidates whose
  // import has begun: the server leaves them where they are (gatherings.decide).
  return { held, folder, finished, decided: [], hold: false, waiting: [], refuse: null, order: null, importing: new Set() };
}

/** The card the server answers for a candidate (services.library_view.gathering_cards), in the card record shape. */
const candidateCard = (g, n) => ({
  id: -n, candidate: n, name: `PXL_${n}.jpg`, path: "", taken: `2026:06:14 10:${String(n).padStart(2, "0")}:00`,
  thumb: g.finished ? null : `/api/gather/picture?candidate=${n}&view=thumb`, media: "photo", title: "", status: g.held.get(n),
  source: n % 2 ? "google_picker" : "drop", contributor: SENDERS[n % 3], size: 2400000, width: 4032, height: 3024, stack: null,
  out_of_window: false, duplicate_of_photo_id: null, in_folder: false,
});

async function open(t, g, search = "?view=gathering&value=3") {
  const ctx = await loadViewPage(t, {
    search,
    onIds: (url) => {
      if (!url.includes("kind=gathering")) return { source: {}, total: 3, ids: [11, 12, 13], videos: [], complete: true, of: 3 };
      const ids = g.order || [...g.folder, ...[...g.held.keys()].map((n) => -n)];
      return { source: {}, total: ids.length, ids, videos: g.videos || [], complete: true, of: ids.length, months: [], undated: 0 };
    },
    // A candidate's card is the gathering's: the library has no photo of a negative id (library_view.gathering_cards).
    onCards: (asked, url) => {
      const ofGathering = url.includes("kind=gathering&value=3&");
      return {
        cards: asked.map((id) => (id < 0 ? (ofGathering && g.held.has(-id) ? candidateCard(g, -id) : null) : cardOf(id, ofGathering ? { in_folder: true } : {}))).filter(Boolean),
      };
    },
  });
  ctx.server.first("/api/gather/decide", (url, body) => {
    const reply = () => {
      if (g.refuse) return answer(400, { success: false, error: g.refuse });
      g.decided.push(body);
      const moved = body.candidates.filter((n) => g.held.has(n) && g.held.get(n) !== body.status && !g.importing.has(n));
      moved.forEach((n) => g.held.set(n, body.status));
      return { success: true, changed: moved.length, unchanged: body.candidates.filter((n) => !moved.includes(n)) };
    };
    return g.hold ? new Promise((resolve) => g.waiting.push(() => resolve(reply()))) : reply();
  });
  ctx.candidate = (n) => ctx.document.querySelector(`#thumbnails-grid [data-candidate="${n}"]`);
  ctx.mark = (n) => ctx.candidate(n).querySelector(".decision-mark");
  ctx.statusLine = () => ctx.document.getElementById("status-text").textContent;
  // A candidate's details, its (i)'s popover (decision-mark.js), a line each.
  ctx.detailsSaid = () => [...ctx.document.getElementById("candidate-info").children].map((line) => line.textContent).join("\n");
  ctx.decideRow = () => ctx.document.getElementById("gather-decide-row");
  ctx.answerOne = async () => { const next = g.waiting.shift(); if (next) next(); await ctx.settle(60); };
  // What the library's zoom shows (common/image-zoom.js), or null while it is put away.
  ctx.zoomed = () => (ctx.document.getElementById("image-zoom").classList.contains("hidden") ? null
    : ctx.document.getElementById("image-zoom-img").getAttribute("src"));
  // No negative id ever reaches a library route: only a gathering's own ids and cards name one.
  ctx.libraryRoutesClean = () => ctx.server.calls.map((call) => call.url)
    .filter((url) => /[?&](ids?|photo)=[^&]*-\d/.test(url) && !(url.includes("/api/library/cards?kind=gathering") || url.includes("/api/library/ids")));
  await ctx.settle(100);
  return ctx;
}

describe("approving a gathering in its own grid", () => {
  test("the address opens the gathering: marks, hover, In folder, chips, Date Taken alone, and nothing of the library asked of a candidate", async (t) => {
    const g = gathering();
    const ctx = await open(t, g);
    assert.ok(ctx.idsAsked.some((url) => /kind=gathering&value=3/.test(url)), "the ids are the gathering's");
    assert.ok(ctx.mark(1).classList.contains("decision-pending") && ctx.mark(1).textContent === "", "undecided: an empty ring");
    assert.ok(ctx.mark(2).classList.contains("decision-approved"), "kept: the check");
    assert.ok(ctx.mark(3).classList.contains("decision-rejected") && ctx.candidate(3).classList.contains("decided-rejected"), "rejected: the x, dimmed");
    const card = ctx.candidate(1);
    assert.equal(card.getAttribute("data-path"), null);
    assert.equal(card.getAttribute("data-id"), null);
    assert.equal(card.querySelector(".thumbnail-heart"), null);
    click(ctx.window, card.querySelector(".gather-info"));
    assert.match(ctx.detailsSaid(), /Sent by Rowan Ashdown from Google Photos/);
    assert.match(ctx.detailsSaid(), /4032 x 3024/);
    click(ctx.window, card.querySelector(".gather-info"));
    const inFolder = ctx.cardById(101);
    assert.ok(inFolder.classList.contains("in-folder") && inFolder.querySelector(".in-folder-mark"), "the folder's own photo: In folder");
    assert.ok(!ctx.document.getElementById("gather-strip").classList.contains("hidden"));
    assert.equal(ctx.document.querySelector('#gather-showing-menu [data-show="all"]').getAttribute("aria-checked"), "true");
    assert.ok(ctx.decideRow().classList.contains("hidden"), "nothing selected: no Keep, Reject, Undo");
    click(ctx.window, ctx.document.getElementById("btn-sort-by"));
    await ctx.settle(20);
    const fields = [...ctx.document.querySelectorAll("#sort-menu [data-field]")].filter((item) => !item.hidden).map((item) => item.dataset.field);
    assert.deepEqual(fields, ["taken"], "#5088: Date Taken alone");
    // Opened, a candidate is its own picture shown large; the details button and Enter never ask /api/library/photo.
    const opened = [];
    ctx.window.open = (url) => opened.push(url);
    click(ctx.window, card.querySelector(".btn-thumbnail-detail"));
    assert.match(ctx.zoomed(), /\/api\/gather\/picture\?candidate=1&view=full$/);
    ctx.key(ctx.document.body, "Escape");
    await ctx.module("photo.js").openLibraryPhoto(-1);
    assert.match(ctx.zoomed(), /\/api\/gather\/picture\?candidate=1&view=full$/);
    ctx.key(ctx.document.body, "Escape");
    assert.deepEqual(opened, [], "never a tab");
    assert.deepEqual(ctx.photosAsked, []);
    assert.ok(!ctx.server.calls.some((call) => call.url.includes("/api/photo-file")), "no file of the library asked for a candidate");
    assert.deepEqual(ctx.libraryRoutesClean(), []);
    // Showing reopens the gathering showing that part, asked of the server.
    click(ctx.window, ctx.document.getElementById("btn-gather-showing"));
    click(ctx.window, ctx.document.querySelector('#gather-showing-menu [data-show="undecided"]'));
    await ctx.settle(100);
    assert.match(ctx.idsAsked.at(-1), /kind=gathering&value=3&order=taken&show=undecided$/, "oldest first: its address names no order");
  });

  test("rapid clicks on a mark: sent one at a time in the order pressed, the last press wins, none lost", async (t) => {
    const g = gathering();
    g.hold = true;
    const ctx = await open(t, g);
    for (let i = 0; i < 3; i++) { click(ctx.window, ctx.mark(1)); await ctx.settle(5); }
    assert.ok(ctx.mark(1).classList.contains("saving"), "the press is shown, marked saving");
    assert.ok(ctx.mark(1).classList.contains("decision-pending"), "three presses: back round to undecided");
    for (let i = 0; i < 3; i++) await ctx.answerOne();
    assert.deepEqual(g.decided.map((body) => [body.id, body.candidates, body.status]),
      [[3, [1], "approved"], [3, [1], "rejected"], [3, [1], "pending"]]);
    await ctx.settle(200);
    assert.ok(ctx.mark(1).classList.contains("decision-pending") && !ctx.mark(1).classList.contains("saving"), "as the server holds it");
    // K, X and U pressed fast on a selected candidate end as the last said.
    click(ctx.window, ctx.candidate(4));
    await ctx.settle(20);
    assert.ok(!ctx.decideRow().classList.contains("hidden"), "a candidate selected: the row is shown");
    for (const key of ["k", "x", "k"]) ctx.key(ctx.document.body, key);
    for (let i = 0; i < 3; i++) await ctx.answerOne();
    await ctx.settle(200);
    assert.equal(g.held.get(4), "approved");
    assert.ok(ctx.mark(4).classList.contains("decision-approved"));
    assert.deepEqual(ctx.libraryRoutesClean(), []);
  });

  test("a duplicate of a library photo: said Already in the library, and a press of its mark keeps it anyway", async (t) => {
    const g = gathering();
    g.held.set(5, "duplicate");
    const ctx = await open(t, g);
    assert.ok(ctx.mark(5).classList.contains("decision-duplicate"));
    assert.equal(ctx.mark(5).title, "Already in the library: click to change");
    click(ctx.window, ctx.candidate(5).querySelector(".gather-info"));
    assert.match(ctx.detailsSaid(), /Already in the library$/);
    click(ctx.window, ctx.candidate(5).querySelector(".gather-info"));
    click(ctx.window, ctx.mark(5));
    await ctx.settle(300);
    assert.deepEqual(g.decided.map((body) => [body.candidates, body.status]), [[[5], "approved"]]);
    assert.ok(ctx.mark(5).classList.contains("decision-approved"));
  });

  test("a card saved in another tab and scrolled into view: said Imported, its press sends nothing", async (t) => {
    const g = gathering();
    g.held.set(5, "imported");
    const ctx = await open(t, g);
    assert.ok(ctx.mark(5).classList.contains("decision-imported"));
    assert.equal(ctx.mark(5).title, "Imported: click to change");
    click(ctx.window, ctx.candidate(5).querySelector(".gather-info"));
    assert.match(ctx.detailsSaid(), /Imported$/);
    click(ctx.window, ctx.candidate(5).querySelector(".gather-info"));
    click(ctx.window, ctx.mark(5));
    await ctx.settle(300);
    assert.deepEqual(g.decided, [], "an imported card is settled: nothing asked of the server");
  });

  test("a selection of 30 kept while a fetch adds more: the ids read again, the selection the 30", async (t) => {
    const g = gathering({ candidates: 30 });
    const ctx = await open(t, g);
    click(ctx.window, ctx.document.getElementById("select-all-thumbnails"));
    await ctx.settle(20);
    for (let n = 31; n <= 34; n++) g.held.set(n, "pending");      // the fetch brings four more meanwhile
    ctx.key(ctx.document.body, "K");
    await ctx.settle(300);
    assert.equal(g.decided.length, 1);
    assert.deepEqual([...g.decided[0].candidates].sort((a, b) => a - b), Array.from({ length: 30 }, (_, i) => i + 1).filter((n) => n !== 2), "the one kept already is not sent again");
    assert.equal(ctx.state.library.ids.length, 36, "the ids read again: the four new candidates are in the view");
    assert.equal(ctx.selectedIds().length, 32, "the 30 candidates and the folder's two photos selected, none of the new");
    assert.ok(!ctx.selectedIds().includes(-31));
    assert.ok(ctx.mark(1).classList.contains("decision-approved"));
    assert.match(ctx.statusLine(), /approved/);
    // A gathering has no Selection details panel (selection.js): no tally of its selection is asked.
    assert.ok(!ctx.server.calls.some((call) => call.url.includes("/api/library/selection/tally")));
  });

  test("a bulk Reject of a gathering longer than the window: one already rejected below it is no 'Not moved', one importing is", async (t) => {
    const g = gathering({ candidates: 60 });
    g.held.set(58, "rejected");
    g.held.set(59, "approved");
    g.importing.add(59);
    const ctx = await open(t, g);
    // A first decision: the view read again after it keeps the window's cards alone (refreshHeldCards).
    click(ctx.window, ctx.mark(1));
    await ctx.settle(300);
    assert.ok(!ctx.state.library.cards.has(-58), "candidate 58 is below the window: its card is not held");
    click(ctx.window, ctx.document.getElementById("select-all-thumbnails"));
    await ctx.settle(20);
    ctx.key(ctx.document.body, "x");
    await ctx.settle(300);
    assert.equal(g.decided.length, 2);
    assert.equal(g.held.get(58), "rejected");
    assert.equal(ctx.statusLine(), "Not moved: PXL_59.jpg. An imported one, or one whose import has begun, keeps its place.",
      "only the one the server would not move is said, by its name; 58 was rejected already");
  });

  test("arrows from an open folder photo step over the candidates; a delete's next photo too", async (t) => {
    const g = gathering({ candidates: 2, folder: [101, 102, 103] });
    g.order = [101, -1, -2, 102, -3, 103];
    g.held.set(3, "pending");
    const ctx = await open(t, g);
    const tabs = [];
    ctx.window.open = (url) => tabs.push(url);
    await ctx.module("photo.js").openLibraryPhoto(101);
    await ctx.settle(100);
    for (let i = 0; i < 3; i++) {
      ctx.key(ctx.document.body, "ArrowRight");
      await ctx.settle(100);
      if (i === 0) assert.equal(ctx.state.library.activeId, 102, "one press: the next folder photo, the two candidates stepped over");
    }
    assert.equal(ctx.state.library.activeId, 103, "the last photo of the view: it stays");
    ctx.key(ctx.document.body, "ArrowLeft");
    await ctx.settle(100);
    assert.equal(ctx.state.library.activeId, 102);
    assert.deepEqual(tabs, [], "no candidate opened in a tab by a step");
    assert.deepEqual(ctx.photosAsked.filter((id) => !(id > 0)), [], "no candidate asked of the library, the photo before 102 is 101");
    assert.ok(ctx.candidate(2), "no candidate dropped from the view");
    // Deleted, the open photo's next one is the next photo the panel opens, not the candidate after it.
    click(ctx.window, ctx.document.getElementById("btn-delete-photo"));
    await ctx.settle(200);
    assert.equal(ctx.state.library.activeId, 103);
    assert.deepEqual(tabs, []);
    assert.deepEqual(ctx.libraryRoutesClean(), []);
  });

  test("a candidate opened large: the library's zoom, the arrows through the shown candidates, Esc and Close, never a tab", async (t) => {
    const g = gathering({ candidates: 4, folder: [101] });
    g.order = [-1, 101, -2, -3, -4];
    const ctx = await open(t, g);
    const tabs = [];
    ctx.window.open = (url) => tabs.push(url);
    const showing = () => Number((ctx.zoomed() || "").match(/candidate=(\d+)&view=full$/)?.[1] || 0);
    click(ctx.window, ctx.candidate(1).querySelector(".btn-thumbnail-detail"));
    assert.equal(showing(), 1, "the candidate's own picture, in the overlay");
    assert.match(ctx.document.getElementById("image-zoom-img").style.backgroundImage, /candidate=1&view=thumb/, "its thumbnail behind it while it comes");
    const steps = [];
    for (const key of ["ArrowRight", "ArrowRight", "ArrowRight", "ArrowRight", "ArrowLeft", "ArrowLeft", "ArrowLeft", "ArrowLeft"]) {
      ctx.key(ctx.document.body, key);
      steps.push(showing());
    }
    assert.deepEqual(steps, [2, 3, 4, 4, 3, 2, 1, 1], "the folder's photo 101 stepped over; nothing past either end");
    assert.equal(ctx.state.library.activeId, null, "no photo opened in the panel underneath");
    ctx.key(ctx.document.body, "Escape");
    assert.equal(ctx.zoomed(), null, "Escape puts it away");
    await ctx.module("photo.js").openLibraryPhoto(-3);   // Enter on its card
    assert.equal(showing(), 3);
    click(ctx.window, ctx.document.querySelector("#image-zoom .image-zoom-close"));
    assert.equal(ctx.zoomed(), null, "Close puts it away");
    // Decided out of the Show while it is open: the view's ids read again without it, the next is the one now in its place.
    click(ctx.window, ctx.candidate(4));   // selected: K would keep it, were K heard under the zoom
    await ctx.settle(20);
    click(ctx.window, ctx.candidate(2).querySelector(".btn-thumbnail-detail"));
    g.order = [-1, 101, -3, -4];
    await ctx.module("gathering-decide.js").reread();
    await ctx.settle(60);
    assert.equal(showing(), 2, "what it shows is not changed under it");
    ctx.key(ctx.document.body, "ArrowRight");
    assert.equal(showing(), 3);
    g.order = [-1, 101, -4];
    await ctx.module("gathering-decide.js").reread();
    await ctx.settle(60);
    ctx.key(ctx.document.body, "ArrowLeft");
    assert.equal(showing(), 1, "back from a gone one: the shown candidate before its place");
    ctx.key(ctx.document.body, "k");
    await ctx.settle(60);
    assert.deepEqual(g.decided, [], "K while it covers the window decides nothing");
    for (const key of ["x", "u", "Delete"]) ctx.key(ctx.document.body, key);
    await ctx.settle(60);
    assert.deepEqual(g.decided, [], "nor do X, U or Delete");
    // Leaving the view puts it away.
    await ctx.popTo("?view=year&value=2020");
    assert.equal(ctx.zoomed(), null);
    assert.equal(ctx.state.candidateLarge, null);
    assert.deepEqual(tabs, [], "never a tab");
    assert.deepEqual(ctx.photosAsked, []);
    assert.ok(!ctx.server.calls.some((call) => /photo-faces|photo-file\?id=-/.test(call.url)), "no library route of a candidate");
    assert.deepEqual(ctx.libraryRoutesClean(), []);
  });

  test("a candidate shown large when others are decided elsewhere: the arrow goes to its neighbour, none skipped", async (t) => {
    const g = gathering({ candidates: 5, folder: [] });
    g.order = [-1, -2, -3, -4, -5];
    const ctx = await open(t, g);
    const showing = () => Number((ctx.zoomed() || "").match(/candidate=(\d+)&view=full$/)?.[1] || 0);
    click(ctx.window, ctx.candidate(3).querySelector(".btn-thumbnail-detail"));
    assert.equal(showing(), 3);
    g.order = [-4, -5];   // the phone decided 1, 2 and the shown 3 out of the Show
    await ctx.module("gathering-decide.js").reread();
    await ctx.settle(60);
    ctx.key(ctx.document.body, "ArrowRight");
    assert.equal(showing(), 4, "the candidate that followed the shown one, not the one after it");
  });

  test("a video candidate opened large plays its clip over its poster; an arrow steps on and stops it, Escape stops and closes it", async (t) => {
    const g = gathering({ candidates: 3, folder: [] });
    g.order = [-1, -2, -3];
    g.videos = [-1, -3];
    const ctx = await open(t, g);
    const letGo = [];
    ctx.window.HTMLMediaElement.prototype.pause = function () { letGo.push(this.getAttribute("src")); };   // jsdom plays nothing
    ctx.window.HTMLMediaElement.prototype.load = () => {};
    const player = () => ctx.document.querySelector("#image-zoom video");
    const playing = () => (player() && !player().classList.contains("hidden") ? player().getAttribute("src") : null);
    click(ctx.window, ctx.candidate(1).querySelector(".btn-thumbnail-detail"));
    assert.match(playing() || "", /\/api\/gather\/picture\?candidate=1&view=full$/, "the clip plays, from the candidate's picture route");
    assert.match(player().getAttribute("poster"), /candidate=1&view=thumb$/, "its poster the placeholder while it loads");
    assert.match(ctx.zoomed(), /candidate=1&view=thumb$/, "the poster behind it");
    click(ctx.window, player());
    assert.ok(ctx.zoomed(), "a click on the clip is the player's: it does not close");
    ctx.key(ctx.document.body, "ArrowRight");
    assert.equal(playing(), null, "an arrow: the clip stops");
    assert.match(letGo.join(" "), /candidate=1&view=full/, "paused and let go of");
    assert.match(ctx.zoomed(), /candidate=2&view=full$/, "the next candidate, a photo, shown");
    ctx.key(ctx.document.body, "ArrowRight");
    assert.match(playing() || "", /candidate=3&view=full$/, "the next clip plays");
    ctx.key(ctx.document.body, "Escape");
    assert.equal(ctx.zoomed(), null, "Escape closes it");
    assert.equal(playing(), null);
    assert.equal(player().getAttribute("src"), null, "and lets go of the clip's stream");
    assert.match(letGo.join(" "), /candidate=3&view=full/);
    assert.deepEqual(ctx.libraryRoutesClean(), []);
  });

  test("a video candidate whose clip or poster is not made yet (202): its poster stays, the zoom says so, not that it could not be loaded", async (t) => {
    const g = gathering({ candidates: 2, folder: [] });
    g.videos = [-2];
    const ctx = await open(t, g);
    ctx.window.HTMLMediaElement.prototype.pause = () => {};
    ctx.window.HTMLMediaElement.prototype.load = () => {};
    click(ctx.window, ctx.candidate(2).querySelector(".btn-thumbnail-detail"));
    const note = ctx.document.querySelector("#image-zoom .image-zoom-note");
    const player = ctx.document.querySelector("#image-zoom video");
    player.dispatchEvent(new ctx.window.Event("error"));   // the playable copy answers 202 while it is made
    assert.ok(player.classList.contains("hidden"), "the clip that cannot play yet is put away");
    assert.match(ctx.zoomed(), /candidate=2&view=thumb$/, "its poster stays");
    assert.match(note.textContent, /being made/i);
    assert.doesNotMatch(note.textContent, /could not be loaded/);
    ctx.document.getElementById("image-zoom-img").dispatchEvent(new ctx.window.Event("error"));   // its poster too
    assert.match(note.textContent, /being made/i);
    assert.doesNotMatch(note.textContent, /could not be loaded/);
  });

  test("the folder's own photo open in a gathering: its zoom is the open photo's original, as before, its arrows still", async (t) => {
    const g = gathering({ candidates: 2, folder: [101, 102] });
    g.order = [101, -1, 102, -2];
    const ctx = await open(t, g);
    await ctx.module("photo.js").openLibraryPhoto(101);
    await ctx.settle(100);
    click(ctx.window, ctx.document.getElementById("main-image"));
    assert.match(ctx.zoomed(), /\/api\/photo-file\?id=101&v=/, "the original: no size");
    ctx.key(ctx.document.body, "ArrowRight");
    await ctx.settle(60);
    assert.match(ctx.zoomed(), /id=101&/, "the arrows do not step under the open photo's zoom");
    assert.equal(ctx.state.library.activeId, 101);
    assert.equal(ctx.state.candidateLarge, null);
    // F hearts the photo shown large, as before the zoom held the keys that move or decide.
    ctx.server.first(/\/api\/collections\/favorite$/, { success: true, changed: 1, hearted: [101] });
    ctx.key(ctx.document.body, "f");
    await ctx.settle(60);
    const hearts = ctx.server.calls.filter((call) => /\/api\/collections\/favorite$/.test(call.url));
    assert.equal(hearts.length, 1, "F under the open photo's zoom hearts it");
    assert.deepEqual(hearts[0].body.ids, [101]);
    assert.match(ctx.zoomed(), /id=101&/, "and the zoom stays");
    ctx.key(ctx.document.body, "Escape");
    assert.equal(ctx.zoomed(), null);
  });

  test("a decide refused: the server's sentence said, the cards as the server holds them", async (t) => {
    const g = gathering();
    const ctx = await open(t, g);
    g.refuse = "This gathering is finished: its held files were let go.";
    click(ctx.window, ctx.mark(1));
    await ctx.settle(300);
    assert.equal(ctx.statusLine(), g.refuse);
    assert.ok(ctx.mark(1).classList.contains("decision-pending") && !ctx.mark(1).classList.contains("saving"), "the press undone: the server's status");
  });

  test("a finished gathering: its cards shown without pictures, a decision refused and said, a candidate opened says why not", async (t) => {
    const g = gathering({ finished: true });
    g.refuse = "This gathering is finished: its held files were let go.";
    const ctx = await open(t, g);
    assert.ok(ctx.candidate(1).querySelector("img").classList.contains("failed"), "no picture: a grey card, nothing asked");
    assert.ok(!ctx.server.calls.some((call) => /photo-file\?id=-|gather\/picture/.test(call.url)));
    click(ctx.window, ctx.candidate(1));
    await ctx.settle(20);
    click(ctx.window, ctx.decideRow().querySelector('[data-decide="rejected"]'));
    await ctx.settle(300);
    assert.equal(ctx.statusLine(), g.refuse);
    assert.equal(g.held.get(1), "pending");
    await ctx.module("photo.js").openLibraryPhoto(-1);
    assert.match(ctx.statusLine(), /finished/);
    assert.deepEqual(ctx.photosAsked, []);
  });

  test("leaving mid-gathering: a decision pressed goes to its own gathering, the other view untouched", async (t) => {
    const g = gathering();
    g.hold = true;
    const ctx = await open(t, g);
    click(ctx.window, ctx.mark(1));
    await ctx.settle(5);
    await ctx.popTo("?view=year&value=2020");
    assert.equal(ctx.state.library.kind, "year");
    await ctx.answerOne();
    await ctx.settle(200);
    assert.deepEqual(g.decided.map((body) => [body.id, body.candidates, body.status]), [[3, [1], "approved"]]);
    assert.ok(ctx.idsAsked.every((url, i, all) => i < all.length - 1 || !url.includes("kind=gathering")), "the year's view is not read as the gathering");
    assert.ok(ctx.document.getElementById("gather-strip").classList.contains("hidden"));
    ctx.key(ctx.document.body, "k");
    await ctx.settle(60);
    assert.equal(g.decided.length, 1, "K in another view decides nothing");
    assert.deepEqual(ctx.libraryRoutesClean(), []);
  });
});
