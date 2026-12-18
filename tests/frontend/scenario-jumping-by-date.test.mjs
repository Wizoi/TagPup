/**
 * Scenario V58 (docs/plans/timeline-scrubber.md): the owner opens All photos and drags the date strip on the grid's right edge
 * to a month. The strip is the server's runs of the view's own id list (GET /api/library/ids `months`, `undated`; the server
 * side is tests/test_library_views_scenarios.py JumpingByDate): a month lands at the sum of the counts before it, newest first
 * or oldest first alike, "No date" after every month; a drag through 60,000 photos asks the cards of where it stopped, at most
 * two batches; another order, or a view of one month, has no strip; a view replaced while its ids load leaves the strip of the
 * one shown; photos deleted take their month's count down; Refresh view draws it again from the server's reply.
 *
 * The library is invented: 60,000 photos in 120 months of 500, 40 undated. The real one is photographs of real people, many
 * of them minors.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { closeAllApps, frame, testClock } from "./harness.mjs";
import { STRIDE, COLUMNS, GRID_TOP, loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

const MONTHS = 120;
const PER_MONTH = 500;
const UNDATED = 40;
const range = (n, from = 1) => Array.from({ length: n }, (_, i) => from + i);
/** Month `n` of the library, oldest first: 2016-01 on. */
const monthName = (n) => `${2016 + Math.floor(n / 12)}-${String((n % 12) + 1).padStart(2, "0")}`;

/** GET /api/library/ids as the server answers it (tagpup.services.library_view.ids): the runs in the list's order. */
function idsReply({ months = MONTHS, undated = UNDATED } = {}) {
  return (url) => {
    const params = new URL(url, "http://localhost").searchParams;
    const order = params.get("order") || "taken-desc";
    const dated = order.startsWith("taken");
    const oldest = range(months).map((n) => ({ month: monthName(n - 1), count: PER_MONTH }));
    const runs = !dated ? [] : order === "taken" ? oldest : oldest.reverse();
    const ids = range(months * PER_MONTH + undated);
    return { source: { kind: params.get("kind") }, order, media: null, total: ids.length, ids, complete: true, videos: [],
             of: ids.length, months: runs, undated: dated ? undated : 0 };
  };
}

async function view(t, search = "?view=all", reply = idsReply()) {
  const ctx = await loadViewPage(t, { search, onIds: reply });
  const rail = ctx.document.getElementById("date-strip");
  const track = rail.querySelector(".date-strip-marks");
  // jsdom lays nothing out: the strip's marks are 600 px tall from 0, as the rail stands beside the grid.
  track.getBoundingClientRect = () => ({ top: 0, height: 600, bottom: 600, left: 0, right: 44, width: 44 });
  ctx.state.dateStrip.follow();
  return Object.assign(ctx, { rail });
}

const pointer = (ctx, type, y) => {
  const event = new ctx.window.Event(type, { bubbles: true, cancelable: true });
  Object.assign(event, { clientY: y, pointerId: 1, button: 0 });
  ctx.rail.dispatchEvent(event);
};
const bubble = (ctx) => ctx.rail.querySelector(".date-strip-bubble");
const years = (ctx) => [...ctx.rail.querySelectorAll(".date-strip-year")].map((each) => each.textContent);

