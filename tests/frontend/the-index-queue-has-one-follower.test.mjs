/**
 * What runs has one reader on each page of a library, and the library's index queue one follower (plan
 * docs/plans/working-on-a-new-folder.md, cut F's review; #3960): the header's job line (web/common/job-line.js) asks GET
 * /api/activity/now every 3 s while the page is in view and tells the page each answer (onJobsHeard); TagPup's follower
 * (web/tagpup/suggestions.js indexesHeard) and the Faces page's (web/faces/indexing.js) follow the queue from those answers,
 * asking a folder's index-status once at its run's end, and nothing while it runs. They were a second reader: each asked
 * GET /api/folder/index-active (a route gone with them) and index-status every second while an index ran. TagPup's follower is the one place that
 * reads again what the queue's moves change -- the Library pane's Folders tab marked out of date when what the queue
 * holds changes, and at most every NAV_QUEUED_MS while a folder is being indexed. Cut F had a second clock: navigator.js
 * read the Folders tab again on a 5 s timer of its own while it marked a folder. The phone's page follows no index.
 *
 * Fails when a module other than the job line asks what runs, when a module other than the
 * two followers asks a folder's index-status, when navigator.js sets a timer other than its two pauses (the counts' after
 * an edit, the filter's), or when the Folders tab is read again on a timer while what runs is not answered.
 */
import { readdirSync, readFileSync } from "node:fs";
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { closeAllApps, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

const WEB = new URL("../../web/", import.meta.url);
const ASKS = { now: /api\/activity\/now/, status: /api\/folder\/index-status/ };
/** A module's code without its comments: a comment naming the route is no ask. */
const code = (source) => source.split("\n").filter((line) => !/^\s*(\/\/|\/?\*)/.test(line)).join("\n");

/** The modules of a library's pages (web/tagpup, web/faces, web/common) whose source asks `route`. */
function askers(route) {
  return ["tagpup", "faces", "common"].flatMap((dir) => {
    const folder = new URL(`${dir}/`, WEB);
    return readdirSync(folder).filter((name) => name.endsWith(".js"))
      .filter((name) => route.test(code(readFileSync(new URL(name, folder), "utf-8"))))
      .map((name) => `${dir}/${name}`);
  });
}

describe("what runs has one reader, and the index queue one follower, on each page", () => {
  test("the header's job line alone asks what runs; the two followers alone ask a folder's index-status", () => {
    assert.deepEqual(askers(ASKS.now), ["common/job-line.js"]);
    assert.deepEqual(askers(ASKS.status), ["tagpup/suggestions.js", "faces/indexing.js"]);
  });

  test("navigator.js keeps no clock of its own: its timers are the counts' pause and the filter's", () => {
    const source = readFileSync(new URL("tagpup/navigator.js", WEB), "utf-8");
    const timers = [...source.matchAll(/([\w.]+)\s*=\s*window\.setTimeout\(/g)].map((match) => match[1]);
    assert.deepEqual(timers.sort(), ["nav.timer", "sec.filterTimer"]);
    assert.equal((source.match(/setTimeout\(/g) || []).length, timers.length, "a timer set without a name");
    assert.doesNotMatch(source, /setInterval\(/);
  });
});

describe("what runs not answered", () => {
  beforeEach((t) => testClock(t));

  afterEach(() => {
    closeAllApps();
    assert.deepEqual(pageErrors(), [], "the page raised an error");
  });

  test("the Folders tab marking a folder indexing is not read again on a timer: the follower has heard nothing", async (t) => {
    const folders = { folders: [
      { path: "D:\\Pictures", name: "Pictures", parent: null, direct: 2, recursive: 3, queue: null },
      { path: "D:\\Pictures\\Relay Day", name: "Relay Day", parent: "D:\\Pictures", direct: 1, recursive: 1, queue: "indexing" },
    ] };
    const ctx = await loadViewPage(t, { search: "?view=all", navigator: { folders } });
    ctx.server.first("/api/activity/now", { error: "Internal Server Error" }, { status: 500 });
    await ctx.settle(10000);   // the job line's asks fail, and wait longer each time (poll.js)
    const read = ctx.navigatorAsked.filter((name) => name === "folders").length;
    assert.ok(read >= 1, "fixture: the Folders tab was not read");
    await ctx.settle(60000);
    assert.equal(ctx.navigatorAsked.filter((name) => name === "folders").length, read, "the Folders tab follows the queue on a clock of its own");
  });
});
