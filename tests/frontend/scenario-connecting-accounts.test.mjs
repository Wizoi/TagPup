/**
 * Owner scenario (I38, the page's part): the owner connects accounts from Your accounts, the gear beside a gathering's
 * source cards on its Select step (web/tagpup/gathering-accounts.js; docs/plans/connections-per-admin.md, C2), over G1's
 * routes (tagpup/web/connected_routes.py). The owner at this PC with a Google and two Microsoft connections (one more
 * removed) opens a gathering, presses the gear, adds a second Google account, comes back from Google onto the same
 * gathering with the dialog open saying what it did, and picks from the new account; nothing changes for their sources.
 * Add account and Sign in again send the tab to the service with this gathering as its way back, a whole page's
 * navigation, once however many presses; a family member's account is added under their typed name; each OneDrive
 * account names the one folder it scans; a callback with an error, and a sign-in back after the connection was removed in
 * another tab, each say the server's sentence once; a Remove of one removed already in another tab says so and draws no
 * stale row; a door no service returns to says the server's NO_ADDRESS up front and offers no sign-in; at this PC a
 * service whose client is not set says "Set the Microsoft client in Admin, Sign-in and doors first" and offers no Add account; a read
 * that fails is said, never "no account"; the page given the focus back reads the list again, the name being typed kept;
 * a read asked while one is out is made after it; the dialog closed mid-change and opened again still waits the change
 * out; Escape puts it away, and put away before the callback's read answers, its sentence is said on the step; /api/me
 * answering after the dialog opened still has this PC's clients read; Back from the service's page takes presses again.
 * Sign-in and doors keeps each service's client, points at the gear, lists no account, and says what a callback with no page of
 * its own did. Fictional names only.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, answer, pageExports, testClock } from "./harness.mjs";
import { loadViewPage } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const LIBRARY = "photo_index";
const GATHERING = `/${LIBRARY}/?view=gathering&value=3`;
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
const BOTH_CLIENTS = { google: { client_id: "g-id", secret_set: true }, microsoft: { client_id: "m-id", secret_set: true } };

/** A connection as GET /api/connected lists it (gather.ACCOUNT_COLUMNS). */
function account(id, service, name, extra = {}) {
  return { id, owner_person_id: 1, for_person_id: 1, for_name: null, service, service_account_id: `sub-${id}`,
           account_name: name, status: "connected", last_used_at: null, created_at: "2026-12-15T09:00:00Z",
           folder: service === "microsoft" ? "" : "", folder_name: "", ...extra };
}

/** A source of the gathering as gatherings.one shows it, its connection the asking admin's unless said. */
const source = (kind, accountId, extra = {}) => ({ source: kind, account_id: accountId, connection: "yours", past: false,
  folder: kind === "onedrive" ? "" : null, folder_name: kind === "onedrive" ? "" : null, state: "done", said: null, fetched: 0,
  seen: 0, failed: 0, updated_at: "2026-12-16T09:00:00Z", held: { library: 0, here: 0, gatherings: [] }, ...extra });

const gathering = (added = []) => ({
  id: 3, folder: "D:\\Pictures\\2026-12-14 Harbour Day", folder_name: "2026-12-14 Harbour Day", planned: null,
  window_start: "2026-12-13T23:00:00Z", window_end: "2026-12-15T22:59:59Z", zone: "Europe/London", sources: [],
  counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0 }, created_at: "2026-12-16T09:00:00Z",
  finished_at: null, cancelled_at: null, open: true, contributors: [], added,
});

/**
 * The connected accounts' routes over `held` (the gather file's connections): the list (with `said` for a callback's
 * code), start and sign-in again (the service's address), remove (dropping it), and the clients.
 */
function connectedRoutes(server, held, { clients = BOTH_CLIENTS, start = null, removed = {}, canReturn = true } = {}) {
  return server
    .first("/api/connected/clients", (url, body) => {
      if (body) clients[body.service] = { client_id: body.client_id, secret_set: true };
      return { success: true, clients, redirect_uris: { google: ["http://localhost:8090/api/connected/google/callback"],
                                                         microsoft: ["http://localhost:8090/api/connected/microsoft/callback"] },
               ...(body ? { changed: 1 } : {}) };
    })
    .first("/api/connected/start", (url, body) => (start ? start(body) : { success: true, url: SERVICE_AT[body.service] }))
    .first("/api/connected/sign-in-again", (url, body) => ({ success: true, url: SERVICE_AT[held.find((a) => a.id === body.id).service] }))
    .first("/api/connected/remove", (url, body) => {
      const at = held.findIndex((a) => a.id === body.id);
      const gone = at >= 0 ? held.splice(at, 1)[0] : null;
      return { success: true, changed: gone ? 1 : 0, revoked: Boolean(gone && gone.service === "google"),
               said: gone ? removed[gone.service] || null : null };
    })
    .first(/\/api\/connected(\?|$)/, (url) => {
      const code = new URL(url, "http://localhost").searchParams.get("said");
      return { success: true, accounts: held.map((a) => ({ ...a })), said: code ? SAID[code] || null : null,
               can_return: canReturn, no_address: NO_ADDRESS };
    });
}

