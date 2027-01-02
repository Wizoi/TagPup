/**
 * Owner scenario (I22): changing a library's settings on its Settings page (/<library>/workbench/#settings;
 * web/workbench/settings.js; docs/plans/workbench-cut-3-the-rail.md, cut 3c; DECISIONS 2026-12-08, SETTINGS ARE ONE PAGE
 * OF THE LIBRARY). The page shows every group the server answers, made from the declarations (the answer here is built
 * from tests/validation_rules.json, which tests/test_validation.py holds to the server's); locked groups open through
 * Change..., whose consequences are each ticked before Save; a locked save loads the page again. The owner changes a
 * setting and then switches library in the pill, or presses the rail, or Back: the page asks once (Save, Discard,
 * Stay), and a save still being sent is waited for. Rapid saves post once; a read that fails says so with Try again,
 * and a reply to an earlier read is dropped; another tab's save shows after this one's. The rail's Settings
 * goes here. Lifted from settings-dialog.test.mjs (the dialog, deleted). The folders are shown and
 * changed by their dialogs, never by Save (D20; settings-folders.js; the whole of it in a browser:
 * tests/test_changing_a_librarys_settings_in_a_browser.py). Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, PUBLISHED_RULES, flush, click, closeAllApps, answerDialogs, fromThePill, answer, pageExports } from "./harness.mjs";
import { OPEN_DIALOG } from "../../web/common/dialog.js";

afterEach(() => closeAllApps());

const LIBRARY = "hollow-farm";
const AT = `http://localhost:8090/${LIBRARY}/workbench/#settings`;
const GROUP_TITLES = { clip: "The photo model", "face-model": "The face model", library: "Library folders",
                       suggest: "Suggest", renaming: "Smart Rename", audit: "Write audit", access: "Away from this PC" };
/** A setting the page lists: Hidden from Today's are changed from Today's own sheet (services.settings.described). */
const onThePage = (kind) => kind.startsWith("setting ") && PUBLISHED_RULES.kinds[kind].group in GROUP_TITLES;

/** What /api/settings answers for a library holding the defaults but `values`, from the declarations. */
function settingsAnswer(values = {}) {
  const groups = [];
  for (const [kind, declared] of Object.entries(PUBLISHED_RULES.kinds)) {
    if (!onThePage(kind)) continue;
    const key = kind.slice("setting ".length);
    let group = groups.find((g) => g.name === declared.group);
    if (!group) {
      group = { name: declared.group, title: GROUP_TITLES[declared.group], locked: declared.locked,
                consequences: declared.consequences, settings: [] };
      groups.push(group);
    }
    group.settings.push({ key, kind, label: declared.label, type: declared.type, default: declared.default,
                          info: declared.info, locked: declared.locked, consequences: declared.consequences,
                          value: key in values ? values[key] : declared.default,
                          at_default: !(key in values) || values[key] === declared.default });
  }
  return { library: LIBRARY, stamped: true, groups };
}

const FOLDERS = ["library.roots", "library.ignored"];
/** The settings with a field on the page: all but the folders, which their dialogs change. */
const DECLARED = Object.keys(PUBLISHED_RULES.kinds).filter(onThePage).map((k) => k.slice(8)).filter((key) => !FOLDERS.includes(key));
const SAVED = { success: true, changed: 1, settings: ["candidates.tags"], locked: false, change: 7 };

