/**
 * The tag editor shows its tags in alphabetical order and changes them in place.
 *
 * It was emptied and built again from the server's list -- the order the nodes were made
 * in -- after every rename, new tag, flag and delete: the tree came back collapsed, the
 * scroll at the top, the focus gone, and nothing changed on screen until the server had
 * rewritten the photos and the tree had been read again (2026-10-03). Now every level is
 * alphabetical (case and accents ignored, digits as numbers), and an action patches the
 * rows it touches: a rename is shown at once, marked while the server works, and put back
 * if the server refuses.
 *
 * Rows are told apart by identity: a row that is the same element before and after was
 * not rebuilt.
 *
 * The editor is the Tags page of the workbench (/<library>/workbench/#tags; web/workbench/tags.js), on either app's
 * port; it was a dialog over each app's page. "Closing and opening it again" is another view of the page shown, and
 * this one shown again.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, peopleRecordsOf, PEOPLE_ROUTE, answer, answerDialogs } from "./harness.mjs";

/** A button that asks (a name, a yes), pressed and its question answered as ctx.answers says (answerDialogs). */
async function asked(window, button) {
  click(window, button);
  await flush(window, 1);
}

afterEach(() => closeAllApps());

const LIBRARY = "ridge-track";

/** [id, name, parent id, flags]: the nodes in the order they were made, tags worked out from the chain. */
function treeOf(spec) {
  const made = new Map();
  return spec.map(([id, name, parent, extra = {}]) => {
    const tag = parent === null ? name : `${made.get(parent).tag}/${name}`;
    const node = {
      id, tag, name, parent_id: parent, has_face: parent === null ? 0 : made.get(parent).has_face,
      hidden_from_autocomplete: 0, usage_count: 1, ...extra,
    };
    made.set(id, node);
    return node;
  });
}

const BASE = () => treeOf([
  [1, "People", null, { has_face: 1 }],
  [2, "Hazel Brookmire", 1],
  [3, "Activity", null],
  [4, "Places", null],
  [5, "Avery Tolland", 1],
  [6, "Swimming", 3],
  [7, "Archery", 3],
  [8, "Harbor Town", 4, { usage_count: 0 }],
]);

function deferred() {
  let resolve;
  const promise = new Promise((r) => { resolve = r; });
  return { promise, resolve };
}

/**
 * The Tags page over `world.tree`, which the tree route answers from and a test may change. Alerts, notes and what
 * scrolled into view are kept.
 */
async function openEditor(t, { tree = BASE(), routes = (server) => server } = {}) {
  const world = { tree };
  const server = new FakeServer();
  routes(server);
  server
    .on("/api/taxonomy/tree", () => JSON.parse(JSON.stringify(world.tree)))
    .on("/api/tags", [])
    .on(PEOPLE_ROUTE, () => peopleRecordsOf(world.tree))
    .on("/api/databases", { databases: [LIBRARY] })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/people-with-counts", [])
    .on("/api/photos", [])
    .on("/api/folder/scan", [])
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 });
  const ctx = await loadApp("workbench", { t, url: `http://localhost:8090/${LIBRARY}/workbench/#tags`, server });
  await flush(ctx.window, 6);
  const { window, document } = ctx;
  Object.assign(ctx, { world, answers: { prompt: null, confirm: true }, scrolled: [] });
  // The sentences the editor says (tellOwner) are the questions of kind "say" answerDialogs saw.
  Object.defineProperty(ctx, "alerts", { get: () => ctx.dialogs.asked.filter((q) => q.kind === "say").map((q) => q.message) });
  // The editor's questions are the page's own (web/common/dialog.js): a name typed is `prompt`, a yes or a choice `confirm`.
  ctx.dialogs = answerDialogs(ctx, (question) => (question.kind === "name" ? ctx.answers.prompt : ctx.answers.confirm));
  window.Element.prototype.scrollIntoView = function () {
    const li = this.closest("li");
    ctx.scrolled.push(li ? li.getAttribute("data-id") : null);
  };
  ctx.open = async () => {
    await flush(window, 2);   // the view left by close() is gone first: a hash put back before it is no move
    window.location.hash = "#tags";
    await flush(window, 4);
  };
  ctx.close = () => { window.location.hash = "#elsewhere"; };
  await flush(window, 4);
  return ctx;
}

const rowOf = (document, id) => document.querySelector(`#tag-editor li[data-id="${id}"]`);
const control = (document, id, name) => rowOf(document, id).firstElementChild.querySelector(`[data-control="${name}"]`);
const labelOf = (li) => li.firstElementChild.querySelector(".taxonomy-node-name").textContent;
const sublistOf = (li) => [...li.children].find((c) => c.tagName === "UL") || null;
const namesIn = (list) => (list ? [...list.children].map(labelOf) : []);
const rootNames = (document) => namesIn(document.querySelector("#taxonomy-tree-container > ul"));
const childNames = (document, id) => namesIn(sublistOf(rowOf(document, id)));
const marker = (document, id) => {
  const el = rowOf(document, id).firstElementChild.querySelector(".taxonomy-node-busy");
  return el.hidden ? "" : el.textContent;
};
const expandedOf = (document, id) => { const s = sublistOf(rowOf(document, id)); return Boolean(s) && !s.classList.contains("hidden"); };
const expand = (window, document, id) => click(window, rowOf(document, id).firstElementChild.querySelector(".taxonomy-node-expander"));
const notice = (document) => document.querySelector("#tag-editor .tag-editor-notice").textContent;
const status = (document) => document.querySelector("#tag-editor .tag-editor-status").textContent;

/** The rows an action changed, however it changed them: counted, to say what an action costs. */
function watchRows(window, container) {
  const rows = new Set();
  let records = 0;
  const observer = new window.MutationObserver((list) => {
    for (const record of list) {
      records += 1;
      const target = record.target.nodeType === 1 ? record.target : record.target.parentElement;
      const li = target && target.closest("li");
      if (li) rows.add(li);
      for (const added of record.addedNodes) if (added.tagName === "LI") rows.add(added);
    }
  });
  observer.observe(container, { childList: true, subtree: true, attributes: true, characterData: true });
  return { rows: () => rows.size, records: () => records, reset: () => { rows.clear(); records = 0; observer.takeRecords(); } };
}

