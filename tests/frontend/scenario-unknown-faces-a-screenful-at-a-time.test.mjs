/**
 * Scenario P15: the owner opens Unknown Faces, the grid of thousands of cards the server built ahead (7,392 on
 * photo_index, 2026-12-12), and the page draws a screenful at a time as they scroll, never the whole grid at once.
 *
 * What is not drawn yet is still the grid's: the heading counts every card, Select All selects every card, and naming
 * the selection names every card and leaves none to be drawn later. A scroll near the end draws the next screenful,
 * whole groups, each with its cluster buttons. The building card says the step and the time so far, from the build
 * progress the page polls: a build the server began before the click says how long it has run.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { advance, answerDialogs, click, closeAllApps, FakeServer, intersect, loadApp, testClock } from "./harness.mjs";

beforeEach((t) => testClock(t));

const NAME = "Unknown Faces";
const GROUPS = 45;
const EACH = 10;

function face(id, group) {
  return {
    id, photo_path: `D:\\regatta\\p${id}.jpg`, filename: `p${id}.jpg`, box: [1, 1, 5, 5], prob: 0.99, mtime: 0,
    year: 2025, similarity: 0.9, band: "likely", cluster_id: group, cluster_name: `Cluster ${group + 1}`,
    other_names: [], suggested_name: null, suggested_similarity: 0, suggestion_strength: null,
  };
}

const FACES = Array.from({ length: GROUPS * EACH }, (_, n) => face(n + 1, Math.floor(n / EACH)));

async function open(t, statuses = [{ active: false }]) {
  let release = null;
  const held = new Promise((resolve) => { release = resolve; });
  const server = new FakeServer()
    .on("/api/unmatched-faces/people", [{ name: NAME, count: FACES.length, unit: "face", photos: FACES.length }])
    .on("/api/unmatched-faces/build-status", () => (statuses.length > 1 ? statuses.shift() : statuses[0]))
    .on("/api/unmatched-faces/person-matches", () => held.then(() => ({
      faces: FACES, total_count: FACES.length, unclustered_total: 0, unclustered_shown: 0, has_more: false,
    })))
    .on("/api/faces/match-bulk", (url, body) => ({ success: true, matched: body.face_ids.length, change: 7 }))
    .on("/api/people-with-counts", [])
    .on("/api/people", []);
  const ctx = await loadApp("faces", {
    t, server, url: `http://localhost:8090/regatta/faces/?mode=unmatched-faces&person=${encodeURIComponent(NAME)}`,
  });
  return { ...ctx, server, release };
}

const cards = (document) => document.querySelectorAll("#matching-faces-grid .face-match-item").length;
const more = (document) => document.querySelector("#matching-faces-grid .grid-more");

describe("Unknown Faces is drawn a screenful at a time", () => {
  afterEach(() => closeAllApps());

  test("opening it draws one screenful of whole groups, and the heading counts every card", async (t) => {
    const { window, document, release } = await open(t);
    release();
    await advance(window, 100);
    assert.equal(cards(document), 200, "the whole grid was drawn at once, or less than a screenful");
    assert.equal(document.querySelectorAll(".matching-group-section").length, 20, "a group was drawn in part");
    assert.match(document.getElementById("matching-person-count").textContent, /^450 /);
    assert.ok(document.querySelector(".matching-group-section .cluster-action"), "a group lost its cluster buttons");
  });

  test("scrolling near the end draws the next screenful, until every card is drawn", async (t) => {
    const { window, document, release } = await open(t);
    release();
    await advance(window, 100);
    await intersect(window, [more(document)]);
    assert.equal(cards(document), 400, "the scroll drew nothing more");
    await intersect(window, [more(document)]);
    assert.equal(cards(document), 450);
    assert.equal(more(document), null, "the grid drawn whole still watches for a scroll");
  });

  test("Select All then naming covers every card, drawn or not", async (t) => {
    const { window, document, server, release } = await open(t);
    release();
    await advance(window, 100);
    const button = document.getElementById("btn-matching-select-all");
    click(window, button);
    await advance(window, 30);
    assert.equal(button.textContent, "Select None", "the cards not drawn yet were left out of all");
    document.getElementById("input-reassign-name").value = "Wren Hallett";
    document.getElementById("input-reassign-name").dispatchEvent(new window.Event("input"));
    answerDialogs({ window, document }, () => true);
    click(window, document.getElementById("btn-reassign-selected"));
    await advance(window, 100);
    const sent = server.lastBody("/api/faces/match-bulk");
    assert.ok(sent, "nothing was named");
    assert.equal(sent.face_ids.length, 450, "the naming left out the cards not drawn yet");
    assert.equal(cards(document), 0, "a named card is still on screen");
    assert.match(document.getElementById("matching-person-count").textContent, /^0 /);
    const left = more(document);
    if (left) await intersect(window, [left]);
    assert.equal(cards(document), 0, "a scroll drew a card already named");
  });

  test("the building card says the step and the time so far of the build the server began before the click", async (t) => {
    const { window, document, release } = await open(t, [
      { name: NAME, active: true, stage: "grouping", message: "Grouping the faces", percent: 40, step: 2, steps: 5,
        seconds: 125 },
    ]);
    await advance(window, 1000);
    assert.equal(document.getElementById("grid-build-text").textContent,
      "Grouping the faces \u2014 step 2 of 5, 2 min 05 s so far \u2014 40%");
    release();
    await advance(window, 100);
    assert.ok(document.getElementById("grid-build-progress").classList.contains("hidden"));
  });
});
