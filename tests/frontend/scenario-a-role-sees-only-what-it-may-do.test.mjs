// A person at the remote door sees only what their role in the library may do (web/common/me.js, GET /api/me's `can`;
// docs/plans/logins-roles-and-public-access.md, cut 4): a viewer is shown nothing to change, and the page asks nothing
// the door would refuse them (#4318's remainder: On This Day's hidden list); nothing editable is shown while the
// answer is not there or cannot be read; a 403 asks again, once however many arrive; this PC is shown everything.
import test from "node:test";
import assert from "node:assert/strict";
import { FakeServer, advance, answer, click, flush, loadApp, testClock } from "./harness.mjs";

const VIEWER = { success: true, this_pc: false, role: "viewer", can: ["view"] };
const ADMIN = { success: true, this_pc: false, role: "admin", can: ["view", "contribute", "admin"] };
const CONTRIBUTOR = { success: true, this_pc: false, role: "contributor", can: ["view", "contribute"] };
const WORKBENCH = "http://localhost:8091/meadow/workbench/";

function railShown(window, id) {
  return shown(window, null, window.document.querySelector(`[data-rail="${id}"]`));
}

function shown(window, id, element = window.document.getElementById(id)) {
  return window.getComputedStyle(element).display !== "none";
}

const EDITS = ["btn-save-details", "btn-edit-tags", "btn-delete-photo", "btn-suggest-tags", "btn-toggle-rename",
  "btn-toggle-timeshift", "today-more-open", "btn-delete-selection"];

test("a viewer's desktop page shows no edit, keeps the photo's words read only, and never asks the hidden list", async (t) => {
  const server = new FakeServer().on("/api/me", VIEWER);
  const { window, document } = await loadApp("tagpup", { server, t });
  assert.equal(document.documentElement.dataset.may, "view");
  for (const id of EDITS) assert.equal(shown(window, id), false, id);
  assert.equal(document.getElementById("input-photo-title").readOnly, true);
  assert.equal(document.querySelector('[data-rail="settings"]').dataset.needs, "admin");
  click(window, document.getElementById("today-hidden-open"));
  await flush(window);
  assert.deepEqual(server.urls().filter((url) => url.includes("/api/today/hidden")), []);
});

test("this PC's page is as it was: every control there, the hidden list asked when opened", async (t) => {
  const server = new FakeServer().on("/api/today/hidden", { success: true, photos: [], people: [], days: [] });
  const { window, document } = await loadApp("tagpup", { server, t });
  assert.equal(document.documentElement.dataset.may, "view contribute admin this-pc");
  for (const id of ["btn-save-details", "btn-edit-tags", "btn-delete-photo", "today-more-open"]) assert.equal(shown(window, id), true, id);
  assert.equal(document.getElementById("input-photo-title").readOnly, false);
  click(window, document.getElementById("today-hidden-open"));
  await flush(window);
  assert.equal(server.urls().filter((url) => url.includes("/api/today/hidden")).length, 1);
});

test("who is asking not answered (a 503): nothing editable is shown, not everything", async (t) => {
  const server = new FakeServer().on("/api/me", { success: false, error: "Sign-in is unavailable" }, { status: 503 });
  const { window, document } = await loadApp("tagpup", { server, t });
  assert.equal(document.documentElement.dataset.may, "");
  for (const id of EDITS) assert.equal(shown(window, id), false, id);
});

test("a role changed while the page is open: rapid refusals ask once, and the page shows the new role", async (t) => {
  let role = ADMIN;
  let held = null;
  const server = new FakeServer()
    .on("/api/me", () => (held ? held.then(() => role) : role))
    .on("/api/photos/write", answer(403, { success: false, error: "Your role in this library does not allow this" }), { status: 403 });
  const { window, document } = await loadApp("tagpup", { server, t });
  assert.equal(shown(window, "btn-delete-photo"), true);
  const asked = () => server.urls().filter((url) => url.includes("/api/me")).length;
  const before = asked();
  let release;
  held = new Promise((resolve) => { release = resolve; });
  role = VIEWER;
  const { api } = { api: window.eval("(() => ({ fetch: (u, o) => window.fetch('/photo_index' + u, o) }))()") };
  for (let i = 0; i < 3; i++) {
    document.dispatchEvent(new window.CustomEvent("tagpup:refused", { detail: { url: "/photo_index/api/photos/write" } }));
  }
  assert.ok(api);
  release();
  await flush(window, 6);
  assert.equal(asked() - before, 1, "three refusals while asked: one ask");
  assert.equal(document.documentElement.dataset.may, "view");
  assert.equal(shown(window, "btn-delete-photo"), false);
});

