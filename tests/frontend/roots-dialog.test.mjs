/**
 * The Roots dialog, from the library's Settings page, over either page as well (web/common/roots-dialog.js; docs/ARCHITECTURE.md, "Roots and machines";
 * docs/plans/set-roots-for-a-library.md).
 *
 * A row for each root of the library with where this computer keeps it and which place writes go to;
 * Change location (a place named or browsed to, checked first, then confirmed -- once); Remove (what it converts back,
 * then confirmed -- once); and setting a root, the empty state's form (a name and a folder, what it converts, then
 * confirmed -- once), the server's sentence shown for each refusal and nothing of a dialog closed meanwhile. Plain
 * sentences for each refusal. The Verify buttons and Change back are gone (2026-10-11). And a library whose root this
 * computer does not place shows a banner, from any request the server answers 409 for that reason.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { loadApp, FakeServer, flush, click, closeAllApps } from "./harness.mjs";
import { OPEN_DIALOG } from "../../web/common/dialog.js";

afterEach(() => closeAllApps());

const LIBRARY = "photo_index";
const OLD = "D:/Photos";
const NEW = "//photoserver/Pictures/Pictures";
const SHARE = "\\\\photoserver\\Pictures\\Pictures";

const VERIFY = {
  root: "pictures", location: OLD, reachable: true, state: "ok", message: "", rows: 68466,
  checked: 2000, matches: 1998, differs: 2, missing: 0, unreadable: 0, folders: 412,
  outside_rows: 0, outside: [], native_inside: 0, poor: false, poor_why: [],
  summary: "Looked at a sample of 2000 of 68466 rows covering 412 folder(s): 1998 match, 2 differ (changed since indexed; sync settles them), 0 are missing.",
};

function entry(overrides = {}) {
  return {
    name: "pictures", address: SHARE, added: "2026-10-02 09:00:00", places: [OLD], active: OLD, previous: null,
    writes_to: `Tags and renames are written to files at ${OLD}.`, mapped: true, rows: 68466,
    // The server's own field: where files are written, the first place of the map, which is the active one.
    writes_to_place: overrides.active === undefined ? OLD : overrides.active, ...overrides,
  };
}

// What /api/roots says the server cannot see of what runs (tagpup.services.roots_location.SEES_ONLY_ITS_OWN).
const SEES_ONLY_ITS_OWN = "Only this server's runs and the jobs the library records are seen: before changing a "
  + "root, stop any index, Suggest or sync you started from the command line.";

function listing(roots, extra = {}) {
  return { library: LIBRARY, map: "C:/TagPup/machine_roots.json", problem: null, busy: [],
           sees_only_its_own: SEES_ONLY_ITS_OWN, roots, ...extra };
}

async function tuner(t, { roots = [entry()], server = new FakeServer(), extra = {} } = {}) {
  server
    .on("/api/apps", { this: "tuner", apps: {} })
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: [LIBRARY] })
    .on("/api/people-with-counts", [])
    .on("/api/people", [])
    .on("/api/photos", [])
    .on("/api/sync", { library: LIBRARY, last_in_step: null, last_run: null });
  if (roots) server.on("/api/roots", listing(roots, extra));
  const ctx = await loadApp("workbench", { t, url: SETTINGS, server: onSettings(server) });
  await flush(ctx.window, 6);
  ctx.server = server;
  ctx.posted = (path) => server.calls.filter((c) => c.url.includes(path) && c.method === "POST").map((c) => c.body);
  return ctx;
}

async function tagpup(t, { roots = [], server = new FakeServer(), extra = {} } = {}) {
  if (roots) server.on("/api/roots", listing(roots, extra));
  const ctx = await loadApp("workbench", { t, url: SETTINGS, server: onSettings(server) });
  await flush(ctx.window, 6);
  ctx.server = server;
  ctx.posted = (path) => server.calls.filter((c) => c.url.includes(path) && c.method === "POST").map((c) => c.body);
  return ctx;
}

/** The library's Settings page, whose Folders section opens Roots (both apps serve it alike). */
const SETTINGS = `http://localhost:8080/${LIBRARY}/workbench/#settings`;

