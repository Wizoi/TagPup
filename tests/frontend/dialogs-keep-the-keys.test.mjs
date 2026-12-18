/**
 * While a dialog is open, the page's shortcuts do not act on the page behind it.
 *
 * TagPup steps its photos on the arrows and acts on Ctrl+D (carry tags forward), Ctrl+Z
 * (undo) and Ctrl+S (save); the Faces page moves its sidebar on ArrowUp and ArrowDown. They
 * listen on the document, so a key pressed in a dialog, or on its background, went on
 * to the page: only the tag editor kept them, with a guard of its own. Each handler
 * now asks web/common/dialog.js's dialogOpen() first, whichever dialog it is.
 *
 * TagPup's Smart Rename and Shift Date Taken ask with the browser's confirm(), which
 * holds every key until it is answered; there is no page of theirs to reach.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, click, openFolder, closeAllApps, pageExports, SAVE, saved, saveCalls, answerDialogs } from "./harness.mjs";
import { fromThePill } from "./harness.mjs";

afterEach(() => closeAllApps());

const TREE = [
  { id: 1, tag: "People", name: "People", parent_id: null, has_face: 1, hidden_from_autocomplete: 0 },
  { id: 2, tag: "Activity", name: "Activity", parent_id: null, has_face: 0, hidden_from_autocomplete: 0 },
  { id: 3, tag: "Places", name: "Places", parent_id: null, has_face: 0, hidden_from_autocomplete: 0 },
];

function press(window, target, key, mods = {}) {
  const event = new window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...mods });
  target.dispatchEvent(event);
  return event;
}

/** TagPup on the second of two photos, the first carrying a tag Ctrl+D would carry over. */
async function tagpupOnSecondPhoto(t, server = new FakeServer(), second = {}) {
  server
    .on("/api/taxonomy/tree", TREE)
    .on("/api/taxonomy/delete-check", { success: true, used: true, count: 1 })
    .on("/api/tags", ["Activity"])
    .on("/api/people", [])
    .on("/api/databases", { databases: ["photo_index"] })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", [photoRecord({ filename: "a.jpg", tags: ["Activity"] }), photoRecord({ filename: "b.jpg", ...second })])
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on(SAVE, saved());
  const ctx = await loadApp("tagpup", { t, server });
  await openFolder(ctx, "D:/Library/2020", { settle: 6 });
  click(ctx.window, ctx.document.querySelectorAll(".photo-item-file")[1]);
  await flush(ctx.window, 6);
  ctx.shown = () => ctx.document.querySelector(".photo-item-file.active")?.getAttribute("data-path");
  ctx.status = () => ctx.document.getElementById("status-text").textContent;
  ctx.saves = () => saveCalls(server).length;
  return ctx;
}

/** A title typed and not saved: what Ctrl+S would write. */
function typeATitle(ctx, text) {
  const title = ctx.document.getElementById("input-photo-title");
  title.value = text;
  title.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
}

/** The focus on the dialog's background -- where a click on it leaves it, the body -- or on `target`. */
function focusOn(document, target) {
  if (target === document.body) document.activeElement.blur();
  else target.focus();
}

/**
 * Every shortcut TagPup has, with the focus on the dialog's background and on a button
 * in it: none may act. The arrows, Ctrl+D and Ctrl+Z first, with nothing unsaved (an
 * edit would have the arrows ask about it rather than step); then Ctrl+S, with a title
 * typed that it would save.
 */
async function assertThePageKeepsStill(ctx, inDialog, label) {
  const { window, document } = ctx;
  const shown = ctx.shown();
  const saves = ctx.saves();
  document.getElementById("status-text").textContent = "untouched";
  for (const target of [document.body, inDialog]) {
    focusOn(document, target);
    for (const key of ["ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight"]) press(window, target, key);
    for (const key of ["d", "z"]) {
      press(window, target, key, { ctrlKey: true });
      press(window, target, key, { metaKey: true });
    }
    await flush(window, 6);
    assert.equal(ctx.shown(), shown, `${label}: an arrow stepped the photo behind it`);
    assert.equal(ctx.status(), "untouched", `${label}: Ctrl+D or Ctrl+Z acted behind it`);
    assert.equal(ctx.saves(), saves, `${label}: Ctrl+D wrote the photo behind it`);
  }
  const title = document.getElementById("input-photo-title").value;
  typeATitle(ctx, "Harbour Day");
  for (const target of [document.body, inDialog]) {
    focusOn(document, target);
    press(window, target, "s", { ctrlKey: true });
    press(window, target, "s", { metaKey: true });
    await flush(window, 6);
    assert.equal(ctx.saves(), saves, `${label}: Ctrl+S saved the photo behind it`);
  }
  typeATitle(ctx, title);
}

