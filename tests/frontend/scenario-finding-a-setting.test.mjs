/**
 * Owner scenario (D21): the admin finds a setting by a word, whichever of Settings' three tabs holds it (web/workbench/
 * settings-rows.js, recording.js, settings-here.js; docs/plans/admin-redesign.md, AR13). Each tab says how many rows it
 * holds and the tab shown keeps those alone; a change typed in a row left out is still in the save bar. "snapshot" is
 * told it is fixed, and where. Everyone's recording is turned off and one person cleared, asked first, a second time
 * nothing removed. What cannot be read is said, never guessed; a browser that keeps nothing draws the tab all the same.
 * In a real browser: tests/test_finding_a_setting_in_a_browser.py. Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, answerDialogs, answer } from "./harness.mjs";

afterEach(() => closeAllApps());

const PAGE = "http://localhost:8090/hollow-farm/workbench/";
const field = (key, label, info) => ({ key, label, info, kind: "setting " + key, type: "text", value: "a", default: "a", at_default: true, locked: false });
const SETTINGS = { library: "hollow-farm", stamped: true, groups: [
  { name: "suggest", title: "Suggest", locked: false, settings: [field("candidates.tags", "Candidate words", "Words offered as tags.")] },
  { name: "audit", title: "Write audit", locked: false, settings: [field("audit.cap_gb", "Audit size", "How much of the disk it may use.")] }] };
const code = (value) => ({ value, set_in: "code" });
const by = (value, name) => ({ value, set_in: "installer", by: name });
const FIXED = { libraries_folder: by("D:/Pictures/data", "TAGPUP_HOME"), local_names: by([], "TAGPUP_ALLOWED_HOSTS"),
  private_names: by(["desk.example"], "TAGPUP_REMOTE_HOSTS"), public_name: by(null, "TAGPUP_PUBLIC_HOST"),
  snapshots_kept: code({ daily: 3, weekly: 1, monthly: 1, "before-restore": 2 }), sign_in_events_days: code(365),
  looked_at_days: code(90), resource_records_days: code(7), job_runs_kept: code(50), run_logs_kept: code(5),
  ceilings: { value: { limits: 9, changed: 1, ignored: [] }, set_in: "ceilings file", by: "D:/Pictures/ceilings.json" } };

async function settle(window) {
  await new Promise((done) => setTimeout(done, 0));
  await flush(window, 8);
}

/** Settings at `tab`; `settings` and `home` answer the two reads, `recorded` the rows a clear finds. */
async function settingsAt(t, tab, { settings = () => SETTINGS, home = () => ({ fixed: FIXED }), recorded = 0, before } = {}) {
  let rows = recorded;
  const server = new FakeServer().on("/api/databases", { databases: ["hollow-farm"] })
    .on("/api/settings", settings).on("/api/activity/home", home)
    .on("/api/usage/recording", (u, body) => (body ? { recording: body.on } : { recording: true, detail_days: 90,
      people: [{ login: "wren", name: "Wren Holloway", status: "" }, { login: "crake", name: null, status: "gone" }] }))
    .on("/api/usage/clear", () => { const cleared = rows; rows = 0; return { cleared, who: "wren" }; });
  const ctx = await loadApp("workbench", { t, url: PAGE + tab, server, before });
  const { window, document } = ctx;
  await settle(window);
  ctx.find = async (words) => {
    const box = document.querySelector('[aria-label="Find a setting"]');
    box.value = words;
    box.dispatchEvent(new window.Event("input", { bubbles: true }));
    await settle(window);
  };
  ctx.go = async (id) => { click(window, document.getElementById("tab-" + id)); await settle(window); };
  ctx.said = () => document.querySelector(".settings-found").textContent.trim();
  ctx.row = (key) => document.querySelector(`.settings-row[data-key="${key}"]`);
  ctx.shown = () => [...document.querySelectorAll(".settings-row")].filter((row) => !row.classList.contains("hidden")).map((row) => row.dataset.key);
  ctx.tabs = () => ["library", "home", "pc"].map((id) => document.querySelector(`#tab-${id} .page-tab-count`)?.textContent ?? "");
  ctx.tick = async (id, on) => {
    const box = document.getElementById(id);
    box.checked = on;
    box.dispatchEvent(new window.Event("change", { bubbles: true }));
    await settle(window);
    return box;
  };
  return ctx;
}

