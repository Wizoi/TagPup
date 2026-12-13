/**
 * The owner names faces from four tabs, one per job: Suggestions, Unknown faces, People, Folders (docs/plans/faces-four-tabs.md,
 * cut 1). They open the page fresh or from a saved link, click from tab to tab while grids are still on their way, step the
 * tabs from the keyboard, and open Unknown faces while its grid is still being built.
 *
 * The tabs replace the Task select; each is a link to the view the address names (`?mode=`, and Unknown faces the Unknown
 * Faces bucket, `&person=`), so a saved link and the rail open what they opened before.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, PEOPLE_ROUTE, testClock, advance, pageExports } from "./harness.mjs";

afterEach(() => closeAllApps());

const ROWAN = { id: 21, name: "Rowan Thackeray", tag: "People/Rowan Thackeray" };
const WREN = { id: 22, name: "Wren Halloway", tag: "People/Wren Halloway" };
const UNKNOWN = "Unknown Faces";

/** A face of a grid, in group `cluster`. */
function face(id, cluster = 1) {
  return {
    id, photo_path: `D:\\Meet\\m${id}.jpg`, filename: `m${id}.jpg`, box: [10, 10, 40, 40], prob: 0.99, mtime: 0, year: 2026,
    similarity: 0, cluster_id: cluster, cluster_name: `Group ${cluster}`, other_names: [], suggested_name: null,
    suggested_similarity: 0, suggestion_strength: null,
  };
}

const grid = (faces) => ({ faces, total_count: faces.length, unclustered_total: 0, unclustered_shown: 0, has_more: false,
  page: 1, limit: -1 });

const PHOTOS = [
  { path: "D:\\Meet\\m1.jpg", filename: "m1.jpg", unmatched_count: 2, matched_count: 0, mtime: 0, year: "2026", folder: "D:\\Meet" },
  { path: "D:\\Meet\\m2.jpg", filename: "m2.jpg", unmatched_count: 1, matched_count: 1, mtime: 0, year: "2026", folder: "D:\\Meet" },
  { path: "D:\\Meet\\m3.jpg", filename: "m3.jpg", unmatched_count: 3, matched_count: 0, mtime: 0, year: "2026", folder: "D:\\Meet" },
];

/** The Name faces list as the server sends it: the Unknown Faces bucket first, then the people with faces that may be them. */
const QUEUE = [
  { name: UNKNOWN, count: 6805, unit: "face", photos: 1400 },
  { name: "Rowan Thackeray", count: 40, unit: "face", photos: 30, person_id: 21, person: ROWAN },
  { name: "Wren Halloway", count: 3, unit: "face", photos: 3, person_id: 22, person: WREN },
];
const CHECK_PEOPLE = [
  { name: "Rowan Thackeray", count: 120, person_id: 21, person: ROWAN },
  { name: "Wren Halloway", count: 80, person_id: 22, person: WREN },
];

/**
 * A server whose grids answer when the test says: `held[key]` is a list of the answers waiting, each a function; the key is
 * the bucket's name or the person's id. `building` makes the build-status say a grid is being built.
 */
function server({ building = false } = {}) {
  const held = {};
  const hold = (key, body) => new Promise((resolve) => {
    (held[key] = held[key] || []).push(() => resolve(body));
  });
  const fake = new FakeServer()
    .on("/api/databases", { databases: ["ridge-track"], selected: "ridge-track" })
    .on("/api/photos", PHOTOS)
    .on("/api/people-with-counts", CHECK_PEOPLE)
    .on(PEOPLE_ROUTE, [ROWAN, WREN])
    .on("/api/unmatched-faces/people", QUEUE)
    .on("/api/unmatched-faces/build-status", () => (building
      ? { active: true, percent: 40, message: "Grouping the faces", step: 2, steps: 5, seconds: 12 } : { active: false }))
    .on("/api/unmatched-faces/person-matches", (url) => {
      const asked = new URL(url, "http://localhost");
      const key = asked.searchParams.get("person_id") || asked.searchParams.get("name");
      return hold(key, grid(key === UNKNOWN ? [face(901), face(902), face(903, 2)] : [face(Number(key) * 10)]));
    })
    .on("/api/person-faces", (url) => hold(`check:${new URL(url, "http://localhost").searchParams.get("person_id")}`,
      grid([face(500)])));
  fake.held = held;
  /** The oldest answer still held for `key`, given. */
  fake.release = (key) => held[key].shift()();
  return fake;
}

