/**
 * Owner scenario (V39, V38): the owner looks at Today's cloud and hides what should not come back (docs/plans/on-this-day.md,
 * cut 5b, "How each cut fails"). Every reply is one the real route wrote, in the order it wrote them
 * (fixtures/today_hiding_replies.json, tests/test_opening_today.py HidingFromTodaysPage):
 *  - a photo hidden from its print: its card's print leaves and the cloud recounts, both read again from the server;
 *  - the toast's Undo unhides it, and it is back;
 *  - the Hidden sheet lists photos, people and days, and unhides one;
 *  - the library switched while a hide is out: its answer is dropped, nothing is drawn over the new library;
 *  - a hide that fails says why and moves nothing; two quick hides are both sent, neither waiting on the other;
 *  - a click on a cloud item narrows Today to its photos, the same window asked again (owner 2026-12-11): the wall, the
 *    stage and the print shown large hold them alone, the item pressed; a card opens the grid of its year and the item;
 *    a second click, Show all or another date shows every photo again; a reply to the ask before is never drawn;
 *  - a photo shown large leads to the Library: the grid of its folder with it open over it, or its folder's grid alone.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { loadApp, FakeServer, flush, click, closeAllApps, REPO_ROOT, answer } from "./harness.mjs";

const REPLIES = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "frontend", "fixtures", "today_hiding_replies.json"), "utf8"));
const copy = (name) => JSON.parse(JSON.stringify(REPLIES[name]));

/** The page open on Home with every Today route held: each request waits in `out[route]` until the test answers it. */
async function openPage(t) {
  const out = { today: [], cloud: [], hidden: [], hide: [], unhide: [] };
  const hold = (route) => (url, body) => new Promise((resolve) => out[route].push({ url, body, resolve }));
  const server = new FakeServer()
    .on("/api/databases", { databases: ["photo_index", "ridge-track"], selected: "photo_index" })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on(/\/api\/today\/cloud\?/, hold("cloud")).on(/\/api\/today\/hidden$/, hold("hidden"))
    .on(/\/api\/today\/hide$/, hold("hide")).on(/\/api\/today\/unhide$/, hold("unhide"))
    .on(/\/api\/today\?/, hold("today"));
  const ctx = await loadApp("tagpup", { t, server, before: (window) => { window.matchMedia = () => ({ matches: false }); } });
  await flush(ctx.window);
  return { ...ctx, out, server };
}

/** Answer the oldest unanswered request of `route` with the fixture `name`, and let the page follow it. */
async function reply(ctx, route, name) {
  const waiting = ctx.out[route].find((each) => !each.answered);
  assert.ok(waiting, `a ${route} request is out`);
  waiting.answered = true;
  const { status, reply: body } = copy(name);
  waiting.resolve(answer(status, body));
  await flush(ctx.window, 4);
}

/** Today drawn on the fixture's day and its cloud. */
async function opened(t) {
  const ctx = await openPage(t);
  await reply(ctx, "today", "today");
  await reply(ctx, "cloud", "cloud");
  return ctx;
}

const shown = (document) => [...document.querySelectorAll("#today-wall .today-print")].map((print) => Number(print.dataset.id));
const cloud = (document) => [...document.querySelectorAll("#today-cloud-items .today-cloud-open")]
  .map((item) => `${item.firstChild.textContent} ${item.querySelector(".today-cloud-count").textContent}`);
const toast = (document) => document.getElementById("today-toast");
const print = (document, id) => document.querySelector(`#today-wall .today-print[data-id="${id}"]`);

afterEach(() => closeAllApps());

