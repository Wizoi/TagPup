/**
 * The Faces page's lists of people are alphabetical by the page's shared order (web/common/vocabulary.js):
 * the people sidebar by name, and by count with the alphabet breaking a tie, and the name picker.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, closeAllApps, PEOPLE_ROUTE } from "./harness.mjs";

afterEach(() => closeAllApps());

const PEOPLE = [
  { name: "Zoe Abbott", count: 3 },
  { name: "Émile Roy", count: 8 },
  { name: "anh Tran", count: 3 },
  { name: "Bao Le", count: 8 },
  { name: "Ines Tran 10", count: 1 },
  { name: "Ines Tran 3", count: 1 },
];

const TAB_OF = { "face-matching": "task-people", "unmatched-faces": "task-suggestions" };

async function open(t, { mode, order, server }) {
  const ctx = await loadApp("faces", { t, url: "http://localhost:8090/ridge-track/faces/", server });
  ctx.document.getElementById(TAB_OF[mode]).click();
  await flush(ctx.window, 6);
  if (order) {
    const sort = ctx.document.getElementById("people-sort");
    sort.value = order;
    sort.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
    await flush(ctx.window, 4);
  }
  return ctx;
}

const base = () => new FakeServer()
  .on("/api/databases", { databases: ["ridge-track"], selected: "ridge-track" })
  .on("/api/photos", []);

const titles = (ctx) => [...ctx.document.querySelectorAll("#photo-list .photo-title")].map((el) => el.textContent);

describe("the people sidebar", () => {
  const server = () => base().on("/api/people-with-counts", PEOPLE).on("/api/people", []);

  test("by name it is alphabetical, accents and case ignored, numbers in order", async (t) => {
    const ctx = await open(t, { mode: "face-matching", order: "name", server: server() });
    assert.deepEqual(titles(ctx),
      ["anh Tran", "Bao Le", "Émile Roy", "Ines Tran 3", "Ines Tran 10", "Zoe Abbott"]);
  });

  test("by count the biggest come first and the alphabet breaks a tie", async (t) => {
    const ctx = await open(t, { mode: "face-matching", order: "count", server: server() });
    assert.deepEqual(titles(ctx),
      ["Bao Le", "Émile Roy", "anh Tran", "Zoe Abbott", "Ines Tran 3", "Ines Tran 10"]);
  });

  test("the first visit is by name, and a later one starts on the last choice (#793)", async (t) => {
    const first = await open(t, { mode: "face-matching", server: server() });
    assert.equal(first.document.getElementById("people-sort").value, "name");
    assert.deepEqual(titles(first),
      ["anh Tran", "Bao Le", "Émile Roy", "Ines Tran 3", "Ines Tran 10", "Zoe Abbott"]);
    const sort = first.document.getElementById("people-sort");
    sort.value = "count";
    sort.dispatchEvent(new first.window.Event("change", { bubbles: true }));
    assert.equal(JSON.parse(first.window.localStorage.getItem("tagtuner.peopleSorts"))["face-matching"], "count");
  });
});

describe("the name picker", () => {
  test("offers people alphabetically", async (t) => {
    const people = ["Zoe Abbott", "émile Roy", "anh Tran", "Bao Le"].map((name, i) => ({ id: i + 1, name, tag: `People/${name}` }));
    const server = base().on("/api/people-with-counts", []).on(PEOPLE_ROUTE, people);
    const ctx = await open(t, { mode: "face-matching", server });
    const offered = [...ctx.document.querySelectorAll("#people-datalist option")].map((o) => o.value);
    assert.deepEqual(offered, ["anh Tran", "Bao Le", "émile Roy", "Zoe Abbott"]);
  });
});
