/**
 * Owner scenario: on the phone page (web/tagpup/mobile.html, docs/plans/phone-redesign.md cut 1) the owner moves
 * between its screens by the bar of tabs at the foot of the screen (web/tagpup/mobile-tabs.js): Albums first
 * (mobile-albums.js, docs/plans/albums.md cut 4, the owner 2026-12-13; what it shows is scenario-looking-at-albums-on-the-phone's), Today (mobile-today.js,
 * docs/plans/on-this-day.md cut 6), Recent beside it (mobile-recent.js, docs/plans/recent-redesign.md cut B; what it shows is
 * scenario-recent-on-the-phone's), Library (Browse) and Collections; no Review (a gathering is reviewed on the desktop,
 * the owner 2026-12-20). The Grid has no tab of its own (the owner, 2026-12-12):
 * Library's All photos opens it on the whole library, newest first, and Library is lit over it; its Filter is the chip
 * above the grid (web/tagpup/mobile-filter.js). The list of libraries is the top bar's library pill's
 * (docs/plans/workbench-first-slice.md, S6), a step among the tabs' steps, no tab lit on it.
 *
 * - A page on a library opens on Today, its tab lit (DECISIONS 2026-12-07, THE PHONE OPENS ON TODAY); a page on no library shows the list of libraries and no bar.
 * - A press is a step of history (mobile-screens.js openScreen): Back goes to the screen the tab was pressed on, the lit
 *   tab following, down to the page's first step, as before the bar. Rapid presses add a step for each change of tab and
 *   none for the tab already shown.
 * - All photos opens the Grid on the whole library, newest first; its Filter chip opens the sheet over it, a step of its
 *   own: Back closes the sheet, a second Back leaves the Grid. What the sheet does is the filtering scenario's
 *   (scenario-filtering-on-the-phone).
 * - The Photo screen has no bar (the picture on its own canvas); Back to the Grid shows it again.
 * - A phone turned on its side keeps the bar and the screen: nothing is opened or read again.
 * - Signed in (either remote door), Account is the last tab, a link to My account (mobile-account.js), no screen: a press
 *   is no step of this page; at this PC's own door there is none. A step left naming the Review screen, removed by
 *   an update (the owner, 2026-12-20), opens Today, the screen the page opens on.
 *
 * Another library chosen from the pill's list, and a server updated while the page is open, are the opening scenario's
 * (scenario-opening-the-phone-page.test.mjs).
 *
 * Every name is made up; the real library is photographs of real people, many of them minors.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, click, closeAllApps, testClock } from "./harness.mjs";
import { PHONE_PAGE, el, shown, settle, phoneCard, phoneLayout, pill, tab } from "./phone-page.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const KEYWORDS = { keywords: [{ tag: "Events", name: "Events", parent: null, count: 3 }], untagged: 0 };

const lit = (ctx) => [...ctx.document.querySelectorAll("#tabs [data-tab]")]
  .filter((t) => t.getAttribute("aria-current") === "page").map((t) => t.dataset.tab);
const barShown = (ctx) => !el(ctx, "tabs").classList.contains("hidden");
const idsAsked = (ctx) => ctx.server.urls().filter((u) => u.includes("/api/library/ids"));

async function press(ctx, element) {
  click(ctx.window, element);
  await settle(ctx);
}

async function back(ctx) {
  ctx.window.history.back();
  await settle(ctx);
}

/** All photos on Library: the Grid on the whole library. */
async function allPhotos(ctx) {
  if (shown(ctx).join() !== "browse") await press(ctx, tab(ctx, "browse"));
  await press(ctx, el(ctx, "browse-all"));
}

/** The page on the library alpha, opened at `url`: a keyword of three photos, the whole library of six; `me` who asks. */
async function phone(t, url = PHONE_PAGE, { me = null, before } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["alpha", "beta"] })
    .on("/api/library/navigator?section=keywords", KEYWORDS)
    .on("/api/library/ids", (asked) => {
      const ids = /kind=all/.test(asked) ? [1, 2, 3, 4, 5, 6] : [1, 2, 3];
      return { ids, total: ids.length, of: ids.length, videos: [] };
    })
    .on("/api/library/cards", (asked) => {
      const ids = decodeURIComponent((asked.match(/ids=([^&]+)/) || [])[1] || "").split(",").map(Number);
      return { cards: ids.map((id) => phoneCard(id)) };
    });
  if (me) server.on("/api/me", me);
  const ctx = await loadApp("phone", { t, server, url, before });
  phoneLayout(ctx);
  return ctx;
}

