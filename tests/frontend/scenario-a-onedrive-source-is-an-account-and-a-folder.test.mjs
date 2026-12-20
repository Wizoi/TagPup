/**
 * Owner scenario V68: the owner brings in a gathering's OneDrive photos on its Select step on the TagPup page
 * (docs/plans/gather-redesign.md, W4; DECISIONS 2026-12-19, "A ONEDRIVE SOURCE IS AN ACCOUNT AND A FOLDER, LOCKED WHEN IT
 * IS ADDED, WITH ONE ACTION"). Each Microsoft connection has its own card naming its account and the one folder it scans,
 * with one verb, Bring in new photos: no count, no Look again, no folder chooser on a chosen connection. Presses sent fast,
 * or while its photos come in, start nothing new. A connection just signed in waits for its folder, chosen once: Use
 * Camera Roll, or Choose another folder... and Use this folder, or Remove this connection (the account connected again
 * for the folder its first connection scans, refused). The same account connected again for another folder is a
 * second card, each card's name then carrying its folder. A gathering whose source scanned a folder its connection no longer scans (the owner's gathering 4) shows
 * that past result under the card with no verb of its own; a source whose connection was removed keeps a card
 * of its own with its result and no verb, as a Google account's does (V67). Back from a connection's sign-in, the callback's sentence is
 * said on the Select step once and taken out of the address. The server's own replies are the fixtures
 * (tests/test_the_gathering_start_replies.py, tests/test_a_fetch_names_who_holds_what_it_skipped.py). Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { click, closeAllApps, answer, testClock } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const fixture = (name) => JSON.parse(fs.readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf8"));
const START = fixture("gather_start_replies.json");
const HELD = fixture("gather_held_replies.json");
/** A connection as the server lists it (the choose route's reply: connected_accounts.connection). */
const KEPT = START.onedrive_choose.reply.account;
const ROLL = { ...KEPT, id: 7, folder: "", folder_name: "" };
const SHARED = { ...KEPT, id: 8 };
const UNCHOSEN = { ...KEPT, id: 9, folder: null, folder_name: null };
const NOTHING_HELD = { library: 0, here: 0, gatherings: [] };
/** A OneDrive source of the gathering as the server shows it (gatherings.one's `added`). */
const row = (extra) => ({ ...HELD.onedrive_held_open, account_id: 7, held: NOTHING_HELD, seen: 0, ...extra });
const SAID_CANCELLED = "The Microsoft sign-in was cancelled. Nothing was connected.";

const gathering = (id, counts = {}, added = []) => ({
  id, folder: "D:\\Pictures\\2026-06-14 Harbour Day", folder_name: "2026-06-14 Harbour Day", planned: null,
  window_start: "2026-06-13T23:00:00Z", window_end: "2026-06-15T22:59:59Z", zone: "Europe/London", sources: [],
  counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0, ...counts }, created_at: "2026-06-16T09:00:00Z",
  finished_at: null, cancelled_at: null, open: true, contributors: [], added,
});

/** The TagPup page on gathering `held`, the connections as `ctx.accounts` says. */
async function open(t, { held, accounts, search = "" }) {
  const ctx = await loadViewPage(t, {
    search: `?view=gathering&value=${held.id}${search}`,
    onIds: () => ({ source: {}, total: 0, ids: [], videos: [], complete: true, of: 0, months: [], undated: 0 }),
    onCards: (asked) => ({ cards: asked.map((each) => cardOf(each)) }),
  });
  ctx.g = { held };
  ctx.accounts = accounts;
  ctx.server.first("/api/gather/one", () => ({ success: true, gathering: ctx.g.held, fetching: false }))
    .first("/api/connected", (url) => ({ success: true, accounts: ctx.accounts, can_return: true, no_address: "",
      said: url.includes("said=cancelled") && url.includes("service=microsoft") ? SAID_CANCELLED : null }))
    .first(/\/api\/drop$/, () => ({ success: true, links: [] }))
    .first("/api/gather/fetch", () => START.onedrive_bring_in.reply);
  ctx.posts = (route) => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes(route)).map((call) => call.body);
  ctx.asked = (route) => ctx.server.calls.filter((call) => call.url.includes(route)).map((call) => call.url);
  ctx.cards = () => [...ctx.document.querySelectorAll(".gather-card-onedrive")];
  ctx.line = (card) => card.querySelector(".gather-card-line").textContent;
  ctx.buttons = (card) => [...card.querySelectorAll("button")].map((b) => b.textContent);
  ctx.button = (card, words) => [...card.querySelectorAll("button")].find((b) => b.textContent === words);
  ctx.said = () => ctx.document.getElementById("gather-select-said").textContent;
  ctx.selectShown = () => !ctx.document.getElementById("gather-select").classList.contains("hidden");
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(100);
  return ctx;
}