function onSettings(server) {
  return server.on("/api/apps", { this: "tuner", apps: {} }).on("/api/databases", { databases: [LIBRARY] })
    .on("/api/server", { version: null }).on("/api/settings", { library: LIBRARY, stamped: true, groups: [] });
}

async function openOver(ctx) {
  const { window, document } = ctx;
  click(window, [...document.querySelectorAll(".settings-folders button")].find((b) => b.textContent === "Roots..."));
  await flush(window, 6);
  return document.getElementById("roots-modal");
}

const text = (element) => element.textContent.replace(/\s+/g, " ").trim();

describe("the Roots dialog", () => {
  test("opened, a root says where it is kept and where writes go", async (t) => {
    const ctx = await tuner(t);
    const dialog = await openOver(ctx);
    assert.ok(dialog && !dialog.classList.contains("hidden"));
    assert.ok(dialog.matches(OPEN_DIALOG), "the page's shortcuts would act behind it");
    const row = dialog.querySelector('.roots-root[data-root="pictures"]');
    assert.match(text(row), /pictures/);
    assert.match(text(row.querySelector(".roots-rows")), /68,466 photos/);
    assert.equal(text(row.querySelector(".roots-place")), `Kept at ${OLD}`);
    assert.equal(text(row.querySelector(".roots-writes")), `Tags and renames are written to files at ${OLD}.`);
    assert.equal(row.querySelector(".roots-last"), null, "no Verify, so no last check");
    assert.equal(row.querySelector(".roots-verify"), null);
    assert.equal(row.querySelector(".roots-back"), null, "Change back is gone");
  });

  test("it carries no line about other programs scanning the files, and asks nothing about them", async (t) => {
    const ctx = await tuner(t);
    const dialog = await openOver(ctx);
    assert.equal(dialog.querySelector(".file-access-note"), null);
    assert.equal(dialog.querySelector('a[href*="file-access"]'), null);
    assert.equal(ctx.server.calls.filter((c) => c.url.includes("file-access")).length, 0);
  });

  test("after a Change location the root names its place once, the earlier place stays in the open, the rest is folded (#915)", async (t) => {
    // The shape the server makes after a move: the new place first, the old kept, writes to the first.
    const ctx = await tuner(t, { roots: [entry({ places: [NEW, OLD], active: NEW, previous: OLD,
      writes_to: `Tags and renames are written to files at ${NEW}.` })] });
    const row = (await openOver(ctx)).querySelector(".roots-root");
    const more = row.querySelector("details.roots-more");
    assert.ok(more, "where files are written is folded away");
    assert.equal(more.hasAttribute("open"), false, "closed while the writes go where the root is kept");
    assert.ok(more.querySelector(".roots-writes"));
    const previous = row.querySelector(".roots-previous");
    assert.ok(previous && !previous.closest("details"), "the separate-copy sentence is not folded away");
    assert.match(text(previous), /separate copy.*Moving again forgets it/);
    const open = [...row.children].filter((child) => child !== more).map(text).join(" ");
    assert.equal(open.split(NEW).length - 1, 1, "the place is named once outside the fold");
    assert.equal(open.includes("Tags and renames"), false);
  });

  test("the fold compares the server's two places as paths, not as text", async (t) => {
    const ctx = await tuner(t, { roots: [entry({ writes_to_place: "d:\\photos\\" })] });
    const more = (await openOver(ctx)).querySelector(".roots-root details.roots-more");
    assert.equal(more.hasAttribute("open"), false, "the same folder in another spelling is the same place");
  });

  test("the fold opens when the server says files are written elsewhere than the root is kept", async (t) => {
    const ctx = await tuner(t, { roots: [entry({ writes_to_place: NEW,
      writes_to: `Tags and renames are written to files at ${NEW}.` })] });
    const more = (await openOver(ctx)).querySelector(".roots-root details.roots-more");
    assert.equal(more.hasAttribute("open"), true);
    assert.match(text(more.querySelector("summary")), /elsewhere/);
  });

  test("the dialog gives way on a narrow window", async () => {
    const css = readFileSync(new URL("../../web/common/roots-dialog.css", import.meta.url), "utf8");
    assert.match(css, /@media \(max-width: 600px\) \{[^@]*\.roots-title \{ flex-wrap: wrap/);
  });

  test("a root with an earlier place says it is a separate copy", async (t) => {
    const ctx = await tuner(t, { roots: [entry({ places: [NEW, OLD], active: NEW, previous: OLD,
      writes_to: `Tags and renames are written to files at ${NEW}.` })] });
    const dialog = await openOver(ctx);
    const row = dialog.querySelector(".roots-root");
    assert.match(text(row.querySelector(".roots-previous")), new RegExp(`Before that: ${OLD}.*separate copy`));
  });

  test("a root another library uses too says that moving it moves it for them", async (t) => {
    const ctx = await tuner(t, { roots: [entry({ shared_with: ["ridge-track"] })] });
    const row = (await openOver(ctx)).querySelector(".roots-root");
    assert.equal(text(row.querySelector(".roots-shared")), "ridge-track also uses this root: moving it moves it for them too.");
  });

  test("a library with no roots says so, and offers the form that sets one", async (t) => {
    const ctx = await tuner(t, { roots: [] });
    const dialog = await openOver(ctx);
    assert.match(text(dialog.querySelector(".roots-empty")), /has no root: it holds each photo by its path/);
    assert.equal(dialog.querySelectorAll(".roots-root").length, 0);
    assert.ok(dialog.querySelector(".roots-add .roots-add-name"));
    assert.equal(dialog.querySelector(".roots-add").closest("details"), null, "the empty state is the form, not a fold");
  });

  test("a root this computer does not place offers Change location", async (t) => {
    const ctx = await tuner(t, { roots: [entry({ places: [], active: null, mapped: false, writes_to: null, rows: null })] });
    const row = (await openOver(ctx)).querySelector(".roots-root");
    assert.match(text(row.querySelector(".roots-place")), /does not place this root yet/);
    assert.equal(row.querySelector(".roots-move").disabled, false);
  });

  test("a map that cannot be read is a sentence above the roots, not a traceback", async (t) => {
    const ctx = await tuner(t, { extra: { problem: "C:/TagPup/machine_roots.json: it holds an object with version and roots" } });
    const dialog = await openOver(ctx);
    assert.match(text(dialog.querySelector(".validation-error")), /machine_roots\.json/);
    assert.ok(dialog.querySelector(".roots-root"));
  });
});

describe("what the owner is told before a move (#467, #472)", () => {
  test("the panel says what the server cannot see, and that only two places are kept", async (t) => {
    const ctx = await tuner(t);
    const dialog = await openOver(ctx);
    click(ctx.window, dialog.querySelector(".roots-move"));
    const note = text(dialog.querySelector(".roots-root .roots-note"));
    assert.match(note, /Only this server's runs and the jobs the library records are seen/);
    assert.match(note, /stop any index, Suggest or sync you started from the command line/);
    assert.match(note, /Only the current and the previous place are kept/);
  });

  test("a root with an earlier place says moving again forgets it", async (t) => {
    const ctx = await tuner(t, { roots: [entry({ places: [NEW, OLD], active: NEW, previous: OLD })] });
    const row = (await openOver(ctx)).querySelector(".roots-root");
    assert.match(text(row.querySelector(".roots-previous")), /Moving again forgets it/);
  });
});

describe("Change location", () => {
  async function panelOn(t, options = {}) {
    const ctx = await tuner(t, options);
    const dialog = await openOver(ctx);
    click(ctx.window, dialog.querySelector(".roots-move"));
    const type = (value) => {
      const input = dialog.querySelector(".roots-location");
      input.value = value;
      input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    };
    return { ctx, dialog, type };
  }

  const GOOD = { success: true, dry_run: true, changed: 0, root: "pictures", location: NEW,
    verify: { ...VERIFY, location: NEW, summary: "Looked at a sample of 2000 of 68466 rows covering 412 folder(s): 2000 match, 0 differ, 0 are missing." },
    writes_to: `Tags and renames are written to files at ${NEW}.` };

  test("a place is checked first, with what it holds, and nothing is changed by it", async (t) => {
    const { ctx, dialog, type } = await panelOn(t);
    ctx.server.first("/api/roots/change-location", GOOD);
    assert.ok(dialog.querySelector(".roots-confirm").disabled, "nothing to confirm before a check");
    type(NEW);
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 6);
    assert.deepEqual(ctx.posted("/api/roots/change-location"), [{ root: "pictures", dry_run: true, from: OLD, location: NEW }]);
    const shown = text(dialog.querySelector(".roots-check"));
    assert.match(shown, /2000 match, 0 differ, 0 are missing/);
    assert.match(shown, new RegExp(`Tags and renames are written to files at ${NEW.replace(/[/.]/g, "\\$&")}`));
    assert.match(shown, /no photo file, no row/);
    assert.equal(dialog.querySelector(".roots-confirm").disabled, false);
  });

  test("the folder picker fills the place in", async (t) => {
    const { ctx, dialog } = await panelOn(t);
    ctx.server.first("/api/browse-folder", { path: "E:/Photos" });
    click(ctx.window, dialog.querySelector(".roots-browse"));
    await flush(ctx.window, 4);
    assert.equal(dialog.querySelector(".roots-location").value, "E:/Photos");
    assert.deepEqual(ctx.server.calls.filter((c) => c.url.includes("/api/browse-folder")).map((c) => c.method), ["POST"], "the folder dialog is asked for by a POST: a GET of it could be embedded by any page (#4294)");
  });

  test("naming nothing is told to name something, and asks the server nothing", async (t) => {
    const { ctx, dialog } = await panelOn(t);
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 4);
    assert.match(text(dialog.querySelector(".roots-check")), /Name the folder first/);
    assert.deepEqual(ctx.posted("/api/roots/change-location"), []);
  });

  test("Move is a second press, and a double click makes one change", async (t) => {
    const { ctx, dialog, type } = await panelOn(t);
    let changes = 0;
    ctx.server.first("/api/roots", listing([entry({ places: [NEW, OLD], active: NEW, previous: OLD,
      writes_to: `Tags and renames are written to files at ${NEW}.` })]));
    ctx.server.routes.unshift({ match: "/api/roots/change-location", status: 200, headers: {}, body: (url) => {
      const asked = ctx.server.calls[ctx.server.calls.length - 1].body;
      if (asked.dry_run) return GOOD;
      changes += 1;
      return { ...GOOD, dry_run: false, changed: 1, message: `moved root pictures to ${NEW} (was ${OLD})` };
    } });
    type(NEW);
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 6);
    const confirm = dialog.querySelector(".roots-confirm");
    click(ctx.window, confirm);
    click(ctx.window, confirm);
    click(ctx.window, confirm);
    await flush(ctx.window, 8);
    assert.equal(changes, 1, "a double click changed it more than once");
    assert.equal(ctx.posted("/api/roots/change-location").filter((b) => b.dry_run === false).length, 1);
    assert.deepEqual(ctx.posted("/api/roots/change-location").find((b) => b.dry_run === false),
      { root: "pictures", dry_run: false, from: OLD, location: NEW });
    const row = dialog.querySelector(".roots-root");
    assert.equal(text(row.querySelector(".roots-place")), `Kept at ${NEW}`);
    assert.match(text(row.querySelector(".roots-writes")), /written to files at \/\/photoserver/);
    assert.match(dialog.querySelector(".roots-status").textContent, /moved root pictures to/);
  });

  test("typing another place after a check asks for a new check", async (t) => {
    const { ctx, dialog, type } = await panelOn(t);
    ctx.server.first("/api/roots/change-location", GOOD);
    type(NEW);
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 6);
    assert.equal(dialog.querySelector(".roots-confirm").disabled, false);
    type("E:/Elsewhere");
    assert.ok(dialog.querySelector(".roots-confirm").disabled);
    assert.equal(text(dialog.querySelector(".roots-check")), "");
  });

  test("a poor result is shown with why, and moving it needs the person to say they mean it", async (t) => {
    const { ctx, dialog, type } = await panelOn(t);
    const why = "1500 of the 2000 rows looked at (75%) are not there: this looks like another folder, or another copy.";
    ctx.server.routes.unshift({ match: "/api/roots/change-location", status: 400, headers: {}, body: () => {
      const asked = ctx.server.calls[ctx.server.calls.length - 1].body;
      if (asked.dry_run || !asked.override) {
        return { success: false, error: `Not changed: ${why} Say override to change it anyway.`, would_refuse: why,
          verify: { ...VERIFY, poor: true, poor_why: [why], summary: "Looked at a sample ... 500 match, 0 differ, 1500 are missing." } };
      }
      return { ...GOOD, dry_run: false, changed: 1, message: "moved root pictures" };
    } });
    type("D:/Other");
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 6);
    assert.match(text(dialog.querySelector(".roots-check")), /another folder, or another copy/);
    const confirm = dialog.querySelector(".roots-confirm");
    const label = dialog.querySelector(".roots-override");
    assert.ok(!label.classList.contains("hidden"));
    assert.ok(confirm.disabled, "a poor place is not moved to by pressing Move");
    const box = label.querySelector("input");
    box.checked = true;
    box.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    assert.equal(confirm.disabled, false);
    click(ctx.window, confirm);
    await flush(ctx.window, 8);
    assert.equal(ctx.posted("/api/roots/change-location").pop().override, true);
  });

  test("a place that is refused is shown with its sentence", async (t) => {
    const { ctx, dialog, type } = await panelOn(t);
    const why = "30 of the 40 rows looked at (75%) are not there: this looks like another folder, or another copy.";
    ctx.server.routes.unshift({ match: "/api/roots/change-location", status: 400, headers: {}, body: () => ({
      success: false, error: `Not changed: ${why} Say override to change it anyway.`, would_refuse: why,
      verify: { ...VERIFY, poor: true, poor_why: [why] } }) });
    type("D:/Other");
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 6);
    const shown = text(dialog.querySelector(".roots-check"));
    assert.match(shown, /another folder, or another copy/);
    assert.ok(!dialog.querySelector(".roots-override").classList.contains("hidden"));
  });

  test("a refusal at confirm -- a run under way, the map moved by another tab -- is its sentence, and it can be tried again", async (t) => {
    const { ctx, dialog, type } = await panelOn(t);
    let answers = 0;
    ctx.server.routes.unshift({ match: "/api/roots/change-location", status: 200, headers: {}, body: () => {
      const asked = ctx.server.calls[ctx.server.calls.length - 1].body;
      if (asked.dry_run) return GOOD;
      answers += 1;
      return { success: false, error: "Not changed: an index run is running or queued. Wait for it to finish or cancel it, then try again." };
    } });
    type(NEW);
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 6);
    click(ctx.window, dialog.querySelector(".roots-confirm"));
    await flush(ctx.window, 6);
    assert.match(text(dialog.querySelector(".roots-check")), /an index run is running or queued/);
    assert.equal(dialog.querySelector(".roots-confirm").disabled, false, "it can be pressed again once the run is done");
    click(ctx.window, dialog.querySelector(".roots-confirm"));
    await flush(ctx.window, 6);
    assert.equal(answers, 2);
  });

  test("a refused dry run is a sentence, and nothing can be confirmed", async (t) => {
    const { ctx, dialog, type } = await panelOn(t);
    ctx.server.first("/api/roots/change-location", { success: false, error: "Not changed. This location cannot be reached: the drive Q: is not there -- not connected, or no such drive. Nothing is counted as missing." }, { status: 400 });
    type("Q:/Photos");
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 6);
    assert.match(text(dialog.querySelector(".roots-check")), /cannot be reached/);
    assert.ok(dialog.querySelector(".roots-confirm").disabled);
    assert.ok(dialog.querySelector(".roots-override").classList.contains("hidden"), "an unreachable place is not for override");
  });

  test("a place the root is at already says so", async (t) => {
    const { ctx, dialog, type } = await panelOn(t);
    ctx.server.first("/api/roots/change-location", { success: true, unchanged: true, message: `pictures is at ${OLD} already; nothing to change.`, changed: 0 });
    type(OLD.toUpperCase());
    click(ctx.window, dialog.querySelector(".roots-look"));
    await flush(ctx.window, 6);
    assert.match(text(dialog.querySelector(".roots-check")), /already; nothing to change/);
    assert.ok(dialog.querySelector(".roots-confirm").disabled);
  });
});

