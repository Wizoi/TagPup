/**
 * Owner scenario V67: the owner gathers from two Google accounts on a gathering's Select step on the TagPup page
 * (docs/plans/gather-redesign.md, W3b; DECISIONS 2026-12-19, "GOOGLE PHOTOS SOURCES ARE PER ACCOUNT"). Each connected
 * Google account has its own card naming it, with its own Look in / Pick more and the line of its own source, the source
 * row of (gathering, account); no account select. Picking in account B's card runs B's source alone and says it on B's
 * card while A's card keeps what A brought in; a picker of A still open when B is pressed stays in its own window; rapid
 * presses on both cards start each account's session once. One account's ask for its picks refused is said on that
 * account's card, naming it and the press that picks again, until that card is pressed; an account to sign in again
 * meanwhile says so once, signed in again in Your accounts. An account removed meanwhile keeps its card's past result
 * with no verb; Connect another Google account opens Your accounts over this page (the gear's dialog, an admin's alone),
 * and the new account's card shows when the page has the focus back, with no reload. A second admin opening the first's
 * gathering sees each source on the first admin's connection as a card of its own with its result and no verb, named as
 * the server names its sender ("Google account, connected by <them>"), its sentence as sent ("Needs signing in again by
 * <them>"), never rebuilt in the page (docs/plans/connections-per-admin.md, C2). Every name and address is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { answer, click, closeAllApps, testClock } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const A = { id: 4, service: "google", account_name: "wren.ashby@example.net", for_name: null, status: "connected" };
const B = { id: 9, service: "google", account_name: "tamsin.oakes@example.com", for_name: "Tamsin Oakes", status: "connected" };
const C = { id: 11, service: "google", account_name: "jory.penhale@example.org", for_name: null, status: "connected" };
const DRIVE = { id: 7, service: "microsoft", account_name: "wren.ashby@example.org", for_name: null, status: "connected" };

const gathering = (added) => ({
  id: 3, folder: "D:\\Pictures\\2026-06-14 Harbour Day", folder_name: "2026-06-14 Harbour Day", planned: null,
  window_start: "2026-06-13T23:00:00Z", window_end: "2026-06-15T22:59:59Z", zone: "Europe/London", sources: [],
  counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0 }, created_at: "2026-06-16T09:00:00Z",
  finished_at: null, cancelled_at: null, open: true, contributors: [], added,
});
const picker = (account, state, fetched = 0) => ({ source: "google_picker", account_id: account, connection: "yours", folder: null, folder_name: null, state,
  said: null, fetched, seen: 0, failed: 0, updated_at: "2026-06-16T09:00:00Z", held: { library: 0, here: 0, gatherings: [] } });
const session = (account) => ({ success: true, session: `s-${account}`, picker_uri: `https://photos.google.com/picker/s-${account}`,
  poll_after: 5, source: picker(account, "waiting") });

/** The TagPup page on gathering 3, its sources as `ctx.g.held` says, the accounts as `ctx.accounts` says. */
async function open(t, { added, accounts = [A, B, DRIVE] }) {
  const windows = [];
  const ctx = await loadViewPage(t, {
    search: "?view=gathering&value=3",
    before: (window) => {
      window.open = (url, name, features) => {
        const made = { url, name, features, opener: {}, closed: false, location: { href: "" }, close() { this.closed = true; } };
        windows.push(made);
        return made;
      };
    },
    onIds: () => ({ source: {}, total: 0, ids: [], videos: [], complete: true, of: 0, months: [], undated: 0 }),
    onCards: (asked) => ({ cards: asked.map((each) => cardOf(each)) }),
  });
  ctx.g = { held: gathering(added) };
  ctx.accounts = accounts;
  ctx.windows = windows;
  ctx.server.first("/api/gather/one", () => ({ success: true, gathering: ctx.g.held, fetching: false }))
    .first("/api/connected", () => (ctx.accounts === null ? answer(503, { success: false, error: "The accounts are not readable now." })
      : { success: true, accounts: ctx.accounts, said: null, can_return: true, no_address: "" }))
    .first(/\/api\/drop$/, () => ({ success: true, links: [] }))
    .first("/api/gather/google/session", (url, body) => {   // the server puts the account's source, waiting, before it answers
      const g = ctx.g.held;
      ctx.g.held = gathering([...g.added.filter((each) => each.account_id !== body.account), picker(body.account, "waiting")]);
      return session(body.account);
    })
    .first("/api/gather/fetch", () => ({ success: true, fetching: true }));
  ctx.posts = (route) => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes(route)).map((call) => call.body);
  ctx.googleCards = () => [...ctx.document.querySelectorAll(".gather-card-google")];
  ctx.card = (account) => ctx.document.querySelector(`.gather-card-google[data-account="${account}"]`);
  ctx.line = (account) => ctx.card(account).querySelector(".gather-card-line").textContent;
  ctx.button = (account) => ctx.card(account).querySelector("button");
  ctx.said = () => ctx.document.getElementById("gather-select-said").textContent;
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(100);
  return ctx;
}

