/**
 * Owner scenario (I38, the page's part): the owner connects accounts from Settings' Connected accounts
 * (web/workbench/connected.js; docs/plans/event-gathering.md, G4), over G1's routes (tagpup/web/connected_routes.py).
 * Add account and Sign in again send the tab to the service, a whole page's navigation; the service sends it back to
 * Settings with `connected=<code>&service=<service>`, whose sentence the list's read says once. Two Google accounts
 * added, one removed; one signed in again; a callback with an error, and a sign-in back after the connection was
 * removed in another tab, each the server's sentence; a door no service returns to says the server's NO_ADDRESS up
 * front and offers no sign-in; rapid clicks send one request; a family member's account is added under their typed
 * name and listed as theirs; each OneDrive account names the one folder it scans; a stale reply is dropped, and Settings left mid-write waits the write out; at this PC Google's
 * client is said with a link to Users' Sign-in settings, and Microsoft's, not set, says so and takes one; elsewhere
 * the clients are said to be set from this PC. Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, answerDialogs, answer, pageExports } from "./harness.mjs";

afterEach(() => closeAllApps());

const LIBRARY = "ridge-track";
const PAGE = `/${LIBRARY}/workbench/`;
const AT = `http://localhost:8090${PAGE}#settings`;
const REMOTE = `https://desktop-pc.example-tailnet.ts.net:8443${PAGE}#settings`;
const SERVICE_AT = { google: "https://accounts.google.com/o/oauth2/v2/auth?state=s", microsoft: "https://login.microsoftonline.com/x" };
/** The server's sentences, as connected_accounts.SAID and connected_routes.NO_ADDRESS say them. */
const SAID = {
  connected: "The Google account is connected.",
  "already-connected": "That Google account was connected already: it is signed in again.",
  "signed-in-again": "The Google account is signed in again.",
  cancelled: "The Google sign-in was cancelled. Nothing was connected.",
  expired: "That Google sign-in took too long, or the server restarted meanwhile. Add the account again.",
  gone: "That Google connection was removed meanwhile. Add the account again.",
};
const NO_ADDRESS = "This address is not one a service can send the browser back to: add or sign in an account from "
  + "this PC's own browser, or from the private address you sign in at.";
const NOT_REVOKED = "Removed. Microsoft offers no way for an app to revoke its access: to end it there too, remove "
  + "TagPup from the account's app permissions.";
const REMOTE_ME = { success: true, this_pc: false, display_name: "Wren Holloway", role: "admin", can: ["view", "contribute", "admin"] };

/** A connection as GET /api/connected lists it (gather.ACCOUNT_COLUMNS). */
function account(id, service, name, extra = {}) {
  return { id, owner_person_id: 1, for_person_id: 1, for_name: null, service, service_account_id: `sub-${id}`,
           account_name: name, status: "connected", last_used_at: null, created_at: "2026-12-15T09:00:00Z", ...extra };
}

/**
 * The connected accounts' routes over `held` (the gather file's connections): the list (with `said` for a callback's
 * code), start and sign-in again (the service's address), remove (dropping it), and the clients.
 */
function connectedServer(held, { clients = { google: { client_id: "g-id", secret_set: true } }, me = null, start = null,
                                 removed = {}, canReturn = true } = {}) {
  const server = new FakeServer().on("/api/databases", { databases: [LIBRARY] }).on("/api/settings", { library: LIBRARY, groups: [] })
    .on("/api/server", { version: "test" });
  if (me) server.on("/api/me", me);
  return server
    .on("/api/connected/clients", (url, body) => {
      if (body) clients[body.service] = { client_id: body.client_id, secret_set: true };
      return { success: true, clients, redirect_uris: { google: ["http://localhost:8090/api/connected/google/callback"],
                                                         microsoft: ["http://localhost:8090/api/connected/microsoft/callback"] },
               ...(body ? { changed: 1 } : {}) };
    })
    .on("/api/connected/start", (url, body) => (start ? start(body) : { success: true, url: SERVICE_AT[body.service] }))
    .on("/api/connected/sign-in-again", (url, body) => ({ success: true, url: SERVICE_AT[held.find((a) => a.id === body.id).service] }))
    .on("/api/connected/remove", (url, body) => {
      const at = held.findIndex((a) => a.id === body.id);
      const gone = at >= 0 ? held.splice(at, 1)[0] : null;
      return { success: true, changed: gone ? 1 : 0, revoked: Boolean(gone && gone.service === "google"),
               said: gone ? removed[gone.service] || null : null };
    })
    .on("/api/connected", (url) => {
      const code = new URL(url, "http://localhost").searchParams.get("said");
      return { success: true, accounts: held.map((a) => ({ ...a })), said: code ? SAID[code] || null : null,
               can_return: canReturn, no_address: NO_ADDRESS };
    });
}

