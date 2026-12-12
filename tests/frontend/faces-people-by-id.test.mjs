/**
 * TagTuner with two people called alike (identity by id, stage 2, part C, phase 6): the owner's real case is one shared leaf, a pet
 * and a friend both called Sam, so the library here has a Sam under Friends and a Sam under Pets beside a Wren nobody shares a
 * name with. The answers are the server's shapes (/api/people, /api/people-with-counts with `person`, the Identify
 * queue's `person_id`, a face's `suggested_person_id`); names are made up.
 *
 * What the pages must do: show the name, with the full tag as the hover; choose a person by the id of their node, so the second
 * Sam is never the first; and, asked for a bare name two people have, ask WHICH, with both offered by their paths, and send the
 * person_id of the one chosen.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, PEOPLE_ROUTE, answerDialogs, LEAVE_OPEN } from "./harness.mjs";

afterEach(() => closeAllApps());

const SAM_FRIEND = { id: 40, name: "Sam", tag: "Friends/Sam" };
const SAM_PET = { id: 41, name: "Sam", tag: "Pets/Sam" };
const WREN = { id: 52, name: "Wren", tag: "Family/Ingersoll/Wren" };
const RECORDS = [SAM_FRIEND, SAM_PET, WREN];

const COUNTS = [
  { name: "Sam", count: 4, person_id: 40, person: SAM_FRIEND },
  { name: "Sam", count: 2, person_id: 41, person: SAM_PET },
  { name: "Wren", count: 3, person_id: 52, person: WREN },
];

function face(id, extra = {}) {
  return {
    id, photo_path: `D:\\xc\\photo${id}.jpg`, filename: `photo${id}.jpg`, box: [10, 10, 40, 40], prob: 0.99, mtime: 0, year: 2026,
    similarity: 0.0, cluster_id: -1, cluster_name: "Unclustered", other_names: [], suggested_name: null, suggested_similarity: 0,
    suggestion_strength: null, ...extra,
  };
}

function reviewPeople(faces = [face(1), face(2)]) {
  return new FakeServer()
    .on("/api/databases", { databases: ["ridge-track"], selected: "ridge-track" })
    .on("/api/photos", [])
    .on("/api/people-with-counts", COUNTS)
    .first(PEOPLE_ROUTE, RECORDS)
    .on("/api/person-faces", { faces, total: faces.length })
    .on("/api/faces/match-bulk", { success: true, matched_ids: faces.map((each) => each.id) })
    .on("/api/person/rename", { success: true, photos_affected: 1, photos_rewritten: 1 });
}

async function openReviewPeople(t, server = reviewPeople()) {
  const ctx = await loadApp("faces", { t, url: "http://localhost:8090/ridge-track/faces/", server,
    before: (window) => window.localStorage.setItem("tagtuner.peopleSort", "name") });
  const select = ctx.document.getElementById("tuner-mode");
  select.value = "face-matching";
  select.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
  await flush(ctx.window, 8);
  ctx.server = server;
  ctx.rows = () => [...ctx.document.querySelectorAll("#photo-list .photo-item")];
  return ctx;
}

const wait = (window, ms = 40) => new Promise((resolve) => window.setTimeout(resolve, ms));

describe("Review People lists the two Sams as two people", () => {
  test("a name is shown as it is; the full tag is the hover that tells two Sams apart", async (t) => {
    const ctx = await openReviewPeople(t);
    assert.deepEqual(ctx.rows().map((row) => row.querySelector(".photo-title").textContent),
      ["Sam", "Sam", "Wren"]);
    assert.deepEqual(ctx.rows().map((row) => row.title), ["Friends/Sam", "Pets/Sam", "Family/Ingersoll/Wren"]);
  });

  test("choosing the second Sam opens THEIR faces, by id; only their row is active; the address keeps the id", async (t) => {
    const ctx = await openReviewPeople(t);
    click(ctx.window, ctx.rows()[1]);
    await flush(ctx.window, 8);
    const asked = ctx.server.urls().filter((url) => url.includes("/api/person-faces"));
    assert.equal(asked.length, 1);
    assert.ok(asked[0].includes("person_id=41") && !asked[0].includes("name="), asked[0]);
    assert.deepEqual(ctx.rows().map((row) => row.classList.contains("active")), [false, true, false]);
    assert.equal(ctx.document.getElementById("matching-person-name").textContent, "Sam");
    assert.ok(ctx.window.location.search.includes("person_id=41"), ctx.window.location.search);
    // The list drawn again keeps the same person active, not the first called Sam.
    ctx.document.getElementById("people-sort").value = "count";
    ctx.document.getElementById("people-sort").dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await flush(ctx.window, 4);
    assert.deepEqual(ctx.rows().filter((row) => row.classList.contains("active")).map((row) => row.personId), [41]);
  });

  test("a person with no id (a name no tag has) is still asked for by name", async (t) => {
    const server = reviewPeople().first("/api/people-with-counts", [{ name: "Fenn", count: 1, person_id: null, person: null }]);
    const ctx = await openReviewPeople(t, server);
    click(ctx.window, ctx.rows()[0]);
    await flush(ctx.window, 8);
    assert.ok(server.urls().some((url) => url.includes("/api/person-faces?name=Fenn")), server.urls().join("\n"));
  });

  test("an address that names the person and the id opens exactly that person", async (t) => {
    const server = reviewPeople();
    const ctx = await loadApp("faces", { t, server,
      url: "http://localhost:8090/ridge-track/faces/?mode=face-matching&person=Sam&person_id=41" });
    await flush(ctx.window, 10);
    const asked = server.urls().filter((url) => url.includes("/api/person-faces"));
    assert.ok(asked.length >= 1 && asked.every((url) => url.includes("person_id=41")), asked.join("\n"));
  });
});

describe("naming faces as one of two people called alike", () => {
  async function withGrid(t) {
    const ctx = await openReviewPeople(t);
    click(ctx.window, ctx.rows()[2]);          // Wren's faces: two to be named as a Sam
    await flush(ctx.window, 8);
    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    cards.forEach((card) => click(ctx.window, card, { ctrlKey: true }));
    await wait(ctx.window);
    return ctx;
  }

  function type(ctx, text) {
    const input = ctx.document.getElementById("input-reassign-name");
    input.value = text;
    input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
  }

  test("the picker offers a name once, and a Wren by name", async (t) => {
    const ctx = await withGrid(t);
    const offered = [...ctx.document.querySelectorAll("#people-datalist option")].map((option) => option.value);
    assert.deepEqual(offered, ["Sam", "Wren"]);
  });

  test("a tag path typed names that person by id, with no question", async (t) => {
    const ctx = await withGrid(t);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    type(ctx, "Pets/Sam");
    click(ctx.window, ctx.document.getElementById("btn-reassign-selected"));
    await wait(ctx.window);
    const body = ctx.server.lastBody("/api/faces/match-bulk");
    assert.deepEqual(body, { face_ids: body.face_ids, person_id: 41 });
    assert.equal(ctx.document.querySelector(".person-choice"), null, "nothing to ask");
  });

  test("the bare name Sam asks which, offers both by path, and sends the id of the one chosen", async (t) => {
    const ctx = await withGrid(t);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    type(ctx, "Sam");
    click(ctx.window, ctx.document.getElementById("btn-reassign-selected"));
    await wait(ctx.window);
    const question = ctx.document.querySelector(".person-choice");
    assert.ok(question, "the page asks");
    assert.deepEqual([...question.querySelectorAll(".person-choice-tag")].map((each) => each.textContent.trim()),
      ["Friends/Sam", "Pets/Sam"]);
    assert.deepEqual([...question.querySelectorAll(".person-choice-option")].map((each) => each.title), ["Friends/Sam", "Pets/Sam"]);
    assert.equal(ctx.server.lastBody("/api/faces/match-bulk"), undefined, "nothing is sent until the owner says which");
    question.querySelector('input[value="1"]').click();
    question.querySelector("input[value='1']").dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    click(ctx.window, question.querySelector('[data-choice="choose"]'));
    await wait(ctx.window);
    assert.equal(ctx.server.lastBody("/api/faces/match-bulk").person_id, 41);
    assert.equal(ctx.document.querySelector(".person-choice"), null);
  });

  test("declining the question names nobody", async (t) => {
    const ctx = await withGrid(t);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    type(ctx, "sam");
    click(ctx.window, ctx.document.getElementById("btn-reassign-selected"));
    await wait(ctx.window);
    click(ctx.window, ctx.document.querySelector(".person-choice .btn-cancel"));
    await wait(ctx.window);
    assert.equal(ctx.server.lastBody("/api/faces/match-bulk"), undefined);
    assert.equal(ctx.document.querySelector(".person-choice"), null);
  });

  test("a person with one name is named by id without being asked", async (t) => {
    const ctx = await withGrid(t);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    type(ctx, "Wren");
    click(ctx.window, ctx.document.getElementById("btn-reassign-selected"));
    await wait(ctx.window);
    assert.equal(ctx.server.lastBody("/api/faces/match-bulk").person_id, 52);
  });

  test("a name nobody has makes a new person, by name, after asking", async (t) => {
    const ctx = await withGrid(t);
    const asked = [];
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : ((text) => { asked.push(text); return true; })(q.message)));
    type(ctx, "Fenn Ashdown");
    click(ctx.window, ctx.document.getElementById("btn-reassign-selected"));
    await wait(ctx.window);
    assert.match(asked[0], /not currently in the database/);
    assert.equal(ctx.server.lastBody("/api/faces/match-bulk").person_name, "Fenn Ashdown");
    assert.equal(ctx.server.lastBody("/api/faces/match-bulk").person_id, undefined);
  });

  test("a person merged or deleted in another window (404) is told in the server's words and the people are read again", async (t) => {
    const ctx = await withGrid(t);
    const dialogs = answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    ctx.server.first("/api/faces/match-bulk", { success: false, error: "That person is no longer in the tag tree (they may have been merged or removed in another window): reload the page." }, { status: 404 });
    const asked = (what) => ctx.server.urls().filter((url) => url.includes(what)).length;
    const before = [asked("/api/people?include_hidden=1"), asked("/api/people-with-counts")];
    type(ctx, "Pets/Sam");
    click(ctx.window, ctx.document.getElementById("btn-reassign-selected"));
    await wait(ctx.window, 120);
    assert.match(dialogs.asked.find((q) => q.kind === "say")?.text || "", /no longer in the tag tree/);
    assert.equal(asked("/api/people?include_hidden=1"), before[0] + 1, "the people are read again");
    assert.equal(asked("/api/people-with-counts"), before[1] + 1, "so is the list");
  });

  test("the server's warning and the faces it left excluded are said as one sentence, the grid changed behind it", async (t) => {
    // Two browser alerts in turn were two sentences; the page's one slot would close the first with the second.
    const ctx = await withGrid(t);
    const dialogs = answerDialogs(ctx, (q) => (q.person || q.kind === "say" ? LEAVE_OPEN : q.kind === "name" ? null : true));
    ctx.server.first("/api/faces/match-bulk", { success: true, matched_ids: [1], skipped_excluded: [2],
                                                warning: "1 photo(s) could not be written." });
    type(ctx, "Pets/Sam");
    click(ctx.window, ctx.document.getElementById("btn-reassign-selected"));
    await wait(ctx.window, 80);
    const said = dialogs.asked.filter((q) => q.kind === "say");
    assert.equal(said.length, 1, "one sentence");
    assert.match(said[0].text, /^1 photo\(s\) could not be written\. 1 of these faces was excluded, so it was not assigned/);
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 1, "the sentence is open");
    assert.deepEqual([...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")].map((card) => Number(card.dataset.faceId)),
      [2], "the named face left the grid behind the sentence; the excluded one stays");
    click(ctx.window, ctx.document.querySelector(".page-question .btn-primary"));
    await wait(ctx.window);
    assert.equal(ctx.document.querySelector(".page-question"), null);
  });

  test("a refused rename says why, in the server's words", async (t) => {
    const ctx = await openReviewPeople(t);
    click(ctx.window, ctx.rows()[1]);
    await flush(ctx.window, 8);
    ctx.server.first("/api/person/rename", { success: false, error: "Sammy is already filed there: merge them instead." }, { status: 400 });
    const dialogs = answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? ((() => "Sammy")(q.message) || null) : true));
    click(ctx.window, ctx.document.getElementById("btn-rename-person"));
    await wait(ctx.window, 100);
    assert.match(dialogs.asked.find((q) => q.kind === "say")?.text || "", /merge them instead/);
  });

  test("renaming the second Sam renames that person: the id travels with the old name", async (t) => {
    const ctx = await openReviewPeople(t);
    click(ctx.window, ctx.rows()[1]);
    await flush(ctx.window, 8);
    const prompts = [];
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? (((text) => { prompts.push(text); return "Sammy"; })(q.message) || null) : true));
    click(ctx.window, ctx.document.getElementById("btn-rename-person"));
    await wait(ctx.window);
    assert.match(prompts[0], /Rename person "Sam" to:/);
    assert.deepEqual(ctx.server.lastBody("/api/person/rename"), { person_id: 41, old_name: "Sam", new_name: "Sammy" });
  });
});

describe("one question at a time, about the people it was asked about", () => {
  const ALEX_T = { id: 60, name: "Alex", tag: "Family/Thackeray/Cousins/Alex" };
  const ALEX_I = { id: 61, name: "Alex", tag: "Family/Ingersoll/Cousins/Alex" };

  test("Assign pressed again while its Which person? is open asks nothing more: the question stays, and its choice writes once", async (t) => {
    const server = reviewPeople().first(PEOPLE_ROUTE, [...RECORDS, ALEX_T, ALEX_I]);
    const ctx = await openReviewPeople(t, server);
    click(ctx.window, ctx.rows()[2]);
    await flush(ctx.window, 8);
    [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")].forEach((card) => click(ctx.window, card, { ctrlKey: true }));
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    const assign = (text) => {
      const input = ctx.document.getElementById("input-reassign-name");
      input.value = text;
      input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
      click(ctx.window, ctx.document.getElementById("btn-reassign-selected"));
    };
    assign("Sam");
    await wait(ctx.window);
    assign("Alex");
    await wait(ctx.window);
    const questions = ctx.document.querySelectorAll(".person-choice");
    assert.equal(questions.length, 1, "one at a time");
    // The button is held while its question is open (web/common/dialog.js holdWhileAsked): Alex is not asked over Sam.
    assert.deepEqual([...questions[0].querySelectorAll(".person-choice-tag")].map((each) => each.textContent.trim()),
      ["Friends/Sam", "Pets/Sam"]);
    click(ctx.window, questions[0].querySelector('[data-choice="choose"]'));
    await wait(ctx.window, 80);
    const bulk = ctx.server.calls.filter((call) => call.url.includes("/api/faces/match-bulk"));
    assert.equal(bulk.length, 1, "one question, one write");
    assert.equal(bulk[0].body.person_id, 40);
  });

  test("the strip's Match pressed again before its write's reply asks nothing more and writes once", async (t) => {
    // The control is held until the write answers, not only while its question is open (#4163).
    let answer = null;
    const server = reviewPeople()
      .first("/api/photos", [{ path: "D:/xc/photo1.jpg", filename: "photo1.jpg", folder: "D:/xc", year: "2026", unmatched_count: 1 }])
      .on("/api/photo-details", (url) => ({
        path: decodeURIComponent(url.split("path=")[1]), filename: "photo1.jpg", year: "2026", caption: "", tags: [], people: [],
        faces: [{ id: 7, box: [10, 10, 40, 40], name: null, excluded: false, max_similarity: 0 }],
      }))
      .on("/api/face-matches", [])
      .on("/api/face/match", () => new Promise((resolve) => { answer = resolve; }));
    const ctx = await loadApp("faces", { t, url: "http://localhost:8090/ridge-track/faces/", server });
    await flush(ctx.window, 8);
    click(ctx.window, ctx.document.querySelector("#photo-list .folder-header"));
    click(ctx.window, ctx.document.querySelector("#photo-list .photo-item"));
    await flush(ctx.window, 8);
    click(ctx.window, ctx.document.querySelector(".face-card"));
    await flush(ctx.window, 4);
    const card = ctx.document.querySelector(".face-card");
    card.querySelector(".custom-match-input").value = "Fenn Ashdown";
    const match = [...card.querySelectorAll("button")].find((button) => button.textContent === "Match");
    const dialogs = answerDialogs(ctx, true);   // "not currently in the database": Create
    const matches = () => server.calls.filter((call) => call.url.includes("/api/face/match")).length;
    click(ctx.window, match);
    await wait(ctx.window);
    assert.equal(matches(), 1, "the face is named after the question's Create");
    click(ctx.window, match);
    await wait(ctx.window);
    assert.equal(dialogs.asked.length, 1, "Match pressed while its write is under way asked again");
    assert.equal(matches(), 1, "one question, one write");
    answer({ success: true, changed: 1, untag: {} });
    await wait(ctx.window);
    assert.equal(matches(), 1);
  });
});

describe("a suggestion pill under a face", () => {
  test("a double click names the face once (#4172)", async (t) => {
    let answer = null;
    const server = reviewPeople()
      .first("/api/photos", [{ path: "D:/xc/photo1.jpg", filename: "photo1.jpg", folder: "D:/xc", year: "2026", unmatched_count: 1 }])
      .on("/api/photo-details", (url) => ({
        path: decodeURIComponent(url.split("path=")[1]), filename: "photo1.jpg", year: "2026", caption: "", tags: [], people: [],
        faces: [{ id: 7, box: [10, 10, 40, 40], name: null, excluded: false, max_similarity: 0 }],
      }))
      .on("/api/face-matches", [{ name: "Wren", person: WREN }])
      .on("/api/face/match", () => new Promise((resolve) => { answer = resolve; }));
    const ctx = await loadApp("faces", { t, url: "http://localhost:8090/ridge-track/faces/", server });
    await flush(ctx.window, 8);
    click(ctx.window, ctx.document.querySelector("#photo-list .folder-header"));
    click(ctx.window, ctx.document.querySelector("#photo-list .photo-item"));
    await flush(ctx.window, 8);
    click(ctx.window, ctx.document.querySelector(".face-card"));
    await flush(ctx.window, 8);
    const pill = ctx.document.querySelector(".suggestion-pill");
    assert.ok(pill, "no suggestion pill");
    click(ctx.window, pill);
    click(ctx.window, pill);
    await wait(ctx.window);
    assert.equal(server.calls.filter((call) => call.url.includes("/api/face/match")).length, 1, "two clicks, two matches");
    answer({ success: true, changed: 1, untag: {} });
    await wait(ctx.window);
  });
});

describe("Identify Faces with the two Sams", () => {
  const QUEUE = [
    { name: "Sam", count: 2, person_id: 40, person: SAM_FRIEND },
    { name: "Sam", count: 1, person_id: 41, person: SAM_PET },
    { name: "Unknown Faces", count: 1, unit: "face", person_id: null, person: null },
  ];

  function identify(faces) {
    return new FakeServer()
      .on("/api/unmatched-faces/people", QUEUE)
      .on("/api/unmatched-faces/person-matches", {
        faces, total_count: faces.length, unclustered_total: 0, unclustered_shown: 0, has_more: false, page: 1, limit: -1 })
      .on("/api/unmatched-faces/build-status", { active: false })
      .on("/api/faces/match-bulk", { success: true, matched_ids: faces.map((each) => each.id) })
      .on("/api/people-with-counts", [])
      .first(PEOPLE_ROUTE, RECORDS);
  }

  test("the queue's rows are told apart by id and each opens its own candidates", async (t) => {
    const server = identify([face(1, { cluster_id: 0, cluster_name: "Cluster 1", band: "likely" })]);
    const ctx = await loadApp("faces", { t, server, url: "http://localhost:8090/ridge-track/faces/?mode=unmatched-faces" });
    await flush(ctx.window, 8);
    const rows = [...ctx.document.querySelectorAll("#photo-list .photo-item")];
    assert.deepEqual(rows.map((row) => row.querySelector(".photo-title").textContent), ["Unknown Faces", "Sam", "Sam"]
      .sort((a, b) => (a === "Unknown Faces" ? -1 : b === "Unknown Faces" ? 1 : 0)));
    click(ctx.window, rows.find((row) => row.personId === 41));
    await flush(ctx.window, 8);
    assert.ok(server.urls().some((url) => url.includes("/api/unmatched-faces/person-matches?person_id=41")), server.urls().join("\n"));
  });

  test("a cluster's guess is the person by id, and one click names them by id", async (t) => {
    const guessed = face(1, { cluster_id: 0, cluster_name: "Cluster 1", band: "likely", suggested_name: "Sam", suggested_person_id: 41,
      suggested_similarity: 0.93, suggestion_strength: "likely" });
    const server = identify([guessed, face(2, { cluster_id: 0, cluster_name: "Cluster 1", band: "likely" })]);
    const ctx = await loadApp("faces", { t, server,
      url: "http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=Unknown%20Faces" });
    await flush(ctx.window, 10);
    // Unknown Faces holds the guess; a cluster offers it.
    const label = ctx.document.querySelector(".cluster-suggestion-label");
    assert.ok(label, "the cluster offers its guess");
    assert.match(label.textContent, /^Looks like Sam \(93%\)$/);
    click(ctx.window, ctx.document.querySelector(".cluster-suggestion-assign"));
    await wait(ctx.window, 60);
    assert.equal(server.lastBody("/api/faces/match-bulk").person_id, 41);
  });
});
