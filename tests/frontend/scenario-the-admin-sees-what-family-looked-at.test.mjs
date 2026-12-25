/**
 * Owner scenario (I31): the admin reads what the family looked at on the Usage view (/<library>/workbench/#usage;
 * web/workbench/usage.js; docs/plans/usage-statistics-and-edit-audit.md, cut 2). Popular draws the counts, the photos
 * (each opening its folder in Browse), areas of interest and quiet areas; People's table opens a person's detail with a
 * link to History filtered to them, which lists their changes alone, says whose, and Show everyone lists all; Recording turns recording off and clears one person behind a question. Rapid period
 * and tab clicks draw only the last ask's reply; nothing recorded is a sentence; a read that fails says so with Try again.
 * Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps } from "./harness.mjs";

afterEach(() => closeAllApps());

const LIBRARY = "hollow-farm";
const AT = `http://localhost:8090/${LIBRARY}/workbench/#usage`;
const DAYS = Array.from({ length: 30 }, (_, i) => `2026-03-${String(i + 1).padStart(2, "0")}`);

const POPULAR = { more: false, total: 1, next_offset: 1, photos: [
  { id: 7, name: "gull.jpg", folder: "D:\\Pictures\\Coast\\Cliffs", mtime: 1, seen: 3, opened: 4, ms: 65000, people: 2 }] };
const summary = (seen, popular = POPULAR) => ({ success: true, recorded: true, totals: { seen, opened: 3, folders: 2, people: 2 },
  areas: [{ id: 2, path: "D:\\Pictures\\Coast", name: "Coast", photos: 3, seen: 5, opened: 4, ms: 65000 }],
  quiet: [{ id: 3, path: "D:\\Pictures\\Garden", name: "Garden", photos: 40 }], popular });
const PEOPLE = { success: true, recording: true, detail_days: 90, days: DAYS, people: [
  { login: "wren", name: "Wren Holloway", role: "viewer", status: "", last_seen: "2026-03-30", active_days: 2,
    bars: DAYS.map(() => [1, 0]), seen: 3, opened: 3, ms: 60000, edits: 0, top_folder: { path: "D:\\Pictures\\Coast", name: "Coast" } },
  { login: "plover", name: null, role: null, status: "gone", last_seen: "2026-03-20", active_days: 1,
    bars: DAYS.map(() => [0, 0]), seen: 1, opened: 0, ms: 0, edits: 1, top_folder: null }] };
const PERSON = { success: true, login: "wren", folders: [{ path: "D:\\Pictures\\Coast\\Cliffs", name: "Cliffs", seen: 2, opened: 3, ms: 60000 }],
  opened: [{ day: "2026-03-30", path: "D:\\Pictures\\Coast\\Cliffs", name: "Cliffs", seen: 2, opened: 3, ms: 60000 }] };

async function usagePage(t, server) {
  const ctx = await loadApp("workbench", { t, url: AT, server: server.on("/api/databases", { databases: [LIBRARY] }) });
  await flush(ctx.window, 8);
  ctx.text = () => ctx.document.querySelector(".usage-body").textContent;
  ctx.tab = async (name) => {
    click(ctx.window, ctx.document.querySelector(`.usage-tab[data-tab="${name}"]`));
    await flush(ctx.window, 8);
  };
  return ctx;
}

describe("the Usage view", () => {
  test("Popular draws the counts, photos opening their folder in Browse, areas and quiet areas, from one ask", async (t) => {
    const server = new FakeServer().on("/api/usage/summary", summary(5));
    const { document, text } = await usagePage(t, server);
    assert.equal(document.title, "TagPup - Activity");
    assert.match(text(), /5 photos seen, 3 opened, in 2 folders, by 2 people\./);
    assert.equal(document.querySelector(".usage-since"), null, "thirty days are all days");
    assert.match(text(), /Counted by each person's browser/);
    const photo = document.querySelector(".usage-photo");
    assert.equal(photo.getAttribute("href"), `/${LIBRARY}/?view=folder&value=${encodeURIComponent("D:\\Pictures\\Coast\\Cliffs")}&recursive=0`);
    assert.deepEqual([...document.querySelectorAll(".usage-folders .usage-folder")].map((a) => a.textContent), ["Coast", "Garden"]);
    assert.deepEqual(server.urls().filter((u) => u.includes("/api/usage/")).map((u) => u.split("?")[0].split("/").pop()), ["summary"]);
  });

  test("Show more asks from the server's next offset, and a failed ask can be pressed again", async (t) => {
    const card = (id) => ({ ...POPULAR.photos[0], id, name: `heron-${id}.jpg` });
    let fail = true;
    const first = { more: true, total: 4, next_offset: 2, photos: [card(1)] };
    const server = new FakeServer().on("/api/usage/summary", summary(5, first)).on("/api/usage/popular", () => {
      if (fail) return Promise.reject(new Error("down"));
      return { success: true, more: false, total: 4, next_offset: 4, photos: [card(3), card(4)] };
    });
    const { document, window } = await usagePage(t, server);
    const more = [...document.querySelectorAll(".usage-body button")].find((b) => b.textContent === "Show more");
    assert.ok(more && !more.hidden);
    click(window, more);
    await flush(window, 8);
    assert.equal(more.disabled, false, "a failed ask leaves the button to press again");
    assert.notEqual(document.querySelector(".usage-status").textContent, "");
    fail = false;
    click(window, more);
    await flush(window, 8);
    const asked = server.urls().filter((u) => u.includes("/api/usage/popular"));
    assert.ok(asked.length === 2 && asked.every((u) => /offset=2\b/.test(u)),
      "the first photos came with the summary; Show more asked from the server's next offset, past the photo it dropped");
    assert.deepEqual([...document.querySelectorAll(".usage-photo-name")].map((n) => n.textContent),
      ["heron-1.jpg", "heron-3.jpg", "heron-4.jpg"]);
    assert.equal(more.hidden, true);
  });

  test("Last year says the month it starts at, counted whole", async (t) => {
    const server = new FakeServer().on("/api/usage/summary", { ...summary(5), months_from: "2025-03" });
    const { document } = await usagePage(t, server);
    assert.match(document.querySelector(".usage-since").textContent, /^Since Mar 2025/);
  });

  test("rapid period clicks draw only the last ask's reply", async (t) => {
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const server = new FakeServer()
      .on("/api/usage/summary", (url) => (url.includes("period=7") ? held.then(() => summary(70)) : summary(5)))
      .on("/api/usage/popular", POPULAR);
    const { document, window, text } = await usagePage(t, server);
    const period = document.querySelector(".usage-select");
    period.value = "7";
    period.dispatchEvent(new window.Event("change"));
    await flush(window, 2);
    const again = document.querySelector(".usage-select");
    again.value = "365";
    again.dispatchEvent(new window.Event("change"));
    await flush(window, 8);
    release();
    await flush(window, 8);
    assert.match(text(), /5 photos seen/);
    assert.doesNotMatch(text(), /70 photos seen/);
  });

  test("nothing recorded is a sentence, and a read that fails says so with Try again", async (t) => {
    let failing = true;
    const server = new FakeServer()
      .on("/api/usage/summary", () => (failing ? Promise.reject(new Error("down")) : { ...summary(0), recorded: false }))
      .on("/api/usage/popular", { ...POPULAR, photos: [] });
    const { document, window, text } = await usagePage(t, server);
    const retry = [...document.querySelectorAll(".usage-body button")].find((b) => b.textContent === "Try again");
    assert.ok(retry, text());
    failing = false;
    click(window, retry);
    await flush(window, 8);
    assert.match(text(), /Nothing has been recorded yet/);
  });

  test("People opens a person's detail with a link to History filtered to them; the gone are marked", async (t) => {
    const server = new FakeServer().on("/api/usage/summary", summary(5)).on("/api/usage/popular", POPULAR)
      .on("/api/usage/people", PEOPLE).on("/api/usage/person", PERSON);
    const { document, window, text, tab } = await usagePage(t, server);
    await tab("people");
    assert.match(text(), /plover, no longer in the accounts/);
    click(window, document.querySelector('.usage-person[data-login="wren"] td'));
    await flush(window, 8);
    assert.equal(document.querySelector(".usage-history").getAttribute("href"), "#admin/activity/changes?by=wren");
    assert.match(document.querySelector(".usage-detail").textContent, /2026-03-30Cliffs3 opened, 1 min/);
  });

  test("the History link lists their changes alone with the rail on Admin, and Show everyone lists all", async (t) => {
    const change = (id, actor) => ({ id, operation: "photo_tags", status: "applied", created: "2026-03-30 10:00:00",
      applied: "2026-03-30 10:00:00", undone: null, summary: {}, rows: {}, files: {}, actor, undoable: false, why_not: null });
    const server = new FakeServer().on("/api/history", (url) => (url.includes("by=wren")
      ? { library: LIBRARY, by: { login: "wren", name: "Wren Holloway" }, changes: [change(4, "Wren Holloway")] }
      : { library: LIBRARY, by: null, changes: [change(4, "Wren Holloway"), change(3, "Tern Ashby")] }));
    const ctx = await loadApp("workbench", { t, url: `http://localhost:8090/${LIBRARY}/workbench/#history?by=wren`,
      server: server.on("/api/databases", { databases: [LIBRARY] }) });
    const { document, window } = ctx;
    await flush(window, 8);
    assert.ok(server.urls().some((u) => u.includes("/api/history?") && u.includes("by=wren")), server.urls().join(" "));
    assert.equal(document.querySelector(".history-by").textContent, "Changes by Wren Holloway · Show everyone");
    assert.equal(document.querySelectorAll(".history-change").length, 1);
    assert.deepEqual([...document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["admin"]);
    window.location.hash = "#history";
    window.dispatchEvent(new window.HashChangeEvent("hashchange"));
    await flush(window, 8);
    assert.equal(document.querySelector(".history-by").textContent, "");
    assert.equal(document.querySelectorAll(".history-change").length, 2, "Show everyone lists every change");
  });

  test("History's filter bar: each filter is in the hash and the ask, rapid changes draw only the last reply", async (t) => {
    const change = (id) => ({ id, operation: "bulk tags", status: "applied", created: "2026-12-12 10:00:00",
      applied: "2026-12-12 10:00:00", undone: null, summary: {}, rows: {}, files: {}, actor: "Wren Holloway", undoable: false, why_not: null });
    const out = [];
    const server = new FakeServer().on("/api/databases", { databases: [LIBRARY] })
      .on("/api/history", (url) => new Promise((resolve) => out.push({ url, resolve })));
    const reply = (at, ids) => out[at].resolve({ library: LIBRARY, by: null, changes: ids.map(change),
      kinds: [{ kind: "bulk tags", label: "bulk tags" }, { kind: "rotate", label: "rotate" }],
      people: [{ login: "wren", name: "Wren Holloway" }] });
    const ctx = await loadApp("workbench", { t, url: `http://localhost:8090/${LIBRARY}/workbench/#history?folder=D%3A%5CPictures%5CKite%20day`, server });
    const { document, window } = ctx;
    await flush(window, 8);
    assert.match(out[0].url, /folder=D%3A%5CPictures%5CKite\+day/, "the hash's folder is asked");
    reply(0, [9, 8]);
    await flush(window, 8);
    assert.equal(document.querySelector(".history-filter-folder").value, "D:\\Pictures\\Kite day");
    assert.deepEqual([...document.querySelectorAll(".history-filter-by option")].map((o) => o.textContent), ["Everyone", "Wren Holloway"]);
    const pick = async (name, value) => {
      const select = document.querySelector(`.history-filter-${name}`);
      select.value = value;
      select.dispatchEvent(new window.Event("change", { bubbles: true }));
      window.dispatchEvent(new window.HashChangeEvent("hashchange"));
      await flush(window, 8);
    };
    await pick("what", "rotate");
    await pick("when", "7");
    assert.equal(window.location.hash, "#admin/activity/changes?what=rotate&when=7&folder=D%3A%5CPictures%5CKite+day");
    assert.match(out[2].url, /what=rotate&folder=D%3A%5CPictures%5CKite\+day&days=7/);
    reply(2, [7]);
    await flush(window, 8);
    reply(1, [6, 5, 4]);                       // the reply to the ask before: dropped
    await flush(window, 8);
    assert.deepEqual([...document.querySelectorAll(".history-change")].map((li) => li.dataset.change), ["7"]);
    assert.equal(document.querySelector(".history-filter-when").value, "7");
    assert.ok(document.querySelector(".history-clear"), "Clear filters is offered");
    const box = document.querySelector(".history-filter-folder");
    box.value = "Westward ";                  // a folder's name, which the library holds no folder of
    box.dispatchEvent(new window.Event("change", { bubbles: true }));
    window.dispatchEvent(new window.HashChangeEvent("hashchange"));
    await flush(window, 8);
    assert.match(out[3].url, /folder=Westward&/);
    out[3].resolve({ library: LIBRARY, by: null, changes: [], kinds: [], people: [], folders: 0 });
    await flush(window, 8);
    assert.equal(document.querySelector(".history-empty").textContent, "No folder Westward in this library.");
  });

  test("Recording turns recording off and clears one person after asking", async (t) => {
    const server = new FakeServer().on("/api/usage/summary", summary(5)).on("/api/usage/popular", POPULAR)
      .on("/api/usage/recording", (u, body) => (body ? { success: true, recording: body.on, changed: 1 }
        : { success: true, recording: true, detail_days: 90, people: [{ login: "wren", name: "Wren Holloway", status: "" },
          { login: "crake", name: null, status: "gone" }] }))
      .on("/api/usage/clear", { success: true, cleared: 4, who: "wren" });
    const { document, window, tab } = await usagePage(t, server);
    await tab("recording");
    assert.match(document.querySelector(".usage-body").textContent, /Only the admin sees what is recorded/);
    assert.ok(!server.urls().some((u) => u.includes("/api/usage/people")), "the switch and whom to clear: one light read");
    assert.deepEqual([...document.querySelectorAll(".usage-clear option")].map((o) => o.value), ["", "wren", "crake"]);
    const on = document.querySelector(".usage-switch input");
    on.checked = false;
    on.dispatchEvent(new window.Event("change"));
    await flush(window, 8);
    assert.deepEqual(server.calls.filter((c) => c.url.includes("/api/usage/recording") && c.body).map((c) => c.body), [{ on: false }]);
    const who = document.querySelector(".usage-clear select");
    who.value = "wren";
    click(window, [...document.querySelectorAll(".usage-clear button")][0]);
    await flush(window, 4);
    click(window, [...document.querySelectorAll("button")].find((b) => b.textContent === "Clear" && b !== null && !b.closest(".usage-clear")));
    await flush(window, 8);
    assert.deepEqual(server.lastBody("/api/usage/clear"), { who: "wren" });
    assert.match(document.querySelector(".usage-status").textContent, /4 recorded row\(s\) of wren cleared/);
  });
});