describe("setting a root and removing one, on both pages", () => {
  const PLACE = "D:/Photos/Pictures";
  const WOULD = { success: true, dry_run: true, changed: 0, root: "pictures", location: PLACE, ignored: 2,
    converted: { "photos.path": 20, "change_files.path": 3, "added_folders.path": 0 }, rows: { photos: 20 }, settings: [] };

  /** The add form, its boxes filled. */
  function fill(ctx, dialog, name, folder) {
    for (const [selector, value] of [[".roots-add-name", name], [".roots-add-folder", folder]]) {
      const box = dialog.querySelector(selector);
      box.value = value;
      box.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    }
  }

  for (const [app, load] of [["tagpup", tagpup], ["tagtuner", tuner]]) {
    test(`${app}: the empty state sets a root -- checked first with the server's counts, then set once, the roots read again`, async (t) => {
      const ctx = await load(t, { roots: [] });
      let applied = 0;
      ctx.server.routes.unshift({ match: "/api/roots/add", status: 200, headers: {}, body: () => {
        const asked = ctx.server.calls[ctx.server.calls.length - 1].body;
        if (asked.dry_run) return WOULD;
        applied += 1;
        ctx.server.first("/api/roots", listing([entry()]));
        return { ...WOULD, dry_run: false, changed: 20, change: 7 };
      } });
      const dialog = await openOver(ctx);
      const confirm = dialog.querySelector(".roots-add-confirm");
      assert.ok(confirm.disabled, "nothing to set before a check");
      fill(ctx, dialog, "pictures", PLACE);
      click(ctx.window, dialog.querySelector(".roots-add-check"));
      await flush(ctx.window, 6);
      assert.deepEqual(ctx.posted("/api/roots/add"), [{ root: "pictures", location: PLACE, dry_run: true }]);
      const shown = text(dialog.querySelector(".roots-add .roots-check"));
      assert.match(shown, /photos\.path 20, change_files\.path 3\./);
      assert.doesNotMatch(shown, /added_folders/, "a column it does not change is not listed");
      assert.match(shown, /ignored until added: 2/);
      click(ctx.window, confirm);
      click(ctx.window, confirm);
      click(ctx.window, confirm);
      await flush(ctx.window, 8);
      assert.equal(applied, 1, "a double click set it more than once");
      assert.ok(dialog.querySelector('.roots-root[data-root="pictures"]'), "the roots are read again");
    });
  }

  test("a refused set is the server's sentence, and it can be pressed again", async (t) => {
    const ctx = await tagpup(t);
    const why = "Not changed: the index job is running. Wait for it to finish or cancel it, then try again.";
    let applies = 0;
    ctx.server.routes.unshift({ match: "/api/roots/add", status: 200, headers: {}, body: () => {
      const asked = ctx.server.calls[ctx.server.calls.length - 1].body;
      if (asked.dry_run) return WOULD;
      applies += 1;
      return { success: false, error: why };
    } });
    const dialog = await openOver(ctx);
    fill(ctx, dialog, "pictures", PLACE);
    click(ctx.window, dialog.querySelector(".roots-add-check"));
    await flush(ctx.window, 6);
    click(ctx.window, dialog.querySelector(".roots-add-confirm"));
    await flush(ctx.window, 6);
    assert.equal(text(dialog.querySelector(".roots-add .roots-check")), why);
    assert.equal(dialog.querySelector(".roots-add-confirm").disabled, false);
    click(ctx.window, dialog.querySelector(".roots-add-confirm"));
    await flush(ctx.window, 6);
    assert.equal(applies, 2);
  });

  test("a refused check -- a share that does not answer -- is its sentence, nothing to confirm; the page has no rule of its own", async (t) => {
    const ctx = await tagpup(t);
    const away = "The network share D: did not answer: try again when it is on.";
    ctx.server.first("/api/roots/add", { success: false, error: away }, { status: 503 });
    const dialog = await openOver(ctx);
    fill(ctx, dialog, "Not A Name!", PLACE);
    click(ctx.window, dialog.querySelector(".roots-add-check"));
    await flush(ctx.window, 6);
    assert.equal(ctx.posted("/api/roots/add").length, 1, "what was typed is the server's to judge");
    assert.match(text(dialog.querySelector(".roots-add .roots-check")), /did not answer/);
    assert.ok(dialog.querySelector(".roots-add-confirm").disabled);
  });

  test("with roots, setting another is folded beneath them", async (t) => {
    const ctx = await tagpup(t, { roots: [entry()] });
    const dialog = await openOver(ctx);
    const fold = dialog.querySelector("details.roots-another");
    assert.ok(fold && !fold.hasAttribute("open"));
    assert.ok(fold.querySelector(".roots-add-name"));
  });

  test("Remove counts what it converts back first, then removes once", async (t) => {
    const ctx = await tagpup(t, { roots: [entry()] });
    let removed = 0;
    ctx.server.routes.unshift({ match: "/api/roots/remove", status: 200, headers: {}, body: () => {
      const asked = ctx.server.calls[ctx.server.calls.length - 1].body;
      if (asked.dry_run) return { ...WOULD, ignored: undefined };
      removed += 1;
      ctx.server.first("/api/roots", listing([]));
      return { ...WOULD, dry_run: false, changed: 20 };
    } });
    const dialog = await openOver(ctx);
    click(ctx.window, dialog.querySelector(".roots-remove"));
    await flush(ctx.window, 6);
    assert.deepEqual(ctx.posted("/api/roots/remove"), [{ root: "pictures", dry_run: true }]);
    assert.match(text(dialog.querySelector(".roots-root .roots-check")), /photos\.path 20/);
    const confirm = dialog.querySelector(".roots-remove-confirm");
    click(ctx.window, confirm);
    click(ctx.window, confirm);
    await flush(ctx.window, 8);
    assert.equal(removed, 1);
    assert.ok(dialog.querySelector(".roots-empty"), "the roots are read again");
  });

  test("a check's answer for what was typed before an edit enables nothing: the edited root is checked again", async (t) => {
    const ctx = await tagpup(t);
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    ctx.server.first("/api/roots/add", () => held);
    const dialog = await openOver(ctx);
    fill(ctx, dialog, "pictures", PLACE);
    click(ctx.window, dialog.querySelector(".roots-add-check"));
    await flush(ctx.window, 2);
    fill(ctx, dialog, "parkrun", PLACE);   // edited while the check of "pictures" is on its way
    release(WOULD);
    await flush(ctx.window, 6);
    assert.ok(dialog.querySelector(".roots-add-confirm").disabled, "Set the root would send what was never checked");
    assert.doesNotMatch(text(dialog.querySelector(".roots-add .roots-check")), /photos\.path/);
  });

  test("a check is asked once however often it is pressed, and closing the dialog lets it go", async (t) => {
    const ctx = await tagpup(t, { roots: [entry()] });
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    ctx.server.first("/api/roots/remove", () => held);
    ctx.server.first("/api/roots/add", () => held);
    const dialog = await openOver(ctx);
    click(ctx.window, dialog.querySelector(".roots-remove"));
    click(ctx.window, dialog.querySelector(".roots-remove"));
    fill(ctx, dialog, "parkrun", PLACE);
    click(ctx.window, dialog.querySelector(".roots-add-check"));
    await flush(ctx.window, 4);
    assert.equal(ctx.posted("/api/roots/remove").length, 1, "a second press asked a second count");
    assert.equal(ctx.posted("/api/roots/add").length, 0, "two counts at once");
    click(ctx.window, dialog.querySelector(".roots-footer button"));
    await flush(ctx.window);
    release({ ...WOULD, ignored: undefined });
    await openOver(ctx);
    click(ctx.window, dialog.querySelector(".roots-remove"));
    await flush(ctx.window, 6);
    assert.equal(ctx.posted("/api/roots/remove").length, 2, "the closed dialog's check still held the next one back");
  });

  test("a reply that comes after the dialog was closed and opened again paints nothing", async (t) => {
    const ctx = await tagpup(t, { roots: null });
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    let asked = 0;
    ctx.server.on("/api/roots", () => (asked++ === 0 ? held : listing([])));
    const dialog = await openOver(ctx);
    click(ctx.window, dialog.querySelector(".roots-footer button"));
    await flush(ctx.window);
    await openOver(ctx);
    assert.ok(dialog.querySelector(".roots-empty"));
    release(listing([entry({ name: "harbour" })]));
    await flush(ctx.window, 6);
    assert.equal(dialog.querySelector('.roots-root[data-root="harbour"]'), null, "the first opening's reply was painted");
  });
});

