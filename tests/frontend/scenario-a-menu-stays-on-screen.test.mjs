/**
 * Owner scenario V69: every menu of the TagPup page opens whole on screen (#5308; docs/plans/gather-redesign.md, owner sweep 2,
 * Y1: "Dropdowns are off the screen"). In a narrow window a gathering's Showing menu, its button near the grid column's left
 * edge, and the head's "..." menu, its button near the column's right edge, each lie inside the window and the grid's column,
 * clear of the details panel, under their buttons; the window narrowed or the grid scrolled while one is open, it follows; the
 * two opened and closed fast, the one open is beside its own button and the closed one is left alone; a library view's Sort by
 * and Actions open as they always did (lined up with their button's right and left edge). One owner places them all:
 * web/common/popup-place.js placeBeside.
 *
 * The page has no layout here: each box the page asks for is given as a browser would draw it -- a menu the page placed where
 * its left and top say, one it did not where the stylesheet hung it (under its button, by its class), as the page drew them
 * before #5308. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT, click, closeAllApps, testClock } from "./harness.mjs";
import { cardOf, loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const box = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height, x: left, y: top });

/** A narrow window: the navigator to 200, the grid's column to `column`, the date strip, the details panel to the edge. */
function windowOf(width, column) {
  return { width, height: 600, column: box(200, 0, column - 200, 600), panel: box(column + 40, 0, width - column - 40, 600) };
}

/**
 * The page's boxes in `layout` (changed by the test as the window changes): the window, the grid's column, the details panel,
 * each button at `layout.buttons[id]`, each menu of `layout.menus[id]`'s size where it is drawn.
 */
function drawn(ctx, layout) {
  const { window, document } = ctx;
  const el = (id) => document.getElementById(id);
  Object.defineProperty(window, "innerWidth", { get: () => layout.window.width, configurable: true });
  Object.defineProperty(window, "innerHeight", { get: () => layout.window.height, configurable: true });
  el("folder-view-main").getBoundingClientRect = () => layout.window.column;
  el("folder-selection-sidebar").getBoundingClientRect = () => layout.window.panel;
  for (const id of Object.keys(layout.buttons)) el(id).getBoundingClientRect = () => layout.buttons[id];
  for (const [id, [width, height, opener]] of Object.entries(layout.menus)) {
    const menu = el(id);
    menu.getBoundingClientRect = () => {
      if (menu.style.left !== "") return box(parseFloat(menu.style.left), parseFloat(menu.style.top), width, height);
      const under = layout.buttons[opener];   // the stylesheet's: under its button, an actions menu from its left edge
      return box(menu.classList.contains("actions-menu") ? under.left : under.right - width, under.bottom + 6, width, height);
    };
  }
}

/** A press as the browser sends it: the button down, then its click. */
function press(ctx, element) {
  element.dispatchEvent(new ctx.window.MouseEvent("mousedown", { bubbles: true, cancelable: true }));
  click(ctx.window, element);
}

const shown = (ctx, id) => !ctx.document.getElementById(id).classList.contains("hidden");

/** The menu's box lies in the window and the grid's column, clear of the details panel, under its button. */
function onScreen(ctx, layout, menuId, buttonId, said) {
  const menu = ctx.document.getElementById(menuId).getBoundingClientRect();
  const { column, panel, width, height } = layout.window;
  const where = `${said}: [${menu.left}, ${menu.right}] x [${menu.top}, ${menu.bottom}]`;
  assert.ok(menu.left >= 0 && menu.right <= width && menu.top >= 0 && menu.bottom <= height, `${where} runs off the window`);
  assert.ok(menu.left >= column.left && menu.right <= column.right, `${where} is cut off at the grid's column [${column.left}, ${column.right}]`);
  assert.ok(menu.right <= panel.left || menu.left >= panel.right, `${where} lies under the details panel from ${panel.left}`);
  assert.equal(menu.top, layout.buttons[buttonId].bottom + 6, `${said} hangs under its button`);
  return menu;
}

