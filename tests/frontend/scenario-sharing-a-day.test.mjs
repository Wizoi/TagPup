/**
 * Owner scenario (V42): the owner shares a day of Today as one picture (web/common/today-export.js; docs/plans/on-this-day.md,
 * cut 7; DECISIONS 2026-12-08, THE EXPORT IS AN IMAGE THE SHARER SHAPES). Today's replies are the ones the real route wrote
 * (fixtures/today_replies.json, tests/test_opening_today.py); the browser's canvas, createImageBitmap and share sheet are
 * stood in for here (jsdom has none), each recording what the page asked of it:
 *  - Share on the desktop's bar: the window, square, nothing added: its words are the year and how long ago, never a
 *    title, a name or a path, the file named with none of them; a clip is its poster; nothing is written on the server;
 *    no share sheet here, so a download;
 *  - the date, the caption and names ticked for one share: said, a day with nobody on it naming nobody; the file holds
 *    the date only;
 *  - Names ticked on a month of four years: each year's people as Today's reply named them, and not one request more
 *    (#3977: it was one a photo, 20 for the window), so a person renamed since says what the page showed;
 *  - a print shown large shares that photo, tilted as the wall tilted it; under Calm, none tilted;
 *  - the years are picked from their pictures, several at once and more than four (owner 2026-12-11), up to twelve; the
 *    one year ticked of several names the file;
 *  - a picture that cannot be read part-way, or opened, or a canvas the browser will not hand back: said, no file;
 *  - rapid changes paint only the last; rapid presses share once; a share sheet closed is "Not shared.", not a failure;
 *  - the phone's menu shares the year of the story open, and Back closes the sheet with the menu;
 *  - over a print shown large, the arrow keys move nothing under the sheet; the wall's tape keeps its look.
 *
 * Every name is made up; the real library is photographs of real people, many of them minors.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock, REPO_ROOT, answer } from "./harness.mjs";
import { PHONE_PAGE, el, settle } from "./phone-page.mjs";

const REPLIES = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "frontend", "fixtures", "today_replies.json"), "utf8"));
const fixture = (name) => answer(REPLIES[name].status, JSON.parse(JSON.stringify(REPLIES[name].reply)));
/** A photo's record as the library would say it after a rename the page has not seen: the export never asks for it. */
const RENAMED = { photo: { id: 1, people: ["Wren Ashdown"], tags: ["People/Wren Ashdown"] } };

const pixelsOf = (font) => Number(/(\d+(?:\.\d+)?)px/.exec(String(font))[1]);

/** What the browser's canvas, bitmaps, share sheet and downloads were asked: the stand-ins record into `seen`. */
function browser(window, seen, { share = null, taint = false, glyph = 0 } = {}) {
  const inner = window.fetch;
  window.fetch = (input, init) => inner(input, init).then((res) => Object.assign(res, {
    blob: () => res.json().then((body) => new window.Blob(["pixels"], { type: body && body.broken ? "text/plain" : "image/jpeg" })),
  }));
  window.createImageBitmap = (blob) => (blob.type === "image/jpeg"
    ? Promise.resolve({ width: 400, height: 300, close() { seen.closed += 1; } })
    : Promise.reject(new window.DOMException("The source image could not be decoded.", "InvalidStateError")));
  const proto = window.HTMLCanvasElement.prototype;
  proto.getContext = function () {
    const canvas = this;
    canvas.calls = [];
    const gradient = { addColorStop() {} };
    return new Proxy({}, {
      get(target, name) {
        if (name in target) return target[name];
        if (name === "measureText") return (text) => ({ width: glyph ? text.length * glyph * pixelsOf(target.font) : text.length * 10 });
        if (name === "getImageData") return (x, y, w, h) => ({ data: new Uint8ClampedArray(w * h * 4) });
        if (/Gradient$/.test(name)) return () => gradient;
        return (...args) => { canvas.calls.push([name, ...args]); seen.painted.push([name, ...args]); };
      },
      set(target, name, value) {
        target[name] = value;
        if (name === "font") seen.painted.push(["font", value]);
        return true;
      },
    });
  };
  proto.toDataURL = () => "data:image/png;base64,";
  proto.toBlob = function (callback, type) {
    if (taint) throw new window.DOMException("Tainted canvases may not be exported.", "SecurityError");
    Promise.resolve().then(() => callback(new window.Blob(["jpeg"], { type })));
  };
  window.URL.createObjectURL = () => "blob:made";
  window.URL.revokeObjectURL = () => {};
  window.HTMLAnchorElement.prototype.click = function () { seen.downloads.push(this.getAttribute("download")); };
  if (share) {
    Object.defineProperty(window.navigator, "canShare", { configurable: true, value: () => true });
    Object.defineProperty(window.navigator, "share", { configurable: true, value: (data) => { seen.shared.push([...data.files].map((f) => f.name)); return share(); } });
  }
}

