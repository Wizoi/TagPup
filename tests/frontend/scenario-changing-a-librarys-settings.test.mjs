/**
 * Owner scenario (I22): changing a library's settings on its Settings page (/<library>/workbench/#settings;
 * web/workbench/settings.js; docs/plans/workbench-cut-3-the-rail.md, cut 3c; DECISIONS 2026-12-08, SETTINGS ARE ONE PAGE
 * OF THE LIBRARY). The page shows every group the server answers, made from the declarations (the answer here is built
 * from tests/validation_rules.json, which tests/test_validation.py holds to the server's); locked groups open through
 * Change..., whose consequences are each ticked before Save; a locked save loads the page again. The owner changes a
 * setting and then switches library in the pill, or presses the rail, or Back: the page asks once (Save, Discard,
 * Stay), and a save still being sent is waited for. Rapid saves post once; a read that fails says so with Try again,
 * and a reply to an earlier read is dropped; another tab's save shows after this one's. The rail's Settings
 * goes here. Lifted from settings-dialog.test.mjs (the dialog, deleted). Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, PUBLISHED_RULES, flush, click, closeAllApps, answerDialogs, fromThePill, answer, pageExports } from "./harness.mjs";
import { OPEN_DIALOG } from "../../web/common/dialog.js";

afterEach(() => closeAllApps());

const LIBRARY = "hollow-farm";
const AT = `http://localhost:8080/${LIBRARY}/workbench/#settings`;
const GROUP_TITLES = { clip: "The photo model", "face-model": "The face model", library: "Library folders",
                       suggest: "Suggest", renaming: "Smart Rename", audit: "Write audit" };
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
                          value: key in values ? values[key] : declared.default });
  }
  return { library: LIBRARY, stamped: true, groups };
}

const DECLARED = Object.keys(PUBLISHED_RULES.kinds).filter(onThePage).map((k) => k.slice(8));
const SAVED = { success: true, changed: 1, settings: ["candidates.tags"], locked: false, change: 7 };

/** The Settings page of LIBRARY; `saved` answers a POST, `read` a GET (a function of the reads so far). */
async function settingsPage(t, { saved = SAVED, read = () => settingsAnswer(), url = AT, apps = {} } = {}) {
  let reads = 0;
  const server = new FakeServer()
    .on("/api/apps", { this: "tuner", apps })
    .on("/api/databases", { databases: [LIBRARY, "cedar-yard"] })
    .on("/api/server", { version: "20261208-101500-abc1234" })
    .on("/api/settings", (u, body) => (body ? (typeof saved === "function" ? saved() : saved) : read(reads++)));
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
  test("made from the declarations, in their groups, with the library's values; This browser on top; About", async (t) => {
    const { document, field, page } = await settingsPage(t);
    assert.equal(document.title, "TagPup - Settings");
    assert.deepEqual([...page().querySelectorAll("[data-setting]")].map((i) => i.dataset.setting), DECLARED);
    assert.equal(DECLARED.length, 11, "the 14 settings but Hidden from Today's 3");
    assert.deepEqual([...page().querySelectorAll("h3")].map((h) => h.textContent),
                     ["This browser", "The photo model", "The face model", "Library folders", "Suggest", "Smart Rename",
                      "Write audit", "Folders", "Elsewhere", "About"]);
    assert.equal(field("model.name").value, "ViT-SO400M-14-SigLIP2");
    assert.equal(field("model.preserve_full_frame").checked, true);
    assert.equal(document.querySelector(".settings-version").textContent, "TagPup 20261208-101500-abc1234");
    assert.deepEqual([...document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["settings"]);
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

  test("an address with no view shows Settings, its hash given, and the rail marks it", async (t) => {
    const { window, document } = await settingsPage(t, { url: `http://localhost:8080/${LIBRARY}/workbench/` });
    assert.equal(window.location.hash, "#settings");
    assert.ok(document.querySelector(".settings-page"));
    assert.deepEqual([...document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["settings"]);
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

  test("the face model is the rules' one choice; the folders are one a line and a whole drive is refused", async (t) => {
    const { window, document, field, save, changeButton, type } = await settingsPage(t);
    const declared = PUBLISHED_RULES.kinds["setting faces.model"];
    assert.deepEqual([...field("faces.model").options].map((o) => o.value), declared.rules.find((r) => r.choices).choices);
    click(window, changeButton("face-model"));
    assert.ok(!field("faces.model").disabled);
    type("library.roots", "D:/Photos\nE:/");
    assert.equal(field("library.roots").tagName, "TEXTAREA");
    assert.ok(save().disabled);
    const problem = document.querySelector('.settings-row[data-key="library.roots"] .validation-error');
    assert.equal(problem.textContent, "A whole drive cannot be one of the library's folders: name a folder on it, as in D:/Photos.");
    type("library.roots", "D:/Photos\nE:/Pictures");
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
    const ctx = await settingsPage(t, { apps: { tagpup: `http://localhost:8080/${LIBRARY}/` } });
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

  test("switching library asks once: Stay keeps the change, Discard goes to that library's Settings", async (t) => {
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
    assert.equal(libraryAddress("cedar-yard"), "/cedar-yard/workbench/#settings");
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
    click(window, ctx.document.querySelector('.rail [data-rail="status"]'));
    await flush(window, 4);
    assert.match(ctx.question().textContent, /going to Status/);
    await ctx.choose("stay");
    window.location.hash = "#elsewhere";
    await flush(window, 4);
    assert.ok(ctx.question(), "a change of the hash asked nothing");
    await ctx.choose("stay");
    assert.equal(window.location.hash, "#settings");
    assert.equal(ctx.field("candidates.tags").value, "Barn");
    assert.deepEqual([...ctx.document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["settings"]);
    assert.equal(ctx.navigations(), 0);
  });

  test("a rail click asked, then Back: one question, the last way out wins, and the pill still goes after", async (t) => {
    for (const choice of ["discard", "save"]) {
      const ctx = await settingsPage(t);
      const { window } = ctx;
      ctx.type("candidates.tags", "Barn");
      click(window, ctx.document.querySelector('.rail [data-rail="status"]'));
      await flush(window, 4);
      window.location.hash = "#elsewhere";
      await flush(window, 4);
      assert.equal(ctx.document.querySelectorAll(".settings-leave-modal").length, 1, `${choice}: asked twice`);
      await ctx.choose(choice);
      assert.equal(ctx.navigations(), 0, `${choice}: went to Status, not Back's view`);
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

describe("from the other pages", () => {
  for (const app of ["tagpup", "tagtuner"]) {
    test(`${app}: the rail's foot goes to this library's Settings page`, async (t) => {
      const server = new FakeServer().on("/api/apps", { this: "tagpup", apps: {} })
        .on("/api/databases", { databases: [LIBRARY] }).on("/api/tags", []).on("/api/people", [])
        .on("/api/taxonomy/tree", []).on("/api/photos", []).on("/api/people-with-counts", []);
      const ctx = await loadApp(app, { t, url: `http://localhost:8090/${LIBRARY}/`, server });
      await flush(ctx.window, 6);
      const entry = ctx.document.querySelector('.rail [data-rail="settings"]');
      assert.equal(entry.getAttribute("href"), `/${LIBRARY}/workbench/#settings`);
      assert.ok(entry.classList.contains("rail-foot"));
      click(ctx.window, ctx.document.querySelector('.rail [data-rail="settings"]'));
      await flush(ctx.window, 4);
      assert.deepEqual([...ctx.document.querySelectorAll(".rail .going")].map((a) => a.dataset.rail), ["settings"]);
      assert.equal(ctx.document.getElementById("settings-modal"), null, "a dialog opened");
    });
  }

  test("Status goes to the Settings of the library this browser opened last, and with none to the page that asks for one", async (t) => {
    const server = new FakeServer().on("/api/apps", { this: "tagpup", apps: {} });
    const before = (window) => window.localStorage.setItem("tagpup.library", LIBRARY);
    const ctx = await loadApp("activity", { t, url: "http://localhost:8090/activity/", server, before });
    await flush(ctx.window, 4);
    assert.equal(ctx.document.querySelector('.rail [data-rail="settings"]').getAttribute("href"), `/${LIBRARY}/workbench/#settings`);
    const none = await loadApp("activity", { t, url: "http://localhost:8090/activity/", server: new FakeServer() });
    await flush(none.window, 4);
    const entry = none.document.querySelector('.rail [data-rail="settings"]');
    // The address naming no library, which the server sends to the page that chooses one (workbench_routes.py).
    assert.equal(entry.getAttribute("href"), "/workbench/#settings");
    assert.equal(entry.getAttribute("aria-disabled"), null);
  });
});

describe("the library's folders", () => {
  test("Manage folders... opens its dialog over the page", async (t) => {
    const ctx = await settingsPage(t);
    ctx.server.on("/api/roots", { roots: [] }).on("/api/folder/indexed", { folders: [] });
    const button = (text) => [...ctx.document.querySelectorAll(".settings-folders button")].find((b) => b.textContent === text);
    click(ctx.window, button("Manage folders..."));
    await flush(ctx.window, 4);
    assert.ok(!ctx.document.getElementById("folder-manager-modal").classList.contains("hidden"));
  });
});
