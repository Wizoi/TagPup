/**
 * Identify Faces counts faces, and a mixed selection is assigned by its badges.
 *
 * Two things reported from the running app.
 *
 * The sidebar used three units in one list: photos for people and the Ungrouped
 * bucket, faces for Excluded, photos for Unknown Faces. So "710 photos" sat beside
 * "4,739 faces" in the panel, and "1,554 photos" beside "1,554 ungrouped faces" --
 * true numbers reading as contradictions. A face is the unit of work here: one photo
 * of a start line holds thirty, and clearing it is thirty decisions.
 *
 * And selecting several faces that each resemble a different person left one box
 * asking for one name. The badges already say who each face is, so the button uses
 * them rather than asking for something that cannot be answered.
 */
import { test, describe, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { advance, loadApp, FakeServer, flush, click, PUBLISHED_RULES, PEOPLE_ROUTE, testClock, answerDialogs, LEAVE_OPEN } from "./harness.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const NAME = "Unknown Faces";

function face(id, suggestion, similarity) {
  return {
    id,
    photo_path: `D:\\xc\\photo${id}.jpg`,
    filename: `photo${id}.jpg`,
    box: [10, 10, 40, 40],
    prob: 0.99,
    mtime: 0,
    year: 2026,
    similarity: 0.0,
    cluster_id: -1,
    cluster_name: "Unclustered",
    suggested_name: suggestion,
    suggested_similarity: similarity,
    suggestion_strength: similarity >= 0.85 ? "likely" : "possible",
  };
}

function build(people, faces) {
  return new FakeServer()
    .on("/api/unmatched-faces/people", people)
    .on("/api/unmatched-faces/person-matches", {
      faces,
      total_count: faces.length,
      unclustered_total: faces.length,
      unclustered_shown: faces.length,
      has_more: false,
      page: 1,
      limit: -1,
    })
    .on("/api/people-with-counts", [])
    .on(PEOPLE_ROUTE, [{ id: 21, name: "Rory Olwen", tag: "People/Rory Olwen" }, { id: 22, name: "Kira Bao", tag: "People/Kira Bao" }])
    .on("/api/faces/match-bulk", { success: true, matched: 1 });
}

async function open(t, people, faces, extra = (s) => s, person = NAME) {
  const server = build(people, faces);
  extra(server);
  const { window, document } = await loadApp("faces", {
    t,
    server,
    url: `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent(person)}`,
  });
  await advance(window, 140);
  return { window, document, server };
}

const badges = (document) =>
  [...document.querySelectorAll("#photo-list .photo-badge")].map((b) => b.textContent);

describe("the sidebar counts what you act on", () => {
  test("a bucket of faces says faces", async (t) => {
    const { document } = await open(t,
      [{ name: NAME, count: 4739, unit: "face", photos: 710 }], []);
    assert.ok(badges(document).some((b) => /4,739 faces/.test(b)),
      `sidebar said: ${JSON.stringify(badges(document))}`);
  });

  test("it does not say photos for a face count", async (t) => {
    // The reported contradiction: 710 photos in the sidebar, 4,739 faces in the panel.
    const { document } = await open(t,
      [{ name: NAME, count: 4739, unit: "face", photos: 710 }], []);
    assert.ok(!badges(document).some((b) => /photos/.test(b)));
  });

  test("the photo count is still there on hover", async (t) => {
    const { document } = await open(t,
      [{ name: NAME, count: 4739, unit: "face", photos: 710 }], []);
    const badge = document.querySelector("#photo-list .photo-badge");
    assert.match(badge.title, /4,739 faces across 710 photos/);
  });

  test("Excluded is counted the same way", async (t) => {
    const { document } = await open(t, [
      { name: NAME, count: 10, unit: "face", photos: 3 },
      { name: "Excluded", count: 1554, unit: "face" },
    ], []);
    assert.ok(badges(document).some((b) => /1,554 faces/.test(b)));
  });

  test("a count of one is not pluralised", async (t) => {
    const { document } = await open(t, [{ name: NAME, count: 1, unit: "face", photos: 1 }], []);
    assert.ok(badges(document).some((b) => b.trim() === "1 face"));
  });
});

describe("assigning a mixed selection", () => {
  const mixed = [face(1, "Rory Olwen", 0.96), face(2, "Kira Bao", 0.93)];

  async function selectBoth(t) {
    const ctx = await open(t, [{ name: NAME, count: 2, unit: "face", photos: 2 }], mixed);
    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    assert.equal(cards.length, 2, "the fixture did not render two faces");
    // Ctrl-click, because a plain click now selects only what it lands on -- the
    // way a file list behaves.
    cards.forEach((card) => click(ctx.window, card, { ctrlKey: true }));
    await advance(ctx.window, 40);
    return ctx;
  }

  test("the button offers to use each face's own match", async (t) => {
    const { document } = await selectBoth(t);
    const button = document.getElementById("btn-reassign-selected");
    assert.match(button.textContent, /Assign 2 to their matches/);
    assert.equal(button.disabled, false, "the button stayed disabled with a selection");
  });

  test("the box says a single name cannot describe the selection", async (t) => {
    const { document } = await selectBoth(t);
    const input = document.getElementById("input-reassign-name");
    assert.match(input.placeholder, /Multiple \(2 people\)/);
  });

  test("each face goes to the person its badge names", async (t) => {
    const ctx = await selectBoth(t);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    ctx.document.getElementById("btn-reassign-selected").click();
    await advance(ctx.window, 80);

    const sent = ctx.server.calls
      .filter((c) => c.url.includes("/api/faces/match-bulk") && c.body)
      .map((c) => [c.body.person_id, c.body.face_ids]);
    const people = sent.map(([id]) => id).sort();
    assert.deepEqual(people, [21, 22], `assigned: ${JSON.stringify(sent)}`);
  });

  test("a refused first person leaves its sentence open: the next person is not written until its OK (#4170, #4171)", async (t) => {
    const ctx = await selectBoth(t);
    ctx.server.first("/api/faces/match-bulk", { success: false, error: "Cannot match: refused." }, { status: 400 });   // every write is refused
    const dialogs = answerDialogs(ctx, (q) => (q.kind === "say" ? LEAVE_OPEN : q.person ? LEAVE_OPEN : true));
    const written = () => ctx.server.calls.filter((c) => c.url.includes("/api/faces/match-bulk")).length;
    ctx.document.getElementById("btn-reassign-selected").click();
    await advance(ctx.window, 120);
    assert.equal(written(), 1, "the first person was tried");
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 1, "the sentence is open");
    assert.ok(ctx.document.getElementById("assign-undo-bar").classList.contains("hidden"));
    assert.equal(written(), 1, "the next person was written behind the open sentence");
    click(ctx.window, ctx.document.querySelector(".page-question .btn-primary"));
    await advance(ctx.window, 120);
    assert.equal(written(), 2, "the next person is written after the OK");
    assert.equal(dialogs.asked.filter((q) => q.kind === "say").length, 2, "each refusal is said");
  });

  test("declining sends nothing", async (t) => {
    const ctx = await selectBoth(t);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : false));
    ctx.document.getElementById("btn-reassign-selected").click();
    await advance(ctx.window, 60);
    assert.equal(
      ctx.server.calls.filter((c) => c.url.includes("/api/faces/match-bulk")).length, 0);
  });

  test("a typed name still wins over the badges", async (t) => {
    // The box is not taken away: sometimes the machine is wrong about all of them.
    const ctx = await selectBoth(t);
    const input = ctx.document.getElementById("input-reassign-name");
    input.value = "Rory Olwen";
    input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    await advance(ctx.window, 40);

    const button = ctx.document.getElementById("btn-reassign-selected");
    // The button names who the click will send them to: the typed name.
    assert.equal(button.textContent, "Assign 2 to Rory Olwen");
    assert.match(input.placeholder, /Assign to name/);
  });

  test("a selection that agrees is not treated as mixed", async (t) => {
    const agreeing = [face(1, "Rory Olwen", 0.96), face(2, "Rory Olwen", 0.9)];
    const ctx = await open(t, [{ name: NAME, count: 2, unit: "face", photos: 2 }], agreeing);
    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    cards.forEach((card) => click(ctx.window, card, { ctrlKey: true }));
    await advance(ctx.window, 40);

    const button = ctx.document.getElementById("btn-reassign-selected");
    assert.ok(!/to their matches/.test(button.textContent),
      "one person's faces do not need the by-badge path");
    assert.match(button.textContent, /Assign 2 to Rory Olwen/,
      "an agreeing selection should offer the name it agrees on");
  });
});