async function open(t, query = "", fake = server()) {
  const url = `http://localhost:8090/ridge-track/faces/${query ? `?${query}` : ""}`;
  const ctx = await loadApp("faces", { t, server: fake, url });
  await flush(ctx.window, 8);
  ctx.server = fake;
  return ctx;
}

const tab = (document, key) => document.getElementById(`task-${key}`);
const chosen = (document) => [...document.querySelectorAll("#task-tabs [role='tab']")]
  .filter((el) => el.getAttribute("aria-selected") === "true").map((el) => el.dataset.tab);
const countOf = (document, key) => tab(document, key).querySelector(".task-count").textContent;
const cardIds = (document) => [...document.querySelectorAll("#matching-faces-grid .face-match-item")]
  .map((c) => Number(c.dataset.faceId));
const gridShown = (document) => !document.getElementById("face-matching-content").classList.contains("hidden");
const listed = (document) => [...document.querySelectorAll("#photo-list .photo-item")]
  .map((li) => li.personName || (li.photo && li.photo.filename));
const address = (window) => Object.fromEntries(new URLSearchParams(window.location.search));
const unknownAsked = (fake) => fake.urls().filter((u) => u.includes("person-matches") && u.includes("Unknown")).length;

describe("the four tabs, opened", () => {
  test("a fresh load is on Suggestions, with the person who needs attention most chosen; every tab is a link to its view and carries its count", async (t) => {
    const { window, document, server: fake } = await open(t);
    const tabs = [...document.querySelectorAll("#task-tabs [role='tab']")];
    assert.equal(document.getElementById("task-tabs").getAttribute("role"), "tablist");
    assert.deepEqual(tabs.map((el) => el.firstChild.textContent.trim()), ["Suggestions", "Unknown faces", "People", "Folders"]);
    assert.deepEqual(tabs.map((el) => el.getAttribute("href")), ["?mode=unmatched-faces",
      "?mode=unmatched-faces&person=Unknown+Faces", "?mode=face-matching", "?mode=folder-match"]);
    assert.deepEqual(chosen(document), ["suggestions"], "the page opened on Folders, its fourth tab, with nothing chosen");
    assert.equal(document.querySelector("#photo-list .photo-item.active").personName, "Rowan Thackeray",
      "nobody chosen: the top of the list, past the Unknown Faces bucket, is who needs attention most");
    assert.deepEqual(address(window), { mode: "unmatched-faces", person: "Rowan Thackeray", person_id: "21" });
    fake.release("21");
    await flush(window, 6);
    assert.deepEqual(cardIds(document), [210], "the person's faces drawn");
    assert.equal(document.getElementById("tuner-mode"), null, "the Task select is gone");
    // Suggestions' count from the list it shows; the other lists read once for the others.
    assert.equal(countOf(document, "folders"), "", "Folders' list, of every photo with a face to name, is read when it is opened");
    assert.equal(countOf(document, "suggestions"), "2");
    assert.equal(countOf(document, "unknown"), (6805).toLocaleString());
    assert.equal(countOf(document, "people"), "2");
    assert.match(tab(document, "unknown").title, /^6,805 faces like nobody named, in 1,400 photos$/);
  });

  test("a saved link opens its tab: each mode, and Unknown faces by its person", async (t) => {
    const cases = [
      ["mode=unmatched-faces", "suggestions"],
      [`mode=unmatched-faces&person=${encodeURIComponent(UNKNOWN)}`, "unknown"],
      ["mode=face-matching", "people"],
      ["mode=folder-match", "folders"],
    ];
    for (const [query, key] of cases) {
      const { document } = await open(t, query);
      assert.deepEqual(chosen(document), [key], query);
      assert.equal(tab(document, key).tabIndex, 0, `${query}: the chosen tab is the Tab key's stop`);
      await closeAllApps();
    }
  });

  test("the saved link to Unknown faces draws its grid when it answers", async (t) => {
    const { window, document, server: fake } = await open(t, `mode=unmatched-faces&person=${encodeURIComponent(UNKNOWN)}`);
    fake.release(UNKNOWN);
    await flush(window, 6);
    assert.deepEqual(cardIds(document).sort(), [901, 902, 903]);
    assert.equal(countOf(document, "people"), "2", "the People count, read though the view does not list them");
  });

  test("each tab clicked from a fresh load: its list, its address, and Unknown faces its grid", async (t) => {
    const { window, document, server: fake } = await open(t);

    click(window, tab(document, "people"));
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["people"]);
    assert.equal(address(window).mode, "face-matching");
    assert.deepEqual(listed(document), ["Rowan Thackeray", "Wren Halloway"]);

    click(window, tab(document, "unknown"));
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["unknown"]);
    assert.deepEqual(address(window), { mode: "unmatched-faces", person: UNKNOWN });
    assert.equal(unknownAsked(fake), 1, "the bucket's grid asked for once");
    fake.release(UNKNOWN);
    await flush(window, 6);
    assert.deepEqual(cardIds(document).sort(), [901, 902, 903]);
    assert.ok(document.querySelector("#photo-list .photo-item.active").personName === UNKNOWN, "its row is marked");

    click(window, tab(document, "suggestions"));
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["suggestions"]);
    assert.deepEqual(address(window), { mode: "unmatched-faces" });
    assert.ok(!gridShown(document), "Unknown Faces' grid stayed under Suggestions");

    click(window, tab(document, "folders"));
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["folders"]);
    assert.deepEqual(listed(document).sort(), ["m1.jpg", "m2.jpg", "m3.jpg"]);
  });

  test("a click with Ctrl is the link's: the page stays where it is; a plain click opens the view in place", async (t) => {
    const { window, document } = await open(t, "mode=folder-match");
    const event = click(window, tab(document, "people"), { ctrlKey: true });
    await flush(window, 4);
    assert.equal(event.defaultPrevented, false, "the browser's new tab was taken from it");
    assert.deepEqual(chosen(document), ["folders"]);
    const plain = click(window, tab(document, "people"));
    assert.equal(plain.defaultPrevented, true, "the link was followed: the page would load again");
  });

  test("Unknown faces in a library with none: nobody chosen, no grid", async (t) => {
    const fake = server();
    fake.first("/api/unmatched-faces/people", QUEUE.slice(1));
    const { window, document } = await open(t, "", fake);
    assert.equal(countOf(document, "unknown"), "0");
    click(window, tab(document, "unknown"));
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["suggestions"], "the bucket the list does not hold stayed chosen");
    assert.ok(!gridShown(document), "an empty bucket's grid, or its placeholders, stood");
  });

  test("from the keyboard: the arrows step the tabs, Enter opens the one with the focus", async (t) => {
    const { window, document } = await open(t, "mode=folder-match");
    tab(document, "folders").focus();
    const key = (k) => document.activeElement.dispatchEvent(new window.KeyboardEvent("keydown", { key: k, bubbles: true }));
    key("ArrowRight");
    assert.equal(document.activeElement, tab(document, "suggestions"), "ArrowRight from the last goes round to the first");
    key("ArrowRight");
    assert.equal(document.activeElement, tab(document, "unknown"));
    key("End");
    key("ArrowLeft");
    assert.equal(document.activeElement, tab(document, "people"));
    assert.deepEqual(chosen(document), ["folders"], "an arrow moves the focus, not the view");
    key("Enter");
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["people"]);
    assert.deepEqual(listed(document), ["Rowan Thackeray", "Wren Halloway"]);
  });
});

