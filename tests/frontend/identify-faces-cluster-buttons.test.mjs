/**
 * A cluster's buttons act on the faces still in it, not the faces it was drawn with.
 *
 * Assigning or excluding faces takes their cards out of the grid in place rather than
 * rebuilding it. The cluster's buttons used to be wired to the list of faces the group
 * was first drawn with, so after some of its faces had been named or excluded:
 *
 *  - Ignore Cluster excluded every face it had ever held, and excluding clears the
 *    name -- the faces just assigned by hand lost their names, and Undo could not
 *    bring them back.
 *  - "Assign N" and Assign Cluster named faces that had already been excluded.
 *
 * And the Undo offered for either action appeared in the same tick as the request,
 * so a batch the server refused still said "Assigned 5" and offered to unmatch faces
 * that had never been assigned.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { advance, loadApp, FakeServer, closeAllApps, PEOPLE_ROUTE, testClock, answerDialogs, LEAVE_OPEN } from "./harness.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const NAME = "Unknown Faces";
const GUESS = "Imogen Vale";

function face(id, clusterId, photo) {
  return {
    id,
    photo_path: `D:\\meets\\${photo}`,
    filename: photo,
    box: [10, 10, 40, 40],
    prob: 0.99,
    mtime: 0,
    year: 2025,
    similarity: 0.9,
    person_similarity: 0.9,
    cluster_id: clusterId,
    cluster_name: clusterId === -1 ? "Unclustered" : `Cluster ${clusterId}`,
    other_names: [],
    suggested_name: clusterId === 5 ? GUESS : null,
    suggested_similarity: clusterId === 5 ? 0.93 : 0,
    suggestion_strength: clusterId === 5 ? "likely" : null,
  };
}

function facesOfSize(n) {
  const faces = [];
  for (let i = 1; i <= n; i++) faces.push(face(i, 5, `p${i}.jpg`));
  faces.push(face(20, 9, "q1.jpg"), face(21, 9, "q2.jpg"), face(22, 9, "q3.jpg"));
  return faces;
}

async function openGrid(t, { clusterSize = 6, matchReply, matchStatus = 200,
  excludeReply, excludeStatus = 200 } = {}) {
  const faces = facesOfSize(clusterSize);
  const server = new FakeServer()
    .on("/api/unmatched-faces/people", [{ name: NAME, count: faces.length, unit: "face", photos: faces.length }])
    .on("/api/unmatched-faces/person-matches", {
      faces,
      total_count: faces.length,
      unclustered_total: 0,
      unclustered_shown: 0,
      has_more: false,
    })
    .on("/api/faces/exclude", excludeReply || { success: true }, { status: excludeStatus })
    .on("/api/faces/match-bulk", matchReply || { success: true }, { status: matchStatus })
    .on("/api/faces/unmatch-bulk", { success: true })
    .on("/api/history/31/undo", { success: true, changed: 3, errors: [] })
    .on("/api/faces/restore", { success: true })
    .on("/api/people-with-counts", [])
    .on(PEOPLE_ROUTE, [{ id: 31, name: GUESS, tag: `People/${GUESS}` }]);

  const { window, document } = await loadApp("faces", {
    server,
    url: `http://localhost:8090/photo_index/faces/?mode=unmatched-faces&person=${encodeURIComponent(NAME)}`,
    t,
  });
  const dialogs = answerDialogs({ window, document: window.document }, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? LEAVE_OPEN : true));
  await advance(window, 150);
  return { window, document, server, dialogs };
}

const clickOn = (window, el, opts = {}) =>
  el.dispatchEvent(new window.MouseEvent("click", { bubbles: true, ...opts }));
const cardFor = (document, id) =>
  document.querySelector(`#matching-faces-grid [data-face-id="${id}"]`);

/** The section headed `label`, looked up while the grid is fresh. */
function clusterSection(document, label) {
  const section = [...document.querySelectorAll("#matching-faces-grid .matching-group-section")]
    .find((s) => ((s.querySelector(".matching-group-title") || {}).textContent || "")
      .startsWith(label));
  assert.ok(section, `no section headed ${label}`);
  return section;
}

