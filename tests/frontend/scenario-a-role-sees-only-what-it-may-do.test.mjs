// A person at the remote door sees only what their role in the library may do (web/common/me.js, GET /api/me's `can`;
// docs/plans/logins-roles-and-public-access.md, cut 4): a viewer is shown nothing to change, and the page asks nothing
// the door would refuse them (#4318's remainder: On This Day's hidden list); nothing editable is shown while the
// answer is not there or cannot be read; a 403 asks again, once however many arrive; this PC is shown everything. The
// admin signed in at the private door is shown what this PC is but its desktop (DECISIONS 2026-12-20): Admin, the job
// line, New library and Roots, with no Browse... (a folder dialog on this PC's screen); a typed folder instead.
import test from "node:test";
import assert from "node:assert/strict";
import { FakeServer, advance, answer, click, flush, fromThePill, loadApp, openFolder, pageExports, photoRecord, testClock } from "./harness.mjs";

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

/** Is the element drawn: neither it nor a box around it put away (display: none by me.js, or the page's `hidden`)? */
function drawn(window, id) {
  for (let at = window.document.getElementById(id); at; at = at.parentElement) {
    if (window.getComputedStyle(at).display === "none" || at.classList.contains("hidden")) return false;
  }
  return true;
}

const EDITS = ["btn-save-details", "btn-edit-tags", "btn-delete-photo", "btn-suggest-tags", "btn-toggle-rename",
  "btn-toggle-timeshift", "today-more-open", "btn-delete-selection"];

test("a viewer's desktop page shows no edit, keeps the photo's words read only, and never asks the hidden list", async (t) => {
  const server = new FakeServer().on("/api/me", VIEWER);
  const { window, document } = await loadApp("tagpup", { server, t });
  assert.equal(document.documentElement.dataset.may, "view");
  for (const id of EDITS) assert.equal(shown(window, id), false, id);
  assert.equal(document.querySelector('[data-rail="admin"]').dataset.needs, "admin");
  assert.deepEqual(server.urls().filter((url) => url.includes("/attention")), [], "what waits is the admin's");
  click(window, document.getElementById("today-hidden-open"));
  await flush(window);
  assert.deepEqual(server.urls().filter((url) => url.includes("/api/today/hidden")), []);
});

