/**
 * Identify Faces: what the panel does with the candidates it is given.
 *
 * Reported from the running app: the sidebar said "2 photos" for a name and the
 * panel showed nothing at all.
 *
 * The server returns every candidate for a name, including the ones DBSCAN could
 * not group -- deliberately, flagged `cluster_id: -1` with `similarity: 0.0` and
 * ranked last, because a face that forms no cluster is still a face somebody may
 * recognise. The page bucketed candidates into >= 0.9 and >= 0.8 and let everything
 * else fall off the end of the chain, which is all of them when nothing clustered.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { advance, loadApp, FakeServer, closeAllApps, testClock, answerDialogs, LEAVE_OPEN } from "./harness.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const NAME = "Lena Zorina";

/** The band the server names for a face this alike (tagpup.core.clustering.band):
 *  likely from 0.80, possible from 0.70. The page decides nothing from the number. */
function bandFor(similarity) {
  if (similarity >= 0.80) return "likely";
  return similarity >= 0.70 ? "possible" : null;
}

/** A face as the server sends it. */
function face(id, similarity, clusterId) {
  return {
    id,
    photo_path: `D:\\xc\\photo${id % 2}.jpg`,
    filename: `photo${id % 2}.jpg`,
    box: [10, 10, 40, 40],
    prob: 0.99,
    mtime: 0,
    year: 2025,
    similarity,
    band: bandFor(similarity),
    cluster_id: clusterId,
    cluster_name: clusterId === -1 ? "Unclustered" : `Cluster ${clusterId + 1}`,
  };
}

function serverWith(faces, count = 2) {
  return new FakeServer()
    .on("/api/unmatched-faces/people", [{ name: NAME, count }])
    .on("/api/unmatched-faces/person-matches", {
      faces,
      total_count: faces.length,
      unclustered_total: faces.filter((f) => f.cluster_id === -1).length,
      unclustered_shown: faces.filter((f) => f.cluster_id === -1).length,
      has_more: false,
      page: 1,
      limit: -1,
    })
    .on("/api/people-with-counts", [])
    .on("/api/people", []);
}

async function openPerson(t, faces) {
  const server = serverWith(faces)
    .on("/api/faces/exclude", { success: true, excluded: faces.length })
    .on("/api/faces/restore", { success: true, restored: faces.length })
    .on("/api/faces/unmatch-bulk", { success: true })
    .on("/api/faces/match-bulk", { success: true, matched: faces.length, change: 31 })
    .on("/api/history/31/undo", { success: true, changed: faces.length, errors: [] });
  const { window, document } = await loadApp("faces", {
    server,
    url: `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent(NAME)}`,
    t,
  });
  await advance(window, 120);
  return { window, document, server };
}

function cards(document) {
  return [...document.querySelectorAll("#matching-faces-grid .face-match-item")];
}

afterEach(() => closeAllApps());

describe("candidates that clustered with nothing", () => {
  // The reported case: 15 faces across 2 photos, every one at similarity 0.0.
  const allUngrouped = Array.from({ length: 15 }, (_, i) => face(200 + i, 0.0, -1));

  test("they are shown rather than silently dropped", async (t) => {
    const { document } = await openPerson(t, allUngrouped);
    assert.ok(
      cards(document).length > 0,
      "the sidebar counted candidates the panel then refused to render"
    );
  });

  test("the Unclustered tab appears and carries the count", async (t) => {
    const { document } = await openPerson(t, allUngrouped);
    const tab = document.getElementById("tab-low-conf");
    assert.ok(!tab.classList.contains("hidden"), "the tab stayed hidden");
    assert.match(tab.textContent, /Unclustered \(15\)/);
  });

  test("the panel opens on the tab that has them", async (t) => {
    // Opening on an empty Likely tab is indistinguishable from having no
    // candidates at all, which is exactly how this was reported.
    const { document } = await openPerson(t, allUngrouped);
    assert.ok(
      document.getElementById("tab-low-conf").classList.contains("active"),
      "opened on a tab with nothing in it"
    );
  });

  test("the count line says how many are shown", async (t) => {
    const { document } = await openPerson(t, allUngrouped);
    assert.match(document.getElementById("matching-person-count").textContent, /15/);
  });
});

describe("candidates that did cluster", () => {
  const mixed = [
    face(1, 0.95, 0),
    face(2, 0.93, 0),
    face(3, 0.74, 1),   // possible: from 0.70, not yet 0.80
    face(4, 0.0, -1),
  ];

  test("the confident ones still open first", async (t) => {
    const { document } = await openPerson(t, mixed);
    assert.ok(document.getElementById("tab-matches").classList.contains("active"));
    assert.equal(cards(document).length, 2);
  });

  test("each tab counts only its own", async (t) => {
    const { document } = await openPerson(t, mixed);
    // Nobody to rank against: the bands are how close each face is to its own group.
    assert.match(document.getElementById("tab-matches").textContent, /Close groups \(2\)/);
    assert.match(document.getElementById("tab-outliers").textContent, /Loose groups \(1\)/);
    assert.match(document.getElementById("tab-low-conf").textContent, /Unclustered \(1\)/);
  });

  test("every candidate the server sent lands in exactly one tab", async (t) => {
    // The bug was a chain of else-ifs with no final else, so anything below 0.8
    // belonged nowhere. This pins the total rather than any one bucket.
    const { document } = await openPerson(t, mixed);
    const counts = ["tab-matches", "tab-outliers", "tab-low-conf"]
      .map((id) => Number((document.getElementById(id).textContent.match(/\((\d+)\)/) || [])[1] || 0));
    assert.equal(counts.reduce((a, b) => a + b, 0), mixed.length);
  });

  test("switching to Unclustered shows the unclustered one", async (t) => {
    const { document, window } = await openPerson(t, mixed);
    document.getElementById("tab-low-conf").click();
    await advance(window, 30);
    assert.equal(cards(document).length, 1);
  });
});