describe("TagPup: the page behind a dialog hears none of its shortcuts", () => {
  test("the placement question", async (t) => {
    const ctx = await tagpupOnSecondPhoto(t);
    const input = ctx.document.getElementById("input-add-tag");
    input.value = "Relays";
    press(ctx.window, input, "Enter");
    await flush(ctx.window, 6);
    const modal = ctx.document.querySelector(".modal-overlay.active");
    assert.ok(modal, "the placement question did not open");
    await assertThePageKeepsStill(ctx, modal.querySelector(".btn-cancel"), "placement question");

    click(ctx.window, modal.querySelector(".btn-cancel"));
    await flush(ctx.window, 6);
    // The tag it asked about is still typed: taken out, and the focus out of its field,
    // whose arrows are its own.
    ctx.document.getElementById("input-add-tag").value = "";
    ctx.document.activeElement.blur();
    press(ctx.window, ctx.document.body, "ArrowUp");
    await flush(ctx.window, 6);
    assert.match(ctx.shown(), /a\.jpg$/, "the arrows stayed kept after the question closed");
  });

  test("a question asked as Enter is typed in a field takes no button until Enter is up (it would be pressed by that keypress)", async (t) => {
    const ctx = await tagpupOnSecondPhoto(t);
    const { window, document } = ctx;
    click(window, document.getElementById("btn-edit-tags"));
    const input = document.getElementById("input-add-tag");
    input.value = "Relays";
    press(window, input, "Enter");
    await flush(window, 6);
    const modal = document.querySelector(".modal-overlay.active");
    assert.ok(modal, "the placement question did not open");
    assert.notEqual(document.activeElement, modal.querySelector(".btn-confirm"),
      "Confirm took the focus before the key that opened the question was up: its keypress presses it, the first folder chosen unseen");
    window.dispatchEvent(new window.KeyboardEvent("keyup", { key: "Enter" }));
    assert.equal(document.activeElement, modal.querySelector(".btn-confirm"), "Confirm has the focus once Enter is up");
  });

  test("with no dialog open, the shortcuts act as before", async (t) => {
    const ctx = await tagpupOnSecondPhoto(t);
    press(ctx.window, ctx.document.body, "d", { ctrlKey: true });
    await flush(ctx.window, 8);
    assert.equal(ctx.saves(), 1, "Ctrl+D did not carry the tags over");
    press(ctx.window, ctx.document.body, "ArrowUp");
    await flush(ctx.window, 6);
    assert.match(ctx.shown(), /a\.jpg$/);
  });
});

/**
 * Every dialog keeps the keyboard one way (web/common/dialog.js, owner 2026-11-15): Escape
 * cancels it, Tab and Shift+Tab go round its controls, and the focus goes back to what
 * opened it -- so after a question, answered or cancelled, the arrows step photos at once.
 */
const OPEN = ".modal-overlay.active, .tag-editor.active, .modal:not(.hidden)";
const openDialogs = (document) => [...document.querySelectorAll(OPEN)];
const PEOPLE = [{ id: 7, name: "Sam", tag: "People/Friends/Sam" }, { id: 8, name: "Sam", tag: "Pets/Sam" }];

// A button of the photo's details: where the owner is when a question opens over the page.
const panelButton = (ctx) => ctx.document.getElementById("btn-copy-path");

