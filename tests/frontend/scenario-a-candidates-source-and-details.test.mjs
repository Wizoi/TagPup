/**
 * Owner scenario V70: where a gathering's candidate came from, read on its card (docs/plans/gather-redesign.md, owner sweep 2,
 * Y8; DECISIONS 2026-12-19, "A CANDIDATE'S CARD SHOWS ITS SOURCE AND AN INFO BUTTON"; #5313). Each candidate card shows its
 * source's small logo -- the Google Photos, OneDrive and guest-link ones its Select step's source cards show, from the one
 * table (common/gather-decide.js SOURCE_SAID) -- in its picture's upper right corner, and an (i) beside it. Every mark a card
 * carries sits in the corner the one corner table gives it (card-corners.js), laid out from the corner, so none lies over
 * another: a video candidate's play mark beside its decision mark, a stacked one's Near match under its select box. The (i) opens the candidate's details in the page (decision-mark.js candidateSaid: the
 * account or guest who sent it, the source, when it was taken, its size, its decision, outside the dates and a near match when
 * it is), beside it, whole in the window and the grid's column (common/popup-place.js); the picture carries no native title.
 * Presses fast on several cards' (i) leave one popover open, the last pressed; the same (i) again, a press outside or Escape
 * puts it away (DECISIONS 2026-12-19); it never opens the candidate large and never decides it. K, X, U and Delete while it is
 * open put it away and do nothing else (which card a key would act on is not the one whose details show); every other key --
 * F5, Ctrl+R, Ctrl+C, Tab, an arrow -- is the page's as ever, the details left open. Enter on another card opens it over the
 * view and puts the details away, so one Escape closes what it opened (a candidate shown large, a folder photo) and a second
 * is not needed. A card drawn again by a read while its
 * details are open keeps them, saying what it says now, beside its new (i) at once; a card a read leaves out, or the view
 * left, takes them away at once.
 *
 * The page has no layout here: each box the page asks for is given as a browser would draw it. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT, click, closeAllApps, pageExports, testClock } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

/** The server's rules a page copies, held to the server by tests/test_view_rules_follow_the_server.py: its sources among them. */
const VIEW_RULES = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "fixtures", "view_rules.json"), "utf8"));

/** Gathering 3's candidates as the gather file holds them: who sent each (an account's name, or what a guest typed) and how. */
const SENT = {
  1: { source: "google_picker", contributor: "wren.halloway@example.com" },
  2: { source: "drop", contributor: "Hazel Gantry" },
  3: { source: "onedrive", contributor: "rowan.ashdown@example.com" },
  4: { source: "google_picker", contributor: "wren.halloway@example.com" },
  5: { source: "onedrive", contributor: "rowan.ashdown@example.com", stack: 4, out_of_window: true },
  6: { source: "drop", contributor: "Basil Kettleby" },
  7: { source: "google_picker", contributor: "wren.halloway@example.com", media: "video" },
};

/** The photo the gathering's folder holds already, drawn among its candidates: a clip, hearted, changed on disk, its faces named. */
const FOLDER_PHOTO = 11;

function gathering() {
  const held = new Map(Object.keys(SENT).map((n) => [Number(n), "pending"]));
  return { held, decided: [] };
}

/** The card the server answers for a candidate (services.library_view.gathering_cards), in the card record shape. */
const candidateCard = (g, n) => ({
  id: -n, candidate: n, name: `PXL_2026061${n}.jpg`, path: "", taken: `2026:06:14 10:0${n}:00`,
  thumb: `/api/gather/picture?candidate=${n}&view=thumb`, media: "photo", title: "", status: g.held.get(n),
  size: 2400000, width: 4032, height: 3024, stack: null, out_of_window: false, duplicate_of_photo_id: null, late: false,
  caption: "", describable: true, in_folder: false, ...SENT[n],
});

const box = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height, x: left, y: top });

/**
 * The page's boxes in `layout`: the window, the grid's column, each candidate's (i) at `layout.info(n)`, the details as large
 * as `layout.details` where the page placed them.
 */
function drawn(ctx, layout) {
  const { window } = ctx;
  Object.defineProperty(window, "innerWidth", { get: () => layout.width, configurable: true });
  Object.defineProperty(window, "innerHeight", { get: () => layout.height, configurable: true });
  const zero = box(0, 0, 0, 0);
  window.Element.prototype.getBoundingClientRect = function boxOf() {
    if (this.id === "folder-view-main") return layout.column;
    if (this.id === "candidate-info") {
      const [width, height] = layout.details;
      return box(this.style.left === "" ? 0 : parseFloat(this.style.left), this.style.top === "" ? 0 : parseFloat(this.style.top), width, height);
    }
    if (this.classList && this.classList.contains("gather-info")) return layout.info(Number(this.dataset.candidate));
    return zero;
  };
}