/** The TagPup page on gathering 3 (its sources `added`), the connections `held`; `back` the callback's words in its address. */
async function gatheringPage(t, held, { added = [], back = "", me, before = null, ...routes } = {}) {
  const ctx = await loadViewPage(t, {
    search: `?view=gathering&value=3${back}`, me,
    onIds: () => ({ source: {}, total: 0, ids: [], videos: [], complete: true, of: 0, months: [], undated: 0 }),
    onCards: () => ({ cards: [] }),
  });
  connectedRoutes(ctx.server, held, routes)
    .first("/api/gather/one", () => ({ success: true, gathering: gathering(ctx.added), fetching: false }))
    .first(/\/api\/drop$/, () => ({ success: true, links: [] }))
    .first("/api/gather/google/session", (url, body) => ({ success: true, session: "s-1", picker_uri: "https://photos.google.com/picker/s-1",
      poll_after: 5, source: source("google_picker", body.account, { state: "waiting" }) }))
    .first("/api/gather/fetch", { success: true, fetching: true });
  if (before) before(ctx.server);   // a route of the test's own, answering before the first draw
  ctx.added = added;
  const { document, window } = ctx;
  window.open = () => null;   // the browser held Google's window back: its link is offered instead
  ctx.posted = (path) => ctx.server.calls.filter((c) => c.url.endsWith(path) && c.method === "POST");
  ctx.asked = (part) => ctx.server.calls.filter((c) => c.url.includes(part)).map((c) => c.url);
  ctx.navigations = () => ctx.consoleErrors.filter((e) => /navigation/i.test(e && e.message ? e.message : String(e))).length;
  ctx.gear = () => document.querySelector(".gather-accounts-gear");
  ctx.dialog = () => document.querySelector(".accounts-dialog");
  ctx.status = () => ctx.dialog().querySelector(".connected-status").textContent;
  ctx.said = () => document.getElementById("gather-select-said").textContent;
  ctx.rows = (service) => [...ctx.dialog().querySelectorAll(`.connected-service[data-service="${service}"] .connected-account strong`)]
    .map((s) => s.textContent);
  ctx.openGear = async () => {
    click(window, ctx.gear());
    await ctx.settle(60);
  };
  ctx.press = async (service, text, accountId = null) => {
    const box = ctx.dialog().querySelector(`.connected-service[data-service="${service}"]`);
    const scope = accountId === null ? box : box.querySelector(`.connected-account[data-account="${accountId}"]`);
    click(window, [...scope.querySelectorAll("button")].find((b) => b.textContent === text));
    await ctx.settle(60);
  };
  ctx.focus = async () => {
    window.dispatchEvent(new window.FocusEvent("focus"));
    await ctx.settle(60);
  };
  ctx.noErrorButNavigation = () => assert.deepEqual(ctx.consoleErrors.map(String).filter((e) => !/navigation/i.test(e)), []);
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(100);
  return ctx;
}

const GOOGLE = account(2, "google", "wren.holloway@example.com", { last_used_at: "2026-12-16T10:00:00Z" });
const ROLL = account(1, "microsoft", "wren.holloway@example.org", { folder: "", folder_name: "" });
const SCANS = account(4, "microsoft", "plover.dunn@example.net", { for_person_id: null, for_name: "Plover Dunn", folder: "ref-7",
  folder_name: "Lake trip scans" });

