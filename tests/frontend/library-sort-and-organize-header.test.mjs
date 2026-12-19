/**
 * The owner's second review of the library views (docs/findings.md #713-#714): one floating header for a view or a folder;
 * Sort by in it, a menu of the field and the direction. (#712, "Folders to Organize" switching the sidebar, went with the
 * switch and the list in cut 1-4: docs/plans/workbench-cut-1-tree-lists-the-disk.md.)
 * Fictional names only: the real library is photographs of real people, many of them minors.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT, closeAllApps, click, openFolder, testClock } from "./harness.mjs";
import { GRID_TOP, STRIDE, loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

const el = (ctx, id) => ctx.document.getElementById(id);
const range = (n, from = 1) => Array.from({ length: n }, (_, i) => from + i);

describe("#713: one floating header for a library view", () => {
  const css = fs.readFileSync(path.join(REPO_ROOT, "web", "tagpup", "style.css"), "utf8");
  const rule = (selector) => {
    const at = css.indexOf(`${selector} {`);
    assert.ok(at >= 0, `style.css has ${selector}`);
    return css.slice(at, css.indexOf("}", at));
  };
  const top = (ctx) => el(ctx, "folder-view-top");

  test("the header holds the title, the total, Refresh view as an icon, and the view's actions; no second title", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=person&value=Wren%20Halloway", ids: range(40) });
    assert.ok(top(ctx).classList.contains("in-library-view"));
    assert.match(rule(".folder-view-top"), /position: sticky;/);
    assert.equal(el(ctx, "library-strip-source").textContent, "Photos of Wren Halloway");
    assert.deepEqual([...top(ctx).querySelectorAll("h2")], [el(ctx, "library-strip-source")], "no second \"Photos of\" that scrolls away");
    for (const id of ["library-strip", "btn-library-refresh", "select-all-thumbnails", "btn-view-actions",
      "btn-delete-selection", "selected-thumbnails-count", "btn-size-small"]) {
      assert.ok(top(ctx).contains(el(ctx, id)), `${id} is in the one header`);
    }
    const refresh = el(ctx, "btn-library-refresh");
    assert.equal(refresh.getAttribute("aria-label"), "Refresh view");
    assert.match(refresh.title, /^Refresh view: /);
    assert.equal(refresh.querySelector("[aria-hidden='true']").textContent.length, 1, "an icon, hidden from a screen reader");
    click(ctx.window, refresh);
    await ctx.settle();
    assert.equal(ctx.idsAsked.length, 2, "it asks the library again");
  });

  // The head is two thin rows (owner, 2026-12-11): the folder's name, its count and where it stands; then one toolbar, the
  // selection on the left, Actions, and how the grid is shown on the right.
  test("a folder's head: the name and its count on one row, the toolbar on the next; Actions holds the folder's verbs", async (t) => {
    const ctx = await loadViewPage(t, { search: "" });
    await openFolder(ctx, "D:\\Library\\2020\\Event 01");
    await ctx.settle(60);
    const strip = el(ctx, "library-strip");
    const toolbar = top(ctx).querySelector(".folder-view-actions");
    assert.equal(el(ctx, "library-strip-source").textContent, "Event 01", "the last name of the path");
    assert.equal(el(ctx, "library-strip-source").title, "D:\\Library\\2020\\Event 01", "the whole path is its tooltip");
    assert.ok(strip.contains(el(ctx, "library-strip-total")), "the count is on the name's row");
    for (const id of ["select-all-thumbnails", "btn-view-actions", "btn-library-refresh", "btn-filter-media", "btn-sort-by",
      "btn-size-small", "btn-toggle-timeshift"]) {
      assert.ok(toolbar.contains(el(ctx, id)) && !strip.contains(el(ctx, id)), `${id} is on the toolbar`);
    }
    assert.ok(!el(ctx, "select-all-thumbnails").checked);
    assert.equal(el(ctx, "selected-thumbnails-count").textContent, "Select all", "nothing selected: what the box is for");
    assert.ok(el(ctx, "btn-delete-selection").classList.contains("hidden"), "nothing selected: no Delete");

    const menu = el(ctx, "view-actions-menu");
    for (const id of ["btn-suggest-tags", "btn-show-in-library", "btn-toggle-rename"]) {
      assert.ok(menu.contains(el(ctx, id)), `${id} is in Actions`);
    }
    assert.ok(menu.classList.contains("hidden"));
    click(ctx.window, el(ctx, "btn-view-actions"));
    assert.ok(!menu.classList.contains("hidden"), "Actions opens");
    assert.equal(el(ctx, "btn-view-actions").getAttribute("aria-expanded"), "true");
    menu.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    assert.ok(menu.classList.contains("hidden"), "Escape closes it");
    assert.equal(ctx.document.activeElement, el(ctx, "btn-view-actions"), "the focus is back on its button");

    el(ctx, "select-all-thumbnails").click();
    assert.ok(el(ctx, "select-all-thumbnails").checked, "all selected: ticked");
    assert.match(el(ctx, "selected-thumbnails-count").textContent, /^\d+ selected$/);
    assert.ok(!el(ctx, "btn-delete-selection").classList.contains("hidden"), "something selected: Delete");
    el(ctx, "select-all-thumbnails").click();
    assert.ok(!el(ctx, "select-all-thumbnails").checked, "then none");
    assert.ok(el(ctx, "btn-delete-selection").classList.contains("hidden"));
  });

  test("a folder wears the same one head as a view, held in place by the one sticky rule", async (t) => {
    const ctx = await loadViewPage(t, { search: "" });
    await openFolder(ctx, "D:\\Library\\2020\\Event 01");
    await ctx.settle(60);
    // The one rule that makes the header stay is on the wrapper, not on the head's class.
    const base = rule(".folder-view-top");
    assert.match(base, /position: sticky;/);
    assert.match(base, /top: -20px;/);
    assert.doesNotMatch(base, /background/, "nothing painted behind the head when nothing is open");
    assert.match(rule(".folder-view-top.in-library-view"), /background: var\(--bg-secondary\)/, "the grid does not show through it");
    assert.doesNotMatch(rule(".folder-view-top.in-library-view"), /position: sticky;/, "no second mechanism");
    assert.ok(top(ctx).classList.contains("in-library-view"), "a folder's head is the view's");
    assert.ok(!el(ctx, "library-strip").classList.contains("hidden"));
    assert.equal(el(ctx, "library-strip-source").textContent, "Event 01");
    assert.ok(el(ctx, "rename-panel").closest("#folder-view-main") === el(ctx, "folder-view-main"), "the panels scroll below it, in the same scroller");
    assert.ok(!top(ctx).contains(el(ctx, "rename-panel")), "an opened panel is not inside the header");
    ctx.module("library-view.js").openLibraryView({ kind: "all" });
    await ctx.settle();
    assert.ok(top(ctx).classList.contains("in-library-view"));
    ctx.module("library-view.js").closeLibraryView({ folder: "D:\\Library\\2020\\Event 01" });
    await ctx.settle(100);
    assert.ok(top(ctx).classList.contains("in-library-view"), "a view closed onto a folder keeps the one head");
    assert.equal(el(ctx, "library-strip-source").textContent, "Event 01");
  });

  test("a folder of 300 files: its list opens in a box of its own height, and the folder's strip is no part of the sticky head", async (t) => {
    const ctx = await loadViewPage(t, { search: "" });
    await openFolder(ctx, "D:\\Library\\2020\\Event 01");
    await ctx.settle(60);
    const strip = el(ctx, "folder-strip");
    assert.ok(!strip.classList.contains("hidden"), "a folder from the disk shows its strip");
    assert.ok(strip.contains(el(ctx, "photo-list")), "the file list is the strip's");
    assert.ok(!top(ctx).contains(strip), "the head that sticks over the grid does not carry the list");
    assert.ok(!el(ctx, "folder-view-content").contains(strip), "nor is it in what a photo open hides");
    // Opened, the list scrolls inside its box: a 300-row folder does not make the strip thousands of pixels tall.
    const list = rule(".folder-files .photo-list");
    assert.match(list, /max-height: min\(30vh, 16rem\);/);
    assert.match(list, /overflow-y: auto;/);
    assert.match(rule(".details-panel"), /flex-direction: column;/, "the grid or the photo fills what the strip leaves");
  });

  test("a card scrolled to by the keys is below the header and its gutter, however tall the header is", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", ids: range(400) });
    Object.defineProperty(top(ctx), "offsetHeight", { get: () => 92, configurable: true });
    ctx.state.grid.scrollToIndex(40, "start");
    assert.equal(ctx.here.scrollTop, GRID_TOP + 10 * STRIDE - (92 + 16));
    // Up from below: the card's row lands below the header, not under it.
    await ctx.scrollTo(GRID_TOP + 30 * STRIDE);
    ctx.state.grid.scrollToIndex(80, "nearest");
    assert.equal(ctx.here.scrollTop, GRID_TOP + 20 * STRIDE - (92 + 16));
  });
});

describe("#714: Sort by, in the header: the field and the direction", () => {
  const button = (ctx) => el(ctx, "btn-sort-by");
  const menu = (ctx) => el(ctx, "sort-menu");
  const items = (ctx) => [...menu(ctx).querySelectorAll("[role='menuitemradio']")];
  const item = (ctx, label) => items(ctx).find((each) => each.textContent === label);
  const checked = (ctx) => items(ctx).filter((each) => each.getAttribute("aria-checked") === "true").map((each) => each.textContent);
  const isOpen = (ctx) => !menu(ctx).classList.contains("hidden");
  const lastOrder = (ctx) => new URL(ctx.idsAsked.at(-1), "http://localhost").searchParams.get("order");
  const press = (ctx, key, target = ctx.document.activeElement) => ctx.key(target, key);

  test("two sections, each a radio group showing the current choice; the button says the order", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=keyword&value=Trips&order=name-desc" });
    assert.ok(el(ctx, "folder-view-top").contains(button(ctx)), "in the floating header");
    assert.ok(!el(ctx, "sidebar-pane-library").contains(button(ctx)), "not in the sidebar");
    assert.equal(button(ctx).getAttribute("aria-haspopup"), "menu");
    assert.equal(button(ctx).getAttribute("aria-label"), "Sort by: File name, descending");
    assert.match(button(ctx).textContent, /^Sort by: File name/);
    assert.ok(!isOpen(ctx));
    click(ctx.window, button(ctx));
    assert.ok(isOpen(ctx));
    assert.equal(button(ctx).getAttribute("aria-expanded"), "true");
    const groups = [...menu(ctx).querySelectorAll("[role='group']")];
    assert.deepEqual(groups.map((g) => [...g.querySelectorAll("[role='menuitemradio']")].map((i) => i.textContent)),
      [["Date Taken", "Title", "File name", "File size"], ["Ascending", "Descending"]]);
    assert.deepEqual(groups.map((g) => ctx.document.getElementById(g.getAttribute("aria-labelledby")).textContent), ["Sort by", "Order"]);
    assert.deepEqual(checked(ctx), ["File name", "Descending"]);
    assert.equal(ctx.document.activeElement, item(ctx, "File name"), "the focus on the field chosen");
  });

  test("Title starts A to Z; Descending keeps the field; each reads the view again, the address keeps it, Back returns", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all&order=taken-desc" });
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "Title"));
    await ctx.settle();
    assert.ok(!isOpen(ctx));
    assert.equal(ctx.document.activeElement, button(ctx), "the focus back on the button");
    assert.equal(lastOrder(ctx), "caption", "a field starts in its own direction: titles A to Z, whatever the dates were");
    assert.equal(new URLSearchParams(ctx.window.location.search).get("order"), "caption");
    assert.equal(ctx.state.nav.order, "caption", "and the next view is opened in it");
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "Descending"));
    await ctx.settle();
    assert.equal(lastOrder(ctx), "caption-desc");
    assert.equal(ctx.window.location.search, "?view=all&order=caption-desc");
    assert.equal(button(ctx).getAttribute("aria-label"), "Sort by: Title, descending");
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "Title"));
    await ctx.settle();
    assert.equal(lastOrder(ctx), "caption-desc", "the field shown chosen again keeps its direction");
    await ctx.popTo("?view=all&order=caption");
    assert.equal(lastOrder(ctx), "caption");
    assert.equal(button(ctx).getAttribute("aria-label"), "Sort by: Title, ascending");
  });

  test("the keys: ArrowDown opens on the field, arrows move through both sections, Enter chooses, Escape closes onto the button", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    const asked = ctx.idsAsked.length;
    button(ctx).focus();
    press(ctx, "ArrowDown");
    assert.ok(isOpen(ctx));
    assert.equal(ctx.document.activeElement, item(ctx, "Date Taken"));
    press(ctx, "ArrowUp");
    assert.equal(ctx.document.activeElement, item(ctx, "Descending"), "up from the first wraps to the last");
    press(ctx, "Home");
    press(ctx, "ArrowDown");
    press(ctx, "ArrowDown");
    assert.equal(ctx.document.activeElement, item(ctx, "File name"));
    press(ctx, "Escape");
    assert.ok(!isOpen(ctx));
    assert.equal(ctx.document.activeElement, button(ctx));
    assert.equal(ctx.idsAsked.length, asked, "Escape chooses nothing");
    press(ctx, "ArrowUp");
    assert.equal(ctx.document.activeElement, item(ctx, "Descending"), "ArrowUp opens on the direction chosen: newest first, the default");
    press(ctx, "ArrowUp");
    const enter = press(ctx, "Enter");
    assert.ok(enter.defaultPrevented);
    await ctx.settle();
    assert.equal(lastOrder(ctx), "taken", "oldest first, asked by name");
    assert.ok(!isOpen(ctx));
    assert.equal(ctx.document.activeElement, button(ctx));
  });

  test("the arrow keys in the menu do not step the open photo; Tab and a click outside close it", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    const before = ctx.photosAsked.length;
    click(ctx.window, button(ctx));
    press(ctx, "ArrowDown");
    press(ctx, "ArrowRight");
    press(ctx, "ArrowLeft");
    await ctx.settle(20);
    assert.equal(ctx.photosAsked.length, before);
    press(ctx, "Tab");
    assert.ok(!isOpen(ctx));
    click(ctx.window, button(ctx));
    assert.ok(isOpen(ctx));
    el(ctx, "thumbnails-grid").dispatchEvent(new ctx.window.MouseEvent("mousedown", { bubbles: true }));
    assert.ok(!isOpen(ctx));
    assert.equal(button(ctx).getAttribute("aria-expanded"), "false");
  });

  test("rapid clicks: the button toggles, the same choice asks for nothing, two choices read the last", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    const asked = ctx.idsAsked.length;
    for (let i = 0; i < 5; i++) click(ctx.window, button(ctx));
    assert.ok(isOpen(ctx), "five clicks: open");
    click(ctx.window, item(ctx, "Date Taken"));
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "Descending"));
    await ctx.settle();
    assert.equal(ctx.idsAsked.length, asked, "what is chosen already is not asked again");
    ctx.hold.ids = true;
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "File name"));
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "Title"));
    await ctx.settle(20);
    await ctx.release("ids");
    await ctx.settle();
    assert.equal(ctx.state.library.order, "caption", "the field chosen, A to Z");
    assert.equal(ctx.state.library.status, "ready", "the view is the last one chosen, and it is read");
    assert.equal(ctx.window.location.search, "?view=all&order=caption");
  });

  test("the menu open while the view changes under it (Back, a navigator row) closes, its focus back on the button", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    ctx.module("library-view.js").openLibraryView({ kind: "year", value: "2020" });
    await ctx.settle();
    click(ctx.window, button(ctx));
    assert.ok(isOpen(ctx));
    await ctx.popTo("?view=all");
    assert.ok(!isOpen(ctx), "drawn for the view that has gone");
    assert.equal(ctx.document.activeElement, button(ctx));
    click(ctx.window, button(ctx));
    ctx.module("library-view.js").closeLibraryView();
    await ctx.settle();
    assert.ok(!isOpen(ctx), "no view: no menu");
  });

  test("a sort chosen with unsaved edits in the open photo asks first; Cancel keeps the view, its order and the next view's", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", ids: range(40) });
    ctx.cardById(3).querySelector(".btn-thumbnail-detail").click();
    await ctx.settle(60);
    const title = el(ctx, "input-photo-title");
    title.value = "Unsaved";
    title.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    const asked = ctx.idsAsked.length;
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "Title"));
    await ctx.settle(60);
    const modal = ctx.document.querySelector(".unsaved-edits-modal");
    assert.ok(modal, "Save, Discard or Cancel");
    modal.querySelector("[data-choice='cancel']").click();
    await ctx.settle(60);
    assert.equal(ctx.idsAsked.length, asked);
    assert.equal(ctx.state.library.order, "taken-desc");
    assert.equal(ctx.state.nav.order, "taken-desc", "the next view is not read in an order that was never shown");
    assert.equal(ctx.window.location.search, "?view=all");
    assert.equal(button(ctx).getAttribute("aria-label"), "Sort by: Date Taken, descending");
  });

  test("a bookmark of the first review's orders opens in them; caption orders are the address's own", async (t) => {
    for (const [order, label] of [["taken", "Date Taken, ascending"], ["taken-desc", "Date Taken, descending"],
      ["name", "File name, ascending"], ["name-desc", "File name, descending"], ["caption", "Title, ascending"],
      ["caption-desc", "Title, descending"]]) {
      const ctx = await loadViewPage(t, { search: `?view=all&order=${order}` });
      assert.equal(ctx.state.library.invalid, undefined, order);
      assert.equal(lastOrder(ctx), order === "taken-desc" ? null : order, "the default, newest first, is not named");
      assert.equal(button(ctx).getAttribute("aria-label"), `Sort by: ${label}`);
    }
  });

  test("Videos, File size, Largest first: the order the server is asked, said in the field's own words", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all&media=video&order=taken-desc" });
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "File size"));
    await ctx.settle();
    assert.equal(lastOrder(ctx), "size-desc", "the direction kept");
    assert.equal(button(ctx).getAttribute("aria-label"), "Sort by: File size, largest first");
    click(ctx.window, button(ctx));
    assert.deepEqual(checked(ctx), ["File size", "Largest first"]);
    click(ctx.window, item(ctx, "Smallest first"));
    await ctx.settle();
    assert.equal(ctx.window.location.search.includes("order=size"), true);
    assert.equal(lastOrder(ctx), "size");
    click(ctx.window, button(ctx));
    click(ctx.window, item(ctx, "Date Taken"));
    await ctx.settle();
    click(ctx.window, button(ctx));
    assert.deepEqual(checked(ctx), ["Date Taken", "Descending"], "another field's directions in their own words again, newest first");
  });

  test("a view whose address is no view: Sort by is off and opens nothing", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all&order=sideways" });
    assert.equal(button(ctx).disabled, true);
    click(ctx.window, button(ctx));
    assert.ok(!isOpen(ctx));
  });

  test("a view in caption order: Select all and the tally name the source, as in any order", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=keyword&value=Trips&order=caption", ids: range(40) });
    el(ctx, "select-all-thumbnails").click();
    const request = ctx.module("selected.js").selectionRequest();
    assert.deepEqual(JSON.parse(JSON.stringify(request.body)), { source: { kind: "keyword", value: "Trips", recursive: false }, excluded: [] },
      "the selection names the source, never its order");
    await ctx.settle(700);
    const tallied = ctx.server.calls.filter((call) => call.url.includes("/selection/tally"));
    assert.equal(tallied.length, 1);
    assert.deepEqual(JSON.parse(JSON.stringify(tallied[0].body)).selection, JSON.parse(JSON.stringify(request.body)));
  });
});