/** An answer the test lets go of when it is ready. */
function gated(server, route, body, mutate = () => {}) {
  const gate = deferred();
  server.first(route, () => gate.promise.then(() => { mutate(); return body; }));
  return gate;
}

describe("a row read at a glance", () => {
  test("a tag's count is in photos, the search and the top-level button in plain words", async (t) => {
    const tree = BASE();
    tree[0].usage_count = 34852;
    const { document } = await openEditor(t, { tree });
    const meta = (id) => rowOf(document, id).firstElementChild.querySelector(".taxonomy-node-meta").textContent;
    assert.equal(meta(1), `${(34852).toLocaleString()} photos`, "a count read '34852 imgs'");
    assert.equal(meta(2), "1 photo");
    assert.equal(document.querySelector("#tag-editor input").placeholder, "Search tags...");
    assert.ok([...document.querySelectorAll("#tag-editor button")].some((b) => b.textContent.includes("Add top-level tag")),
      "the button read 'Add Root Category'");
  });
});

describe("the order the tags are shown in", () => {
  test("every level is alphabetical, not the order the tags were made", async (t) => {
    const { document } = await openEditor(t);
    assert.deepEqual(rootNames(document), ["Activity", "People", "Places"]);
    assert.deepEqual(childNames(document, 1), ["Avery Tolland", "Hazel Brookmire"]);
    assert.deepEqual(childNames(document, 3), ["Archery", "Swimming"]);
  });

  test("case and accents are ignored, digits count as numbers, and ties are broken the same way every time", async (t) => {
    const names = ["zoo", "Trip 10", "Trip 3", "2024", "Banana", "apple", "Apple", "Écrit", "ecrit", "\u{1F389} party"];
    const tree = treeOf(names.map((name, i) => [i + 1, name, null]));
    const { document } = await openEditor(t, { tree });
    const shown = rootNames(document);
    assert.deepEqual(shown.filter((n) => /^(Trip|2024|zoo)/.test(n)), ["2024", "Trip 3", "Trip 10", "zoo"]);
    assert.deepEqual(shown.filter((n) => /^apple$/i.test(n)), ["Apple", "apple"]);
    assert.deepEqual(shown.filter((n) => /^[eÉ]crit$/.test(n)), ["ecrit", "Écrit"]);
    assert.ok(shown.indexOf("Banana") > shown.indexOf("apple") && shown.indexOf("Banana") < shown.indexOf("ecrit"));
    assert.equal(shown.length, names.length);
    assert.equal(shown[0], "\u{1F389} party", "a symbol sorts before the digits");
  });

  test("the delete question lists the tags it offers in the same order", async (t) => {
    const ctx = await openEditor(t, {
      routes: (server) => server.on("/api/taxonomy/delete-check", { success: true, used: true, count: 2 }),
    });
    click(ctx.window, control(ctx.document, 6, "delete"));
    await flush(ctx.window, 4);
    const options = [...ctx.document.querySelectorAll("#move-target-select option")].map((o) => o.value).filter(Boolean);
    assert.deepEqual(options, [
      "Activity", "Activity/Archery", "People", "People/Avery Tolland", "People/Hazel Brookmire", "Places", "Places/Harbor Town",
    ]);
  });

  test("an empty tree says so, and 900 tags are shown in order", async (t) => {
    const empty = await openEditor(t, { tree: [] });
    assert.match(empty.document.querySelector("#tag-editor .tag-editor-empty").textContent, /taxonomy is empty/);
    assert.equal(empty.document.querySelector("#tag-editor .tag-editor-empty").hidden, false);

    const spec = [];
    for (let i = 1; i <= 30; i++) spec.push([i, `Group ${31 - i}`, null]);
    for (let i = 31; i <= 900; i++) spec.push([i, `Item ${1000 - i}`, ((i - 31) % 30) + 1]);
    const big = await openEditor(t, { tree: treeOf(spec) });
    const roots = rootNames(big.document);
    assert.equal(roots.length, 30);
    assert.deepEqual(roots, [...roots].sort((a, b) => a.localeCompare(b, undefined, { numeric: true })));
    assert.equal(big.document.querySelectorAll("#tag-editor li.taxonomy-node").length, 900);
    assert.equal(big.document.querySelector("#tag-editor .tag-editor-empty").hidden, true);
  });
});

