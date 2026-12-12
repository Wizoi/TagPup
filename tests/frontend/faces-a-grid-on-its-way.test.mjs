/**
 * The owner picks a task, clicks from person to person while grids load, and reads tabs and headings that say what they hold.
 *
 * The mode was a "Tune target" named for data, not the task. A person's Likely tab led with a section headed "Unclustered --
 * faces that resembled nothing else": in a grid ranked against the person, a face in no group is banded by how like THEM it
 * is, so it can be likely and in no group at once. While a grid loaded the panel stood blank, and the details pane took its
 * 380 px with nothing selected.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, PEOPLE_ROUTE } from "./harness.mjs";

afterEach(() => closeAllApps());

const ROWAN = { id: 21, name: "Rowan Thackeray", tag: "People/Rowan Thackeray" };
const WREN = { id: 22, name: "Wren Halloway", tag: "People/Wren Halloway" };

/** A candidate ranked against the person sought (`person_similarity`), in no group (cluster -1). */
function lone(id, band = "likely") {
  return {
    id, photo_path: `D:\\Meet\\m${id}.jpg`, filename: `m${id}.jpg`, box: [10, 10, 40, 40], prob: 0.99, mtime: 0, year: 2026,
    similarity: 0, cluster_id: -1, cluster_name: "Unclustered", other_names: [], suggested_name: null, suggested_similarity: 0,
    suggestion_strength: null, person_similarity: 0.82, band,
  };
}

const reply = (faces) => ({ faces, total_count: faces.length, unclustered_total: 0, unclustered_shown: 0, has_more: false,
  page: 1, limit: -1 });

/** The Identify queue of two people, each grid answered when the test says (`release[id]()`). */
function server(release) {
  return new FakeServer()
    .on("/api/databases", { databases: ["ridge-track"], selected: "ridge-track" })
    .on("/api/photos", [])
    .on("/api/people-with-counts", [])
    .on(PEOPLE_ROUTE, [ROWAN, WREN])
    .on("/api/unmatched-faces/people", [
      { name: "Rowan Thackeray", count: 2, unit: "face", person_id: 21, person: ROWAN },
      { name: "Wren Halloway", count: 1, unit: "face", person_id: 22, person: WREN },
    ])
    .on("/api/unmatched-faces/build-status", { active: false })
    .on("/api/unmatched-faces/person-matches", (url) => new Promise((resolve) => {
      const id = /person_id=(\d+)/.exec(url)[1];
      const faces = id === "21" ? [lone(101), lone(102)] : [lone(201)];
      release[id] = () => resolve(reply(faces));
    }));
}

async function open(t) {
  const release = {};
  const fake = server(release);
  const ctx = await loadApp("faces", { t, server: fake, url: "http://localhost:8090/ridge-track/faces/?mode=unmatched-faces" });
  await flush(ctx.window, 8);
  ctx.release = release;
  ctx.server = fake;
  return ctx;
}

const rowOf = (document, name) => [...document.querySelectorAll("#photo-list .photo-item")].find((li) => li.personName === name);
const placeholders = (document) => document.querySelectorAll("#matching-faces-grid .face-skeleton").length;
const cardIds = (document) => [...document.querySelectorAll("#matching-faces-grid .face-match-item")].map((c) => Number(c.dataset.faceId));

describe("the task and its tabs say what they hold", () => {
  test("the modes are named for the task; their values, which addresses and saved links read, are kept", async (t) => {
    const { document } = await open(t);
    const options = [...document.getElementById("tuner-mode").options];
    assert.deepEqual(options.map((o) => o.value), ["folder-match", "unmatched-faces", "face-matching"]);
    assert.deepEqual(options.map((o) => o.textContent), ["Folders: who is in each photo", "Name faces", "Check people"]);
    assert.equal(document.querySelector('label[for="tuner-mode"]').textContent, "Task:");
  });

  test("a person's Likely tab: a face in no group is headed for what it is, not 'resembled nothing else'", async (t) => {
    const ctx = await open(t);
    const { window, document } = ctx;
    click(window, rowOf(document, "Rowan Thackeray"));
    await flush(window, 2);
    ctx.release["21"]();
    await flush(window, 6);
    assert.match(document.getElementById("tab-matches").textContent, /^Likely them \(2\)/);
    const heading = document.querySelector(".matching-group-title").textContent;
    assert.match(heading, /^On their own — 2 faces in no group with the others/);
    assert.doesNotMatch(heading, /resembled nothing else/);
    assert.doesNotMatch(document.querySelector(".not-a-cluster-note").title, /resembled nothing/,
      "the note beside the heading still says they resembled nothing");
  });
});

describe("a grid on its way", () => {
  test("placeholders stand where the grid is coming, and the details pane is folded until a face is selected", async (t) => {
    const ctx = await open(t);
    const { window, document } = ctx;
    click(window, rowOf(document, "Rowan Thackeray"));
    await flush(window, 2);
    assert.equal(placeholders(document), 24, "the grid's place stood blank while it loaded");
    assert.ok(document.getElementById("matching-details-sidebar").classList.contains("collapsed"),
      "the details pane is open with no face selected");

    ctx.release["21"]();
    await flush(window, 6);
    assert.equal(placeholders(document), 0, "placeholders were left beside the grid");
    assert.deepEqual(cardIds(document).sort(), [101, 102]);

    click(window, document.querySelector("#matching-faces-grid .face-match-item"));
    await flush(window, 4);
    assert.ok(!document.getElementById("matching-details-sidebar").classList.contains("collapsed"),
      "a face selected and its details not shown");
  });

  test("clicked from one person to the next while the first loads: the first's late answer draws nothing", async (t) => {
    const ctx = await open(t);
    const { window, document } = ctx;
    click(window, rowOf(document, "Rowan Thackeray"));
    await flush(window, 2);
    click(window, rowOf(document, "Wren Halloway"));
    await flush(window, 2);
    assert.equal(placeholders(document), 24, "the second person's placeholders");

    ctx.release["21"]();   // the first person's grid, answered late
    await flush(window, 6);
    assert.deepEqual(cardIds(document), [], "the first person's grid was drawn under the second's name");
    assert.equal(placeholders(document), 24, "the second person's placeholders were taken away by the first's answer");

    ctx.release["22"]();
    await flush(window, 6);
    assert.deepEqual(cardIds(document), [201]);
    assert.equal(placeholders(document), 0);
  });

  test("a grid that fails leaves no placeholders standing", async (t) => {
    const ctx = await open(t);
    const { window, document } = ctx;
    ctx.server.first("/api/unmatched-faces/person-matches", { error: "no" }, { status: 500 });
    click(window, rowOf(document, "Wren Halloway"));
    await flush(window, 6);
    assert.equal(placeholders(document), 0);
    assert.equal(document.getElementById("matching-person-count").textContent, "Error loading faces");
  });
});