describe("finding a setting", () => {
  test("a word is counted in every tab, its rows alone shown, and followed to the tab that holds it", async (t) => {
    const ctx = await settingsAt(t, "#admin/settings/library");
    assert.deepEqual(ctx.tabs(), ["", "", ""], "nothing typed: no count");
    await ctx.find("snapshot");
    assert.deepEqual(ctx.tabs(), ["0", "0", "1"]);
    assert.equal(ctx.said(), "\u201csnapshot\u201d: This library 0, Everyone 0, This PC and this browser 1.");
    assert.deepEqual(ctx.shown(), []);
    await ctx.go("pc");
    assert.deepEqual(ctx.shown(), ["snapshots_kept"], "the word is kept, its row alone shown");
    assert.match(ctx.row("snapshots_kept").textContent, /Locked.*3 daily, 1 weekly, 1 monthly, 2 from before a restore.*Fixed in the code/);
    assert.equal(ctx.row("snapshots_kept").querySelector("input, button, select"), null, "no control");
    assert.ok(ctx.document.querySelector('[data-group="browser"]').classList.contains("hidden"), "a group with no row left");
    await ctx.find("");
    assert.equal(ctx.shown().length, 14);
    assert.match(ctx.row("libraries_folder").textContent, /D:\/Pictures\/data.*Set by the installer \(TAGPUP_HOME\)/);
    assert.match(ctx.row("ceilings").textContent, /9 limits, 1 changed in the file\..*D:\/Pictures\/ceilings.json/);
  });

  test("a row holding a change not saved stays in sight whatever is searched, and in the save bar", async (t) => {
    const ctx = await settingsAt(t, "#admin/settings/library");
    const input = ctx.document.querySelector('[data-setting="audit.cap_gb"]');
    input.value = "75";
    input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    await ctx.find("candidate");
    assert.deepEqual(ctx.shown(), ["candidates.tags", "audit.cap_gb"], "a row holding a change not saved is never hidden by the search");
    assert.match(ctx.document.querySelector(".settings-unsaved").textContent, /1 change not saved: Audit size/);
    await ctx.find("");
    assert.equal(ctx.document.querySelector('[data-setting="audit.cap_gb"]').value, "75");
  });

  test("this library's rows unread are read for the word; a read that fails is said, not counted as none", async (t) => {
    let down = true;
    const ctx = await settingsAt(t, "#admin/settings/home", { settings: () => (down ? answer(503, { error: "The library is locked." }) : SETTINGS) });
    assert.ok(!ctx.server.urls().some((url) => url.includes("/api/settings")), "nothing typed: not asked");
    await ctx.find("audit");
    assert.match(ctx.said(), /This library could not be searched: The library is locked\., Everyone 0, /);
    assert.equal(ctx.tabs()[0], "");
    down = false;
    click(ctx.window, ctx.document.querySelector(".settings-found button"));
    await settle(ctx.window);
    assert.match(ctx.said(), /This library 1, Everyone 0/);
  });
});

describe("Everyone", () => {
  test("recording off, one person cleared after asking, and nothing the second time", async (t) => {
    const ctx = await settingsAt(t, "#usage?show=recording", { recorded: 4 });
    const { document, window, server } = ctx;
    assert.equal(window.location.hash, "#admin/settings/home", "Recording's old address");
    await ctx.tick("setting-recording", false);
    assert.deepEqual(server.calls.filter((c) => c.url.endsWith("/api/usage/recording") && c.body).map((c) => c.body), [{ on: false }]);
    assert.equal(document.querySelector(".usage-status").textContent, "Recording is off: nothing new is recorded.");
    const dialogs = answerDialogs(ctx, false);
    const clear = async () => {
      document.querySelector(".activity-filter-clear").value = "wren";
      click(window, ctx.row("recording-clear").querySelector("button"));
      await settle(window);
    };
    await clear();
    assert.match(dialogs.asked[0].message, /Clear what was recorded of wren, in every library\?/);
    assert.ok(!server.urls().some((url) => url.includes("/api/usage/clear")), "No clears nothing");
    dialogs.answer = true;
    await clear();
    assert.deepEqual(server.lastBody("/api/usage/clear"), { who: "wren" });
    assert.equal(document.querySelector(".usage-status").textContent, "4 recorded row(s) of wren cleared.");
    await clear();
    assert.equal(document.querySelector(".usage-status").textContent, "Nothing was recorded of wren: nothing cleared.");
  });
});

describe("This PC and this browser", () => {
  test("what is fixed not read: each row says so, none guessed, until Try again", async (t) => {
    let home = { fixed: { error: "The ceilings file is locked." } };
    const ctx = await settingsAt(t, "#admin/settings/pc", { home: () => home });
    assert.match(ctx.document.querySelector(".validation-error").textContent, /What is set on this PC could not be read/);
    assert.match(ctx.row("snapshots_kept").textContent, /Not read\.$/);
    home = { fixed: FIXED };
    click(ctx.window, ctx.document.querySelector(".validation-error button"));
    await settle(ctx.window);
    assert.match(ctx.row("snapshots_kept").textContent, /3 daily/);
    assert.equal(ctx.document.querySelector(".validation-error").textContent, "");
  });

  test("Albums are shown and hidden; a browser that keeps nothing draws the tab and says it did not keep it", async (t) => {
    const ctx = await settingsAt(t, "#admin/settings/pc");
    await ctx.tick("setting-albums", true);
    assert.equal(ctx.window.localStorage.getItem("tagpup.albums"), "shown");
    await ctx.tick("setting-albums", false);
    assert.equal(ctx.window.localStorage.getItem("tagpup.albums"), null);

    const refusing = await settingsAt(t, "#admin/settings/pc", { before: (window) =>
      Object.defineProperty(window, "localStorage", { get() { throw new Error("blocked"); } }) });
    assert.equal(refusing.shown().length, 14);
    const box = await refusing.tick("setting-albums", true);
    assert.equal(box.checked, false);
    assert.match(refusing.document.querySelector('[data-group="browser"]').textContent, /This browser did not keep it/);
  });

  test("a phone stays on the workbench, and is asked for the desktop pages here; a computer has no such choice", async (t) => {
    const phone = await settingsAt(t, "#admin/settings/pc", { before: (window) => {
      window.matchMedia = (query) => ({ matches: query === "(hover: none) and (pointer: coarse)", media: query });
    } });
    assert.ok(!phone.consoleErrors.some((e) => /navigation/i.test(String(e && (e.message || e)))), "not sent away");
    await phone.tick("setting-layout-desktop", true);
    assert.equal(phone.window.tagpupPhone.desktopChosen(), true);
    await phone.tick("setting-layout-desktop", false);
    assert.equal(phone.window.tagpupPhone.desktopChosen(), false);
    const computer = await settingsAt(t, "#admin/settings/pc");
    assert.equal(computer.row("layout").querySelector("input"), null);
  });
});