// Each opened the way the page opens it, from the control the owner would be on.
const TAGPUP_DIALOGS = {
  "the placement question": {
    opener: (ctx) => {
      // The tag field, shown the way the owner shows it.
      click(ctx.window, ctx.document.getElementById("btn-edit-tags"));
      return ctx.document.getElementById("input-add-tag");
    },
    open: async (ctx) => {
      const input = ctx.document.getElementById("input-add-tag");
      input.value = "Relays";
      press(ctx.window, input, "Enter");
      await flush(ctx.window, 6);
      ctx.window.dispatchEvent(new ctx.window.KeyboardEvent("keyup", { key: "Enter" }));   // the key goes up, as it does
    },
    dialog: (ctx) => ctx.document.querySelector(".modal-overlay.active"),
  },
  "Save changes?": {
    opener: panelButton,
    open: (ctx) => {
      typeATitle(ctx, "Harbour Day");
      press(ctx.window, panelButton(ctx), "ArrowLeft");
    },
    dialog: (ctx) => ctx.document.querySelector(".unsaved-edits-modal"),
    cancelled: (ctx) => assert.match(ctx.shown(), /b\.jpg$/, "Escape on Save changes? stepped the photo"),
  },
  // Escape on another page opened while a bulk edit is out is Stay: the page stays, and says how the edit ends.
  "A bulk edit is being written": {
    opener: panelButton,
    open: (ctx) => {
      const { state } = pageExports(ctx.window, "web/tagpup/state.js");
      state.bulk.running = true;   // a selection's edit out (bulk-run.js runBulk): its request not answered yet
      ctx.left = null;
      pageExports(ctx.window, "web/tagpup/edits.js").leaveThen(() => { ctx.left = "went"; }, () => { ctx.left = "stayed"; }, null,
        { page: "Settings" });
    },
    dialog: (ctx) => ctx.document.querySelector(".waiting-changes-modal"),
    cancelled: (ctx) => {
      assert.equal(ctx.left, "stayed", "Escape on the bulk edit's question left the page");
      pageExports(ctx.window, "web/tagpup/state.js").state.bulk.running = false;
    },
  },
  "Which person?": {
    opener: panelButton,
    open: (ctx) => { ctx.answer = pageExports(ctx.window, "web/common/person-choice.js").choosePerson(PEOPLE); },
    dialog: (ctx) => ctx.document.querySelector(".person-choice"),
    cancelled: async (ctx) => assert.equal(await ctx.answer, null, "Escape chose a person"),
  },
  // The page's own prompt (web/common/dialog.js askName): Escape is no name, never the one in the field.
  "A name typed": {
    opener: panelButton,
    open: (ctx) => { ctx.answer = pageExports(ctx.window, "web/common/dialog.js").askName("New name for the tag", "Harbour"); },
    dialog: (ctx) => ctx.document.querySelector(".page-question"),
    cancelled: async (ctx) => assert.equal(await ctx.answer, null, "Escape answered the name in the field"),
  },
  // Escape on "Add this folder?" is Not now, never Add: the question closes and nothing is added.
  "Add this folder?": {
    opener: panelButton,
    open: (ctx) => pageExports(ctx.window, "web/tagpup/membership.js").askToAdd({ photos: 2, photos_held: 0, folder: "D:/Library/2020" }),
    dialog: (ctx) => ctx.document.getElementById("add-folder-modal"),
    cancelled: (ctx) => {
      assert.equal(ctx.server.calls.filter((c) => c.method === "POST" && c.url.includes("/api/folder/add")).length, 0,
        "Escape added the folder");
    },
  },
};

/** Tab from the page behind comes in; Shift+Tab on the first goes round to the last, and Tab on the last to the first. */
function assertTabGoesRound(ctx, dialog, label) {
  const { window, document } = ctx;
  document.activeElement.blur();
  press(window, document.body, "Tab");
  const first = document.activeElement;
  assert.ok(dialog.contains(first), `${label}: Tab from the page behind did not come into the dialog`);
  const back = press(window, first, "Tab", { shiftKey: true });
  const last = document.activeElement;
  assert.ok(back.defaultPrevented && dialog.contains(last) && last !== first,
    `${label}: Shift+Tab on the first control did not go round to the last`);
  assert.ok(press(window, last, "Tab").defaultPrevented, `${label}: Tab on the last control left the dialog`);
  assert.equal(document.activeElement, first, `${label}: Tab on the last control did not go round to the first`);
}