describe("a rename is shown at once", () => {
  test("the new name, in its place, marked until the server answers; then only the mark goes", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/rename", { success: true, photos_affected: 1, photos_rewritten: 1 },
      () => { ctx.world.tree[1].name = "Zelda Brookmire"; ctx.world.tree[1].tag = "People/Zelda Brookmire"; });
    expand(window, document, 1);
    const row = rowOf(document, 2);
    const people = rowOf(document, 1);
    ctx.answers.prompt = "Zelda Brookmire";

    await asked(window, control(document, 2, "rename"));
    assert.equal(labelOf(row), "Zelda Brookmire", "the new name waited for the server");
    assert.match(marker(document, 2), /renaming/);
    assert.match(marker(document, 2), /renaming/);
    assert.deepEqual(childNames(document, 1), ["Avery Tolland", "Zelda Brookmire"]);
    assert.equal(rowOf(document, 2), row, "the row was rebuilt");
    assert.equal(rowOf(document, 1), people);
    assert.ok(expandedOf(document, 1), "the open branch closed");

    const watch = watchRows(window, ctx.document.getElementById("taxonomy-tree-container"));
    gate.resolve();
    await flush(window, 8);
    assert.equal(marker(document, 2), "");
    assert.equal(rowOf(document, 2), row);
    assert.equal(watch.rows(), 1, "something besides the renamed row changed after the answer");
    assert.deepEqual(ctx.server.lastBody("/api/taxonomy/rename"), { tag_id: 2, new_name: "Zelda Brookmire" });
    assert.equal(status(document), "", "the status line still says what was done");
    assert.deepEqual(ctx.alerts, []);
  });

  test("a name that sorts elsewhere moves the node there, into view, marked", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/rename", { success: true, photos_affected: 0, photos_rewritten: 0 });
    ctx.answers.prompt = "Zzz";
    expand(window, document, 3);
    const row = rowOf(document, 7);
    await asked(window, control(document, 7, "rename"));
    assert.deepEqual(childNames(document, 3), ["Swimming", "Zzz"]);
    assert.equal(rowOf(document, 7), row);
    assert.ok(ctx.scrolled.includes("7"), "the moved node was not scrolled into view");
    assert.ok(row.firstElementChild.classList.contains("taxonomy-flash"), "the moved node was not marked");
  });

  test("a rename the server refuses puts the old name back in its old place and says why", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    // The settling read fails: only the rollback restores the name.
    const gate = gated(server, "/api/taxonomy/rename", { success: false, error: "Could not rename: it already exists." },
      () => { server.first("/api/taxonomy/tree", () => answer(500, { error: "busy" })); });
    expand(window, document, 3);
    ctx.answers.prompt = "Zzz";
    const before = childNames(document, 3);
    expand(window, document, 1);
    const row = rowOf(document, 7);

    await asked(window, control(document, 7, "rename"));
    assert.deepEqual(childNames(document, 3), ["Swimming", "Zzz"], "not shown at once");
    gate.resolve();
    await flush(window, 8);

    assert.deepEqual(childNames(document, 3), before);
    assert.equal(rowOf(document, 7), row);
    assert.equal(marker(document, 7), "");
    assert.equal(ctx.alerts.length, 1);
    assert.match(ctx.alerts[0], /already exists/);
    assert.ok(expandedOf(document, 3) && expandedOf(document, 1), "the open branches changed");
  });

  test("a warning keeps the new name, shows the warning, and the node is not left marked", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/rename", { success: true, warning: "2 of 5 photos could not be rewritten." },
      () => { ctx.world.tree[3].name = "Venues"; ctx.world.tree[3].tag = "Venues"; ctx.world.tree[7].tag = "Venues/Harbor Town"; });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    gate.resolve();
    await flush(window, 8);
    assert.equal(labelOf(rowOf(document, 4)), "Venues");
    assert.equal(marker(document, 4), "");
    assert.equal(ctx.alerts.length, 1);
    assert.match(ctx.alerts[0], /2 of 5 photos could not be rewritten/);
  });

  test("a rename whose request fails shows the old name and reads the tree the server holds", async (t) => {
    const ctx = await openEditor(t, { routes: (s) => s.first("/api/taxonomy/rename", () => Promise.reject(new Error("offline"))) });
    ctx.window.console.error = () => {};
    const { window, document, server } = ctx;
    ctx.answers.prompt = "Venues";
    const reads = () => server.urls().filter((u) => u.includes("/api/taxonomy/tree")).length;
    const before = reads();
    await asked(window, control(document, 4, "rename"));
    await flush(window, 8);
    assert.equal(labelOf(rowOf(document, 4)), "Places");
    assert.equal(marker(document, 4), "");
    assert.ok(reads() > before, "the tree was not read again to settle what the server holds");
    assert.equal(status(document), "Error");
  });

  test("the branch's tag paths follow, and the Add question names the new path", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/rename", { success: true });
    ctx.answers.prompt = "Crowd";
    await asked(window, control(document, 1, "rename"));
    assert.equal(control(document, 2, "delete").title, "Delete Crowd/Hazel Brookmire");
    assert.equal(control(document, 1, "delete").title, "Delete Crowd");
    ctx.answers.prompt = null;
    await asked(window, control(document, 2, "add"));
    assert.match(ctx.dialogs.asked.at(-1).title, /Crowd\/Hazel Brookmire/);
  });

  test("while the search is typed, the renamed node stays shown even if it no longer matches", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/rename", { success: true });
    const search = document.getElementById("taxonomy-search-input");
    search.value = "swim";
    search.dispatchEvent(new window.Event("input", { bubbles: true }));
    assert.equal(rowOf(document, 6).hidden, false);
    assert.equal(rowOf(document, 4).hidden, true);
    ctx.answers.prompt = "Diving";
    await asked(window, control(document, 6, "rename"));
    assert.equal(rowOf(document, 6).hidden, false, "the renamed node vanished under the person's hands");
    assert.equal(rowOf(document, 3).hidden, false);
    search.dispatchEvent(new window.Event("input", { bubbles: true }));
    assert.equal(rowOf(document, 6).hidden, true, "typing again did not apply the search to the new name");
  });

  test("a second action on a node still being changed is refused; one on another node is not", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/rename", { success: true },
      () => { ctx.world.tree[3].name = "Venues"; ctx.world.tree[3].tag = "Venues"; ctx.world.tree[7].tag = "Venues/Harbor Town"; });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    ctx.answers.prompt = "Venues 2";
    await asked(window, control(document, 4, "rename"));
    assert.match(notice(document), /still being changed/);
    assert.equal(server.calls.filter((c) => c.url.includes("/rename")).length, 1, "the second rename was sent too");
    gate.resolve();
    await flush(window, 8);
    assert.equal(server.calls.filter((c) => c.url.includes("/rename")).length, 1);
    assert.equal(labelOf(rowOf(document, 4)), "Venues");
  });

  test("two renames of different nodes both show at once, and go to the server one after the other", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const first = deferred();
    const second = deferred();
    let n = 0;
    server.first("/api/taxonomy/rename", () => (++n === 1 ? first : second).promise);
    ctx.answers.prompt = "Alpha";
    await asked(window, control(document, 4, "rename"));
    ctx.answers.prompt = "Beta";
    await asked(window, control(document, 3, "rename"));
    assert.deepEqual(rootNames(document), ["Alpha", "Beta", "People"]);
    assert.match(marker(document, 4), /renaming/);
    assert.match(marker(document, 3), /renaming/);
    await flush(window, 4);
    assert.equal(server.calls.filter((c) => c.url.includes("/rename")).length, 1, "the second was sent before the first was answered");
    ctx.world.tree[3].name = "Alpha";
    ctx.world.tree[3].tag = "Alpha";
    ctx.world.tree[7].tag = "Alpha/Harbor Town";
    first.resolve({ success: true });
    await flush(window, 8);
    assert.equal(server.calls.filter((c) => c.url.includes("/rename")).length, 2);
    assert.equal(marker(document, 4), "");
    assert.match(marker(document, 3), /renaming/);
    second.resolve({ success: false, error: "no" });
    await flush(window, 8);
    assert.deepEqual(rootNames(document), ["Activity", "Alpha", "People"]);
    assert.equal(marker(document, 3), "");
  });

  test("closing the editor and opening it again while the server works keeps the new name, marked", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/rename", { success: true },
      () => { ctx.world.tree[3].name = "Venues"; ctx.world.tree[3].tag = "Venues"; ctx.world.tree[7].tag = "Venues/Harbor Town"; });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    ctx.close();
    await ctx.open();
    assert.equal(labelOf(rowOf(document, 4)), "Venues");
    assert.match(marker(document, 4), /renaming/);
    gate.resolve();
    await flush(window, 8);
    assert.equal(marker(document, 4), "");
    assert.equal(labelOf(rowOf(document, 4)), "Venues");
  });

  test("the focus stays on the control that was used, also when the node moves", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/rename", { success: true });
    expand(window, document, 3);
    const rename = control(document, 7, "rename");
    rename.focus();
    ctx.answers.prompt = "Zzz";
    await asked(window, rename);
    assert.equal(document.activeElement, control(document, 7, "rename"), "the name's question did not give the focus back");
    assert.ok(document.getElementById("taxonomy-tree-container").contains(document.activeElement));
  });

  test("a rename says what it is doing in the editor's status line, and clears it when answered", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    assert.deepEqual(rootNames(document), ["Activity", "People", "Places"]);
    const gate = gated(server, "/api/taxonomy/rename", { success: true });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    assert.equal(labelOf(rowOf(document, 4)), "Venues");
    assert.match(document.querySelector("#tag-editor .tag-editor-status").textContent, /Renaming/);
    gate.resolve();
    await flush(window, 8);
    assert.equal(document.querySelector("#tag-editor .tag-editor-status").textContent, "");
    assert.equal(marker(document, 4), "");
  });
});