/** A window 1000 wide: the grid's column from 200 to its right edge, each (i) in a row of six, the last by the window's edge. */
const wideLayout = () => ({
  width: 1000, height: 700, column: box(200, 0, 800, 700), details: [260, 150],
  info: (n) => box(200 + n * 130 - 24, 120, 18, 18),
});

async function open(t, g) {
  const ctx = await loadViewPage(t, {
    search: "?view=gathering&value=3",
    onIds: (url) => {
      if (!url.includes("kind=gathering")) return { source: {}, total: 3, ids: [11, 12, 13], videos: [], complete: true, of: 3 };
      const ids = [...[...g.held.keys()].map((n) => -n), FOLDER_PHOTO];
      return { source: {}, total: ids.length, ids, videos: [], complete: true, of: ids.length, months: [], undated: 0 };
    },
    onCards: (asked, url) => ({
      cards: asked.map((id) => (id < 0 ? (url.includes("kind=gathering&value=3&") && g.held.has(-id) ? candidateCard(g, -id) : null)
        : cardOf(id, id === FOLDER_PHOTO ? { in_folder: true, media: "video", stale: "changed", faces: "named" } : {}))).filter(Boolean),
    }),
  });
  ctx.server.first("/api/gather/decide", (url, body) => {
    g.decided.push(body);
    body.candidates.forEach((n) => g.held.set(n, body.status));
    return { success: true, changed: body.candidates.length, unchanged: [] };
  });
  ctx.candidate = (n) => ctx.document.querySelector(`#thumbnails-grid [data-candidate="${n}"]`);
  ctx.info = (n) => ctx.candidate(n).querySelector(".gather-info");
  ctx.details = () => ctx.document.getElementById("candidate-info");
  ctx.detailsSaid = () => [...ctx.details().children].map((line) => line.textContent);
  ctx.zoomed = () => !ctx.document.getElementById("image-zoom").classList.contains("hidden");
  ctx.press = (element) => {
    element.dispatchEvent(new ctx.window.MouseEvent("pointerdown", { bubbles: true, cancelable: true }));
    click(ctx.window, element);
  };
  await ctx.settle(100);
  return ctx;
}

/** The rule of a stylesheet's selector, its declarations. */
function ruleOf(css, selector) {
  const found = css.match(new RegExp(`\\n${selector.replace(/\./g, "\\.")} \\{([^}]*)\\}`));
  assert.ok(found, `the rule of ${selector}`);
  return found[1];
}