/** Thrown in a listener: jsdom reports it on the window, where a test would not otherwise see it. */
function catchErrors(window) {
  const errors = [];
  window.addEventListener("error", (event) => errors.push(event.error || event.message));
  return errors;
}

/** The Tags page of the workbench (web/workbench/tags.js): the tag tree, a page of its own, no longer a dialog. */
async function tagsPage(t) {
  const server = new FakeServer()
    .on("/api/taxonomy/tree", TREE)
    .on("/api/taxonomy/delete-check", { success: true, used: true, count: 1 })
    .on("/api/databases", { databases: ["photo_index"] });
  const ctx = await loadApp("workbench", { t, server, url: "http://localhost:8090/photo_index/workbench/#tags" });
  await flush(ctx.window, 6);
  return ctx;
}

/** The delete question over the Tags page, asked from the bin of the row "Activity" (used by a photo). */
async function askToDelete(ctx) {
  const bin = [...ctx.document.querySelectorAll('#tag-editor li[data-id="2"] > .taxonomy-node-content button')]
    .find((b) => b.dataset.control === "delete");
  bin.focus();
  click(ctx.window, bin);
  await flush(ctx.window, 4);
  const question = ctx.document.querySelector(".tag-editor-conflict.active");
  assert.ok(question, "the delete question did not open");
  return { bin, question };
}

describe("TagPup: every dialog keeps the keyboard -- Escape cancels, Tab goes round, the focus goes back", () => {
  for (const [label, how] of Object.entries(TAGPUP_DIALOGS)) {
    test(label, async (t) => {
      const ctx = await tagpupOnSecondPhoto(t);
      const { window, document } = ctx;
      const errors = catchErrors(window);
      const opener = how.opener(ctx);
      opener.focus();
      assert.equal(document.activeElement, opener);
      await how.open(ctx);
      await flush(window, 6);
      const dialog = how.dialog(ctx);
      assert.ok(dialog && openDialogs(document).includes(dialog), `${label} did not open`);
      assert.ok(dialog.contains(document.activeElement), `${label}: the focus was not put in it`);

      assertTabGoesRound(ctx, dialog, label);

      const escape = press(window, document.activeElement, "Escape");
      await flush(window, 6);
      assert.ok(escape.defaultPrevented, `${label}: Escape went on to the page`);
      assert.deepEqual(openDialogs(document), [], `${label}: Escape did not close it`);
      assert.equal(document.activeElement, opener, `${label}: the focus did not go back to what opened it`);
      if (how.cancelled) await how.cancelled(ctx);
      assert.deepEqual(errors, []);
    });
  }

  test("the Tags page's delete question: Escape closes it alone, held or pressed again", async (t) => {
    const ctx = await tagsPage(t);
    const { window, document } = ctx;
    let reachedThePage = 0;
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") reachedThePage += 1; });
    const editor = document.getElementById("tag-editor");
    const { bin, question } = await askToDelete(ctx);
    // Confirm deletes a tag from its photos: the focus starts on Cancel.
    assert.ok(document.activeElement.classList.contains("btn-cancel") && question.contains(document.activeElement),
      "the delete question's focus is not on its Cancel");
    assertTabGoesRound(ctx, question, "delete question");

    // Escape held: the first press closes the question, its repeats close nothing and reach nothing.
    press(window, document.activeElement, "Escape");
    for (let i = 0; i < 3; i++) {
      assert.ok(press(window, document.activeElement, "Escape", { repeat: true }).defaultPrevented);
    }
    await flush(window, 4);
    assert.ok(!question.classList.contains("active"), "Escape did not close the delete question");
    assert.ok(editor.isConnected, "a held Escape took the Tags page away");
    assert.equal(document.activeElement, bin, "the focus did not go back to the row's bin");
    assert.equal(reachedThePage, 0, "Escape reached the page behind");
    assert.equal(ctx.server.calls.filter((c) => c.url.includes("/delete-confirm")).length, 0, "Escape deleted the tag");
    assert.deepEqual(openDialogs(document), [], "the page itself counts as a dialog: its own keys would be held");
  });

  test("an opener gone when the dialog closes: the focus goes to the dialog beneath, or nowhere, and nothing throws", async (t) => {
    const ctx = await tagpupOnSecondPhoto(t);
    const { window, document } = ctx;
    const errors = catchErrors(window);
    const choose = pageExports(window, "web/common/person-choice.js").choosePerson;
    const asked = () => document.querySelector(".person-choice");

    // Over nothing: a button that is gone by the time the question closes.
    const gone = document.createElement("button");
    document.body.append(gone);
    gone.focus();
    const answer = choose(PEOPLE);
    gone.remove();
    press(window, document.activeElement, "Escape");
    assert.equal(await answer, null);
    assert.equal(asked(), null, "Escape did not close the question");
    assert.equal(document.activeElement, document.body);

    assert.deepEqual(errors, []);
  });
});