describe("hiding from Today, and its cloud", () => {
  test("a photo hidden from its print leaves its card, and the cloud recounts, both read again", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    assert.deepEqual(shown(document).sort(), [1, 2, 3]);
    assert.deepEqual(cloud(document), ["Coast 3", "Wren Halloway 2"]);
    click(window, print(document, 1).querySelector(".today-hide"));
    await flush(window);
    assert.deepEqual(ctx.out.hide.map((each) => each.body), [{ photo: 1 }]);
    assert.deepEqual(shown(document).sort(), [1, 2, 3], "nothing moves before the server has answered");
    await reply(ctx, "hide", "hide");
    assert.match(toast(document).textContent, /This photo: hidden from Today/);
    assert.equal(ctx.out.today.length, 2, "Today read again after the hide");
    await reply(ctx, "today", "today_after");
    await reply(ctx, "cloud", "cloud_after");
    assert.deepEqual(shown(document).sort(), [2, 3]);
    assert.deepEqual(cloud(document), ["Coast 2"], "Wren, on one photo left, leaves the cloud");
  });

  test("the toast's Undo unhides the photo, and it is back", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    click(window, print(document, 1).querySelector(".today-hide"));
    await reply(ctx, "hide", "hide");
    await reply(ctx, "today", "today_after");
    click(window, toast(document).querySelector("button"));
    await flush(window);
    assert.deepEqual(ctx.out.unhide.map((each) => each.body), [{ photo: 1 }], "Undo is an unhide of what was hidden");
    await reply(ctx, "unhide", "unhide");
    assert.match(toast(document).textContent, /shown in Today again/);
    await reply(ctx, "today", "today");
    assert.deepEqual(shown(document).sort(), [1, 2, 3]);
  });

  test("the Hidden sheet lists photos, people and days, and unhides one", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    click(window, document.getElementById("today-hidden-open"));
    await flush(window);
    assert.ok(document.getElementById("today-hidden").classList.contains("active"));
    await reply(ctx, "hidden", "hidden");
    const rows = [...document.querySelectorAll("#today-hidden-body .today-hidden-row")];
    assert.deepEqual(rows.map((row) => [row.dataset.kind, row.querySelector("span").textContent]),
      [["photo", "A photo"], ["person", "Wren Halloway"], ["day", "June 14"]]);
    assert.equal(rows[0].querySelector("img").getAttribute("src"), "/photo_index/api/photo-thumb?id=1&v=0.0&m=2");
    click(window, rows[1].querySelector("button"));
    await flush(window);
    assert.deepEqual(ctx.out.unhide.map((each) => each.body), [{ person: 7 }]);
    await reply(ctx, "unhide", "unhide");
    assert.equal(ctx.out.hidden.length, 2, "the sheet read again");
    assert.equal(ctx.out.today.length, 2, "and Today");
  });

  test("the Hidden sheet closed before its reply comes draws nothing; the cloud's earlier ask answered after a later one draws nothing", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    click(window, document.getElementById("today-hidden-open"));
    await flush(window);
    click(window, document.getElementById("today-hidden-close"));
    await flush(window);
    await reply(ctx, "hidden", "hidden");
    assert.equal(document.querySelectorAll("#today-hidden-body .today-hidden-row").length, 0, "rows drawn into a sheet that was shut");
    const before = cloud(document);
    click(window, document.getElementById("today-cloud-by-count"));
    await flush(window);
    click(window, document.getElementById("today-cloud-by-score"));
    await flush(window);
    ctx.out.cloud[1].answered = true;
    ctx.out.cloud[1].resolve(answer(200, { ...copy("cloud").reply, items: [] }));
    await flush(window, 4);
    assert.deepEqual(cloud(document), before, "the older ask's reply was drawn");
    await reply(ctx, "cloud", "cloud");
    assert.deepEqual(cloud(document), before, "the newest ask's reply draws the cloud again");
  });

  test("a library switched while a hide is out drops its answer", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    click(window, print(document, 1).querySelector(".today-hide"));
    await flush(window);
    window.history.pushState({}, "", "/ridge-track/");
    await reply(ctx, "hide", "hide");
    assert.equal(toast(document).hidden, true, "no toast for the library left");
    assert.equal(ctx.out.today.length, 1, "Today not read again over the new library");
  });

  test("a hide that fails says why and moves nothing; two quick hides are both sent", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    click(window, print(document, 1).querySelector(".today-hide"));
    click(window, document.querySelector('#today-cloud-items .is-person .today-cloud-hide'));
    await flush(window);
    assert.deepEqual(ctx.out.hide.map((each) => each.body), [{ photo: 1 }, { person: 7 }], "the second not held for the first");
    await reply(ctx, "hide", "refused");
    assert.equal(toast(document).textContent, REPLIES.refused.reply.error);
    assert.ok(toast(document).classList.contains("problem"));
    assert.equal(ctx.out.today.length, 1, "a failed hide reads nothing again");
    assert.deepEqual(shown(document).sort(), [1, 2, 3]);
    await reply(ctx, "hide", "hide_person");
    assert.match(toast(document).textContent, /Wren Halloway: hidden from Today/);
    assert.equal(ctx.out.today.length, 2);
  });

  test("the day asked is hidden every year from the bar's menu, which a choice, a click elsewhere or Escape shuts", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    const md = ctx.out.today[0].url.match(/md=(\d{2}-\d{2})/)[1];
    const more = document.getElementById("today-more-open");
    const menu = document.getElementById("today-more-menu");
    const button = document.getElementById("today-hide-day");
    assert.ok(menu.contains(button) && menu.contains(document.getElementById("today-hidden-open")),
      "Hide and Hidden are in the menu, not pills of the bar (owner 2026-12-11)");
    assert.equal(menu.hidden, true);
    click(window, more);
    assert.equal(menu.hidden, false);
    assert.equal(more.getAttribute("aria-expanded"), "true");
    click(window, document.getElementById("today-wall"));
    assert.equal(menu.hidden, true, "a click elsewhere shuts it");
    click(window, more);
    menu.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    assert.equal(menu.hidden, true, "Escape shuts it");
    click(window, more);
    assert.equal(button.hidden, false);
    click(window, button);
    await flush(window);
    assert.equal(menu.hidden, true, "a choice shuts it");
    assert.deepEqual(ctx.out.hide.map((each) => each.body), [{ day: md }]);
  });

  test("a click on a print shows it large, and its Hide closes it once hidden", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    click(window, print(document, 3).querySelector(".today-pic"));
    const box = document.getElementById("today-lightbox");
    assert.ok(box.classList.contains("active"));
    assert.match(box.querySelector("#today-lb-pic img").getAttribute("src"), /^\/photo_index\/api\/photo-thumb\?id=3&/);
    click(window, document.getElementById("today-lb-hide"));
    await flush(window);
    assert.deepEqual(ctx.out.hide.map((each) => each.body), [{ photo: 3 }]);
    assert.ok(box.classList.contains("active"), "open until the server has answered");
    await reply(ctx, "hide", "hide");
    assert.equal(box.classList.contains("active"), false);
  });

  test("the cloud sorts by what stands out or by most photos, its sizes following the sort, one press asking once", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    const byScore = document.getElementById("today-cloud-by-score");
    const byCount = document.getElementById("today-cloud-by-count");
    const weights = () => Object.fromEntries([...document.querySelectorAll("#today-cloud-items .today-cloud-open")]
      .map((item) => [item.firstChild.textContent, Number(item.style.getPropertyValue("--weight"))]));
    assert.equal(byScore.getAttribute("aria-pressed"), "true");
    assert.equal(byCount.getAttribute("aria-pressed"), "false");
    click(window, byScore);
    await flush(window);
    assert.equal(ctx.out.cloud.length, 1, "the sort shown already asks nothing");
    click(window, byCount);
    await flush(window);
    assert.equal(new URL(ctx.out.cloud.at(-1).url, "http://page/").searchParams.get("raw"), "1");
    await reply(ctx, "cloud", "cloud");
    assert.equal(byCount.getAttribute("aria-pressed"), "true");
    assert.equal(byScore.getAttribute("aria-pressed"), "false");
    const items = REPLIES.cloud.reply.items;
    const most = Math.max(...items.map((item) => item.count));
    for (const item of items) {
      const named = item.kind === "person" ? item.name : item.tag.split("/").at(-1);
      assert.equal(weights()[named], item.count / most, `${named} is drawn by its count`);
    }
  });

  test("a click on a cloud item narrows Today to its photos; again, Show all or another date shows them all", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    const wren = REPLIES.cloud.reply.items.find((item) => item.kind === "person");
    const item = () => [...document.querySelectorAll("#today-cloud-items .today-cloud-open")]
      .find((button) => button.firstChild.textContent === wren.name);
    const asked = () => new URL(ctx.out.today.at(-1).url, "http://page/").searchParams;
    click(window, item());
    await flush(window);
    assert.equal(document.getElementById("today-page").hidden, false, "Today stays: the photos below are narrowed");
    assert.deepEqual(JSON.parse(asked().get("among")), { kind: wren.source.kind, value: wren.source.value });
    assert.equal(asked().get("md"), new URL(ctx.out.today[0].url, "http://page/").searchParams.get("md"), "the same date");
    await reply(ctx, "today", "today_wren");
    assert.deepEqual(shown(document).sort(), [1, 2], "Wren's photos alone");
    assert.equal(item().getAttribute("aria-pressed"), "true");
    const all = document.getElementById("today-cloud-all");
    assert.equal(all.hidden, false);
    assert.match(all.textContent, new RegExp(`^Only ${wren.name} . Show all$`));
    click(window, print(document, 1).querySelector(".today-pic"));
    assert.deepEqual([...document.querySelectorAll("#today-lb-said .today-lb-count")].map((s) => s.textContent),
      ["1 of 2"], "the print shown large steps through Wren's photos alone");
    click(window, document.getElementById("today-lb-close"));

    click(window, all);
    await flush(window);
    assert.equal(asked().get("among"), null, "Show all asks for every photo");
    await reply(ctx, "today", "today");
    assert.deepEqual(shown(document).sort(), [1, 2, 3]);
    assert.equal(all.hidden, true);

    click(window, item());
    await flush(window);
    click(window, item());   // pressed again before the narrowed reply came: every photo, and that reply is dropped
    await flush(window);
    assert.equal(asked().get("among"), null);
    await reply(ctx, "today", "today_wren");
    await reply(ctx, "today", "today");
    assert.deepEqual(shown(document).sort(), [1, 2, 3], "the reply to the ask before was not drawn");

    click(window, item());
    await flush(window);
    await reply(ctx, "today", "today_wren");
    const input = document.getElementById("today-date");
    input.value = "2026-06-15";
    input.dispatchEvent(new window.Event("change", { bubbles: true }));
    await flush(window);
    assert.equal(asked().get("among"), null, "another date shows every photo of it");
  });

  for (const [button, opens] of [["today-lb-library", true], ["today-lb-folder", false]]) {
    test(`a photo shown large leads to the Library: ${opens ? "the photo, over its folder's grid" : "its folder's grid"}`, async (t) => {
      const ctx = await opened(t);
      const { document, window } = ctx;
      const pier = REPLIES.today.reply.years.flatMap((card) => card.picks).find((pick) => pick.path.endsWith("pier.jpg"));
      // The folder's grid, as the library answers it: the photo among its ids (the view's own, read before it is opened).
      let held = null;
      ctx.server.on("/api/library/ids", () => new Promise((resolve) => { held = resolve; }))
        .on("/api/library/cards", { cards: [] });
      click(window, print(document, pier.id).querySelector(".today-pic"));
      assert.equal(document.getElementById("today-lb-folder").textContent, "Folder: 2019");
      click(window, document.getElementById(button));
      await flush(window, 6);
      assert.equal(document.getElementById("today-lightbox").classList.contains("active"), false, "the photo put away");
      assert.equal(document.getElementById("today-page").hidden, true, "Today put away");
      const address = new URL(window.location.href).searchParams;
      assert.deepEqual([address.get("view"), address.get("value"), address.get("recursive")], ["folder", "D:/Photos/2019", null],
        "the grid of the photo's own folder");
      const reads = () => ctx.server.calls.filter((each) => /api\/library\/photo\?id=/.test(each.url));
      assert.deepEqual(reads(), [], "nothing opened before the grid holds its ids");
      held(answer(200, { source: {}, total: 2, ids: [pier.id + 100, pier.id], videos: [], complete: true }));
      await flush(window, 8);
      const read = ctx.server.calls.filter((each) => /api\/library\/photo\?id=/.test(each.url));
      assert.deepEqual(read.map((each) => new URL(each.url, "http://page/").searchParams.get("id")), opens ? [String(pier.id)] : [],
        opens ? "the photo opened over the grid" : "the grid alone");
    });
  }

  test("a card narrowed to a cloud item opens the grid of its year and the item", async (t) => {
    const ctx = await opened(t);
    const { document, window } = ctx;
    const wren = REPLIES.cloud.reply.items.find((item) => item.kind === "person");
    click(window, [...document.querySelectorAll("#today-cloud-items .today-cloud-open")].find((b) => b.firstChild.textContent === wren.name));
    await flush(window);
    await reply(ctx, "today", "today_wren");
    const [card] = REPLIES.today_wren.reply.years;
    click(window, document.querySelector("#today-wall .today-see-all"));
    await flush(window, 6);
    assert.equal(document.getElementById("today-page").hidden, true, "Today put away");
    const grid = ctx.server.calls.find((each) => each.url.includes("api/library/ids"));
    assert.ok(grid, "the grid asked for its photos");
    assert.deepEqual(grid.body.value.all_of.map((member) => [member.kind, member.value]),
      [["day", card.window.value], [wren.source.kind, wren.source.value]],
      "the card's year and the item: the search whose grid holds what the card counts");
  });
});