afterEach(() => closeAllApps());

describe("moving between the tabs of the phone page", () => {
  test("a page on a library opens on Today: the bar of four, no Review, Today first and lit; All photos opens the Grid newest first, Library lit, its Filter chip the sheet", async (t) => {
    const ctx = await phone(t);
    const sheetOpen = () => !el(ctx, "filter-sheet").classList.contains("hidden");

    assert.deepEqual(shown(ctx), ["today"]);
    assert.ok(barShown(ctx));
    assert.deepEqual([...ctx.document.querySelectorAll("#tabs [data-tab]")].map((b) => b.textContent),
      ["Today", "Recent", "Library", "Collections"]);
    assert.equal(tab(ctx, "review"), null, "a gathering is reviewed on the desktop");
    assert.ok(el(ctx, "tab-account").classList.contains("hidden"), "this PC's own door: no Account");
    assert.deepEqual(lit(ctx), ["today"]);
    assert.equal(tab(ctx, "library"), null, "the list of libraries is the top bar's pill, not a tab");
    assert.equal(el(ctx, "bar-library-name").textContent, "alpha", "the pill names the library");

    await allPhotos(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["grid"], ["browse"]], "the library's photos, under Library");
    assert.equal(el(ctx, "grid-heading").textContent, "The whole library");
    assert.equal(el(ctx, "grid-order").value, "taken-desc", "newest first");
    assert.ok(idsAsked(ctx).every((u) => !/order=/.test(u)), "the default, newest first, is not named: " + idsAsked(ctx).join(" "));

    const steps = ctx.window.history.length;
    const chip = () => el(ctx, "grid-chips").querySelector(".grid-chip-filter");
    click(ctx.window, chip());
    await press(ctx, chip());
    assert.ok(sheetOpen(), "the sheet over the Grid");
    assert.equal(ctx.window.history.length, steps + 1, "the sheet's step, however fast the taps");

    await back(ctx);
    assert.deepEqual(shown(ctx), ["grid"]);
    assert.ok(!sheetOpen(), "Back closes the sheet first");
    await back(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["browse"], ["browse"]], "a second Back leaves the Grid");
  });

  test("oldest first is still a choice, kept by Back to the Grid", async (t) => {
    const ctx = await phone(t);
    await allPhotos(ctx);
    const order = el(ctx, "grid-order");
    order.value = "taken";
    order.dispatchEvent(new ctx.window.Event("change"));
    await settle(ctx);
    assert.ok(!/order=/.test(idsAsked(ctx)[0]) && /order=taken(&|$)/.test(idsAsked(ctx).at(-1)), "read again oldest first, asked by name");
    await press(ctx, el(ctx, "grid-cards").querySelector(".phone-card[data-id]"));
    await back(ctx);
    assert.equal(el(ctx, "grid-order").value, "taken");
  });

  test("a page on no library shows the list of libraries and no bar", async (t) => {
    const ctx = await phone(t, "http://localhost:8090/mobile.html");

    assert.deepEqual(shown(ctx), ["library"]);
    assert.ok(!barShown(ctx), "nothing to browse until a library is chosen");
  });

  test("each tab is one step however fast it is pressed, and Back walks the tabs back to the page's first step", async (t) => {
    const ctx = await phone(t);
    const first = ctx.window.history.length;

    for (let i = 0; i < 3; i += 1) click(ctx.window, tab(ctx, "collections"));
    await settle(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["collections"], ["collections"]]);
    assert.equal(ctx.window.history.length, first + 1, "three presses of Collections, one step");

    click(ctx.window, pill(ctx));
    click(ctx.window, pill(ctx));
    await settle(ctx);
    click(ctx.window, tab(ctx, "browse"));
    await settle(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["browse"], ["browse"]]);
    assert.equal(ctx.window.history.length, first + 3, "a step for each change of screen, none for one pressed again");

    await back(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["library"], []], "the pill's list, no tab lit");
    assert.ok(barShown(ctx));
    await back(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["collections"], ["collections"]]);
    await back(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["today"], ["today"]]);
    assert.ok(el(ctx, "bar-back").classList.contains("hidden"), "Today, the screen the page opened on, has no Back of its own");
    await back(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["library"], []], "the page's first step, the list under Today");
    assert.ok(el(ctx, "bar-back").classList.contains("hidden"), "from here Back leaves the page, as before the bar");
  });

  test("Library from a level of Browse opens its top as a step; pressed again, nothing", async (t) => {
    const ctx = await phone(t);
    await press(ctx, tab(ctx, "browse"));
    await press(ctx, ctx.document.querySelector('[data-section="keywords"]'));
    assert.ok(!el(ctx, "browse-level").classList.contains("hidden"));
    assert.deepEqual(lit(ctx), ["browse"]);
    const steps = ctx.window.history.length;

    await press(ctx, tab(ctx, "browse"));
    await press(ctx, tab(ctx, "browse"));
    assert.ok(el(ctx, "browse-level").classList.contains("hidden"), "the top of Browse");
    assert.equal(ctx.window.history.length, steps + 1);

    await back(ctx);
    assert.ok(!el(ctx, "browse-level").classList.contains("hidden"), "Back is the level it was pressed on");
  });

  test("the Photo screen has no bar; Back to the Grid shows it again", async (t) => {
    const ctx = await phone(t);
    await allPhotos(ctx);
    await press(ctx, el(ctx, "grid-cards").querySelector(".phone-card[data-id]"));
    assert.deepEqual(shown(ctx), ["photo"]);
    assert.ok(!barShown(ctx), "the picture on its own canvas");

    await back(ctx);
    assert.deepEqual(shown(ctx), ["grid"]);
    assert.ok(barShown(ctx));
    assert.deepEqual(lit(ctx), ["browse"]);
  });

  test("a phone turned on its side keeps the bar and the screen, nothing opened or read again", async (t) => {
    const ctx = await phone(t);
    await allPhotos(ctx);
    const steps = ctx.window.history.length;
    const asked = idsAsked(ctx).length;

    ctx.window.dispatchEvent(new ctx.window.Event("orientationchange"));
    ctx.window.dispatchEvent(new ctx.window.Event("resize"));
    await settle(ctx, 200);

    assert.deepEqual([shown(ctx), lit(ctx)], [["grid"], ["browse"]]);
    assert.ok(barShown(ctx));
    assert.equal(ctx.window.history.length, steps);
    assert.equal(idsAsked(ctx).length, asked);
    assert.ok(el(ctx, "grid-cards").querySelector(".phone-card[data-id]"), "the cards still drawn");
  });

  test("signed in, Account is the bar's last tab: a link to My account, no screen, so a press is no step here and two quick presses say where it was opened from once", async (t) => {
    const ctx = await phone(t, PHONE_PAGE, { me: { success: true, this_pc: false, role: "viewer", can: ["view"], display_name: "Tern Holloway" } });
    const account = el(ctx, "tab-account");
    assert.ok(!account.classList.contains("hidden"));
    assert.deepEqual([...ctx.document.querySelectorAll("#tabs .tab .tab-label")].map((b) => b.textContent),
      ["Today", "Recent", "Library", "Collections", "Account"]);
    await press(ctx, tab(ctx, "collections"));
    const steps = ctx.window.history.length;
    // jsdom follows no link: the browser's going to /account and its Back are test_the_phone_s_bar_in_a_browser's.
    ctx.document.addEventListener("click", (event) => event.preventDefault());
    click(ctx.window, account);
    await press(ctx, account);
    assert.equal(ctx.window.sessionStorage.getItem("tagpup.account.from"), "/alpha/mobile.html", "My account's Back comes here");
    assert.equal(ctx.window.history.length, steps, "no step of this page: the account is a page of its own");
    assert.deepEqual([shown(ctx), lit(ctx)], [["collections"], ["collections"]], "the screen it was pressed on, still lit");
  });

  test("at this PC's own door there is no Account tab", async (t) => {
    const ctx = await phone(t);
    assert.ok(el(ctx, "tab-account").classList.contains("hidden"));
  });

  test("an update while working: a step naming the Review screen, gone, opens Today on a reload and on Back, never a blank page", async (t) => {
    const reloaded = await phone(t, PHONE_PAGE, { before: (window) => window.history.replaceState({ screen: "review", place: null }, "") });
    assert.deepEqual([shown(reloaded), lit(reloaded)], [["today"], ["today"]]);
    assert.ok(barShown(reloaded));

    const ctx = await phone(t);
    ctx.window.history.pushState({ screen: "review", place: { gathering: 3 } }, "");
    await press(ctx, tab(ctx, "collections"));
    await back(ctx);
    assert.deepEqual([shown(ctx), lit(ctx)], [["today"], ["today"]], "Back onto the old Review step");
    assert.ok(barShown(ctx));
  });
});