/** the Faces page's views, opened as the owner opens them: the sidebar's first item active in each. */
const FACES_PHOTOS = ["a.jpg", "b.jpg"].map((filename) => ({
  path: `D:/Library/2020/${filename}`, filename, folder: "D:/Library/2020", year: "2020", unmatched_count: 1,
}));

function facesServer() {
  return new FakeServer()
    .on("/api/taxonomy/tree", TREE)
    .on("/api/folder/indexed", { folders: [{ path: "D:/Library/2020", photos: 2, own_photos: 2 }] })
    .on("/api/folder/on-disk", { folders: [{ path: "D:/Library/2020", state: "there" }] })
    .on("/api/databases", { databases: ["photo_index"] })
    .on("/api/people-with-counts", [])
    .on("/api/people", [])
    .on("/api/photos", FACES_PHOTOS)
    .on("/api/photo-details", (url) => ({
      path: decodeURIComponent(url.split("path=")[1]), filename: "a.jpg", year: "2020", caption: "",
      tags: [], people: [],
      faces: [{ id: 41, box: [10, 10, 40, 40], name: null, excluded: false, max_similarity: 0 }],
    }))
    .on("/api/face-matches", { matches: [] })
    .on("/api/unmatched-faces/people", [{ name: "Unknown Faces", count: 3, unit: "face", photos: 3 },
                                        { name: "Ungrouped", count: 2, unit: "face" }])
    .on("/api/unmatched-faces/person-matches", {
      faces: [1, 2, 3].map((id) => ({
        id, photo_path: `D:\\meets\\m${id}.jpg`, filename: `m${id}.jpg`, box: [10, 10, 40, 40], prob: 0.99,
        mtime: 0, year: 2025, similarity: 0.9, person_similarity: 0.9, cluster_id: 5, cluster_name: "Cluster 5",
        other_names: [], suggested_name: null, suggested_similarity: 0, suggestion_strength: null,
      })),
      total_count: 3, unclustered_total: 0, unclustered_shown: 0, has_more: false,
    })
    .on("/api/roots", { library: "photo_index", map: "C:/TagPup/machine_roots.json", problem: null, busy: [], roots: [] })
    .on("/api/sync/review", { library: "photo_index", count: 1, photos: 3,
                              folders: [{ path: "D:/Library/2021", photos: 3 }] })
    .on("/api/sync", { library: "photo_index", last_in_step: null, last_run: null });
}

/** The folder view, its first photo shown (the sidebar's first item active). */
async function folderView(t) {
  const server = facesServer();
  const ctx = await loadApp("faces", { t, server, url: "http://localhost:8090/photo_index/faces/?mode=folder-match" });
  ctx.server = server;
  await flush(ctx.window, 6);
  click(ctx.window, ctx.document.querySelector("#photo-list .folder-header"));
  click(ctx.window, ctx.document.querySelector("#photo-list .photo-item"));
  await flush(ctx.window, 6);
  return ctx;
}

