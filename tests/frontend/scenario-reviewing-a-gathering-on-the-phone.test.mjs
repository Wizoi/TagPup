/**
 * Owner scenario V54: the owner reviews a gathering's candidates on the phone (web/tagpup/mobile-review.js,
 * mobile-review-sends.js; docs/plans/event-gathering.md, F7). Review is an admin's tab; it lists the library's
 * gatherings, and one opened shows its candidates one at a time over the whole screen.
 *
 * - Rapid swipes: each candidate leaves at once, the decisions sent one at a time in the order made, said until answered.
 * - An action refused: one already filed into the event folder is said and stays as the server holds it; a server's
 *   sentence puts the candidate back at the front.
 * - Undo after the server answered: a kept one comes back pending, and so does a turned-down one (its held file kept).
 * - A stack shown as its members: Keep this one keeps it and turns down the rest, one act.
 * - The gathering switched mid-load: the first's reply, landing after the second is open, is not drawn.
 * - An empty queue says nothing is left; a finished gathering is not listed, and one finished on the desktop after the
 *   list was read is opened as finished, none of its candidates shown.
 * - A video's picture: said as being made and asked again while the server answers 202, then played over its poster;
 *   one that cannot be played shows its poster and the server's sentence. The card drawn again keeps its picture.
 * - The phone locked mid-swipe (a pointercancel) decides nothing; a decision that finds no network waits, said, and is
 *   sent once the phone is back online.
 *
 * The replies are the real routes' (fixtures/gather_review_replies.json, made by tests/test_the_phone_review_replies.py);
 * the decide route's are answered from them over a small model of the gathering. Every name is made up.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { FakeServer, answer, click, closeAllApps, loadApp, testClock } from "./harness.mjs";
import { PHONE_PAGE, el, settle, shown, tab } from "./phone-page.mjs";

/** mobile-review-picture.js's PICTURE_AGAIN_MS, and mobile-review-sends.js's REVIEW_CHANGED (the card drawn again). */
const PICTURE_AGAIN_MS = 2000;
const REVIEW_CHANGED = "tagpup:review-changed";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const R = JSON.parse(fs.readFileSync(path.join(import.meta.dirname, "fixtures", "gather_review_replies.json"), "utf8"));
const [IN_A, IN_B, OUTSIDE] = R.queue.candidates;
const param = (url, name) => new URL(url, "http://localhost").searchParams.get(name);

/** Six pending candidates of gathering 1 made from the real three, ids 1..6, the last out of the window. */
function model() {
  const shapes = [IN_A, IN_B, IN_A, IN_B, IN_A, OUTSIDE];
  return new Map(shapes.map((shape, i) => [i + 1, { ...shape, id: i + 1, original_name: `IMG_${String(i).padStart(4, "0")}.jpg`, status: "pending" }]));
}