/** Gathering 4, open, as GET /api/gather/one answers it; its view 16 candidates. */
const GATHERING = {
  id: 4, folder: "D:\\Pictures\\2026-06-14 Harbour Day", folder_name: "2026-06-14 Harbour Day", planned: null,
  window_start: "2026-06-13T23:00:00Z", window_end: "2026-06-15T22:59:59Z", zone: "Europe/London", sources: [],
  counts: { pending: 16, approved: 0, rejected: 0, imported: 0, duplicate: 0 }, created_at: "2026-06-16T09:00:00Z",
  finished_at: null, cancelled_at: null, open: true, contributors: [], added: [],
};
function gatheringIds(url) {
  if (!url.includes("kind=gathering")) return { source: {}, total: 3, ids: [11, 12, 13], videos: [], complete: true, of: 3 };
  const ids = Array.from({ length: 16 }, (_, n) => -(n + 1));
  return { source: {}, total: ids.length, ids, videos: [], complete: true, of: ids.length, months: [], undated: 0,
    set_aside: { library: 0, dates: 0 } };
}

async function openGathering(t) {
  const ctx = await loadViewPage(t, { search: "?view=gathering&value=4", onIds: gatheringIds,
    onCards: (asked) => ({ cards: asked.map((each) => cardOf(each)) }) });
  ctx.server.first("/api/gather/one", () => ({ success: true, gathering: GATHERING, fetching: false }))
    .first(/\/api\/drop$/, { success: true, links: [] })
    .first("/api/connected", { success: true, accounts: [], said: null, can_return: true, no_address: "" });
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(100);
  return ctx;
}

/** The gathering's two menus, the window 1000 wide: Showing's button near the column's left edge, "..."'s near its right. */
const gatheringLayout = () => ({
  window: windowOf(1000, 620),
  buttons: { "btn-gather-showing": box(212, 180, 110, 28), "btn-gather-menu": box(586, 60, 26, 28) },
  menus: { "gather-showing-menu": [200, 320, "btn-gather-showing"], "gather-menu": [300, 160, "btn-gather-menu"] },
});