/** The Settings page of LIBRARY; `saved` answers a POST, `read` a GET (a function of the reads so far). */
async function settingsPage(t, { saved = SAVED, read = () => settingsAnswer(), url = AT, serve = () => {} } = {}) {
  let reads = 0;
  const server = new FakeServer()
    .on("/api/databases", { databases: [LIBRARY, "cedar-yard"] })
    .on("/api/server", { version: "20261208-101500-abc1234" })
    .on("/api/settings", (u, body) => (body ? (typeof saved === "function" ? saved() : saved) : read(reads++)));
  serve(server);
  const ctx = await loadApp("workbench", { t, url, server });
  await flush(ctx.window, 6);
  const { document, window } = ctx;
  ctx.page = () => document.querySelector(".settings-page");
  ctx.field = (key) => document.querySelector(`[data-setting="${key}"]`);
  ctx.save = () => document.getElementById("btn-settings-save");
  ctx.changeButton = (group) => document.querySelector(`.settings-change[data-group="${group}"]`);
  ctx.boxes = (group) => [...document.querySelectorAll(`.settings-group[data-group="${group}"] .settings-consequences input`)];
  ctx.type = (key, value) => {
    const input = ctx.field(key);
    input.value = value;
    input.dispatchEvent(new window.Event("input", { bubbles: true }));
  };
  ctx.posted = () => server.calls.filter((c) => c.url.endsWith("/api/settings") && c.method === "POST");
  ctx.navigations = () => ctx.consoleErrors.filter((e) => /navigation/i.test(String(e && (e.message || e)))).length;
  ctx.question = () => document.querySelector(".settings-leave-modal");
  ctx.choose = async (choice) => {
    click(window, ctx.question().querySelector(`[data-choice="${choice}"]`));
    await flush(window, 8);
  };
  return ctx;
}