describe("a name with no candidates at all", () => {
  test("the Unclustered tab stays hidden", async (t) => {
    const { document } = await openPerson(t, []);
    assert.ok(document.getElementById("tab-low-conf").classList.contains("hidden"));
  });

  test("it says so rather than showing an empty grid", async (t) => {
    const { document } = await openPerson(t, []);
    assert.match(
      document.getElementById("matching-faces-grid").textContent,
      /No likely matches|No candidates/
    );
  });
});

describe("ignoring a cluster", () => {
  // Exclusion already meant "never offer this face to anyone", but reaching it
  // required ticking every face in the group. A cluster of a stranger at a meet can
  // be thirty faces, which is thirty clicks to say one thing.
  //
  // The confirmation is a real dialog rather than confirm(), because a native one
  // cannot carry the checkbox that lets somebody clicking through hundreds of
  // clusters say "stop asking me".
  const cluster = [face(10, 0.95, 0), face(11, 0.94, 0), face(12, 0.92, 0)];

  function ignoreButton(document) {
    return [...document.querySelectorAll(".matching-group-header button")]
      .find((b) => /Ignore Cluster/.test(b.textContent));
  }

  function dialog(document) {
    return document.getElementById("ignore-confirm-modal");
  }

  async function clickIgnore(t, { confirmIt = true, dontAskAgain = false } = {}) {
    const { document, window, server } = await openPerson(t, cluster);
    try {
      window.localStorage.clear();
    } catch (e) { /* no storage in this environment */ }
    ignoreButton(document).click();
    await advance(window, 20);

    if (!dialog(document).classList.contains("hidden")) {
      if (dontAskAgain) document.getElementById("ignore-confirm-dont-ask").checked = true;
      document.getElementById(
        confirmIt ? "btn-ignore-confirm-ok" : "btn-ignore-confirm-cancel"
      ).click();
    }
    await advance(window, 40);
    return { document, window, server };
  }

  test("every cluster offers it, beside Assign Cluster", async (t) => {
    const { document } = await openPerson(t, cluster);
    assert.ok(ignoreButton(document), "no way to ignore a cluster");
  });

  test("it asks before excluding anything", async (t) => {
    const { document, window, server } = await openPerson(t, cluster);
    ignoreButton(document).click();
    await advance(window, 20);

    assert.ok(!dialog(document).classList.contains("hidden"), "it did not ask");
    assert.equal(server.lastBody("/api/faces/exclude"), undefined,
                 "it excluded before the question was answered");
  });

  test("the question says how much it covers", async (t) => {
    const { document, window } = await openPerson(t, cluster);
    ignoreButton(document).click();
    await advance(window, 20);
    assert.match(document.getElementById("ignore-confirm-text").textContent,
                 /3 faces from 2 photos/);
  });

  test("cancelling changes nothing", async (t) => {
    const { server } = await clickIgnore(t, { confirmIt: false });
    assert.equal(server.lastBody("/api/faces/exclude"), undefined);
  });

  test("it does not ask twice for the same decision", async (t) => {
    // The bulk path prompts for a reason; asking again after a dialog that already
    // stated the scope is the friction that stops a feature being used.
    const { document, window, server } = await openPerson(t, cluster);
    let prompted = false;
    answerDialogs({ window, document: window.document }, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? ((() => { prompted = true; return "x"; })(q.message) || null) : true));
    ignoreButton(document).click();
    await advance(window, 20);
    document.getElementById("btn-ignore-confirm-ok").click();
    await advance(window, 40);

    assert.equal(prompted, false, "a second modal appeared for the same decision");
    assert.ok(server.lastBody("/api/faces/exclude"));
  });

  test("ticking don't ask again records the preference", async (t) => {
    const { window, server } = await clickIgnore(t, { dontAskAgain: true });
    assert.ok(server.lastBody("/api/faces/exclude"), "the first one did not go through");
    assert.equal(
      window.localStorage.getItem("tagtuner.confirmIgnoreCluster"),
      "never",
      "the choice was not remembered, so it will ask again next time"
    );
  });

  test("not ticking it leaves the question in place", async (t) => {
    const { window } = await clickIgnore(t);
    assert.equal(window.localStorage.getItem("tagtuner.confirmIgnoreCluster"), null);
  });

  test("with the preference stored, it acts without asking", async (t) => {
    // Each jsdom window has its own storage, so the preference is set directly
    // rather than carried from a previous window the way a browser would.
    const { document, window, server } = await openPerson(t, cluster);
    window.localStorage.setItem("tagtuner.confirmIgnoreCluster", "never");

    ignoreButton(document).click();
    await advance(window, 40);

    assert.ok(dialog(document).classList.contains("hidden"), "it asked anyway");
    assert.deepEqual(server.lastBody("/api/faces/exclude").face_ids, [10, 11, 12]);
  });

  test("with the question off, the undo is still offered", async (t) => {
    // Acting without asking is only reasonable because the way back is one click.
    const { document, window } = await openPerson(t, cluster);
    window.localStorage.setItem("tagtuner.confirmIgnoreCluster", "never");

    ignoreButton(document).click();
    await advance(window, 40);

    assert.ok(!document.getElementById("assign-undo-bar").classList.contains("hidden"));
  });
});

