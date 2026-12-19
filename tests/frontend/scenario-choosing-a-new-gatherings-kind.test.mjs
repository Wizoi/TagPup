/**
 * Owner scenario V72: choosing a new gathering's kind on its Name step on the TagPup page (docs/plans/gather-redesign.md,
 * Y11; DECISIONS 2026-12-19, "A NEW GATHERING'S KIND IS CHOSEN FROM THREE CARDS, EACH WITH ITS ICON"). "The folder" is three
 * cards in a row, in the owner's words, each with its icon: A new folder, A folder you have, A backfill; one radio group,
 * A new folder chosen as the dropdown's first choice was. A card pressed, or reached by the arrow keys, or Space or Enter
 * on it, is chosen and shows only its fields beside the days and zone; presses fast between them leave the last; a name
 * typed stays while another card is chosen, and what Next sends is the chosen card's. At phone width the cards stack. Each
 * kind's icon, its kind named, is on each row of the open gatherings' list and beside a gathering's name in its header,
 * decided from the reply as it is now: a planned folder not yet made, a folder, or neither (the real routes' replies,
 * gather_start_replies.json and gather_review_replies.json). A library switched on the step is another page whose step is
 * its own. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { click, closeAllApps, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const HERE = import.meta.dirname;
const START = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "gather_start_replies.json"), "utf8"));
const REVIEW = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "gather_review_replies.json"), "utf8"));
const CSS = fs.readFileSync(path.join(HERE, "..", "..", "web", "tagpup", "style.css"), "utf8");
/** Does the page's stylesheet hold `rule` (said by name, not the whole sheet, when it does not)? */
const styled = (rule, what) => assert.ok(rule.test(CSS), `style.css: ${what}`);

/** The three shapes of a gathering's reply, the real routes': named with a new folder not yet made, a folder, neither. */
const PLANNED = { ...START.create_planned.reply.gathering, id: 3 };
const HAVE = { ...REVIEW.listed.gatherings[0], id: 2 };
const BACKFILL = { ...REVIEW.listed.gatherings[0], id: 5, folder: null, folder_name: null, planned: null };
assert.ok(PLANNED.planned && !PLANNED.folder && HAVE.folder && !HAVE.planned, "the routes still answer the shapes a kind is read from");

const FOLDERS = { success: true, folders: [{ path: "D:\\Pictures\\2026", own_photos: 0 }, { path: "D:\\Pictures\\2026\\2026-11-27 Harvest Supper", own_photos: 212 }] };
const LISTED = /\/api\/gather(\?|$)/;
const WORDS = [
  ["A new folder", "For one event. Name the folder; TagPup makes it when you save the first photo, and everything you keep goes into it.", "folder-new"],
  ["A folder you have", "Add more photos to a folder already in your library. Sources bring in photos from around its dates.", "folder"],
  ["A backfill", "Catch up on a stretch of time. Pick a rough date range, choose the photos, and name the folder each batch goes into as you save.", "calendar-back"],
];

/** The Name step of `library`, the rail's (no folder), its gatherings not finished `listed`. */
async function naming(t, { library = "photo_index", listed = [] } = {}) {
  const ctx = await loadViewPage(t, { library, search: "" });
  ctx.server.on("/api/folder/indexed", FOLDERS);
  ctx.server.on(LISTED, { success: true, gatherings: listed });
  await ctx.popTo("?view=gathering");
  ctx.el = (id) => ctx.document.getElementById(id);
  ctx.step = () => ctx.el("gather-name");
  ctx.group = () => ctx.step().querySelector('[role="radiogroup"]');
  ctx.cards = () => [...ctx.group().querySelectorAll('[role="radio"]')];
  ctx.card = (title) => ctx.cards().find((card) => titleOf(card) === title);
  ctx.chosen = () => ctx.cards().filter((card) => card.getAttribute("aria-checked") === "true").map(titleOf);
  ctx.field = (label) => ctx.step().querySelector(`[aria-label="${label}"]`);
  ctx.showing = (label) => !ctx.field(label).closest("[hidden]");
  ctx.type = (label, value, kind = "input") => {
    const input = ctx.field(label);
    input.value = value;
    input.dispatchEvent(new ctx.window.Event(kind, { bubbles: true }));
  };
  ctx.key = (key) => {
    const event = new ctx.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
    ctx.document.activeElement.dispatchEvent(event);
    return event;
  };
  ctx.next = () => [...ctx.step().querySelectorAll("button")].find((b) => b.textContent === "Next: select photos");
  ctx.said = () => ctx.step().querySelector('[role="status"]').textContent;
  ctx.creates = () => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes("/api/gather/create"));
  await ctx.settle(100);
  return ctx;
}