/** The desktop's Today on the fixture `name`, its export's stand-ins recording into `seen`. */
async function desktop(t, { name = "day", reduceMotion = false, routes = {}, change = null, ...options } = {}) {
  const seen = { painted: [], downloads: [], shared: [], closed: 0 };
  const server = new FakeServer()
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/today/cloud", () => fixture("cloud"))
    .on("/api/today", () => (change ? answer(200, change(JSON.parse(JSON.stringify(REPLIES[name].reply)))) : fixture(name)))
    .on("/api/library/photo", RENAMED);
  for (const [match, body] of Object.entries(routes)) server.first(match, body);
  const ctx = await loadApp("tagpup", {
    t, server,
    before: (window) => {
      window.matchMedia = (query) => ({ matches: reduceMotion && query.includes("reduce") });
      browser(window, seen, options);
    },
  });
  await flush(ctx.window, 4);
  const date = ctx.document.getElementById("today-date");   // a day of its own: the title says it
  date.value = "2025-06-14";
  date.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
  await flush(ctx.window, 4);
  return Object.assign(ctx, { seen });
}

const TODAY_WORDS = "June 14";

/** The words painted, each with its place and the size it was set in: [text, x, y, px], in painting order. */
const placed = (ctx) => {
  let px = 0;
  const out = [];
  for (const [name, ...args] of ctx.seen.painted) {
    if (name === "font") px = pixelsOf(args[0]);
    if (name === "fillText") out.push([args[0], args[1], args[2], px]);
  }
  return out;
};

/** The prints painted on `canvas`: [top, left, right, bottom] of each, tilt allowed for (translate, rotate, translate back). */
const printsPainted = (canvas) => {
  const calls = canvas.calls;
  const prints = [];
  calls.forEach(([name, a, b], i) => {
    if (name !== "translate" || !calls[i + 1] || calls[i + 1][0] !== "rotate" || !calls[i + 2] || calls[i + 2][0] !== "translate" || calls[i + 2][1] >= 0) return;
    const [w, h] = [-2 * calls[i + 2][1], -2 * calls[i + 2][2]];
    const turn = Math.abs(calls[i + 1][1]);
    const [across, down] = [(Math.abs(w * Math.cos(turn)) + h * Math.sin(turn)) / 2, (w * Math.sin(turn) + h * Math.cos(turn)) / 2];
    prints.push([b - down, a - across, a + across, b + down]);
  });
  return prints;
};

/** The day's reply with `years` cards (newest first), as the real route writes each. */
const yearsOf = (years) => (reply) => {
  const [card] = reply.years;
  reply.years = Array.from({ length: years }, (_, i) => ({ ...JSON.parse(JSON.stringify(card)), year: 2022 - i, ago: 3 + i }));
  return reply;
};

const sheet = (ctx) => ctx.document.querySelector(".today-export");
const said = (ctx) => sheet(ctx).querySelector(".today-export-said");
const go = (ctx) => sheet(ctx).querySelector(".today-export-go");
const words = (ctx) => ctx.seen.painted.filter(([name]) => name === "fillText").map(([, text]) => text);
const preview = (ctx) => sheet(ctx).querySelector(".today-export-preview canvas");
const tiltsPainted = (canvas) => canvas.calls.filter(([name]) => name === "rotate").filter((_, i) => i % 2 === 0)
  .map(([, radians]) => Math.round((radians * 180 / Math.PI) * 10) / 10);

async function choose(ctx, selector, settled = true) {
  const input = sheet(ctx).querySelector(selector);
  input.checked = !(input.type === "checkbox" && input.checked);
  input.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
  if (settled) await flush(ctx.window, 8);
}