describe("face crop details", () => {
  // The panel is titled Face Crop Details and showed the source photo with a box
  // drawn on it, but never the crop itself -- the thing the matcher compares and
  // the thing you are being asked to recognise.
  const faces = [face(21, 0.95, 0), face(22, 0.94, 0)];

  async function selectFirstFace(t) {
    const { document, window, server } = await openPerson(t, faces);
    const card = document.querySelector("#matching-faces-grid .face-match-item");
    card.click();
    await advance(window, 60);
    return { document, window, server };
  }

  test("the crop is shown for the selected face", async (t) => {
    const { document } = await selectFirstFace(t);
    const crop = document.getElementById("matching-detail-crop");
    assert.match(crop.getAttribute("src"), /\/api\/face-crop\?id=21/);
  });

  test("the source photo is still shown alongside it", async (t) => {
    const { document } = await selectFirstFace(t);
    assert.match(
      document.getElementById("matching-detail-img").getAttribute("src"),
      /\/api\/photo-file/
    );
  });

  test("the crop's pixel size is reported", async (t) => {
    const { document } = await selectFirstFace(t);
    // The fixture's box is [10, 10, 40, 40].
    assert.match(document.getElementById("matching-detail-crop-size").textContent, /30 x 30 px/);
  });

  test("a crop too small to match well is flagged", async (t) => {
    const { document } = await selectFirstFace(t);
    const size = document.getElementById("matching-detail-crop-size");
    assert.ok(size.classList.contains("is-small"), "a 30px crop was not flagged");
    assert.match(size.title, /less to match on/);
  });

  test("a crop of a workable size is not flagged", async (t) => {
    const big = [{ ...face(30, 0.95, 0), box: [0, 0, 120, 120] }];
    const { document, window } = await openPerson(t, big);
    document.querySelector("#matching-faces-grid .face-match-item").click();
    await advance(window, 60);

    const size = document.getElementById("matching-detail-crop-size");
    assert.equal(size.textContent, "120 x 120 px");
    assert.ok(!size.classList.contains("is-small"));
  });

  test("selecting another face swaps the crop", async (t) => {
    const { document, window } = await selectFirstFace(t);
    const cards = document.querySelectorAll("#matching-faces-grid .face-match-item");
    cards[1].click();
    await advance(window, 60);
    assert.match(
      document.getElementById("matching-detail-crop").getAttribute("src"),
      /id=22/
    );
  });
});

describe("saying why a face is offered", () => {
  // A candidate is an unnamed face in a photo whose keywords mention the name, where
  // no face there is linked to it yet. When a photo names two people and neither has
  // a face, both faces appear under both names -- correct, and impossible to work out
  // from a grid of faces with no explanation.
  const shared = [
    { ...face(41, 0.0, -1), photo_path: "D:\\xc\\group.jpg", other_names: ["Miko Zellweg"] },
    { ...face(42, 0.0, -1), photo_path: "D:\\xc\\group.jpg", other_names: ["Miko Zellweg"] },
    { ...face(43, 0.0, -1), photo_path: "D:\\xc\\solo.jpg", other_names: [] },
  ];

  test("the group says who else its photos name", async (t) => {
    const { document } = await openPerson(t, shared);
    const header = document.querySelector(".matching-group-header");
    assert.match(header.textContent, /also names Miko Zellweg/);
  });

  test("several other names are counted rather than listed", async (t) => {
    const many = [
      { ...face(44, 0.0, -1), other_names: ["Miko Zellweg", "Oren Ingram", "Emory Kade"] },
    ];
    const { document } = await openPerson(t, many);
    const note = document.querySelector(".competing-names-note");
    assert.match(note.textContent, /also names 3 others/);
    assert.match(note.title, /Miko Zellweg/);
  });

  test("the faces sharing a photo with another name are marked", async (t) => {
    const { document } = await openPerson(t, shared);
    const marked = [...document.querySelectorAll(".face-match-item")]
      .filter((el) => el.classList.contains("has-competing-names"));
    assert.equal(marked.length, 2, "the two faces from the shared photo are not marked");
  });

  test("a face whose photo names only this person is not marked", async (t) => {
    const { document } = await openPerson(t, shared);
    const items = [...document.querySelectorAll(".face-match-item")];
    const solo = items.find((el) => !el.classList.contains("has-competing-names"));
    assert.ok(solo, "every face was marked, including the unambiguous one");
  });

  test("the mark explains what to do about it", async (t) => {
    const { document } = await openPerson(t, shared);
    const marked = document.querySelector(".face-match-item.has-competing-names");
    assert.match(marked.title, /Miko Zellweg/);
    assert.match(marked.title, /stop being\s+offered/);
  });

  test("nothing is said when no photo names anyone else", async (t) => {
    const clean = [{ ...face(45, 0.0, -1), other_names: [] }];
    const { document } = await openPerson(t, clean);
    assert.equal(document.querySelector(".competing-names-note"), null);
  });
});

describe("suggesting who an unknown cluster is", () => {
  // Unknown Faces holds unnamed faces whose photo leaves no name unaccounted for,
  // and in this library most of those photos name nobody at all -- so the
  // keyword-driven queue has nothing to offer them under, however recognisable the
  // person. The answer is in the database: the faces already named.
  const cluster = [
    { ...face(51, 0.96, 0), suggested_name: "Emory Kade", suggested_similarity: 0.933 },
    { ...face(52, 0.95, 0), suggested_name: "Emory Kade", suggested_similarity: 0.933 },
  ];

  function suggestionButton(document) {
    return document.querySelector(".cluster-suggestion-label");
  }

  function acceptButton(document) {
    return document.querySelector(".cluster-suggestion-assign");
  }

  test("the cluster says who it looks like, with the number", async (t) => {
    const { document } = await openPerson(t, cluster);
    const btn = suggestionButton(document);
    assert.ok(btn, "no suggestion was offered");
    assert.match(btn.textContent, /Looks like Emory Kade \(93%\)/);
  });

  test("clicking it fills the name box rather than assigning", async (t) => {
    // Assigning is a separate, deliberate act: a suggestion at 93% is still a guess.
    const { document, window, server } = await openPerson(t, cluster);
    suggestionButton(document).click();
    await advance(window, 30);

    assert.equal(document.getElementById("input-reassign-name").value, "Emory Kade");
    assert.equal(server.lastBody("/api/faces/match-bulk"), undefined, "it assigned on its own");
  });

  test("it explains that it compared against named faces", async (t) => {
    const { document } = await openPerson(t, cluster);
    assert.match(suggestionButton(document).title, /already named Emory Kade/);
  });

  test("a cluster resembling nobody offers nothing", async (t) => {
    const anon = [
      { ...face(61, 0.96, 0), suggested_name: null, suggested_similarity: 0.41 },
      { ...face(62, 0.95, 0), suggested_name: null, suggested_similarity: 0.41 },
    ];
    const { document } = await openPerson(t, anon);
    assert.equal(suggestionButton(document), null, "it guessed at somebody anyway");
  });
});