/** The phone on library alpha, its gathering routes answered from `held` (the model); `decide` may answer otherwise. */
async function phone(t, { held = model(), decide = null, candidates = null } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["alpha"] })
    .on("/api/gather/one", (url) => ({ ...R.one, gathering: { ...R.one.gathering, id: Number(param(url, "id")) } }))
    .on("/api/gather/candidates", (url) => {
      if (candidates) { const own = candidates(url); if (own) return own; }
      if (param(url, "id") === "2") return R.empty;
      const stack = param(url, "stack");
      const all = [...held.values()];
      if (stack) return { ...R.reread, candidates: all.filter((c) => c.id === Number(stack) || c.stack === Number(stack)) };
      const pending = all.filter((c) => c.status === "pending");
      return { ...R.queue, candidates: pending.slice(0, Number(param(url, "limit"))), total: pending.length };
    })
    .on("/api/gather/decide", (url, body) => (decide ? Promise.resolve(decide(body)).then((own) => own ?? decided(body)) : decided(body)))
    .on(/\/api\/gather(\?|$)/, R.listed);
  function decided(body) {
      const moved = body.candidates.filter((id) => held.has(id) && !["imported", body.status].includes(held.get(id).status));
      for (const id of moved) held.get(id).status = body.status;
      return { ...R.approved, changed: moved.length, unchanged: body.candidates.filter((id) => !moved.includes(id)) };
  }
  const ctx = await loadApp("phone", { t, server, url: PHONE_PAGE });
  const press = async (element) => { click(ctx.window, element); await settle(ctx); };
  const swipe = (dx, end = "pointerup") => {
    const pointer = (type, x) => {
      const event = new ctx.window.MouseEvent(type, { bubbles: true, clientX: x, clientY: 300, button: 0 });
      Object.defineProperty(event, "pointerId", { value: 3 });
      Object.defineProperty(event, "pointerType", { value: "touch" });
      el(ctx, "review-card").dispatchEvent(event);
    };
    pointer("pointerdown", 200);
    pointer(end, 200 + dx);
  };
  return Object.assign(ctx, {
    held, press, swipe,
    keep: () => swipe(150),
    turnDown: () => swipe(-150),
    open: async (index = 1) => {
      await press(tab(ctx, "review"));
      await press(el(ctx, "review-list").querySelectorAll(".review-gathering")[index]);
    },
    name: () => (el(ctx, "review-card").classList.contains("hidden") ? "" : el(ctx, "review-card").querySelector(".review-name").textContent),
    count: () => el(ctx, "review-count").textContent,
    toasts: () => [...el(ctx, "edit-toasts").children].map((each) => each.textContent),
    decides: () => server.calls.filter((c) => c.url.includes("/api/gather/decide")).map((c) => [c.body.candidates, c.body.status]),
  });
}

/** A reply that waits until `release()` is called: a slow network. */
function held() {
  let release;
  const promise = new Promise((resolve) => { release = resolve; });
  return { promise, release };
}