async function share(ctx, button = "today-share") {
  ctx.seen.painted.length = 0;
  click(ctx.window, ctx.document.getElementById(button));
  await flush(ctx.window, 8);
}

afterEach(() => closeAllApps());

describe("sharing a day as a picture", () => {
  test("the bar's Share: the window, square, the year and how long ago alone; a clip its poster; a download, nothing written", async (t) => {
    const ctx = await desktop(t);
    await share(ctx);
    const form = sheet(ctx).querySelector("form");
    assert.equal(form.querySelector('[name="today-export-focus"]:checked').value, "years");
    assert.equal(form.querySelector('[name="today-export-shape"]:checked').value, "square");
    assert.deepEqual([...form.querySelectorAll('[name="today-export-detail"]')].map((box) => box.checked), [false, false, false]);
    assert.deepEqual([preview(ctx).width, preview(ctx).height], [1080, 1080]);
    assert.deepEqual(words(ctx), ["On This Day · " + TODAY_WORDS, "2019", "7 years ago"], "the title, no name, no path");
    const asked = ctx.server.calls.map((call) => call.url);
    assert.ok(asked.some((url) => url.startsWith("/photo_index/api/photo-file?id=1&")), "the photo's copy, by its id");
    assert.ok(asked.includes("/photo_index/api/photo-thumb?id=2&v=0.0&m=2"), "the clip's poster");
    assert.ok(!asked.some((url) => url.includes("video-file") || url.includes("library/photo")), "no clip, and names not even read");
    assert.equal(go(ctx).textContent, "Download");

    click(ctx.window, go(ctx));
    assert.deepEqual(ctx.seen.downloads, ["on-this-day.jpg"]);
    assert.ok(ctx.server.calls.every((call) => call.method === "GET"), "nothing written on the server");
    click(ctx.window, sheet(ctx).querySelector(".today-export-close"));
    await flush(ctx.window);
    assert.equal(sheet(ctx), null);
    assert.equal(ctx.seen.closed, 2, "both bitmaps let go");
  });

  test("the date, the caption and names ticked for one share: said, nobody named on a day with nobody; the file holds the date alone", async (t) => {
    const ctx = await desktop(t);
    await share(ctx);
    for (const value of ["date", "caption", "names"]) await choose(ctx, `[value="${value}"]`);
    assert.deepEqual(words(ctx).slice(-3), ["June 14, 2019", "7 years ago", "Pier"], "no line of names: nobody is on the day");
    assert.ok(!ctx.server.calls.some((call) => call.url.includes("library/photo")), "nothing asked a photo at a time");
    click(ctx.window, go(ctx));
    assert.deepEqual(ctx.seen.downloads, ["on-this-day-06-14.jpg"], "no name, no caption in the file's name");

    click(ctx.window, sheet(ctx).querySelector(".today-export-close"));
    await share(ctx);
    assert.deepEqual(words(ctx).slice(1), ["2019", "7 years ago"], "opened again: nothing added");
  });

  test("Names ticked on a month of four years: each year's people as Today's reply named them, and not one request", async (t) => {
    const ctx = await desktop(t, { name: "month" });
    await share(ctx);
    assert.equal(preview(ctx).calls.filter(([name]) => name === "drawImage").length, 20, "four years of five prints");
    const before = ctx.server.calls.length;
    await choose(ctx, '[value="names"]');
    assert.deepEqual(ctx.server.calls.slice(before).map((call) => call.url), [], "the names came with the reply: one request, not 20");
    assert.deepEqual(words(ctx).filter((text) => /Halloway|Brightwater|Ashdown/.test(text)),
      Array(4).fill("Wren Halloway, Ossian Brightwater"), "each year's people once, as the reply named them, not as renamed since");
    click(ctx.window, go(ctx));
    assert.deepEqual(ctx.seen.downloads, ["on-this-day.jpg"], "no name in the file's name");
  });

  test("every picture has a title, the window shown in words with no year; the date tick does not gate it; a fallback moves it", async (t) => {
    let ctx = await desktop(t);
    const title = () => words(ctx)[0];
    await share(ctx);
    assert.equal(title(), "On This Day · June 14");
    await choose(ctx, '[value="date"]');
    assert.equal(title(), "On This Day · June 14", "the date tick adds each year's date, not the title");
    await choose(ctx, '[name="today-export-focus"][value="years"]');
    assert.equal(title(), "On This Day · June 14", "a year's picture");
    closeAllApps();

    for (const [scope, said] of [["week", "The week of June 14"], ["month", "June"]]) {
      ctx = await desktop(t);
      click(ctx.window, ctx.document.querySelector(`#today-page [data-scope="${scope}"]`));
      await flush(ctx.window, 8);
      await share(ctx);
      assert.equal(title(), `On This Day · ${said}`, `the ${scope}`);
      closeAllApps();
    }

    ctx = await desktop(t, { name: "fallback" });   // the day asked is empty: the week shown
    await share(ctx);
    assert.equal(title(), "On This Day · The week of June 14", "a week shown for a day asked");
    closeAllApps();

    ctx = await desktop(t, { name: "fallback", change: (reply) => {
      reply.window.value = "03-02..03-02,2021..2025";
      reply.fallback = { shown: "nearest", reason: "No photos from past years June 14: showing March 2, the nearest day that has some." };
      return reply;
    } });
    await share(ctx);
    assert.equal(title(), "On This Day · March 2", "the nearest day names that day, not the date asked");
  });

  test("the title takes a band above the years on each shape, 1 to 4 years, nothing under it; a long title shrinks to fit on the phone", async (t) => {
    for (const years of [1, 4]) {
      const ctx = await desktop(t, { change: yearsOf(years), glyph: 0.6 });
      await share(ctx);
      for (const [shape, [width, height]] of [["square", [1080, 1080]], ["mobile", [1080, 1920]], ["desktop", [1920, 1080]]]) {
        ctx.seen.painted.length = 0;
        await choose(ctx, `[value="${shape}"]`);
        const [title, ...rest] = placed(ctx);
        const [text, x, y, px] = title;
        assert.match(text, /^On This Day/, `${shape}, ${years}: the first words`);
        assert.equal(rest.filter(([each]) => each === text).length, 0);
        assert.ok(px > rest[0][3], `${shape}, ${years}: larger than the years' words`);
        assert.ok(x >= 0 && x + text.length * 0.6 * px <= width, `${shape}, ${years}: the title ends on the picture`);
        const prints = printsPainted(preview(ctx));
        assert.equal(prints.length, years * 2, `${shape}, ${years}: each year's prints`);
        for (const [top, left, right, bottom] of prints) {
          assert.ok(top >= y + px * 1.3, `${shape}, ${years}: a print starts under the title (${top} < ${y + px * 1.3})`);
          assert.ok(left >= 0 && right <= width && bottom <= height, `${shape}, ${years}: a print is on the picture`);
        }
      }
      closeAllApps();
    }
    const ctx = await desktop(t, { change: yearsOf(2), glyph: 0.6, name: "fallback" });
    await share(ctx);
    ctx.seen.painted.length = 0;
    await choose(ctx, '[value="mobile"]');
    const [text, x, , px] = placed(ctx)[0];
    const unit = Math.round(1080 * 0.065);
    assert.ok(px < unit, `too long for the phone's width at its size: smaller (${px} of ${unit})`);
    assert.ok(px >= Math.round(unit * 0.6), "no smaller than three fifths of its size");
    assert.ok(!text.endsWith("...") || px === Math.round(unit * 0.6), "cut with dots only once at its smallest");
    assert.ok(x + text.length * 0.6 * px <= 1080 - x + 1, "inside both margins");
  });

  test("a print shown large shares that photo, tilted as on the wall; under Calm nothing is tilted", async (t) => {
    for (const reduceMotion of [false, true]) {
      const ctx = await desktop(t, { reduceMotion });
      const prints = [...ctx.document.querySelectorAll("#today-wall .today-print")];
      const wall = prints.map((print) => parseFloat(print.style.getPropertyValue("--tilt")));
      click(ctx.window, prints[0].querySelector(".today-pic"));
      await share(ctx, "today-lb-share");
      assert.equal(sheet(ctx).querySelector('[name="today-export-focus"]:checked').value, "photo");
      assert.deepEqual(tiltsPainted(preview(ctx)), [wall[0]], "the photo's own tilt");
      click(ctx.window, go(ctx));
      assert.deepEqual(ctx.seen.downloads, ["on-this-day-2019.jpg"], "a photo's file is named for its year");
      await choose(ctx, '[name="today-export-focus"][value="years"]');
      assert.deepEqual(tiltsPainted(preview(ctx)), wall, "the photo's year: the wall's tilts");
      if (reduceMotion) assert.deepEqual(wall, [0, 0]);
      else assert.ok(wall.some((tilt) => tilt !== 0));
      closeAllApps();
    }
  });

  test("a picture that cannot be read part-way, or opened, or handed back: said, and no file made", async (t) => {
    const cases = [
      [{ routes: { "photo-thumb?id=2": answer(404, { error: "Not found" }) } }, "A clip's poster of 2019 could not be read (the server answered 404): no picture was made."],
      [{ routes: { "photo-file": { broken: true } } }, "A photo of 2019 could not be opened as a picture: no picture was made."],
      [{ taint: true }, "This browser would not make the picture (SecurityError): nothing was saved."],
    ];
    for (const [options, sentence] of cases) {
      const ctx = await desktop(t, options);
      await share(ctx);
      assert.equal(said(ctx).textContent, sentence);
      assert.ok(said(ctx).classList.contains("problem"));
      assert.equal(preview(ctx), null, "no picture shown half made");
      assert.equal(go(ctx).disabled, true);
      click(ctx.window, go(ctx));
      assert.deepEqual([ctx.seen.downloads, ctx.seen.shared], [[], []], "nothing handed over");
      closeAllApps();
    }
  });

  test("over a print shown large the arrow keys move nothing under the sheet; the wall's tape keeps its least height", async (t) => {
    const ctx = await desktop(t);
    click(ctx.window, ctx.document.querySelector("#today-wall .today-print .today-pic"));
    await share(ctx, "today-lb-share");
    const count = () => ctx.document.querySelector(".today-lb-count").textContent;
    assert.equal(count(), "1 of 2");
    ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    await flush(ctx.window);
    assert.equal(count(), "1 of 2", "the photo under the sheet stays");
    assert.ok(sheet(ctx), "the sheet stays open");
    const css = fs.readFileSync(path.join(REPO_ROOT, "web", "common", "today.css"), "utf8");
    assert.match(css.match(/\.today-print::before \{[^}]*\}/)[0], /min-height: 12px/, "a small print's tape is not a sliver");
  });

  test("rapid changes paint the last; rapid presses share once; a share sheet closed is not a failure", async (t) => {
    let close;
    const ctx = await desktop(t, { share: () => new Promise((resolve, reject) => { close = reject; }) });
    await share(ctx);
    await choose(ctx, '[value="mobile"]', false);
    await choose(ctx, '[value="desktop"]');
    assert.equal(sheet(ctx).querySelectorAll(".today-export-preview canvas").length, 1);
    assert.deepEqual([preview(ctx).width, preview(ctx).height], [1920, 1080], "the last asked");
    assert.equal(go(ctx).textContent, "Share");
    click(ctx.window, go(ctx));
    click(ctx.window, go(ctx));
    assert.deepEqual(ctx.seen.shared, [["on-this-day.jpg"]], "one share sheet");
    close(new ctx.window.DOMException("Share canceled", "AbortError"));
    await flush(ctx.window, 4);
    assert.equal(said(ctx).textContent, "Not shared.");
    assert.ok(!said(ctx).classList.contains("problem"));
    assert.equal(go(ctx).disabled, false, "Share again is offered");
  });
});