describe("the counts, read without a second build of the queue", () => {
  const queueAsked = (fake) => fake.urls().filter((u) => u.includes("/api/unmatched-faces/people")).length;

  test("a fresh load asks for the other lists only once its own has answered", async (t) => {
    const fake = server();
    let photos;
    fake.first("/api/photos", () => new Promise((resolve) => { photos = () => resolve(PHOTOS); }));
    const { window } = await open(t, "mode=folder-match", fake);
    assert.equal(queueAsked(fake), 0, "the queue was built before the list asked for first answered");
    photos();
    await flush(window, 6);
    assert.equal(queueAsked(fake), 1);
  });

  test("Suggestions clicked while the count reads the queue: the read on its way is taken, not a second", async (t) => {
    const fake = server();
    let queue;
    fake.first("/api/unmatched-faces/people", () => new Promise((resolve) => { queue = () => resolve(QUEUE); }));
    const { window, document } = await open(t, "mode=folder-match", fake);
    click(window, tab(document, "suggestions"));
    await flush(window, 4);
    assert.equal(queueAsked(fake), 1, "the queue was asked for twice");
    queue();
    await flush(window, 6);
    assert.deepEqual(listed(document), [UNKNOWN, "Rowan Thackeray", "Wren Halloway"]);
  });

  test("a write while the list's read is on its way (New person's save, then its re-read): the list is read again after it", async (t) => {
    const fake = server().on("/api/taxonomy/create", { success: true });
    let queue;
    fake.first("/api/unmatched-faces/people", () => new Promise((resolve) => { queue = () => resolve(QUEUE); }));
    const { window } = await open(t, "mode=unmatched-faces", fake);
    // As new-person.js does: its write, then the list asked for again.
    const { api } = pageExports(window, "web/common/api.js");
    await api.fetch("/api/taxonomy/create", { method: "POST", body: "{}" });
    pageExports(window, "web/faces/people.js").fetchPeopleWithCounts();
    await flush(window, 4);
    assert.equal(queueAsked(fake), 2, "the read started before the write was taken for the list after it");
    queue();
    await flush(window, 4);
  });

  test("the Suggestions tab and its list's heading say the same number of people", async (t) => {
    const { window, document } = await open(t, "mode=unmatched-faces");
    await flush(window, 4);
    assert.equal(document.getElementById("list-stats").textContent, "Found 2 person(s)");
    assert.equal(countOf(document, "suggestions"), "2");
  });
});