describe("a candidate's source and details", () => {
  test("each card shows its source's logo, the source cards', and an (i); no native title", async (t) => {
    const ctx = await open(t, gathering());
    const logo = (n) => ctx.candidate(n).querySelector(".gather-source .gather-source-logo");
    assert.equal(logo(1).getAttribute("src"), "common/icons/google-photos.svg");
    assert.equal(logo(3).getAttribute("src"), "common/icons/onedrive.svg");
    assert.ok(logo(2).classList.contains("gather-glyph"), "the guest link: the sprite's link icon in a gather card's glyph frame");
    assert.equal(logo(2).querySelector("use").getAttribute("href"), "common/icons/icons.svg#link");
    assert.equal(ctx.info(2).getAttribute("aria-label"), "Details: from the drop link");
    for (const n of [1, 2, 3]) {
      assert.equal(ctx.candidate(n).querySelector(".thumbnail-img-wrapper").getAttribute("title"), null, "one way to read the details: no native title");
    }
    // The table holds every source the server's candidates come from (tagpup.store.gather.SOURCES): a fourth fails here.
    assert.deepEqual(Object.keys(pageExports(ctx.window, "web/common/gather-decide.js").SOURCE_SAID), VIEW_RULES.gather_sources);
    // The Select step's cards draw their logos from the same table (decision-mark.js sourceLogo).
    const sources = fs.readFileSync(path.join(REPO_ROOT, "web", "tagpup", "gathering-sources.js"), "utf8");
    assert.match(sources, /sourceLogo\(source, 'gather-card-logo'\)/);
    assert.equal(ctx.candidate(1).querySelector(".thumbnail-face-mark"), null, "a library photo's face mark is never drawn on one");
    assert.ok(ctx.candidate(1).querySelector(".corner-top-right .gather-source"), "the source in the picture's upper right corner");
  });

  test("every mark a card carries sits in the corner the one table gives it, laid out from the corner: none over another", async (t) => {
    const ctx = await open(t, gathering());
    const { CARD_CORNERS } = ctx.module("card-corners.js");
    const rankOf = (mark) => CARD_CORNERS.findIndex(([name]) => mark.classList.contains(name));
    const cards = [...ctx.document.querySelectorAll("#thumbnails-grid .thumbnail-card")];
    assert.equal(cards.length, 8, "the seven candidates and the folder's photo");
    for (const card of cards) {
      const name = card.dataset.candidate ? `candidate ${card.dataset.candidate}` : "the folder's photo";
      const wrapper = card.querySelector(".thumbnail-img-wrapper");
      for (const child of wrapper.children) {
        assert.ok(child.tagName === "IMG" || child.classList.contains("card-corner"), `${name}: ${child.className} placed by itself, in no corner`);
      }
      for (const corner of wrapper.querySelectorAll(".card-corner")) {
        const ranks = [...corner.children].map(rankOf);
        assert.ok(ranks.every((rank) => rank !== -1 && corner.classList.contains(`corner-${CARD_CORNERS[rank][1]}`)),
          `${name}: ${corner.className} holds a mark of another corner, or of none`);
        assert.deepEqual(ranks, [...ranks].sort((a, b) => a - b), `${name}: ${corner.className} out of the table's order`);
      }
    }
    const marksIn = (card, corner) => [...card.querySelector(`.corner-${corner}`).children].map((mark) => CARD_CORNERS[rankOf(mark)][0]);
    assert.deepEqual(marksIn(ctx.candidate(7), "bottom-left"), ["decision-mark", "thumbnail-play-mark"], "a video candidate's play mark beside its decision");
    assert.deepEqual(marksIn(ctx.candidate(5), "top-left"), ["thumbnail-checkbox-container", "gather-near-mark"], "a stacked one's Near match under its select box");
    const folderPhoto = ctx.document.querySelector(`#thumbnails-grid [data-id="${FOLDER_PHOTO}"]`);
    assert.deepEqual(marksIn(folderPhoto, "bottom-left"), ["in-folder-mark", "thumbnail-play-mark"]);
    assert.deepEqual(marksIn(folderPhoto, "bottom-right"), ["thumbnail-heart", "thumbnail-stale"]);
    assert.deepEqual(marksIn(folderPhoto, "top-right"), ["thumbnail-face-mark"]);
    // The stylesheet places the four corners and no mark: a mark's rule says nothing of where it stands.
    const css = fs.readFileSync(path.join(REPO_ROOT, "web", "tagpup", "style.css"), "utf8");
    for (const [mark] of CARD_CORNERS) {
      assert.doesNotMatch(ruleOf(css, `.${mark}`), /(^|[\s;])(position|top|bottom|left|right):/, `.${mark} places itself`);
    }
    for (const corner of new Set(CARD_CORNERS.map(([, corner]) => corner))) {
      const [vertical, horizontal] = corner.split("-");
      assert.match(ruleOf(css, `.corner-${corner}`), new RegExp(`${vertical}: 6px; ${horizontal}: 6px;`));
    }
  });

  test("presses fast on several cards' (i): one popover at a time; the same (i), a press outside or Escape put it away; nothing opened or decided", async (t) => {
    const g = gathering();
    const ctx = await open(t, g);
    drawn(ctx, wideLayout());
    for (const n of [1, 2, 3, 6]) ctx.press(ctx.info(n));
    assert.equal(ctx.document.querySelectorAll(".candidate-info").length, 1, "one popover at a time");
    assert.equal(ctx.details().dataset.candidate, "6", "the last pressed");
    assert.equal(ctx.info(6).getAttribute("aria-expanded"), "true");
    assert.equal(ctx.info(1).getAttribute("aria-expanded"), "false");
    ctx.press(ctx.info(6));
    assert.equal(ctx.details(), null, "its (i) again puts it away");
    assert.equal(ctx.info(6).getAttribute("aria-expanded"), "false");
    ctx.press(ctx.info(2));
    ctx.press(ctx.info(2));
    ctx.press(ctx.info(2));
    assert.equal(ctx.details().dataset.candidate, "2", "three presses: open, closed, open");
    ctx.press(ctx.details().firstChild);
    assert.ok(ctx.details(), "a press inside it leaves it open");
    ctx.press(ctx.document.getElementById("gather-strip"));
    assert.equal(ctx.details(), null, "a press outside puts it away");
    ctx.press(ctx.info(3));
    const escape = ctx.key(ctx.document.body, "Escape");
    assert.equal(ctx.details(), null, "Escape puts it away");
    assert.ok(escape.defaultPrevented);
    await ctx.settle(300);
    assert.equal(ctx.state.library.kind, "gathering", "Escape left no view");
    assert.ok(!ctx.zoomed(), "the (i) never opens the candidate large");
    assert.ok(ctx.document.querySelectorAll("#thumbnails-grid .thumbnail-card.selected").length === 0, "nor selects its card");
    assert.deepEqual(g.decided, [], "nor decides it");
  });

  test("the (i) by the window's right edge, and near its foot: the details stay whole on screen, beside it", async (t) => {
    const ctx = await open(t, gathering());
    const layout = wideLayout();
    drawn(ctx, layout);
    ctx.press(ctx.info(6));   // its (i) at 956..974 of a window 1000 wide
    const placed = ctx.details().getBoundingClientRect();
    assert.ok(placed.left >= 208 && placed.right <= 992, `[${placed.left}, ${placed.right}] runs off the window or the grid's column`);
    assert.equal(placed.right, layout.info(6).right, "no room to its right: lined up with its (i)'s right edge");
    assert.equal(placed.top, layout.info(6).bottom + 6, "under its (i)");
    ctx.press(ctx.info(6));
    layout.info = (n) => box(200 + n * 130 - 24, 660, 18, 18);
    ctx.press(ctx.info(6));
    const above = ctx.details().getBoundingClientRect();
    assert.equal(above.bottom, 660 - 6, "no room below: above its (i)");
  });

  test("at a phone's width the details stay whole in the window", async (t) => {
    const ctx = await open(t, gathering());
    drawn(ctx, { width: 390, height: 780, column: box(0, 0, 390, 780), details: [300, 170], info: (n) => box(((n - 1) % 2) * 190 + 160, 140, 18, 18) });
    for (const n of [1, 2]) {
      ctx.press(ctx.info(n));
      const placed = ctx.details().getBoundingClientRect();
      assert.ok(placed.left >= 8 && placed.right <= 382 && placed.top >= 8 && placed.bottom <= 772,
        `candidate ${n}: [${placed.left}, ${placed.right}] x [${placed.top}, ${placed.bottom}] is cut off`);
    }
  });

  test("a guest link's candidate and a OneDrive one say who sent them and how, and the rest of their row", async (t) => {
    const ctx = await open(t, gathering());
    drawn(ctx, wideLayout());
    ctx.press(ctx.info(2));
    const date = ctx.candidate(2).dataset.date;
    assert.deepEqual(ctx.detailsSaid(), ["PXL_20260612.jpg", "Sent by Hazel Gantry from the drop link", `Taken ${date}`,
      "4032 x 3024, 2.3 MB", "Undecided"]);
    assert.equal(ctx.details().getAttribute("aria-label"), "Details of PXL_20260612.jpg");
    ctx.press(ctx.info(5));
    assert.deepEqual(ctx.detailsSaid(), ["PXL_20260615.jpg", "Sent by rowan.ashdown@example.com from OneDrive",
      `Taken ${ctx.candidate(5).dataset.date}`, "Taken outside the gathering's dates", "4032 x 3024, 2.3 MB", "Undecided",
      "A near match of another photo gathered"]);
  });

  test("K, X, U and Delete while the details are open act on nothing and put them away; the next press of K decides", async (t) => {
    const g = gathering();
    const ctx = await open(t, g);
    drawn(ctx, wideLayout());
    click(ctx.window, ctx.candidate(4));
    await ctx.settle(20);
    assert.ok(!ctx.document.getElementById("gather-decide-row").classList.contains("hidden"), "a candidate selected: K would keep it");
    for (const key of ["k", "x", "u", "Delete"]) {
      ctx.press(ctx.info(4));
      const event = ctx.key(ctx.document.body, key);
      assert.equal(ctx.details(), null, `${key} puts the details away`);
      assert.ok(event.defaultPrevented);
    }
    await ctx.settle(300);
    assert.deepEqual(g.decided, [], "nothing decided while they were open");
    ctx.key(ctx.document.body, "k");
    await ctx.settle(300);
    assert.deepEqual(g.decided.map((body) => [body.candidates, body.status]), [[[4], "approved"]], "closed, K keeps the selection");
  });

  test("every other key is the page's while the details are open: F5, Ctrl+R, Ctrl+C, Tab, an arrow pass, the details stay", async (t) => {
    const ctx = await open(t, gathering());
    drawn(ctx, wideLayout());
    const reached = [];
    ctx.document.addEventListener("keydown", (event) => reached.push(event.key));
    ctx.press(ctx.info(3));
    for (const [key, init] of [["F5", {}], ["r", { ctrlKey: true }], ["c", { ctrlKey: true }], ["Tab", {}]]) {
      const event = ctx.key(ctx.document.body, key, init);
      assert.ok(!event.defaultPrevented, `${key}: the browser's to act on`);
    }
    // An arrow on the grid's card moves the grid's focus, opening nothing: the details stay. (One with no card focused opens
    // the view's first photo over them, and so puts them away: Enter's test, below.)
    ctx.candidate(3).focus();
    ctx.key(ctx.candidate(3), "ArrowRight");
    assert.deepEqual(reached, ["F5", "r", "c", "Tab"], "each key reached the page");
    assert.equal(ctx.document.activeElement, ctx.candidate(4), "and the arrow the grid: its focus moved on");
    assert.equal(ctx.details().dataset.candidate, "3", "the details stay open");
  });

  test("details open, Enter on another card opens it and puts them away: one Escape closes the zoom, one leaves the photo", async (t) => {
    const ctx = await open(t, gathering());
    drawn(ctx, wideLayout());
    ctx.press(ctx.info(3));
    const card = ctx.candidate(4);
    card.focus();   // arrowed to: the arrow is the page's, the details stay (above)
    ctx.key(card, "Enter");
    await ctx.settle(20);
    assert.ok(ctx.zoomed(), "the candidate shown large");
    assert.equal(ctx.details(), null, "the details put away under it");
    ctx.key(ctx.document.body, "Escape");
    await ctx.settle(20);
    assert.ok(!ctx.zoomed(), "one Escape closes the zoom");
    // The folder's own photo opened by Enter over the view: the details go, and Escape is Back to the view at once.
    ctx.press(ctx.info(3));
    const folderCard = ctx.document.querySelector(`#thumbnails-grid .thumbnail-card[data-id="${FOLDER_PHOTO}"]`);
    folderCard.focus();
    ctx.key(folderCard, "Enter");
    assert.ok(await ctx.until(() => Boolean(ctx.state.activePhotoPath)), "the folder photo opened over the view");
    assert.equal(ctx.details(), null, "the details put away under it");
    ctx.key(ctx.document.body, "Escape");
    assert.ok(await ctx.until(() => !ctx.state.activePhotoPath), "one Escape is Back to the view");
    assert.equal(ctx.state.library.kind, "gathering");
  });

  test("a card drawn again while its details are open keeps them, saying what it says now; the view left, they go", async (t) => {
    const g = gathering();
    const ctx = await open(t, g);
    drawn(ctx, wideLayout());
    ctx.press(ctx.info(1));
    const before = ctx.info(1);
    g.held.set(1, "approved");   // kept in another tab
    const layout = wideLayout();
    layout.info = (n) => box(200 + n * 130 - 24, 300, 18, 18);   // and its card drawn lower down
    drawn(ctx, layout);
    await ctx.module("gathering-decide.js").reread();
    assert.ok(ctx.details(), "the details stay open");
    assert.ok(ctx.detailsSaid().includes("Kept"), `as the card says now: ${ctx.detailsSaid().join(" | ")}`);
    assert.equal(ctx.info(1).getAttribute("aria-expanded"), "true");
    assert.ok(ctx.info(1) !== before && !before.isConnected, "drawn again");
    assert.equal(ctx.details().getBoundingClientRect().top, 300 + 18 + 6, "beside its new (i) at once, not at the next scroll");
    // Drawn again by a fetch of its card alone, no read of the view after it: beside its new (i) at once all the same.
    const fetched = ctx.info(1);
    layout.info = (n) => box(200 + n * 130 - 24, 400, 18, 18);
    await ctx.module("library-source.js").refetchCards([-1]);
    await ctx.settle(20);
    assert.ok(ctx.info(1) !== fetched, "drawn again by the fetch");
    assert.equal(ctx.details().getBoundingClientRect().top, 400 + 18 + 6, "beside the (i) the fetch drew");
    await ctx.popTo("?view=year&value=2020");
    assert.equal(ctx.state.library.kind, "year");
    assert.equal(ctx.details(), null, "the view left: the details go with their card, at once");
  });

  test("a card a read leaves out takes its details away at once", async (t) => {
    const g = gathering();
    const ctx = await open(t, g);
    drawn(ctx, wideLayout());
    ctx.press(ctx.info(6));
    g.held.delete(6);   // taken in by another tab: no longer the gathering's candidate
    await ctx.module("gathering-decide.js").reread();
    assert.equal(ctx.candidate(6), null);
    assert.equal(ctx.details(), null, "its details went with it");
    ctx.press(ctx.info(2));
    assert.equal(ctx.details().dataset.candidate, "2", "and another's open as ever");
  });
});