describe("the Settings page shows every group of the library", () => {
  test("made from the declarations, in their groups, with the library's values; its folders first, Advanced last", async (t) => {
    const { document, field, page } = await settingsPage(t);
    assert.equal(document.title, "TagPup - Settings");
    assert.deepEqual([...page().querySelectorAll("[data-setting]")].map((i) => i.dataset.setting).sort(), [...DECLARED].sort());
    assert.equal(DECLARED.length, 10, "the 15 settings but Hidden from Today's 3 and the 2 of folders");
    assert.equal(page().querySelector("h2").textContent, `This library: ${LIBRARY}`);
    assert.deepEqual([...page().querySelectorAll("h3")].map((h) => h.textContent),
                     ["Folders", "Suggest", "Smart Rename", "Away from this PC", "Advanced"]);
    assert.deepEqual([...page().querySelectorAll(".settings-advanced h4")].map((h) => h.textContent),
                     ["The photo model", "The face model", "Write audit"]);
    assert.equal(field("model.name").value, "ViT-SO400M-14-SigLIP2");
    assert.equal(field("model.preserve_full_frame").checked, true);
    assert.deepEqual([...document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["admin"]);
  });

  test("each setting's info button says what it changes; locked ones cannot be edited, the others can", async (t) => {
    const { window, document, field } = await settingsPage(t);
    for (const key of DECLARED) {
      const button = document.querySelector(`.settings-info-button[data-info="${key}"]`);
      const info = document.getElementById(button.getAttribute("aria-controls"));
      click(window, button);
      assert.equal(info.textContent, PUBLISHED_RULES.kinds[`setting ${key}`].info);
      assert.ok(!info.classList.contains("hidden"), key);
      const input = field(key);
      const locked = PUBLISHED_RULES.kinds[`setting ${key}`].locked;
      const shut = input.type === "checkbox" || input.tagName === "SELECT" ? input.disabled : input.readOnly;
      assert.equal(shut, locked, `${key}: ${locked ? "editable" : "locked"}`);
    }
  });

});

describe("changing a setting", () => {
  test("Change... lists each consequence, Save waits for every one, and a locked save loads the page again", async (t) => {
    const said = "30 of the library's 30 photos hold a vector under the new key; 0 hold none.";
    const ctx = await settingsPage(t, { saved: { success: true, changed: 1, settings: ["model.name"], locked: true,
      change: 9, photo_vectors: { key: "new", holds: 30, without: 0, said } } });
    const { window, save, changeButton, boxes, type, posted } = ctx;
    const shown = answerDialogs(ctx, true).asked;
    assert.ok(save().disabled, "Save is enabled with nothing changed");
    click(window, changeButton("clip"));
    type("model.name", "ViT-B-32");
    const consequences = boxes("clip");
    assert.ok(consequences.length >= 2);
    for (const [i, box] of consequences.entries()) {
      assert.ok(save().disabled, `Save enabled with ${i} of ${consequences.length} ticked`);
      click(window, box);
    }
    assert.ok(!save().disabled);
    click(window, save());
    click(window, save());
    await flush(window, 6);
    assert.deepEqual(posted().map((c) => c.body), [{ values: { "model.name": "ViT-B-32" }, acknowledged: ["clip"] }],
                     "a double click saved twice");
    assert.deepEqual(shown.map((question) => [question.kind, question.text]), [["say", said]]);
    assert.equal(ctx.navigations(), 1, "the page did not load again after a locked setting was saved");
  });

  test("the face model is the rules' one choice; Save waits for its consequences and for every value to be right", async (t) => {
    const { window, document, field, save, changeButton, type } = await settingsPage(t);
    const declared = PUBLISHED_RULES.kinds["setting faces.model"];
    assert.deepEqual([...field("faces.model").options].map((o) => o.value), declared.rules.find((r) => r.choices).choices);
    click(window, changeButton("face-model"));
    assert.ok(!field("faces.model").disabled);
    type("candidates.tags", "Kayak");
    assert.ok(save().disabled, "saved with the face model's consequences not ticked");
    type("renaming.format", "{grouping}");
    assert.match(document.querySelector('.settings-row[data-key="renaming.format"] .validation-error').textContent, /\{index\}/);
  });

  test("an unlocked setting saves only what changed, and the page shows what the library holds after", async (t) => {
    // Another tab saved the rename format meanwhile: the read after this save shows it beside this one's words.
    const ctx = await settingsPage(t, { read: (n) => (n ? settingsAnswer({ "candidates.tags": "Kayak, Lighthouse",
      "renaming.format": "{index} - {caption}" }) : settingsAnswer()) });
    const { window, document, field, save, type, posted } = ctx;
    type("candidates.tags", "Kayak, Lighthouse");
    click(window, save());
    await flush(window, 8);
    assert.deepEqual(posted().map((c) => c.body), [{ values: { "candidates.tags": "Kayak, Lighthouse" }, acknowledged: [] }]);
    assert.equal(field("renaming.format").value, "{index} - {caption}");
    assert.equal(document.querySelector(".settings-status").textContent, "Saved 1 setting(s).");
    assert.ok(save().disabled);
    assert.equal(ctx.navigations(), 0, "an unlocked save loaded the page again");
  });

  test("a refusal from the server is shown, and the change stays to correct", async (t) => {
    const ctx = await settingsPage(t, { saved: answer(400, { error: "Nothing was written: settings model.name is not what the plan read" }) });
    const { window, document, field, save, type } = ctx;
    type("renaming.format", "{index} {grouping}");
    click(window, save());
    await flush(window, 6);
    assert.match(document.querySelector(".settings-status").textContent, /not what the plan read/);
    assert.equal(field("renaming.format").value, "{index} {grouping}");
    assert.ok(!save().disabled);
    assert.equal(ctx.navigations(), 0);
  });
});

describe("a read that fails", () => {
  test("says so with Try again, which reads again; a reply to an earlier read is dropped", async (t) => {
    const held = [];
    const ctx = await settingsPage(t, { read: (n) => (n === 0 ? answer(500, { error: "The library is busy." })
      : new Promise((resolve) => held.push(resolve))) });
    const { window, document, save } = ctx;
    assert.match(document.querySelector(".settings-groups").textContent, /The library is busy\./);
    assert.ok(save().disabled);
    const again = () => [...document.querySelectorAll(".settings-groups button")].find((b) => b.textContent === "Try again");
    click(window, again());
    await flush(window, 4);
    held[0](settingsAnswer({ "candidates.tags": "Pier" }));   // still on its way: it is not shown
    await flush(window, 4);
    assert.ok(document.querySelector("[data-setting]"), "the read asked was not shown");
    assert.equal(held.length, 1);
  });

  test("the rules not read keep Save disabled, and say so", async (t) => {
    const server = new FakeServer().on("/api/rules", answer(500, { error: "down" }))
      .on("/api/settings", settingsAnswer()).on("/api/databases", { databases: [LIBRARY] });
    const ctx = await loadApp("workbench", { t, url: AT, server });
    await flush(ctx.window, 6);
    assert.match(ctx.document.querySelector(".settings-groups").textContent, /Could not read the rules/);
    assert.ok(ctx.document.getElementById("btn-settings-save").disabled);
  });
});

describe("leaving with a change not saved", () => {
  test("Open in Manage folders asks first: Stay keeps the dialog and the path typed in it (#4070)", async (t) => {
    const ctx = await settingsPage(t);
    ctx.server.on("/api/roots", { roots: [] }).on("/api/folder/indexed", { folders: [] });
    ctx.type("candidates.tags", "Barn, Orchard");
    const { document, window } = ctx;
    click(window, [...document.querySelectorAll(".settings-folders button")].find((b) => b.textContent === "Manage folders..."));
    await flush(window, 4);
    const modal = document.getElementById("folder-manager-modal");
    modal.querySelector(".folder-manager-path").value = "E:\\Elsewhere\\Holiday";
    click(window, [...modal.querySelectorAll("button")].find((b) => b.textContent === "Open"));
    await flush(window, 6);
    assert.ok(ctx.question(), "the unsaved change was not asked about");
    await ctx.choose("stay");
    assert.ok(!modal.classList.contains("hidden"), "the dialog closed before the owner chose");
    assert.equal(modal.querySelector(".folder-manager-path").value, "E:\\Elsewhere\\Holiday");
    assert.equal(ctx.navigations(), 0);
  });

  test("switching library asks once: Stay keeps the change, Discard goes to that library's Settings tab", async (t) => {
    const ctx = await settingsPage(t);
    const { window, field, type } = ctx;
    type("candidates.tags", "Barn, Orchard");
    await fromThePill(ctx, "cedar-yard");
    assert.ok(ctx.question(), "the pill's choice asked nothing");
    assert.equal(ctx.document.querySelector(OPEN_DIALOG), ctx.question(), "the page's keys do not leave it alone");
    await ctx.choose("stay");
    assert.equal(ctx.question(), null);
    assert.equal(field("candidates.tags").value, "Barn, Orchard");
    assert.equal(ctx.navigations(), 0);
    await fromThePill(ctx, "cedar-yard");
    await ctx.choose("discard");
    assert.equal(ctx.navigations(), 1);
    assert.deepEqual(ctx.posted(), []);
    const { libraryAddress } = pageExports(window, "web/common/library.js");
    assert.equal(libraryAddress("cedar-yard"), "/cedar-yard/workbench/#admin/settings/library");
  });

  test("Save saves, then goes; a save refused stays with the server's sentence", async (t) => {
    const ok = await settingsPage(t);
    ok.type("candidates.tags", "Barn, Orchard");
    await fromThePill(ok, "cedar-yard");
    await ok.choose("save");
    assert.deepEqual(ok.posted().map((c) => c.body.values), [{ "candidates.tags": "Barn, Orchard" }]);
    assert.equal(ok.navigations(), 1);

    const refused = await settingsPage(t, { saved: answer(400, { error: "There is no setting called x." }) });
    refused.type("candidates.tags", "Barn, Orchard");
    await fromThePill(refused, "cedar-yard");
    await refused.choose("save");
    assert.equal(refused.navigations(), 0);
    assert.equal(refused.document.querySelector(".settings-status").textContent, "There is no setting called x.");
  });

  test("a save still being sent is waited for: the pill's choice stays, saying so", async (t) => {
    const held = [];
    const ctx = await settingsPage(t, { saved: () => new Promise((resolve) => held.push(resolve)) });
    ctx.type("candidates.tags", "Barn");
    click(ctx.window, ctx.save());
    await flush(ctx.window, 2);
    await fromThePill(ctx, "cedar-yard");
    assert.equal(ctx.question(), null);
    assert.equal(ctx.navigations(), 0);
    assert.match(ctx.document.querySelector(".settings-status").textContent, /being saved/);
    held[0](SAVED);
    await flush(ctx.window, 6);
  });

  test("the rail asks the same; Back to another view asks after the address changed, and Stay puts it back", async (t) => {
    const ctx = await settingsPage(t);
    const { window, type } = ctx;
    type("candidates.tags", "Barn");
    click(window, ctx.document.querySelector('.rail [data-rail="faces"]'));
    await flush(window, 4);
    assert.match(ctx.question().textContent, /going to Faces/);
    await ctx.choose("stay");
    window.location.hash = "#elsewhere";
    await flush(window, 4);
    assert.ok(ctx.question(), "a change of the hash asked nothing");
    await ctx.choose("stay");
    assert.equal(window.location.hash, "#admin/settings/library");
    assert.equal(ctx.field("candidates.tags").value, "Barn");
    assert.deepEqual([...ctx.document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["admin"]);
    assert.equal(ctx.navigations(), 0);
  });

  test("a rail click asked, then Back: one question, the last way out wins, and the pill still goes after", async (t) => {
    for (const choice of ["discard", "save"]) {
      const ctx = await settingsPage(t);
      const { window } = ctx;
      ctx.type("candidates.tags", "Barn");
      click(window, ctx.document.querySelector('.rail [data-rail="faces"]'));
      await flush(window, 4);
      window.location.hash = "#elsewhere";
      await flush(window, 4);
      assert.equal(ctx.document.querySelectorAll(".settings-leave-modal").length, 1, `${choice}: asked twice`);
      await ctx.choose(choice);
      assert.equal(ctx.navigations(), 0, `${choice}: went to Faces, not Back's view`);
      assert.match(ctx.document.getElementById("view").textContent, /nothing called/, choice);
      await fromThePill(ctx, "cedar-yard");
      assert.equal(ctx.navigations(), 1, `${choice}: the pill's choice was dropped after the question`);
    }
  });

  test("with nothing changed, the pill goes at once", async (t) => {
    const ctx = await settingsPage(t);
    await fromThePill(ctx, "cedar-yard");
    assert.equal(ctx.question(), null);
    assert.equal(ctx.navigations(), 1);
  });
});

describe("default, or set; and Back to default", () => {
  const row = (ctx, key) => ctx.document.querySelector(`.settings-row[data-key="${key}"]`);
  const standing = (ctx, key) => row(ctx, key).querySelector(".settings-standing").textContent;
  const back = (ctx, key) => row(ctx, key).querySelector(".settings-back");
  const unsaved = (ctx) => ctx.document.querySelector(".settings-unsaved").textContent;

  test("a row set says so and its default; Back to default is a change like any other, named in the save bar", async (t) => {
    const ctx = await settingsPage(t, { read: () => settingsAnswer({ "renaming.format": "{index}", "model.preserve_full_frame": "false" }) });
    const usual = PUBLISHED_RULES.kinds["setting renaming.format"].default;
    assert.equal(standing(ctx, "renaming.format"), `set; default ${usual}`);
    assert.equal(standing(ctx, "candidates.tags"), "default");
    assert.ok(back(ctx, "candidates.tags").classList.contains("hidden"), "there is nothing to go back to");
    assert.equal(standing(ctx, "model.preserve_full_frame"), "set; default on");
    assert.ok(back(ctx, "model.preserve_full_frame").classList.contains("hidden"), "a locked setting goes back only through Change...");
    click(ctx.window, ctx.changeButton("clip"));
    assert.ok(!back(ctx, "model.preserve_full_frame").classList.contains("hidden"));

    click(ctx.window, back(ctx, "renaming.format"));
    assert.equal(ctx.field("renaming.format").value, usual);
    assert.equal(standing(ctx, "renaming.format"), "not saved");
    assert.equal(ctx.posted().length, 0, "it was written before Save");
    ctx.type("candidates.tags", "Kayak");
    assert.match(unsaved(ctx), /^2 changes not saved: /);
    assert.match(unsaved(ctx), /Rename format/);
    assert.match(unsaved(ctx), /Candidate words/);
    for (const box of ctx.boxes("clip")) click(ctx.window, box);
    click(ctx.window, ctx.save());
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.posted().map((c) => c.body.values), [{ "candidates.tags": "Kayak", "renaming.format": usual }]);
    assert.equal(unsaved(ctx), "");
  });
});

describe("the library's folders", () => {
  const HELD = { "library.roots": "pictures/\nscans/", "library.ignored": "pictures/Drafts" };
  const button = (ctx, text) => [...ctx.document.querySelectorAll(".settings-folders button")].find((b) => b.textContent === text);
  const shownIn = (ctx, key) => [...ctx.document.querySelectorAll(`.settings-row[data-folders="${key}"] li`)].map((li) => li.textContent);
  const ROOTS = { library: LIBRARY, map: "", problem: null, busy: [], sees_only_its_own: "", roots: [] };

  /** A root set in the dialog the page opens. */
  async function setARoot(ctx) {
    ctx.server.on("/api/roots/add", (u, body) => ({ success: true, dry_run: body.dry_run, message: "Set.", rows: 0 })).on("/api/roots", ROOTS);
    click(ctx.window, button(ctx, "Change folders..."));
    await flush(ctx.window, 6);
    const dialog = ctx.document.getElementById("roots-modal");
    for (const [box, value] of [[".roots-add-name", "scans"], [".roots-add-folder", "E:/Scans"]]) {
      dialog.querySelector(box).value = value;
      dialog.querySelector(box).dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    }
    click(ctx.window, dialog.querySelector(".roots-add-check"));
    await flush(ctx.window, 6);
    click(ctx.window, dialog.querySelector(".roots-add-confirm"));
    await flush(ctx.window, 8);
  }

  test("are shown, with no field, no Back to default and no place in what Save sends", async (t) => {
    const ctx = await settingsPage(t, { read: () => settingsAnswer(HELD) });
    assert.deepEqual(shownIn(ctx, "library.roots"), ["pictures/", "scans/"]);
    assert.deepEqual(shownIn(ctx, "library.ignored"), ["pictures/Drafts"]);
    assert.equal(ctx.document.querySelector(".settings-folders summary").textContent, "1 folder");
    assert.equal(ctx.document.querySelector(".settings-folders").querySelectorAll("input, textarea, .settings-back").length, 0);
    ctx.type("candidates.tags", "Kayak");
    click(ctx.window, ctx.save());
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.posted().map((c) => Object.keys(c.body.values)), [["candidates.tags"]]);
  });

  test("changed by the dialog, they are read again and a value typed stays; a read that fails says so", async (t) => {
    const ctx = await settingsPage(t, { read: (n) => (n === 1 ? answer(500, { error: "The library is busy." })
      : settingsAnswer(n ? HELD : { "library.roots": "pictures/" })) });
    ctx.type("audit.cap_gb", "75");
    await setARoot(ctx);
    const section = ctx.document.querySelector(".settings-folders");
    assert.match(section.textContent, /not read again yet\. The library is busy\./);
    click(ctx.window, button(ctx, "Try again"));
    await flush(ctx.window, 6);
    assert.deepEqual(shownIn(ctx, "library.roots"), ["pictures/", "scans/"]);
    assert.equal(ctx.field("audit.cap_gb").value, "75", "the value typed was lost to the folders' read");
    assert.match(ctx.document.querySelector(".settings-unsaved").textContent, /^1 change not saved/);
    assert.equal(ctx.posted().length, 0);
  });

  test("a library whose settings are refused still opens Change folders..., and is read whole once its root is set", async (t) => {
    const ctx = await settingsPage(t, { read: (n) => (n ? settingsAnswer(HELD) : answer(409, { error: "This computer does not place pictures." })) });
    assert.equal(ctx.field("candidates.tags"), null);
    await setARoot(ctx);
    assert.ok(ctx.field("candidates.tags"), "the settings were not read once the root was placed");
    assert.deepEqual(shownIn(ctx, "library.roots"), ["pictures/", "scans/"]);
  });
});