describe("pressing Download, and a year picked in the dropdown", () => {
  test("a double press of Download saves the file once", async (t) => {
    const ctx = await desktop(t);
    await share(ctx);
    assert.equal(go(ctx).textContent, "Download");
    click(ctx.window, go(ctx));
    click(ctx.window, go(ctx));
    assert.deepEqual(ctx.seen.downloads, ["on-this-day.jpg"], "one file saved");
  });

  test("the years picked from their pictures, several at once and more than four; the last one stays; Newest only", async (t) => {
    const ctx = await desktop(t, { change: yearsOf(6) });
    await share(ctx);
    const yearsPainted = () => words(ctx).filter((text) => /^\d{4}$/.test(text));
    const tile = (year) => sheet(ctx).querySelector(`[name="today-export-year"][value="${year}"]`);
    assert.equal(sheet(ctx).querySelectorAll(".today-export-tile img").length, 6, "each year shown by its picture");
    assert.deepEqual(yearsPainted(), ["2022", "2021", "2020", "2019"], "the window opens on its first four");
    for (const [year, painted] of [[2021, ["2022", "2020", "2019"]], [2018, ["2022", "2020", "2019", "2018"]],
      [2017, ["2022", "2020", "2019", "2018", "2017"]]]) {
      ctx.seen.painted.length = 0;
      await choose(ctx, `[name="today-export-year"][value="${year}"]`);
      assert.deepEqual(yearsPainted(), painted, `${year} ticked or unticked`);
    }
    assert.equal(printsPainted(preview(ctx)).length, 5 * 2, "five years, more than four, each its prints");
    for (const [top, left, right, bottom] of printsPainted(preview(ctx))) {
      assert.ok(left >= 0 && right <= 1080 && bottom <= 1080 && top >= 0, "a print is on the picture");
    }
    ctx.seen.painted.length = 0;
    click(ctx.window, sheet(ctx).querySelector(".today-export-newest"));
    await flush(ctx.window, 8);
    assert.deepEqual(yearsPainted(), ["2022"]);
    assert.equal(tile(2021).checked, false);
    ctx.seen.painted.length = 0;
    await choose(ctx, '[name="today-export-year"][value="2022"]');   // the last one unticked: it stays
    assert.equal(tile(2022).checked, true, "one year at least");
    assert.deepEqual(yearsPainted(), ["2022"]);
    click(ctx.window, go(ctx));
    assert.deepEqual(ctx.seen.downloads, ["on-this-day-2022.jpg"], "the one year ticked of six names the file");
  });

  test("a window of more than twelve years: All ticks the newest twelve and offers no thirteenth", async (t) => {
    const ctx = await desktop(t, { change: yearsOf(14) });
    await share(ctx);
    const every = sheet(ctx).querySelector(".today-export-every");
    assert.equal(every.textContent, "The newest 12");
    click(ctx.window, every);
    await flush(ctx.window, 8);
    const boxes = [...sheet(ctx).querySelectorAll('[name="today-export-year"]')];
    assert.deepEqual(boxes.map((box) => box.checked), [...Array(12).fill(true), false, false]);
    assert.deepEqual(boxes.map((box) => box.disabled), [...Array(12).fill(false), true, true], "a thirteenth is not offered");
    assert.equal(printsPainted(preview(ctx)).length, 12 * 2);
  });
});