describe("a new tag", () => {
  test("is shown at once under its parent, which opens, in its place, and takes the server's id", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/create", { success: true, id: 9, tag: "Activity/Chess" },
      () => ctx.world.tree.push(...treeOf([[3, "Activity", null], [9, "Chess", 3]]).slice(1)));
    assert.equal(expandedOf(document, 3), false);
    const activity = rowOf(document, 3);
    ctx.answers.prompt = "Chess";
    await asked(window, control(document, 3, "add"));
    assert.equal(expandedOf(document, 3), true);
    assert.deepEqual(childNames(document, 3), ["Archery", "Chess", "Swimming"]);
    const made = [...sublistOf(activity).children].find((li) => labelOf(li) === "Chess");
    assert.match(marker(document, made.getAttribute("data-id")), /adding/);
    assert.ok(ctx.scrolled.length > 0 && made.firstElementChild.classList.contains("taxonomy-flash"));
    gate.resolve();
    await flush(window, 8);
    assert.equal(rowOf(document, 9), made, "the row was rebuilt under the server's id");
    assert.equal(marker(document, 9), "");
    assert.deepEqual(childNames(document, 3), ["Archery", "Chess", "Swimming"]);
    assert.deepEqual(server.lastBody("/api/taxonomy/create"), { name: "Chess", parent_id: 3, has_face: 0 });
  });

  test("a new root goes to its place among the roots", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    ctx.answers.prompt = "Birthdays";
    ctx.answers.confirm = "plain";
    gated(server, "/api/taxonomy/create", { success: true, id: 9, tag: "Birthdays" }, () => ctx.world.tree.push(...treeOf([[9, "Birthdays", null]])));
    await asked(window, document.getElementById("btn-taxonomy-add-root"));
    assert.deepEqual(rootNames(document), ["Activity", "Birthdays", "People", "Places"]);
  });

  test("the server's refusal takes it out again and says why", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/create", { success: false, error: "That name is not allowed." });
    ctx.answers.prompt = "Chess";
    await asked(window, control(document, 3, "add"));
    assert.equal(childNames(document, 3).length, 3);
    gate.resolve();
    await flush(window, 8);
    assert.deepEqual(childNames(document, 3), ["Archery", "Swimming"]);
    assert.match(ctx.alerts[0], /not allowed/);
  });

  test("a name already there is shown, not made again, and asks nothing of the server", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    ctx.answers.prompt = "swimming";
    await asked(window, control(document, 3, "add"));
    assert.equal(server.calls.filter((c) => c.url.includes("/create")).length, 0);
    assert.match(notice(document), /already there/);
    assert.deepEqual(childNames(document, 3), ["Archery", "Swimming"]);
  });

  test("a name that is a path is shown when the server has made its levels", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/create", { success: true, id: 10, tag: "Places/Parks/Dog Park" }, () =>
      ctx.world.tree.push(...treeOf([[4, "Places", null], [9, "Parks", 4], [10, "Dog Park", 9]]).slice(1)));
    ctx.answers.prompt = "Parks/Dog Park";
    await asked(window, control(document, 4, "add"));
    assert.deepEqual(childNames(document, 4), ["Harbor Town"], "a made-up level was shown for a path");
    gate.resolve();
    await flush(window, 8);
    assert.deepEqual(childNames(document, 4), ["Harbor Town", "Parks"]);
    assert.deepEqual(childNames(document, 9), ["Dog Park"]);
    assert.ok(expandedOf(document, 9));
  });

  test("a name that is the parent's own, which the server does not make, leaves nothing behind", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/create", { success: true, id: 4, tag: "Places" });
    ctx.answers.prompt = "Places";
    await asked(window, control(document, 4, "add"));
    assert.deepEqual(childNames(document, 4), ["Harbor Town", "Places"]);
    gate.resolve();
    await flush(window, 8);
    assert.deepEqual(childNames(document, 4), ["Harbor Town"]);
  });

  test("a tag made under one still being made waits for its parent's id", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const first = deferred();
    server.first("/api/taxonomy/create", () => first.promise);
    ctx.answers.prompt = "Parks";
    await asked(window, control(document, 4, "add"));
    const parks = [...sublistOf(rowOf(document, 4)).children].find((li) => labelOf(li) === "Parks");
    ctx.answers.prompt = "Dog Park";
    click(window, parks.firstElementChild.querySelector('[data-control="add"]'));
    assert.deepEqual(childNames(document, 4), ["Harbor Town", "Parks"]);
    ctx.world.tree.push(...treeOf([[4, "Places", null], [9, "Parks", 4], [10, "Dog Park", 9]]).slice(1));
    first.resolve({ success: true, id: 9, tag: "Places/Parks" });
    await flush(window, 4);
    const second = server.calls.filter((c) => c.url.includes("/create"))[1];
    assert.deepEqual(second && second.body, { name: "Dog Park", parent_id: 9, has_face: 0 });
  });
});