/** A card's name: its title, which names it to a screen reader (aria-labelledby). */
const titleOf = (card) => {
  const title = card.ownerDocument.getElementById(card.getAttribute("aria-labelledby"));
  assert.ok(title && card.contains(title), "a card is named by its own visible title");
  return title.textContent;
};

/** The kind an icon says: its accessible name and the sprite's symbol it draws. */
const kindSaid = (mark) => [mark.getAttribute("role"), mark.getAttribute("aria-label"), mark.querySelector("use").getAttribute("href").split("#")[1]];

describe("choosing a new gathering's kind", () => {
  test("three cards in a row in the owner's words, each with its icon; A new folder chosen; a card pressed shows only its fields", async (t) => {
    const ctx = await naming(t);
    assert.equal(ctx.group().getAttribute("aria-label"), "The folder");
    assert.equal(ctx.step().querySelector("select"), null, "no dropdown");
    assert.deepEqual(ctx.cards().map((card) => [titleOf(card), card.ownerDocument.getElementById(card.getAttribute("aria-describedby")).textContent,
      card.querySelector("use").getAttribute("href").split("#")[1]]), WORDS);
    assert.deepEqual(ctx.chosen(), ["A new folder"], "as the dropdown's first choice was");
    assert.deepEqual(ctx.cards().map((card) => card.tabIndex), [0, -1, -1], "Tab reaches the group once, at its chosen card");
    assert.ok(ctx.showing("Folder name") && ctx.showing("Inside") && !ctx.showing("A folder you have"));

    click(ctx.window, ctx.card("A folder you have"));
    assert.deepEqual(ctx.chosen(), ["A folder you have"]);
    assert.ok(!ctx.showing("Folder name") && !ctx.showing("Inside") && ctx.showing("A folder you have"));
    click(ctx.window, ctx.card("A backfill"));
    assert.deepEqual(ctx.chosen(), ["A backfill"]);
    assert.ok(!ctx.showing("Folder name") && !ctx.showing("A folder you have"), "a backfill has no folder field");
    assert.ok(ctx.showing("From") && ctx.showing("To") && ctx.showing("Time zone"), "the days and zone with every card");

    for (const title of ["A new folder", "A backfill", "A folder you have", "A new folder", "A folder you have"]) click(ctx.window, ctx.card(title));
    assert.deepEqual(ctx.chosen(), ["A folder you have"], "presses fast between the cards: the last is chosen, one alone");
    assert.deepEqual(ctx.cards().map((card) => card.tabIndex), [-1, 0, -1]);
    assert.ok(ctx.showing("A folder you have") && !ctx.showing("Folder name"));
  });

  test("by keyboard: the arrows move and choose, round the ends; Space and Enter choose the card focused; the focus is drawn", async (t) => {
    const ctx = await naming(t);
    ctx.card("A new folder").focus();
    const moved = ctx.key("ArrowRight");
    assert.ok(moved.defaultPrevented, "the arrow moves the choice, not the page");
    assert.equal(ctx.document.activeElement, ctx.card("A folder you have"));
    assert.deepEqual(ctx.chosen(), ["A folder you have"]);
    assert.ok(ctx.showing("A folder you have"));
    ctx.key("ArrowDown");
    assert.deepEqual(ctx.chosen(), ["A backfill"]);
    ctx.key("ArrowRight");
    assert.deepEqual(ctx.chosen(), ["A new folder"], "past the last, the first");
    assert.equal(ctx.document.activeElement, ctx.card("A new folder"));
    ctx.key("ArrowLeft");
    assert.deepEqual(ctx.chosen(), ["A backfill"], "before the first, the last");
    ctx.key("Home");
    assert.deepEqual(ctx.chosen(), ["A new folder"]);
    ctx.key("End");
    assert.deepEqual(ctx.chosen(), ["A backfill"]);

    ctx.card("A folder you have").focus();
    assert.ok(ctx.key(" ").defaultPrevented);
    assert.deepEqual(ctx.chosen(), ["A folder you have"], "Space chooses the card focused");
    ctx.card("A new folder").focus();
    ctx.key("Enter");
    assert.deepEqual(ctx.chosen(), ["A new folder"], "Enter chooses the card focused");
    assert.ok(ctx.showing("Folder name"));
    styled(/\.gather-kind-card:focus-visible \{[^}]*outline: 2px solid/, "the card focused is drawn so");
    styled(/\.gather-kind-card\[aria-checked="true"\] \{[^}]*border-color: var\(--accent\)/, "the card chosen is drawn so");
  });

  test("a name typed stays while another card is chosen; Next sends the chosen card's, and with no card pressed asks the name", async (t) => {
    const ctx = await naming(t);
    click(ctx.window, ctx.next());
    await ctx.settle(20);
    assert.equal(ctx.said(), "Name the new folder.", "no card pressed: A new folder, as the dropdown's first choice asked");
    assert.equal(ctx.creates().length, 0);

    ctx.type("Folder name", "2026-12-13 Winter Concert");
    ctx.type("Inside", "D:\\Pictures\\2026", "change");
    ctx.type("From", "2026-12-13");
    ctx.type("To", "2026-12-14");
    ctx.type("Time zone", "Europe/London");
    click(ctx.window, ctx.card("A backfill"));
    click(ctx.window, ctx.card("A new folder"));
    assert.equal(ctx.field("Folder name").value, "2026-12-13 Winter Concert", "the name typed is kept");
    assert.equal(ctx.field("Inside").value, "D:\\Pictures\\2026");

    click(ctx.window, ctx.card("A backfill"));
    let release;
    ctx.server.first("/api/gather/create", () => new Promise((resolve) => { release = () => resolve({ success: true, gathering: { id: 8 } }); }));
    click(ctx.window, ctx.next());
    await ctx.settle(60);
    assert.deepEqual(ctx.creates().map((call) => call.body), [{ folder: null, window_start: "2026-12-13T00:00:00Z",
      window_end: "2026-12-14T23:59:59Z", zone: "Europe/London", sources: [] }], "a backfill's: no folder, no new folder's name");
    release();
    await ctx.settle(100);
    assert.equal(ctx.window.location.search, "?view=gathering&value=8");
  });

  test("at phone width the three cards stack; in a window they stand in a row", () => {
    styled(/\.gather-kinds \{[^}]*grid-template-columns: repeat\(3, minmax\(0, 1fr\)\)/, "three cards in a row");
    styled(/@media \(max-width: 600px\) \{[^@]*\.gather-kinds \{ grid-template-columns: 1fr; \}/, "stacked at phone width");
  });

  test("an open gathering of each kind shows its icon, its kind named, on the open list and beside its name in its header", async (t) => {
    const ctx = await naming(t, { listed: [PLANNED, HAVE, BACKFILL, { ...HAVE, id: 1, open: false }] });
    const rows = [...ctx.step().querySelectorAll(".gather-name-open li")];
    assert.deepEqual(rows.map((row) => [kindSaid(row.querySelector(".gather-kind")), row.querySelector("a").textContent]), [
      [["img", "A new folder", "folder-new"], "Regatta Morning"],
      [["img", "A folder you have", "folder"], "Harbour Night"],
      [[null, null, "calendar-back"], "A backfill"],
    ], "the finished one is not listed; a backfill's mark names nothing, its name beside it does");
    assert.equal(rows[2].querySelector(".gather-kind").getAttribute("aria-hidden"), "true", "a screen reader hears A backfill once");
    assert.equal(rows[2].querySelector(".gather-kind").getAttribute("title"), null);
    assert.equal(rows[0].querySelector(".gather-kind").getAttribute("title"), "A new folder", "said on hover too");

    ctx.held = PLANNED;
    ctx.server.on("/api/gather/one", () => ({ success: true, gathering: ctx.held, fetching: false }))
      .on(/\/api\/drop$/, { success: true, links: [] })
      .on("/api/connected", { success: true, accounts: [], said: null, can_return: true, no_address: "" });
    await ctx.popTo("?view=gathering&value=3");
    await ctx.settle(60);
    const head = ctx.el("gather-head-name");
    const read = async (held) => {
      ctx.held = held;
      await ctx.module("gathering-head.js").readHead();
      await ctx.settle(60);
      return [kindSaid(head.querySelector(".gather-kind")), head.textContent];
    };
    assert.deepEqual(await read(PLANNED), [["img", "A new folder", "folder-new"], "Regatta Morning"]);
    assert.deepEqual(await read(START.choose_planned_there.reply.gathering), [["img", "A folder you have", "folder"], "Regatta Morning"],
      "named with a new folder, a folder once it stands: as the reply is now");
    assert.deepEqual(await read(BACKFILL), [[null, null, "calendar-back"], "A backfill"]);
    assert.equal(head.querySelector(".gather-kind").getAttribute("aria-hidden"), "true", "said once to a screen reader");
    assert.equal(head.querySelectorAll(".gather-kind").length, 1, "one icon, however often the head is drawn");
  });

  test("no page decides a gathering's kind itself: common/gather-kinds.js does, the phone's review and the TagPup page alike", () => {
    const web = path.join(HERE, "..", "..", "web");
    const own = [];
    for (const dir of ["tagpup", "faces"]) {
      for (const name of fs.readdirSync(path.join(web, dir)).filter((file) => file.endsWith(".js"))) {
        const text = fs.readFileSync(path.join(web, dir, name), "utf8");
        if (/folder_name\s*\|\||!\s*\w+\.folder_name|\w+\.folder_name\s*\?|\.planned\b/.test(text)) own.push(`${dir}/${name}`);
      }
    }
    assert.deepEqual(own.filter((file) => file !== "tagpup/gathering-name.js"), [], "a page asks kindOf / isBackfill / kindName");
    for (const name of ["gathering-head.js", "mobile-review.js", "gathering-save.js", "gathering-sources.js"]) {
      assert.match(fs.readFileSync(path.join(web, "tagpup", name), "utf8"), /gather-kinds\.js/, `${name} asks the one module`);
    }
  });

  test("a library switched on the Name step: its step is its own, A new folder chosen; a folder's step has A folder you have", async (t) => {
    const a = await naming(t);
    click(a.window, a.card("A backfill"));
    const b = await naming(t, { library: "other" });
    assert.deepEqual(b.chosen(), ["A new folder"], "nothing chosen on A is chosen on B");
    assert.ok(b.showing("Folder name"));
    b.bulk.tally = { total: 3, tags: [], people: [], taken: { min: "2026:11:27 09:00:00", max: "2026:11:28 18:00:00" } };
    await b.popTo(`?view=gathering&folder=${encodeURIComponent("D:\\Pictures\\2026\\2026-11-27 Harvest Supper")}`);
    await b.settle(100);
    assert.deepEqual(b.chosen(), ["A folder you have"], "a folder's address chooses the folder");
    assert.equal(b.field("A folder you have").value, "D:\\Pictures\\2026\\2026-11-27 Harvest Supper");
    assert.equal(b.step().querySelector(".gather-name-open"), null);
  });
});