/** Identify Faces on its first person (the sidebar's first item active). */
async function identifyView(t) {
  const server = facesServer();
  const ctx = await loadApp("faces", {
    t, server,
    url: `http://localhost:8090/photo_index/faces/?mode=unmatched-faces&person=${encodeURIComponent("Unknown Faces")}`,
  });
  ctx.server = server;
  await new Promise((r) => ctx.window.setTimeout(r, 150));
  return ctx;
}

const active = (ctx) => ctx.document.querySelector("#photo-list .photo-item.active")?.textContent || null;

/** The Identify Faces cluster's own button, by its words. */
const clusterButton = (ctx, words) => [...ctx.document.querySelectorAll("#matching-faces-grid .matching-group-section button")]
  .find((b) => b.textContent.includes(words));

/** The POSTs sent to a route. */
const posted = (ctx, route) => ctx.server.calls.filter((c) => c.method === "POST" && c.url.includes(route));

describe("The Faces page: the sidebar does not move behind a dialog", () => {

  // Each opened the way the page opens it -- its own button -- and closed by its own Cancel.
  const DIALOGS = {
    "new-person-modal": {
      view: folderView,
      open: async (ctx) => {
        click(ctx.window, ctx.document.querySelector("#faces-grid .face-card, .face-card"));
        await flush(ctx.window, 4);
        const create = [...ctx.document.querySelectorAll(".face-card button")]
          .find((b) => b.title === "Create new person profile");
        assert.ok(create, "the face has no Create new person button");
        click(ctx.window, create);
      },
      close: "btn-modal-cancel",
    },
    "exclude-reason-modal": {
      view: identifyView,
      open: async (ctx) => {
        click(ctx.window, ctx.document.querySelector('#matching-faces-grid [data-face-id="1"]'));
        await flush(ctx.window, 4);
        click(ctx.window, ctx.document.getElementById("btn-exclude-selected"));
      },
      close: "btn-exclude-reason-cancel",
    },
    "ignore-confirm-modal": {
      view: identifyView,
      open: (ctx) => {
        const ignore = clusterButton(ctx, "Ignore Cluster");
        assert.ok(ignore, "the cluster has no Ignore Cluster button");
        click(ctx.window, ignore);
      },
      close: "btn-ignore-confirm-cancel",
    },
  };

  for (const [id, how] of Object.entries(DIALOGS)) {
    test(id, async (t) => {
      const ctx = await how.view(t);
      const modal = ctx.document.getElementById(id);
      assert.ok(modal.classList.contains("hidden"), "it starts open");
      const before = active(ctx);
      assert.ok(before, "nothing in the sidebar is active to move from");
      await how.open(ctx);
      await flush(ctx.window, 4);
      assert.ok(!modal.classList.contains("hidden"), "the page's own button did not open it");
      for (const target of [ctx.document.body, modal.querySelector("button")]) {
        for (const key of ["ArrowDown", "ArrowUp", "ArrowDown"]) press(ctx.window, target, key);
      }
      await flush(ctx.window, 4);
      assert.equal(active(ctx), before, "the sidebar moved behind it");

      click(ctx.window, ctx.document.getElementById(how.close));
      await flush(ctx.window, 4);
      assert.ok(modal.classList.contains("hidden"), "its Cancel did not close it");
      press(ctx.window, ctx.document.body, "ArrowDown");
      await flush(ctx.window, 4);
      assert.notEqual(active(ctx), before, "the sidebar stayed still once it closed");
    });
  }

  test("the Assign Cluster question", async (t) => {
    const ctx = await identifyView(t);
    const before = active(ctx);
    assert.ok(before, "nothing in the sidebar is active to move from");
    click(ctx.window, clusterButton(ctx, "Assign Cluster"));
    await flush(ctx.window, 4);
    const asked = ctx.document.querySelector(".page-question[data-question='name']");
    assert.ok(asked && openDialogs(ctx.document).includes(asked), "the question is not one of the page's dialogs");
    for (const target of [ctx.document.body, asked.querySelector("input"), asked.querySelector("button")]) {
      for (const key of ["ArrowDown", "ArrowUp", "ArrowDown"]) press(ctx.window, target, key);
    }
    await flush(ctx.window, 4);
    assert.equal(active(ctx), before, "the sidebar moved behind it");
  });
});