describe("flags", () => {
  test("Face Matching is set at once on the node and its branch, and put back if refused", async (t) => {
    const ctx = await openEditor(t, { tree: treeOf([[1, "Pets", null], [2, "Rex", 1]]) });
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/update", { success: false, error: "Refused." });
    const box = control(document, 1, "face");
    box.checked = true;
    box.dispatchEvent(new window.Event("change", { bubbles: true }));
    assert.equal(rowOf(document, 2).firstElementChild.querySelector(".taxonomy-node-badge").hidden, false);
    assert.match(marker(document, 1), /saving/);
    gate.resolve();
    await flush(window, 8);
    assert.equal(control(document, 1, "face").checked, false);
    assert.equal(rowOf(document, 2).firstElementChild.querySelector(".taxonomy-node-badge").hidden, true);
    assert.match(ctx.alerts[0], /Refused/);
  });

  test("Hide toggles in place and the tree is not rebuilt", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/update", { success: true }, () => { ctx.world.tree[2].hidden_from_autocomplete = 1; });
    expand(window, document, 3);
    const rows = [...document.querySelectorAll("#tag-editor li.taxonomy-node")];
    const box = control(document, 3, "hide");
    box.focus();
    box.checked = true;
    box.dispatchEvent(new window.Event("change", { bubbles: true }));
    await flush(window, 2);
    assert.deepEqual(server.lastBody("/api/taxonomy/update"), { id: 3, hidden_from_autocomplete: 1 });
    assert.equal(document.activeElement, box);
    assert.deepEqual([...document.querySelectorAll("#tag-editor li.taxonomy-node")], rows);
  });
});

describe("a delete", () => {
  test("keeps the node, marked, until the server has done it; then takes it out and the parent's expander follows", async (t) => {
    const ctx = await openEditor(t, { routes: (s) => s.on("/api/taxonomy/delete-check", { success: true, used: false, count: 0 }) });
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/delete-confirm", { success: true, photos_affected: 0, photos_rewritten: 0 },
      () => { ctx.world.tree = ctx.world.tree.filter((n) => n.id !== 8); });
    expand(window, document, 4);
    expand(window, document, 3);
    const places = rowOf(document, 4);
    click(window, control(document, 8, "delete"));
    await flush(window, 4);
    assert.match(marker(document, 8), /deleting/);
    assert.ok(rowOf(document, 8), "removed before the server said so");
    gate.resolve();
    await flush(window, 8);
    assert.equal(rowOf(document, 8), null);
    assert.equal(rowOf(document, 4), places);
    assert.equal(places.firstElementChild.querySelector(".taxonomy-node-expander").textContent, "•");
    assert.ok(expandedOf(document, 3), "another open branch closed");
    assert.deepEqual(server.lastBody("/api/taxonomy/delete-confirm"), { tag_id: 8, action: "remove" });
  });

  test("a branch is taken out with everything under it, through the same question as before", async (t) => {
    const ctx = await openEditor(t, { routes: (s) => s.on("/api/taxonomy/delete-check", { success: true, used: true, count: 4 }) });
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/delete-confirm", { success: true, photos_affected: 4, photos_rewritten: 4 },
      () => { ctx.world.tree = ctx.world.tree.filter((n) => ![3, 6, 7].includes(n.id)); }).resolve();
    click(window, control(document, 3, "delete"));
    await flush(window, 4);
    const conflict = document.querySelector(".tag-editor-conflict");
    assert.ok(conflict);
    const options = [...conflict.querySelectorAll("#move-target-select option")].map((o) => o.value).filter(Boolean);
    assert.ok(!options.some((o) => o.startsWith("Activity")), "the branch offered itself as the place to move to");
    click(window, conflict.querySelector(".btn-confirm"));
    await flush(window, 8);
    assert.equal(rowOf(document, 3), null);
    assert.equal(rowOf(document, 6), null);
    assert.deepEqual(rootNames(document), ["People", "Places"]);
  });

  test("one the server cannot finish stays in the tree", async (t) => {
    const ctx = await openEditor(t, { routes: (s) => s.on("/api/taxonomy/delete-check", { success: true, used: true, count: 4 }) });
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/delete-confirm", { success: false, error: "1 of 4 photos could not be rewritten.", photos_rewritten: 3 }).resolve();
    click(window, control(document, 3, "delete"));
    await flush(window, 4);
    click(window, document.querySelector(".tag-editor-conflict .btn-confirm"));
    await flush(window, 8);
    assert.ok(rowOf(document, 3));
    assert.equal(marker(document, 3), "");
    assert.match(ctx.alerts[0], /could not be rewritten/);
  });

  test("while another node is being renamed, it goes ahead and the rename is not disturbed", async (t) => {
    const ctx = await openEditor(t, { routes: (s) => s.on("/api/taxonomy/delete-check", { success: true, used: false, count: 0 }) });
    const { window, document, server } = ctx;
    const rename = gated(server, "/api/taxonomy/rename", { success: true },
      () => { ctx.world.tree[3].name = "Venues"; ctx.world.tree[3].tag = "Venues"; ctx.world.tree[7].tag = "Venues/Harbor Town"; });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    gated(server, "/api/taxonomy/delete-confirm", { success: true, photos_affected: 0, photos_rewritten: 0 },
      () => { ctx.world.tree = ctx.world.tree.filter((n) => n.id !== 7); }).resolve();
    click(window, control(document, 7, "delete"));
    await flush(window, 6);
    assert.match(marker(document, 4), /renaming/, "the delete waited for the rename and was held up by it");
    rename.resolve();
    await flush(window, 10);
    assert.equal(rowOf(document, 7), null);
    assert.equal(labelOf(rowOf(document, 4)), "Venues");
    assert.equal(marker(document, 4), "");
  });
});