describe("the date strip: a view's months on the grid's edge, a jump to one", () => {
  test("All photos newest first: the years labelled, a tap lands on the first photo of its month", async (t) => {
    const ctx = await view(t);
    assert.equal(ctx.rail.classList.contains("hidden"), false);
    assert.deepEqual(years(ctx), ["2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018", "2017", "2016"]);
    // The rail's middle: 30,020 of the 60,040 ids, in the 61st month of the list (2020-12 newest first), which starts at 30,000.
    pointer(ctx, "pointerdown", 300);
    assert.equal(bubble(ctx).textContent, "December 2020");
    await frame(ctx.window);
    pointer(ctx, "pointerup", 300);
    assert.equal(bubble(ctx).classList.contains("hidden"), true);
    assert.ok(ctx.here.scrollTop > 0);
    // The grid put the row of the month's first photo at the top, below the header that floats over it (topInset).
    const row = Math.floor(60 * PER_MONTH / COLUMNS);
    const inset = ctx.document.getElementById("folder-view-top").offsetHeight + 16;
    assert.ok(Math.abs(ctx.here.scrollTop - (GRID_TOP + row * STRIDE - inset)) <= 16, `scrolled to ${ctx.here.scrollTop}`);
    assert.equal(ctx.rail.getAttribute("aria-valuetext"), "December 2020");
  });

  test("oldest first lands by the same sums, in the list's order; No date is last, and the keys step a month", async (t) => {
    const ctx = await view(t, "?view=all&order=taken");
    assert.equal(years(ctx)[0], "2016");
    pointer(ctx, "pointerdown", 599.9);
    await frame(ctx.window);
    pointer(ctx, "pointerup", 599.9);
    assert.equal(ctx.rail.getAttribute("aria-valuetext"), "No date (40)");
    const lastRow = Math.floor((MONTHS * PER_MONTH) / COLUMNS);
    assert.ok(ctx.here.scrollTop >= GRID_TOP + (lastRow - 3) * STRIDE - 200, "at the undated, after every month");
    ctx.key(ctx.rail, "Home");
    await frame(ctx.window);
    const inset = ctx.document.getElementById("folder-view-top").offsetHeight + 16;
    assert.equal(ctx.here.scrollTop, GRID_TOP - inset, "the first row, below the floating header");
    assert.equal(ctx.rail.getAttribute("aria-valuetext"), "January 2016");
    ctx.key(ctx.rail, "ArrowDown");
    await frame(ctx.window);
    assert.equal(ctx.rail.getAttribute("aria-valuetext"), "February 2016");
  });

  test("a drag through 60,000 photos in about 300 ms jumps once a frame and asks the cards of where it stopped: two batches at most", async (t) => {
    const ctx = await view(t);
    await ctx.settle(400);
    const before = ctx.cardsAsked.length;
    const jumps = [];
    const grid = ctx.state.grid;
    const scrollToIndex = grid.scrollToIndex;
    grid.scrollToIndex = (index, align) => { jumps.push(index); return scrollToIndex(index, align); };
    pointer(ctx, "pointerdown", 0);
    // A fling down the rail: a move or two each frame, 18 frames (about 300 ms).
    for (let y = 32; y <= 576; y += 32) {
      pointer(ctx, "pointermove", y);
      pointer(ctx, "pointermove", y + 2);   // two moves a frame: one jump
      await frame(ctx.window);
    }
    pointer(ctx, "pointerup", 582);
    await ctx.settle(400);
    await ctx.settle(400);
    assert.ok(jumps.length <= 18, `one jump a frame at most: ${jumps.length}`);
    assert.ok(jumps.every((index) => index % PER_MONTH === 0), "each a month's first photo");
    const asked = ctx.cardsAsked.slice(before);
    assert.ok(asked.length >= 1 && asked.length <= 2, `the cards of where it stopped: ${asked.length} batches`);
    const stoppedAt = jumps.at(-1);
    assert.ok(asked.flat().includes(stoppedAt + 1), "the photos of the month it stopped at");
  });

  test("another order and a view of one month have no strip", async (t) => {
    const ctx = await view(t, "?view=all&order=name");
    assert.equal(ctx.rail.classList.contains("hidden"), true, "by name: the server sends no months");
    const one = await view(t, "?view=month&value=2020-06", idsReply({ months: 1, undated: 0 }));
    assert.equal(one.rail.classList.contains("hidden"), true, "a view of one month: nowhere to jump");
  });

  test("a view closed onto a folder read from the disk takes its strip down", async (t) => {
    const ctx = await view(t);
    assert.equal(ctx.rail.classList.contains("hidden"), false, "All photos has its strip");
    // The Folders tab opens a folder the library holds nothing in from the disk (navigator.js openFromDisk).
    ctx.module("library-view.js").closeViewOntoFolder("D:\\Elsewhere\\Scans");
    await ctx.settle(50);
    assert.equal(ctx.state.library, null, "the view is closed");
    assert.notEqual(ctx.state.scannedFolder, null, "the folder is read from the disk");
    assert.equal(ctx.rail.classList.contains("hidden"), true, "no strip for a folder of the disk");
    assert.equal(years(ctx).length, 0, "no year drawn");
  });

  test("a view replaced while its ids load leaves the strip of the one shown; deleted photos take their month down", async (t) => {
    const ctx = await view(t);
    assert.equal(ctx.rail.classList.contains("hidden"), false);
    // Two views asked quickly, the first answered last: the page shows the second (library-source.js current()).
    const { openLibraryView } = ctx.module("library-view.js");
    ctx.hold.ids = true;
    openLibraryView({ kind: "keyword", value: "Trips", order: "taken-desc" });
    await ctx.settle(20);
    assert.equal(ctx.rail.classList.contains("hidden"), true, "no strip while the view's ids are read");
    openLibraryView({ kind: "all", order: "taken" });
    await ctx.settle(20);
    const [first, second] = ctx.held.splice(0);
    second.release();
    await ctx.settle(20);
    assert.equal(ctx.state.library.order, "taken");
    assert.equal(ctx.rail.classList.contains("hidden"), false);
    assert.equal(years(ctx)[0], "2016");
    first.release();
    await ctx.settle(20);
    assert.equal(years(ctx)[0], "2016", "the late answer for the view left behind is dropped");
    // Three photos of the first month are deleted: its count is 497, and the second month starts three photos earlier.
    const { dropPhotos } = ctx.module("library-source.js");
    dropPhotos(ctx.state.library, [1, 2, 3]);
    assert.deepEqual(ctx.state.library.months.slice(0, 2).map((month) => month.count), [PER_MONTH - 3, PER_MONTH]);
    assert.equal(ctx.state.library.months.reduce((sum, month) => sum + month.count, 0) + ctx.state.library.undated,
      ctx.state.library.ids.length, "the strip is of the list as it is held");
    dropPhotos(ctx.state.library, [MONTHS * PER_MONTH + 1]);
    assert.equal(ctx.state.library.undated, UNDATED - 1, "an undated photo deleted: No date holds one fewer");
  });
});
