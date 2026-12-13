/**
 * Suggestions, one decision at a time: "Is this Rowan? 90%" -- Yes, Someone else, Not a person, Skip -- by click and by key
 * (docs/plans/faces-four-tabs.md, cut 3; web/faces/decide.js).
 *
 * The owner works through a person's faces from the keyboard: Y, S, N, Space. Each decision is one write of the grid's own
 * (match-bulk, exclude), never two for keys pressed fast; a write that fails shows the decision again; a person chosen while
 * one is written gets their own decisions, not the last person's next one; a person finished offers the next who needs
 * attention; Show all is the grid, remembered; Z is the Undo bar's undo.
 *
 * Rowan's grid as the server sends it (tagpup.services.identify): a group of two faces (Cluster 1, the most like her), and
 * two faces in no group. Wren's: one face.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, PEOPLE_ROUTE, answerDialogs, answer, intersect, LEAVE_OPEN } from "./harness.mjs";

afterEach(() => closeAllApps());

const ROWAN = { id: 21, name: "Rowan Thackeray", tag: "People/Rowan Thackeray" };
const WREN = { id: 22, name: "Wren Halloway", tag: "People/Wren Halloway" };

function face(id, { cluster = -1, likeness = 0.5, suggested = null, photo = id, year = 2026 } = {}) {
  return {
    id, photo_id: photo, photo_path: `D:\\Meet\\m${photo}.jpg`, filename: `m${photo}.jpg`, box: [10, 10, 40, 40], prob: 0.99, mtime: 0,
    year, similarity: cluster === -1 ? 0 : 0.9, cluster_id: cluster, cluster_name: cluster === -1 ? "Unclustered" : `Cluster ${cluster + 1}`,
    other_names: [], suggested_name: suggested ? suggested.name : null, suggested_person_id: suggested ? suggested.id : null,
    suggested_similarity: suggested ? 0.88 : 0.2, suggestion_strength: suggested ? "likely" : null, person_similarity: likeness,
    band: likeness >= 0.8 ? "likely" : "possible",
  };
}

const grid = (faces) => ({ faces, total_count: faces.length, unclustered_total: 0, unclustered_shown: 0, has_more: false, page: 1, limit: -1 });

/**
 * The library: Rowan and Wren waiting in Suggestions. `rowan` is her grid's faces; `writes` answers a write (the url and
 * body) or leaves the route's reply to it; `queue()` the Suggestions list as it stands.
 */
function server({ rowan = [face(1, { cluster: 0, likeness: 0.9 }), face(2, { cluster: 0, likeness: 0.9 }), face(3, { likeness: 0.7 }),
  face(4, { likeness: 0.5, suggested: WREN })], queue = null } = {}) {
  const rows = () => [
    { name: "Rowan Thackeray", count: 4, unit: "photo", person_id: 21, person: ROWAN },
    { name: "Wren Halloway", count: 1, unit: "photo", person_id: 22, person: WREN },
  ];
  return new FakeServer()
    .on("/api/databases", { databases: ["ridge-track"], selected: "ridge-track" })
    .on("/api/photos", [])
    .on(PEOPLE_ROUTE, [ROWAN, WREN])
    .on("/api/people-faces", { "id:21": 900, "id:22": 901 })
    .on("/api/people-with-counts", [{ name: "Rowan Thackeray", count: 6, person_id: 21, person: ROWAN }])
    .on("/api/person-faces", grid([face(30)]))
    .on("/api/unmatched-faces/people", () => (queue ? queue() : rows()))
    .on("/api/unmatched-faces/person-matches", (url) => (url.includes("person_id=22") ? grid([face(11, { likeness: 0.8 })]) : grid(rowan)))
    .on("/api/faces/match-bulk", (url, body) => ({ success: true, person: ROWAN, matched: body.face_ids.length, matched_ids: body.face_ids,
      skipped_excluded: [], tags_written: body.face_ids.length, not_named: [], change: 40 }))
    // Unnamed faces excluded write no photo: no change of the journal, every face plain (tagpup/web/face_routes.py), and the
    // Undo bar restores them by /api/faces/restore.
    .on("/api/faces/exclude", (url, body) => ({ success: true, excluded: body.face_ids.length, tags_removed: 0, change: null, left: [], plain: body.face_ids }))
    .on("/api/faces/restore", (url, body) => ({ success: true, restored: body.face_ids.length }))
    .on("/api/history/40/undo", { success: true, errors: [], faces_left: 0 })
    .on("/api/photo-details", { tags: [], people: [] })
    .on("/api/face-matches", []);
}

