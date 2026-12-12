/**
 * Owner scenario (I31): the admin reads what the family looked at on the Usage view (/<library>/workbench/#usage;
 * web/workbench/usage.js; docs/plans/usage-statistics-and-edit-audit.md, cut 2). Popular draws the counts, the photos
 * (each opening its folder in Browse), areas of interest and quiet areas; People's table opens a person's detail with a
 * link to History filtered to them; Recording turns recording off and clears one person behind a question. Rapid period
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

const summary = (seen) => ({ success: true, recorded: true, totals: { seen, opened: 3, folders: 2, people: 2 },
  areas: [{ id: 2, path: "D:\\Pictures\\Coast", name: "Coast", photos: 3, seen: 5, opened: 4, ms: 65000 }],
  quiet: [{ id: 3, path: "D:\\Pictures\\Garden", name: "Garden", photos: 40 }] });
const POPULAR = { success: true, more: false, total: 1, photos: [
  { id: 7, name: "gull.jpg", folder: "D:\\Pictures\\Coast\\Cliffs", mtime: 1, seen: 3, opened: 4, ms: 65000, people: 2 }] };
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
  test("Popular draws the counts, photos opening their folder in Browse, areas and quiet areas", async (t) => {
    const server = new FakeServer().on("/api/usage/summary", summary(5)).on("/api/usage/popular", POPULAR);
    const { document, text } = await usagePage(t, server);
    assert.equal(document.title, "TagPup - Usage");
    assert.match(text(), /5 photos seen, 3 opened, in 2 folders, by 2 people\./);
    assert.match(text(), /Counted by each person's browser/);
    const photo = document.querySelector(".usage-photo");
    assert.equal(photo.getAttribute("href"), `/${LIBRARY}/?view=folder&value=${encodeURIComponent("D:\\Pictures\\Coast\\Cliffs")}&recursive=0`);
    assert.deepEqual([...document.querySelectorAll(".usage-folders .usage-folder")].map((a) => a.textContent), ["Coast", "Garden"]);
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
    assert.equal(document.querySelector(".usage-history").getAttribute("href"), "#history?by=wren");
    assert.match(document.querySelector(".usage-detail").textContent, /2026-03-30Cliffs3 opened, 1 min/);
  });

  test("Recording turns recording off and clears one person after asking", async (t) => {
    const server = new FakeServer().on("/api/usage/summary", summary(5)).on("/api/usage/popular", POPULAR)
      .on("/api/usage/people", PEOPLE)
      .on("/api/usage/recording", (u, body) => ({ success: true, recording: body.on, changed: 1 }))
      .on("/api/usage/clear", { success: true, cleared: 4, who: "wren" });
    const { document, window, tab } = await usagePage(t, server);
    await tab("recording");
    assert.match(document.querySelector(".usage-body").textContent, /Only the admin sees what is recorded/);
    const on = document.querySelector(".usage-switch input");
    on.checked = false;
    on.dispatchEvent(new window.Event("change"));
    await flush(window, 8);
    assert.deepEqual(server.lastBody("/api/usage/recording"), { on: false });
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