describe("picking faces the way a file list does", () => {
  // Every click used to toggle. Fine for two faces, unusable for two hundred: picking
  // a run meant two hundred clicks, and one stray click in the middle silently took a
  // face back out of a selection that was about to be assigned.
  const many = [
    face(1, "Rory Olwen", 0.96),
    face(2, "Kira Bao", 0.93),
    face(3, "Rory Olwen", 0.9),
    face(4, "Kira Bao", 0.88),
    face(5, "Rory Olwen", 0.86),
  ];

  async function grid(t) {
    const ctx = await open(t, [{ name: NAME, count: many.length, unit: "face", photos: many.length }], many);
    ctx.cards = () =>
      [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    ctx.chosen = () =>
      ctx.cards().filter((c) => c.classList.contains("selected"))
        .map((c) => Number(c.dataset.faceId));
    return ctx;
  }

  const settle = (ctx) => advance(ctx.window, 30);

  test("a plain click selects only what it lands on", async (t) => {
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[0]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[2]);
    await settle(ctx);
    assert.deepEqual(ctx.chosen(), [3]);
  });

  test("clicking the only selected face clears it", async (t) => {
    // A way back to nothing without reaching for the keyboard.
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[1]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[1]);
    await settle(ctx);
    assert.deepEqual(ctx.chosen(), []);
  });

  test("ctrl-click adds one at a time", async (t) => {
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[0]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[3], { ctrlKey: true });
    await settle(ctx);
    assert.deepEqual(ctx.chosen().sort(), [1, 4]);
  });

  test("ctrl-click takes one back out", async (t) => {
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[0]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[1], { ctrlKey: true });
    await settle(ctx);
    click(ctx.window, ctx.cards()[0], { ctrlKey: true });
    await settle(ctx);
    assert.deepEqual(ctx.chosen(), [2]);
  });

  test("cmd-click does the same, for a Mac", async (t) => {
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[0]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[2], { metaKey: true });
    await settle(ctx);
    assert.deepEqual(ctx.chosen().sort(), [1, 3]);
  });

  test("shift-click takes everything between", async (t) => {
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[1]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[3], { shiftKey: true });
    await settle(ctx);
    assert.deepEqual(ctx.chosen(), [2, 3, 4]);
  });

  test("a range works backwards too", async (t) => {
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[3]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[1], { shiftKey: true });
    await settle(ctx);
    assert.deepEqual(ctx.chosen(), [2, 3, 4]);
  });

  test("a second shift-click re-measures from the same anchor", async (t) => {
    // Rather than growing forever, so overshooting a range is one click to fix.
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[0]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[4], { shiftKey: true });
    await settle(ctx);
    click(ctx.window, ctx.cards()[1], { shiftKey: true });
    await settle(ctx);
    assert.deepEqual(ctx.chosen(), [1, 2]);
  });

  test("ctrl-shift-click adds a range to what is already chosen", async (t) => {
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[0]);
    await settle(ctx);
    click(ctx.window, ctx.cards()[3], { ctrlKey: true });
    await settle(ctx);
    click(ctx.window, ctx.cards()[4], { ctrlKey: true, shiftKey: true });
    await settle(ctx);
    assert.deepEqual(ctx.chosen().sort(), [1, 4, 5]);
  });

  test("shift with nothing chosen yet just selects that face", async (t) => {
    const ctx = await grid(t);
    click(ctx.window, ctx.cards()[2], { shiftKey: true });
    await settle(ctx);
    assert.deepEqual(ctx.chosen(), [3]);
  });

  test("the hint says which modifiers do what", async (t) => {
    const ctx = await grid(t);
    assert.match(ctx.document.body.textContent, /Ctrl-click to add/);
    assert.match(ctx.document.body.textContent, /Shift-click for a range/);
  });
});