test("a contributor's workbench opens on their History, offers no other view, and asks no Settings", async (t) => {
  const server = new FakeServer().on("/api/me", CONTRIBUTOR).on("/api/history", { success: true, changes: [] });
  const { window, document } = await loadApp("workbench", { server, t, url: WORKBENCH });
  await flush(window, 4);
  assert.equal(window.location.hash, "#history", "an address with no view is the first the role may use");
  assert.equal(document.title, "TagPup - History");
  assert.equal(railShown(window, "history"), true);
  for (const id of ["tags", "users", "settings", "status"]) assert.equal(railShown(window, id), false, id);
  window.location.hash = "#settings";   // a bookmark, or the address typed
  await flush(window, 4);
  assert.match(document.getElementById("view").textContent, /^Settings is not open to your role in this library\.$/);
  assert.deepEqual(server.urls().filter((url) => url.includes("/api/settings")), [], "the page asked what the door refuses");
});

test("a contributor made admin while the workbench is open: the view they could not open is shown at the next refusal", async (t) => {
  let role = CONTRIBUTOR;
  const server = new FakeServer().on("/api/me", () => role).on("/api/settings", { settings: [] });
  const { window, document } = await loadApp("workbench", { server, t, url: WORKBENCH + "#settings" });
  await flush(window, 4);
  assert.match(document.getElementById("view").textContent, /is not open to your role/);
  role = ADMIN;
  document.dispatchEvent(new window.CustomEvent("tagpup:refused", { detail: { url: "/meadow/api/history" } }));
  await flush(window, 6);
  assert.equal(document.title, "TagPup - Settings");
  assert.doesNotMatch(document.getElementById("view").textContent, /is not open to your role/);
});

test("at the remote door the header's job line asks nothing the door refuses; at this PC it asks what runs", async (t) => {
  // GET /api/activity/now names every library's work: this PC's own door only (security.THIS_PC_ONLY).
  testClock(t);
  const now = (server) => server.urls().filter((url) => url.includes("/api/activity/now")).length;
  for (const [who, me] of [["an admin", ADMIN], ["a contributor", CONTRIBUTOR], ["a viewer", VIEWER]]) {
    for (const app of ["tagpup", "workbench"]) {
      const server = new FakeServer().on("/api/me", me);
      const { window } = await loadApp(app, { server, t, url: app === "workbench" ? WORKBENCH : undefined });
      await advance(window, 7000);
      await flush(window, 4);
      assert.equal(now(server), 0, `${who} on ${app}`);
    }
  }
  const server = new FakeServer().on("/api/activity/now", { success: true, libraries: [] });
  const { window } = await loadApp("tagpup", { server, t });
  await flush(window, 4);
  assert.ok(now(server) >= 1, "this PC's line asks no more");
});

test("a viewer on the phone: no Edit, and Today's menu asks no hidden list", async (t) => {
  const server = new FakeServer().on("/api/me", VIEWER);
  const { window, document } = await loadApp("phone", { server, t });
  assert.equal(shown(window, "photo-edit"), false);
  assert.equal(shown(window, "today-hides"), false);
  const menu = document.querySelector(".today-menu-open");
  if (menu) click(window, menu);
  await flush(window);
  assert.deepEqual(server.urls().filter((url) => url.includes("/api/today/hidden")), []);
});

const MARA = { ...VIEWER, login: "mara", display_name: "Mara Ellery" };

test("at the remote door the rail's foot names who is signed in, and Sign out ends the session and goes to sign in", async (t) => {
  const server = new FakeServer().on("/api/me", MARA).on("/api/signout", { success: true, changed: 1 });
  const { window, document, consoleErrors } = await loadApp("tagpup", { server, t });
  await flush(window, 4);
  const who = document.querySelector('.rail [data-rail="who"]');
  assert.equal(who.hidden, false);
  assert.equal(who.querySelector(".rail-who-name").textContent, "Mara Ellery");
  const button = who.querySelector("button");
  assert.equal(button.textContent, "Sign out");
  click(window, button);
  await flush(window, 4);
  const signouts = server.urls().filter((url) => url.includes("/api/signout"));
  assert.equal(signouts.length, 1);
  assert.ok(consoleErrors.some((e) => /navigation/i.test(e && e.message ? e.message : String(e))), "the page did not go to /signin");
});

test("at this PC's own door the rail's foot shows no name and no Sign out", async (t) => {
  const { window, document } = await loadApp("tagpup", { server: new FakeServer(), t });
  await flush(window, 4);
  assert.equal(document.querySelector('.rail [data-rail="who"]').hidden, true);
  assert.equal(shown(window, null, document.querySelector(".rail-who")), false);
});
