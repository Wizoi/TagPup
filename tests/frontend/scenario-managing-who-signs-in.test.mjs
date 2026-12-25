/**
 * Owner scenario (I26): managing who may sign in on the workbench's Users view (/<library>/workbench/#users;
 * web/workbench/users.js; docs/plans/logins-roles-and-public-access.md, cut 4). With nobody yet it offers only Make the
 * admin account. Then three sections: Asking to join (only while someone asks or was turned away), People, and the
 * Sign-in settings collapsed at the bottom. Someone asking is headed by their email, with Let in (no library chosen
 * until the admin picks one, rapid clicks posting once), Turn away and Remove. People is a list of lines (name, a
 * summary of libraries and role, how they sign in, a chip for invite pending or turned off); a line opens the person's
 * details (roles, the Admin switch asked first, email, Can share publicly, New invite and its link, Turn off asked
 * first, their events), which stay open while the list is read again; the last admin's switch is on and disabled with
 * why, and a refusal sent anyway puts it back. Add someone is a step flow: name, how they sign in, libraries or Admin,
 * done; rapid presses make one person, a refusal stays on its step with the server's sentence. Fictional names only.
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
const ROWAN = { id: 4, login: "rowan.pike", display_name: "Rowan Pike", email: "rowan.pike@example.org", admin: false,
                disabled: null, has_password: false, passkeys: 0, last_seen: null, locked: false, grants: [],
                asked: "2026-12-12T09:00:00Z" };
const PROVIDERS = { success: true, providers: { google: { client_id: "family.apps.example", secret_set: true,
                                                          client_secret: "do-not-show-this" } },
                    redirect_uris: ["https://photos.example.org/sign-in/google"] };

const bodyOf = (call) => (typeof call.body === "string" ? JSON.parse(call.body) : call.body);

async function usersPage(t, { people = [ADA, WREN], firstAdmin = false, added, mayShare, admin } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["hollow-farm", "cedar-yard"] })
    .on("/api/server", { version: "20261211-101500-abc1234" })
    .on("/api/accounts/events", { success: true, events: [{ at: "2026-12-10T08:00:00Z", person_id: 2, kind: "signed in",
                                                            address: null, detail: "door remote" },
                                                           { at: "2026-12-11T08:00:00Z", person_id: 2, kind: "signed in",
                                                            address: null, detail: "by password", door: "public" }] })
    .on("/api/accounts/add", added || { success: true, changed: 1, person_id: 3,
                                        link: "https://photos.example.org/welcome#tok", expires_at: "x", note: null })
    .on("/api/accounts/disable", { success: true, changed: 1 })
    .on("/api/accounts/let-in", { success: true, changed: 1 })
    .on("/api/accounts/remove-request", { success: true, changed: 1 })
    .on("/api/accounts/email", { success: true, changed: 1 })
    .on("/api/accounts/grant", { success: true, changed: 1 })
    .on("/api/accounts/may-share", mayShare || { success: true, changed: 1 })
    .on("/api/accounts/admin", admin || { success: true, changed: 1 })
    .on("/api/accounts/invite", { success: true, changed: 1, link: "https://photos.example.org/welcome#again", note: null })
    .on("/api/accounts/sign-in-providers", PROVIDERS)
    .on("/api/accounts/first-admin", { success: true, changed: 1, person_id: 1 })
    .on("/api/accounts", () => ({ success: true, people: firstAdmin ? [] : people, libraries: LIBRARIES, you: null,
                                  first_admin: firstAdmin }));
  const ctx = await loadApp("workbench", { t, url: AT, server });
  await flush(ctx.window, 8);
  ctx.server = server;
  ctx.posted = (route) => server.calls.filter((c) => c.url.endsWith(route) && c.method === "POST");
  ctx.button = (text, within = ".users-page") =>
    [...ctx.document.querySelectorAll(`${within} button`)].find((b) => b.textContent === text);
  ctx.person = (id) => ctx.document.querySelector(`li[data-person="${id}"]`);
  ctx.open = async (id) => {
    click(ctx.window, ctx.person(id).querySelector(".users-person-head"));
    await flush(ctx.window, 2);
    return ctx.person(id).querySelector(".users-details");
  };
  ctx.flow = () => ctx.document.querySelector(".users-flow");
  ctx.fill = (name, value) => {
    const input = ctx.flow().querySelector(`input[name="${name}"]`);
    if (input.type === "checkbox") input.checked = value;
    else input.value = value;
  };
  ctx.next = async (text = "Next", times = 1) => {
    const pressed = ctx.button(text, ".users-flow");
    for (let i = 0; i < times; i += 1) click(ctx.window, pressed);
    await flush(ctx.window, 8);
  };
  return ctx;
}

describe("the Users view: asking to join", () => {
  test("someone asking to join is headed by their email, and Let in posts once with the library the admin picks", async (t) => {
    const ctx = await usersPage(t, { people: [ADA, ROWAN, WREN] });
    const asking = ctx.document.querySelector(".users-asking");
    assert.match(asking.textContent, /Asking to join \(1\)/);
    assert.equal(asking.querySelector(".users-asker strong").textContent, "rowan.pike@example.org", "the email heads it");
    assert.match(asking.textContent, /Google's name for them: Rowan Pike; asked 2026-12-12 09:00:00 UTC/);
    assert.equal(ctx.person(4), null, "not in People below");
    const selects = [...asking.querySelectorAll("select")];
    assert.deepEqual(selects.map((s) => s.value), ["", ""], "no library chosen for the admin");
    selects[1].value = "contributor";
    const letIn = ctx.button("Let in");
    click(ctx.window, letIn);
    click(ctx.window, letIn);
    await flush(ctx.window, 8);
    const posted = ctx.posted("/api/accounts/let-in");
    assert.equal(posted.length, 1);
    assert.deepEqual(bodyOf(posted[0]), { person_id: 4, grants: { "cedar-yard.db": "contributor" } });
    assert.ok(ctx.button("Turn away"));
  });

  test("letting someone in asks the rail's count again, so the badge does not keep the number from before", async (t) => {
    const ctx = await usersPage(t, { people: [ADA, ROWAN, WREN] });
    ctx.server.on("/api/activity/attention", { success: true, items: [], count: 0, stale: [] });
    const asked = () => ctx.server.urlsStartingWith("/api/activity/attention").length;
    const before = asked();
    click(ctx.window, ctx.button("Let in"));
    await flush(ctx.window, 8);
    assert.equal(ctx.posted("/api/accounts/let-in").length, 1);
    assert.equal(asked() - before, 1);
  });

  test("one turned away is listed after, with Let in and Remove, and Remove is asked first", async (t) => {
    const away = { ...ROWAN, disabled: "2026-12-12T10:00:00Z" };
    const ctx = await usersPage(t, { people: [ADA, away, WREN] });
    const asking = ctx.document.querySelector(".users-asking");
    assert.match(asking.textContent, /Turned away \(1\)/);
    assert.doesNotMatch(asking.textContent, /Asking to join/);
    assert.equal(ctx.button("Turn away"), undefined);
    assert.ok(ctx.button("Let in"));
    const dialogs = answerDialogs(ctx, true);
    click(ctx.window, ctx.button("Remove"));
    await flush(ctx.window, 8);
    assert.match(dialogs.asked[0].message, /rowan\.pike@example\.org/);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/remove-request")[0]), { person_id: 4 });
  });

  test("with nobody asking, there is no Asking to join section", async (t) => {
    const ctx = await usersPage(t);
    assert.equal(ctx.document.querySelector(".users-asking"), null);
  });

  test("with nobody yet, only Make the admin account is offered", async (t) => {
    const ctx = await usersPage(t, { firstAdmin: true });
    assert.equal(ctx.document.querySelector(".users-people"), null);
    click(ctx.window, ctx.button("Make the admin account"));
    await flush(ctx.window, 6);
    assert.equal(ctx.posted("/api/accounts/first-admin").length, 1);
  });
});

describe("the Users view: people", () => {
  test("each line says the libraries, how they sign in, and a chip for an invite pending", async (t) => {
    const NOOR = { ...WREN, id: 5, login: "noor", display_name: "Noor Ashby", email: null, has_password: false,
                   passkeys: 0, last_seen: null };
    const ODILE = { ...WREN, id: 3, login: "odile", display_name: "Odile Fenwick", has_password: false, passkeys: 1,
                    disabled: "2026-12-11T10:00:00Z" };
    const ctx = await usersPage(t, { people: [ADA, WREN, ODILE, NOOR] });
    assert.match(ctx.person(1).textContent, /Admin, every library/);
    assert.match(ctx.person(2).textContent, /hollow-farm \(viewer\), 1 library not listed/);
    assert.match(ctx.person(2).textContent, /Signs in with password, Google/);
    assert.equal(ctx.person(2).querySelector(".users-chip"), null);
    assert.equal(ctx.person(5).querySelector(".users-chip").textContent, "Invite pending");
    assert.match(ctx.person(3).textContent, /1 passkey/);
    assert.equal(ctx.person(3).querySelector(".users-chip").textContent, "Turned off 2026-12-11");
    assert.equal(ctx.person(2).querySelector(".users-details"), null, "details only when opened");
  });

  test("the admin opens a person, changes a role, and the details stay open through the read after", async (t) => {
    const ctx = await usersPage(t);
    const details = await ctx.open(2);
    assert.match(details.textContent, /old-barn\.db: viewer, a library not listed/);
    assert.match(details.querySelector(".users-person-events").textContent, /signed in \(door remote\)/);
    assert.match(details.querySelector(".users-person-events").textContent, /signed in \(by password\), at the public door/);
    const selects = [...details.querySelectorAll("select")];
    assert.deepEqual(selects.map((s) => s.value), ["viewer", ""]);
    selects[1].value = "contributor";
    selects[1].dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await flush(ctx.window, 8);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/grant")[0]),
                     { person_id: 2, library: "cedar-yard.db", role: "contributor" });
    assert.ok(ctx.server.calls.filter((c) => c.url.endsWith("/api/accounts")).length >= 2, "the list was read again");
    assert.ok(ctx.person(2).querySelector(".users-details"), "still open after the read");
    assert.match(ctx.document.querySelector(".users-status").textContent, /role is changed/);
  });

  test("New invite shows its link in the person's details, and Clear email is asked first", async (t) => {
    const ctx = await usersPage(t);
    let details = await ctx.open(2);
    assert.match(ctx.button("New invite", ".users-details").title, /Continue with Google by their email still works/);
    click(ctx.window, ctx.button("New invite", ".users-details"));
    await flush(ctx.window, 8);
    details = ctx.person(2).querySelector(".users-details");
    assert.equal(details.querySelector(".users-link input").value, "https://photos.example.org/welcome#again");
    assert.match(details.querySelector(".users-link").textContent, /valid 7 days/);
    const dialogs = answerDialogs(ctx, true);
    click(ctx.window, ctx.button("Clear email", ".users-details"));
    await flush(ctx.window, 8);
    assert.match(dialogs.asked[0].message, /Continue with Google/);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/email")[0]), { person_id: 2, email: "" });
  });

  test("Turn off is asked first, and Cancel sends nothing", async (t) => {
    const ctx = await usersPage(t);
    await ctx.open(2);
    const dialogs = answerDialogs(ctx, false);
    click(ctx.window, ctx.button("Turn off", ".users-details"));
    await flush(ctx.window, 6);
    assert.equal(dialogs.asked.length, 1);
    assert.equal(ctx.posted("/api/accounts/disable").length, 0);
  });

  test("Can share publicly: shown only when the reply carries it, never for an admin; a refusal puts it back", async (t) => {
    const without = await usersPage(t);
    assert.equal((await without.open(2)).querySelector('input[name="may_share"]'), null, "a server without the route");
    closeAllApps();
    const ctx = await usersPage(t, { people: [{ ...ADA, may_share: false }, { ...WREN, may_share: false }],
                                     mayShare: answer(400, { success: false, error: "Only the admin may change that." }) });
    assert.equal((await ctx.open(1)).querySelector('input[name="may_share"]'), null, "never for an admin");
    const details = await ctx.open(2);
    const toggle = details.querySelector('.person-share-slot input[name="may_share"]');
    assert.equal(toggle.checked, false);
    toggle.checked = true;
    toggle.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await flush(ctx.window, 8);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/may-share")[0]), { person_id: 2, may_share: true });
    assert.match(ctx.document.querySelector(".users-status").textContent, /Only the admin may change that/);
    assert.equal(ctx.person(2).querySelector('input[name="may_share"]').checked, false, "put back");
  });
});

describe("the Users view: the Admin switch", () => {
  const flip = (ctx, input) => {
    input.checked = !input.checked;
    input.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
  };

  test("the admin raises Wren, asked first; a No posts nothing and puts the switch back", async (t) => {
    const ctx = await usersPage(t);
    const said = [false, true];
    const dialogs = answerDialogs(ctx, () => said.shift());
    let toggle = (await ctx.open(2)).querySelector('.person-admin-slot input[name="admin"]');
    assert.equal(toggle.checked, false);
    assert.equal(toggle.disabled, false);
    flip(ctx, toggle);
    await flush(ctx.window, 6);
    assert.equal(ctx.posted("/api/accounts/admin").length, 0, "a No posts nothing");
    assert.equal(toggle.checked, false, "put back");
    toggle = ctx.person(2).querySelector('input[name="admin"]');
    flip(ctx, toggle);
    await flush(ctx.window, 8);
    assert.match(dialogs.asked[1].message, /Make Wren Holloway an admin\?.*signed out everywhere/);
    assert.deepEqual(ctx.posted("/api/accounts/admin").map(bodyOf), [{ person_id: 2, admin: true }]);
    assert.match(ctx.document.querySelector(".users-status").textContent, /Wren Holloway is an admin/);
  });

  test("the last admin's switch is on and disabled with why; a refusal sent anyway is said and puts it back", async (t) => {
    const ctx = await usersPage(t, { people: [{ ...ADA, last_admin: true }, WREN] });
    const slot = (await ctx.open(1)).querySelector(".person-admin-slot");
    const toggle = slot.querySelector('input[name="admin"]');
    assert.deepEqual([toggle.checked, toggle.disabled], [true, true]);
    assert.match(slot.textContent, /The last admin who can sign in stays one: make another admin first/);
    closeAllApps();
    const other = await usersPage(t, { people: [ADA, { ...WREN, admin: true, last_admin: false }],
                                       admin: answer(400, { success: false, error: "This is the last admin who can sign in: make another admin first, or accounts are managed from this PC alone." }) });
    answerDialogs(other, true);
    const theirs = (await other.open(2)).querySelector('.person-admin-slot input[name="admin"]');
    flip(other, theirs);
    await flush(other.window, 8);
    assert.deepEqual(other.posted("/api/accounts/admin").map(bodyOf), [{ person_id: 2, admin: false }]);
    assert.match(other.document.querySelector(".users-status").textContent, /This is the last admin who can sign in/);
    assert.equal(other.person(2).querySelector('input[name="admin"]').checked, true, "put back");
  });

  test("one turned off has no switch", async (t) => {
    const ctx = await usersPage(t, { people: [ADA, { ...WREN, disabled: "2026-12-11T10:00:00Z" }] });
    assert.equal((await ctx.open(2)).querySelector('input[name="admin"]'), null);
  });
});

describe("the Users view: Add someone", () => {
  test("Admin on the libraries step sends no library and says how an admin signs in at the public address", async (t) => {
    const ctx = await usersPage(t);
    click(ctx.window, ctx.button("Add someone"));
    await flush(ctx.window, 2);
    ctx.fill("display_name", "Tamsin Reed");
    await ctx.next();
    ctx.fill("invite", true);
    await ctx.next();
    const selects = [...ctx.flow().querySelectorAll("select")];
    selects[0].value = "viewer";
    const admin = ctx.flow().querySelector('input[name="admin"]');
    admin.checked = true;
    admin.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    assert.deepEqual(selects.map((s) => s.disabled), [true, true], "an admin's libraries are every library");
    await ctx.next("Add Tamsin Reed");
    const body = bodyOf(ctx.posted("/api/accounts/add")[0]);
    assert.deepEqual([body.admin, body.grants], [true, {}]);
    assert.match(ctx.flow().textContent, /Tamsin Reed is an admin: at the public address they sign in with a passkey/);
  });

  test("the admin adds a relative by their Google address, and one rapid double press makes one person", async (t) => {
    const ctx = await usersPage(t);
    click(ctx.window, ctx.button("Add someone"));
    await flush(ctx.window, 2);
    assert.equal(ctx.button("Add someone"), undefined, "the button gives way to the flow");
    ctx.fill("display_name", "Juniper Oakes");
    await ctx.next("Next", 2);
    assert.match(ctx.flow().textContent, /step 2 of 3/, "a double press moves one step");
    await ctx.next();
    assert.match(ctx.flow().querySelector("[role=alert]").textContent, /Choose Google, an invite link, or both/);
    ctx.fill("google", true);
    ctx.fill("email", "juniper.oakes@example.org");
    await ctx.next();
    const selects = [...ctx.flow().querySelectorAll("select")];
    assert.deepEqual(selects.map((s) => s.value), ["", ""], "no library chosen for the admin");
    selects[0].value = "viewer";
    await ctx.next("Add Juniper Oakes", 2);
    const posted = ctx.posted("/api/accounts/add");
    assert.equal(posted.length, 1, "one person made");
    assert.deepEqual(bodyOf(posted[0]), { login: "juniper.oakes", display_name: "Juniper Oakes",
                                          email: "juniper.oakes@example.org", grants: { "hollow-farm.db": "viewer" },
                                          admin: false });
    assert.match(ctx.flow().textContent, /Juniper Oakes can now Continue with Google at juniper\.oakes@example\.org/);
    assert.equal(ctx.flow().querySelector(".users-link"), null, "no link asked for, none shown");
    click(ctx.window, ctx.button("Done", ".users-flow"));
    await flush(ctx.window, 2);
    assert.ok(ctx.flow().classList.contains("hidden"));
    assert.ok(ctx.button("Add someone"));
  });

  test("the admin adds one by invite and copies the link", async (t) => {
    const ctx = await usersPage(t);
    const copied = [];
    Object.defineProperty(ctx.window.navigator, "clipboard",
                          { value: { writeText: (text) => { copied.push(text); return Promise.resolve(); } }, configurable: true });
    click(ctx.window, ctx.button("Add someone"));
    await flush(ctx.window, 2);
    ctx.fill("display_name", "Wren Holloway");
    await ctx.next();
    ctx.fill("invite", true);
    await ctx.next();
    await ctx.next("Add Wren Holloway");
    const body = bodyOf(ctx.posted("/api/accounts/add")[0]);
    assert.equal(body.login, "wren.holloway");
    assert.equal(body.email, "", "no Google address asked for");
    assert.deepEqual(body.grants, {});
    const link = ctx.flow().querySelector(".users-link");
    assert.equal(link.querySelector("input").value, "https://photos.example.org/welcome#tok");
    click(ctx.window, ctx.button("Copy link", ".users-flow"));
    await flush(ctx.window, 4);
    assert.deepEqual(copied, ["https://photos.example.org/welcome#tok"]);
    assert.match(ctx.document.querySelector(".users-status").textContent, /The link is copied/);
    assert.ok(ctx.flow().querySelector(".users-link"), "the link stays through the read after");
  });

  test("a refusal stays on its step with the server's sentence, and Back keeps what was typed", async (t) => {
    const ctx = await usersPage(t, { added: answer(400, { success: false, error: "That login or email is someone's already." }) });
    click(ctx.window, ctx.button("Add someone"));
    await flush(ctx.window, 2);
    ctx.fill("display_name", "Juniper Oakes");
    await ctx.next();
    ctx.fill("invite", true);
    await ctx.next();
    await ctx.next("Add Juniper Oakes");
    assert.match(ctx.flow().textContent, /step 3 of 3/);
    assert.match(ctx.flow().querySelector("[role=alert]").textContent,
                 /someone's already\. Anything already done is listed under People/);
    await ctx.next("Back");
    assert.equal(ctx.flow().querySelector('input[name="invite"]').checked, true);
  });
});

describe("the Users view: sign-in settings", () => {
  test("stay collapsed at the bottom, through a read, and never show the secret", async (t) => {
    const ctx = await usersPage(t);
    const settings = () => ctx.document.querySelector(".users-settings");
    assert.equal(settings().tagName, "DETAILS");
    assert.equal(settings().open, false);
    assert.equal(ctx.document.querySelector(".users-body").lastElementChild, settings(), "the last section");
    const secret = settings().querySelector('input[name="client_secret"]');
    assert.equal(secret.type, "password");
    assert.equal(secret.value, "");
    assert.equal(settings().querySelector('input[name="client_id"]').value, "family.apps.example");
    assert.doesNotMatch(ctx.document.body.innerHTML, /do-not-show-this/);
    await ctx.open(2);
    click(ctx.window, ctx.button("New invite", ".users-details"));
    await flush(ctx.window, 8);
    assert.equal(settings().open, false, "still collapsed after the read");
    assert.match(settings().querySelector(".users-events").textContent, /wren: signed in/);
  });
});
