/**
 * The owner's review of the library views (docs/findings.md #671-#673): several rows of the navigator selected at once in every
 * tab -- click, Ctrl-click, Shift-click, Ctrl+A -- and the grid the union of them; selecting a row selects the rows under it,
 * and Ctrl-click takes one of those off while the row's own photos stay; the People tab under the branches people are filed
 * in; and one sort, Date taken or Name either way, for every tab. The address holds all of it, so Back, Forward and a bookmark
 * restore it. The library is invented at photo_index's size (view-page.mjs) and every name in it is fictional.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { closeAllApps, click, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors, personRow, syntheticDates, syntheticKeywords } from "./view-page.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

const YEAR = new Date().getFullYear();

/**
 * The source the last ids request named: { kind, value (a union's list), order }. A union is POSTed in a body (#696), any
 * other source asked by its address's words.
 */
function asked(ctx) {
  const call = ctx.server.calls.filter((each) => each.url.includes("/api/library/ids")).at(-1);
  if (call.method === "POST") {
    assert.equal(call.body.kind, "any_of", "only a union is posted");
    return { kind: call.body.kind, value: call.body.value, order: call.body.order ?? null, recursive: null };
  }
  const query = new URLSearchParams(call.url.split("?")[1]);
  const kind = query.get("kind");
  assert.notEqual(kind, "any_of", "a union is never put in a request's address");
  return { kind, value: query.get("value") ?? query.get("folder"), order: query.get("order"), recursive: query.get("recursive") };
}

async function filter(ctx, name, text) {
  const input = ctx.document.querySelector(`#nav-panel-${name} .nav-filter`);
  input.value = text;
  input.dispatchEvent(new ctx.window.Event("input"));
  await ctx.settle(200);
}

