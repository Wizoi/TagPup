/**
 * Working through faces, the owner is told what a name does to the photo, and offered only what applies.
 *
 * Naming a face writes the person's tag into the photo file, and taking a name off removes it (tagpup/services/face_people.py),
 * but nothing on the Faces page said so. The action bar stood there with nothing selected ("Assign 0 to ...", "Unmatch
 * Selected (0)", "Exclude (0)"), offered Unmatch in Identify Faces where no face has a name, and put two red buttons side by
 * side. A face of an open photo led with its database id and box coordinates.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, PEOPLE_ROUTE, answerDialogs } from "./harness.mjs";

afterEach(() => closeAllApps());

const ROWAN = { id: 21, name: "Rowan Thackeray", tag: "People/Rowan Thackeray" };

function face(id) {
  return {
    id, photo_path: `D:\\Meet\\m${id}.jpg`, filename: `m${id}.jpg`, box: [10, 10, 40, 40], prob: 0.99, mtime: 0, year: 2026,
    similarity: 0, cluster_id: -1, cluster_name: "Unclustered", other_names: [], suggested_name: null, suggested_similarity: 0,
    suggestion_strength: null,
  };
}

function server() {
  return new FakeServer()
    .on("/api/databases", { databases: ["ridge-track"], selected: "ridge-track" })
    .on("/api/photos", [{ path: "D:\\Meet\\120.jpg", filename: "120.jpg", unmatched_count: 1, matched_count: 1, mtime: 1,
      year: "2026", folder: "D:\\Meet" }])
    .on("/api/photo-details", {
      path: "D:\\Meet\\120.jpg", filename: "120.jpg", year: "2026", caption: "", tags: [], people: ["Rowan Thackeray"],
      faces: [{ id: 335, box: [10, 10, 40, 40], name: null, excluded: false, max_similarity: 0.4 },
              { id: 336, box: [50, 10, 90, 40], name: "Rowan Thackeray", tag_id: 21, excluded: false, max_similarity: 0.9 }],
    })
    .on("/api/face-matches", [])
    .on("/api/people-with-counts", [{ name: "Rowan Thackeray", count: 2, person_id: 21, person: ROWAN }])
    .on(PEOPLE_ROUTE, [ROWAN])
    .on("/api/person-faces", { faces: [face(1), face(2)], total: 2 })
    .on("/api/unmatched-faces/people", [{ name: "Unknown Faces", count: 2, unit: "face" }])
    .on("/api/unmatched-faces/person-matches", {
      faces: [face(1), face(2)], total_count: 2, unclustered_total: 2, unclustered_shown: 2, has_more: false, page: 1, limit: -1,
    });
}

async function open(t, query) {
  const ctx = await loadApp("faces", { t, server: server(), url: `http://localhost:8090/ridge-track/faces/?${query}` });
  await flush(ctx.window, 8);
  return ctx;
}

const bar = (document) => document.getElementById("selection-bar");
const shown = (el) => {
  for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
    if (node.classList.contains("hidden")) return false;
  }
  return true;
};
const more = (document) => document.getElementById("more-actions");
const cards = (document) => [...document.querySelectorAll("#matching-faces-grid .face-match-item")];

describe("the selection's actions", () => {
  test("in Identify Faces: none until a face is selected, then Assign, the sentence, and Exclude under More", async (t) => {
    const { window, document } = await open(t, `mode=unmatched-faces&person=${encodeURIComponent("Unknown Faces")}`);
    assert.equal(cards(document).length, 2, "fixture: the bucket's faces are shown");
    assert.ok(!shown(bar(document)), "the bar shows with nothing selected");

    click(window, cards(document)[0]);
    await flush(window, 4);
    assert.ok(shown(bar(document)), "a face selected, and still no bar");
    assert.match(document.getElementById("writes-note").textContent, /writes the person's tag into the photo file/);
    assert.match(document.getElementById("writes-note").textContent, /Undo in History/);
    assert.ok(!shown(document.getElementById("btn-unmatch-selected")), "Unmatch offered for faces that have no name");
    assert.ok(!shown(more(document)), "the More menu starts closed");
    assert.match(document.getElementById("btn-exclude-selected").textContent, /Exclude \(1\)/);
    assert.ok(more(document).contains(document.getElementById("btn-exclude-selected")), "Exclude is under More");
  });

  test("a selection cleared while More is open closes it, and the next selection opens on the bar alone", async (t) => {
    const { window, document } = await open(t, `mode=unmatched-faces&person=${encodeURIComponent("Unknown Faces")}`);
    click(window, cards(document)[0]);
    await flush(window, 4);
    click(window, document.getElementById("btn-more-actions"));
    await flush(window, 2);
    assert.ok(shown(more(document)), "More did not open");
    assert.equal(document.getElementById("btn-more-actions").getAttribute("aria-expanded"), "true");

    click(window, cards(document)[0]);   // the only face selected, clicked again: nothing selected
    await flush(window, 4);
    assert.ok(!shown(bar(document)), "the bar stayed with nothing selected");
    assert.ok(more(document).classList.contains("hidden"), "the menu was left open behind the hidden bar");
    assert.equal(document.getElementById("btn-more-actions").getAttribute("aria-expanded"), "false");

    click(window, cards(document)[1]);
    await flush(window, 4);
    assert.ok(shown(bar(document)) && !shown(more(document)), "the next selection opened on the menu");
  });

  test("in Review People: Unmatch and Exclude both under More, so no two red buttons sit together", async (t) => {
    const ctx = await loadApp("faces", { t, server: server(), url: "http://localhost:8090/ridge-track/faces/" });
    const { window, document } = ctx;
    const select = document.getElementById("tuner-mode");
    select.value = "face-matching";
    select.dispatchEvent(new window.Event("change", { bubbles: true }));
    await flush(window, 8);
    click(window, document.querySelector("#photo-list .photo-item"));
    await flush(window, 8);
    assert.ok(!shown(bar(document)), "the bar shows with nothing selected");

    click(window, cards(document)[0]);
    await flush(window, 4);
    click(window, document.getElementById("btn-more-actions"));
    await flush(window, 2);
    const unmatch = document.getElementById("btn-unmatch-selected");
    assert.ok(shown(unmatch), "a named face cannot be unmatched");
    assert.match(unmatch.textContent, /Unmatch \(1\)/);
    const redOutsideMore = [...bar(document).querySelectorAll(".btn-danger, .danger")]
      .filter((el) => shown(el) && !more(document).contains(el));
    assert.deepEqual(redOutsideMore.map((el) => el.id), [], "a red button outside More");

    // A press elsewhere on the page closes it.
    document.body.dispatchEvent(new window.Event("pointerdown", { bubbles: true }));
    assert.ok(!shown(more(document)), "More stayed open after a press elsewhere");
  });

  test("in Review People: one face unmatched, then another: the second is sent too", async (t) => {
    const fake = server().on("/api/faces/unmatch-bulk", { success: true });
    const ctx = await loadApp("faces", { t, server: fake, url: "http://localhost:8090/ridge-track/faces/" });
    const { window, document } = ctx;
    answerDialogs(ctx, () => true);
    const select = document.getElementById("tuner-mode");
    select.value = "face-matching";
    select.dispatchEvent(new window.Event("change", { bubbles: true }));
    await flush(window, 8);
    click(window, document.querySelector("#photo-list .photo-item"));
    await flush(window, 8);

    for (const card of cards(document).slice(0, 2)) {
      click(window, card);
      await flush(window, 4);
      click(window, document.getElementById("btn-more-actions"));
      click(window, document.getElementById("btn-unmatch-selected"));
      await flush(window, 8);
    }
    const sent = fake.calls.filter((c) => c.method === "POST" && c.url.includes("/api/faces/unmatch-bulk"));
    assert.equal(sent.length, 2, "Unmatch worked once and then stayed disabled");
  });

  test("in Identify Faces: one face excluded, then another: the second is sent too", async (t) => {
    const fake = server().on("/api/faces/exclude", { success: true, excluded: 1 });
    const ctx = await loadApp("faces", { t, server: fake,
      url: `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent("Unknown Faces")}` });
    const { window, document } = ctx;
    await flush(window, 8);
    for (const id of [1, 2]) {
      click(window, document.querySelector(`#matching-faces-grid [data-face-id="${id}"]`));
      await flush(window, 4);
      click(window, document.getElementById("btn-more-actions"));
      // A browser sends no click to a disabled button; the page's own test of it is the property.
      assert.equal(document.getElementById("btn-exclude-selected").disabled, false, `Exclude is disabled for face ${id}`);
      click(window, document.getElementById("btn-exclude-selected"));
      await flush(window, 6);
      const reason = document.querySelector("#exclude-reason-choices button");
      assert.ok(reason, `the reasons were not asked for face ${id}: Exclude stayed disabled`);
      click(window, reason);
      await flush(window, 8);
    }
    const sent = fake.calls.filter((c) => c.method === "POST" && c.url.includes("/api/faces/exclude"));
    assert.deepEqual(sent.map((c) => c.body.face_ids), [[1], [2]]);
  });

  test("in Identify Faces: a face selected while an Exclude is on its way cannot send it again", async (t) => {
    let answer;
    const held = new Promise((resolve) => { answer = resolve; });
    const fake = server().on("/api/faces/exclude", () => held);
    const ctx = await loadApp("faces", { t, server: fake,
      url: `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent("Unknown Faces")}` });
    const { window, document } = ctx;
    await flush(window, 8);
    click(window, document.querySelector('#matching-faces-grid [data-face-id="1"]'));
    await flush(window, 4);
    click(window, document.getElementById("btn-more-actions"));
    click(window, document.getElementById("btn-exclude-selected"));
    await flush(window, 6);
    click(window, document.querySelector("#exclude-reason-choices button"));
    await flush(window, 4);
    click(window, document.querySelector('#matching-faces-grid [data-face-id="2"]'));
    await flush(window, 4);
    assert.equal(document.getElementById("btn-exclude-selected").disabled, true,
      "a face selected while the Exclude was on its way freed the button");
    answer({ success: true, excluded: 1 });
    await flush(window, 8);
    assert.equal(document.getElementById("btn-exclude-selected").disabled, false, "the button stayed held after the write");
  });

  test("in Ungrouped, with nothing selected, Assign Cluster asks whom and assigns the cluster", async (t) => {
    const grouped = (id) => ({ ...face(id), cluster_id: 3, cluster_name: "Cluster 3", similarity: 0.9, band: "likely" });
    const fake = server()
      .first("/api/unmatched-faces/people", [{ name: "Ungrouped", count: 2, unit: "face" }])
      .first("/api/unmatched-faces/person-matches", {
        faces: [grouped(7), grouped(8)], total_count: 2, unclustered_total: 0, unclustered_shown: 0, has_more: false, page: 1,
        limit: -1,
      })
      .on("/api/faces/match-bulk", { success: true, matched: 2, matched_ids: [7, 8], change: 40 });
    const ctx = await loadApp("faces", { t, server: fake,
      url: `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent("Ungrouped")}` });
    const { window, document } = ctx;
    answerDialogs(ctx, (q) => (q.kind === "name" ? "Rowan Thackeray" : true));
    await flush(window, 8);
    assert.ok(!shown(bar(document)), "fixture: nothing is selected, so the bar and its name field are hidden");
    const assign = [...document.querySelectorAll("#matching-faces-grid .cluster-action")]
      .find((b) => b.textContent.includes("Assign Cluster"));
    assert.ok(assign, "fixture: the cluster offers Assign Cluster");
    click(window, assign);
    await flush(window, 10);
    const sent = fake.calls.filter((c) => c.method === "POST" && c.url.includes("/api/faces/match-bulk"));
    assert.equal(sent.length, 1, "Assign Cluster asked for a name in a field the owner cannot see");
    assert.deepEqual(sent[0].body.face_ids.sort(), [7, 8]);
    assert.equal(sent[0].body.person_id, 21);
  });

  test("the Exclude question says a named face's tag comes off the photo file", async (t) => {
    const { document } = await open(t, `mode=unmatched-faces&person=${encodeURIComponent("Unknown Faces")}`);
    const note = document.getElementById("exclude-writes-note");
    assert.ok(document.getElementById("exclude-reason-modal").contains(note));
    assert.match(note.textContent.replace(/\s+/g, " "), /person's tag comes off the photo file/);
  });
});

describe("a face of an open photo", () => {
  test("leads with who it is; its id and box are behind details, and Match says what it writes", async (t) => {
    const { window, document } = await open(t, `mode=folder-match&photo=${encodeURIComponent("D:\\Meet\\120.jpg")}`);
    const card = document.querySelector("#faces-grid .face-card");
    assert.ok(card, "fixture: the photo's faces are shown");
    assert.doesNotMatch(card.querySelector(".face-card-header").textContent, /Face ID|Coords/);
    const details = card.querySelector("details.face-ids");
    assert.ok(details && !details.open, "the id and box are not behind a closed details");
    assert.match(details.textContent, /Face ID: \d+/);
    click(window, card);
    await flush(window, 4);
    assert.match(card.querySelector(".face-edit-panel .writes-note").textContent, /photo file/);
  });
});