describe("accepting a suggestion in one click", () => {
  const cluster = [
    { ...face(71, 0.96, 0), suggested_name: "Emory Kade", suggested_similarity: 0.933 },
    { ...face(72, 0.95, 0), suggested_name: "Emory Kade", suggested_similarity: 0.933 },
    { ...face(73, 0.94, 0), suggested_name: "Emory Kade", suggested_similarity: 0.933 },
  ];

  async function accept(t) {
    const { document, window, server } = await openPerson(t, cluster);
    document.querySelector(".cluster-suggestion-assign").click();
    await advance(window, 40);
    return { document, window, server };
  }

  test("the pill offers an assign button saying how many", async (t) => {
    const { document } = await openPerson(t, cluster);
    const btn = document.querySelector(".cluster-suggestion-assign");
    assert.ok(btn, "there is no way to accept the suggestion directly");
    assert.match(btn.textContent, /Assign 3/);
  });

  test("it does not stop to ask first", async (t) => {
    // A confirmation on every cluster is the same friction the button removes.
    // What makes that fair is the undo, not a prompt.
    const { document, window, server } = await openPerson(t, cluster);
    let asked = false;
    answerDialogs({ window, document: window.document }, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : (() => { asked = true; return true; })(q.message)));
    document.querySelector(".cluster-suggestion-assign").click();
    await advance(window, 40);

    assert.equal(asked, false, "it put a confirmation in the way");
    assert.ok(server.lastBody("/api/faces/match-bulk"), "nothing was assigned");
  });

  test("it says what it did, and offers it back", async (t) => {
    const { document } = await accept(t);
    const bar = document.getElementById("assign-undo-bar");
    assert.ok(!bar.classList.contains("hidden"), "no undo was offered");
    assert.match(document.getElementById("assign-undo-text").textContent,
                 /Assigned 3 faces to Emory Kade/);
  });

  test("undo is the journal's undo of the change that assigned them, and unmatches nobody", async (t) => {
    const { document, window, server } = await accept(t);
    document.getElementById("btn-assign-undo").click();
    await advance(window, 40);

    assert.deepEqual(server.lastBody("/api/history/31/undo"), { apply: true });
    assert.equal(server.lastBody("/api/faces/unmatch-bulk"), undefined, "faces were called nobody");
  });

  test("undoing clears the offer, so it cannot be applied twice", async (t) => {
    const { document, window } = await accept(t);
    document.getElementById("btn-assign-undo").click();
    await advance(window, 40);
    assert.ok(document.getElementById("assign-undo-bar").classList.contains("hidden"));
  });

  test("it can be dismissed without undoing", async (t) => {
    const { document, window, server } = await accept(t);
    document.getElementById("btn-assign-undo-dismiss").click();
    await advance(window, 20);

    assert.ok(document.getElementById("assign-undo-bar").classList.contains("hidden"));
    assert.equal(server.lastBody("/api/faces/unmatch-bulk"), undefined);
  });

  test("the label still only fills the box, assigning nothing", async (t) => {
    const { document, window, server } = await openPerson(t, cluster);
    document.querySelector(".cluster-suggestion-label").click();
    await advance(window, 30);

    assert.equal(document.getElementById("input-reassign-name").value, "Emory Kade");
    assert.equal(server.lastBody("/api/faces/match-bulk"), undefined);
  });
});

describe("the cluster header keeps still", () => {
  // Reported: three controls in three places, and Assign Cluster landing at a
  // different x on every cluster depending on the title's length and whether a
  // suggestion existed. These pin the structure that stops it moving.
  const withSuggestion = [
    { ...face(81, 0.96, 0), suggested_name: "Emory Kade", suggested_similarity: 0.93 },
    { ...face(82, 0.95, 0), suggested_name: "Emory Kade", suggested_similarity: 0.93 },
  ];
  const withoutSuggestion = [
    { ...face(91, 0.96, 0), suggested_name: null, suggested_similarity: 0.2 },
    { ...face(92, 0.95, 0), suggested_name: null, suggested_similarity: 0.2 },
  ];

  function header(document) {
    return document.querySelector(".matching-group-header");
  }

  test("the slot is there even when there is no suggestion", async (t) => {
    // An empty slot of the same width is what keeps the buttons still.
    const { document } = await openPerson(t, withoutSuggestion);
    const slot = header(document).querySelector(".matching-group-suggestion-slot");
    assert.ok(slot, "the reserved slot is missing, so the buttons will shift");
    assert.equal(slot.children.length, 0);
  });

  test("the suggestion goes in the slot, not inside the title", async (t) => {
    const { document } = await openPerson(t, withSuggestion);
    assert.ok(
      header(document).querySelector(".matching-group-suggestion-slot .cluster-suggestion"),
      "the suggestion is not in its slot"
    );
    assert.equal(
      document.querySelector(".matching-group-title .cluster-suggestion"),
      null,
      "the suggestion is still inside the title, where it pushes the buttons"
    );
  });

  test("the header holds the same slots either way", async (t) => {
    const a = await openPerson(t, withSuggestion);
    const shape = (doc) => [...header(doc).children].map((el) => el.className.split(" ")[0]);
    const withShape = shape(a.document);
    closeAllApps();

    const b = await openPerson(t, withoutSuggestion);
    assert.deepEqual(shape(b.document), withShape,
                     "the header is built differently when a suggestion is absent");
  });

  test("the actions keep their order", async (t) => {
    const { document } = await openPerson(t, withSuggestion);
    const buttons = [...header(document).children]
      .filter((el) => el.tagName === "BUTTON")
      .map((el) => el.textContent);
    assert.equal(buttons.length, 2);
    assert.match(buttons[0], /Assign Cluster/);
    assert.match(buttons[1], /Ignore Cluster/);
  });

  test("a long name cannot push the buttons out", async (t) => {
    const { document } = await openPerson(t, withSuggestion);
    const title = document.querySelector(".matching-group-title");
    assert.ok(title, "the title has no class to constrain it with");
  });
});