describe("a OneDrive source is an account and a folder", () => {
  test("the card names its account and folder with one verb, Bring in new photos", async (t) => {
    const ctx = await open(t, { held: gathering(3), accounts: [ROLL] });
    const [card] = ctx.cards();
    assert.equal(ctx.cards().length, 1);
    assert.equal(card.getAttribute("aria-label"), "OneDrive: wren@example.org (Wren Ashby)", "the account named");
    assert.equal(ctx.line(card), "Camera Roll", "the folder it scans named");
    assert.deepEqual(ctx.buttons(card), ["Bring in new photos", "Connect a OneDrive account"], "one verb, and a connection more");
    assert.equal(card.querySelector("select"), null, "no account select");
    assert.doesNotMatch(card.textContent, /Found \d|Count again|Look again|Choose a folder/, "no count, no look again, no chooser");
    click(ctx.window, ctx.button(card, "Bring in new photos"));
    await ctx.settle(100);
    assert.deepEqual(ctx.posts("/api/gather/fetch"), [{ id: 3, source: "onedrive", account: 7, again: true }]);
    assert.equal(ctx.said(), "Bringing in from Camera Roll: only photos not brought in yet come.");
  });

  test("presses sent fast, or while its photos come in, start nothing new", async (t) => {
    const ctx = await open(t, { held: gathering(3), accounts: [ROLL] });
    ctx.server.first("/api/gather/fetch", () => {   // the server starts the source before it answers
      ctx.g.held = gathering(3, {}, [row({ state: "fetching", fetched: 12 })]);
      return START.onedrive_bring_in.reply;
    });
    const verb = () => ctx.button(ctx.cards()[0], "Bring in new photos");
    click(ctx.window, verb());
    click(ctx.window, verb());
    await ctx.settle(100);
    assert.equal(ctx.posts("/api/gather/fetch").length, 1, "two presses fast: one fetch");
    assert.match(ctx.cards()[0].textContent, /Bringing in: 12 so far/);
    assert.ok(verb().disabled, "no press while its photos come in (one from another tab: the server starts nothing new, I50)");
    await ctx.settle(4100);
    assert.equal(ctx.posts("/api/gather/fetch").length, 1, "the step's read while it runs sends no fetch");

    ctx.g.held = gathering(3, { pending: 30 }, [row({ state: "done", fetched: 30 })]);
    await ctx.settle(4100);
    assert.equal(ctx.line(ctx.cards()[0]), "Camera Roll");
    assert.match(ctx.cards()[0].textContent, /Brought in 30\./);
    assert.ok(!verb().disabled, "done: the one verb again, for what is new since");
  });

  test("a connection waiting for its folder: Use Camera Roll, or Choose another folder and Use this folder, once", async (t) => {
    const ctx = await open(t, { held: gathering(3), accounts: [UNCHOSEN] });
    let card = ctx.cards()[0];
    assert.equal(ctx.line(card), "Choose its folder");
    assert.deepEqual(ctx.buttons(card), ["Use Camera Roll", "Choose another folder…", "Remove this connection", "Connect a OneDrive account"],
      "no Bring in yet");
    assert.match(card.textContent, /once: it is kept for every gathering/);

    const root = { folder: { id: "b!drive7:root", name: "root", path: "" }, parent: null, photos: 0, more: false,
      folders: [{ id: "b!drive7:f-shared", name: "Shared regatta", child_count: 40 }] };
    const shared = { folder: { id: "b!drive7:f-shared", name: "Shared regatta", path: "/Shared regatta" }, parent: "b!drive7:root",
      photos: 40, more: false, folders: [] };
    ctx.server.first("/api/gather/onedrive/folders", (url) => ({ success: true, ...(url.includes("f-shared") ? shared : root) }));
    ctx.server.first("/api/gather/onedrive/choose", (url, body) => ({ ...START.onedrive_choose.reply,
      account: { ...START.onedrive_choose.reply.account, id: body.account } }));
    click(ctx.window, ctx.button(card, "Choose another folder…"));
    await ctx.settle(100);
    click(ctx.window, ctx.button(ctx.cards()[0], "Shared regatta (40)"));
    await ctx.settle(100);
    card = ctx.cards()[0];
    assert.match(card.textContent, /\/Shared regatta holds 40 photos and videos\./);
    const use = ctx.button(card, "Use this folder");
    click(ctx.window, use);
    click(ctx.window, use);
    await ctx.settle(100);
    assert.deepEqual(ctx.posts("/api/gather/onedrive/choose"), [{ account: 9, folder: "b!drive7:f-shared", folder_name: "/Shared regatta" }],
      "chosen once, by its reference");
    card = ctx.cards()[0];
    assert.equal(ctx.line(card), "/Shared regatta");
    assert.deepEqual(ctx.buttons(card), ["Bring in new photos", "Connect a OneDrive account"], "the folder kept: the one verb");
    assert.equal(ctx.said(), "/Shared regatta is this account's folder, for every gathering.");
  });

  test("Use Camera Roll chooses the Camera Roll; a second choice from another tab is refused, said", async (t) => {
    const ctx = await open(t, { held: gathering(3), accounts: [UNCHOSEN] });
    ctx.server.first("/api/gather/onedrive/choose", () => answer(START.onedrive_choose_kept.status, START.onedrive_choose_kept.reply));
    click(ctx.window, ctx.button(ctx.cards()[0], "Use Camera Roll"));
    await ctx.settle(100);
    assert.deepEqual(ctx.posts("/api/gather/onedrive/choose"), [{ account: 9, folder: "", folder_name: "" }]);
    assert.equal(ctx.said(), START.onedrive_choose_kept.reply.error, "the server's refusal said");
  });

  test("the account connected again for the folder it scans already, refused: Remove this connection lets that one go, once", async (t) => {
    const ctx = await open(t, { held: gathering(3), accounts: [ROLL, UNCHOSEN] });
    ctx.server.first("/api/gather/onedrive/choose", () => answer(START.onedrive_choose_same.status, START.onedrive_choose_same.reply))
      .first("/api/connected/remove", (url, body) => {
        ctx.accounts = ctx.accounts.filter((each) => each.id !== body.id);
        return START.onedrive_let_go.reply;
      });
    click(ctx.window, ctx.button(ctx.cards()[1], "Use Camera Roll"));
    await ctx.settle(100);
    assert.equal(ctx.said(), START.onedrive_choose_same.reply.error, "the refusal said");
    assert.equal(ctx.line(ctx.cards()[1]), "Choose its folder", "still waiting for its folder");
    const remove = ctx.button(ctx.cards()[1], "Remove this connection");
    assert.ok(remove, "its card offers Remove this connection");
    click(ctx.window, remove);
    click(ctx.window, remove);
    await ctx.settle(100);
    assert.deepEqual(ctx.posts("/api/connected/remove"), [{ id: 9 }], "Your accounts' own remove, once");
    assert.deepEqual(ctx.cards().map(ctx.line), ["Camera Roll"], "no card asks for a folder any more");
    assert.equal(ctx.said(), "The connection of wren@example.org (Wren Ashby) waiting for its folder is removed; its other connection is kept.",
      "nothing said of the account's access: removing TagPup there would end the connection kept");
    ctx.window.dispatchEvent(new ctx.window.FocusEvent("focus"));
    await ctx.settle(100);
    assert.deepEqual(ctx.cards().map(ctx.line), ["Camera Roll"], "read again: gone at the server too");
  });

  test("the account's only connection, waiting for its folder, removed: the service's sentence on its access said", async (t) => {
    const ctx = await open(t, { held: gathering(3), accounts: [UNCHOSEN] });
    ctx.server.first("/api/connected/remove", () => {
      ctx.accounts = [];   // the server forgets it: the list read after the change no longer holds it
      return START.onedrive_let_go.reply;
    });
    const remove = ctx.button(ctx.cards()[0], "Remove this connection");
    assert.ok(remove, "its card offers Remove this connection");
    click(ctx.window, remove);
    await ctx.settle(100);
    assert.equal(ctx.said(), START.onedrive_let_go.reply.said);
    assert.deepEqual(ctx.cards().map(ctx.line), ["No account connected"]);
  });

  test("the same account connected again for another folder shows two cards, each its own press", async (t) => {
    const ctx = await open(t, { held: gathering(3), accounts: [ROLL, SHARED] });
    const cards = ctx.cards();
    assert.equal(cards.length, 2, "a card per connection");
    assert.deepEqual(cards.map((card) => card.getAttribute("aria-label")),
                     ["OneDrive: wren@example.org (Wren Ashby) (Camera Roll)", "OneDrive: wren@example.org (Wren Ashby) (/Shared regatta)"],
                     "one account's two cards each name their folder");
    assert.deepEqual(cards.map(ctx.line), ["Camera Roll", "/Shared regatta"]);
    assert.deepEqual(cards.map(ctx.buttons), [["Bring in new photos"], ["Bring in new photos", "Connect a OneDrive account"]]);
    click(ctx.window, ctx.button(cards[1], "Bring in new photos"));
    click(ctx.window, ctx.button(cards[0], "Bring in new photos"));
    await ctx.settle(100);
    assert.deepEqual(ctx.posts("/api/gather/fetch").map((body) => body.account), [8, 7], "each connection's own source");
  });

  test("gathering 4's past folder source shows its result under the card, with no verb of its own", async (t) => {
    const ctx = await open(t, { held: gathering(4, { pending: 36 }, [row({ state: "done", fetched: 5 }),
      row({ folder: "b!drive7:f-regatta", folder_name: "/Regatta 2026", past: true, state: "done", fetched: 31 })]), accounts: [ROLL] });
    click(ctx.window, ctx.document.getElementById("btn-gather-step-select"));
    await ctx.settle(100);
    const [card] = ctx.cards();
    assert.equal(ctx.cards().length, 1, "the past source is no card of its own");
    assert.equal(ctx.line(card), "Camera Roll");
    assert.match(card.querySelector(".gather-card-text").textContent, /^Brought in 5\./, "the connection's own source");
    const past = card.querySelector(".gather-muted");
    assert.equal(past && past.textContent, "Earlier, from /Regatta 2026: Brought in 31.");
    assert.deepEqual(ctx.buttons(card), ["Bring in new photos", "Connect a OneDrive account"], "the past folder has no verb");
  });

  test("a source whose connection was removed keeps a card of its own with its result and no verb, as Google's does", async (t) => {
    const removed = [row({ account_id: 5, connection: "removed", state: "done", fetched: 5 }),
      row({ account_id: 5, connection: "removed", folder: "b!drive7:f-regatta", folder_name: "/Regatta 2026", past: true, state: "done", fetched: 31 })];
    const ctx = await open(t, { held: gathering(4, { pending: 36 }, removed), accounts: [ROLL] });   // connected again: a new id
    click(ctx.window, ctx.document.getElementById("btn-gather-step-select"));
    await ctx.settle(100);
    let cards = ctx.cards();
    assert.equal(cards.length, 3, "the connection's card, then a card per source of the removed one");
    assert.match(cards[0].textContent, /Nothing brought in yet/, "the new connection's own card holds none of them");
    assert.deepEqual(cards.slice(1).map(ctx.line), ["Camera Roll", "/Regatta 2026"], "each names the folder it read");
    for (const [card, brought] of [[cards[1], "Brought in 5."], [cards[2], "Brought in 31."]]) {
      assert.equal(card.querySelector(".gather-muted").textContent, "This Microsoft account is no longer connected.");
      assert.equal(card.querySelector(".gather-card-text").textContent, brought, "its result kept");
    }
    assert.deepEqual(cards.slice(1).map(ctx.buttons), [[], ["Connect a OneDrive account"]], "no verb of their own");

    ctx.accounts = [];   // the account connected again removed too
    ctx.window.dispatchEvent(new ctx.window.FocusEvent("focus"));
    await ctx.settle(100);
    cards = ctx.cards();
    assert.deepEqual(cards.map(ctx.line), ["Camera Roll", "/Regatta 2026", "No account connected"], "the results kept, no connection");
    assert.deepEqual(ctx.buttons(cards[2]), ["Connect a OneDrive account"]);
  });

  test("back from a connection's sign-in: the callback's sentence said on Select once, and taken out of the address", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 4 }), accounts: [ROLL], search: "&connected=cancelled&service=microsoft" });
    assert.ok(ctx.selectShown(), "back on the step the sign-in was begun on, though the gathering holds candidates");
    assert.equal(ctx.said(), SAID_CANCELLED);
    assert.equal(ctx.window.location.search, "?view=gathering&value=3", "the callback's words out of the address: a reload says nothing");
    assert.equal(ctx.asked("said=").length, 1, "its sentence asked once");
    ctx.window.dispatchEvent(new ctx.window.FocusEvent("focus"));
    await ctx.settle(100);
    assert.equal(ctx.asked("said=").length, 1, "a read again asks no sentence");
  });
});