function buttonIn(section, text) {
  return [...section.querySelectorAll("button")].find((b) => b.textContent.includes(text));
}

/** Select these faces and assign them by hand, with Assign Selected. */
async function assignByHand(window, document, ids) {
  ids.forEach((id, i) => clickOn(window, cardFor(document, id), { ctrlKey: i > 0 }));
  await advance(window, 30);
  document.getElementById("input-reassign-name").value = GUESS;
  clickOn(window, document.getElementById("btn-reassign-selected"));
  await advance(window, 150);
}

/** Select these faces and exclude them, with Exclude Selected. */
async function excludeByHand(window, document, ids) {
  ids.forEach((id, i) => clickOn(window, cardFor(document, id), { ctrlKey: i > 0 }));
  await advance(window, 30);
  clickOn(window, document.getElementById("btn-exclude-selected"));
  await advance(window, 100);
  const modal = document.getElementById("exclude-reason-modal");
  if (modal && !modal.classList.contains("hidden")) {
    const choice = modal.querySelector("#exclude-reason-choices button");
    if (choice) clickOn(window, choice);
    await advance(window, 150);
  }
}

async function pressIgnoreCluster(window, document, section) {
  clickOn(window, buttonIn(section, "Ignore Cluster"));
  await advance(window, 60);
  const confirm = document.getElementById("ignore-confirm-modal");
  if (confirm && !confirm.classList.contains("hidden")) {
    clickOn(window, document.getElementById("btn-ignore-confirm-ok"));
    await advance(window, 150);
  }
}

const idsIn = (body) => (body && body.face_ids ? [...body.face_ids].sort((a, b) => a - b) : null);
const undoBar = (document) => document.getElementById("assign-undo-bar");

