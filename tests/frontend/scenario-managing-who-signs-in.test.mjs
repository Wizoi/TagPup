/**
 * Owner scenarios (I26, D18, D19): managing who may sign in, on Admin's People & access (web/workbench/users.js, person.js,
 * signin.js).
 * With nobody yet People offers only Make the admin account. Then someone asking to join is headed by their email, with
 * Let in (no library chosen until the admin picks one, kept through a read again; rapid clicks posting once), Turn away
 * and Remove. People is a row each, narrowed by filters; a row opens the person's own page: roles, the Admin switch
 * asked first, email, May share publicly, an invite and its link (gone once the page is left), passkeys, the devices
 * signed in, Turn off and on, their events. The page is drawn from each write's answer, a write holding its own button
 * only; what another admin did first is said and drawn. New person is a step flow: rapid presses make one person, a
 * refusal stays on its step with the server's sentence. Sign-in and doors shows the ways in, never Google's secret, the
 * doors, and the sign-in events, narrowed and older ones asked for, each part failing in its own place. Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, answerDialogs, answer } from "./harness.mjs";

afterEach(() => closeAllApps());

const AT = "http://localhost:8090/hollow-farm/workbench/#admin/people";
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

const CHROME = "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0";
const SESSIONS = [
  { id: 7, created_at: "2026-12-10T08:00:00Z", last_seen_at: "2026-12-11T09:30:00Z", door: "public", address: "203.0.113.9", yours: false,
    user_agent: `Mozilla/5.0 (Linux; Android 10; K) ${CHROME} Mobile Safari/537.36` },
  { id: 8, created_at: "2026-12-09T08:00:00Z", last_seen_at: "2026-12-10T09:30:00Z", door: "remote", address: null, yours: false,
    user_agent: `Mozilla/5.0 (Windows NT 10.0; Win64; x64) ${CHROME} Safari/537.36 Edg/143.0.0.0` },
  { id: 9, created_at: "2026-12-08T08:00:00Z", last_seen_at: "2026-12-09T09:30:00Z", door: "remote", address: null, yours: false,
    user_agent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1" }];
const PASSKEYS = [{ id: 3, name: "Wren's phone", created: "2026-12-09T08:00:00Z", last_used: null, door: "remote" }];

const bodyOf = (call) => (typeof call.body === "string" ? JSON.parse(call.body) : call.body);

async function usersPage(t, { people = [ADA, WREN], firstAdmin = false, added, mayShare, admin, libraries = LIBRARIES } = {}) {
  /** What a write about a person answers: the person as `now` makes them, their sessions and passkeys. */
  const about = (more = {}, now = {}) => (_url, body) => ({ success: true, changed: 1, sessions: SESSIONS, passkeys: PASSKEYS,
    person: { ...people.find((each) => each.id === body.person_id), ...now }, ...more });
  const server = new FakeServer()
    .on("/api/databases", { databases: ["hollow-farm", "cedar-yard"] })
    .on("/api/server", { version: "20261211-101500-abc1234" })
    .on("/api/accounts/events", { success: true, events: [{ at: "2026-12-10T08:00:00Z", person_id: 2, kind: "signed in",
                                                            address: null, detail: "door remote" },
                                                           { at: "2026-12-11T08:00:00Z", person_id: 2, kind: "signed in",
                                                            address: null, detail: "by password", door: "public" },
                                                           { at: "2026-12-09T08:00:00Z", person_id: 2, kind: "invited", address: null,
                                                            detail: "by person 1, 0 sessions ended" }] })
    .on("/api/accounts/add", added || { success: true, changed: 1, person_id: 3,
                                        link: "https://photos.example.org/welcome#tok", expires_at: "2026-12-19T08:00:00Z", note: null })
    .on("/api/accounts/sessions", { success: true, sessions: SESSIONS, passkeys: PASSKEYS })
    .on("/api/shares", { success: true, shares: [
      { id: 1, collection: "Harvest", title: null, count: 12, made_by: "wren", expires_at: null, live: true },
      { id: 2, collection: "Not theirs", title: null, count: 3, made_by: "warden", expires_at: null, live: true }] })
    .on("/api/accounts/disable", about({}, { disabled: "2026-12-12T10:00:00Z" }))
    .on("/api/accounts/let-in", about())
    .on("/api/accounts/remove-request", about())
    .on("/api/accounts/email", about())
    .on("/api/accounts/grant", about({}, { grants: [{ library: "cedar-yard.db", role: "contributor", name: "cedar-yard" }] }))
    .on("/api/accounts/may-share", mayShare || about())
    .on("/api/accounts/admin", admin || about({}, { admin: true }))
    .on("/api/accounts/invite", about({ link: "https://photos.example.org/welcome#again", expires_at: "2026-12-20T09:30:00Z", note: null }))
    .on("/api/accounts/sign-in-providers", PROVIDERS)
    .on("/api/accounts/first-admin", { success: true, changed: 1, person_id: 1 })
    .on("/api/accounts", () => ({ success: true, people: firstAdmin ? [] : people, libraries, you: null,
                                  first_admin: firstAdmin }));
  const ctx = await loadApp("workbench", { t, url: AT, server });
  await flush(ctx.window, 8);
  Object.assign(ctx, { server, about });
  ctx.posted = (route) => server.calls.filter((c) => c.url.endsWith(route) && c.method === "POST");
  ctx.button = (text, within = ".users-page") =>
    [...ctx.document.querySelectorAll(`${within} button`)].find((b) => b.textContent === text);
  ctx.person = (id) => ctx.document.querySelector(`tr[data-person="${id}"]`);
  ctx.open = async (id) => {
    ctx.window.location.hash = ctx.person(id).querySelector("a").getAttribute("href");
    await flush(ctx.window, 8);
    return ctx.document.querySelector(".person-page");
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

describe("People: asking to join", () => {
  test("someone asking to join is headed by their email, and Let in posts once with the library the admin picks", async (t) => {
    const ctx = await usersPage(t, { people: [ADA, ROWAN, WREN] });
    const asking = ctx.document.querySelector(".users-asking");
    assert.match(asking.textContent, /Asking to join \(1\)/);
    assert.equal(asking.querySelector(".users-asker strong").textContent, "rowan.pike@example.org", "the email heads it");
    assert.match(asking.textContent, /Google's name for them: Rowan Pike; asked 2026-12-12 09:00 UTC/);
    assert.equal(ctx.person(4), null, "not in People below");
    const selects = [...asking.querySelectorAll("select")];
    assert.deepEqual(selects.map((s) => s.value), ["", ""], "no library chosen for the admin");
    selects[1].value = "contributor";
    selects[1].dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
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

  test("with nobody asking, People says so", async (t) => {
    const ctx = await usersPage(t);
    assert.equal(ctx.document.querySelector(".users-asking"), null);
    assert.match(ctx.document.querySelector(".users-body").textContent, /^No one is asking to join\./);
  });

  test("with nobody yet, only Make the admin account is offered", async (t) => {
    const ctx = await usersPage(t, { firstAdmin: true });
    assert.equal(ctx.document.querySelector(".people-list"), null);
    click(ctx.window, ctx.button("Make the admin account"));
    await flush(ctx.window, 6);
    assert.equal(ctx.posted("/api/accounts/first-admin").length, 1);
  });
});

describe("People: people", () => {
  test("each row says what they may see, how they sign in and their state, and the filters narrow them", async (t) => {
    const NOOR = { ...WREN, id: 5, login: "noor", display_name: "Noor Ashby", email: null, has_password: false,
                   passkeys: 0, last_seen: null };
    const ODILE = { ...WREN, id: 3, login: "odile", display_name: "Odile Fenwick", has_password: false, passkeys: 1,
                    disabled: "2026-12-11T10:00:00Z" };
    const ctx = await usersPage(t, { people: [ADA, WREN, ODILE, NOOR] });
    assert.match(ctx.person(1).textContent, /Admin, every library/);
    assert.match(ctx.person(2).textContent, /Viewer in 1, 1 not listed/);
    assert.match(ctx.person(2).textContent, /password, Google/);
    assert.equal(ctx.person(2).querySelector(".users-chip").textContent, "Active");
    assert.equal(ctx.person(5).querySelector(".users-chip").textContent, "Invited");
    assert.match(ctx.person(3).textContent, /1 passkey/);
    assert.equal(ctx.person(3).querySelector(".users-chip").textContent, "Turned off 2026-12-11");
    const rows = () => [...ctx.document.querySelectorAll(".people-list tbody tr")].map((row) => row.dataset.person);
    const choose = (name, value) => {
      const box = ctx.document.querySelector(`.people-filters [name="${name}"]`);
      box.value = value;
      box.dispatchEvent(new ctx.window.Event(name === "find" ? "input" : "change", { bubbles: true }));
    };
    choose("state", "off");
    assert.deepEqual(rows(), ["3"]);
    await ctx.open(3);
    ctx.window.location.hash = "#admin/people";
    await flush(ctx.window, 8);
    assert.deepEqual(rows(), ["3"], "the filter is kept while a person is looked at");
    choose("state", "");
    choose("role", "viewer");
    choose("library", "hollow-farm");
    assert.deepEqual(rows(), ["2", "3", "5"]);
    choose("find", "noor");
    assert.deepEqual(rows(), ["5"]);
  });

  test("the library filter goes by the name the server gives each grant, however the file is spelled", async (t) => {
    const ctx = await usersPage(t, { people: [ADA, { ...WREN, grants: [{ library: "strasse.db", role: "viewer", name: "Straße" }] }],
                                     libraries: [{ name: "Straße", file: "Straße.db" }, ...LIBRARIES] });
    const box = ctx.document.querySelector('.people-filters [name="library"]');
    box.selectedIndex = 1;
    box.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    assert.ok(ctx.person(2), "the server's folding is not the page's");
  });

  test("Turn on says the role and the paused public links that come back, asked once by a double press", async (t) => {
    const off = { disabled: "2026-12-11T10:00:00Z" };
    const ctx = await usersPage(t, { people: [{ ...ADA, id: 6, login: "odile", display_name: "Odile Fenwick", ...off }, ADA, { ...WREN, ...off }] });
    const link = { id: 1, collection: "Harvest", title: null, count: 0, made_by: "wren", expires_at: null, live: false, paused: true };
    ctx.server.first("/api/shares", { success: true, shares: [link, { ...link, id: 2, collection: "Not theirs", made_by: "warden" },
      { ...link, id: 3, collection: "Ended long ago", paused: false }] });
    const dialogs = answerDialogs(ctx, false);
    const turnOn = async (id) => {
      const pressed = ctx.person(id).querySelector("button");
      click(ctx.window, pressed);
      click(ctx.window, pressed);
      await flush(ctx.window, 8);
      return dialogs.asked.at(-1).message;
    };
    const wren = await turnOn(2);
    assert.match(wren, /what they had: Viewer in 1, 1 not listed\..*open again for anyone who holds them.*: "Harvest"\./);
    assert.doesNotMatch(wren, /Not theirs|Ended long ago/);
    assert.equal(dialogs.asked.length, 1);
    const odile = await turnOn(6);
    assert.match(odile, /what they had: Admin, every library\./);
    assert.doesNotMatch(odile, /public links/, "none to come back");
    ctx.server.first("/api/shares", answer(503, { success: false, error: "The links could not be read." }));
    assert.match(await turnOn(2), /Their public links could not be read: any they made may open again/);
    assert.equal(ctx.posted("/api/accounts/enable").length, 0, "a Cancel sends nothing");
  });

  test("the admin opens a person, and a role pressed twice is sent once and drawn from the answer", async (t) => {
    const ctx = await usersPage(t);
    const details = await ctx.open(2);
    assert.match(details.textContent, /old-barn\.db: viewer, a library not listed/);
    assert.match(details.querySelector(".person-events").textContent, /signed in \(private address\)/);
    assert.match(details.querySelector(".person-events").textContent, /signed in \(by password\), at the public address/);
    assert.match(details.querySelector(".person-events").textContent, /invited \(by warden, 0 sessions ended\)/);
    assert.match(details.querySelector('[data-part="sharing"]').textContent, /Harvest: 12 photos, no end/);
    assert.doesNotMatch(details.textContent, /Not theirs/);
    const held = () => [...details.querySelectorAll('.person-roles [aria-pressed="true"]')].map((b) => b.textContent);
    assert.deepEqual(held(), ["Viewer", "No access"]);
    const contributor = details.querySelectorAll(".person-roles")[1].lastElementChild;
    click(ctx.window, contributor);
    click(ctx.window, contributor);
    assert.deepEqual([contributor.disabled, ctx.button("Turn off").disabled], [true, false], "its own buttons alone wait");
    await flush(ctx.window, 8);
    assert.equal(ctx.posted("/api/accounts/grant").length, 1);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/grant")[0]),
                     { person_id: 2, library: "cedar-yard.db", role: "contributor" });
    assert.deepEqual(held(), ["No access", "Contributor"], "drawn from the answer");
    assert.match(ctx.document.querySelector(".users-status").textContent, /role is changed/);
  });

  test("New invite shows its link until the page is left, and Clear email is asked first", async (t) => {
    const ctx = await usersPage(t);
    let details = await ctx.open(2);
    assert.match(ctx.button("New invite link").title, /Continue with Google by their email still works/);
    click(ctx.window, ctx.button("New invite link"));
    await flush(ctx.window, 8);
    assert.equal(details.querySelector(".users-link input").value, "https://photos.example.org/welcome#again");
    assert.match(details.querySelector(".users-link").textContent, /It works once, until 2026-12-20 09:30 UTC, and is shown only now/,
                 "its end, as the reply says it (I133)");
    const dialogs = answerDialogs(ctx, true);
    click(ctx.window, ctx.button("Clear email"));
    await flush(ctx.window, 8);
    assert.match(dialogs.asked[0].message, /Continue with Google/);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/email")[0]), { person_id: 2, email: "" });
    ctx.window.location.hash = "#admin/people";
    await flush(ctx.window, 8);
    details = await ctx.open(2);
    assert.equal(details.querySelector(".users-link"), null, "a link is shown once");
    assert.doesNotMatch(ctx.window.location.href, /welcome/);
  });

  test("an email they set themselves is said to be no Google way in, and made one only when asked by name", async (t) => {
    const ctx = await usersPage(t, { people: [ADA, { ...WREN, email_theirs: true }] });
    const details = await ctx.open(2);
    assert.equal(details.querySelector(".users-email").textContent,
      "They set wren@example.org themselves: Google does not sign them in by it until you make it their Google way in.");
    assert.match(ctx.button("New invite link").title, /the email they set themselves is removed/);
    const dialogs = answerDialogs(ctx, (question) => question.kind === "name");
    click(ctx.window, ctx.button("Change email"));
    await flush(ctx.window, 8);
    assert.match(dialogs.asked.at(-1).message, /Make wren@example\.org Wren Holloway's Google way in\?/,
      "the same address kept in Change email is asked as Make it their Google way in");
    assert.equal(ctx.posted("/api/accounts/email").length, 0, "No sends nothing");
    dialogs.answer = true;
    click(ctx.window, ctx.button("Make it their Google way in"));
    await flush(ctx.window, 8);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/email")[0]), { person_id: 2, email: "wren@example.org" });
  });

  test("once turned off, their public links are read again and shown paused", async (t) => {
    const ctx = await usersPage(t);
    const page = await ctx.open(2);
    const link = { id: 1, collection: "Harvest", title: null, count: 0, made_by: "wren", expires_at: null, live: false, paused: true };
    ctx.server.first("/api/shares", { success: true, shares: [link] });
    answerDialogs(ctx, true);
    click(ctx.window, ctx.button("Turn off"));
    await flush(ctx.window, 8);
    assert.match(page.querySelector('[data-part="sharing"]').textContent, /Harvest: paused/);
  });

  test("Turn off is asked first, and Cancel sends nothing", async (t) => {
    const ctx = await usersPage(t);
    await ctx.open(2);
    const dialogs = answerDialogs(ctx, false);
    click(ctx.window, ctx.button("Turn off"));
    await flush(ctx.window, 6);
    assert.equal(dialogs.asked.length, 1);
    assert.equal(ctx.posted("/api/accounts/disable").length, 0);
  });

  test("May share publicly: never a switch for an admin; a refusal puts it back", async (t) => {
    const ctx = await usersPage(t, { people: [{ ...ADA, may_share: false }, { ...WREN, may_share: false }],
                                     mayShare: answer(400, { success: false, error: "Only the admin may change that." }) });
    assert.equal((await ctx.open(1)).querySelector('input[name="may_share"]'), null, "never for an admin");
    ctx.window.location.hash = "#admin/people/person?id=2";
    await flush(ctx.window, 8);
    const box = () => ctx.document.querySelector('input[name="may_share"]');
    const toggle = box();
    assert.equal(toggle.checked, false);
    toggle.checked = true;
    toggle.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await flush(ctx.window, 8);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/may-share")[0]), { person_id: 2, may_share: true });
    assert.match(ctx.document.querySelector(".users-status").textContent, /Only the admin may change that/);
    assert.equal(box().checked, false, "put back");
  });

  test("a lost device signed out, one ended already and a passkey removed: each said, and drawn as the server has it", async (t) => {
    const ctx = await usersPage(t);
    const page = await ctx.open(2);
    const part = (name) => page.querySelector(`[data-part="${name}"]`);
    assert.deepEqual([...part("sessions").querySelectorAll("tbody td:first-child")].map((cell) => cell.textContent),
                     ["Chrome on Android", "Edge on Windows", "Safari on iPhone"]);
    assert.match(part("sessions").textContent, /public address.*private address/);
    assert.match(part("ways").textContent, /Devices already signed in stay signed in; sign them out below\./);
    ctx.server.first("/api/accounts/sessions/end", ctx.about({ changed: 0, sessions: [SESSIONS[1]] }));
    click(ctx.window, part("sessions").querySelector('[data-session="7"] button'));
    await flush(ctx.window, 8);
    assert.deepEqual(bodyOf(ctx.posted("/sessions/end")[0]), { person_id: 2, id: 7, created_at: SESSIONS[0].created_at });
    assert.equal(ctx.document.querySelector(".users-status").textContent, "Already signed out.");
    assert.equal(part("sessions").querySelectorAll("tbody tr").length, 1, "the list the server has");
    const last = "They have no password and no other passkey of the private address: make them a new invite, or turn them off, instead.";
    ctx.server.first("/api/accounts/passkeys/remove", answer(400, { success: false, error: last }));
    answerDialogs(ctx, true);
    click(ctx.window, part("ways").querySelector('[data-passkey="3"] button'));
    await flush(ctx.window, 8);
    assert.equal(ctx.document.querySelector(".users-status").textContent, last);
    assert.equal(part("ways").querySelector('[data-passkey="3"] button').disabled, false);
  });

  test("two writes answered out of order: the page is read again, never drawn from the older answer", async (t) => {
    const ctx = await usersPage(t);
    const page = await ctx.open(2);
    const wait = {};
    const later = (name) => (_url, body) => new Promise((done) => { wait[name] = () => done(ctx.about({}, { display_name: name })(_url, body)); });
    ctx.server.first("/api/accounts/may-share", later("Older")).first("/api/accounts/sessions/end", later("Newer"));
    const share = page.querySelector('input[name="may_share"]');
    share.checked = true;
    share.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    click(ctx.window, page.querySelector('[data-session="7"] button'));
    const reads = () => ctx.server.urls().filter((url) => url.endsWith("/api/accounts")).length;
    const before = reads();
    wait.Newer();
    await flush(ctx.window, 4);
    wait.Older();
    await flush(ctx.window, 8);
    assert.equal(reads() - before, 1, "read once, when both had landed");
    assert.equal(page.querySelector("h2").textContent, "Wren Holloway");
  });

  test("turned off by another admin meanwhile is shown so and can be turned on; an id nobody has offers People", async (t) => {
    const ctx = await usersPage(t);
    await ctx.open(2);
    ctx.server.first("/api/accounts/grant", ctx.about({ changed: 0 }, { disabled: "2026-12-12T10:00:00Z" }))
      .first("/api/accounts/enable", ctx.about());
    click(ctx.window, ctx.button("Contributor"));
    await flush(ctx.window, 8);
    assert.match(ctx.document.querySelector(".users-chip").textContent, /Turned off 2026-12-12/);
    assert.equal(ctx.button("New invite link"), undefined);
    answerDialogs(ctx, true);
    click(ctx.window, ctx.button("Turn on"));
    await flush(ctx.window, 8);
    assert.deepEqual(bodyOf(ctx.posted("/api/accounts/enable")[0]), { person_id: 2 });
    assert.equal(ctx.document.querySelector(".users-chip").textContent, "Active");
    for (const id of ["77", "wren", ""]) {
      ctx.window.location.hash = `#admin/people/person?id=${id}`;
      await flush(ctx.window, 8);
      assert.match(ctx.document.querySelector(".person-page").textContent, /There is no such person here/, id);
      assert.equal(ctx.document.querySelector(".person-page a").getAttribute("href"), "#admin/people");
    }
  });
});

describe("People: the Admin switch", () => {
  const flip = (ctx, input) => {
    input.checked = !input.checked;
    input.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
  };

  test("the admin raises Wren, asked first; a No posts nothing and puts the switch back", async (t) => {
    const ctx = await usersPage(t);
    const said = [false, true];
    const dialogs = answerDialogs(ctx, () => said.shift());
    let toggle = (await ctx.open(2)).querySelector('input[name="admin"]');
    assert.equal(toggle.checked, false);
    assert.equal(toggle.disabled, false);
    flip(ctx, toggle);
    await flush(ctx.window, 6);
    assert.equal(ctx.posted("/api/accounts/admin").length, 0, "a No posts nothing");
    toggle = ctx.document.querySelector('input[name="admin"]');
    assert.equal(toggle.checked, false, "put back");
    flip(ctx, toggle);
    await flush(ctx.window, 8);
    assert.match(dialogs.asked[1].message, /Make Wren Holloway an admin\?.*signed out everywhere/);
    assert.deepEqual(ctx.posted("/api/accounts/admin").map(bodyOf), [{ person_id: 2, admin: true }]);
    assert.match(ctx.document.querySelector(".users-status").textContent, /Wren Holloway is an admin/);
  });

  test("the last admin's switch is on and disabled with why; a refusal sent anyway is said and puts it back", async (t) => {
    const ctx = await usersPage(t, { people: [{ ...ADA, last_admin: true }, WREN] });
    const slot = (await ctx.open(1)).querySelector('[data-part="admin"]');
    const toggle = slot.querySelector('input[name="admin"]');
    assert.deepEqual([toggle.checked, toggle.disabled], [true, true]);
    assert.match(slot.textContent, /The last admin who can sign in stays one: make another admin first/);
    closeAllApps();
    const other = await usersPage(t, { people: [ADA, { ...WREN, admin: true, last_admin: false }],
                                       admin: answer(400, { success: false, error: "This is the last admin who can sign in: make another admin first, or accounts are managed from this PC alone." }) });
    answerDialogs(other, true);
    const theirs = (await other.open(2)).querySelector('input[name="admin"]');
    flip(other, theirs);
    await flush(other.window, 8);
    assert.deepEqual(other.posted("/api/accounts/admin").map(bodyOf), [{ person_id: 2, admin: false }]);
    assert.match(other.document.querySelector(".users-status").textContent, /This is the last admin who can sign in/);
    assert.equal(other.document.querySelector('input[name="admin"]').checked, true, "put back");
  });

  test("one turned off has no switch", async (t) => {
    const ctx = await usersPage(t, { people: [ADA, { ...WREN, disabled: "2026-12-11T10:00:00Z" }] });
    assert.equal((await ctx.open(2)).querySelector('input[name="admin"]'), null);
  });
});

describe("New person", () => {
  test("Admin on the libraries step sends no library and says how an admin signs in at the public address", async (t) => {
    const ctx = await usersPage(t);
    click(ctx.window, ctx.button("New person"));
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
    click(ctx.window, ctx.button("New person"));
    await flush(ctx.window, 2);
    assert.equal(ctx.button("New person"), undefined, "the button gives way to the flow");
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
    assert.ok(ctx.button("New person"));
  });

  test("the admin adds one by invite and copies the link", async (t) => {
    const ctx = await usersPage(t);
    const copied = [];
    Object.defineProperty(ctx.window.navigator, "clipboard",
                          { value: { writeText: (text) => { copied.push(text); return Promise.resolve(); } }, configurable: true });
    click(ctx.window, ctx.button("New person"));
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
    assert.match(link.textContent, /until 2026-12-19 08:00 UTC/, "the new person's link ends when its reply says");
    click(ctx.window, ctx.button("Copy link", ".users-flow"));
    await flush(ctx.window, 4);
    assert.deepEqual(copied, ["https://photos.example.org/welcome#tok"]);
    assert.match(ctx.document.querySelector(".users-status").textContent, /The link is copied/);
    assert.ok(ctx.flow().querySelector(".users-link"), "the link stays through the read after");
  });

  test("a refusal stays on its step with the server's sentence, and Back keeps what was typed", async (t) => {
    const ctx = await usersPage(t, { added: answer(400, { success: false, error: "That login or email is someone's already." }) });
    click(ctx.window, ctx.button("New person"));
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

describe("Sign-in and doors", () => {
  const DOORS = [
    { door: "this-pc", name: "This PC", address: "127.0.0.1:8090", names: [], who: "Everything", listening: true, sessions: null },
    { door: "public", name: "Public address", address: "photos.example.org", names: ["www.example.org"], who: "Family", listening: false, sessions: { error: "busy" } }];
  const EVENTS = [
    { id: 9, at: "2026-12-11T08:00:00Z", person_id: null, kind: "failed", address: "203.0.113.5", detail: "no such login", door: "public" },
    { id: 8, at: "2026-12-10T08:00:00Z", person_id: 2, kind: "invited", address: null, detail: "by person 1", door: null },
    { id: 7, at: "2026-12-01T08:00:00Z", person_id: 2, kind: "signed in", address: null, detail: "door remote", door: null }];

  async function signin(t, set = () => {}) {
    const server = new FakeServer();
    set(server);
    server.on("/api/databases", { databases: ["hollow-farm"] })
      .on("/api/server", { version: "20261211-101500-abc1234" })
      .on("/api/activity/home", { success: true, doors: DOORS })
      .on("/api/connected/clients", { success: true, clients: {}, redirect_uris: {} })
      .on("/api/accounts/sign-in-providers", PROVIDERS)
      .on("/api/accounts/events", (url) => {
        const asked = new URL(url, AT).searchParams;
        const said = { success: true, doors_since: "2026-12-11T08:00:00Z", kinds: ["failed", "invited", "signed in"], kept_days: 30 };
        if (asked.get("before")) return { ...said, more: false, events: EVENTS.slice(2) };
        return { ...said, more: !asked.get("door"), events: asked.get("door") ? EVENTS.slice(0, 1) : EVENTS.slice(0, 2) };
      })
      .on("/api/accounts", { success: true, people: [ADA, { ...WREN, passkeys: 2 }], libraries: LIBRARIES, you: null, first_admin: false });
    const ctx = await loadApp("workbench", { t, url: `${AT}/signin`, server });
    await flush(ctx.window, 8);
    ctx.server = server;
    ctx.part = (id) => ctx.document.querySelector(`[data-part="${id}"]`);
    ctx.lines = () => [...ctx.document.querySelectorAll("tr[data-event]")].map((row) => row.dataset.event);
    ctx.press = (text) => click(ctx.window, [...ctx.document.querySelectorAll(".users-page button")].find((b) => b.textContent === text));
    return ctx;
  }

  test("the ways in never show the secret; a door chosen says since when events hold one, a secret half typed kept; older on asking", async (t) => {
    const ctx = await signin(t);
    assert.match(ctx.part("ways").textContent, /2 passkeys, 1 person/);
    const secret = ctx.part("ways").querySelector('input[name="client_secret"]');
    assert.deepEqual([secret.type, secret.value], ["password", ""]);
    assert.equal(ctx.part("ways").querySelector('input[name="client_id"]').value, "family.apps.example");
    assert.doesNotMatch(ctx.document.body.innerHTML, /do-not-show-this/);
    assert.ok(ctx.document.querySelector(".settings-connected .connected-client"), "the apps' clients, as Settings shows them");
    assert.match(ctx.part("doors").textContent, /This PC127\.0\.0\.1:8090Everything.*Listening-.*www\.example\.org.*Not listeningnot read: busy/);
    assert.match(ctx.part("events").textContent, /Someone unknownfailedno such login, at the public address, from 203\.0\.113\.5/);
    assert.match(ctx.part("events").textContent, /Wren Hollowayinvitedby warden/);
    assert.match(ctx.part("events").textContent, /Each is kept 30 days\./, "how long, as the reply said it");
    ctx.press("Show older");
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.lines(), ["9", "8", "7"], "beneath those shown");
    assert.match(ctx.part("events").textContent, /signed inprivate address/, "one from before names the door in its text");
    secret.value = "half ty";
    const door = ctx.document.querySelector(".activity-filter-door");
    door.value = "public";
    door.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.lines(), ["9"]);
    assert.match(ctx.part("events").textContent, /Only sign-ins, failures and locks hold an address, since 2026-12-11 08:00 UTC.*invitations/);
    assert.ok(secret.isConnected && secret.value === "half ty", "the form was not drawn again");
    assert.ok(ctx.server.urls().at(-1).endsWith("/api/accounts/events?door=public"));
  });

  test("a day's mark passed through a link names the link and its maker under Who, never someone unknown", async (t) => {
    const MARKS = [
      { id: 12, at: "2026-12-31T09:00:00Z", person_id: null, kind: "passed a day's mark", address: null,
        detail: "a day of many downloads, 3, through link 7, made by person 2", door: null },
      { id: 11, at: "2026-12-31T08:00:00Z", person_id: null, kind: "passed a day's mark", address: null,
        detail: "a day of many views, 900, through link 4", door: null },
      { id: 10, at: "2026-12-31T07:00:00Z", person_id: 1, kind: "passed a day's mark", address: null,
        detail: "a day of many downloads, 40", door: null },
      { id: 9, at: "2026-12-31T06:00:00Z", person_id: null, kind: "failed", address: "203.0.113.5",
        detail: "through link 7, made by person 2", door: "public" }];
    const ctx = await signin(t, (server) => server.on("/api/accounts/events",
      { success: true, doors_since: null, kinds: ["failed", "passed a day's mark"], kept_days: 365, more: false, events: MARKS }));
    const rows = [...ctx.document.querySelectorAll("tr[data-event]")].map((row) => [...row.children].map((cell) => cell.textContent));
    assert.deepEqual(rows.map((cells) => cells[1]), ["Link 7, made by Wren Holloway", "Link 4", "Ada Warden", "Someone unknown"],
      "a link's mark names the link and its maker (none: removed since); a person's, them; a detail alone names no link");
    assert.match(rows[0][3], /a day of many downloads, 3, through link 7, made by wren/);
  });

  test("Google's client: a refusal keeps what was typed; Remove is asked first and the ways are read again", async (t) => {
    let set = PROVIDERS;
    const ctx = await signin(t, (server) => server
      .on("/api/accounts/sign-in-providers/remove", () => { set = { ...PROVIDERS, providers: {} }; return { success: true, changed: 1 }; })
      .on((url, body) => url.endsWith("/sign-in-providers") && Boolean(body), answer(400, { success: false, error: "Paste the ID as given." }))
      .on("/api/accounts/sign-in-providers", () => set));
    const id = ctx.part("ways").querySelector('input[name="client_id"]');
    id.value = "not one";
    ctx.press("Save");
    await flush(ctx.window, 8);
    assert.equal(ctx.document.querySelector(".users-status").textContent, "Paste the ID as given.");
    assert.ok(id.isConnected && id.value === "not one");
    const answers = answerDialogs(ctx, true);
    ctx.press("Remove");
    await flush(ctx.window, 8);
    assert.equal(answers.asked.length, 1);
    assert.match(ctx.part("ways").textContent, /Continue with Google Not set/);
  });

  test("the doors not read, then the accounts: each says so in its own place and Try again reads it", async (t) => {
    let held = true;
    const ctx = await signin(t, (server) => server.on("/api/activity/home", () => (held ? { success: true, doors: { error: "locked" } }
      : { success: true, doors: DOORS })).on(/\/api\/accounts$/, () => (held ? answer(503, { success: false, error: "The accounts are busy." })
      : { success: true, people: [ADA], libraries: LIBRARIES, you: null, first_admin: false })));
    assert.match(ctx.part("doors").querySelector("[role=alert]").textContent, /The addresses could not be read: locked/);
    for (const part of ["ways", "events"]) assert.match(ctx.part(part).textContent, /could not be read: The accounts are busy\./, part);
    held = false;
    for (const part of ["doors", "ways", "events"]) click(ctx.window, ctx.part(part).querySelector("[role=alert] button"));
    await flush(ctx.window, 8);
    assert.equal(ctx.document.querySelector(".users-page [role=alert]"), null);
    assert.equal(ctx.document.querySelectorAll("tr[data-door]").length, 2);
  });
});
