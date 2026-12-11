/**
 * Suggest pressed twice on a slow server (#4194): the first press's refusal arrives after the second press began.
 *
 * Press Suggest, leave the folder and come back, a poll says the folder is idle before the first start registered, press
 * again: the second run is under way when the first start is refused. The refusal belongs to a press that is no longer the
 * current one: it clears nothing of the second run and says nothing on the status line. Names are fictional.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, openFolder, pageExports, answerDialogs } from "./harness.mjs";

const FOLDER = "D:/Library/2020";

test("a refusal of an earlier press leaves the run of the later press as it is", async (t) => {
  let starts = 0;
  let polled = { status: "idle" };
  let refuse;
  const first = new Promise((resolve) => { refuse = () => resolve({ success: false, error: "Another run holds the models" }); });
  const server = new FakeServer()
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", [photoRecord({ filename: "a.jpg" })])
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/folder/suggest-status", () => polled)
    .on("/api/folder/suggest-start", () => (++starts === 1 ? first : { success: true, status: "running", in_memory: false }));
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/", server });
  answerDialogs(ctx, true);
  await openFolder(ctx, FOLDER);
  const { startSuggestions } = pageExports(ctx.window, "web/tagpup/suggestions.js");
  const { state } = pageExports(ctx.window, "web/tagpup/state.js");

  startSuggestions();
  await flush(ctx.window, 4);
  pageExports(ctx.window, "web/tagpup/suggestions.js").checkSuggestionsStatus(FOLDER);   // a poll says the folder is idle
  await flush(ctx.window, 8);
  polled = { status: "running", completed: 0, total: 1, message: "" };
  startSuggestions();
  await flush(ctx.window, 8);
  assert.equal(starts, 2);
  assert.ok(state.suggestRun, "the second run is not under way");

  refuse();
  await flush(ctx.window, 8);
  assert.ok(state.suggestRun, "the refusal of the first press cleared the second run");
  assert.notEqual(ctx.document.getElementById("status-text").textContent, "Error", "the first press's refusal is said while the second runs");
});