describe("weaker guesses, and what comes first", () => {
  // The floor was lowered to 0.70: a weak guess is still a shortlist of one, and
  // confirming or rejecting it costs a glance -- which beats reading a nameless grid.
  // But a guess at 0.72 and one at 0.95 must not read the same.
  function cluster(id, sim, strength, size = 2) {
    return Array.from({ length: size }, (_, i) => ({
      ...face(id + i, 0.95, id),
      cluster_name: `Cluster ${id}`,
      suggested_name: strength ? `Person ${id}` : null,
      suggested_similarity: sim,
      suggestion_strength: strength,
    }));
  }

  test("a confident guess reads as an answer", async (t) => {
    const { document } = await openPerson(t, cluster(100, 0.93, "likely"));
    const pill = document.querySelector(".cluster-suggestion");
    assert.match(pill.textContent, /Looks like Person 100 \(93%\)/);
    assert.ok(pill.classList.contains("is-likely"));
  });

  test("a weaker guess reads as a maybe", async (t) => {
    const { document } = await openPerson(t, cluster(200, 0.72, "possible"));
    const pill = document.querySelector(".cluster-suggestion");
    assert.match(pill.textContent, /Possibly Person 200 \(72%\)/);
    assert.ok(pill.classList.contains("is-possible"));
  });

  test("a weaker guess says to check first", async (t) => {
    const { document } = await openPerson(t, cluster(200, 0.72, "possible"));
    assert.match(
      document.querySelector(".cluster-suggestion-label").title,
      /weaker match, so check the faces first/
    );
  });

  test("a weaker guess can still be accepted in one click", async (t) => {
    const { document, window, server } = await openPerson(t, cluster(200, 0.72, "possible"));
    document.querySelector(".cluster-suggestion-assign").click();
    await advance(window, 40);
    assert.equal(server.lastBody("/api/faces/match-bulk").person_name, "Person 200");
  });

  test("clusters you can act on come first", async (t) => {
    // Sorting by size put the biggest puzzles at the top and scattered the easy
    // wins, so the page opened on the hardest thing on it.
    const faces = [
      ...cluster(300, 0, null, 6),          // big, nameless
      ...cluster(400, 0.72, "possible", 2), // small, weak guess
      ...cluster(500, 0.95, "likely", 2),   // small, strong guess
    ];
    const { document } = await openPerson(t, faces);
    const titles = [...document.querySelectorAll(".matching-group-title")]
      .map((el) => el.textContent);

    assert.match(titles[0], /Cluster 500/, "the confident one is not first");
    assert.match(titles[1], /Cluster 400/, "the weak guess is not second");
    assert.match(titles[2], /Cluster 300/, "the nameless one is not last");
  });

  test("among equals the bigger cluster still wins", async (t) => {
    // Same confidence, so size decides: more work resolved by the same click.
    const faces = [
      ...cluster(600, 0, null, 2),
      ...cluster(700, 0, null, 5),
    ];
    const { document } = await openPerson(t, faces);
    const titles = [...document.querySelectorAll(".matching-group-title")]
      .map((el) => el.textContent);
    assert.match(titles[0], /Cluster 700/);
  });
});

describe("the Unclustered bucket is not a cluster", () => {
  // Reported as: how did so many unrelated faces end up in one bucket? They did not
  // end up together -- they failed to end up anywhere. DBSCAN returns what it could
  // group and, separately, what it could not, and the leftovers were rendered as a
  // section that looked exactly like a cluster because every other one is.
  const leftovers = [
    { ...face(801, 0.0, -1), cluster_name: "Unclustered", suggested_name: "Mira Wexford", suggested_similarity: 0.836 },
    { ...face(802, 0.0, -1), cluster_name: "Unclustered", suggested_name: null, suggested_similarity: 0.3 },
    { ...face(803, 0.0, -1), cluster_name: "Unclustered", suggested_name: null, suggested_similarity: 0.2 },
  ];

  function header(document) {
    return document.querySelector(".matching-group-header");
  }

  function buttonsIn(document) {
    return [...header(document).children]
      .filter((el) => el.tagName === "BUTTON")
      .map((el) => el.textContent);
  }

  test("it does not offer Assign Cluster", async (t) => {
    // One click would have assigned every unrelated face to one person.
    const { document } = await openPerson(t, leftovers);
    assert.ok(!buttonsIn(document).some((t) => /Assign Cluster/.test(t)),
              "a cluster-wide assign was offered for faces with nothing in common");
  });

  test("it does not offer Ignore Cluster", async (t) => {
    // With the confirmation turned off this would have excluded them all silently.
    const { document } = await openPerson(t, leftovers);
    assert.ok(!buttonsIn(document).some((t) => /Ignore Cluster/.test(t)),
              "a cluster-wide ignore was offered for faces with nothing in common");
  });

  test("it does not borrow one face's guess for the whole bucket", async (t) => {
    // The first face resembles Mira Wexford. The other two resemble nobody, and
    // saying so of all three would be a straightforward lie.
    const { document } = await openPerson(t, leftovers);
    assert.equal(document.querySelector(".cluster-suggestion"), null,
                 "one face's suggestion was applied to the whole mixed bag");
  });

  test("it says what it actually is", async (t) => {
    const { document } = await openPerson(t, leftovers);
    const title = document.querySelector(".matching-group-title").textContent;
    assert.match(title, /Unclustered/);
    assert.match(title, /resembled nothing else/);
  });

  test("it says what to do instead", async (t) => {
    const { document } = await openPerson(t, leftovers);
    const note = document.querySelector(".not-a-cluster-note");
    assert.ok(note, "nothing tells you these are unrelated");
    assert.match(note.title, /Assign Selected/);
  });

  test("the faces are still shown and still selectable", async (t) => {
    // Removing the bulk actions must not make them unreachable: per-face assignment
    // through the header controls is the whole point of listing them.
    const { document } = await openPerson(t, leftovers);
    assert.equal(document.querySelectorAll(".face-match-item").length, 3);
  });

  test("a real cluster keeps both actions", async (t) => {
    const real = [face(901, 0.95, 4), face(902, 0.94, 4)];
    const { document } = await openPerson(t, real);
    const labels = buttonsIn(document);
    assert.ok(labels.some((t) => /Assign Cluster/.test(t)));
    assert.ok(labels.some((t) => /Ignore Cluster/.test(t)));
  });
});