describe("reviewing a gathering on the phone", () => {
  test("Review lists the gatherings; one opened fills the screen a candidate at a time, who sent it, from where, its marks, how many wait; Back returns", async (t) => {
    const ctx = await phone(t);
    await ctx.press(tab(ctx, "review"));
    assert.deepEqual(shown(ctx), ["review"]);
    const tiles = [...el(ctx, "review-list").querySelectorAll(".review-gathering")].map((b) => b.textContent);
    assert.deepEqual(tiles, ["Harbour Day0 to review", "Harbour Day1 to review"], "newest first, each with its pending");
    assert.ok(ctx.server.urls().every((u) => !u.includes("/api/gather") || u.startsWith("/alpha/")), "another library asked");

    await ctx.press(el(ctx, "review-list").querySelectorAll(".review-gathering")[1]);
    assert.ok(el(ctx, "tabs").classList.contains("hidden"), "the open gathering is over the whole screen");
    assert.equal(el(ctx, "review-heading").textContent, "Harbour Day");
    assert.equal(ctx.name(), "IMG_0000.jpg");
    assert.match(el(ctx, "review-card").textContent, /Sent by Wren Ashby, from Google Photos/);
    assert.equal(el(ctx, "review-card").querySelector("img").getAttribute("src"), "/alpha/api/gather/picture?candidate=1&view=full",
      "the picture asked of the library open, by the candidate's id");
    assert.match(el(ctx, "review-card").textContent, /Nov 22, 2026, 10:00 AM/, "taken in the gathering's zone");
    assert.equal(ctx.count(), "6 to review");
    for (let i = 0; i < 5; i++) {
      ctx.keep();
      await settle(ctx);
    }
    assert.equal(ctx.name(), "IMG_0005.jpg");
    assert.ok(el(ctx, "review-card").classList.contains("review-outside"), "one from outside the window dimmed");
    assert.match(el(ctx, "review-card").textContent, /Taken outside the event's dates/);

    await ctx.press(el(ctx, "bar-back"));
    assert.ok(!el(ctx, "review-list").classList.contains("hidden"), "Back returns to the list");
    assert.ok(!el(ctx, "tabs").classList.contains("hidden"));
  });

  test("rapid swipes: each leaves at once, sent one at a time in the order made, said as on their way until answered", async (t) => {
    const gates = [];
    const ctx = await phone(t, { decide: () => { const gate = held(); gates.push(gate); return gate.promise.then(() => null); } });
    await ctx.open();
    ctx.keep();
    ctx.turnDown();
    ctx.keep();
    ctx.turnDown();
    await settle(ctx);
    assert.equal(ctx.name(), "IMG_0004.jpg", "four swipes, four candidates gone at once");
    assert.equal(ctx.count(), "2 to review");
    assert.equal(ctx.decides().length, 1, "one decision out at a time");
    assert.equal(el(ctx, "review-sending").textContent, "Sending 4 decisions...");

    for (let i = 0; i < 4; i++) {
      gates[i].release();
      await settle(ctx);
    }
    assert.deepEqual(ctx.decides(), [[[1], "approved"], [[2], "rejected"], [[3], "approved"], [[4], "rejected"]]);
    assert.deepEqual([1, 2, 3, 4].map((id) => ctx.held.get(id).status), ["approved", "rejected", "approved", "rejected"]);
    assert.equal(el(ctx, "review-sending").textContent, "", "nothing left on its way");
    assert.equal(ctx.count(), "2 to review");
  });

  test("an action refused: a candidate already filed is said and stays filed; a server's sentence puts the candidate back", async (t) => {
    const ctx = await phone(t);
    await ctx.open();
    ctx.held.get(1).status = "imported";   // filed from the desktop meanwhile
    ctx.turnDown();
    await settle(ctx);
    assert.deepEqual(ctx.toasts(), ["IMG_0000.jpg was filed into the event folder, or is being filed: it stays as it is."]);
    assert.equal(ctx.held.get(1).status, "imported");
    assert.equal(ctx.name(), "IMG_0001.jpg", "the filed one is not offered again");
    assert.equal(ctx.count(), "5 to review");

    ctx.server.first("/api/gather/decide", answer(404, { success: false, error: "That gathering is not there any more." }));
    ctx.keep();
    await settle(ctx);
    assert.equal(ctx.toasts()[1], "That gathering is not there any more.");
    assert.equal(ctx.name(), "IMG_0001.jpg", "the candidate back at the front");
    assert.equal(ctx.count(), "5 to review");
    assert.equal(ctx.held.get(2).status, "pending");
  });

  test("undo after the server answered: a kept one comes back pending, and so does a turned-down one", async (t) => {
    const ctx = await phone(t);
    await ctx.open();
    ctx.keep();
    await settle(ctx);
    assert.equal(ctx.held.get(1).status, "approved");
    assert.equal(el(ctx, "review-undo").textContent, "Undo: Kept IMG_0000.jpg");
    await ctx.press(el(ctx, "review-undo"));
    assert.equal(ctx.held.get(1).status, "pending", "put back to pending at the server");
    assert.equal(ctx.name(), "IMG_0000.jpg");
    assert.equal(ctx.count(), "6 to review");

    ctx.turnDown();
    await settle(ctx);
    assert.equal(ctx.held.get(1).status, "rejected");
    assert.equal(el(ctx, "review-undo").textContent, "Undo: Turned down IMG_0000.jpg");
    await ctx.press(el(ctx, "review-undo"));
    assert.equal(ctx.held.get(1).status, "pending", "a turned-down one put back to pending like a kept one");
    assert.deepEqual(ctx.toasts(), []);
    assert.equal(ctx.name(), "IMG_0000.jpg");
    assert.equal(ctx.count(), "6 to review");
    assert.deepEqual(ctx.decides(), [[[1], "approved"], [[1], "pending"], [[1], "rejected"], [[1], "pending"]]);
  });

  test("a stack shown as its members: Keep this one keeps it and turns down the rest, one act", async (t) => {
    const stacked = model();
    for (const id of [1, 2, 3]) stacked.get(id).stack = 1;
    const ctx = await phone(t, { held: stacked });
    await ctx.open();
    await settle(ctx);
    const rows = [...el(ctx, "review-stack").querySelectorAll(".review-member")];
    assert.equal(rows.length, 3, "the stack's three members");
    await ctx.press(rows[1].querySelector(".review-keep-one"));
    assert.deepEqual(ctx.decides(), [[[2], "approved"], [[1, 3], "rejected"]]);
    assert.equal(ctx.name(), "IMG_0003.jpg", "the whole stack left the queue");
    assert.equal(ctx.count(), "3 to review");
    assert.equal(el(ctx, "review-undo").textContent, "Undo: Kept IMG_0001.jpg of its stack");
  });

  test("the gathering switched mid-load: the first's reply, landing after the second is open, is not drawn", async (t) => {
    const slow = held();
    const ctx = await phone(t, { candidates: (url) => (param(url, "id") === "1" && !param(url, "stack") && !slow.done
      ? slow.promise.then(() => { slow.done = true; return { ...R.queue, total: 3 }; }) : null) });
    await ctx.press(tab(ctx, "review"));
    await ctx.press(el(ctx, "review-list").querySelectorAll(".review-gathering")[1]);
    assert.equal(ctx.name(), "", "still reading");
    await ctx.press(el(ctx, "bar-back"));
    await ctx.press(el(ctx, "review-list").querySelectorAll(".review-gathering")[0]);
    slow.release();
    await settle(ctx);
    assert.equal(ctx.name(), "", "the first gathering's candidate drawn over the second");
    assert.equal(ctx.count(), "0 to review");
    assert.equal(el(ctx, "review-said").textContent, "Nothing left to review in Harbour Day.");
  });

  test("a finished gathering is not listed; one finished after the list was read opens as finished, no candidate shown", async (t) => {
    const finished = (g) => ({ ...g, finished_at: "2026-12-15T10:00:00Z" });
    let one = (url) => ({ ...R.one, gathering: { ...R.one.gathering, id: Number(param(url, "id")) } });
    const ctx = await phone(t);
    ctx.server.first("/api/gather/one", (url) => one(url));
    ctx.server.first(/\/api\/gather(\?|$)/, { ...R.listed, gatherings: [finished(R.listed.gatherings[0]), R.listed.gatherings[1]] });
    await ctx.press(tab(ctx, "review"));
    assert.deepEqual([...el(ctx, "review-list").querySelectorAll(".review-gathering")].map((b) => b.textContent),
      ["Harbour Day1 to review"], "the finished one is not listed");

    const answered = one;
    one = (url) => { const reply = answered(url); return { ...reply, gathering: finished(reply.gathering) }; };
    await ctx.press(el(ctx, "review-list").querySelectorAll(".review-gathering")[0]);
    assert.equal(ctx.name(), "", "none of a finished gathering's candidates shown");
    assert.equal(el(ctx, "review-said").textContent, "Harbour Day is finished: nothing more to review.");
    assert.ok(el(ctx, "review-keep").disabled);

    ctx.server.first(/\/api\/gather(\?|$)/, { ...R.listed, gatherings: R.listed.gatherings.map(finished) });
    await ctx.press(el(ctx, "bar-back"));
    assert.equal(el(ctx, "review-list").children.length, 0);
    assert.equal(el(ctx, "review-said").textContent, "No gathering to review in this library: start one on the desktop.");
  });

  test("an empty queue says nothing is left; Keep and Turn down do nothing", async (t) => {
    const ctx = await phone(t);
    await ctx.open(0);
    assert.equal(el(ctx, "review-said").textContent, "Nothing left to review in Harbour Day.");
    assert.ok(el(ctx, "review-card").classList.contains("hidden"));
    assert.ok(el(ctx, "review-keep").disabled && el(ctx, "review-reject").disabled && el(ctx, "review-undo").disabled);
    assert.deepEqual(ctx.decides(), []);
  });

  test("a video: said as being made while the server answers 202, asked again, then played over its poster; one that cannot play shows its poster and why", async (t) => {
    const [video] = R.video.candidates;
    const held = new Map([[1, { ...video, id: 1, status: "pending" }], [2, { ...video, id: 2, original_name: "VID_0002.mov", status: "pending" }]]);
    let making = 2;
    const ctx = await phone(t, { held });
    ctx.server.first("/api/gather/picture?candidate=2&view=full", answer(400, { success: false, error: "It is no video." }));
    ctx.server.first("/api/gather/picture?candidate=1&view=full", () => (making-- > 0 ? answer(202, R.making) : answer(206, "")));
    const asked = () => ctx.server.urls().filter((u) => u.includes("/api/gather/picture")).length;
    const said = () => el(ctx, "review-card").querySelector(".review-picture-said")?.textContent || "";
    await ctx.open();
    assert.equal(ctx.name(), "VID_0001.mov");
    assert.equal(said(), "This video is being made ready to play...");
    assert.equal(el(ctx, "review-card").querySelector("video"), null);
    assert.equal(asked(), 1);

    ctx.document.dispatchEvent(new ctx.window.CustomEvent(REVIEW_CHANGED));
    await settle(ctx);
    assert.equal(asked(), 1, "the card drawn again asks nothing again");
    await settle(ctx, PICTURE_AGAIN_MS);
    assert.equal(asked(), 2, "asked again after a while");
    await settle(ctx, PICTURE_AGAIN_MS);
    const played = el(ctx, "review-card").querySelector("video");
    assert.ok(played, "ready: the video plays");
    assert.equal(played.getAttribute("src"), "/alpha/api/gather/picture?candidate=1&view=full");
    assert.equal(played.getAttribute("poster"), "/alpha/api/gather/picture?candidate=1&view=thumb");
    assert.ok(played.hasAttribute("muted") && played.hasAttribute("loop"), "muted and looped: the card takes no taps");
    ctx.document.dispatchEvent(new ctx.window.CustomEvent(REVIEW_CHANGED));
    await settle(ctx);
    assert.equal(el(ctx, "review-card").querySelector("video"), played, "drawn again, the same video, not started over");
    await settle(ctx, PICTURE_AGAIN_MS);
    assert.equal(asked(), 3, "asked no more once it plays");

    ctx.keep();
    await settle(ctx);
    assert.equal(ctx.name(), "VID_0002.mov");
    assert.equal(said(), "It is no video.");
    assert.equal(el(ctx, "review-card").querySelector("img").getAttribute("src"), "/alpha/api/gather/picture?candidate=2&view=thumb",
      "its poster: the placeholder when nothing could be made");
  });

  test("a swipe broken off by the phone locking decides nothing; one with no network waits, said, and is sent once back online", async (t) => {
    let offline = true;
    const ctx = await phone(t, { decide: () => (offline ? Promise.reject(new TypeError("Failed to fetch")) : null) });
    await ctx.open();
    ctx.swipe(150, "pointercancel");
    await settle(ctx);
    assert.equal(ctx.name(), "IMG_0000.jpg", "a swipe the phone broke off moved nothing");
    assert.deepEqual(ctx.decides(), []);

    ctx.keep();
    await settle(ctx);
    assert.equal(ctx.name(), "IMG_0001.jpg");
    assert.equal(el(ctx, "review-sending").textContent, "No network: 1 decision waits to be sent.");
    assert.equal(ctx.held.get(1).status, "pending");
    offline = false;
    ctx.window.dispatchEvent(new ctx.window.Event("online"));
    await settle(ctx);
    assert.equal(ctx.held.get(1).status, "approved", "sent once back online");
    assert.equal(el(ctx, "review-sending").textContent, "");
    assert.equal(ctx.decides().length, 2, "the one that found no network and the one sent");
    assert.equal(ctx.count(), "5 to review");
  });
});
