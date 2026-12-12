/**
 * Going down Folder Matches' tree, the owner sees each photo on one line, and each folder's faces left to name.
 *
 * A photo row was about 74 px: its name, then two bordered badges, "2 UNMATCHED" and "0 MATCHED" on almost every row. A folder
 * header carried only "(11)", and a full Re-examine button -- a write -- sat on each one, cutting the folder's name short.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, closeAllApps } from "./harness.mjs";
import { withStylesheets, cascaded } from "./tab-order.mjs";

afterEach(() => closeAllApps());

const MEET = "D:\\Meet";
const PHOTOS = [
  { path: "D:\\Meet\\120.jpg", filename: "120.jpg", unmatched_count: 2, matched_count: 0, mtime: 2, year: "2026", folder: MEET },
  { path: "D:\\Meet\\121.jpg", filename: "121.jpg", unmatched_count: 1, matched_count: 1, mtime: 1, year: "2026", folder: MEET },
];

function server() {
  return new FakeServer()
    .on("/api/databases", { databases: ["ridge-track"], selected: "ridge-track" })
    .on("/api/photos", () => PHOTOS.map((p) => ({ ...p })))
    .on("/api/people-with-counts", [])
    .on("/api/people", [])
    .on("/api/face-matches", [])
    // The photo as the server has it now: one of its two faces named since the list was read.
    .on("/api/photo-details", {
      path: "D:\\Meet\\120.jpg", filename: "120.jpg", year: "2026", caption: "", tags: [], people: ["Rowan Thackeray"],
      faces: [{ id: 41, box: [10, 10, 40, 40], name: null, excluded: false, max_similarity: 0.4 },
              { id: 42, box: [50, 10, 90, 40], name: "Rowan Thackeray", excluded: false, max_similarity: 0.9 }],
    });
}

async function open(t) {
  const ctx = await loadApp("faces", {
    t, server: server(), url: "http://localhost:8090/ridge-track/faces/?mode=folder-match", before: withStylesheets("faces"),
  });
  await flush(ctx.window, 8);
  return ctx;
}

const header = (document) => document.querySelector("#photo-list .folder-header");
const row = (document, name) => [...document.querySelectorAll(".folder-photo-item")].find((li) => li.photo.filename === name);

describe("Folder Matches' tree", () => {
  test("a photo is one line: its name and one figure, faces left over faces, and no '0 matched'", async (t) => {
    const { document } = await open(t);
    const li = row(document, "120.jpg");
    assert.deepEqual([...li.children].map((el) => el.className), ["photo-title", "photo-figure"]);
    assert.equal(li.querySelector(".photo-figure").textContent, "2 / 2");
    assert.equal(row(document, "121.jpg").querySelector(".photo-figure").textContent, "1 / 2");
    assert.doesNotMatch(document.getElementById("photo-list").textContent, /matched/i);
  });

  test("a folder's header shows its faces left to name, the same with Show matched on or off", async (t) => {
    const { window, document } = await open(t);
    const pill = () => header(document).querySelector(".folder-count");
    assert.equal(pill().textContent, "3 left");
    assert.match(pill().title, /3 faces in this folder left to name/);

    // Show matched lists the folder's finished photos too: what the pill says must not move with it.
    PHOTOS.push({ path: "D:\\Meet\\122.jpg", filename: "122.jpg", unmatched_count: 0, matched_count: 4, mtime: 0, year: "2026",
      folder: MEET });
    t.after(() => PHOTOS.pop());
    const toggle = document.getElementById("show-matched-toggle");
    toggle.checked = true;
    toggle.dispatchEvent(new window.Event("change", { bubbles: true }));
    await flush(window, 8);
    assert.equal(document.querySelectorAll(".folder-photo-item").length, 3, "fixture: the finished photo is listed");
    assert.equal(pill().textContent, "3 left");
  });

  test("Re-examine shows only while its row is hovered or holds the focus, and the Tab reaches it", async (t) => {
    const { document } = await open(t);
    const reexamine = header(document).querySelector(".btn-folder-automatch");
    assert.ok(reexamine, "fixture: the folder has faces to name");
    assert.equal(Number(cascaded(reexamine, "opacity")), 0, "Re-examine shows on a row nobody is on");
    header(document).querySelector(".tree-toggle").focus();
    assert.equal(Number(cascaded(reexamine, "opacity")), 1, "the folder's toggle has the focus, and Re-examine is not shown");
    reexamine.focus();
    assert.equal(document.activeElement, reexamine, "Re-examine is not a stop");
    assert.equal(Number(cascaded(reexamine, "opacity")), 1);
  });

  test("a photo opened whose faces were named since: its figure and its folder's follow", async (t) => {
    const { window, document } = await open(t);
    row(document, "120.jpg").click();
    await flush(window, 6);
    assert.equal(row(document, "120.jpg").querySelector(".photo-figure").textContent, "1 / 2");
    assert.equal(header(document).querySelector(".folder-count").textContent, "2 left");
  });
});