/** What /api/deleted lists of a bin keeping `names`. */
function binListing(names) {
  const files = names.map((path) => ({ root: "D:/Photos", top: "", day: "2027-01-01", goes: "2027-01-09", path, size: 10 }));
  return { files, count: files.length, bytes: 10 * files.length, away: [], cut: false, seen: names.join(",") };
}

describe("a Save while the bin is being emptied", () => {
  /** The Settings page over a bin keeping `names`: each Empty held until the test answers it. */
  async function binPage(t, names) {
    const kept = { names, reads: 0, held: [] };
    const ctx = await settingsPage(t, {
      // The fake answer holds only the groups with settings the tests change: the bin is drawn in Deleted photos.
      read: () => {
        const data = settingsAnswer();
        data.groups.push({ name: "deleted", title: "Deleted photos", locked: false, consequences: [], settings: [] });
        return data;
      },
      serve: (server) => server
        .on("/api/deleted/empty", () => new Promise((resolve) => kept.held.push(resolve)))
        .on(/\/api\/deleted$/, () => { kept.reads++; return binListing(kept.names); }),
    });
    ctx.kept = kept;
    ctx.summary = () => ctx.document.querySelector(".settings-bin-summary").textContent;
    ctx.emptyButton = () => ctx.document.querySelector(".settings-bin-empty");
    answerDialogs(ctx, "ok");
    ctx.saveASetting = async () => {
      ctx.type("candidates.tags", "Barn");
      click(ctx.window, ctx.save());
      await flush(ctx.window, 8);
    };
    return ctx;
  }

  test("the bin is read after the Empty, never part-way through it", async (t) => {
    const ctx = await binPage(t, ["a.jpg", "b.jpg", "c.jpg"]);
    click(ctx.window, ctx.emptyButton());
    await flush(ctx.window, 6);
    assert.equal(ctx.kept.held.length, 1);
    ctx.kept.names = ["c.jpg"];   // part-way: two are gone, the Empty has not answered
    await ctx.saveASetting();
    assert.equal(ctx.kept.reads, 1, "no read while the Empty is removing");
    ctx.kept.names = [];
    ctx.kept.held[0]({ ...binListing([]), message: "Removed 3 files." });
    await flush(ctx.window, 8);
    assert.equal(ctx.summary(), "Nothing is kept.");
    assert.ok(ctx.emptyButton().disabled);
    assert.equal(ctx.kept.reads, 2, "read once it answered");
  });

  test("with two removes in flight the read waits for both, whichever answers first", async (t) => {
    const ctx = await binPage(t, ["a.jpg", "b.jpg"]);
    for (const remove of ctx.document.querySelectorAll(".settings-bin-remove")) {
      click(ctx.window, remove);
      await flush(ctx.window, 6);
    }
    assert.equal(ctx.kept.held.length, 2);
    await ctx.saveASetting();
    ctx.kept.held[1]({ ...binListing(["a.jpg"]), message: "Removed 1 file." });
    await flush(ctx.window, 8);
    assert.equal(ctx.kept.reads, 1, "the first Remove is still removing");
    ctx.kept.names = [];
    ctx.kept.held[0]({ ...binListing([]), message: "Removed 1 file." });
    await flush(ctx.window, 8);
    assert.equal(ctx.kept.reads, 2);
    assert.equal(ctx.summary(), "Nothing is kept.");
  });
});
