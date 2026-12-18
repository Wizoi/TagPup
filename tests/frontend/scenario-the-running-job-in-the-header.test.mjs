/**
 * I19: the running job in the header (docs/plans/workbench-first-slice.md, S5; web/common/job-line.js). Somebody works
 * in the Faces page while an index starts and ends, another library syncs, the server stops answering for a while, the tab is
 * hidden, and folders wait to be indexed. The line says what runs in words, the page's own library first and another's by
 * its name, links to Status, goes when the work ends, keeps its last words marked old while the server does not answer
 * (never blank, never an error), asks nothing while the tab is hidden, and holds Cancel queue while folders wait. Status,
 * every library's page, names the library of each. The answers are /api/activity/now's shape (tagpup/web/activity_routes.py
 * now); folder and library names are invented.
 */
import { test, describe, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { advance, answer, answerDialogs, flush, FakeServer, loadApp, testClock, click } from "./harness.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const AT = "2026-12-07 14:02:11";
const HEAT = { run: "index:20261207-140000", run_id: 7, parent: null, name: "Heat 1", folders: 1, percent: 40,
  message: "Reading metadata: 40%", said: "Reading metadata", started: "2026-12-07 14:00:00", state: "running" };
const SYNC = { job: "sync", run_id: 3, run: "sync:3", parent: null, started: "2026-12-07 13:59:00", state: "running",
  progress: { phase: "walk", said: "Looking at the folders", counts: { folders: 12, files: 300 } }, logs: [] };

/** What /api/activity/now answers: photo_index's index (`running`, `queued`) and the other library's running rows. */
function nowOf({ running = null, queued = [], other = [] } = {}) {
  const library = (name, indexing, jobs) => ({ name, indexing, suggesting: [], jobs, batches: [] });
  return { at: AT, syncing: null, watching: true,
    libraries: [library("other", { running: null, queued: [] }, other), library("photo_index", { running, queued }, [])],
    server: { version: "1.0", taking_work: true, requests: 1, busy: false } };
}

async function open(t, reply, app = "faces", url = "http://localhost:8090/photo_index/faces/") {
  const server = new FakeServer().on("/api/activity/now", () => reply.now);
  const ctx = await loadApp(app, { t, url, server });
  const $ = (selector) => ctx.document.querySelector(selector);
  Object.assign(ctx, {
    line: $(".chrome-job"),
    shown: () => !$(".chrome-job").classList.contains("hidden"),
    words: () => $(".chrome-job-words").textContent,
    asks: () => server.urls().filter((u) => u.includes("/api/activity/now")).length,
    tick: async (ms = 3000) => { await advance(ctx.window, ms); await flush(ctx.window, 6); },
  });
  await flush(ctx.window, 6);
  return ctx;
}

describe("I19: the running job in the header", () => {
  test("a job that starts while the page is open shows on the line, its end clears it", async (t) => {
    const reply = { now: nowOf() };
    const ctx = await open(t, reply);
    assert.ok(!ctx.shown(), "a line with nothing running");
    reply.now = nowOf({ running: HEAT });
    await ctx.tick();
    assert.ok(ctx.shown(), "the index that started is not on the line");
    assert.equal(ctx.words(), "Indexing Heat 1: Reading metadata");
    assert.equal(ctx.line.querySelector(".chrome-job-figure").textContent, "40%");
    assert.equal(ctx.line.querySelector("a").getAttribute("href"), "/activity/", "the line is no link to Status");
    reply.now = nowOf();
    await ctx.tick();
    assert.ok(!ctx.shown(), "the ended index stayed on the line");
  });

  test("the page's own library first, another's by its name", async (t) => {
    const reply = { now: nowOf({ other: [SYNC] }) };
    const ctx = await open(t, reply);
    assert.equal(ctx.words(), "Sync in other: Looking at the folders");
    reply.now = nowOf({ running: HEAT, other: [SYNC] });
    await ctx.tick();
    assert.equal(ctx.words(), "Indexing Heat 1: Reading metadata (+1 more)");
    assert.match(ctx.line.querySelector("a").title, /Sync in other: Looking at the folders/);
  });

  test("a read that fails leaves the last line, marked old with its time; the next answer is drawn again", async (t) => {
    const reply = { now: nowOf({ running: HEAT }) };
    const ctx = await open(t, reply);
    reply.now = answer(500, { success: false, error: "Internal Server Error" });
    await ctx.tick();
    assert.ok(ctx.shown(), "the line went blank when the server did not answer");
    assert.ok(ctx.line.classList.contains("old"));
    assert.equal(ctx.words(), "Indexing Heat 1: Reading metadata, as of 14:02:11");
    assert.equal(ctx.document.querySelectorAll(".error, [role=alert]:not(.hidden)").length, 0, "an error was shown");
    reply.now = nowOf();
    await ctx.tick(60000);
    assert.ok(!ctx.shown() && !ctx.line.classList.contains("old"), "the next answer was not drawn");
  });

  test("a hidden tab asks nothing, and asks at once when it is shown again", async (t) => {
    const reply = { now: nowOf({ running: HEAT }) };
    const ctx = await open(t, reply);
    let visibility = "hidden";
    Object.defineProperty(ctx.document, "visibilityState", { configurable: true, get: () => visibility });
    ctx.document.dispatchEvent(new ctx.window.Event("visibilitychange"));
    const asked = ctx.asks();
    await ctx.tick(60000);
    assert.equal(ctx.asks(), asked, "a hidden tab asked");
    visibility = "visible";
    ctx.document.dispatchEvent(new ctx.window.Event("visibilitychange"));
    await flush(ctx.window, 6);
    assert.equal(ctx.asks(), asked + 1, "the tab shown again did not ask at once");
  });

  test("Cancel queue on the line forgets the folders waiting, and goes with them", async (t) => {
    const reply = { now: nowOf({ running: HEAT, queued: [{ name: "Heat 2", folders: 1 }] }) };
    const ctx = await open(t, reply);
    ctx.server.on("/api/folder/index-cancel", () => {
      reply.now = nowOf({ running: HEAT });
      return { success: true, cancelled: ["D:\\Pictures\\Heat 2"], rerun_dropped: [], stopping: [], pending: 0 };
    });
    const cancel = ctx.line.querySelector(".chrome-job-cancel");
    assert.ok(!cancel.classList.contains("hidden"), "no Cancel queue while a folder waits");
    const answers = answerDialogs(ctx, true);
    cancel.click();
    await flush(ctx.window, 8);
    assert.deepEqual(answers.asked.map((q) => q.title), ["Forget the folders that have not started yet?"]);
    assert.deepEqual(ctx.server.calls.filter((c) => c.url.includes("index-cancel")).map((c) => [c.url, c.body]),
      [["/photo_index/api/folder/index-cancel", { all: true }]]);
    assert.ok(cancel.classList.contains("hidden"), "Cancel queue stayed with nothing waiting");
  });

  test("Cancel queue is held while it asks: Keep them sends nothing, and folders that all started meanwhile are not forgotten", async (t) => {
    const reply = { now: nowOf({ running: HEAT, queued: [{ name: "Heat 2", folders: 1 }] }) };
    const ctx = await open(t, reply);
    const cancel = ctx.line.querySelector(".chrome-job-cancel");
    const cancels = () => ctx.server.calls.filter((c) => c.url.includes("index-cancel")).length;
    const questions = () => ctx.document.querySelectorAll(".page-question");

    cancel.click();
    assert.equal(cancel.disabled, true, "Cancel queue pressable while it asks");
    cancel.click();
    assert.equal(questions().length, 1);
    click(ctx.window, questions()[0].querySelector("[data-choice='keep']"));
    await flush(ctx.window, 4);
    assert.deepEqual([cancels(), cancel.disabled], [0, false], "Keep them forgot the queue, or left Cancel queue held");

    cancel.click();
    reply.now = nowOf({ running: HEAT });   // Heat 2 started while the question was open: the line is drawn again
    await ctx.tick();
    assert.ok(cancel.classList.contains("hidden"));
    click(ctx.window, questions()[0].querySelector("[data-choice='forget']"));
    await flush(ctx.window, 4);
    assert.equal(cancels(), 0, "a queue that had all started was cancelled on the answer");
    assert.equal(cancel.disabled, false);
  });

  test("Status, every library's page, names the library of each", async (t) => {
    const ctx = await open(t, { now: nowOf({ running: HEAT }) }, "activity", "http://localhost:8090/activity/");
    assert.equal(ctx.words(), "Indexing Heat 1 in photo_index: Reading metadata");
    assert.equal(ctx.line.querySelector("a"), null, "Status links to itself");
  });
});