describe("ranking a person's candidates against that person", () => {
  // Reported as: Dannika's list has a few Dannikas and a lot of other people. It
  // does, necessarily -- she is named in 8 photos, two of them crowd shots, and
  // every unnamed face in a photo naming her is a candidate. 105 of them.
  //
  // What was missing is the order. `similarity` meant similarity to a face's own
  // cluster centroid, a number about the crowd it arrived with rather than about
  // her, so the confidence tabs read Likely (0), Possible (0) over 105 faces.
  function candidate(id, personSimilarity) {
    return { ...face(id, 0.0, -1), person_similarity: personSimilarity, band: bandFor(personSimilarity) };
  }

  const crowd = [
    candidate(1001, 0.728),
    candidate(1002, 0.648),
    candidate(1003, 0.412),
    candidate(1004, 0.288),
  ];

  test("the tabs use resemblance to the person, not to the crowd", async (t) => {
    const { document } = await openPerson(t, crowd);
    // Possible from 0.70, as a name is offered (tagpup.core.clustering): 0.728 is,
    // 0.648 is not.
    assert.match(document.getElementById("tab-outliers").textContent, /Maybe them \(1\)/);
    // Named for what it holds: these are being ranked against a person, so the
    // leftovers are the ones that do not look like them.
    assert.match(document.getElementById("tab-low-conf").textContent, /Unlikely \(3\)/);
  });

  test("a strong resemblance lands in Likely", async (t) => {
    const { document } = await openPerson(t, [candidate(1010, 0.935), candidate(1011, 0.5)]);
    assert.match(document.getElementById("tab-matches").textContent, /Likely them \(1\)/);
  });

  test("every candidate shows how much it resembles them", async (t) => {
    const { document } = await openPerson(t, crowd);
    const badges = [...document.querySelectorAll(".face-resemblance")].map(b => b.textContent);
    assert.ok(badges.includes("73%"), `expected a 73% badge, got ${badges.join(", ")}`);
  });

  test("the order the server sent is preserved", async (t) => {
    // Ranked, not filtered: two candidates can both genuinely be this person in
    // different photos, so the page must show them all, best first.
    const { document } = await openPerson(t, [candidate(1020, 0.826), candidate(1021, 0.822)]);
    const badges = [...document.querySelectorAll(".face-resemblance")].map(b => b.textContent);
    assert.deepEqual(badges, ["83%", "82%"]);
  });

  test("no badge when there is nobody to rank against", async (t) => {
    // The ordinary case for somebody being identified for the first time.
    const { document } = await openPerson(t, [face(1030, 0.0, -1), face(1031, 0.0, -1)]);
    assert.equal(document.querySelector(".face-resemblance"), null);
  });

  test("no badge on a face with none of theirs to compare", async (t) => {
    // Each of their faces is on the face's own photo (or of other years): the server sends 0, nothing compared, and a
    // badge of 0% would read as a face shown to be someone else.
    const { document, window } = await openPerson(t, [candidate(1035, 0.31), candidate(1036, 0.0)]);
    document.getElementById("tab-low-conf").click();
    await advance(window, 30);
    assert.equal(cards(document).length, 2);
    const badges = [...document.querySelectorAll(".face-resemblance")].map(b => b.textContent);
    assert.deepEqual(badges, ["31%"]);
  });

  test("with nobody to rank against the old banding still applies", async (t) => {
    const { document } = await openPerson(t, [face(1040, 0.95, 2), face(1041, 0.94, 2)]);
    assert.match(document.getElementById("tab-matches").textContent, /Close groups \(2\)/);
  });

  test("the counts on the tabs match what the tabs contain", async (t) => {
    // The counts and the render used to band faces separately, which is how a tab
    // comes to promise a number it then does not show.
    const { document, window } = await openPerson(t, crowd);
    document.getElementById("tab-outliers").click();
    await advance(window, 30);
    assert.equal(document.querySelectorAll(".face-match-item").length, 1);
  });
});

describe("the third tab is named for what it holds", () => {
  // Asked: what does Unclustered mean for each person, and why does one hold 170
  // while another holds 4? Because the label had stopped describing the contents.
  // The tab held faces that formed no cluster -- a fact about grouping -- and then
  // candidate ranking turned it into "does not look much like them" while keeping
  // the old name. Two meanings, one word, depending on whether the person happens
  // to have reference faces.
  function ranked(id, sim) {
    return { ...face(id, 0.0, -1), person_similarity: sim, band: bandFor(sim) };
  }

  test("when ranking against somebody it is Unlikely", async (t) => {
    const { document } = await openPerson(t, [ranked(1101, 0.8), ranked(1102, 0.3)]);
    assert.match(document.getElementById("tab-low-conf").textContent, /Unlikely \(1\)/);
  });

  test("it explains that most of a crowd photo lands there", async (t) => {
    const { document } = await openPerson(t, [ranked(1103, 0.8), ranked(1104, 0.3)]);
    assert.match(document.getElementById("tab-low-conf").title, /Most of\s+a crowd photo/);
  });

  test("with nobody to rank against it is Unclustered", async (t) => {
    const { document } = await openPerson(t, [face(1105, 0.0, -1), face(1106, 0.0, -1)]);
    assert.match(document.getElementById("tab-low-conf").textContent, /Unclustered \(2\)/);
  });

  test("and then it says why there is nothing to rank against", async (t) => {
    const { document } = await openPerson(t, [face(1107, 0.0, -1)]);
    assert.match(document.getElementById("tab-low-conf").title, /Nobody is named/);
  });
});