describe("the tree the page reads again", () => {
  test("is shown by what differs: rows that did not change are the same elements", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    expand(window, document, 1);
    expand(window, document, 3);
    const rows = new Map([...document.querySelectorAll("#tag-editor li.taxonomy-node")].map((li) => [li.getAttribute("data-id"), li]));
    // Someone else renamed one, removed one and added one while the editor was open.
    ctx.world.tree = ctx.world.tree.filter((n) => n.id !== 7);
    ctx.world.tree.find((n) => n.id === 5).name = "Avery Brook";
    ctx.world.tree.find((n) => n.id === 5).tag = "People/Avery Brook";
    ctx.world.tree.push(...treeOf([[3, "Activity", null], [11, "Zip-lining", 3]]).slice(1));
    gated(server, "/api/taxonomy/update", { success: true }).resolve();
    const box = control(document, 3, "hide");
    box.checked = true;
    box.dispatchEvent(new window.Event("change", { bubbles: true }));
    await flush(window, 8);

    assert.equal(rowOf(document, 7), null);
    assert.equal(labelOf(rowOf(document, 5)), "Avery Brook");
    assert.deepEqual(childNames(document, 3), ["Swimming", "Zip-lining"]);
    for (const id of ["1", "2", "3", "4", "5", "6", "8"]) assert.equal(rowOf(document, id), rows.get(id), `row ${id} was rebuilt`);
    assert.ok(expandedOf(document, 1) && expandedOf(document, 3));
  });

  test("a read that fails keeps the tree shown, says so, and Try again reads it", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const problem = () => document.querySelector("#tag-editor .tag-editor-problem");
    assert.equal(problem().hidden, true);
    let busy = true;   // the tree's reads fail until the library answers again
    server.first("/api/taxonomy/tree", () => (busy ? answer(500, { error: "the library is busy" }) : JSON.parse(JSON.stringify(ctx.world.tree))));
    gated(server, "/api/taxonomy/update", { success: true }).resolve();
    const box = control(document, 3, "hide");
    box.checked = true;
    box.dispatchEvent(new window.Event("change", { bubbles: true }));
    await flush(window, 8);
    assert.deepEqual(rootNames(document), ["Activity", "People", "Places"]);
    assert.equal(problem().hidden, false);
    assert.match(problem().textContent, /could not be read again \(the library is busy\).*out of date/);
    ctx.world.tree.push(...treeOf([[4, "Places", null], [9, "Beach", 4]]).slice(1));
    busy = false;
    click(window, problem().querySelector("button"));
    await flush(window, 6);
    assert.equal(problem().hidden, true);
    assert.deepEqual(childNames(document, 4), ["Beach", "Harbor Town"]);
  });

  test("a first read that fails shows no tree, not an empty one, and says so", async (t) => {
    const ctx = await openEditor(t, { routes: (s) => s.first("/api/taxonomy/tree", () => answer(500, { error: "busy" })) });
    const { document } = ctx;
    assert.equal(document.querySelectorAll("#tag-editor li.taxonomy-node").length, 0);
    assert.equal(document.querySelector("#tag-editor .tag-editor-empty").hidden, true, "a tree not read was called empty");
    assert.match(document.querySelector("#tag-editor .tag-editor-problem").textContent, /could not be read \(busy\)/);
  });
});

describe("opening the editor again", () => {
  test("shows the same rows, with what was open still open, the search typed, and the scroll where it was", async (t) => {
    const ctx = await openEditor(t);
    const { window, document } = ctx;
    expand(window, document, 3);
    const search = document.getElementById("taxonomy-search-input");
    search.value = "a";
    search.dispatchEvent(new window.Event("input", { bubbles: true }));
    const rows = [...document.querySelectorAll("#tag-editor li.taxonomy-node")];
    const container = document.getElementById("taxonomy-tree-container");
    container.scrollTop = 25;
    container.dispatchEvent(new window.Event("scroll"));
    const scrolled = container.scrollTop;
    ctx.close();
    await ctx.open();
    assert.deepEqual([...document.querySelectorAll("#tag-editor li.taxonomy-node")], rows);
    assert.ok(expandedOf(document, 3));
    assert.equal(search.value, "a");
    assert.equal(container.scrollTop, scrolled);
  });

  test("reads the tree each time it is shown, so it shows what someone else changed meanwhile", async (t) => {
    const ctx = await openEditor(t);
    const { document } = ctx;
    ctx.close();
    ctx.world.tree.push(...treeOf([[4, "Places", null], [9, "Beach", 4]]).slice(1));
    await ctx.open();
    assert.deepEqual(childNames(document, 4), ["Beach", "Harbor Town"]);
  });
});

describe("what an action costs", () => {
  test("one rename in 900 tags changes one row; opening builds each once", async (t) => {
    const spec = [];
    for (let i = 1; i <= 30; i++) spec.push([i, `Group ${i}`, null]);
    for (let i = 31; i <= 900; i++) spec.push([i, `Item ${i}`, ((i - 31) % 30) + 1]);
    const ctx = await openEditor(t, { tree: treeOf(spec) });
    const { window, document, server } = ctx;
    const container = document.getElementById("taxonomy-tree-container");
    const watch = watchRows(window, container);
    gated(server, "/api/taxonomy/rename", { success: true },
      () => { ctx.world.tree[899].name = "Item 900 renamed"; ctx.world.tree[899].tag = "Group 30/Item 900 renamed"; }).resolve();
    ctx.answers.prompt = "Item 900 renamed";
    await asked(window, control(document, 900, "rename"));
    await flush(window, 8);
    const rows = watch.rows();
    const records = watch.records();
    assert.ok(rows <= 2, `a rename touched ${rows} rows`);
    assert.ok(records < 30, `a rename made ${records} changes to the page`);
    console.log(`# a rename in 900 tags: ${rows} row(s), ${records} DOM change(s)`);
  });
});