describe("a selection the machine only half recognises", () => {
  // The Unclustered bucket is mostly faces that resemble nothing. Requiring every
  // selected face to carry a badge meant the by-badge button never appeared in the
  // one place it was for: a single unmatched face in the selection disabled it.
  const partly = [
    face(1, "Rory Olwen", 0.96),
    face(2, "Kira Bao", 0.93),
    face(3, null, 0),
  ];

  async function selectAll(t) {
    const ctx = await open(t, [{ name: NAME, count: 3, unit: "face", photos: 3 }], partly);
    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    cards.forEach((card) => click(ctx.window, card, { ctrlKey: true }));
    await advance(ctx.window, 40);
    return ctx;
  }

  test("a face with no match does not disable the button", async (t) => {
    const ctx = await selectAll(t);
    const button = ctx.document.getElementById("btn-reassign-selected");
    assert.equal(button.disabled, false, "one unmatched face disabled the whole gesture");
  });

  test("the button counts only the ones it can place", async (t) => {
    const ctx = await selectAll(t);
    assert.match(
      ctx.document.getElementById("btn-reassign-selected").textContent,
      /Assign 2 to their matches/);
  });

  test("the ones it cannot place are named in the confirmation", async (t) => {
    const ctx = await selectAll(t);
    let asked = "";
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : ((message) => { asked = message; return false; })(q.message)));
    ctx.document.getElementById("btn-reassign-selected").click();
    await advance(ctx.window, 40);
    assert.match(asked, /1 selected face\(s\) resemble nobody yet and are left alone/);
  });

  test("only the recognised ones are sent", async (t) => {
    const ctx = await selectAll(t);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    ctx.document.getElementById("btn-reassign-selected").click();
    await advance(ctx.window, 120);

    const sent = ctx.server.calls
      .filter((c) => c.url.includes("/api/faces/match-bulk") && c.body);
    const ids = sent.flatMap((c) => c.body.face_ids).sort();
    assert.deepEqual(ids, [1, 2], `sent: ${JSON.stringify(sent.map((c) => c.body))}`);
  });

  test("the assignments go one at a time", async (t) => {
    // Each success rebuilds the grid and clears the selection, so sending them
    // together had them racing the state the others were working from.
    const ctx = await selectAll(t);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    ctx.document.getElementById("btn-reassign-selected").click();
    await advance(ctx.window, 120);

    const sent = ctx.server.calls.filter((c) => c.url.includes("/api/faces/match-bulk"));
    assert.equal(sent.length, 2, "expected one call per person");
  });
});