describe("tabs clicked in a row while grids load", () => {
  test("Unknown faces, People, Unknown faces again: the first grid's late answer draws nothing, the last one's draws", async (t) => {
    const { window, document, server: fake } = await open(t);
    click(window, tab(document, "unknown"));
    await flush(window, 2);
    click(window, tab(document, "people"));
    await flush(window, 2);
    click(window, tab(document, "unknown"));
    await flush(window, 4);
    assert.deepEqual(chosen(document), ["unknown"]);
    assert.equal(fake.held[UNKNOWN].length, 2, "the second click asked again");

    fake.release(UNKNOWN);   // the first click's grid, answered late
    await flush(window, 6);
    assert.deepEqual(cardIds(document), [], "the first click's grid was drawn");
    fake.release(UNKNOWN);
    await flush(window, 6);
    assert.deepEqual(cardIds(document).sort(), [901, 902, 903]);
  });

  test("Unknown faces then Suggestions before it answers: no grid, and Suggestions chosen", async (t) => {
    const { window, document, server: fake } = await open(t);
    click(window, tab(document, "unknown"));
    await flush(window, 2);
    click(window, tab(document, "suggestions"));
    await flush(window, 4);
    fake.release(UNKNOWN);
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["suggestions"]);
    assert.deepEqual(cardIds(document), []);
    assert.ok(!gridShown(document), "a grid stands under Suggestions with nobody chosen");
    assert.equal(document.querySelectorAll("#matching-faces-grid .face-skeleton").length, 0, "placeholders left standing");
  });

  test("a person checked in People, then Suggestions where nobody waits for them: their People grid is not shown there", async (t) => {
    const fake = server();
    fake.first("/api/unmatched-faces/people", [QUEUE[0], QUEUE[2]]);   // Rowan has nothing waiting
    const { window, document } = await open(t, "mode=face-matching&person=Rowan+Thackeray&person_id=21", fake);
    fake.release("check:21");
    await flush(window, 6);
    assert.deepEqual(cardIds(document), [500]);

    click(window, tab(document, "suggestions"));
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["suggestions"]);
    assert.ok(!gridShown(document), "Rowan's People grid was shown under Suggestions");
    assert.equal(address(window).person, undefined);
  });

  test("a person checked in People, then Suggestions where faces wait for them: their Suggestions grid, asked for anew", async (t) => {
    const { window, document, server: fake } = await open(t, "mode=face-matching&person=Wren+Halloway&person_id=22");
    fake.release("check:22");
    await flush(window, 6);
    assert.deepEqual(cardIds(document), [500]);

    click(window, tab(document, "suggestions"));
    await flush(window, 6);
    assert.ok(!gridShown(document) || cardIds(document).length === 0, "the People grid stood under Suggestions");
    fake.release("22");
    await flush(window, 6);
    assert.deepEqual(chosen(document), ["suggestions"]);
    assert.deepEqual(cardIds(document), [220]);
  });
});