describe("ordering the people list", () => {
  const people = [
    { name: "Unknown Faces", count: 765, unit: "face", photos: 700 },
    { name: "Zoe Abbott", count: 3 },
    { name: "Alba Castellan", count: 8 },
    { name: "bram nordquist", count: 40 },
  ];

  async function sidebar(t, order) {
    const server = new FakeServer()
      .on("/api/unmatched-faces/people", people)
      .on("/api/unmatched-faces/person-matches", { faces: [], total_count: 0, has_more: false })
      .on("/api/people-with-counts", [])
      .on("/api/people", []);
    const { window, document } = await loadApp("faces", {
      server, url: "http://localhost:8090/ridge-track/faces/?mode=unmatched-faces", t,
    });
    await advance(window, 60);

    if (order) {
      const select = document.getElementById("people-sort");
      select.value = order;
      select.dispatchEvent(new window.Event("change"));
      await advance(window, 30);
    }
    return { document, window };
  }

  function names(document) {
    return [...document.querySelectorAll("#photo-list .photo-title")].map((el) => el.textContent);
  }

  test("Suggestions start on who needs attention: the most faces waiting first, A-Z one choice away", async (t) => {
    const { document } = await sidebar(t);
    assert.equal(document.getElementById("people-sort").value, "count");
    assert.equal(document.querySelector("#people-sort option[value='count']").textContent, "Needs attention first");
    assert.deepEqual(names(document).slice(1), ["bram nordquist", "Alba Castellan", "Zoe Abbott"]);
    assert.ok([...document.getElementById("people-sort").options].some((o) => o.value === "name"));
  });

  test("Suggestions ordered by name, then People: People starts on its own order, by name, its count order named for it", async (t) => {
    const { document, window } = await sidebar(t, "name");
    document.getElementById("task-people").click();
    await advance(window, 30);
    const sort = document.getElementById("people-sort");
    assert.equal(sort.value, "name");
    assert.equal(sort.querySelector("option[value='count']").textContent, "Most faces first");
    sort.value = "count";
    sort.dispatchEvent(new window.Event("change"));
    document.getElementById("task-suggestions").click();
    await advance(window, 30);
    assert.equal(sort.value, "name", "People's order taken into Suggestions");
    assert.equal(sort.querySelector("option[value='count']").textContent, "Needs attention first");
    document.getElementById("task-folders").click();
    await advance(window, 30);
    assert.ok(sort.classList.contains("hidden"), "an order of people offered over a list of photos");
  });

  test("the most waiting first is one choice away", async (t) => {
    const { document } = await sidebar(t, "count");
    assert.deepEqual(names(document).slice(1), ["bram nordquist", "Alba Castellan", "Zoe Abbott"]);
  });

  test("it can be ordered by name instead", async (t) => {
    const { document } = await sidebar(t, "name");
    assert.deepEqual(names(document).slice(1), ["Alba Castellan", "bram nordquist", "Zoe Abbott"]);
  });

  test("the name order ignores case", async (t) => {
    // Otherwise a lower-case name sorts after every capitalised one.
    const { document } = await sidebar(t, "name");
    assert.equal(names(document)[2], "bram nordquist");
  });

  test("the buckets stay pinned to the top either way", async (t) => {
    // Unknown Faces is not a person, and sorting it into the alphabet would bury it
    // somewhere between two names.
    const { document } = await sidebar(t, "name");
    assert.equal(names(document)[0], "Unknown Faces");
  });

  test("the choice is remembered", async (t) => {
    const { window } = await sidebar(t, "name");
    assert.equal(JSON.parse(window.localStorage.getItem("tagtuner.peopleSorts"))["unmatched-faces"], "name");
  });
});