/** Each Faces page dialog opened from the control the owner would be on; `cancelled` checks Escape wrote nothing. */

/** Face 1 of the cluster ticked, as the owner ticks it before Exclude. */
async function tickFirstFace(ctx) {
  click(ctx.window, ctx.document.querySelector('#matching-faces-grid [data-face-id="1"]'));
  await flush(ctx.window, 4);
}

/** A face selected and the More menu opened, where Exclude is. */
async function moreOnFirstFace(ctx) {
  await tickFirstFace(ctx);
  click(ctx.window, ctx.document.getElementById("btn-more-actions"));
  await flush(ctx.window, 2);
}

const FACES_DIALOGS = {
  // web/common/new-library.js, one dialog for both pages, from the header's pill (web/common/chrome.js).
  "New library": {
    view: folderView,
    opener: (ctx) => ctx.document.querySelector(".chrome-pill-button"),
    open: (ctx) => fromThePill(ctx, "New library...", ["alpha"]),
    dialog: (ctx) => ctx.document.getElementById("new-library-modal"),
  },
  "Folders to review": {
    view: folderView,
    opener: (ctx) => ctx.document.getElementById("btn-review"),
    open: (ctx) => click(ctx.window, ctx.document.getElementById("btn-review")),
    dialog: (ctx) => ctx.document.getElementById("review-modal"),
    cancelled: (ctx) => assert.deepEqual(posted(ctx, "/api/sync/review/"), [], "Escape included or ignored a folder"),
  },
  // A name typed, and Escape: no person is made, no face named.
  "New person": {
    view: folderView,
    before: async (ctx) => {
      click(ctx.window, ctx.document.querySelector(".face-card"));
      await flush(ctx.window, 4);
    },
    opener: (ctx) => [...ctx.document.querySelectorAll(".face-card button")].find((b) => b.title === "Create new person profile"),
    open: async (ctx) => {
      click(ctx.window, ctx.document.activeElement);
      await flush(ctx.window, 4);
      const name = ctx.document.getElementById("new-person-name");
      name.value = "Wren Halloway";
      name.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    },
    dialog: (ctx) => ctx.document.getElementById("new-person-modal"),
    focused: (ctx) => ctx.document.getElementById("new-person-name"),
    cancelled: (ctx) => {
      assert.deepEqual(posted(ctx, "/api/faces/match-bulk"), [], "Escape named the faces");
      assert.deepEqual(posted(ctx, "/api/taxonomy/create"), [], "Escape made a person");
    },
  },
  "Exclude: why?": {
    view: identifyView,
    opener: (ctx) => ctx.document.getElementById("btn-exclude-selected"),
    open: (ctx) => click(ctx.window, ctx.document.getElementById("btn-exclude-selected")),
    before: moreOnFirstFace,
    dialog: (ctx) => ctx.document.getElementById("exclude-reason-modal"),
    focused: (ctx) => ctx.document.querySelector("#exclude-reason-choices button"),
    cancelled: (ctx) => assert.deepEqual(posted(ctx, "/api/faces/exclude"), [], "Escape excluded the face"),
  },
  "Ignore Cluster?": {
    view: identifyView,
    opener: (ctx) => clusterButton(ctx, "Ignore Cluster"),
    open: (ctx) => click(ctx.window, clusterButton(ctx, "Ignore Cluster")),
    dialog: (ctx) => ctx.document.getElementById("ignore-confirm-modal"),
    focused: (ctx) => ctx.document.getElementById("btn-ignore-confirm-ok"),
    cancelled: (ctx) => assert.deepEqual(posted(ctx, "/api/faces/exclude"), [], "Escape ignored the cluster"),
  },
  // A name typed, and Escape: the cluster is not assigned.
  "Assign Cluster": {
    view: identifyView,
    opener: (ctx) => clusterButton(ctx, "Assign Cluster"),
    open: async (ctx) => {
      click(ctx.window, clusterButton(ctx, "Assign Cluster"));
      ctx.document.querySelector(".page-question[data-question='name'] input").value = "Wren Halloway";
    },
    dialog: (ctx) => ctx.document.querySelector(".page-question[data-question='name']"),
    focused: (ctx) => ctx.document.querySelector(".page-question[data-question='name'] input"),
    cancelled: (ctx) => {
      assert.equal(ctx.document.querySelector(".page-question"), null, "the question was left in the page");
      assert.deepEqual(posted(ctx, "/api/faces/match-bulk"), [], "Escape assigned the cluster");
    },
  },
};