test("a viewer reads a photo's date, title and caption as words, no field and no placeholder; an empty one is not shown", async (t) => {
  for (const [who, me] of [["viewer", VIEWER], ["this PC", null]]) {
    const titled = photoRecord({ filename: "pier.jpg", title: "The pier at dusk", caption: "", taken: "2019:06:14 15:42:00" });
    const bare = photoRecord({ filename: "kite.jpg", title: "", caption: "", taken: null });
    const server = new FakeServer().on("/api/folder/scan", [titled, bare]);
    if (me) server.on("/api/me", me);
    const ctx = await loadApp("tagpup", { server, t });
    const { window, document } = ctx;
    await openFolder(ctx, "D:/Library/2020");
    const { showPhoto } = pageExports(window, "web/tagpup/photo.js");
    showPhoto(titled.path);
    await flush(window, 4);
    const fields = ["input-photo-title", "input-date-taken", "input-photo-caption"];
    if (me) {
      for (const id of fields) assert.equal(drawn(window, id), false, `${who}: ${id} is a field`);
      assert.equal(document.getElementById("detail-title-text").textContent, "The pier at dusk");
      assert.equal(drawn(window, "detail-title-text"), true);
      assert.equal(document.getElementById("detail-taken-text").textContent, "Fri, June 14, 2019, 3:42 PM");
      assert.equal(drawn(window, "detail-caption-text"), false, "an empty caption is shown");
      showPhoto(bare.path);
      await flush(window, 4);
      assert.equal(drawn(window, "detail-words"), false, "Title / Caption shown for a photo holding neither");
      assert.equal(drawn(window, "detail-taken-fact"), false, "Date taken shown for a photo with none");
    } else {
      for (const id of ["input-photo-title", "input-date-taken"]) assert.equal(drawn(window, id), true, `${who}: ${id}`);
      for (const id of ["detail-title-text", "detail-taken-text"]) assert.equal(drawn(window, id), false, `${who}: ${id}`);
    }
  }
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
  for (const id of ["tags", "admin"]) assert.equal(railShown(window, id), false, id);
  window.location.hash = "#settings";   // a bookmark, or the address typed
  await flush(window, 4);
  assert.match(document.getElementById("view").textContent, /^Settings is not open to your role in this library\.$/);
  for (const [address, title] of [["#users", "Users"], ["#links", "Public links"], ["#usage", "Usage"], ["#admin", "Admin"], ["#admin/people", "Admin"]]) {
    window.location.hash = address;
    await flush(window, 4);
    assert.equal(document.getElementById("view").textContent, `${title} is not open to your role in this library.`, address);
    assert.equal(window.location.hash, address, "the address is left as it was");
  }
  assert.deepEqual(server.urls().filter((url) => /api\/(settings|users|links|usage|activity\/(attention|overview))/.test(url)), [], "the page asked what the door refuses");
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

test("at the remote door the header's job line asks what runs for the admin and nothing for family; at this PC it asks", async (t) => {
  // GET /api/activity/now names every library's work: the admin's, at this PC and signed in at the private door.
  testClock(t);
  const now = (server) => server.urls().filter((url) => url.includes("/api/activity/now")).length;
  for (const [who, me] of [["an admin", ADMIN], ["a contributor", CONTRIBUTOR], ["a viewer", VIEWER]]) {
    for (const app of ["tagpup", "workbench"]) {
      const server = new FakeServer().on("/api/me", me).on("/api/activity/now", { success: true, libraries: [] });
      const { window } = await loadApp(app, { server, t, url: app === "workbench" ? WORKBENCH : undefined });
      await advance(window, 7000);
      await flush(window, 4);
      if (me === ADMIN) assert.ok(now(server) >= 1, `${who} on ${app}`);
      else assert.equal(now(server), 0, `${who} on ${app}`);
    }
  }
  const server = new FakeServer().on("/api/activity/now", { success: true, libraries: [] });
  const { window } = await loadApp("tagpup", { server, t });
  await flush(window, 4);
  assert.ok(now(server) >= 1, "this PC's line asks no more");
});

test("the admin at the private door opens Admin and New library, and types the folder: no Browse...; a contributor sees neither", async (t) => {
  for (const [who, me] of [["the admin at the private door", ADMIN], ["a contributor", CONTRIBUTOR]]) {
    const server = new FakeServer().on("/api/me", me).on("/api/databases", { databases: ["meadow"] });
    const ctx = await loadApp("tagpup", { server, t });
    ctx.server = server;
    await flush(ctx.window, 4);
    assert.equal(railShown(ctx.window, "admin"), me === ADMIN, who);
    if (me !== ADMIN) {
      await assert.rejects(fromThePill(ctx, "New library..."), /does not list New library/, who);
      continue;
    }
    await fromThePill(ctx, "New library...");
    const modal = ctx.document.getElementById("new-library-modal");
    assert.equal(modal.classList.contains("hidden"), false);
    const browse = [...modal.querySelectorAll("button")].find((b) => b.textContent === "Browse...");
    assert.equal(shown(ctx.window, null, browse), false, "a folder dialog would open on this PC's screen");
    assert.equal(shown(ctx.window, null, modal.querySelector(".new-library-folder input")), true, "the folder is typed");
  }
});

test("the admin at the private door sets a root by typing its folder: Roots offers no Browse...; this PC's does", async (t) => {
  const roots = { library: "meadow", map: "C:/TagPup/machine_roots.json", problem: null, busy: [], sees_only_its_own: "", roots: [] };
  for (const [who, me] of [["the admin at the private door", ADMIN], ["this PC", null]]) {
    const server = new FakeServer().on("/api/roots", roots).on("/api/databases", { databases: ["meadow"] })
      .on("/api/server", { version: null }).on("/api/settings", { library: "meadow", stamped: true, groups: [] });
    if (me) server.on("/api/me", me);
    const { window, document } = await loadApp("workbench", { server, t, url: WORKBENCH + "#settings" });
    await flush(window, 6);
    click(window, [...document.querySelectorAll(".settings-folders button")].find((b) => b.textContent === "Change folders..."));
    await flush(window, 6);
    const dialog = document.getElementById("roots-modal");
    assert.equal(shown(window, null, dialog.querySelector(".roots-add-browse")), me === null, who);
    assert.equal(shown(window, null, dialog.querySelector(".roots-add input")), true, `${who}: the folder is typed`);
  }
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

test("at the remote door the rail's foot holds Account and Sign out, no name to spill; Sign out ends the session and goes to sign in", async (t) => {
  const LONG = { ...MARA, display_name: "Mara Ellery-Fitzwilliam of the Northern Orchard" };
  const server = new FakeServer().on("/api/me", LONG).on("/api/signout", { success: true, changed: 1 });
  const { window, document, consoleErrors } = await loadApp("tagpup", { server, t });
  await flush(window, 4);
  const who = document.querySelector('.rail [data-rail="who"]');
  assert.equal(who.hidden, false);
  assert.equal(who.textContent.includes("Mara"), false, "the rail shows a word, not the name");
  const account = who.querySelector('[data-rail="account"]');
  assert.equal(account.getAttribute("href"), "/account");
  assert.equal(account.textContent, "Account");
  assert.match(account.title, /signed in as Mara Ellery-Fitzwilliam of the Northern Orchard/, "the name is the title's");
  assert.equal(account.querySelector("use").getAttribute("href").split("#")[1], "account");
  click(window, account);
  await flush(window, 2);
  assert.equal(window.sessionStorage.getItem("tagpup.account.from"), window.location.pathname + window.location.search + window.location.hash,
    "My account's Back comes straight back here");
  const button = who.querySelector('[data-rail="sign-out"]');
  assert.equal(button.textContent, "Sign out");
  click(window, button);
  click(window, button);
  await flush(window, 4);
  const signouts = server.urls().filter((url) => url.includes("/api/signout"));
  assert.equal(signouts.length, 1);
  assert.ok(consoleErrors.some((e) => /navigation/i.test(e && e.message ? e.message : String(e))), "the page did not go to /signin");
});

test("the rail offers Faces to whoever may contribute, at either door: a viewer is not shown it", async (t) => {
  for (const [who, me] of [["viewer", VIEWER], ["contributor", CONTRIBUTOR], ["admin", ADMIN], ["this PC", null]]) {
    const server = new FakeServer();
    if (me) server.on("/api/me", me);
    const { window } = await loadApp("tagpup", { server, t });
    await flush(window, 4);
    assert.equal(railShown(window, "faces"), who !== "viewer", who);
  }
});

test("at this PC's own door the rail's foot shows no Account and no Sign out", async (t) => {
  const { window, document } = await loadApp("tagpup", { server: new FakeServer(), t });
  await flush(window, 4);
  assert.equal(document.querySelector('.rail [data-rail="who"]').hidden, true);
  assert.equal(shown(window, null, document.querySelector(".rail-who")), false);
});

test("on the phone, signed in at either door, Account is the bar's last tab, a link to My account; this PC's own door has none, nor an unanswered or failing /api/me", async (t) => {
  let said;
  const asked = new Promise((resolve) => { said = () => resolve(MARA); });
  const away = await loadApp("phone", { server: new FakeServer().on("/api/me", () => asked), t });
  const tabOf = (ctx) => ctx.document.getElementById("tab-account");
  await flush(away.window, 4);
  assert.equal(tabOf(away).classList.contains("hidden"), true, "none until /api/me has said who is signed in");
  said();
  await flush(away.window, 4);
  assert.equal(tabOf(away).classList.contains("hidden"), false);
  assert.equal(tabOf(away).getAttribute("href"), "/account");
  assert.match(tabOf(away).title, /Mara Ellery/);
  assert.equal(tabOf(away).textContent, "MAccount", "the initial in its icon and a word under it, never the name: no name spills on a narrow screen");
  assert.equal(away.document.getElementById("tab-account-initial").textContent, "M");
  assert.equal(away.document.querySelector("#tabs > :last-child"), tabOf(away), "last in the bar");
  assert.equal(away.document.getElementById("albums-account"), null, "the picture at the top of Albums is gone: one way in");
  // The capped admin at the public door is a contributor there (tagpup/web/auth.py): signed in, the tab is theirs too.
  const capped = await loadApp("phone", { server: new FakeServer().on("/api/me", { ...CONTRIBUTOR, display_name: "Ada Warden" }), t });
  await flush(capped.window, 4);
  assert.equal(tabOf(capped).classList.contains("hidden"), false);
  // The first character as the old picture took it: a leading space skipped, an emoji whole, '?' for none.
  for (const [name, letter] of [["  ada lovelace", "A"], ["\u{1F415} Rex", "\u{1F415}"], ["   ", "?"]]) {
    const named = await loadApp("phone", { server: new FakeServer().on("/api/me", { ...CONTRIBUTOR, display_name: name }), t });
    await flush(named.window, 4);
    assert.equal(named.document.getElementById("tab-account-initial").textContent, letter, JSON.stringify(name));
  }
  const here = await loadApp("phone", { server: new FakeServer(), t });
  await flush(here.window, 4);
  assert.equal(tabOf(here).classList.contains("hidden"), true, "this PC's own door: no account, no /account");
  const failing = await loadApp("phone", { server: new FakeServer().on("/api/me", { success: false }, { status: 503 }), t });
  await flush(failing.window, 4);
  assert.equal(tabOf(failing).classList.contains("hidden"), true, "who is signed in not said: no tab");
  // Where this browser has turned Albums on (web/common/features.js), the tab stays in the bar.
  const albums = await loadApp("phone", { server: new FakeServer().on("/api/me", MARA), t, before: (window) => window.localStorage.setItem("tagpup.albums", "shown") });
  await flush(albums.window, 4);
  assert.equal(tabOf(albums).closest("#tabs") !== null && !tabOf(albums).classList.contains("hidden"), true);
});
