/**
 * Owner scenario: another library is chosen from the header's pill (web/common/chrome.js) while a folder is open and
 * a selection's edit (a suggestion chip: the library's bulk edit, bulk-edit.js) is out.
 *
 * Another page asks while a bulk edit is out (edits.js leaveThen: Stay first, or Leave); the edit goes on to its end on
 * the server whatever the page does. What the switch must not do is let the edit, asked under the folder's library, land
 * on the library just chosen. api.js resolves the library from the page's URL at each call (web/common/api.js), and this
 * checks that the edit sent before the switch carries the library it was asked in, and nothing reaches the other.
 *
 * The folder does not go with the switch (folder.js leaveForLibrary); opened in the other
 * library (two libraries holding one folder), the scan this browser kept of it was the
 * first library's: the other library must scan
 * the folder itself and show none of the first one's records or suggestions as
 * "(cached)" (docs/findings.md, #1359).
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, click, openFolder, closeAllApps, pageExports, fromThePill, answerDialogs, LEAVE_OPEN } from "./harness.mjs";
import { editReply } from "./view-page.mjs";

const FOLDER = "D:/Library/2020";

const PHOTOS = [
  photoRecord({ filename: "a.jpg", tags: [], people: [] }),
  photoRecord({ filename: "b.jpg", tags: [], people: [] }),
];

const OFFERED = ["Cross Country"];

function build() {
  const held = [];
  // The bulk edit waits until the test answers it (held.shift()()), as the real route would when it is done.
  const hold = (url, body) => new Promise((resolve) => held.push(() => resolve(editReply({ op: body.op, total: 2,
    requested: 2, changed: 2 }))));
  const server = new FakeServer()
    .on("/api/tags", OFFERED)
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["alpha", "beta"] })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", () => PHOTOS.map((p) => ({ ...p, tags: [...p.tags], people: [...p.people] })))
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/library/bulk-edit", hold)
    .on("/api/folder/suggest-status", {
      status: "completed",
      suggestions: Object.fromEntries(PHOTOS.map((p) => [p.path, {
        people: [], tags: OFFERED.map((tag) => ({ tag, score: 0.9 })),
      }])),
    });
  return { server, held };
}

async function loadSelected(t) {
  const { server, held } = build();
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/alpha/", server });
  await openFolder(ctx, FOLDER);
  for (const box of ctx.document.querySelectorAll(".thumbnail-checkbox")) click(ctx.window, box);
  await flush(ctx.window, 6);
  for (let i = 0; i < 50 && chips(ctx).length < OFFERED.length; i++) {
    await new Promise((resolve) => ctx.window.setTimeout(resolve, 20));
  }
  // The chip's question, every time (bulk-edit.js), and the folder's (folder.js leaveForLibrary), OK; the question about the
  // edit out is the test's.
  const yesOrNo = (question) => question.choices.some(([value]) => value === "ok");
  const dialogs = answerDialogs(ctx, (question) => (yesOrNo(question) ? true : LEAVE_OPEN));
  return { ...ctx, held, dialogs };
}

const chips = (ctx) => [...ctx.document.querySelectorAll("#selection-suggested-tags-list .suggestion-chip")];
const chip = (ctx, name) => chips(ctx).find((c) => c.textContent.includes(name));
const leaveButton = (ctx) => [...ctx.document.querySelectorAll(".waiting-changes-modal button")].find((b) => b.textContent === "Leave");

afterEach(() => closeAllApps());

describe("choosing another library while a selection's edit is out", () => {
  test("asks once, Leave goes, and the edit out still goes to the library it was asked in", async (t) => {
    const ctx = await loadSelected(t);
    click(ctx.window, chip(ctx, "Cross Country"));
    await flush(ctx.window, 8);
    assert.equal(ctx.held.length, 1, "the bulk edit was not sent");
    assert.equal(ctx.server.urls().at(-1), "/alpha/api/library/bulk-edit");

    // The folder open is asked about, once; then the edit out (another page would not say how it ended): Leave.
    const before = ctx.dialogs.asked.length;
    await fromThePill(ctx, "beta");
    const asked = ctx.dialogs.asked.slice(before).filter((question) => question.choices.some(([value]) => value === "ok"))
      .map((question) => question.message);
    assert.equal(asked.length, 1, asked.join("|"));
    assert.match(asked[0], /2020 will be closed/);
    assert.ok(leaveButton(ctx), "the bulk edit out was not asked about");
    click(ctx.window, leaveButton(ctx));
    await flush(ctx.window, 8);
    assert.equal(pageExports(ctx.window, "web/tagpup/state.js").state.scannedFolder, null, "the folder went with the switch");

    // The edit, still out, was never sent again under the library just chosen.
    assert.equal(ctx.held.length, 1, "a second edit went out on switching");
    assert.equal(
      ctx.server.urlsStartingWith("/beta/").length, 0,
      "a request reached the library just chosen before its page loaded"
    );
    assert.ok(
      ctx.server.urlsStartingWith("/alpha/").includes("/alpha/api/library/bulk-edit"),
      "the edit's URL no longer names the library it was asked in"
    );

    // Answered late, it still lands on the page it was asked from -- the only library it was ever addressed to.
    ctx.held.shift()();
    await flush(ctx.window, 8);
    assert.equal(ctx.server.calls.filter((c) => c.url.includes("bulk-edit")).length, 1, "the edit was sent again");
    assert.equal(ctx.server.urlsStartingWith("/beta/").length, 0, "the edit ended up reaching beta");
  });
});

describe("choosing another library with a folder open", () => {
  // beta holds the same folder, with photos of its own and no suggestions yet.
  const BETA_PHOTOS = [photoRecord({ filename: "c.jpg", tags: [], people: [] })];

  function betaServer() {
    return new FakeServer()
      .on("/api/tags", [])
      .on("/api/people", [])
      .on("/api/taxonomy/tree", [])
      .on("/api/databases", { databases: ["alpha", "beta"] })
      .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
      .on("/api/folder/scan", () => BETA_PHOTOS.map((p) => ({ ...p, tags: [], people: [] })))
      .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
      .on("/api/folder/suggest-status", { status: "idle" });
  }

  // What this browser keeps for the site, carried to the page the picker loads (one origin, one local storage).
  const kept = (window) => Object.fromEntries(Object.keys(window.localStorage).map((k) => [k, window.localStorage.getItem(k)]));
  // Copied into this realm: a kept scan is parsed in the page's, and its arrays are not this one's.
  const names = (ctx) => [...pageExports(ctx.window, "web/tagpup/state.js").state.folderPhotos].map((p) => p.filename).sort();

  test("the other library scans the folder itself, and the first one's scan is still its own", async (t) => {
    const alpha = await loadSelected(t);
    assert.deepEqual(names(alpha), ["a.jpg", "b.jpg"]);
    assert.ok(chip(alpha, "Cross Country"), "alpha's suggestion was not shown");
    await fromThePill(alpha, "beta");   // the folder's question, OK
    const storage = kept(alpha.window);

    // beta, with the same folder opened there by its address.
    const beta = await loadApp("tagpup", {
      t, server: betaServer(),
      url: "http://localhost:8090/beta/?path=" + encodeURIComponent(FOLDER),
      before: (window) => Object.entries(storage).forEach(([k, v]) => window.localStorage.setItem(k, v)),
    });
    await flush(beta.window, 10);
    assert.ok(beta.server.urls().some((u) => u.startsWith("/beta/api/folder/scan")), "beta showed a scan it never made");
    assert.deepEqual(names(beta), ["c.jpg"], "beta shows alpha's records");
    assert.doesNotMatch(beta.document.getElementById("list-stats").textContent, /cached/);
    assert.deepEqual(Object.keys(pageExports(beta.window, "web/tagpup/state.js").state.folderSuggestions), [],
      "beta holds alpha's suggestions");

    // Back on alpha, the folder is alpha's as it was kept: beta's scan did not take its place.
    const storageAfter = kept(beta.window);
    const back = await loadApp("tagpup", {
      t, server: build().server,
      url: "http://localhost:8090/alpha/?path=" + encodeURIComponent(FOLDER),
      before: (window) => Object.entries(storageAfter).forEach(([k, v]) => window.localStorage.setItem(k, v)),
    });
    await flush(back.window, 10);
    assert.deepEqual(names(back), ["a.jpg", "b.jpg"], "alpha shows beta's records");
    assert.equal(back.server.urls().filter((u) => u.includes("/api/folder/scan")).length, 0, "alpha's own kept scan was not used");
  });
});