describe("cluster buttons act on the faces still in the cluster", () => {
  afterEach(() => closeAllApps());

  test("Ignore Cluster after naming some of it excludes only the faces left", async (t) => {
    const { window, document, server } = await openGrid(t, { clusterSize: 6 });
    const section = clusterSection(document, "Cluster 5");
    await assignByHand(window, document, [1, 2, 3, 4]);
    assert.deepEqual(idsIn(server.lastBody("/api/faces/match-bulk")), [1, 2, 3, 4]);

    await pressIgnoreCluster(window, document, section);

    assert.deepEqual(
      idsIn(server.lastBody("/api/faces/exclude")),
      [5, 6],
      "Ignore Cluster excluded faces that had just been named, which wipes their names",
    );
  });

  test("a selection ruled out in bulk is ruled out as faces only: no photo's keywords are written (#901)", async (t) => {
    const { window, document, server } = await openGrid(t, { clusterSize: 6 });
    await excludeByHand(window, document, [5, 6]);
    assert.equal(server.lastBody("/api/faces/exclude").bulk, true);
    const section = clusterSection(document, "Cluster 5");
    await pressIgnoreCluster(window, document, section);
    assert.equal(server.lastBody("/api/faces/exclude").bulk, true);
  });

  test("the server's warning on a bulk exclusion is shown, not thrown away", async (t) => {
    const { window, document, server, dialogs } = await openGrid(t, {
      clusterSize: 6, excludeReply: { success: true, excluded: 2, warning: "A sentence from the server." },
    });
    await excludeByHand(window, document, [5, 6]);
    assert.deepEqual(dialogs.asked.filter((q) => q.kind === "say").map((q) => q.text), ["A sentence from the server."]);
    assert.ok(server.lastBody("/api/faces/exclude"));
  });

  test("Undo is not offered while the exclusion's sentence is open, only after its OK (#4171)", async (t) => {
    const { window, document, dialogs } = await openGrid(t, {
      clusterSize: 6, excludeReply: { success: true, excluded: 2, change: 31, warning: "A sentence from the server." },
    });
    dialogs.answer = (q) => (q.kind === "say" ? LEAVE_OPEN : true);
    await pressIgnoreCluster(window, document, clusterSection(document, "Cluster 5"));
    assert.equal(document.querySelectorAll(".page-question").length, 1, "the sentence is open");
    assert.ok(undoBar(document).classList.contains("hidden"), "Undo offered behind the open sentence");
    clickOn(window, document.querySelector(".page-question .btn-primary"));
    await advance(window, 60);
    assert.ok(!undoBar(document).classList.contains("hidden"), "Undo not offered after the OK");
  });

  test("Assign N after excluding one does not name the excluded face", async (t) => {
    const { window, document, server } = await openGrid(t, { clusterSize: 6 });
    const section = clusterSection(document, "Cluster 5");
    await excludeByHand(window, document, [6]);

    const accept = section.querySelector(".cluster-suggestion-assign");
    assert.ok(accept, "the cluster lost its one-click assign");
    assert.ok(accept.textContent.includes("Assign 5"),
      `the button still counts the excluded face: ${accept.textContent}`);

    clickOn(window, accept);
    await advance(window, 150);
    assert.deepEqual(idsIn(server.lastBody("/api/faces/match-bulk")), [1, 2, 3, 4, 5]);
  });

  test("Assign Cluster after excluding one does not name the excluded face", async (t) => {
    const { window, document, server } = await openGrid(t, { clusterSize: 6 });
    const section = clusterSection(document, "Cluster 5");
    await excludeByHand(window, document, [2]);

    clickOn(window, buttonIn(section, "Assign Cluster"));
    await advance(window, 80);
    const popup = document.querySelector(".page-question[data-question='name']");
    assert.ok(popup, "the name question did not open");
    const input = popup.querySelector("input");
    const title = popup.querySelector("h2");
    assert.ok(title.textContent.includes("Assign 5 "), `the question counts: ${title.textContent}`);
    assert.equal(input.getAttribute("list"), "people-datalist", "the people are not offered as the name is typed");
    input.value = GUESS;
    input.dispatchEvent(new window.Event("input", { bubbles: true }));
    clickOn(window, buttonIn(popup, "OK"));
    await advance(window, 150);

    assert.deepEqual(idsIn(server.lastBody("/api/faces/match-bulk")), [1, 3, 4, 5, 6]);
  });

  test("a cluster left with one face is no longer offered as a cluster", async (t) => {
    const { window, document } = await openGrid(t, { clusterSize: 5 });
    const section = clusterSection(document, "Cluster 5");
    await assignByHand(window, document, [1, 2, 3, 4]);

    assert.ok(section.isConnected, "the survivor's group vanished with its last card");
    assert.ok(cardFor(document, 5), "the survivor's card went missing");
    assert.equal(buttonIn(section, "Ignore Cluster"), undefined,
      "one face is not a cluster, yet Ignore Cluster is still offered for it");
    assert.equal(buttonIn(section, "Assign Cluster"), undefined);
    assert.equal(section.querySelector(".cluster-suggestion-assign"), null);
    const heading = section.querySelector(".matching-group-title").textContent;
    // Its heading claims no group: "Unclustered", or in a grid ranked against the person "On their own".
    assert.match(heading, /^(Unclustered|On their own) /, `heading: ${heading}`);
  });

  test("a cluster emptied entirely disappears", async (t) => {
    const { window, document } = await openGrid(t, { clusterSize: 3 });
    const section = clusterSection(document, "Cluster 5");
    await assignByHand(window, document, [1, 2, 3]);
    assert.equal(section.isConnected, false);
  });
});