describe("gathering from two Google accounts", () => {
  test("a card each naming its account; picking in B's card runs B's source alone, said on B's card, A's result kept", async (t) => {
    const ctx = await open(t, { added: [picker(4, "done", 12)] });
    assert.equal(ctx.googleCards().length, 2, "one Google Photos card per connected Google account");
    assert.equal(ctx.document.querySelector(".gather-card-google select"), null, "no account select");
    assert.equal(ctx.card(4).getAttribute("aria-label"), "Google Photos, wren.ashby@example.net");
    assert.match(ctx.card(9).textContent, /tamsin\.oakes@example\.com \(Tamsin Oakes\)/, "the card names its account and whose it is");
    assert.equal(ctx.line(4), "Brought in 12.");
    assert.equal(ctx.line(9), "Not looked in yet.");
    assert.equal(ctx.button(4).textContent, "Pick more in Google Photos");

    click(ctx.window, ctx.button(9));
    await ctx.settle(100);
    assert.deepEqual(ctx.posts("/api/gather/google/session"), [{ gathering: 3, account: 9 }], "B's session alone");
    assert.deepEqual(ctx.windows.map((w) => [w.name, w.location.href]), [["tagpup-google-picker-9", "https://photos.google.com/picker/s-9/autoclose"]]);
    assert.equal(ctx.line(9), "Waiting for your picks.");
    ctx.g.held = gathering([picker(4, "done", 12), picker(9, "done", 5)]);   // Done pressed in B's window
    await ctx.settle(5100);
    const asked = ctx.posts("/api/gather/fetch");
    assert.ok(asked.length >= 2, "B's picks asked for until they came");
    assert.ok(asked.every((body) => body.account === 9 && body.source === "google_picker" && !("again" in body)), "only B's source runs, never sent again");
    assert.equal(ctx.line(9), "Brought in 5.", "B's line on B's card");
    assert.equal(ctx.line(4), "Brought in 12.", "A's past result stays on A's card");
    const after = asked.length;
    await ctx.settle(15000);
    assert.equal(ctx.posts("/api/gather/fetch").length, after, "the poller stopped once B's source was done");
  });

  test("rapid presses on both cards start each once; A's picker still open when B is pressed stays in its own window", async (t) => {
    const ctx = await open(t, { added: [] });
    const [a, b] = [ctx.button(4), ctx.button(9)];
    click(ctx.window, a);
    click(ctx.window, a);
    click(ctx.window, b);
    click(ctx.window, b);
    await ctx.settle(100);
    assert.deepEqual(ctx.posts("/api/gather/google/session"), [{ gathering: 3, account: 4 }, { gathering: 3, account: 9 }], "each account's session once");
    assert.deepEqual(ctx.windows.map((w) => [w.name, w.location.href]), [
      ["tagpup-google-picker-4", "https://photos.google.com/picker/s-4/autoclose"],
      ["tagpup-google-picker-9", "https://photos.google.com/picker/s-9/autoclose"]], "B's press leaves A's picker as it was");
    assert.ok(!ctx.windows[0].closed, "A's window still open");

    ctx.g.held = gathering([picker(4, "waiting"), picker(9, "done", 3)]);   // B's Done pressed; A still picking
    ctx.windows[1].closed = true;
    await ctx.settle(5100);
    assert.ok(ctx.posts("/api/gather/fetch").some((body) => body.account === 4), "A's picks still asked for");
    assert.equal(ctx.line(9), "Brought in 3.");
    const before = ctx.posts("/api/gather/fetch").filter((body) => body.account === 9).length;
    await ctx.settle(5100);
    assert.equal(ctx.posts("/api/gather/fetch").filter((body) => body.account === 9).length, before, "B done: no longer asked");

    ctx.windows[0].closed = true;   // A's window closed with nothing picked
    await ctx.settle(20000);
    assert.equal(ctx.said(), "Google's window was closed with nothing picked for wren.ashby@example.net: press Look in Google Photos to pick.");
    const stopped = ctx.posts("/api/gather/fetch").length;
    await ctx.settle(15000);
    assert.equal(ctx.posts("/api/gather/fetch").length, stopped, "the poller stopped");
  });

  test("one account's refused ask lets that account go, said on its card with the press to make; the other's poller goes on", async (t) => {
    const ctx = await open(t, { added: [] });
    ctx.server.first("/api/gather/fetch", (url, body) => (body.account === 9
      ? answer(503, { success: false, error: "Google did not answer." }) : { success: true, fetching: true }));
    click(ctx.window, ctx.button(4));
    click(ctx.window, ctx.button(9));
    await ctx.settle(100);
    const problem = (account) => ctx.card(account).querySelector(".gather-problem");
    assert.equal(problem(9) && problem(9).textContent, "Google did not answer. The picks of tamsin.oakes@example.com (Tamsin Oakes) "
      + "were not asked for: press Pick more in Google Photos to pick again.", "B's refusal on B's card, naming it and the press");
    assert.equal(problem(4), null, "A's card says nothing of B's refusal");
    assert.doesNotMatch(ctx.said(), /Google did not answer/, "the step's own line is not where an account's refusal is said");
    const before = ctx.posts("/api/gather/fetch").filter((body) => body.account === 4).length;
    ctx.g.held = gathering([picker(4, "done", 7), picker(9, "waiting")]);   // Done pressed in A's window
    await ctx.settle(5100);
    assert.ok(ctx.posts("/api/gather/fetch").filter((body) => body.account === 4).length > before, "A's poller went on");
    assert.equal(ctx.line(4), "Brought in 7.", "A's Done read");
    assert.equal(ctx.posts("/api/gather/google/session").filter((body) => body.account === 4).length, 1, "A's session not started again");
    assert.equal(ctx.posts("/api/gather/fetch").filter((body) => body.account === 9).length, 1, "B asked once, then let go");
    assert.ok(problem(9), "B's refusal stays on its card while A's picks come in");

    ctx.server.first("/api/gather/fetch", () => ({ success: true, fetching: true }));
    click(ctx.window, ctx.button(9));
    await ctx.settle(100);
    assert.equal(problem(9), null, "B pressed again: its refusal is gone");
  });

  test("an account refused its ask and turned away by Google meanwhile: its card says to sign it in again once", async (t) => {
    const ctx = await open(t, { added: [] });
    ctx.server.first("/api/gather/fetch", (url, body) => {
      if (body.account !== 9) return { success: true, fetching: true };
      ctx.accounts = [A, { ...B, status: "needs_sign_in" }, DRIVE];   // its token refused by another gathering's fetch
      return answer(503, { success: false, error: "Google did not answer." });
    });
    click(ctx.window, ctx.button(9));
    await ctx.settle(100);
    ctx.window.dispatchEvent(new ctx.window.FocusEvent("focus"));   // the accounts read again
    await ctx.settle(100);
    assert.deepEqual([...ctx.card(9).querySelectorAll(".gather-problem")].map((each) => each.textContent),
      ["The picks of tamsin.oakes@example.com (Tamsin Oakes) were not asked for.",
        "This account needs signing in again in Your accounts."], "signing in again said once, no press offered");
    assert.deepEqual([...ctx.card(9).querySelectorAll("button")].map((b) => b.textContent), ["Your accounts", "Connect another Google account"],
      "no verb while it needs signing in: Your accounts signs it in again");
  });

  test("two sources whose accounts are gone while the accounts are unread: each card says so", async (t) => {
    const ctx = await open(t, { added: [picker(4, "done", 12), picker(9, "done", 5)], accounts: null });
    for (const account of [4, 9]) assert.match(ctx.card(account).textContent, /The accounts are not readable now\./, `card ${account} says it`);
  });

  test("an account removed meanwhile keeps its result with no verb; Connect another Google account opens Your accounts", async (t) => {
    const ctx = await open(t, { added: [picker(4, "done", 12)] });
    const connect = [...ctx.document.querySelectorAll(".gather-card-google button")].find((b) => b.textContent === "Connect another Google account");
    assert.ok(connect, "Connect another Google account on the Select step");
    assert.equal(ctx.googleCards().at(-1).contains(connect), true, "under the last Google card");
    assert.equal(connect.dataset.needs, "admin", "a role that cannot connect sees none (web/common/me.js)");
    click(ctx.window, connect);
    await ctx.settle(100);
    assert.ok(ctx.document.querySelector(".accounts-dialog"), "Your accounts over this page, never Settings in another window");
    assert.deepEqual(ctx.windows, [], "no window opened");
    ctx.window.stillThisPage = true;

    ctx.accounts = [B, C, DRIVE];   // A removed and C connected in another tab
    ctx.window.dispatchEvent(new ctx.window.FocusEvent("focus"));
    await ctx.settle(100);
    assert.equal(ctx.window.stillThisPage, true, "no reload");
    assert.deepEqual(ctx.googleCards().map((card) => card.dataset.account), ["9", "11", "4"]);
    assert.equal(ctx.button(11).textContent, "Look in Google Photos", "the new account's card");
    assert.equal(ctx.line(4), "Brought in 12.", "the removed account's past result");
    assert.match(ctx.card(4).textContent, /no longer connected/);
    assert.deepEqual([...ctx.card(4).querySelectorAll("button")].map((b) => b.textContent), ["Connect another Google account"],
      "and no verb: the last card's Connect alone");
  });

  test("another admin's sources: a card each with its result and no verb, named as the server sends its sender", async (t) => {
    const drive = { source: "onedrive", account_id: 22, connection: "another", past: false, folder: "", folder_name: "", state: "stopped",
      said: "Needs signing in again by Ada Warden.", fetched: 3, seen: 0, failed: 0, updated_at: "2026-06-16T09:00:00Z",
      held: { library: 0, here: 0, gatherings: [] } };
    const ctx = await open(t, { added: [{ ...picker(21, "done", 6), connection: "another" }, drive], accounts: [] });
    ctx.g.held.contributors = [
      { id: 1, display_name: "Google account, connected by Ada Warden", person_id: null, source: "google_picker", account_id: 21 },
      { id: 2, display_name: "Microsoft account, connected by Ada Warden", person_id: null, source: "onedrive", account_id: 22 }];
    await ctx.module("gathering-head.js").readHead();
    await ctx.settle(100);
    const google = ctx.card(21);
    assert.equal(google.getAttribute("aria-label"), "Google Photos, Google account, connected by Ada Warden");
    assert.equal(google.querySelector(".gather-card-account").textContent, "Google account, connected by Ada Warden", "its sender as sent");
    assert.equal(ctx.line(21), "Brought in 6.", "its result");
    assert.deepEqual([...google.querySelectorAll("button")].map((b) => b.textContent), ["Connect a Google account"],
      "no verb: the admin's own Connect alone, the last card's");
    const onedrive = ctx.document.querySelector('.gather-card-onedrive[data-account="22"]');
    assert.equal(onedrive.getAttribute("aria-label"), "OneDrive, Microsoft account, connected by Ada Warden");
    assert.match(onedrive.textContent, /Microsoft account, connected by Ada Warden/);
    assert.match(onedrive.textContent, /Stopped: Needs signing in again by Ada Warden\./, "its sentence as sent");
    assert.equal(onedrive.querySelector("button"), null, "no verb, no Sign in again: the other admin's to do");
    assert.doesNotMatch(ctx.document.getElementById("gather-select-cards").textContent, /no longer connected/);
  });

  test("no Google account connected: one card saying so, with Connect a Google account", async (t) => {
    const ctx = await open(t, { added: [], accounts: [DRIVE] });
    assert.equal(ctx.googleCards().length, 1);
    const card = ctx.googleCards()[0];
    assert.match(card.textContent, /No Google account is connected\./);
    assert.equal(card.querySelector("button").textContent, "Connect a Google account");
  });
});