/** Type `text` into `input` as a person does: its value, then the input event. */
function typeInto(window, input, text) {
  input.value = text;
  input.dispatchEvent(new window.Event("input", { bubbles: true }));
}

async function connectedPage(t, server, url = AT) {
  const ctx = await loadApp("workbench", { t, url, server });
  await flush(ctx.window, 10);
  const { document, window } = ctx;
  ctx.section = () => document.querySelector(".settings-connected");
  ctx.status = () => document.querySelector(".connected-status").textContent;
  ctx.rows = (service) => [...document.querySelectorAll(`.connected-service[data-service="${service}"] .connected-account strong`)]
    .map((s) => s.textContent);
  ctx.press = async (service, text, accountId = null) => {
    const box = document.querySelector(`.connected-service[data-service="${service}"]`);
    const scope = accountId === null ? box : box.querySelector(`.connected-account[data-account="${accountId}"]`);
    click(window, [...scope.querySelectorAll("button")].find((b) => b.textContent === text));
    await flush(window, 10);
  };
  ctx.posted = (path) => server.calls.filter((c) => c.url.endsWith(path) && c.method === "POST");
  ctx.navigations = () => ctx.consoleErrors.filter((e) => /navigation/i.test(e && e.message ? e.message : String(e))).length;
  return ctx;
}