describe("a menu stays on screen", () => {
  test("the stylesheet lets the menus out of the grid's scroller: they are fixed, placed by the page", () => {
    const css = fs.readFileSync(path.join(REPO_ROOT, "web", "tagpup", "style.css"), "utf8");
    const rule = css.match(/\n\.radio-menu \{([^}]*)\}/);
    assert.ok(rule, "the radio menus' rule");
    assert.match(rule[1], /position:\s*fixed;/, "a menu absolute in the grid's column is cut off where the column scrolls");
  });

  test("Showing by the column's left edge and the head's menu by its right edge open whole, clear of the details panel", async (t) => {
    const ctx = await openGathering(t);
    const layout = gatheringLayout();
    drawn(ctx, layout);
    assert.ok(!ctx.document.getElementById("gather-strip").classList.contains("hidden"), "the gathering's strip is shown");

    press(ctx, ctx.document.getElementById("btn-gather-showing"));
    assert.ok(shown(ctx, "gather-showing-menu"));
    const showing = onScreen(ctx, layout, "gather-showing-menu", "btn-gather-showing", "Showing");
    assert.equal(showing.left, 212, "no room to its left: it lines up with its button's left edge");

    press(ctx, ctx.document.getElementById("btn-gather-menu"));
    assert.ok(shown(ctx, "gather-menu") && !shown(ctx, "gather-showing-menu"), "the head's menu open, Showing closed");
    const more = onScreen(ctx, layout, "gather-menu", "btn-gather-menu", "the head's menu");
    assert.equal(more.right, 612, "no room to its right: it lines up with its button's right edge");
  });

  test("the window narrowed or the grid scrolled while a menu is open: it follows, still whole", async (t) => {
    const ctx = await openGathering(t);
    const layout = gatheringLayout();
    drawn(ctx, layout);
    press(ctx, ctx.document.getElementById("btn-gather-menu"));
    layout.window = windowOf(920, 540);
    layout.buttons["btn-gather-menu"] = box(506, 60, 26, 28);
    ctx.window.dispatchEvent(new ctx.window.Event("resize"));
    assert.equal(onScreen(ctx, layout, "gather-menu", "btn-gather-menu", "after the window narrowed").right, 532);

    press(ctx, ctx.document.getElementById("btn-gather-showing"));
    assert.ok(!shown(ctx, "gather-menu"), "the head's menu closed");
    layout.buttons["btn-gather-showing"] = box(212, 120, 110, 28);   // the grid scrolled 60 up, the strip with it
    ctx.document.getElementById("folder-view-main").dispatchEvent(new ctx.window.Event("scroll"));
    onScreen(ctx, layout, "gather-showing-menu", "btn-gather-showing", "Showing after the grid scrolled");
  });

  test("the grid wheeled until the button has left the room above: the open menu stays whole in the room", async (t) => {
    const ctx = await openGathering(t);
    const layout = gatheringLayout();
    drawn(ctx, layout);
    press(ctx, ctx.document.getElementById("btn-gather-showing"));
    layout.buttons["btn-gather-showing"] = box(212, -120, 110, 28);   // the grid scrolled 300 up, the button with it
    ctx.document.getElementById("folder-view-main").dispatchEvent(new ctx.window.Event("scroll"));
    const menu = ctx.document.getElementById("gather-showing-menu").getBoundingClientRect();
    assert.ok(menu.top >= 0 && menu.bottom <= layout.window.height, `the menu at [${menu.top}, ${menu.bottom}] runs off the window`);
  });

  test("the two menus opened and closed fast: the open one beside its own button, the closed one left alone", async (t) => {
    const ctx = await openGathering(t);
    const layout = gatheringLayout();
    drawn(ctx, layout);
    const showingButton = ctx.document.getElementById("btn-gather-showing");
    const moreButton = ctx.document.getElementById("btn-gather-menu");
    for (const button of [showingButton, moreButton, showingButton, showingButton, moreButton, moreButton, moreButton]) press(ctx, button);
    assert.ok(shown(ctx, "gather-menu") && !shown(ctx, "gather-showing-menu"), "the last press opened the head's menu alone");
    onScreen(ctx, layout, "gather-menu", "btn-gather-menu", "the head's menu");
    const closed = ctx.document.getElementById("gather-showing-menu");
    const left = closed.style.left;
    layout.buttons["btn-gather-showing"] = box(300, 180, 110, 28);
    ctx.window.dispatchEvent(new ctx.window.Event("resize"));
    assert.equal(closed.style.left, left, "a closed menu is not placed again");
    onScreen(ctx, layout, "gather-menu", "btn-gather-menu", "the head's menu after the resize");
  });

  test("a library view's Sort by and Actions open as they did: under their buttons, lined up right and left", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=year&value=2026" });
    const layout = {
      window: windowOf(1000, 620),
      buttons: { "btn-sort-by": box(440, 40, 120, 28), "btn-view-actions": box(220, 40, 80, 28) },
      menus: { "sort-menu": [190, 200, "btn-sort-by"], "view-actions-menu": [220, 120, "btn-view-actions"] },
    };
    drawn(ctx, layout);
    press(ctx, ctx.document.getElementById("btn-sort-by"));
    assert.ok(shown(ctx, "sort-menu"));
    assert.equal(onScreen(ctx, layout, "sort-menu", "btn-sort-by", "Sort by").right, 560, "with its button's right edge");
    press(ctx, ctx.document.getElementById("btn-view-actions"));
    assert.ok(shown(ctx, "view-actions-menu") && !shown(ctx, "sort-menu"));
    assert.equal(onScreen(ctx, layout, "view-actions-menu", "btn-view-actions", "Actions").left, 220, "with its button's left edge");
  });
});