describe("a page holding an old place's paths (#492)", () => {
  const reloads = (ctx) => ctx.consoleErrors.filter((e) => /navigation/i.test(String(e && e.message || e))).length;

  async function movedPage(t, app, { recent = false } = {}) {
    const server = new FakeServer()
      .on("/api/apps", { this: app === "tagpup" ? "tagpup" : "tuner", apps: {} })
      .on("/api/databases", { databases: [LIBRARY] })
      .on(app === "tagpup" ? "/api/taxonomy/tree" : "/api/photos", [], { headers: { "X-TagPup-Roots-Moved": "pictures" } });
    const ctx = await loadApp(app, { t, url: `http://localhost:8080/${LIBRARY}/`, server,
      before: (window) => { if (recent) window.sessionStorage.setItem("tagpup-roots-reload", String(Date.now())); } });
    await flush(ctx.window, 8);
    return ctx;
  }

  for (const app of ["tagtuner", "tagpup"]) {
    test(`${app} says the place changed and reloads once`, async (t) => {
      const ctx = await movedPage(t, app);
      const banner = ctx.document.getElementById("roots-banner");
      assert.ok(!banner.classList.contains("hidden"));
      assert.match(text(banner), /The place of root pictures changed since this page loaded; reloading/);
      assert.doesNotMatch(text(banner), /does not know where this library keeps/);
      assert.equal(reloads(ctx), 1);
      assert.ok(Number(ctx.window.sessionStorage.getItem("tagpup-roots-reload")) > 0);
    });
  }

  test("a reload within 30 s of the last one is not made, and the banner still says why", async (t) => {
    const ctx = await movedPage(t, "tagtuner", { recent: true });
    assert.equal(reloads(ctx), 0, "a page that cannot converge reloaded again");
    assert.match(text(ctx.document.getElementById("roots-banner")), /changed since this page loaded/);
  });
});