describe("the owner adds two Google accounts, then removes one", () => {
  test("Add account sends the tab to the service with this page as its way back; each return says what it did", async (t) => {
    const held = [];
    const server = connectedServer(held);
    const first = await connectedPage(t, server);
    assert.match(first.section().textContent, /Add account opens the service's sign-in in this tab/);
    assert.deepEqual(first.rows("google"), []);
    await first.press("google", "Add account");
    assert.deepEqual(first.posted("/api/connected/start").map((c) => c.body), [{ service: "google", next: `${PAGE}#settings` }]);
    assert.equal(first.navigations(), 1, "the sign-in is a whole page's navigation");
    assert.equal(first.status(), "Opening Google's sign-in...");
    await first.press("google", "Add account");
    assert.equal(first.posted("/api/connected/start").length, 1, "a press while the tab goes sends nothing");
    assert.ok(!server.urls().some((u) => u.startsWith("https://")), "the service's address is never fetched");

    held.push(account(11, "google", "wren.holloway@example.com"));
    const back = await connectedPage(t, server, `http://localhost:8090${PAGE}?connected=connected&service=google#settings`);
    assert.ok(server.urls().some((u) => u.includes("/api/connected?said=connected&service=google")), server.urls().join(" "));
    assert.equal(back.status(), SAID.connected);
    assert.equal(back.window.location.search, "", "the callback's words are taken out of the address");
    assert.equal(back.window.location.hash, "#settings");
    assert.deepEqual(back.rows("google"), ["wren.holloway@example.com"]);

    held.push(account(12, "google", "kestrel.ashby@example.org"));
    const second = await connectedPage(t, server, `http://localhost:8090${PAGE}?connected=connected&service=google#settings`);
    assert.deepEqual(second.rows("google"), ["wren.holloway@example.com", "kestrel.ashby@example.org"]);
    assert.match(second.section().querySelector('.connected-account[data-account="12"]').textContent,
                 /Connected 2026-12-15, not used yet.*Connected/);

    const asked = answerDialogs(second, true);
    await second.press("google", "Remove", 11);
    assert.match(asked.asked[0].text, /Remove wren\.holloway@example\.com\? TagPup stops reading its photos/);
    assert.deepEqual(second.posted("/api/connected/remove").map((c) => c.body), [{ id: 11 }]);
    assert.equal(second.status(), "wren.holloway@example.com is removed.");
    assert.deepEqual(second.rows("google"), ["kestrel.ashby@example.org"], "the list is read again after the write");
  });

  test("a family member's account: Add account takes their name, and the row says whose it is", async (t) => {
    const held = [];
    const server = connectedServer(held);
    const ctx = await connectedPage(t, server);
    const box = () => ctx.document.querySelector('.connected-service[data-service="microsoft"] .connected-add');
    const family = box().querySelector('input[value="family"]');
    family.checked = true;
    family.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await flush(ctx.window, 4);
    typeInto(ctx.window, box().querySelector(".connected-whose-name"), "Plover Dunn");
    await ctx.press("microsoft", "Add account");
    assert.deepEqual(ctx.posted("/api/connected/start").map((c) => c.body),
                     [{ service: "microsoft", for_name: "Plover Dunn", next: `${PAGE}#settings` }]);
    held.push(account(13, "microsoft", "plover.dunn@example.net", { for_person_id: null, for_name: "Plover Dunn" }),
              account(14, "google", "wren.holloway@example.com"));
    const back = await connectedPage(t, server, `http://localhost:8090${PAGE}?connected=connected&service=microsoft#settings`);
    assert.equal(back.document.querySelector('.connected-account[data-account="13"] .connected-whose').textContent, " Plover Dunn's account");
    assert.equal(back.document.querySelector('.connected-account[data-account="14"] .connected-whose').textContent, " The admin's own");
  });

  test("each OneDrive account names the one folder it scans; a Google account names none", async (t) => {
    const held = [account(31, "microsoft", "plover.dunn@example.net", { folder: "", folder_name: "" }),
                  account(32, "microsoft", "plover.dunn@example.net", { folder: "ref-7", folder_name: "Lake trip scans" }),
                  account(33, "microsoft", "wren.holloway@example.com", { folder: null, folder_name: "" }),
                  account(34, "google", "wren.holloway@example.com", { folder: "", folder_name: "" })];
    const ctx = await connectedPage(t, connectedServer(held));
    const folderOf = (id) => {
      const line = ctx.document.querySelector(`.connected-account[data-account="${id}"] .connected-folder`);
      return line ? line.textContent : null;
    };
    assert.equal(folderOf(31), "Scans Camera Roll");
    assert.equal(folderOf(32), "Scans Lake trip scans");
    assert.equal(folderOf(33), "Folder not chosen yet: choose it on a gathering's Select step");
    assert.equal(folderOf(34), null, "a Google connection scans no folder");
  });

  test("No at the question removes nothing; a OneDrive removed says the service could not revoke it", async (t) => {
    const held = [account(21, "microsoft", "plover.dunn@example.net")];
    const ctx = await connectedPage(t, connectedServer(held, { removed: { microsoft: NOT_REVOKED } }));
    const answers = answerDialogs(ctx, false);
    await ctx.press("microsoft", "Remove", 21);
    assert.equal(ctx.posted("/api/connected/remove").length, 0);
    answers.answer = true;
    await ctx.press("microsoft", "Remove", 21);
    assert.equal(ctx.status(), NOT_REVOKED);
    assert.deepEqual(ctx.rows("microsoft"), []);
  });
});

describe("signing an account in again", () => {
  test("one that needs it says so; Sign in again sends the tab to the service once, however many presses", async (t) => {
    const held = [account(31, "google", "wren.holloway@example.com", { status: "needs_sign_in", last_used_at: "2026-12-14T20:00:00Z" })];
    const server = connectedServer(held);
    const ctx = await connectedPage(t, server);
    assert.match(ctx.section().textContent, /last used 2026-12-14Needs signing in again: press Sign in again/);
    await ctx.press("google", "Sign in again", 31);
    await ctx.press("google", "Sign in again", 31);
    assert.deepEqual(ctx.posted("/api/connected/sign-in-again").map((c) => c.body), [{ id: 31, next: `${PAGE}#settings` }]);
    assert.equal(ctx.navigations(), 1);

    held[0].status = "connected";
    const back = await connectedPage(t, server, `http://localhost:8090${PAGE}?connected=signed-in-again&service=google#settings`);
    assert.equal(back.status(), SAID["signed-in-again"]);
    assert.doesNotMatch(back.section().textContent, /Needs signing in again/);
  });

  test("removed in another tab while this one signed it in: the return says so, and the list no longer holds it", async (t) => {
    const ctx = await connectedPage(t, connectedServer([]), `http://localhost:8090${PAGE}?connected=gone&service=google#settings`);
    assert.equal(ctx.status(), SAID.gone);
    assert.deepEqual(ctx.rows("google"), []);
  });

  test("two tabs adding one account: both go, and the second return says it was connected already", async (t) => {
    const held = [];
    const server = connectedServer(held);
    const one = await connectedPage(t, server);
    const two = await connectedPage(t, server);
    await one.press("google", "Add account");
    await two.press("google", "Add account");
    assert.equal(server.calls.filter((c) => c.url.endsWith("/api/connected/start")).length, 2, "each tab begins its own");
    held.push(account(41, "google", "wren.holloway@example.com"));
    const back = await connectedPage(t, server, `http://localhost:8090${PAGE}?connected=already-connected&service=google#settings`);
    assert.equal(back.status(), SAID["already-connected"]);
    assert.deepEqual(back.rows("google"), ["wren.holloway@example.com"]);
  });
});

describe("a sign-in that does not connect", () => {
  test("the callback with an error says the server's sentence once, and a reload says nothing more", async (t) => {
    const server = connectedServer([]);
    const ctx = await connectedPage(t, server, `http://localhost:8090${PAGE}?connected=cancelled&service=google#settings`);
    assert.equal(ctx.status(), SAID.cancelled);
    const again = await connectedPage(t, server, ctx.window.location.href);
    assert.equal(again.status(), "");
    assert.ok(!server.urls().slice(-3).some((u) => u.includes("said=")), "the reload asked no sentence");
  });

  test("a callback with no page of its own: the library chosen at / opens Settings, which says what happened", async (t) => {
    // The server sent /workbench/?connected=expired&service=google#settings on to / with page=workbench (workbench_routes).
    const root = await loadApp("tagpup", { t, server: connectedServer([]),
      url: "http://localhost:8090/?connected=expired&service=google&page=workbench#settings" });
    const { libraryAddress } = pageExports(root.window, "web/common/library.js");
    const address = libraryAddress(LIBRARY);
    assert.equal(address, `${PAGE}?connected=expired&service=google#settings`);
    const landed = await connectedPage(t, connectedServer([]), `http://localhost:8090${address}`);
    assert.equal(landed.status(), SAID.expired);
  });

  test("a door no service can return to says so up front, and offers no sign-in to press", async (t) => {
    const held = [account(61, "google", "wren.holloway@example.com")];
    const ctx = await connectedPage(t, connectedServer(held, { canReturn: false }));
    assert.equal(ctx.document.querySelector(".connected-no-address").textContent, NO_ADDRESS);
    const offered = [...ctx.section().querySelectorAll("button")].filter((b) => ["Add account", "Sign in again"].includes(b.textContent));
    assert.equal(offered.length, 3);
    assert.ok(offered.every((b) => b.disabled));
    assert.ok([...ctx.section().querySelectorAll("button")].some((b) => b.textContent === "Remove" && !b.disabled), "Remove still works");
  });

  test("a start the server refuses says its sentence as an alert, and the tab stays", async (t) => {
    const refusal = "Set the Microsoft client on this PC first.";
    const server = connectedServer([], { me: REMOTE_ME, start: () => answer(400, { success: false, error: refusal }) });
    const ctx = await connectedPage(t, server, REMOTE);
    await ctx.press("microsoft", "Add account");
    assert.equal(ctx.status(), refusal);
    assert.equal(ctx.document.querySelector(".connected-status").getAttribute("role"), "alert");
    assert.equal(ctx.navigations(), 0);
    await ctx.press("microsoft", "Add account");
    assert.equal(ctx.posted("/api/connected/start").length, 2, "a refusal leaves the button to press again");
  });
});

describe("replies that come late, and Settings left mid-write", () => {
  test("a reply to a read asked before the last is dropped", async (t) => {
    const held = [account(71, "google", "wren.holloway@example.com")];
    const waiting = [];
    const server = connectedServer(held);
    server.first(/\/api\/connected$/, () => new Promise((resolve) => waiting.push(resolve)));
    const ctx = await connectedPage(t, server);
    const { readConnected } = pageExports(ctx.window, "web/workbench/connected.js");
    readConnected();
    await flush(ctx.window, 4);
    assert.equal(waiting.length, 2);
    waiting[1]({ success: true, accounts: [held[0]], said: null, can_return: true, no_address: NO_ADDRESS });
    await flush(ctx.window, 6);
    waiting[0]({ success: true, accounts: [], said: null, can_return: true, no_address: NO_ADDRESS });
    await flush(ctx.window, 6);
    assert.deepEqual(ctx.rows("google"), ["wren.holloway@example.com"], "the older reply drew over the newer");
  });

  test("Settings left while a Remove is unanswered: shown again, the write is still waited for, then listed", async (t) => {
    const held = [account(81, "google", "wren.holloway@example.com")];
    let answerRemove = null;
    const server = connectedServer(held);
    server.first("/api/connected/remove", (url, body) => new Promise((resolve) => {
      answerRemove = () => { held.splice(0, 1); resolve({ success: true, changed: 1, revoked: true, said: null }); };
    }));
    const ctx = await connectedPage(t, server);
    answerDialogs(ctx, true);
    await ctx.press("google", "Remove", 81);
    const showHash = async (hash) => {
      ctx.window.location.hash = hash;
      ctx.window.dispatchEvent(new ctx.window.HashChangeEvent("hashchange"));
      await flush(ctx.window, 10);
    };
    await showHash("#history");
    assert.equal(ctx.section(), null);
    await showHash("#settings");
    await ctx.press("google", "Remove", 81);
    assert.equal(ctx.posted("/api/connected/remove").length, 1, "a second Remove went while the first was unanswered");
    assert.equal(ctx.status(), "Wait for the last change to be answered.");
    answerRemove();
    await flush(ctx.window, 10);
    assert.deepEqual(ctx.rows("google"), [], "the section shown is read again after the write");
  });
});

describe("where the section is, and each service's client", () => {
  test("a client save refused keeps what was typed, and a read again keeps a half-typed client", async (t) => {
    const server = connectedServer([]);
    server.first((url, body) => url.endsWith("/api/connected/clients") && Boolean(body),
                 answer(400, { success: false, error: "Paste the Microsoft client ID and secret as they are given." }));
    const ctx = await connectedPage(t, server);
    const box = () => ctx.document.querySelector('.connected-client[data-client="microsoft"]');
    typeInto(ctx.window, box().querySelectorAll("input")[0], "ms client");
    typeInto(ctx.window, box().querySelectorAll("input")[1], "ms-secret");
    click(ctx.window, [...box().querySelectorAll("button")].find((b) => b.textContent === "Save client"));
    await flush(ctx.window, 10);
    assert.equal(ctx.status(), "Paste the Microsoft client ID and secret as they are given.");
    assert.deepEqual([...box().querySelectorAll("input")].map((i) => i.value), ["ms client", "ms-secret"]);
    await pageExports(ctx.window, "web/workbench/connected.js").readConnected();
    await flush(ctx.window, 6);
    assert.deepEqual([...box().querySelectorAll("input")].map((i) => i.value), ["ms client", "ms-secret"]);
  });

  test("a clients' read that fails says so where the clients are, and the accounts stay listed", async (t) => {
    const server = connectedServer([account(91, "microsoft", "plover.dunn@example.net")]);
    server.first("/api/connected/clients", answer(503, { success: false, error: "The clients file cannot be read." }));
    const ctx = await connectedPage(t, server);
    assert.deepEqual(ctx.rows("microsoft"), ["plover.dunn@example.net"]);
    assert.match(ctx.section().textContent, /The clients file cannot be read\./);
  });

  test("this PC: a service with no client says so, open, with its return addresses, and takes one", async (t) => {
    const server = connectedServer([]);
    const ctx = await connectedPage(t, server);
    const box = () => ctx.document.querySelector('.connected-client[data-client="microsoft"]');
    assert.ok(box().open);
    assert.match(box().textContent, /No Microsoft client is set on this PC: add its client ID and secret here first/);
    assert.match(box().textContent, /http:\/\/localhost:8090\/api\/connected\/microsoft\/callback/);
    const google = ctx.document.querySelector('.connected-client[data-client="google"]');
    assert.equal(google.textContent, "The Google client is set on this PC, in Users, Sign-in settings (Sign in with Google uses it too).");
    assert.equal(google.querySelector("a").getAttribute("href"), "#users");
    assert.equal(google.querySelector("input"), null, "one form a client: Google's is Users'");
    const [id, secret] = box().querySelectorAll("input");
    typeInto(ctx.window, id, "ms-client");
    typeInto(ctx.window, secret, "ms-secret");
    click(ctx.window, [...box().querySelectorAll("button")].find((b) => b.textContent === "Save client"));
    await flush(ctx.window, 10);
    assert.deepEqual(ctx.posted("/api/connected/clients").map((c) => c.body),
                     [{ service: "microsoft", client_id: "ms-client", client_secret: "ms-secret" }]);
    assert.equal(ctx.status(), "The Microsoft client is set.");
    assert.match(box().textContent, /The Microsoft client is set on this PC/);
  });

  test("the private remote door: the admin signed in reads and sets the clients as at this PC", async (t) => {
    // DECISIONS 2026-12-20: the admin signed in at the private door has this PC's powers, but its desktop.
    const server = connectedServer([account(51, "google", "wren.holloway@example.com")], { me: REMOTE_ME });
    const ctx = await connectedPage(t, server, REMOTE);
    assert.ok(server.urls().some((u) => u.includes("/api/connected/clients")));
    assert.ok(ctx.document.querySelector('.connected-client[data-client="microsoft"]'));
    assert.doesNotMatch(ctx.section().textContent, /set from this PC's own browser/);
    assert.deepEqual(ctx.rows("google"), ["wren.holloway@example.com"]);
  });
});

describe("three small cuts of the section", () => {
  test("a client changed in another tab reaches this one, and Save pairs the new ID with the new secret", async (t) => {
    const clients = { google: { client_id: "g-id", secret_set: true }, microsoft: { client_id: "old-id", secret_set: true } };
    const server = connectedServer([], { clients });
    const ctx = await connectedPage(t, server);
    const box = () => ctx.document.querySelector('.connected-client[data-client="microsoft"]');
    clients.microsoft = { client_id: "new-id", secret_set: true };
    await pageExports(ctx.window, "web/workbench/connected.js").readConnected();
    await flush(ctx.window, 6);
    assert.equal(box().querySelectorAll("input")[0].value, "new-id", "the other tab's client ID was not drawn");
    typeInto(ctx.window, box().querySelectorAll("input")[1], "new-secret");
    click(ctx.window, [...box().querySelectorAll("button")].find((b) => b.textContent === "Save client"));
    await flush(ctx.window, 10);
    assert.deepEqual(ctx.posted("/api/connected/clients").map((c) => c.body),
                     [{ service: "microsoft", client_id: "new-id", client_secret: "new-secret" }]);
  });

  test("a list read that fails after a good one leaves no old list, and a clients read still out does not draw it", async (t) => {
    const held = [account(61, "google", "wren.holloway@example.com")];
    const server = connectedServer(held);
    const ctx = await connectedPage(t, server);
    assert.deepEqual(ctx.rows("google"), ["wren.holloway@example.com"]);
    const waiting = [];
    server.first("/api/connected/clients", () => new Promise((resolve) => waiting.push(resolve)));
    const { readConnected } = pageExports(ctx.window, "web/workbench/connected.js");
    readConnected();
    await flush(ctx.window, 6);
    assert.equal(waiting.length, 1, "the clients read is out");
    server.first(/\/api\/connected$/, answer(503, { success: false, error: "The list cannot be read." }));
    await readConnected();
    await flush(ctx.window, 6);
    waiting[0]({ success: true, clients: {}, redirect_uris: {} });
    await flush(ctx.window, 6);
    assert.match(ctx.section().textContent, /The list cannot be read\./);
    assert.deepEqual(ctx.rows("google"), [], "the old list was drawn over the error");
  });

  test("a phone sent back from a service's sign-in to the workbench stays on it, with the callback's words", async (t) => {
    const aPhone = (window) => { window.matchMedia = (query) => ({ matches: query === "(hover: none) and (pointer: coarse)", media: query }); };
    const server = new FakeServer().on("/api/databases", { databases: [LIBRARY] }).on("/api/taxonomy/tree", [])
      .on("/api/settings", { library: LIBRARY, stamped: true, groups: [] });
    const gone = (ctx) => ctx.document.documentElement.style.visibility === "hidden";
    const plain = await loadApp("tagpup", { t, server, url: `http://localhost:8090/${LIBRARY}/`, before: aPhone });
    assert.ok(gone(plain), "a phone opening the desktop page is still sent to the phone's");
    const back = await loadApp("tagpup", { t, server, before: aPhone,
      url: `http://localhost:8090/${LIBRARY}/?page=workbench&connected=ok&service=google` });
    assert.ok(!gone(back), "the workbench's address was sent away");
    assert.equal(back.window.location.search, "?page=workbench&connected=ok&service=google");
  });
});