async function open(t, fake = server(), person = ROWAN) {
  const url = `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent(person.name)}&person_id=${person.id}`;
  const ctx = await loadApp("faces", { t, server: fake, url });
  await flush(ctx.window, 12);
  return ctx;
}

const card = (document) => document.querySelector("#decision-view .decision-card");
const shownIds = (document) => (card(document)?.dataset.faceIds || "").split(",").filter(Boolean).map(Number).sort((a, b) => a - b);
const posted = (ctx, route) => ctx.server.calls.filter((c) => c.method === "POST" && c.url.includes(route)).map((c) => c.body);
const button = (document, kind) => document.querySelector(`#decision-view [data-decision="${kind}"]`);
const key = (ctx, name, extra = {}) => ctx.document.body.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true, ...extra }));
const settle = (ctx) => flush(ctx.window, 12);
/** A reply held until the test lets it go: [the route's function, let it go with a body]. */
function held() {
  let release;
  const reply = new Promise((resolve) => { release = resolve; });
  return [() => reply, (body) => release(body)];
}

describe("one decision at a time", () => {
  test("a person in Suggestions opens on their first decision: the question, the likeness, their face, what each answer writes", async (t) => {
    const { document } = await open(t);
    assert.ok(!document.getElementById("decision-view").classList.contains("hidden"), "the decision view is not shown");
    assert.ok(document.getElementById("matching-grid-card").classList.contains("deciding"), "the grid is shown beside it");
    assert.deepEqual(shownIds(document), [1, 2], "the group most like her is not first");
    assert.match(card(document).querySelector(".decision-question").textContent, /Is this Rowan Thackeray\? 90%/);
    assert.match(card(document).querySelector(".decision-reference img").getAttribute("src"), /face-crop\?id=900/, "her own face is not beside it");
    // Her Suggestions are unnamed faces on photos already tagged with her: Yes names them and writes no file.
    const writes = card(document).querySelector(".decision-writes").textContent;
    assert.match(writes, /Yes names these 2 faces Rowan Thackeray \(their photos already carry Rowan Thackeray's tag\)/);
    assert.match(writes, /Someone else writes that person's keyword into the photos; Not a person changes no file/);
    assert.doesNotMatch(writes, /Yes writes/, "the card says Yes writes a keyword the photos already carry");
    assert.match(card(document).querySelector(".decision-left").textContent, /3 left for Rowan Thackeray/);
  });

  test("a decision is only the faces it shows: a group cut at a cardful, the most alike first, its band tabs apart", async (t) => {
    // Her group of sixteen: fourteen on the grid's Likely tab (0.95 down to 0.82), two on its Maybe tab (0.6).
    const likely = Array.from({ length: 14 }, (_, i) => face(100 + i, { cluster: 0, likeness: 0.95 - i * 0.01 }));
    const maybe = [face(200, { cluster: 0, likeness: 0.6 }), face(201, { cluster: 0, likeness: 0.6 })];
    const ctx = await open(t, server({ rowan: [...maybe, ...likely] }));
    assert.deepEqual(shownIds(ctx.document), likely.slice(0, 12).map((f) => f.id), "the decision is not the twelve most alike");
    assert.equal(card(ctx.document).querySelectorAll(".decision-crop").length, 12, "a face of the decision is not shown");
    assert.match(card(ctx.document).querySelector(".decision-likeness").textContent, /^84\u201395%$/, "the least alike face's likeness is hidden");
    key(ctx, "y");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk").map((b) => b.face_ids), [likely.slice(0, 12).map((f) => f.id)],
      "Yes named faces the card did not show");
    assert.deepEqual(shownIds(ctx.document), [112, 113], "the rest of the Likely tab's group is not the next decision");
    key(ctx, "y");
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [200, 201], "the group's Maybe faces were joined to its Likely ones");
    assert.match(card(ctx.document).querySelector(".decision-likeness").textContent, /^60%$/);
  });

  test("two faces of one photo in her group are two decisions, so Yes can name each", async (t) => {
    const ctx = await open(t, server({ rowan: [face(1, { cluster: 0, likeness: 0.9 }), face(2, { cluster: 0, likeness: 0.88, photo: 1 }),
      face(3, { cluster: 0, likeness: 0.86 })] }));
    assert.deepEqual(shownIds(ctx.document), [1, 3], "two faces of one photo were put in one decision");
    key(ctx, "y");
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [2]);
    key(ctx, "y");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk").map((b) => b.face_ids), [[1, 3], [2]]);
  });

  test("Yes, by click and by key: the faces named her, one write each, the next decision drawn", async (t) => {
    const ctx = await open(t);
    click(ctx.window, button(ctx.document, "yes"));
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk").map((b) => [b.face_ids, b.person_id]), [[[1, 2], 21]]);
    assert.deepEqual(shownIds(ctx.document), [3]);
    key(ctx, "y");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk").map((b) => b.face_ids), [[1, 2], [3]]);
    assert.deepEqual(shownIds(ctx.document), [4]);
    assert.match(ctx.document.getElementById("assign-undo-text").textContent, /Assigned 1 face to Rowan Thackeray/);
  });

  test("Not a person, by click and by key: the faces excluded with the server's own reason, no question asked", async (t) => {
    const ctx = await open(t);
    const asked = answerDialogs(ctx, () => true);
    click(ctx.window, button(ctx.document, "not"));
    await settle(ctx);
    key(ctx, "N");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/exclude").map((b) => [b.face_ids, b.reason]), [[[1, 2], ""], [[3], ""]]);
    assert.deepEqual(asked.asked, [], "a question stood between the key and the decision");
    assert.deepEqual(shownIds(ctx.document), [4]);
  });

  test("Skip, by click, Space and Right: nothing written, the next drawn, and the skipped offered again at the end", async (t) => {
    const ctx = await open(t);
    click(ctx.window, button(ctx.document, "skip"));
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [3]);
    key(ctx, " ");
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [4]);
    key(ctx, "ArrowRight");
    await settle(ctx);
    assert.equal(ctx.server.calls.filter((c) => c.method === "POST").length, 0, "a skip wrote something");
    const done = ctx.document.querySelector("#decision-view .decision-finished");
    assert.match(done.textContent, /Done with Rowan Thackeray/);
    click(ctx.window, [...done.querySelectorAll("button")].find((b) => b.textContent === "Go through them again"));
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [1, 2]);
  });

  test("Someone else, by click and by key: the picker starts from who the named faces say, and names the one chosen", async (t) => {
    const ctx = await open(t);
    const asked = answerDialogs(ctx, (q) => (q.kind === "name" ? "Wren Halloway" : true));
    click(ctx.window, button(ctx.document, "someone"));
    await settle(ctx);
    key(ctx, "s");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk").map((b) => [b.face_ids, b.person_id]), [[[1, 2], 22], [[3], 22]]);
    assert.equal(asked.asked.filter((q) => q.kind === "name").length, 2);
    assert.deepEqual(shownIds(ctx.document), [4]);
    assert.match(card(ctx.document).querySelector(".decision-other").textContent, /it looks like Wren Halloway \(88%\)/);
  });

  test("Someone else as a name no tag has: asked before a tag is made, named and offered back; declined, nothing written", async (t) => {
    const ctx = await open(t);
    let create = false;
    const asked = answerDialogs(ctx, (q) => (q.kind === "name" ? "Juniper Ashdown" : create));
    key(ctx, "s");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk"), [], "a person tag was made though the question was declined");
    assert.deepEqual(shownIds(ctx.document), [1, 2]);
    create = true;
    key(ctx, "s");
    await settle(ctx);
    const questions = asked.asked.filter((q) => q.kind !== "name");
    assert.equal(questions.length, 2);
    assert.match(questions[1].message, /"Juniper Ashdown" is not currently in the database\. Do you want to create a new person tag and name these 2 faces as them\?/);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk").map((b) => b.face_ids), [[1, 2]]);
    assert.match(ctx.document.getElementById("assign-undo-text").textContent, /Assigned 2 faces to Juniper Ashdown/);
    assert.deepEqual(shownIds(ctx.document), [3]);
  });

  test("Someone else declined: nothing written, the same decision", async (t) => {
    const ctx = await open(t);
    answerDialogs(ctx, () => null);
    key(ctx, "s");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk"), []);
    assert.deepEqual(shownIds(ctx.document), [1, 2]);
    assert.ok(!button(ctx.document, "yes").disabled, "the decision stayed held");
  });

  test("Y pressed three times while the write is on its way, and held down: one write", async (t) => {
    const [reply, release] = held();
    const fake = server().first("/api/faces/match-bulk", reply);
    const ctx = await open(t, fake);
    key(ctx, "y");
    key(ctx, "y");
    key(ctx, "Y");
    key(ctx, "y", { repeat: true });
    await settle(ctx);
    assert.equal(posted(ctx, "/api/faces/match-bulk").length, 1, "the faces were sent twice");
    assert.ok(button(ctx.document, "yes").disabled, "the decision was not held while written");
    release({ success: true, person: ROWAN, matched: 2, matched_ids: [1, 2], skipped_excluded: [], tags_written: 2, not_named: [], change: 40 });
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [3]);
    assert.equal(posted(ctx, "/api/faces/match-bulk").length, 1, "a held key wrote the next decision too");
  });

  test("Y, S, N and Z wait while the enlarged photo or the library menu is over the decision", async (t) => {
    const ctx = await open(t);
    const asked = answerDialogs(ctx, () => true);
    // A crop clicked shows its face's photo in the details pane; the pane's photo clicked is the enlarged photo.
    click(ctx.window, card(ctx.document).querySelector(".decision-crop"));
    await settle(ctx);
    click(ctx.window, ctx.document.getElementById("matching-detail-img"));
    await settle(ctx);
    assert.ok(!ctx.document.getElementById("image-zoom").classList.contains("hidden"), "fixture: the photo is not enlarged");
    for (const name of ["y", "s", "n", "z"]) key(ctx, name);
    await settle(ctx);
    assert.equal(ctx.server.calls.filter((c) => c.method === "POST").length, 0, "a key under the enlarged photo wrote");
    assert.deepEqual(asked.asked, [], "a key under the enlarged photo asked a question");
    ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    await settle(ctx);
    click(ctx.window, ctx.document.querySelector(".chrome-pill-button"));
    await settle(ctx);
    assert.equal(ctx.document.querySelector(".chrome-pill-button").getAttribute("aria-expanded"), "true", "fixture: the menu is not open");
    for (const name of ["y", "n"]) key(ctx, name);
    await settle(ctx);
    assert.equal(ctx.server.calls.filter((c) => c.method === "POST").length, 0, "a key under the library menu wrote");
    assert.deepEqual(shownIds(ctx.document), [1, 2]);
  });

  test("a write that fails puts the decision back with what failed", async (t) => {
    const fake = server().first("/api/faces/match-bulk", answer(503, { success: false, error: "The share did not answer" }));
    const ctx = await open(t, fake);
    answerDialogs(ctx, () => true);
    key(ctx, "y");
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [1, 2], "the decision was lost");
    assert.match(card(ctx.document).querySelector(".decision-error").textContent, /Not written/);
    assert.ok(!button(ctx.document, "yes").disabled, "it cannot be tried again");
  });

  test("another person chosen while a decision is written: theirs is drawn, not the last person's next", async (t) => {
    const [reply, release] = held();
    const fake = server().first("/api/faces/match-bulk", reply);
    const ctx = await open(t, fake);
    key(ctx, "y");
    await settle(ctx);
    click(ctx.window, [...ctx.document.querySelectorAll("#photo-list .photo-item")].find((li) => li.personId === 22));
    await settle(ctx);
    release({ success: true, person: ROWAN, matched: 2, matched_ids: [1, 2], skipped_excluded: [], tags_written: 2, not_named: [], change: 40 });
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [11], "Rowan's next decision was drawn over Wren's");
    assert.match(card(ctx.document).querySelector(".decision-question").textContent, /Is this Wren Halloway\?/);
  });

  test("a person finished: the list lets her go, the card stays and offers the next who needs attention", async (t) => {
    let written = false;
    const queue = () => [
      ...(written ? [] : [{ name: "Rowan Thackeray", count: 1, unit: "photo", person_id: 21, person: ROWAN }]),
      { name: "Wren Halloway", count: 1, unit: "photo", person_id: 22, person: WREN },
    ];
    const fake = server({ rowan: [face(1, { likeness: 0.9 })], queue })
      .first("/api/faces/match-bulk", (url, body) => {
        written = true;
        return { success: true, person: ROWAN, matched: 1, matched_ids: body.face_ids, skipped_excluded: [], tags_written: 1, not_named: [], change: 40 };
      });
    const ctx = await open(t, fake);
    key(ctx, "y");
    await settle(ctx);
    const done = ctx.document.querySelector("#decision-view .decision-finished");
    assert.ok(done, "the finished card is not shown");
    assert.ok(!ctx.document.getElementById("face-matching-content").classList.contains("hidden"), "the list taking her out hid the card");
    const next = done.querySelector(".decision-next");
    assert.match(next.textContent, /Next: Wren Halloway/);
    click(ctx.window, next);
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [11]);
  });

  test("Show all: a face selected in her grid is said to be on photos already tagged with her, not a keyword written", async (t) => {
    const ctx = await open(t);
    click(ctx.window, ctx.document.getElementById("decision-view-all"));
    await settle(ctx);
    click(ctx.window, ctx.document.querySelector("#matching-faces-grid .face-match-item"));
    await settle(ctx);
    const note = ctx.document.getElementById("writes-note").textContent;
    assert.match(note, /already carry this person's tag: naming a face as them writes nothing into the file/);
    assert.match(note, /naming someone else writes that person's tag into the photo file/);
  });

  test("her last decision written with a warning: the list lets her go while it waits for OK, and the finished card stays", async (t) => {
    let excluded = false;
    const queue = () => [
      ...(excluded ? [] : [{ name: "Rowan Thackeray", count: 1, unit: "photo", person_id: 21, person: ROWAN }]),
      { name: "Wren Halloway", count: 1, unit: "photo", person_id: 22, person: WREN },
    ];
    const fake = server({ rowan: [face(1, { likeness: 0.9 })], queue })
      .first("/api/faces/exclude", (url, body) => {
        excluded = true;
        return { success: true, excluded: 1, tags_removed: 0, change: null, left: [], plain: body.face_ids,
          warning: "A photo's sidecar could not be read." };
      });
    const ctx = await open(t, fake);
    const asked = answerDialogs(ctx, () => LEAVE_OPEN);
    key(ctx, "n");
    await settle(ctx);
    assert.equal(asked.asked.length, 1, "fixture: the warning was not said");
    assert.ok(!ctx.document.getElementById("face-matching-content").classList.contains("hidden"),
      "the list read again while the warning waited hid her card");
    click(ctx.window, ctx.document.querySelector(".page-question .btn-primary"));
    await settle(ctx);
    assert.ok(!ctx.document.getElementById("face-matching-content").classList.contains("hidden"), "her card was hidden");
    assert.match(ctx.document.querySelector("#decision-view .decision-finished").textContent, /Done with Rowan Thackeray/);
  });

  test("Show all is the grid, remembered for the mode; One at a time comes back; People offers neither", async (t) => {
    const ctx = await open(t);
    const { document, window } = ctx;
    click(window, document.getElementById("decision-view-all"));
    await settle(ctx);
    assert.ok(document.getElementById("decision-view").classList.contains("hidden"));
    assert.ok(!document.getElementById("matching-grid-card").classList.contains("deciding"));
    // The grid as it was: on its Likely tab, her group.
    assert.equal(document.querySelectorAll("#matching-faces-grid .face-match-item").length, 2, "the grid is not the person's");
    assert.deepEqual(JSON.parse(window.localStorage.getItem("tagtuner.faceViews")), { "unmatched-faces": "all" });
    key(ctx, "y");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/match-bulk"), [], "Y wrote from the grid");
    click(window, document.getElementById("decision-view-one"));
    await settle(ctx);
    assert.deepEqual(shownIds(document), [1, 2]);
    click(window, document.getElementById("task-people"));
    await settle(ctx);
    assert.ok(!document.getElementById("face-matching-content").classList.contains("hidden"), "fixture: her named faces are shown");
    assert.ok(document.getElementById("decision-switch").classList.contains("hidden"), "People offers one decision at a time");
    assert.ok(document.getElementById("decision-view").classList.contains("hidden"));
  });

  test("N then Z: unnamed faces on the grid's open tab are restored and their decision shown again first", async (t) => {
    const ctx = await open(t);
    key(ctx, "n");
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [3]);
    key(ctx, "z");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/restore").map((b) => b.face_ids), [[1, 2]], "Z did not restore the faces");
    assert.deepEqual(shownIds(ctx.document), [1, 2], "the decision undone did not come back");
  });

  test("N then Z: a face on another band tab, never drawn behind the decisions, comes back as the next decision", async (t) => {
    const ctx = await open(t);
    key(ctx, " ");
    await settle(ctx);
    assert.equal(ctx.document.querySelector('#matching-faces-grid [data-face-id="3"]'), null, "fixture: face 3 was drawn");
    key(ctx, "n");
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [4]);
    key(ctx, "z");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/restore").map((b) => b.face_ids), [[3]]);
    assert.deepEqual(shownIds(ctx.document), [3], "the face of the other tab did not come back");
  });

  test("N on her last decision, then Z: the list lets her go and takes her back, and the decision is shown again", async (t) => {
    let excluded = false;
    const queue = () => [
      ...(excluded ? [] : [{ name: "Rowan Thackeray", count: 1, unit: "photo", person_id: 21, person: ROWAN }]),
      { name: "Wren Halloway", count: 1, unit: "photo", person_id: 22, person: WREN },
    ];
    const fake = server({ rowan: [face(1, { likeness: 0.9 })], queue })
      .first("/api/faces/exclude", (url, body) => {
        excluded = true;
        return { success: true, excluded: 1, tags_removed: 0, change: null, left: [], plain: body.face_ids };
      })
      .first("/api/faces/restore", (url, body) => {
        excluded = false;
        return { success: true, restored: body.face_ids.length };
      });
    const ctx = await open(t, fake);
    key(ctx, "n");
    await settle(ctx);
    assert.ok(ctx.document.querySelector("#decision-view .decision-finished"), "fixture: she is not finished");
    key(ctx, "z");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/restore").map((b) => b.face_ids), [[1]]);
    assert.deepEqual(shownIds(ctx.document), [1], "her last decision did not come back");
    assert.match(card(ctx.document).querySelector(".decision-question").textContent, /Is this Rowan Thackeray\?/);
  });

  test("N on faces the grid behind had not drawn, the grid scrolled past them, then Z: Select All takes only the cards on screen", async (t) => {
    // Her Likely tab: a group of 201 from 2026, a screenful, and a group of two from 2025 still to draw when N is pressed.
    const big = Array.from({ length: 201 }, (_, i) => face(1000 + i, { cluster: 0, likeness: 0.9 }));
    const small = [face(300, { cluster: 1, likeness: 0.95, year: 2025 }), face(301, { cluster: 1, likeness: 0.95, year: 2025 })];
    const ctx = await open(t, server({ rowan: [...big, ...small] }));
    assert.deepEqual(shownIds(ctx.document), [300, 301], "fixture: the group of two is not the first decision");
    key(ctx, "n");
    await settle(ctx);
    click(ctx.window, ctx.document.getElementById("decision-view-all"));
    await settle(ctx);
    // The owner scrolls to the end of the grid: the 2025 group is passed, with nothing of it left to draw.
    await intersect(ctx.window, [...ctx.document.querySelectorAll("#matching-faces-grid .grid-more")]);
    await settle(ctx);
    click(ctx.window, ctx.document.getElementById("decision-view-one"));
    await settle(ctx);
    key(ctx, "z");
    await settle(ctx);
    assert.deepEqual(posted(ctx, "/api/faces/restore").map((b) => b.face_ids), [[300, 301]]);
    assert.deepEqual(shownIds(ctx.document), [300, 301], "the faces undone are not the next decision");
    click(ctx.window, ctx.document.getElementById("decision-view-all"));
    await settle(ctx);
    click(ctx.window, ctx.document.getElementById("btn-matching-select-all"));
    await settle(ctx);
    const drawn = ctx.document.querySelectorAll("#matching-faces-grid .face-match-item").length;
    assert.equal(drawn, 201, "fixture: the grid drew other cards");
    assert.match(ctx.document.getElementById("btn-exclude-selected").textContent, /Exclude \(201\)/,
      "Select All took faces the grid never drew");
  });

  test("Z undoes the last decision through History's undo, and shows it again first, a face the grid behind never drew too", async (t) => {
    const ctx = await open(t);
    key(ctx, "y");
    await settle(ctx);
    key(ctx, "y");
    await settle(ctx);
    assert.deepEqual(shownIds(ctx.document), [4]);
    // Face 3 is on the grid's Maybe tab, never drawn behind the decisions (the grid opened on Likely).
    assert.equal(ctx.document.querySelector('#matching-faces-grid [data-face-id="3"]'), null, "fixture: face 3 was drawn");
    key(ctx, "z");
    await settle(ctx);
    assert.equal(posted(ctx, "/api/history/40/undo").length, 1, "Z did not undo the change");
    assert.deepEqual(shownIds(ctx.document), [3], "the decision undone is not shown again");
    key(ctx, "z");
    await settle(ctx);
    assert.equal(posted(ctx, "/api/history/40/undo").length, 1, "Z undid a change the bar no longer offers");
    assert.match(ctx.document.querySelector("#decision-view .decision-left").textContent, /Nothing to undo here/);
  });
});