describe("the owner adds a second Google account from the gear, and picks from it", () => {
  test("the gear opens Your accounts; Add account goes to Google and back to this gathering; its sources are as they were", async (t) => {
    const held = [GOOGLE, ROLL, SCANS];
    const added = [source("google_picker", 2, { fetched: 4 }), source("onedrive", 1, { fetched: 7 }),
      source("onedrive", 3, { connection: "removed", fetched: 2 })];
    const first = await gatheringPage(t, held, { added });
    const select = first.document.getElementById("gather-select");
    assert.ok(select.contains(first.gear()), "the gear on the Select step");
    assert.ok(first.gear().compareDocumentPosition(first.document.getElementById("gather-select-cards")) & 4, "beside, before, the cards");
    assert.equal(first.gear().dataset.needs, "admin", "an admin's alone (web/common/me.js)");
    await first.openGear();
    assert.ok(first.dialog(), "Your accounts over the page");
    assert.equal(first.dialog().querySelector("h2").textContent, "Your accounts");
    assert.match(first.dialog().textContent, /The accounts this PC's admin connected: each admin sees and uses only the accounts they connected\./);
    assert.deepEqual(first.rows("google"), ["wren.holloway@example.com"]);
    assert.deepEqual(first.rows("microsoft"), ["wren.holloway@example.org", "plover.dunn@example.net"]);
    await first.openGear();
    assert.equal(first.document.querySelectorAll(".accounts-dialog").length, 1, "a second press opens no second dialog");
    await first.press("google", "Add account");
    assert.deepEqual(first.posted("/api/connected/start").map((c) => c.body),
                     [{ service: "google", next: `${GATHERING}&begun=accounts` }], "its way back: this gathering, naming the dialog");
    assert.equal(first.navigations(), 1, "the sign-in is a whole page's navigation");
    assert.equal(first.status(), "Opening Google's sign-in...");
    await first.press("google", "Add account");
    assert.equal(first.posted("/api/connected/start").length, 1, "a press while the tab goes sends nothing");
    assert.equal(first.status(), "This tab is going to the sign-in.");
    first.noErrorButNavigation();

    // Google sent the tab to the callback, which sent it on to `next` with its words.
    held.push(account(5, "google", "kestrel.ashby@example.org"));
    const back = await gatheringPage(t, held, { added, back: "&begun=accounts&connected=connected&service=google" });
    assert.ok(back.dialog(), "back on the gathering with Your accounts open");
    assert.equal(back.status(), SAID.connected, "the callback's sentence said in it");
    assert.equal(back.said(), "", "not on the step's line");
    assert.equal(back.window.location.search, "?view=gathering&value=3", "the callback's words taken out of the address");
    assert.equal(back.asked("said=").length, 1, "its sentence asked once");
    assert.deepEqual(back.rows("google"), ["wren.holloway@example.com", "kestrel.ashby@example.org"]);
    click(back.window, [...back.dialog().querySelectorAll("button")].find((b) => b.textContent === "Close"));
    await back.settle(60);
    assert.equal(back.dialog(), null);

    const card = (accountId) => back.document.querySelector(`.gather-card-google[data-account="${accountId}"]`);
    assert.equal(card(2).querySelector(".gather-card-line").textContent, "Brought in 4.", "the first account's source as it was");
    assert.equal(card(5).querySelector(".gather-card-line").textContent, "Not looked in yet.", "the new account's card");
    const drive = [...back.document.querySelectorAll(".gather-card-onedrive")];
    assert.match(drive[0].textContent, /Brought in 7/, "the OneDrive source as it was");
    assert.match(drive.at(-1).textContent, /This Microsoft account is no longer connected\..*Brought in 2/, "the removed one's result kept");
    click(back.window, card(5).querySelector("button"));
    await back.settle(100);
    assert.deepEqual(back.posted("/api/gather/google/session").map((c) => c.body), [{ gathering: 3, account: 5 }], "picked from it");
    back.noErrorButNavigation();
  });

  test("a family member's account: Add account takes their name, and the row says whose it is", async (t) => {
    const held = [];
    const ctx = await gatheringPage(t, held);
    await ctx.openGear();
    const box = () => ctx.dialog().querySelector('.connected-service[data-service="microsoft"] .connected-add');
    const family = box().querySelector('input[value="family"]');
    family.checked = true;
    family.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await ctx.settle(20);
    const name = box().querySelector(".connected-whose-name");
    name.value = "Plover Dunn";
    name.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    await ctx.press("microsoft", "Add account");
    assert.deepEqual(ctx.posted("/api/connected/start").map((c) => c.body),
                     [{ service: "microsoft", for_name: "Plover Dunn", next: `${GATHERING}&begun=accounts` }]);
    held.push(SCANS, GOOGLE);
    const back = await gatheringPage(t, held, { back: "&begun=accounts&connected=connected&service=microsoft" });
    assert.equal(back.dialog().querySelector('.connected-account[data-account="4"] .connected-whose').textContent, " Plover Dunn's account");
    assert.equal(back.dialog().querySelector('.connected-account[data-account="2"] .connected-whose').textContent, " Your own");
  });

  test("each OneDrive account names the one folder it scans; a Google account names none", async (t) => {
    const ctx = await gatheringPage(t, [ROLL, SCANS, account(6, "microsoft", "wren.holloway@example.com", { folder: null }), GOOGLE]);
    await ctx.openGear();
    const folderOf = (id) => {
      const line = ctx.dialog().querySelector(`.connected-account[data-account="${id}"] .connected-folder`);
      return line ? line.textContent : null;
    };
    assert.deepEqual([folderOf(1), folderOf(4), folderOf(6), folderOf(2)],
                     ["Scans Camera Roll", "Scans Lake trip scans", "Folder not chosen yet: choose it on its card here", null]);
  });

  test("Remove asks first; No removes nothing; a OneDrive removed says the service could not revoke it", async (t) => {
    const held = [account(21, "microsoft", "plover.dunn@example.net")];
    const ctx = await gatheringPage(t, held, { removed: { microsoft: NOT_REVOKED } });
    await ctx.openGear();
    ctx.dialogs.answer = false;
    await ctx.press("microsoft", "Remove", 21);
    assert.equal(ctx.posted("/api/connected/remove").length, 0);
    assert.match(ctx.dialogs.asked.at(-1).text, /Remove plover\.dunn@example\.net\? TagPup stops reading its photos/);
    ctx.dialogs.answer = true;
    await ctx.press("microsoft", "Remove", 21);
    assert.equal(ctx.status(), NOT_REVOKED);
    assert.deepEqual(ctx.rows("microsoft"), [], "the list read again after the write");
    assert.equal(ctx.document.querySelector(".gather-card-onedrive .gather-card-line").textContent, "No account connected", "the cards follow");
  });
});

describe("signing an account in again, and one removed in another tab", () => {
  test("one that needs it says so; Sign in again sends the tab to the service once, however many presses", async (t) => {
    const held = [account(31, "google", "wren.holloway@example.com", { status: "needs_sign_in", last_used_at: "2026-12-14T20:00:00Z" })];
    const ctx = await gatheringPage(t, held);
    await ctx.openGear();
    assert.match(ctx.dialog().textContent, /last used 2026-12-14Needs signing in again: press Sign in again/);
    await ctx.press("google", "Sign in again", 31);
    await ctx.press("google", "Sign in again", 31);
    assert.deepEqual(ctx.posted("/api/connected/sign-in-again").map((c) => c.body), [{ id: 31, next: `${GATHERING}&begun=accounts` }]);
    assert.equal(ctx.navigations(), 1);
    held[0].status = "connected";
    const back = await gatheringPage(t, held, { back: "&begun=accounts&connected=signed-in-again&service=google" });
    assert.equal(back.status(), SAID["signed-in-again"]);
    assert.doesNotMatch(back.dialog().textContent, /Needs signing in again/);
  });

  test("removed in another tab while this one signed it in: the return says so, and the list no longer holds it", async (t) => {
    const ctx = await gatheringPage(t, [], { back: "&begun=accounts&connected=gone&service=google" });
    assert.equal(ctx.status(), SAID.gone);
    assert.deepEqual(ctx.rows("google"), []);
  });

  test("removed in another tab: the focus reads the list again; a Remove of it then says it was removed already", async (t) => {
    const held = [GOOGLE, ROLL];
    const ctx = await gatheringPage(t, held);
    await ctx.openGear();
    held.splice(0, 1);   // removed in another tab
    ctx.dialogs.answer = true;
    await ctx.press("google", "Remove", 2);
    assert.equal(ctx.status(), "wren.holloway@example.com was removed already.", "the server's answer, changed 0");
    assert.deepEqual(ctx.rows("google"), [], "no stale row");
    held.splice(0, 1);   // and the other one too, then this tab given the focus back
    await ctx.focus();
    assert.deepEqual(ctx.rows("microsoft"), [], "the page's focus reads the list again");
  });
});

describe("a sign-in that does not connect, and what the dialog cannot offer", () => {
  test("the callback with an error says the server's sentence once, and a reload says nothing more", async (t) => {
    const ctx = await gatheringPage(t, [], { back: "&begun=accounts&connected=cancelled&service=google" });
    assert.equal(ctx.status(), SAID.cancelled);
    const again = await gatheringPage(t, [], { back: "" });
    assert.equal(again.dialog(), null, "a reload opens no dialog");
    assert.equal(again.asked("said=").length, 0, "and asks no sentence");
  });

  test("a door no service can return to says so up front, and offers no sign-in to press", async (t) => {
    const ctx = await gatheringPage(t, [account(61, "google", "wren.holloway@example.com")], { canReturn: false });
    await ctx.openGear();
    assert.equal(ctx.dialog().querySelector(".connected-no-address").textContent, NO_ADDRESS);
    const buttons = [...ctx.dialog().querySelectorAll("button")];
    const offered = buttons.filter((b) => ["Add account", "Sign in again"].includes(b.textContent));
    assert.equal(offered.length, 3);
    assert.ok(offered.every((b) => b.disabled));
    assert.ok(buttons.some((b) => b.textContent === "Remove" && !b.disabled), "Remove still works");
  });

  test("this PC with no Microsoft client: the dialog says where to set it, and offers no Add account for it", async (t) => {
    const ctx = await gatheringPage(t, [GOOGLE], { clients: { google: { client_id: "g-id", secret_set: true } } });
    await ctx.openGear();
    const missing = ctx.dialog().querySelector('.connected-client[data-client="microsoft"]');
    assert.equal(missing.textContent, "Set the Microsoft client in Admin, Sign-in and addresses first.");
    assert.equal(missing.querySelector("a").getAttribute("href"), `/${LIBRARY}/workbench/#admin/people/signin`);
    const add = (service) => [...ctx.dialog().querySelectorAll(`.connected-service[data-service="${service}"] button`)]
      .find((b) => b.textContent === "Add account");
    assert.ok(add("microsoft").disabled);
    assert.ok(!add("google").disabled, "Google's client is set");
    assert.equal(ctx.dialog().querySelector('.connected-client[data-client="google"]'), null);
  });

  test("the private door: whose accounts they are; the admin's clients are read as at this PC; a start refused says its sentence, the tab stays", async (t) => {
    // DECISIONS 2026-12-20: the admin signed in at the private door has this PC's powers, but its desktop.
    const refusal = "Set the Microsoft client on this PC first.";
    const ctx = await gatheringPage(t, [], { me: REMOTE_ME, start: () => answer(400, { success: false, error: refusal }) });
    await ctx.openGear();
    assert.match(ctx.dialog().textContent, /The accounts Wren Holloway connected: each admin sees and uses only the accounts they connected\./);
    assert.equal(ctx.asked("/api/connected/clients").length, 1, "an admin's, not this PC's desktop's");
    await ctx.press("microsoft", "Add account");
    assert.equal(ctx.status(), refusal);
    assert.equal(ctx.dialog().querySelector(".connected-status").getAttribute("role"), "alert");
    assert.equal(ctx.navigations(), 0);
    await ctx.press("microsoft", "Add account");
    assert.equal(ctx.posted("/api/connected/start").length, 2, "a refusal leaves the button to press again");
  });
});

describe("rapid clicks, a read that fails, a read asked while one is out, and putting the dialog away", () => {
  test("a list read that fails is said in the dialog and on the cards, never as no account; Select asks it again", async (t) => {
    const ctx = await gatheringPage(t, [GOOGLE]);
    ctx.server.first(/\/api\/connected(\?|$)/, answer(503, { success: false, error: "The accounts are not readable now." }));
    await ctx.openGear();
    const problem = ctx.dialog().querySelector('.connected-services [role="alert"]');
    assert.equal(problem && problem.textContent, "The accounts are not readable now.");
    assert.doesNotMatch(ctx.dialog().textContent, /No Google Photos account yet/);
    assert.match(ctx.document.querySelector(".gather-card-google").textContent, /The accounts are not readable now\./);
    connectedRoutes(ctx.server, [GOOGLE]);
    await ctx.focus();
    assert.deepEqual(ctx.rows("google"), ["wren.holloway@example.com"], "read again on the focus");
  });

  test("a read asked while one is out is made once it is answered: the newer list is the one drawn", async (t) => {
    const ctx = await gatheringPage(t, [GOOGLE]);
    const waiting = [];
    ctx.server.first(/\/api\/connected$/, () => new Promise((resolve) => waiting.push(resolve)));
    await ctx.openGear();
    await ctx.focus();
    assert.equal(waiting.length, 1, "one read at a time");
    waiting[0]({ success: true, accounts: [GOOGLE], said: null, can_return: true, no_address: NO_ADDRESS });
    await ctx.settle(60);
    assert.equal(waiting.length, 2, "the read asked meanwhile, made once the first was answered");
    waiting[1]({ success: true, accounts: [], said: null, can_return: true, no_address: NO_ADDRESS });   // removed in between
    await ctx.settle(60);
    assert.deepEqual(ctx.rows("google"), [], "the newer list drawn");
  });

  test("back from Google, the dialog put away before the list's read answers: the callback's sentence is said on the step", async (t) => {
    let answerList = null;
    const held = [GOOGLE];
    const ctx = await gatheringPage(t, held, { back: "&begun=accounts&connected=connected&service=google",
      before: (server) => server.first(/\/api\/connected\?said=/, () => new Promise((resolve) => {
        answerList = () => resolve({ success: true, accounts: held, said: SAID.connected, can_return: true, no_address: NO_ADDRESS });
      })) });
    assert.ok(ctx.dialog(), "the dialog opened for the way back");
    ctx.key(ctx.dialog().querySelector("button"), "Escape");
    await ctx.settle(20);
    assert.equal(ctx.dialog(), null, "put away before the read answered");
    answerList();
    await ctx.settle(60);
    assert.equal(ctx.said(), SAID.connected, "what the sign-in did, on the step's line");
  });

  test("/api/me answers after the dialog opened on the way back: this PC's clients are read, and a missing one said", async (t) => {
    let answerMe = null;
    const me = () => new Promise((resolve) => {
      answerMe = () => resolve({ success: true, this_pc: true, role: "admin", can: ["view", "contribute", "admin", "this-pc"] });
    });
    const ctx = await gatheringPage(t, [GOOGLE], { me, back: "&begun=accounts&connected=connected&service=google",
      clients: { google: { client_id: "g-id", secret_set: true } } });
    assert.ok(ctx.dialog(), "open before the server said who is asking");
    assert.equal(ctx.asked("/api/connected/clients").length, 0, "not this PC's yet, as far as the page knows");
    answerMe();
    await ctx.settle(60);
    assert.equal(ctx.asked("/api/connected/clients").length, 1, "read once the server says this PC");
    assert.equal(ctx.dialog().querySelector('.connected-client[data-client="microsoft"]').textContent,
                 "Set the Microsoft client in Admin, Sign-in and addresses first.");
  });

  test("Back from the service's sign-in shows the page as it was left: Your accounts takes a press again", async (t) => {
    const ctx = await gatheringPage(t, [GOOGLE]);
    await ctx.openGear();
    await ctx.press("google", "Add account");
    assert.equal(ctx.status(), "Opening Google's sign-in...");
    const shown = new ctx.window.Event("pageshow");
    Object.defineProperty(shown, "persisted", { value: true });   // the browser's back-forward cache
    ctx.window.dispatchEvent(shown);
    await ctx.settle(20);
    assert.equal(ctx.status(), "", "no longer opening the sign-in");
    await ctx.press("google", "Add account");
    assert.equal(ctx.posted("/api/connected/start").length, 2, "the press sent, not refused as a tab going away");
  });

  test("a OneDrive card's Connect and Your accounts are one sender: a press in the dialog while the tab goes sends nothing", async (t) => {
    const ctx = await gatheringPage(t, [GOOGLE, ROLL]);
    const connect = [...ctx.document.querySelectorAll(".gather-card-onedrive button")].find((b) => b.textContent === "Connect a OneDrive account");
    click(ctx.window, connect);
    await ctx.settle(60);
    assert.deepEqual(ctx.posted("/api/connected/start").map((c) => c.body), [{ service: "microsoft", next: GATHERING }],
                     "begun on the card: back on the step, no dialog named");
    assert.equal(ctx.said(), "Opening Microsoft's sign-in...", "said on the step");
    await ctx.openGear();
    await ctx.press("google", "Add account");
    assert.equal(ctx.posted("/api/connected/start").length, 1, "the dialog's press is not sent while the tab goes");
    assert.equal(ctx.status(), "This tab is going to the sign-in.");
  });

  test("a family member's name typed after a tab switch keeps the focus when the list read again is drawn", async (t) => {
    const ctx = await gatheringPage(t, [GOOGLE]);
    await ctx.openGear();
    const box = () => ctx.dialog().querySelector('.connected-service[data-service="microsoft"] .connected-add');
    const family = box().querySelector('input[value="family"]');
    family.checked = true;
    family.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await ctx.settle(20);
    const name = box().querySelector(".connected-whose-name");
    name.focus();
    name.value = "Plo";
    name.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    name.setSelectionRange(3, 3);
    await ctx.focus();   // back from the other tab: the list read again, the dialog drawn again
    const after = box().querySelector(".connected-whose-name");
    assert.notEqual(after, name, "drawn again");
    assert.equal(ctx.document.activeElement, after, "the field still has the focus: the next keystrokes land in it");
    assert.deepEqual([after.value, after.selectionStart], ["Plo", 3], "what was typed, the caret where it was");
  });

  test("the dialog put away mid-Remove and opened again: a second press waits, then the list is read after the write", async (t) => {
    const held = [GOOGLE];
    let answerRemove = null;
    const ctx = await gatheringPage(t, held);
    ctx.server.first("/api/connected/remove", () => new Promise((resolve) => {
      answerRemove = () => { held.splice(0, 1); resolve({ success: true, changed: 1, revoked: true, said: null }); };
    }));
    ctx.dialogs.answer = true;
    await ctx.openGear();
    await ctx.press("google", "Remove", 2);
    ctx.key(ctx.dialog().querySelector("button"), "Escape");
    await ctx.settle(20);
    assert.equal(ctx.dialog(), null, "Escape puts it away");
    await ctx.openGear();
    await ctx.press("google", "Remove", 2);
    assert.equal(ctx.posted("/api/connected/remove").length, 1, "a second Remove went while the first was unanswered");
    assert.equal(ctx.status(), "Wait for the last change to be answered.");
    answerRemove();
    await ctx.settle(60);
    assert.deepEqual(ctx.rows("google"), [], "read again after the write");
  });
});

// ---- Sign-in and doors keeps the services' clients (web/workbench/connected.js) ------------------------------------------------

const PAGE = "/ridge-track/workbench/";
const AT = `http://localhost:8090${PAGE}#admin/people/signin`;
const REMOTE = `https://desktop-pc.example-tailnet.ts.net:8443${PAGE}#admin/people/signin`;

function doorsServer(clients = { google: { client_id: "g-id", secret_set: true } }, me = null) {
  const server = new FakeServer().on("/api/databases", { databases: ["ridge-track"] })
    .on("/api/server", { version: "test" })
    .on("/api/accounts/events", { success: true, events: [], kinds: [], kept_days: 365 })
    .on("/api/accounts/sign-in-providers", { success: true, providers: {}, redirect_uris: [] })
    .on("/api/accounts", { success: true, people: [], libraries: [] }).on("/api/activity/home", { success: true, doors: [] });
  if (me) server.on("/api/me", me);
  return connectedRoutes(server, [account(11, "google", "wren.holloway@example.com")], { clients });
}

async function doorsPage(t, server, url = AT) {
  const ctx = await loadApp("workbench", { t, url, server });
  await flush(ctx.window, 10);
  const { document, window } = ctx;
  ctx.section = () => document.querySelector(".settings-connected");
  ctx.status = () => document.querySelector(".connected-status").textContent;
  ctx.box = (service) => document.querySelector(`.connected-client[data-client="${service}"]`);
  ctx.posted = (path) => server.calls.filter((c) => c.url.endsWith(path) && c.method === "POST");
  ctx.save = async () => {
    click(window, [...ctx.box("microsoft").querySelectorAll("button")].find((b) => b.textContent === "Save client"));
    await flush(window, 10);
  };
  ctx.type = (input, text) => {
    input.value = text;
    input.dispatchEvent(new window.Event("input", { bubbles: true }));
  };
  return ctx;
}

describe("Sign-in and doors keeps each service's client, and points at the gear", () => {
  test("this PC: no account listed, the gear named; Microsoft's client not set says so, open, and takes one", async (t) => {
    const server = doorsServer();
    const ctx = await doorsPage(t, server);
    assert.match(ctx.section().textContent, /added, signed in again and removed with the gear, Your accounts, on a gathering's Select step/);
    assert.equal(ctx.section().querySelector(".connected-account"), null, "no account listed here");
    assert.ok(!server.urls().some((u) => /\/api\/connected(\?|$)/.test(u.replace(/^https?:\/\/[^/]+/, ""))), "nor read");
    assert.ok(ctx.box("microsoft").open);
    assert.match(ctx.box("microsoft").textContent, /No Microsoft client is set on this PC: add its client ID and secret here first/);
    assert.match(ctx.box("microsoft").textContent, /http:\/\/localhost:8090\/api\/connected\/microsoft\/callback/);
    assert.equal(ctx.box("google").textContent, "The Google client is set on this PC, above (Sign in with Google uses it too).");
    const [id, secret] = ctx.box("microsoft").querySelectorAll("input");
    ctx.type(id, "ms-client");
    ctx.type(secret, "ms-secret");
    await ctx.save();
    assert.deepEqual(ctx.posted("/api/connected/clients").map((c) => c.body),
                     [{ service: "microsoft", client_id: "ms-client", client_secret: "ms-secret" }]);
    assert.equal(ctx.status(), "The Microsoft client is set.");
    assert.match(ctx.box("microsoft").textContent, /The Microsoft client is set on this PC/);
  });

  test("a client save refused keeps what was typed, and a read again keeps a half-typed client", async (t) => {
    const server = doorsServer();
    server.first((url, body) => url.endsWith("/api/connected/clients") && Boolean(body),
                 answer(400, { success: false, error: "Paste the Microsoft client ID and secret as they are given." }));
    const ctx = await doorsPage(t, server);
    ctx.type(ctx.box("microsoft").querySelectorAll("input")[0], "ms client");
    ctx.type(ctx.box("microsoft").querySelectorAll("input")[1], "ms-secret");
    await ctx.save();
    assert.equal(ctx.status(), "Paste the Microsoft client ID and secret as they are given.");
    assert.deepEqual([...ctx.box("microsoft").querySelectorAll("input")].map((i) => i.value), ["ms client", "ms-secret"]);
    await pageExports(ctx.window, "web/workbench/connected.js").readClients();
    await flush(ctx.window, 6);
    assert.deepEqual([...ctx.box("microsoft").querySelectorAll("input")].map((i) => i.value), ["ms client", "ms-secret"]);
  });

  test("a client changed in another tab reaches this one, and Save pairs the new ID with the new secret", async (t) => {
    const clients = { google: { client_id: "g-id", secret_set: true }, microsoft: { client_id: "old-id", secret_set: true } };
    const ctx = await doorsPage(t, doorsServer(clients));
    clients.microsoft = { client_id: "new-id", secret_set: true };
    await pageExports(ctx.window, "web/workbench/connected.js").readClients();
    await flush(ctx.window, 6);
    assert.equal(ctx.box("microsoft").querySelectorAll("input")[0].value, "new-id", "the other tab's client ID was not drawn");
    ctx.type(ctx.box("microsoft").querySelectorAll("input")[1], "new-secret");
    await ctx.save();
    assert.deepEqual(ctx.posted("/api/connected/clients").map((c) => c.body),
                     [{ service: "microsoft", client_id: "new-id", client_secret: "new-secret" }]);
  });

  test("a clients' read that fails says so where the clients are", async (t) => {
    const server = doorsServer();
    server.first("/api/connected/clients", answer(503, { success: false, error: "The clients file cannot be read." }));
    const ctx = await doorsPage(t, server);
    assert.match(ctx.section().textContent, /The clients file cannot be read\./);
  });

  test("the private remote door: the admin signed in reads and sets the clients as at this PC", async (t) => {
    // DECISIONS 2026-12-20: the admin signed in at the private door has this PC's powers, but its desktop.
    const server = doorsServer(undefined, REMOTE_ME);
    const ctx = await doorsPage(t, server, REMOTE);
    assert.ok(server.urls().some((u) => u.includes("/api/connected/clients")));
    assert.ok(ctx.box("microsoft"));
    assert.doesNotMatch(ctx.section().textContent, /set by an admin/);
  });
});

describe("a callback with no page of its own lands on Sign-in and doors", () => {
  test("the library chosen at / opens Sign-in and doors, which says what happened once, and takes the words out", async (t) => {
    // The server sent /workbench/?connected=expired&service=google#admin/people/signin on to / with page=workbench (workbench_routes).
    const root = await loadApp("tagpup", { t, server: doorsServer(),
      url: "http://localhost:8090/?connected=expired&service=google&page=workbench#admin/people/signin" });
    const { libraryAddress } = pageExports(root.window, "web/common/library.js");
    const address = libraryAddress("ridge-track");
    assert.equal(address, `${PAGE}?connected=expired&service=google#admin/people/signin`);
    const landed = await doorsPage(t, doorsServer(), `http://localhost:8090${address}`);
    assert.equal(landed.status(), SAID.expired);
    assert.equal(landed.window.location.search, "");
    assert.equal(landed.window.location.hash, "#admin/people/signin");
  });

  test("a phone sent back from a service's sign-in to the workbench stays on it, with the callback's words", async (t) => {
    const aPhone = (window) => { window.matchMedia = (query) => ({ matches: query === "(hover: none) and (pointer: coarse)", media: query }); };
    const server = new FakeServer().on("/api/databases", { databases: ["ridge-track"] }).on("/api/taxonomy/tree", [])
      .on("/api/settings", { library: "ridge-track", stamped: true, groups: [] });
    const gone = (ctx) => ctx.document.documentElement.style.visibility === "hidden";
    const plain = await loadApp("tagpup", { t, server, url: "http://localhost:8090/ridge-track/", before: aPhone });
    assert.ok(gone(plain), "a phone opening the desktop page is still sent to the phone's");
    const back = await loadApp("tagpup", { t, server, before: aPhone,
      url: "http://localhost:8090/ridge-track/?page=workbench&connected=ok&service=google" });
    assert.ok(!gone(back), "the workbench's address was sent away");
    assert.equal(back.window.location.search, "?page=workbench&connected=ok&service=google");
  });
});
