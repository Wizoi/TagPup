/**
 * Owner scenario (I26): managing who may sign in on the workbench's Users view (/<library>/workbench/#users;
 * web/workbench/users.js; docs/plans/logins-roles-and-public-access.md, cut 4). With nobody yet it offers only Make the
 * admin account; then the people, a role per library the picker lists, a grant naming a library gone shown as such;
 * Add makes the person and shows their one-time link once; a refusal is the server's sentence; rapid clicks post once;
 * Disable is asked first. Someone asking to join is listed first, headed by their email (the name Google gives beneath
 * it), with Let in (no library chosen until the admin picks one, rapid clicks posting once), Turn away and Remove; one
 * turned away is listed after, with Let in and Remove. Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, answerDialogs, answer } from "./harness.mjs";

afterEach(() => closeAllApps());

const AT = "http://localhost:8090/hollow-farm/workbench/#users";
const LIBRARIES = [{ name: "hollow-farm", file: "hollow-farm.db" }, { name: "cedar-yard", file: "cedar-yard.db" }];
const WREN = { id: 2, login: "wren", display_name: "Wren Holloway", email: "wren@example.org", admin: false,
               disabled: null, has_password: true, passkeys: 0, last_seen: "2026-12-10T08:00:00Z", locked: false,
               grants: [{ library: "hollow-farm.db", role: "viewer", name: "hollow-farm" },
                        { library: "old-barn.db", role: "viewer", name: null }] };
const ADA = { id: 1, login: "warden", display_name: "Ada Warden", email: null, admin: true, disabled: null,
              has_password: true, passkeys: 0, last_seen: null, locked: false, grants: [] };

async function usersPage(t, { people = [ADA, WREN], firstAdmin = false, added } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["hollow-farm", "cedar-yard"] })
    .on("/api/server", { version: "20261211-101500-abc1234" })
    .on("/api/accounts/events", { success: true, events: [{ at: "2026-12-10T08:00:00Z", person_id: 2, kind: "signed in",
                                                            address: null, detail: "door remote" }] })
    .on("/api/accounts/add", added || { success: true, changed: 1, person_id: 3,
                                        link: "https://photos.example.org/welcome#tok", expires_at: "x", note: null })
    .on("/api/accounts/disable", { success: true, changed: 1 })
    .on("/api/accounts/let-in", { success: true, changed: 1 })
    .on("/api/accounts/remove-request", { success: true, changed: 1 })
    .on("/api/accounts/email", { success: true, changed: 1 })
    .on("/api/accounts/first-admin", { success: true, changed: 1, person_id: 1 })
    .on("/api/accounts", () => ({ success: true, people: firstAdmin ? [] : people, libraries: LIBRARIES, you: null,
                                  first_admin: firstAdmin }));
  const ctx = await loadApp("workbench", { t, url: AT, server });
  await flush(ctx.window, 8);
  ctx.posted = (route) => server.calls.filter((c) => c.url.endsWith(route) && c.method === "POST");
  ctx.button = (text) => [...ctx.document.querySelectorAll(".users-page button")].find((b) => b.textContent === text);
  return ctx;
}

const ROWAN = { id: 4, login: "rowan.pike", display_name: "Rowan Pike", email: "rowan.pike@example.org", admin: false,
                disabled: null, has_password: false, passkeys: 0, last_seen: null, locked: false, grants: [],
                asked: "2026-12-12T09:00:00Z" };

describe("the Users view", () => {
  test("someone asking to join is headed by their email, and Let in posts once with the library the admin picks", async (t) => {
    const ctx = await usersPage(t, { people: [ADA, ROWAN, WREN] });
    const asking = ctx.document.querySelector(".users-asking");
    assert.match(asking.textContent, /Asking to join \(1\)/);
    assert.equal(asking.querySelector(".users-asker strong").textContent, "rowan.pike@example.org", "the email heads it");
    assert.match(asking.textContent, /Google's name for them: Rowan Pike; asked 2026-12-12 09:00:00 UTC/);
    assert.equal(ctx.document.querySelector('tr[data-person="4"]'), null, "not in the table below");
    const selects = [...asking.querySelectorAll("select")];
    assert.deepEqual(selects.map((s) => s.value), ["", ""], "no library chosen for the admin");
    selects[1].value = "contributor";
    const letIn = ctx.button("Let in");
    click(ctx.window, letIn);
    click(ctx.window, letIn);
    await flush(ctx.window, 8);
    const posted = ctx.posted("/api/accounts/let-in");
    assert.equal(posted.length, 1);
    assert.deepEqual(typeof posted[0].body === "string" ? JSON.parse(posted[0].body) : posted[0].body, { person_id: 4, grants: { "cedar-yard.db": "contributor" } });
    assert.ok(ctx.button("Turn away"));
  });

  test("one turned away is listed after, with Let in and Remove, and Remove is asked first", async (t) => {
    const away = { ...ROWAN, disabled: "2026-12-12T10:00:00Z" };
    const ctx = await usersPage(t, { people: [ADA, away, WREN] });
    const asking = ctx.document.querySelector(".users-asking");
    assert.match(asking.textContent, /Turned away \(1\)/);
    assert.doesNotMatch(asking.textContent, /Asking to join/);
    assert.equal(ctx.button("Turn away"), undefined);
    assert.ok(ctx.button("Let in"));
    assert.equal(ctx.document.querySelector('tr[data-person="4"]'), null, "not in the table below");
    const dialogs = answerDialogs(ctx, true);
    click(ctx.window, ctx.button("Remove"));
    await flush(ctx.window, 8);
    assert.match(dialogs.asked[0].message, /rowan\.pike@example\.org/);
    const posted = ctx.posted("/api/accounts/remove-request");
    assert.equal(posted.length, 1);
    assert.deepEqual(typeof posted[0].body === "string" ? JSON.parse(posted[0].body) : posted[0].body, { person_id: 4 });
  });

  test("with nobody yet, only Make the admin account is offered", async (t) => {
    const ctx = await usersPage(t, { firstAdmin: true });
    assert.equal(ctx.document.querySelector(".users-table"), null);
    assert.ok(ctx.button("Make the admin account"));
    click(ctx.window, ctx.button("Make the admin account"));
    await flush(ctx.window, 6);
    assert.equal(ctx.posted("/api/accounts/first-admin").length, 1);
  });

  test("each person's role per library, and a grant of a library gone shown as such", async (t) => {
    const ctx = await usersPage(t);
    const row = ctx.document.querySelector('tr[data-person="2"]');
    const selects = [...row.querySelectorAll("select")].map((s) => s.value);
    assert.deepEqual(selects, ["viewer", ""]);
    assert.match(row.textContent, /old-barn\.db: viewer, a library not listed/);
    assert.match(ctx.document.querySelector('tr[data-person="1"]').textContent, /Admin, every library/);
    assert.match(ctx.document.querySelector(".users-events").textContent, /wren: signed in/);
  });

  test("Add shows the one-time link once, and rapid clicks post once", async (t) => {
    const ctx = await usersPage(t);
    const add = ctx.button("Add and invite");
    click(ctx.window, add);
    click(ctx.window, add);
    await flush(ctx.window, 8);
    assert.equal(ctx.posted("/api/accounts/add").length, 1);
    const link = ctx.document.querySelector(".users-link");
    assert.ok(!link.classList.contains("hidden"));
    assert.equal(link.querySelector("input").value, "https://photos.example.org/welcome#tok");
    assert.match(link.textContent, /valid 7 days/);
  });

  test("a login someone has is refused with the server's sentence", async (t) => {
    const ctx = await usersPage(t, { added: answer(400, { success: false, error: "That login or email is someone's already." }) });
    click(ctx.window, ctx.button("Add and invite"));
    await flush(ctx.window, 8);
    assert.match(ctx.document.querySelector(".users-status").textContent, /someone's already/);
    assert.ok(ctx.document.querySelector(".users-link").classList.contains("hidden"));
  });

  test("a person who accepted with a passkey shows their passkeys, not an invite waiting", async (t) => {
    const ODILE = { ...WREN, id: 3, login: "odile", display_name: "Odile Fenwick", has_password: false, passkeys: 1 };
    const NOOR = { ...WREN, id: 4, login: "noor", display_name: "Noor Ashby", has_password: false, passkeys: 0,
                   last_seen: null };
    const ctx = await usersPage(t, { people: [ADA, WREN, ODILE, NOOR] });
    const state = (id) => ctx.document.querySelector(`tr[data-person="${id}"]`).children[3].textContent;
    assert.doesNotMatch(state(3), /Invited/);
    assert.match(state(3), /1 passkey/);
    assert.match(state(4), /Invited, no password yet/);
  });

  test("Clear email takes Google away from someone with an email, asked first; New invite says Google stays", async (t) => {
    const ctx = await usersPage(t);
    const buttons = (id) => [...ctx.document.querySelectorAll(`tr[data-person="${id}"] button`)];
    assert.equal(buttons(1).find((b) => b.textContent === "Clear email"), undefined, "no email, nothing to clear");
    const invite = buttons(2).find((b) => b.textContent === "New invite");
    assert.match(invite.title, /Continue with Google by their email still works until the email is cleared/);
    const dialogs = answerDialogs(ctx, true);
    click(ctx.window, buttons(2).find((b) => b.textContent === "Clear email"));
    await flush(ctx.window, 8);
    assert.equal(dialogs.asked.length, 1);
    assert.match(dialogs.asked[0].message, /Continue with Google/);
    assert.equal(ctx.posted("/api/accounts/email").length, 1);
    assert.deepEqual(ctx.posted("/api/accounts/email")[0].body, { person_id: 2, email: "" });
  });

  test("Disable is asked first, and Cancel sends nothing", async (t) => {
    const ctx = await usersPage(t);
    const dialogs = answerDialogs(ctx, false);
    const row = ctx.document.querySelector('tr[data-person="2"]');
    click(ctx.window, [...row.querySelectorAll("button")].find((b) => b.textContent === "Disable"));
    await flush(ctx.window, 6);
    assert.equal(dialogs.asked.length, 1);
    assert.equal(ctx.posted("/api/accounts/disable").length, 0);
  });
});