describe("Unknown faces while its grid is still being built", () => {
  beforeEach((t) => testClock(t));

  test("a person's grid still loading in Suggestions, then Unknown faces: its build is said, not stopped by the first's end", async (t) => {
    const { window, document } = await open(t, "mode=unmatched-faces", server({ building: true }));
    click(window, [...document.querySelectorAll("#photo-list .photo-item")].find((li) => li.personName === "Rowan Thackeray"));
    await flush(window, 2);
    click(window, tab(document, "unknown"));
    await advance(window, 750);
    assert.ok(!document.getElementById("grid-build-progress").classList.contains("hidden"), "the build is not said");
    assert.equal(document.getElementById("matching-person-count").textContent, "Building this grid...");
  });

  test("from one person to the next in the list while the first loads: the second's build is said", async (t) => {
    const { window, document } = await open(t, "mode=unmatched-faces", server({ building: true }));
    const row = (name) => [...document.querySelectorAll("#photo-list .photo-item")].find((li) => li.personName === name);
    click(window, row("Rowan Thackeray"));
    await flush(window, 2);
    click(window, row("Wren Halloway"));
    await advance(window, 750);
    assert.ok(!document.getElementById("grid-build-progress").classList.contains("hidden"), "the build is not said");
  });

  test("the tab is chosen, placeholders and the build's step stand, and the grid replaces them when it answers", async (t) => {
    const { window, document, server: fake } = await open(t, "", server({ building: true }));
    click(window, tab(document, "unknown"));
    await flush(window, 4);
    assert.deepEqual(chosen(document), ["unknown"]);
    assert.equal(document.querySelectorAll("#matching-faces-grid .face-skeleton").length, 24);
    await advance(window, 750);
    assert.ok(!document.getElementById("grid-build-progress").classList.contains("hidden"), "the build is not said");
    assert.equal(document.getElementById("matching-person-count").textContent, "Building this grid...");

    fake.release(UNKNOWN);
    await flush(window, 6);
    assert.ok(document.getElementById("grid-build-progress").classList.contains("hidden"));
    assert.deepEqual(cardIds(document).sort(), [901, 902, 903]);
  });

  test("left for People mid-build: the build's line goes, and the late grid draws nothing", async (t) => {
    const { window, document, server: fake } = await open(t, "", server({ building: true }));
    click(window, tab(document, "unknown"));
    await advance(window, 750);
    click(window, tab(document, "people"));
    await flush(window, 6);
    assert.ok(document.getElementById("grid-build-progress").classList.contains("hidden"), "the build's line stayed");
    fake.release(UNKNOWN);
    await advance(window, 1500);
    assert.deepEqual(chosen(document), ["people"]);
    assert.deepEqual(cardIds(document), []);
    assert.deepEqual(listed(document), ["Rowan Thackeray", "Wren Halloway"]);
  });
});