describe("a library whose root this computer does not place", () => {
  const MESSAGE = "root 'pictures' has no location on this machine: add it to C:/TagPup/machine_roots.json";

  for (const app of ["tagtuner", "tagpup"]) {
    test(`${app} shows the banner when a request is answered 409 for it, and not before`, async (t) => {
      // What each page asks as it opens: TagPup its tag tree, TagTuner its photos.
      const server = new FakeServer()
        .on("/api/apps", { this: app === "tagpup" ? "tagpup" : "tuner", apps: {} })
        .on(app === "tagpup" ? "/api/taxonomy/tree" : "/api/photos", { success: false, error: MESSAGE, roots_problem: true },
          { status: 409, headers: { "X-TagPup-Roots-Problem": "1" } })
        .on("/api/databases", { databases: [LIBRARY] })
        .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" });
      const ctx = await loadApp(app, { t, url: `http://localhost:8080/${LIBRARY}/`, server });
      await flush(ctx.window, 8);
      const banner = ctx.document.getElementById("roots-banner");
      assert.ok(banner, "the page has a banner");
      assert.ok(!banner.classList.contains("hidden"));
      assert.equal(text(banner.querySelector(".roots-banner-message")), MESSAGE);
    });

    test(`${app}'s banner stays hidden while the server answers`, async (t) => {
      const server = new FakeServer()
        .on("/api/apps", { this: app === "tagpup" ? "tagpup" : "tuner", apps: {} })
        .on("/api/databases", { databases: [LIBRARY] });
      const ctx = await loadApp(app, { t, url: `http://localhost:8080/${LIBRARY}/`, server });
      await flush(ctx.window, 8);
      assert.ok(ctx.document.getElementById("roots-banner").classList.contains("hidden"));
    });
  }
});