describe("The Faces page: every dialog keeps the keyboard -- Escape cancels, Tab goes round, the focus goes back", () => {
  for (const [label, how] of Object.entries(FACES_DIALOGS)) {
    test(label, async (t) => {
      const ctx = await how.view(t);
      const { window, document } = ctx;
      const errors = catchErrors(window);
      if (how.before) await how.before(ctx);
      const opener = how.opener(ctx);
      assert.ok(opener, `${label}: no control opens it`);
      opener.focus();
      assert.equal(document.activeElement, opener);
      await how.open(ctx);
      await flush(window, 6);
      const dialog = how.dialog(ctx);
      assert.ok(dialog && openDialogs(document).includes(dialog), `${label} did not open`);
      if (how.focused) assert.equal(document.activeElement, how.focused(ctx), `${label}: the focus is not where the owner starts`);
      else assert.ok(dialog.contains(document.activeElement), `${label}: the focus was not put in it`);

      assertTabGoesRound(ctx, dialog, label);

      const escape = press(window, document.activeElement, "Escape");
      await flush(window, 6);
      assert.ok(escape.defaultPrevented, `${label}: Escape went on to the page`);
      assert.deepEqual(openDialogs(document), [], `${label}: Escape did not close it`);
      assert.equal(document.activeElement, opener, `${label}: the focus did not go back to what opened it`);
      if (how.cancelled) await how.cancelled(ctx);
      assert.deepEqual(errors, []);
    });
  }

  test("Exclude pressed twice at once: one question, one Escape closes it, no face excluded", async (t) => {
    const ctx = await identifyView(t);
    const { window, document } = ctx;
    await moreOnFirstFace(ctx);
    const exclude = document.getElementById("btn-exclude-selected");
    exclude.focus();
    click(window, exclude);
    click(window, exclude);
    await flush(window, 6);
    assert.ok(document.querySelector(".modal:not(.hidden)").contains(document.activeElement),
      "the second press rebuilt the reasons and left the focus on nothing");
    press(window, document.activeElement, "Escape");
    await flush(window, 6);
    assert.deepEqual(openDialogs(document), [], "Escape did not close it");
    assert.equal(document.activeElement, exclude, "the second press took the first reason for the opener");
    assert.deepEqual(posted(ctx, "/api/faces/exclude"), []);
  });

  test("Assign Cluster answered: the cluster is assigned, and the focus is left on nothing the grid took away", async (t) => {
    const ctx = await identifyView(t);
    const { window, document } = ctx;
    ctx.server.on("/api/faces/match-bulk", { success: true, change: 12 });
    const assign = clusterButton(ctx, "Assign Cluster");
    assign.focus();
    click(window, assign);
    const input = document.querySelector(".page-question[data-question='name'] input");
    assert.equal(document.activeElement, input, "the name field does not have the focus at once");
    input.value = "Wren Halloway";
    press(window, input, "Enter");
    answerDialogs(ctx, true);   // then "Create a new person?", answered yes
    await new Promise((r) => window.setTimeout(r, 150));
    assert.equal(posted(ctx, "/api/faces/match-bulk").length, 1, "the cluster was not assigned");
    assert.deepEqual(openDialogs(document), []);
    // The key that answered is still down: its keypress would press the button the focus went back to and ask the question again (#3039).
    assert.notEqual(document.activeElement, assign, "the focus went back to Assign Cluster while Enter was down");
    window.dispatchEvent(new window.KeyboardEvent("keyup", { key: "Enter" }));
    assert.ok(!assign.isConnected || document.activeElement === assign, "the focus did not go back once Enter was up");
  });
});