describe("Undo is offered for what the server confirmed", () => {
  afterEach(() => closeAllApps());

  test("a refused assignment offers no Undo and gives the button back", async (t) => {
    const { window, document } = await openGrid(t, {
      clusterSize: 4,
      matchStatus: 400,
      matchReply: { success: false, error: "Cannot match: already tagged." },
    });
    const section = clusterSection(document, "Cluster 5");
    const accept = section.querySelector(".cluster-suggestion-assign");
    clickOn(window, accept);
    await advance(window, 150);

    assert.ok(undoBar(document).classList.contains("hidden"),
      `Undo offered for a batch the server refused: ${document.getElementById("assign-undo-text").textContent}`);
    assert.equal(accept.disabled, false, "the button stays dead after a failure");
    assert.ok(accept.textContent.includes("Assign 4"), `label: ${accept.textContent}`);
  });

  test("Undo is offered once the server has confirmed the assignment", async (t) => {
    const { window, document } = await openGrid(t, { clusterSize: 4 });
    const section = clusterSection(document, "Cluster 5");
    clickOn(window, section.querySelector(".cluster-suggestion-assign"));
    await advance(window, 150);
    assert.ok(!undoBar(document).classList.contains("hidden"));
    assert.ok(document.getElementById("assign-undo-text").textContent.includes("Assigned 4"));
  });

  test("Undo covers only the faces the server says it assigned", async (t) => {
    const { window, document, server } = await openGrid(t, {
      clusterSize: 4,
      matchReply: { success: true, matched: 3, matched_ids: [1, 2, 3], skipped_excluded: [4], change: 31 },
    });
    const section = clusterSection(document, "Cluster 5");
    clickOn(window, section.querySelector(".cluster-suggestion-assign"));
    await advance(window, 150);

    assert.ok(document.getElementById("assign-undo-text").textContent.includes("Assigned 3"),
      document.getElementById("assign-undo-text").textContent);
    clickOn(window, document.getElementById("btn-assign-undo"));
    await advance(window, 100);
    assert.deepEqual(server.lastBody("/api/history/31/undo"), { apply: true }, "the change that named them is undone");
    assert.deepEqual([1, 2, 3, 4].map((id) => cardFor(document, id) !== null), [true, true, true, true],
      "the faces the server named came back; the one left out never left");
  });

  // Found, not fixed (the branch's findings, a `wrong` row): the Undo bar keeps the faces of the cluster's action, but the
  // change it undoes is state.lastAssignChange, which any later Assign Selected overwrites (web/faces/assign.js, the Undo
  // button's handler). Marked todo so the trunk stays green; the fix makes it pass and removes the mark.
  test("Undo after a cluster's Assign and then an Assign Selected undoes the cluster's change", { todo: "a wrong finding of this branch" }, async (t) => {
    const { window, document, server } = await openGrid(t, {
      clusterSize: 4,
      matchReply: (url, body) => (body.face_ids.includes(1)
        ? { success: true, matched_ids: body.face_ids, change: 31 }
        : { success: true, matched_ids: body.face_ids, change: 32 }),
    });
    server.on("/api/history/32/undo", { success: true, changed: 1, errors: [] });
    clickOn(window, clusterSection(document, "Cluster 5").querySelector(".cluster-suggestion-assign"));
    await advance(window, 150);
    assert.ok(document.getElementById("assign-undo-text").textContent.includes("Assigned 4"));
    await assignByHand(window, document, [20]);      // within the Undo's 20 s: the bar still offers the cluster's
    clickOn(window, document.getElementById("btn-assign-undo"));
    await advance(window, 100);
    assert.equal(server.lastBody("/api/history/32/undo"), undefined,
      "Undo of the cluster's four faces undid the change of the face assigned by hand");
    assert.deepEqual(server.lastBody("/api/history/31/undo"), { apply: true }, "the cluster's change was not undone");
  });

  test("a refused Ignore Cluster offers no Undo", async (t) => {
    const { window, document } = await openGrid(t, {
      clusterSize: 4,
      excludeStatus: 500,
      excludeReply: { error: "database is locked" },
    });
    const section = clusterSection(document, "Cluster 5");
    await pressIgnoreCluster(window, document, section);

    assert.ok(undoBar(document).classList.contains("hidden"),
      "Undo offered for an Ignore the server refused");
    assert.ok(cardFor(document, 1), "the faces left the grid although nothing was excluded");
  });
});