describe("a name put there by a badge", () => {
  // Clicking a badge puts that person in the box. Select other faces afterwards and
  // the name stayed behind, so Assign Selected would send all of them to whoever the
  // first badge named -- silently, because the box looks the same whether a name was
  // typed or filled in.
  const several = [
    face(1, "Rory Olwen", 0.96),
    face(2, "Kira Bao", 0.93),
    face(3, "Rory Olwen", 0.9),
  ];

  async function clickFirstBadge(t) {
    const ctx = await open(t, [{ name: NAME, count: 3, unit: "face", photos: 3 }], several);
    const badge = ctx.document.querySelector("#matching-faces-grid .face-guess");
    assert.ok(badge, "no badge rendered");
    click(ctx.window, badge);
    await advance(ctx.window, 40);
    ctx.cards = () =>
      [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    ctx.input = () => ctx.document.getElementById("input-reassign-name");
    return ctx;
  }

  test("clicking it fills the box", async (t) => {
    const ctx = await clickFirstBadge(t);
    assert.equal(ctx.input().value, "Rory Olwen");
  });

  test("selecting a different face replaces it with that face's own name", async (t) => {
    // The point is that the first badge's name does not follow the new selection.
    // Since a single agreeing selection now fills the box, what lands there is the
    // new face's own match rather than nothing.
    const ctx = await clickFirstBadge(t);
    click(ctx.window, ctx.cards()[1]);
    await advance(ctx.window, 40);
    assert.equal(ctx.input().value, "Kira Bao",
      "the previous badge's name followed the new selection");
  });

  test("adding faces to the selection clears it", async (t) => {
    // The reported case: a badge, then a multi-select, and the stale name still there.
    const ctx = await clickFirstBadge(t);
    click(ctx.window, ctx.cards()[1], { ctrlKey: true });
    await advance(ctx.window, 40);
    assert.equal(ctx.input().value, "");
  });

  test("with it cleared, the selection is assigned by its own badges", async (t) => {
    const ctx = await clickFirstBadge(t);
    click(ctx.window, ctx.cards()[1], { ctrlKey: true });
    await advance(ctx.window, 40);
    assert.match(
      ctx.document.getElementById("btn-reassign-selected").textContent,
      /to their matches/);
  });

  test("a name typed by hand is not taken away", async (t) => {
    const ctx = await clickFirstBadge(t);
    const input = ctx.input();
    input.value = "Someone Else";
    input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    await advance(ctx.window, 30);

    click(ctx.window, ctx.cards()[1], { ctrlKey: true });
    await advance(ctx.window, 40);
    assert.equal(input.value, "Someone Else", "the user's own typing was discarded");
  });
});

describe("a selection that agrees who it is", () => {
  // The easiest case in the bucket, and it was the broken one: four faces all badged
  // with one name left the box empty and the button dead, so it needed typing --
  // while a selection of four different people worked by itself.
  const sameSet = [
    face(1, "Rory Olwen", 0.83),
    face(2, "Rory Olwen", 0.81),
    face(3, "Rory Olwen", 0.8),
    face(4, "Kira Bao", 0.79),
  ];

  async function pick(t, indexes) {
    const ctx = await open(t, [{ name: NAME, count: 4, unit: "face", photos: 4 }], sameSet);
    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    indexes.forEach((i) => click(ctx.window, cards[i], { ctrlKey: true }));
    await advance(ctx.window, 40);
    ctx.input = () => ctx.document.getElementById("input-reassign-name");
    ctx.button = () => ctx.document.getElementById("btn-reassign-selected");
    return ctx;
  }

  test("the agreed name goes in the box", async (t) => {
    const ctx = await pick(t, [0, 1, 2]);
    assert.equal(ctx.input().value, "Rory Olwen");
  });

  test("the button says who it will assign them to", async (t) => {
    const ctx = await pick(t, [0, 1, 2]);
    assert.match(ctx.button().textContent, /Assign 3 to Rory Olwen/);
    assert.equal(ctx.button().disabled, false, "the easy case was left unassignable");
  });

  test("one face is enough for it", async (t) => {
    const ctx = await pick(t, [0]);
    assert.equal(ctx.input().value, "Rory Olwen");
    assert.match(ctx.button().textContent, /Assign 1 to Rory Olwen/);
  });

  test("assigning sends them all to that person", async (t) => {
    const ctx = await pick(t, [0, 1, 2]);
    answerDialogs(ctx, (q) => (q.person ? LEAVE_OPEN : q.kind === "name" ? null : true));
    ctx.button().click();
    await advance(ctx.window, 80);

    const sent = ctx.server.calls
      .filter((c) => c.url.includes("/api/faces/match-bulk") && c.body);
    assert.equal(sent.length, 1, "an agreeing selection needs one call, not one each");
    assert.equal(sent[0].body.person_id, 21, "Rory Olwen, by id");
    assert.deepEqual(sent[0].body.face_ids.sort(), [1, 2, 3]);
  });

  test("adding a face that disagrees switches to the by-badge path", async (t) => {
    const ctx = await pick(t, [0, 1, 3]);
    assert.equal(ctx.input().value, "", "the old agreed name stayed behind");
    assert.match(ctx.button().textContent, /to their matches/);
  });

  test("the filled name still clears when the selection changes", async (t) => {
    const ctx = await pick(t, [0]);
    assert.equal(ctx.input().value, "Rory Olwen");
    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    click(ctx.window, cards[3]);
    await advance(ctx.window, 40);
    assert.equal(ctx.input().value, "Kira Bao", "it kept the previous face's name");
  });

  test("a name typed by hand is not overwritten by the badges", async (t) => {
    const ctx = await pick(t, [0]);
    const input = ctx.input();
    input.value = "Someone Else";
    input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    await advance(ctx.window, 30);

    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    click(ctx.window, cards[1], { ctrlKey: true });
    await advance(ctx.window, 40);
    assert.equal(input.value, "Someone Else");
  });
});

describe("saying why a face is excluded", () => {
  // It was a free-text prompt, which produced "fuzzy" and "wrong person" beside "bad
  // crop" -- three ways of recording two things -- and cost a typed answer on the
  // fastest action in the app. And the reason, once recorded, was never shown: the
  // one place it could be useful, reviewing what you ruled out, did not have it.
  const strangers = [face(1, null, 0), face(2, null, 0)];

  async function startExcluding(t) {
    const ctx = await open(t,
      [{ name: NAME, count: 2, unit: "face", photos: 2 }],
      strangers);
    ctx.server.on("/api/faces/exclude", { success: true, excluded: 2 });
    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    cards.forEach((c) => click(ctx.window, c, { ctrlKey: true }));
    await advance(ctx.window, 40);
    ctx.document.getElementById("btn-exclude-selected").click();
    await advance(ctx.window, 30);
    return ctx;
  }

  const choices = (ctx) =>
    [...ctx.document.querySelectorAll(".exclude-reason-choice")].map((b) => b.dataset.reason);

  test("the four reasons are offered as buttons", async (t) => {
    const ctx = await startExcluding(t);
    assert.deepEqual(choices(ctx), ["not a person", "stranger", "bad crop", "duplicate"]);
  });

  test("the reasons are the ones the server publishes, less the one an ignored cluster is given (#295)", async (t) => {
    // The page keeps no list: a reason the server adds is offered without a change to the page.
    const kinds = JSON.parse(JSON.stringify(PUBLISHED_RULES.kinds));
    const rule = kinds["exclusion reason"].rules[0];
    rule.choices = ["not a person", "blurry", "ignored cluster"];
    const ctx = await open(t, [{ name: NAME, count: 2, unit: "face", photos: 2 }], strangers,
      (s) => s.first("api/rules", { ...PUBLISHED_RULES, kinds }));
    ctx.server.on("/api/faces/exclude", { success: true, excluded: 2 });
    const cards = [...ctx.document.querySelectorAll("#matching-faces-grid .face-match-item")];
    cards.forEach((c) => click(ctx.window, c, { ctrlKey: true }));
    await advance(ctx.window, 40);
    ctx.document.getElementById("btn-exclude-selected").click();
    await advance(ctx.window, 30);
    assert.deepEqual(choices(ctx), ["not a person", "blurry"]);
  });

  test("nothing is sent until one is picked", async (t) => {
    const ctx = await startExcluding(t);
    assert.equal(
      ctx.server.calls.filter((c) => c.url.includes("/api/faces/exclude")).length, 0);
  });

  test("picking one sends it", async (t) => {
    const ctx = await startExcluding(t);
    ctx.document.querySelector('.exclude-reason-choice[data-reason="bad crop"]').click();
    await advance(ctx.window, 40);
    const body = ctx.server.lastBody("/api/faces/exclude");
    assert.equal(body.reason, "bad crop");
    assert.deepEqual(body.face_ids.sort(), [1, 2]);
  });

  test("cancelling excludes nothing", async (t) => {
    const ctx = await startExcluding(t);
    ctx.document.getElementById("btn-exclude-reason-cancel").click();
    await advance(ctx.window, 40);
    assert.equal(
      ctx.server.calls.filter((c) => c.url.includes("/api/faces/exclude")).length, 0);
  });

  test("the dialog closes once answered", async (t) => {
    const ctx = await startExcluding(t);
    ctx.document.querySelector('.exclude-reason-choice[data-reason="stranger"]').click();
    await advance(ctx.window, 40);
    assert.ok(
      ctx.document.getElementById("exclude-reason-modal").classList.contains("hidden"));
  });

  test("it says how many faces it is about", async (t) => {
    const ctx = await startExcluding(t);
    assert.match(
      ctx.document.getElementById("exclude-reason-title").textContent,
      /Why exclude these 2 faces/);
  });
});

describe("reviewing what was excluded", () => {
  test("each face says why it was ruled out", async (t) => {
    // Recorded since exclusions existed, and never once shown.
    const excluded = [
      { ...face(1, null, 0), reason: "stranger" },
      { ...face(2, null, 0), reason: "bad crop" },
    ];
    // The Excluded bucket has its own endpoint rather than the person-matches one.
    const ctx = await open(t, [{ name: "Excluded", count: 2, unit: "face" }], excluded,
      (s) => s.on("/api/faces/excluded", { faces: excluded, total_count: 2 }),
      "Excluded");
    const shown = [...ctx.document.querySelectorAll(".face-exclusion-reason")]
      .map((el) => el.textContent);
    assert.deepEqual(shown.sort(), ["bad crop", "stranger"]);
  });

  test("a face with no reason carries no label", async (t) => {
    const ctx = await open(t, [{ name: NAME, count: 1, unit: "face", photos: 1 }], [face(1, null, 0)]);
    assert.equal(ctx.document.querySelector(".face-exclusion-reason"), null);
  });
});
