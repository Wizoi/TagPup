/**
 * "Last changed by" under a photo's size and camera in Image Details (web/tagpup/last-change.js; GET
 * /api/history/last-change; docs/plans/usage-statistics-and-edit-audit.md, cut 3). The line is hidden from the moment a
 * photo is shown until the server answers for it; a reply for a photo no longer shown -- the owner arrowed on while a
 * share was slow -- is dropped, so the line never names who changed another photo. Fictional names only.
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, closeAllApps, openFolder, click, PHOTO_WRITES } from "./harness.mjs";

const photo = (id, name) => ({ id, path: `D:\\Pictures\\Pier\\${name}`, filename: name, tags: [], people: [], captions: [],
  title: "", writes: PHOTO_WRITES, camera: "", lens: "" });

const settle = (window, ms = 40) => new Promise((r) => window.setTimeout(r, ms));

afterEach(() => closeAllApps());

test("the line waits for its photo's answer, and an answer for the photo before is dropped", async (t) => {
  const held = new Map();   // photo id -> the answer's resolve, the reply held as a slow share holds it
  const server = new FakeServer()
    .on("/api/folder/scan", [photo(1, "gull.jpg"), photo(2, "tern.jpg")])
    .on("/api/taxonomy/tree", []).on("/api/people", []).on("/api/tags", [])
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/history/last-change", (url) => new Promise((resolve) => held.set(Number(new URL(url, "http://x").searchParams.get("photo")), resolve)));
  const { window, document } = await loadApp("tagpup", { server, t });
  await openFolder({ document, window }, "D:\\Pictures\\Pier");
  await settle(window, 60);
  const line = () => ({ hidden: document.getElementById("detail-changed-item").classList.contains("hidden"),
    text: document.getElementById("detail-changed").textContent });
  const open = async (name) => {
    click(window, [...document.querySelectorAll(".photo-item-file")].find((el) => el.dataset.path.endsWith("\\" + name)));
    await settle(window);
  };

  await open("gull.jpg");
  assert.ok(held.has(1), "asked for the photo shown");
  assert.equal(line().hidden, true, "hidden until answered");
  await open("tern.jpg");
  held.get(1)({ last: { by: "Heron Holloway", when: "2026-12-12 09:00" } });
  await settle(window);
  assert.equal(line().hidden, true, "the gull's answer is dropped: the tern is shown");
  held.get(2)({ last: { by: "Tern Holloway", when: "2026-12-12 10:31" } });
  await settle(window);
  assert.deepEqual(line(), { hidden: false, text: "Tern Holloway, 2026-12-12 10:31" });
  await open("gull.jpg");
  assert.equal(line().hidden, true, "shown again, the line waits again: no name from the photo before");
  held.get(1)({ last: null });
  await settle(window);
  assert.equal(line().hidden, true, "no one to name");
});