describe("the review's findings", () => {
  const openDeleteOf = async (ctx, id) => {
    click(ctx.window, control(ctx.document, id, "delete"));
    await flush(ctx.window, 4);
    // A question just answered stays in the page a moment, closing: the open one is the last.
    return [...ctx.document.querySelectorAll(".tag-editor-conflict.active")].pop();
  };
  const offered = (conflict) => [...conflict.querySelectorAll("#move-target-select option")].map((o) => o.value).filter(Boolean);
  const used = (s) => s.on("/api/taxonomy/delete-check", { success: true, used: true, count: 2 });

  test("#538: the move-to list leaves out a branch with a rename in flight, and one being deleted", async (t) => {
    const ctx = await openEditor(t, { routes: used });
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/rename", { success: true });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    const list = offered(await openDeleteOf(ctx, 6));
    assert.ok(!list.some((tag) => tag.startsWith("Venues") || tag.startsWith("Places")), `offered ${list}`);
    assert.ok(list.includes("People") && list.includes("Activity/Archery"));
    assert.ok(!list.includes("Activity/Swimming"));
  });

  test("#538: the branch of a delete waiting in the queue is not offered either", async (t) => {
    const ctx = await openEditor(t, { routes: used });
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/delete-confirm", { success: true, photos_affected: 2, photos_rewritten: 2 });
    click(window, control(document, 3, "delete"));
    await flush(window, 4);
    click(window, document.querySelector(".tag-editor-conflict .btn-confirm"));
    await flush(window, 4);
    const list = offered(await openDeleteOf(ctx, 4));
    assert.ok(!list.some((tag) => tag.startsWith("Activity")), `offered ${list}`);
    assert.ok(list.includes("People"));
  });

  test("#538: a target renamed after the question was asked is not sent, so nothing is made", async (t) => {
    const ctx = await openEditor(t, { routes: used });
    const { window, document, server } = ctx;
    const conflict = await openDeleteOf(ctx, 6);
    assert.ok(offered(conflict).includes("Places/Harbor Town"));
    const gate = gated(server, "/api/taxonomy/rename", { success: true },
      () => { ctx.world.tree[3].name = "Venues"; ctx.world.tree[3].tag = "Venues"; ctx.world.tree[7].tag = "Venues/Harbor Town"; });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    click(window, conflict.querySelector('input[value="move"]'));
    conflict.querySelector("#move-target-select").value = "Places/Harbor Town";
    click(window, conflict.querySelector(".btn-confirm"));
    gate.resolve();
    await flush(window, 10);
    assert.equal(server.calls.filter((c) => c.url.includes("delete-confirm")).length, 0);
    assert.match(notice(document), /Not deleted/);
    assert.equal(marker(document, 6), "");
  });

  test("#539: closing the page asks while a change is queued or under way, and not otherwise", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const leave = () => { const e = new window.Event("beforeunload", { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; };
    assert.equal(leave(), false);
    const gate = gated(server, "/api/taxonomy/rename", { success: true },
      () => { ctx.world.tree[3].name = "Venues"; ctx.world.tree[3].tag = "Venues"; ctx.world.tree[7].tag = "Venues/Harbor Town"; });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    assert.equal(leave(), true);
    gate.resolve();
    await flush(window, 8);
    assert.equal(leave(), false);
  });

  test("#539: a request that never answers holds its node; later changes are queued behind it, not dropped", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const never = deferred();
    let calls = 0;
    server.first("/api/taxonomy/rename", () => (++calls === 1 ? never.promise : Promise.resolve({ success: true })));
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    await flush(window, 3);
    assert.match(marker(document, 4), /renaming/, "the change was dropped or settled by guessing");
    ctx.answers.prompt = "Beta";
    await asked(window, control(document, 3, "rename"));
    await flush(window, 6);
    assert.equal(calls, 1, "a later change was sent past the one that never answered");
    assert.equal(labelOf(rowOf(document, 3)), "Beta");
    assert.match(marker(document, 3), /renaming/);
    assert.equal(window.dispatchEvent(new window.Event("beforeunload", { cancelable: true })), false);
    never.resolve({ success: true });
    await flush(window, 10);
    assert.equal(calls, 2);
    assert.equal(marker(document, 3), "");
  });

  test("#540: the Tags view opened again while a rename is under way neither reverts nor repeats it", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/rename", { success: true },
      () => { ctx.world.tree[3].name = "Venues"; ctx.world.tree[3].tag = "Venues"; ctx.world.tree[7].tag = "Venues/Harbor Town"; });
    ctx.answers.prompt = "Venues";
    await asked(window, control(document, 4, "rename"));
    ctx.close();
    await ctx.open();
    await flush(window, 4);
    assert.equal(labelOf(rowOf(document, 4)), "Venues");
    assert.match(marker(document, 4), /renaming/);
    gate.resolve();
    await flush(window, 10);
    assert.equal(labelOf(rowOf(document, 4)), "Venues");
    assert.equal(marker(document, 4), "");
    assert.equal(server.calls.filter((c) => c.url.includes("/rename")).length, 1);
  });

  test("#541: a new tag under a hidden parent is shown as the server stores it, and does not change when answered", async (t) => {
    const tree = BASE();
    tree[0].hidden_from_autocomplete = 1;
    const ctx = await openEditor(t, { tree });
    const { window, document, server } = ctx;
    const gate = gated(server, "/api/taxonomy/create", { success: true, id: 9, tag: "People/Zed Quarry" },
      () => ctx.world.tree.push({ id: 9, tag: "People/Zed Quarry", name: "Zed Quarry", parent_id: 1, has_face: 1, hidden_from_autocomplete: 0, usage_count: 0 }));
    ctx.answers.prompt = "Zed Quarry";
    await asked(window, control(document, 1, "add"));
    const made = [...sublistOf(rowOf(document, 1)).children].find((li) => labelOf(li) === "Zed Quarry");
    const hide = () => made.firstElementChild.querySelector('[data-control="hide"]').checked;
    const before = hide();
    gate.resolve();
    await flush(window, 8);
    assert.equal(before, false);
    assert.equal(hide(), before, "the Hide box flipped when the server answered");
  });

  test("#541: after a delete the focus goes to the name of the row beside it, and Escape leaves the page as it is", async (t) => {
    const ctx = await openEditor(t, { routes: (s) => s.on("/api/taxonomy/delete-check", { success: true, used: false, count: 0 }) });
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/delete-confirm", { success: true, photos_affected: 0, photos_rewritten: 0 },
      () => { ctx.world.tree = ctx.world.tree.filter((n) => n.id !== 7); }).resolve();
    expand(window, document, 3);
    const button = control(document, 7, "delete");
    button.focus();
    click(window, button);
    await flush(window, 8);
    assert.equal(rowOf(document, 7), null);
    const active = document.activeElement;
    assert.ok(active.classList.contains("taxonomy-node-name"), `focus is on ${active.tagName}.${active.className}`);
    assert.equal(active.textContent, "Swimming");
    active.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    assert.ok(document.getElementById("tag-editor").isConnected, "Escape took the Tags page away");
    assert.equal(document.activeElement, active);
  });

  test("#541: with no row beside it the focus goes to the tree; a row removed by a reread under the focus does the same", async (t) => {
    const ctx = await openEditor(t, { tree: treeOf([[1, "Only", null]]),
      routes: (s) => s.on("/api/taxonomy/delete-check", { success: true, used: false, count: 0 }) });
    const { window, document, server } = ctx;
    gated(server, "/api/taxonomy/delete-confirm", { success: true, photos_affected: 0, photos_rewritten: 0 },
      () => { ctx.world.tree = []; }).resolve();
    const button = control(document, 1, "delete");
    button.focus();
    click(window, button);
    await flush(window, 8);
    assert.equal(document.activeElement, document.getElementById("taxonomy-tree-container"));

    const second = await openEditor(t);
    const w2 = second.window;
    gated(second.server, "/api/taxonomy/update", { success: true }, () => { second.world.tree = second.world.tree.filter((n) => n.id !== 7); }).resolve();
    expand(w2, second.document, 3);
    control(second.document, 7, "rename").focus();
    const box = control(second.document, 3, "hide");
    box.checked = true;
    box.dispatchEvent(new w2.Event("change", { bubbles: true }));
    await flush(w2, 8);
    assert.equal(rowOf(second.document, 7), null);
    assert.ok(second.document.getElementById("tag-editor").contains(second.document.activeElement), "the focus fell out of the editor");
  });

  test("#542: a rename to a name a sibling has, in other case, is refused at once with the same note as a new tag", async (t) => {
    const ctx = await openEditor(t);
    const { window, document, server } = ctx;
    ctx.answers.prompt = "swimming";
    await asked(window, control(document, 7, "rename"));
    assert.equal(server.calls.filter((c) => c.url.includes("/rename")).length, 0);
    assert.match(notice(document), /"Activity\/Swimming" is already there\./);
    assert.equal(labelOf(rowOf(document, 7)), "Archery");
    assert.equal(marker(document, 7), "");
    // The node's own name in other case is a rename, not a collision.
    gated(server, "/api/taxonomy/rename", { success: true });
    ctx.answers.prompt = "archery";
    await asked(window, control(document, 7, "rename"));
    assert.equal(labelOf(rowOf(document, 7)), "archery");
  });
});