describe("sharing a day from the phone", () => {
  beforeEach((t) => testClock(t));   // the phone's story turns on the test's clock

  test("the phone's menu shares the year of the story open, through the share sheet", async (t) => {
    const seen = { painted: [], downloads: [], shared: [], closed: 0 };
    const server = new FakeServer()
      .on("/api/databases", { databases: ["alpha"] })
      .on("/api/today/cloud", () => fixture("cloud")).on("/api/today/hidden", () => fixture("hidden"))
      .on("/api/today", () => fixture("day"));
    const ctx = await loadApp("phone", { t, server, url: PHONE_PAGE, before: (window) => browser(window, seen, { share: () => Promise.resolve() }) });
    await settle(ctx);
    click(ctx.window, el(ctx, "today-years").querySelector(".today-tile"));
    await settle(ctx);
    click(ctx.window, ctx.document.querySelector("#today-story .today-menu-open"));
    await settle(ctx);
    click(ctx.window, el(ctx, "today-share"));
    await flush(ctx.window, 8);
    const form = ctx.document.querySelector(".today-export form");
    assert.equal(form.querySelector('[name="today-export-focus"]:checked').value, "years");
    assert.ok(form.querySelector('[name="today-export-focus"][value="photo"]'), "the photo shown offered");
    click(ctx.window, ctx.document.querySelector(".today-export-go"));
    await flush(ctx.window, 4);
    assert.deepEqual(seen.shared, [["on-this-day.jpg"]], "the day's one year: the window's name");
    assert.equal(ctx.document.querySelector(".today-export-said").textContent, "Shared.");

    ctx.window.history.back();
    await settle(ctx);
    assert.equal(ctx.document.querySelector(".today-export"), null, "Back closes the sheet with the menu under it");
    assert.ok(el(ctx, "today-sheet").classList.contains("hidden"));
  });
});