describe("working through Unknown Faces", () => {
  // Reported: what happened to the buttons to assign? Two correct changes met badly.
  // The selection controls were hidden for Unknown Faces, on the assumption that each
  // cluster's own Assign Cluster button was enough -- and then the Unclustered section
  // lost its cluster-wide buttons, correctly, because its faces have nothing in
  // common. Together they left the bucket with no way to act on anything.
  const NAME_BUCKET = "Unknown Faces";

  async function openBucket(t, faces, extra = {}) {
    const server = new FakeServer()
      .on("/api/unmatched-faces/people", [{ name: NAME_BUCKET, count: faces.length, unit: "face", photos: faces.length }])
      .on("/api/unmatched-faces/person-matches", {
        faces, total_count: faces.length, has_more: false, page: 1, limit: -1, ...extra,
      })
      .on("/api/faces/match-bulk", { success: true, matched: 1 })
      .on("/api/faces/exclude", { success: true, excluded: faces.length })
      .on("/api/people-with-counts", [])
      .on("/api/people", []);
    const { window, document } = await loadApp("faces", {
      server,
      url: `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent(NAME_BUCKET)}`,
      t,
    });
    await advance(window, 120);
    return { window, document, server };
  }

  const strangers = [face(1201, 0.0, -1), face(1202, 0.0, -1), face(1203, 0.0, -1)];

  test("the selection controls are available once a face is selected", async (t) => {
    const { document, window } = await openBucket(t, strangers);
    document.querySelector(".face-match-item").click();
    await advance(window, 20);
    const actions = document.querySelector(".matching-actions");
    assert.ok(!actions.classList.contains("hidden"),
              "there is no way to assign anything in this bucket");
  });

  test("Select All takes the faces on show", async (t) => {
    const { document, window } = await openBucket(t, strangers);
    document.getElementById("btn-matching-select-all").click();
    await advance(window, 30);
    assert.match(document.getElementById("btn-exclude-selected").textContent, /\(3\)/);
  });

  test("the ones you recognise can be assigned", async (t) => {
    const { document, window, server } = await openBucket(t, strangers);
    answerDialogs({ window, document: window.document }, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    document.querySelector(".face-match-item").click();
    const nameBox = document.getElementById("input-reassign-name");
    nameBox.value = "Jasper Keel";
    // The button enables on input, not on the value changing behind its back.
    nameBox.dispatchEvent(new window.Event("input"));
    await advance(window, 20);
    document.getElementById("btn-reassign-selected").click();
    await advance(window, 40);

    const body = server.lastBody("/api/faces/match-bulk");
    assert.equal(body.person_name, "Jasper Keel");
    assert.deepEqual(body.face_ids, [1201]);
  });

  test("and the rest excluded", async (t) => {
    const { document, window, server } = await openBucket(t, strangers);
    document.getElementById("btn-matching-select-all").click();
    await advance(window, 30);
    document.getElementById("btn-exclude-selected").click();
    await advance(window, 30);

    // The reason is picked from buttons now, not typed into a prompt.
    const choice = document.querySelector('.exclude-reason-choice[data-reason="stranger"]');
    assert.ok(choice, "the reason picker did not open");
    choice.click();
    await advance(window, 40);

    assert.deepEqual(server.lastBody("/api/faces/exclude").face_ids, [1201, 1202, 1203]);
    assert.equal(server.lastBody("/api/faces/exclude").reason, "stranger");
  });

  test("a capped list says it is only the first of more", async (t) => {
    // 500 shown out of 800 read as though 500 were the total, which makes the other
    // 300 look lost. They are not: the next appear as these are cleared.
    const { document } = await openBucket(t, strangers, {
      unclustered_total: 800, unclustered_shown: 3, has_more: true,
    });
    assert.match(document.getElementById("matching-person-count").textContent,
                 /first 3 of 800/);
  });

  test("a complete list says nothing about a cap", async (t) => {
    const { document } = await openBucket(t, strangers, {
      unclustered_total: 3, unclustered_shown: 3, has_more: false,
    });
    assert.ok(!/first \d+ of/.test(document.getElementById("matching-person-count").textContent));
  });
});

describe("a face's own suggestion", () => {
  // Asked twice: face 1408 sits in Unknown Faces while its own diagnostics panel says
  // Jia Yun Teoh, 0.830. Membership there is decided by keywords alone -- that photo
  // has no tags, so there is no name to file it under. But the resemblance was
  // computed and shown one panel away, and the grid ignored it.
  //
  // A cluster cannot carry a suggestion on behalf of faces that resemble nothing.
  // Each face can carry its own, and this bucket is full of exactly that.
  const mixed = [
    { ...face(1301, 0.0, -1), suggested_name: null, suggested_similarity: 0.2 },
    { ...face(1302, 0.0, -1), suggested_name: "Jia Yun Teoh", suggested_similarity: 0.83, suggestion_strength: "possible" },
    { ...face(1303, 0.0, -1), suggested_name: "Kelsey Nordin", suggested_similarity: 0.87, suggestion_strength: "likely" },
  ];

  test("a recognisable face says who it looks like", async (t) => {
    const { document } = await openPerson(t, mixed);
    const guesses = [...document.querySelectorAll(".face-guess")].map((b) => b.textContent);
    assert.ok(guesses.some((g) => /Jia Yun Teoh 83%/.test(g)), guesses.join(" | "));
  });

  test("faces the database recognises come first", async (t) => {
    // In a bucket of 500 strangers the handful it knows are the whole reason to
    // look, and arrival order buries them.
    const { document } = await openPerson(t, mixed);
    const cards = [...document.querySelectorAll(".face-match-item")];
    const first = cards[0].querySelector(".face-guess");
    assert.ok(first, "the first card carries no suggestion");
    assert.match(first.textContent, /Kelsey Nordin/, "the strongest guess is not first");
  });

  test("a face resembling nobody carries no badge", async (t) => {
    const { document } = await openPerson(t, mixed);
    assert.equal(document.querySelectorAll(".face-guess").length, 2);
  });

  test("a weaker guess is styled down", async (t) => {
    const { document } = await openPerson(t, mixed);
    const weak = [...document.querySelectorAll(".face-guess")]
      .find((b) => /Jia Yun Teoh/.test(b.textContent));
    assert.ok(weak.classList.contains("is-possible"));
  });

  test("clicking it selects the face and fills the name", async (t) => {
    // One click to stage it; Assign Selected still commits, because a suggestion is
    // a shortlist of one rather than an answer.
    const { document, window, server } = await openPerson(t, mixed);
    [...document.querySelectorAll(".face-guess")]
      .find((b) => /Kelsey Nordin/.test(b.textContent)).click();
    await advance(window, 30);

    assert.equal(document.getElementById("input-reassign-name").value, "Kelsey Nordin");
    assert.match(document.getElementById("btn-reassign-selected").textContent, /Assign/);
    assert.equal(server.lastBody("/api/faces/match-bulk"), undefined,
                 "it assigned without being told to");
  });

  test("clicking the badge does not toggle the card off", async (t) => {
    const { document, window } = await openPerson(t, mixed);
    const card = [...document.querySelectorAll(".face-match-item")]
      .find((c) => /Kelsey Nordin/.test(c.textContent));
    card.querySelector(".face-guess").click();
    await advance(window, 30);
    assert.ok(card.classList.contains("selected"), "the badge click bubbled and deselected it");
  });
});

describe("ordering a bucket of strangers", () => {
  // Sorting only the faces over the suggestion floor left the other 470 of 500 in
  // arrival order, which is no order at all. The server reports the best match even
  // when it withholds the name, so every face can be placed.
  const bucket = [
    { ...face(1401, 0.0, -1), suggested_name: null, suggested_similarity: 0.31 },
    { ...face(1402, 0.0, -1), suggested_name: null, suggested_similarity: 0.66 },
    { ...face(1403, 0.0, -1), suggested_name: "Kelsey Nordin", suggested_similarity: 0.87, suggestion_strength: "likely" },
    { ...face(1404, 0.0, -1), suggested_name: null, suggested_similarity: 0.48 },
  ];

  function order(document) {
    return [...document.querySelectorAll(".face-match-item")]
      .map((el) => Number(el.getAttribute("data-face-id")));
  }

  test("every face is placed by its best match, named or not", async (t) => {
    const { document } = await openPerson(t, bucket);
    assert.deepEqual(order(document), [1403, 1402, 1404, 1401]);
  });

  test("the near-misses come before the strangers", async (t) => {
    const { document } = await openPerson(t, bucket);
    const placed = order(document);
    assert.ok(placed.indexOf(1402) < placed.indexOf(1401),
              "a 0.66 near-miss sorted below a 0.31 stranger");
  });

  test("faces with no score at all fall to the end", async (t) => {
    const withNone = [
      face(1410, 0.0, -1),
      { ...face(1411, 0.0, -1), suggested_similarity: 0.4 },
    ];
    const { document } = await openPerson(t, withNone);
    assert.deepEqual(order(document), [1411, 1410]);
  });
});