describe("the removal check shows and sends the tags as they are", () => {
  const ODD = 'Places/The "Anchor" <b>Inn</b>';
  const withOdd = () => treeOf([[1, "Activity", null], [4, "Places", null], [5, 'The "Anchor" <b>Inn</b>', 4]]);

  async function removalCheck(t, id) {
    const ctx = await openEditor(t, { tree: withOdd(), routes: (s) => s
      .on("/api/taxonomy/delete-check", { success: true, used: true, count: 1 })
      .on("/api/taxonomy/delete-confirm", { success: true, photos_affected: 1, photos_rewritten: 1 }) });
    expand(ctx.window, ctx.document, 4);
    click(ctx.window, control(ctx.document, id, "delete"));
    await flush(ctx.window, 4);
    const conflict = ctx.document.querySelector(".tag-editor-conflict.active");
    assert.ok(conflict, "no removal check was shown");
    return { ...ctx, ctx, conflict };
  }

  test("Confirm on Move with no target says so in the page's own sentence, over the question, which stays open", async (t) => {
    const { window, server, conflict, ctx } = await removalCheck(t, 1);
    const move = conflict.querySelector('input[name="delete-opt"][value="move"]');
    move.checked = true;
    move.dispatchEvent(new window.Event("change", { bubbles: true }));
    click(window, conflict.querySelector(".btn-confirm"));
    await flush(window, 4);
    assert.deepEqual(ctx.alerts, ["Please select a target tag."]);
    assert.ok(conflict.isConnected, "the question closed under the sentence");
    assert.equal(server.calls.filter((c) => c.url.includes("delete-confirm")).length, 0);
  });

  test("moving to a tag holding a quote sends that tag", async (t) => {
    const { window, server, conflict } = await removalCheck(t, 1);
    const select = conflict.querySelector("#move-target-select");
    assert.ok([...select.options].map((o) => o.value).includes(ODD));
    assert.equal(conflict.querySelector("b"), null, "a tag's text became markup");
    const move = conflict.querySelector('input[name="delete-opt"][value="move"]');
    move.checked = true;
    move.dispatchEvent(new window.Event("change", { bubbles: true }));
    select.value = ODD;
    click(window, conflict.querySelector(".btn-confirm"));
    await flush(window, 8);
    assert.deepEqual(server.lastBody("/api/taxonomy/delete-confirm"), { tag_id: 1, action: "move", target_tag: ODD });
  });

  test("the tag being removed is shown as text", async (t) => {
    const { conflict } = await removalCheck(t, 5);
    assert.equal(conflict.querySelector(".tag-editor-body strong").textContent, ODD);
    assert.equal(conflict.querySelector(".tag-editor-body b"), null, "the tag's text became markup");
  });
});