describe("several rows at once", () => {
  test("Dates: filter to July, Shift-click the first and the last: every July, one request, the address holds it", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    await ctx.openTab("dates");
    await filter(ctx, "dates", "July");
    const julys = ctx.rows("dates");
    assert.ok(julys.length >= 57, "a July for each year");
    assert.ok(julys.every((row) => row.querySelector(".nav-label").textContent === "July"));
    click(ctx.window, julys[0]);
    await ctx.settle();
    const before = ctx.idsAsked.length;
    click(ctx.window, julys.at(-1), { shiftKey: true });
    await ctx.settle();
    assert.equal(ctx.idsAsked.length, before + 1, "one request for the union");
    const source = asked(ctx);
    assert.equal(source.kind, "any_of");
    assert.equal(source.value.length, julys.length);
    assert.ok(source.value.every((m) => m.kind === "month" && m.value.endsWith("-07")));
    assert.equal(ctx.selectedRows("dates").length, julys.length, "every July is shown selected");
    assert.match(ctx.window.location.search, /view=any_of/);
    assert.match(ctx.stripText(), /July \d{4}, July \d{4}, July \d{4} and \d+ more/);
    // Back to the one July, Forward to all of them.
    const all = ctx.window.location.search;
    await ctx.popTo(`?view=month&value=${YEAR}-07`);
    assert.equal(ctx.selectedRows("dates").length, 1);
    await ctx.popTo(all);
    assert.equal(ctx.state.library.kind, "any_of");
    assert.equal(ctx.selectedRows("dates").length, julys.length);
  });

  test("Ctrl-click adds a row and takes it away; the last row selected stays, and says why", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    await ctx.openTab("people");
    const [first, second] = ctx.rows("people");
    click(ctx.window, first);
    await ctx.settle();
    click(ctx.window, second, { ctrlKey: true });
    await ctx.settle();
    assert.deepEqual(asked(ctx).value.map((m) => m.kind), ["person", "person"]);
    assert.equal(ctx.selectedRows("people").length, 2);
    click(ctx.window, first, { ctrlKey: true });
    await ctx.settle();
    assert.equal(asked(ctx).kind, "person", "a union of one is that person");
    assert.equal(asked(ctx).value, "People/" + second.querySelector(".nav-label").textContent, "a person is asked for by their tag");
    const requests = ctx.idsAsked.length;
    click(ctx.window, second, { ctrlKey: true });
    await ctx.settle();
    assert.equal(ctx.idsAsked.length, requests, "nothing would be left: nothing is asked");
    assert.match(ctx.status("people"), /One row at least stays selected/);
    assert.equal(ctx.selectedRows("people").length, 1);
  });

  test("rapid Ctrl-clicks, no answer awaited between them, each add to the union; only the last view's order is used", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    await ctx.openTab("people");
    ctx.hold.ids = true;
    const rows = ctx.rows("people");
    click(ctx.window, rows[0]);
    click(ctx.window, rows[1], { ctrlKey: true });
    click(ctx.window, rows[2], { ctrlKey: true });
    click(ctx.window, rows[3], { ctrlKey: true });
    ctx.hold.ids = false;
    await ctx.release("ids");
    await ctx.settle();
    assert.equal(asked(ctx).value.length, 4);
    assert.equal(ctx.state.library.value.length, 4);
    assert.equal(ctx.state.library.status, "ready");
    assert.equal(ctx.selectedRows("people").length, 4);
  });

  test("a parent selects its children; Ctrl-click takes one off and the parent's own photos stay in", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    click(ctx.window, ctx.rows("folders")[0]);   // the library folder: opened, and every folder under it selected
    await ctx.settle();
    click(ctx.window, ctx.rowByLabel("folders", "1990"));
    await ctx.settle();
    assert.deepEqual(asked(ctx), { kind: "folder", value: "D:\\Library\\1990", order: null, recursive: "1" });
    const events = ctx.rows("folders").filter((row) => row.getAttribute("aria-level") === "3");
    assert.equal(events.length, 68, "a click opens the branch");
    assert.ok(events.every((row) => row.getAttribute("aria-selected") === "true"), "its children are shown selected");
    const seventh = ctx.rowByLabel("folders", "Event 07");
    click(ctx.window, seventh, { ctrlKey: true });
    await ctx.settle();
    const source = asked(ctx);
    assert.equal(source.kind, "any_of");
    assert.deepEqual(source.value[0], { kind: "folder", value: "D:\\Library\\1990" }, "the year's own photos, not its subfolders");
    assert.equal(source.value.length, 1 + 67);
    assert.ok(!source.value.some((m) => m.value.endsWith("Event 07")));
    assert.equal(ctx.rowByLabel("folders", "1990").getAttribute("aria-selected"), "true", "the parent stays selected");
    assert.equal(seventh.getAttribute("aria-selected"), "false");
    // And back on: the whole year again, one source.
    click(ctx.window, seventh, { ctrlKey: true });
    await ctx.settle();
    assert.deepEqual(asked(ctx), { kind: "folder", value: "D:\\Library\\1990", order: null, recursive: "1" });
  });

  test("Keywords: a branch with one keyword under it taken off is the branch's own node and the others", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=keyword&value=Trips" });
    assert.equal(ctx.state.nav.tab, "keywords");
    click(ctx.window, ctx.rowByLabel("keywords", "Trips").querySelector(".nav-twisty"));
    click(ctx.window, ctx.rowByLabel("keywords", "Group 03"), { ctrlKey: true });
    await ctx.settle();
    const source = asked(ctx);
    assert.equal(source.kind, "any_of");
    assert.deepEqual(source.value[0], { kind: "keyword_only", value: "Trips" });
    assert.equal(source.value.filter((m) => m.kind === "keyword").length, 29);
  });

  test("Ctrl+A selects every row drawn: the whole folder tree is the one top folder with its subfolders", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    const top = ctx.rows("folders")[0];
    top.focus();
    ctx.key(top, "a", { ctrlKey: true });
    await ctx.settle();
    assert.deepEqual(asked(ctx), { kind: "folder", value: "D:\\Library", order: null, recursive: "1" });
  });

  test("more rows than a view shows at once: a sentence, and nothing asked", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    await filter(ctx, "folders", "Event");
    assert.ok(ctx.rows("folders").length > 1000);
    const before = ctx.idsAsked.length;
    ctx.rows("folders")[0].focus();
    ctx.key(ctx.rows("folders")[0], "a", { ctrlKey: true });
    await ctx.settle();
    assert.equal(ctx.idsAsked.length, before);
    assert.match(ctx.status("folders"), /selects 2,705 rows; a view shows at most 1,000 at once/);
  });

  test("rows whose union is too long for the page's address: a sentence and no request, though under 1,000 (#696)", async (t) => {
    const share = "\\\\photo-server-in-the-hall\\family-pictures-archive";
    const folders = [{ path: share, name: "family-pictures-archive", parent: null, direct: 0, recursive: 0 }];
    for (let i = 0; i < 600; i++) {
      folders.push({ path: `${share}\\${String(i).padStart(4, "0")} ${"a long event name ".repeat(6)}`, name: `${String(i).padStart(4, "0")} event`, parent: share, direct: 1, recursive: 1 });
    }
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: { folders: { folders } } });
    await filter(ctx, "folders", "event");
    assert.equal(ctx.rows("folders").length, 600);
    const before = ctx.idsAsked.length;
    ctx.rows("folders")[0].focus();
    ctx.key(ctx.rows("folders")[0], "a", { ctrlKey: true });
    await ctx.settle();
    assert.equal(ctx.idsAsked.length, before, "nothing asked");
    assert.match(ctx.status("folders"), /600 rows are too many to name in the page's address/);
    // 300 of them fit: the address is under the limit, and the union goes in a body.
    click(ctx.window, ctx.rows("folders")[0]);
    await ctx.settle();
    click(ctx.window, ctx.rows("folders")[299], { shiftKey: true });
    await ctx.settle();
    assert.equal(asked(ctx).value.length, 300);
    assert.ok(ctx.window.location.search.length < ctx.module("library-source.js").MAX_ADDRESS);
  });

  test("Ctrl-click in another tab adds to the same union; switching tabs keeps the selection", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=month&value=${YEAR - 1}-07` });
    assert.equal(ctx.state.nav.tab, "dates");
    await ctx.openTab("people");
    assert.equal(ctx.state.library.kind, "month", "showing another tab changes nothing");
    click(ctx.window, ctx.rows("people")[0], { ctrlKey: true });
    await ctx.settle();
    assert.deepEqual(asked(ctx).value.map((m) => m.kind), ["month", "person"]);
    assert.equal(ctx.state.nav.tab, "people", "the tab clicked in stays");
    await ctx.openTab("dates");
    assert.equal(ctx.selectedRows("dates").length, 1, "each tab shows its own rows of the union");
    // A plain click anywhere starts again.
    await ctx.openTab("people");
    click(ctx.window, ctx.rows("people")[3]);
    await ctx.settle();
    assert.equal(asked(ctx).kind, "person");
  });

  test("a row the filter hides stays selected, and the section says so", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    await ctx.openTab("people");
    click(ctx.window, ctx.rows("people")[0]);
    await ctx.settle();
    click(ctx.window, ctx.rows("people")[1], { ctrlKey: true });
    await ctx.settle();
    const name = ctx.rows("people")[1].querySelector(".nav-label").textContent;
    await filter(ctx, "people", name);
    assert.match(ctx.note("people"), /1 selected row is hidden by the filter and still selected/);
    assert.equal(ctx.state.library.kind, "any_of");
  });

  test("a bookmark of a union opens it, a row the library no longer has is left out, and a bad one says so", async (t) => {
    const value = JSON.stringify([{ kind: "keyword", value: "Trips/Group 03" }, { kind: "keyword", value: "Gone/Long ago" },
      { kind: "month", value: `${YEAR - 2}-06` }]);
    const ctx = await loadViewPage(t, { search: `?view=any_of&value=${encodeURIComponent(value)}&order=name-desc` });
    assert.equal(ctx.state.library.kind, "any_of");
    assert.equal(asked(ctx).order, "name-desc");
    assert.equal(ctx.state.nav.tab, "keywords");
    assert.equal(ctx.selectedRows("keywords")[0].querySelector(".nav-label").textContent, "Group 03");
    await ctx.openTab("dates");
    assert.equal(ctx.selectedRows("dates")[0].querySelector(".nav-label").textContent, "June");
    assert.equal(ctx.document.getElementById("btn-sort-by").getAttribute("aria-label"), "Sort by: File name, descending");
    for (const bad of ["not json", "[]", JSON.stringify([{ kind: "any_of", value: "[]" }]), JSON.stringify([{ kind: "month", value: "June" }])]) {
      const broken = await loadViewPage(t, { search: `?view=any_of&value=${encodeURIComponent(bad)}` });
      assert.equal(broken.state.library.invalid, true, bad);
      assert.equal(broken.idsAsked.length, 0, "no request");
    }
  });

  test("a Select all of the grid on a union sends the union as its source, not 68,000 ids", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", ids: Array.from({ length: 400 }, (_, i) => i + 1) });
    await ctx.openTab("dates");
    await filter(ctx, "dates", "July");
    click(ctx.window, ctx.rows("dates")[0]);
    await ctx.settle();
    click(ctx.window, ctx.rows("dates")[3], { shiftKey: true });
    await ctx.settle();
    ctx.document.getElementById("select-all-thumbnails").click();
    const request = ctx.module("selected.js").selectionRequest();
    assert.equal(request.ok, true);
    assert.equal(request.body.source.kind, "any_of");
    assert.equal(request.body.source.value.length, 4);
    assert.deepEqual([...request.body.excluded], []);
  });
});

describe("the People under their branches", () => {
  const groups = [
    { tag: "Family", name: "Family", parent: null, count: 30 },
    { tag: "Family/Immediate", name: "Immediate", parent: "Family", count: 20 },
    { tag: "Family/Cousins", name: "Cousins", parent: "Family", count: 15 },
    { tag: "Friends", name: "Friends", parent: null, count: 9 },
  ];
  const people = [
    personRow(1, "Rowan Thackeray", 12, "Family/Immediate"), personRow(2, "Wren Halloway", 10, "Family/Immediate"),
    personRow(3, "Hazel Brookmire", 15, "Family/Cousins"), personRow(4, "Orla Pemberley", 9, "Friends"),
    personRow(5, "Ash Gantry", 3, null),
  ];
  const navigator = { people: { people, groups, unfiled: 3 } };

  test("the people are under their branches as the tree nests them, open, with the ones not filed at the end", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator });
    await ctx.openTab("people");
    const shown = ctx.rows("people").map((row) => `${row.getAttribute("aria-level")}:${row.querySelector(".nav-label").textContent}`);
    assert.deepEqual(shown, ["1:Family", "2:Cousins", "3:Hazel Brookmire", "2:Immediate", "3:Rowan Thackeray", "3:Wren Halloway",
      "1:Friends", "2:Orla Pemberley", "1:Not filed in the tag tree", "2:Ash Gantry"]);
    assert.equal(ctx.rowByLabel("people", "Family").querySelector(".nav-count").textContent, "30", "each photo once");
    assert.match(ctx.rowByLabel("people", "Immediate").title, /Family\/Immediate\n2 people/);
  });

  test("a branch's row selects its people: the view is the union of them", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator });
    await ctx.openTab("people");
    click(ctx.window, ctx.rowByLabel("people", "Family"));
    await ctx.settle();
    const source = asked(ctx);
    assert.equal(source.kind, "any_of");
    assert.deepEqual(source.value.map((m) => m.value).sort(), ["Family/Cousins/Hazel Brookmire", "Family/Immediate/Rowan Thackeray", "Family/Immediate/Wren Halloway"]);
    assert.equal(ctx.selectedRows("people").length, 6, "the branch, its two branches and its three people");
    click(ctx.window, ctx.rowByLabel("people", "Wren Halloway"), { ctrlKey: true });
    await ctx.settle();
    assert.deepEqual(asked(ctx).value.map((m) => m.value).sort(), ["Family/Cousins/Hazel Brookmire", "Family/Immediate/Rowan Thackeray"]);
  });

  test("a person opened from the address is found under their branch, and the filter finds people with their place", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=person&value=friends%2Forla%20pemberley", navigator });
    assert.equal(ctx.state.nav.tab, "people");
    // Orla is the only person of Friends: the branch, holding nothing of its own, is all selected too.
    assert.deepEqual(ctx.selectedRows("people").map((row) => row.querySelector(".nav-label").textContent), ["Friends", "Orla Pemberley"]);
    await filter(ctx, "people", "rowan");
    assert.deepEqual(ctx.rows("people").map((row) => row.querySelector(".nav-hint").textContent), ["Family/Immediate"]);
  });
});

describe("two people called alike", () => {
  // The route's rows as the server answers them (tests/test_selection_scenarios.py): each person keyed by their id,
  // a name two people have marked `shared` with the tag that tells them apart.
  const groups = [
    { tag: "Family", name: "Family", parent: null, count: 5 },
    { tag: "Family/Ingersoll", name: "Ingersoll", parent: "Family", count: 2 },
    { tag: "Family/Thackeray", name: "Thackeray", parent: "Family", count: 3 },
  ];
  const sam = (id, group, count) => ({
    name: "Sam", count, group: `Family/${group}`, person_id: id,
    person: { id, name: "Sam", tag: `Family/${group}/Sam` },
  });
  const navigator = { people: { people: [sam(12, "Ingersoll", 2), sam(10, "Thackeray", 3)], groups, unfiled: 0 } };

  test("each is a row of their own, and a click opens exactly that person's photos, by their tag", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator });
    await ctx.openTab("people");
    const rows = ctx.rows("people").filter((row) => row.querySelector(".nav-label").textContent === "Sam");
    assert.equal(rows.length, 2, "not one row for the two");
    assert.equal(new Set(rows.map((row) => row.dataset.row)).size, 2, "two ids");
    click(ctx.window, rows[1]);
    await ctx.settle();
    assert.deepEqual([asked(ctx).kind, asked(ctx).value], ["person", "Family/Thackeray/Sam"]);
    assert.equal(ctx.selectedRows("people").filter((row) => row.querySelector(".nav-label").textContent === "Sam").length, 1,
      "only that Sam is shown selected");
  });

  test("an address that names one of them by tag opens the navigator on that person", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=person&value=Family%2FIngersoll%2FSam", navigator });
    assert.equal(ctx.state.nav.tab, "people");
    const selected = ctx.selectedRows("people").map((row) => row.querySelector(".nav-count").textContent);
    assert.ok(selected.includes("2") && !selected.includes("3"), "the Ingersoll Sam, not the Thackeray one: " + selected);
  });
});

describe("the sort", () => {
  test("the order a view was read in is the one the next row is opened in, from any tab; Back restores the one before", async (t) => {
    const ctx = await loadViewPage(t, { search: `?view=year&value=${YEAR - 1}&order=name` });
    assert.equal(ctx.state.nav.order, "name");
    await ctx.openTab("people");
    click(ctx.window, ctx.rows("people")[0]);
    await ctx.settle();
    assert.equal(asked(ctx).order, "name");
    await ctx.popTo(`?view=year&value=${YEAR - 1}`);
    assert.equal(asked(ctx).order, null);
    assert.equal(ctx.state.nav.order, "taken-desc");
  });

  test("an order an address names that is none is a sentence, not a request", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all&order=sideways" });
    assert.equal(ctx.state.library.invalid, true);
    assert.equal(ctx.idsAsked.length, 0);
    assert.match(ctx.document.getElementById("thumbnails-grid").textContent, /an order \(.sideways.\) that TagPup does not know/);
  });

  test("the sidebar has no sort of its own any more: it is the view's header's Sort by (#714)", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    assert.equal(ctx.document.getElementById("nav-sort"), null);
    assert.equal(ctx.pane("library").querySelector("select"), null);
  });
});

describe("No tag: the photos with no keyword (#2837)", () => {
  const withUntagged = (n) => ({ keywords: { keywords: syntheticKeywords(), untagged: n } });
  const labels = (rows) => rows.map((row) => row.querySelector(".nav-label").textContent);

  test("the Keywords tree ends with No tag and its count; a click opens its photos, the address naming no value", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: withUntagged(37) });
    await ctx.openTab("keywords");
    const row = ctx.rows("keywords").at(-1);
    assert.equal(row.querySelector(".nav-label").textContent, "No tag");
    assert.equal(row.querySelector(".nav-count").textContent, "37");
    click(ctx.window, row);
    await ctx.settle();
    assert.deepEqual(asked(ctx), { kind: "untagged", value: null, order: null, recursive: null });
    assert.equal(ctx.window.location.search, "?view=untagged");
    assert.match(ctx.stripText(), /Photos with no tag/);
  });

  test("Ctrl-click adds No tag to a keyword: one request for the union; Back and Forward restore the rows", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=keyword&value=Trips", navigator: withUntagged(37) });
    assert.equal(ctx.state.nav.tab, "keywords");
    const before = ctx.idsAsked.length;
    click(ctx.window, ctx.rowByLabel("keywords", "No tag"), { ctrlKey: true });
    await ctx.settle();
    assert.equal(ctx.idsAsked.length, before + 1);
    const source = asked(ctx);
    assert.equal(source.kind, "any_of");
    assert.deepEqual(source.value, [{ kind: "keyword", value: "Trips" }, { kind: "untagged", value: null }]);
    assert.deepEqual(labels(ctx.selectedRows("keywords")), ["Trips", "No tag"]);
    const both = ctx.window.location.search;
    await ctx.popTo("?view=untagged");
    assert.deepEqual(labels(ctx.selectedRows("keywords")), ["No tag"]);
    await ctx.popTo(both);
    assert.deepEqual(labels(ctx.selectedRows("keywords")), ["Trips", "No tag"]);
  });

  test("a bookmark of ?view=untagged opens the Keywords tab on its row, and the filter finds it by its words", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=untagged", navigator: withUntagged(37) });
    assert.equal(ctx.state.nav.tab, "keywords");
    assert.deepEqual(labels(ctx.selectedRows("keywords")), ["No tag"]);
    assert.deepEqual(asked(ctx), { kind: "untagged", value: null, order: null, recursive: null });
    for (const typed of ["no tag", "untagged"]) {
      await filter(ctx, "keywords", typed);
      assert.deepEqual(labels(ctx.rows("keywords")), ["No tag"], typed);
    }
  });

  test("a library whose every photo has a tag draws no No tag row, nor finds one", async (t) => {
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: withUntagged(0) });
    await ctx.openTab("keywords");
    assert.ok(!labels(ctx.rows("keywords")).includes("No tag"));
    await filter(ctx, "keywords", "no tag");
    assert.deepEqual(labels(ctx.rows("keywords")), []);
  });
});

describe("the model, alone", () => {
  test("compress gives the fewest sources and selectedRows gives the rows back", async (t) => {
    const ctx = await loadViewPage(t);
    const m = ctx.module("navigator-model.js");
    const dates = m.indexDates(syntheticDates(2026), 2026);
    const tree = m.rowTree("dates", dates);
    const year = m.withRowsUnder(tree, ["y:2020"]);
    assert.equal(JSON.stringify(m.compress(tree, year)), JSON.stringify([{ kind: "year", value: "2020", recursive: false }]));
    year.delete("m:2020-03");
    const parts = m.compress(tree, year);
    assert.equal(parts.length, 12, "eleven months and the Other of the year");
    assert.ok(parts.some((p) => p.kind === "year_other"));
    const back = m.selectedRows("dates", dates, m.specOfMembers(parts)).rows;
    assert.ok(!back.has("m:2020-03") && back.has("m:2020-04") && back.has("o:2020"));
    assert.equal(m.specOfMembers([]), null);
    const keywords = m.indexKeywords(syntheticKeywords(), 12);
    const kTree = m.rowTree("keywords", keywords);
    assert.equal(kTree.tops.at(-1), m.UNTAGGED_ID, "No tag is the tree's last row");
    const untagged = { kind: "untagged", value: null, recursive: false };
    assert.equal(JSON.stringify(m.compress(kTree, new Set([m.UNTAGGED_ID]))), JSON.stringify([untagged]));
    assert.deepEqual([...m.selectedRows("keywords", keywords, untagged).rows], [m.UNTAGGED_ID]);
    assert.equal(m.sectionOf(untagged), "keywords");
    assert.equal(m.locate("keywords", m.indexKeywords(syntheticKeywords(), 0), untagged), null, "no row when none");
  });
});
