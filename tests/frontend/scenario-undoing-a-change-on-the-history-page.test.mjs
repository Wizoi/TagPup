/**
 * Owner scenario (D12, I67): undoing a change (web/workbench/history.js; docs/findings.md, #266): the owner in Admin's
 * Changes, over every library (`#history` goes there; docs/plans/admin-redesign.md, AR11), a contributor in their own
 * History. The owner's line is undone in its own library, whichever the page is on, also when two libraries hold a change
 * of the same number; one library chosen is that library's own history, folder and dates with it.
 *
 * The page lists the last changes as the server answers them, twenty at a time with Show more, Undo beside
 * each that can be undone: the first press rehearses (apply false) and says what would be put back, the button becoming
 * Confirm undo; the second makes it and reads the list again. A refusal is said; the writes of one action are one line
 * whose Undo posts each newest first; stopped part-way, the page says what the server answered it put back, never what
 * was attempted; an undo the server began and stopped part-way is made in part, never "Cannot be undone" (#4217), the list
 * read again and the rest said to be put back by the library's next settle. Two presses at once ask one undo; leaving drops a rehearsal and waits for an undo being made. The owner
 * comes back to TagPup (Back, or its tab, on the other app's port too): the folder is read again only when an undo of
 * its library changed something since, once beside a tag edit made since too (web/common/changed-elsewhere.js). The rail's entry and
 * the batch strip's History go to the page. Each line says who made it: the name of the person signed in at the remote door, or "this
 * PC" (the plan's cut 4, "Who made a change"); one token from two people is two lines, each under its maker, each Undo
 * posting its own line's writes alone (D29: a line is known by the id the server gives it, never by its token). Fictional
 * names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { CookieJar } from "jsdom";
import { loadApp, FakeServer, flush, click, closeAllApps, fromThePill, pageExports } from "./harness.mjs";

afterEach(() => closeAllApps());

const LIBRARY = "hollow-farm";
const AT = `http://localhost:8090/${LIBRARY}/workbench/#history`;

function change(id, operation, extra = {}) {
  return { id, operation, status: "applied", created: "2026-12-08 10:00:00", applied: "2026-12-08 10:00:01",
           undone: null, summary: {}, rows: {}, files: {}, actor: null, why_not: null, library: LIBRARY, ...extra };
}

const REHEARSED = { success: true, dry_run: true, change: 12, attempted: 2, changed: 0, refused: null,
                    errors: [], differences: [], would_put_back: 2 };
const UNDONE = { success: true, dry_run: false, change: 12, attempted: 2, changed: 2, refused: null,
                 errors: [], differences: [] };

const CHANGES = [
  change(12, "add to all selected", { files: { done: 2 }, actor: "Tern Holloway" }),
  change(11, "change settings", { rows: { settings: { update: 1 } } }),
  change(10, "stamp settings with the defaults", { rows: { settings: { insert: 9 } },
                                                   why_not: "A library's first settings cannot be undone; change them instead." }),
];

/** A group's line, as /api/history sends one (tagpup.web.history_routes._listed). */
const group = (photos, members) => change(15, "add to all selected", { summary: { group: "drain-1", photos },
  files: { done: photos }, group: "drain-1", writes: members.length, members });

/**
 * The owner's Changes, opened on LIBRARY by the History address of before. `undo(id, apply, library)` answers each POST;
 * `listed(limit)` the list over every library (CHANGES by default). `cookieJar`: the browser's, shared with another page.
 */
async function historyPage(t, { undo = () => REHEARSED, listed = () => CHANGES, cookieJar, url = AT, server = new FakeServer() } = {}) {
  server
    .on("/api/databases", { databases: [LIBRARY, "cedar-yard"] })
    .on(/^\/[^/]+\/api\/history\/\d+\/undo/, (u, body) => undo(Number(u.match(/history\/(\d+)\/undo/)[1]), Boolean(body && body.apply), u.split("/")[1]))
    .on("/api/activity/changes", (u) => ({ changes: listed(Number(new URL(u, "http://x").searchParams.get("limit"))), kinds: [], people: [], unread: [] }));
  const ctx = await loadApp("workbench", { t, url, server, cookieJar });
  await flush(ctx.window, 6);
  const { document, window } = ctx;
  ctx.undoButton = (id) => document.querySelector(`.history-undo[data-change="${id}"]`);
  ctx.note = (id) => document.querySelector(`.history-change[data-change="${id}"] .history-note`);
  ctx.status = () => document.querySelector(".history-status-line").textContent;
  ctx.press = async (id, times = 6) => {
    click(window, ctx.undoButton(id));
    await flush(window, times);
  };
  ctx.posted = () => server.calls.filter((c) => /\/undo$/.test(c.url)).map((c) => [Number(c.url.match(/(\d+)\/undo/)[1]), c.body.apply]);
  ctx.navigations = () => ctx.consoleErrors.filter((e) => /navigation/i.test(String(e && (e.message || e)))).length;
  return ctx;
}

describe("the History page lists the library's changes", () => {
  test("newest first, with Undo beside each that can be undone and why not beside the others", async (t) => {
    const { document, undoButton } = await historyPage(t);
    assert.equal(document.title, "TagPup - Activity");
    assert.deepEqual([...document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["admin"]);
    const rows = [...document.querySelectorAll(".history-change")];
    assert.deepEqual(rows.map((r) => r.querySelector(".history-operation").textContent),
                     ["add to all selected", "change settings", "stamp settings with the defaults"]);
    assert.equal(rows[0].querySelector(".history-counts").textContent, "2 photo file(s)");
    assert.equal(rows[1].querySelector(".history-counts").textContent, "1 row(s)");
    assert.deepEqual(rows.map((r) => r.querySelector(".history-who").textContent), ["Tern Holloway", "this PC", "this PC"],
                     "who made each: a person by name, this PC for none");
    assert.ok(undoButton(12) && undoButton(11));
    assert.equal(undoButton(10), null, "the settings stamp is offered to be undone");
    assert.equal(rows[2].querySelector(".history-why").textContent, "A library's first settings cannot be undone; change them instead.");
  });

  test("a long journal: twenty at a time, Show more asks twenty more, until fewer come back than asked", async (t) => {
    const JOURNAL = Array.from({ length: 47 }, (_, at) => change(1000 - at, "save photo"));
    const ctx = await historyPage(t, { listed: (limit) => JOURNAL.slice(0, Math.min(limit, 100)) });
    const { document, window, server } = ctx;
    const more = () => document.querySelector(".history-foot button");
    const shown = () => document.querySelectorAll(".history-change").length;
    assert.equal(shown(), 20);
    click(window, more());
    await flush(window, 6);
    assert.equal(shown(), 40);
    click(window, more());
    await flush(window, 6);
    assert.equal(shown(), 47);
    assert.ok(more().classList.contains("hidden"), "Show more offered past the end");
    assert.match(document.querySelector(".history-end").textContent, /tagpup_cli\.py history --limit/);
    assert.deepEqual(server.urls().filter((u) => u.includes("/changes?")), [20, 40, 60].map((n) => `/api/activity/changes?limit=${n}`));
  });

  test("a read that fails says so with Try again; a reply to an earlier read is dropped", async (t) => {
    const held = [];
    let reads = 0;
    const server = new FakeServer().on("/api/databases", { databases: [LIBRARY] })
      .on("/api/activity/changes", () => (reads++ === 0 ? { error: "The library is busy." } : new Promise((resolve) => held.push(resolve))));
    const { document, window } = await loadApp("workbench", { t, url: AT, server });
    await flush(window, 6);
    assert.equal(document.querySelector(".history-body .validation-error").textContent, "The library is busy.");
    const again = () => [...document.querySelectorAll(".history-body button")].find((b) => b.textContent === "Try again");
    click(window, again());
    click(window, again());
    await flush(window, 4);
    held[1]({ changes: CHANGES });
    await flush(window, 4);
    held[0]({ changes: [] });
    await flush(window, 4);
    assert.equal(document.querySelectorAll(".history-change").length, 3, "the earlier read's late reply replaced the list");
  });
});

describe("undoing a change", () => {
  test("Undo rehearses first, then Confirm undo makes it and the list is read again", async (t) => {
    let listed = CHANGES;
    const ctx = await historyPage(t, { listed: () => listed, undo: (id, apply) => {
      if (apply) listed = listed.map((c) => (c.id === 12 ? { ...c, status: "undone", undone_by: "This PC", why_not: "change 12 is not applied" } : c));
      return apply ? UNDONE : REHEARSED;
    } });
    await ctx.press(12);
    assert.deepEqual(ctx.posted(), [[12, false]], "the first press did not only rehearse");
    assert.equal(ctx.undoButton(12).textContent, "Confirm undo");
    assert.match(ctx.note(12).textContent, /would put back 2/);
    await ctx.press(12, 8);
    assert.deepEqual(ctx.posted(), [[12, false], [12, true]]);
    assert.equal(ctx.document.querySelector('.history-change[data-change="12"] .history-status').textContent, "undone by This PC",
                 "who undid it is said");
    assert.equal(ctx.undoButton(12), null, "an undone change is offered to be undone again");
    assert.match(ctx.status(), /Undone: 2 put back/);
  });

  test("a refusal is said, and nothing is made", async (t) => {
    const refused = { success: false, dry_run: true, change: 12, attempted: 0, changed: 0,
                      refused: "change 13 (rename tag), applied after it, changed the same rows: undo it first",
                      errors: [], differences: [], error: "undo it first" };
    const ctx = await historyPage(t, { undo: () => refused });
    await ctx.press(12);
    assert.deepEqual(ctx.posted(), [[12, false]]);
    assert.equal(ctx.undoButton(12).textContent, "Undo");
    assert.match(ctx.note(12).textContent, /^Cannot be undone: change 13/);
  });

  test("two presses at once ask one undo; another change rehearsed drops the first's Confirm undo", async (t) => {
    const held = [];
    const ctx = await historyPage(t, { undo: () => new Promise((resolve) => held.push(resolve)) });
    click(ctx.window, ctx.undoButton(12));
    click(ctx.window, ctx.undoButton(12));
    click(ctx.window, ctx.undoButton(11));
    await flush(ctx.window, 4);
    assert.deepEqual(ctx.posted(), [[12, false]], "a second undo was asked while one was");
    assert.match(ctx.status(), /wait for its answer/);
    held[0](REHEARSED);
    await flush(ctx.window, 4);
    assert.equal(ctx.undoButton(12).textContent, "Confirm undo");
    await ctx.press(11, 2);
    held[1]({ ...REHEARSED, change: 11 });
    await flush(ctx.window, 4);
    assert.equal(ctx.undoButton(12).textContent, "Undo", "change 12's rehearsal still waits to be confirmed");
    assert.equal(ctx.undoButton(11).textContent, "Confirm undo");
    await ctx.press(12, 2);
    assert.deepEqual(ctx.posted().at(-1), [12, false], "change 12 was made on the strength of change 11's rehearsal");
  });

  test("the writes of one action are one line, and its Undo posts each, newest first, rehearsed then made", async (t) => {
    const line = group(50, [{ id: 15, why_not: null }, { id: 14, why_not: null },
                            { id: 13, why_not: "change 15 (add to all selected), applied after it, wrote the same photo files: undo it first" }]);
    const ctx = await historyPage(t, { listed: () => [line, ...CHANGES], undo: (id, apply) => (apply
      ? { ...UNDONE, change: id, changed: 20 } : { ...REHEARSED, change: id, would_put_back: 20 }) });
    const row = ctx.document.querySelector('.history-change[data-change="15"]');
    assert.equal(row.querySelector(".history-operation").textContent, "Tags on 50 photos (3 writes)");
    await ctx.press(15, 12);
    // The rehearsal asks of those the server offers now; one waiting on a newer write of the group is made after it.
    assert.deepEqual(ctx.posted(), [[15, false], [14, false]]);
    assert.match(ctx.note(15).textContent, /Undoing its 2 write\(s\) would put back 40 item\(s\)/);
    await ctx.press(15, 16);
    assert.deepEqual(ctx.posted().slice(2), [[15, true], [14, true], [13, true]], "not every write, or not newest first");
    assert.match(ctx.status(), /^Undone: 60 put back\.$/);
  });

  test("one token from two people is two lines, each under its maker, and each Undo posts its own line's writes alone", async (t) => {
    const theirs = { ...group(2, [{ id: 15, why_not: null }, { id: 13, why_not: null }]), actor: "Tern Holloway" };
    const admins = { ...group(2, [{ id: 14, why_not: null }, { id: 12, why_not: null }]), id: 14, actor: "Ada Warden" };
    const ctx = await historyPage(t, { listed: () => [theirs, admins], undo: (id, apply) => (apply
      ? { ...UNDONE, change: id, changed: 1 } : { ...REHEARSED, change: id, would_put_back: 1 }) });
    const rows = [...ctx.document.querySelectorAll(".history-change")];
    assert.deepEqual(rows.map((r) => [r.dataset.change, r.querySelector(".history-who").textContent]),
                     [["15", "Tern Holloway"], ["14", "Ada Warden"]]);
    await ctx.press(14, 12);
    await ctx.press(14, 16);
    assert.deepEqual(ctx.posted(), [[14, false], [12, false], [14, true], [12, true]], "the admin's line posts the admin's writes");
    assert.ok(ctx.undoButton(15), "the other maker's line is its own, with its own Undo");
  });

  const partWay = async (t, answerOf) => {
    const line = group(3, [{ id: 15, why_not: null }, { id: 14, why_not: null }, { id: 13, why_not: null }]);
    const ctx = await historyPage(t, { listed: () => [line], undo: answerOf });
    await ctx.press(15, 12);
    await ctx.press(15, 16);
    return ctx;
  };
  const made = (id, apply) => ({ ...(apply ? UNDONE : REHEARSED), change: id, changed: apply ? 20 : 0, would_put_back: 20 });

  test("a member refused: the others are made, and the page says what was put back and the refusal", async (t) => {
    const ctx = await partWay(t, (id, apply) => (id === 15
      ? { success: false, dry_run: !apply, change: 15, changed: 0, refused: "the share is away", errors: [], differences: [] }
      : made(id, apply)));
    assert.deepEqual(ctx.posted().slice(3), [[15, true], [14, true], [13, true]], "a refusal stopped the rest");
    assert.match(ctx.status(), /^Undone: 40 put back; not undone: #15: the share is away$/);
  });

  test("stopped part-way: what the server answered it put back is said, the list read again, and nothing more posted", async (t) => {
    const ctx = await partWay(t, (id, apply) => {
      if (apply && id === 14) throw new Error("connection lost");
      return made(id, apply);
    });
    assert.deepEqual(ctx.posted().filter(([, apply]) => apply).map(([id]) => id), [15, 14]);
    assert.match(ctx.status(), /^Could not undo all of it\. Undone: 20 put back\. The list shows what is left/);
    assert.equal(ctx.server.urls().filter((u) => u.includes("/changes?")).length, 2, "the list was not read again");
  });

  // The server's answer of an undo begun and stopped on an error (tagpup.services.file_changes._stopped's sentence).
  const STOPPED = (put) => ({ success: false, dry_run: false, change: 12, attempted: 2, changed: put, errors: [], differences: [],
    begun: true, error: "stopped", refused: `It stopped on an error: the share went away. Before it stopped at least ${put} file(s) `
      + "were put back; the others are put back the next time the library is settled (the next change of photo files, or the next start)." });

  test("an undo begun and stopped before its first file is made in part: said so, the list read again, no Undo offered", async (t) => {
    let listed = CHANGES;
    const ctx = await historyPage(t, { listed: () => listed, undo: (id, apply) => {
      if (!apply) return REHEARSED;
      listed = listed.map((c) => (c.id === 12 ? { ...c, status: "planned", why_not: "change 12 is not applied" } : c));
      return STOPPED(0);
    } });
    await ctx.press(12);
    await ctx.press(12, 8);
    assert.doesNotMatch(ctx.status(), /Cannot be undone/, "an undo the server began was read as refused");
    assert.match(ctx.status(), /^Undone: 0 put back; then it stopped: .*the others are put back the next time the library is settled/);
    assert.equal(ctx.server.urls().filter((u) => u.includes("/changes?")).length, 2, "the list was not read again");
    assert.equal(ctx.undoButton(12), null, "the change being undone is offered to be undone again");
    assert.match(ctx.document.cookie, /undone/, "the other pages are not told the library changed");
  });

  test("a group's write begun and stopped part-way is counted and its stop said, the others made", async (t) => {
    const ctx = await partWay(t, (id, apply) => (apply && id === 14 ? { ...STOPPED(5), change: 14 } : made(id, apply)));
    assert.deepEqual(ctx.posted().filter(([, apply]) => apply).map(([id]) => id), [15, 14, 13]);
    assert.match(ctx.status(), /^Undone: 45 put back; then it stopped: #14: It stopped on an error/);
    assert.doesNotMatch(ctx.status(), /not undone/);
  });
});

describe("a change of another library than the page's", () => {
  /** Change 12 of the page's library, and change 12 of cedar-yard, a wrong caption. */
  const BOTH = [change(12, "save photo", { library: "cedar-yard", actor: "Tern Holloway" }), change(12, "add to all selected")];
  const row = (ctx, library) => ctx.document.querySelector(`.history-change[data-library="${library}"]`);
  const press = async (ctx, library) => {
    click(ctx.window, row(ctx, library).querySelector(".history-undo"));
    await flush(ctx.window, 8);
  };
  const undos = (ctx) => ctx.server.calls.filter((c) => /\/undo$/.test(c.url)).map((c) => [c.url, c.body.apply]);

  test("two libraries hold a change 12: each is undone in its own library, and that library's pages are told", async (t) => {
    const ctx = await historyPage(t, { listed: () => BOTH, undo: (id, apply) => (apply ? UNDONE : REHEARSED) });
    assert.equal(row(ctx, "cedar-yard").querySelector(".history-library").textContent, "cedar-yard");
    await press(ctx, LIBRARY);
    await press(ctx, "cedar-yard");           // the same number: rehearsed for itself, the other's dropped
    assert.equal(row(ctx, LIBRARY).querySelector(".history-undo").textContent, "Undo");
    await press(ctx, "cedar-yard");
    assert.deepEqual(undos(ctx), [[`/${LIBRARY}/api/history/12/undo`, false], ["/cedar-yard/api/history/12/undo", false],
                                  ["/cedar-yard/api/history/12/undo", true]]);
    assert.match(ctx.document.cookie, /tagpup-changed-undone-cedar-yard=/);
    assert.doesNotMatch(ctx.document.cookie, new RegExp(`tagpup-changed-undone-${LIBRARY}=`), "the page's library was told");
  });

  test("an action sent in chunks is undone in its library, every write of it", async (t) => {
    const line = { ...group(3, [{ id: 15, why_not: null }, { id: 14, why_not: null }]), library: "cedar-yard" };
    const ctx = await historyPage(t, { listed: () => [line], undo: (id, apply) => (apply ? UNDONE : REHEARSED) });
    await press(ctx, "cedar-yard");
    await press(ctx, "cedar-yard");
    assert.deepEqual(undos(ctx).map(([url]) => url), [15, 14, 15, 14].map((id) => `/cedar-yard/api/history/${id}/undo`));
  });

  test("refused as it is made (changed since the rehearsal), it says why on its own line, and no page is told", async (t) => {
    const ctx = await historyPage(t, { listed: () => BOTH, undo: (id, apply) => (apply
      ? { ...UNDONE, success: false, changed: 0, refused: "change 13, applied after it, changed the same rows: undo it first" } : REHEARSED) });
    await press(ctx, "cedar-yard");
    await press(ctx, "cedar-yard");
    assert.match(row(ctx, "cedar-yard").querySelector(".history-note").textContent, /^Cannot be undone: change 13/);
    assert.equal(row(ctx, LIBRARY).querySelector(".history-note").textContent, "");
    assert.doesNotMatch(ctx.document.cookie, /tagpup-changed-undone/);
  });

  test("a library not read is named above the list; one chosen lists its own history, by folder too, and undoes there", async (t) => {
    const server = new FakeServer()
      .on("/cedar-yard/api/history?", { library: "cedar-yard", changes: [change(7, "rotate", { library: undefined })], kinds: [], people: [] })
      .on("/api/activity/changes", { changes: BOTH, kinds: [], people: [], unread: [{ name: "east-pier", error: "it is held by another process" }] });
    const ctx = await historyPage(t, { server });
    const { document, window } = ctx;
    assert.equal(document.querySelector(".history-body").firstChild.textContent, "east-pier could not be read: it is held by another process");
    assert.equal(document.querySelector(".activity-filter-folder"), null, "a folder is one library's");
    const pick = async (name, value) => {
      const field = document.querySelector(`.activity-filter-${name}`);
      field.value = value;
      field.dispatchEvent(new window.Event("change"));
      await new Promise((done) => setTimeout(done, 0));   // jsdom's own hashchange
      await flush(window, 8);
    };
    await pick("library", "cedar-yard");
    await pick("folder", "Coast");
    assert.equal(window.location.hash, "#admin/activity/changes?library=cedar-yard&folder=Coast");
    assert.equal(server.urls().at(-1), "/cedar-yard/api/history?limit=20&folder=Coast");
    await press(ctx, "cedar-yard");
    assert.deepEqual(undos(ctx), [["/cedar-yard/api/history/7/undo", false]]);
    await fromThePill(ctx, "cedar-yard");     // another library in the header: the address, its filters with it, goes along
    assert.equal(ctx.navigations(), 1);
    await pick("library", "");
    assert.equal(window.location.hash, "#admin/activity/changes", "every library has no folder");
  });

  test("a rehearsal still asked when the filter changes frees nothing asked since: a third press sends nothing", async (t) => {
    const held = [];
    const ctx = await historyPage(t, { listed: () => [...BOTH, change(11, "rotate")], undo: () => new Promise((resolve) => held.push(resolve)) });
    await press(ctx, LIBRARY);
    ctx.window.location.hash = "#admin/activity/changes?by=tern";
    await new Promise((done) => setTimeout(done, 0));
    await flush(ctx.window, 8);
    await press(ctx, "cedar-yard");
    held[0](REHEARSED);
    await flush(ctx.window, 6);
    click(ctx.window, ctx.undoButton(11));
    await flush(ctx.window, 6);
    assert.equal(undos(ctx).length, 2, "a third undo was asked while the second was");
  });

  test("a contributor's own History: their library's route alone, no other library offered or named, undone there", async (t) => {
    const server = new FakeServer()
      .on("/api/me", { success: true, this_pc: false, name: "Tern Holloway", role: "contributor", can: ["view", "contribute"] })
      .on("/api/history?", { library: LIBRARY, changes: [change(12, "save photo", { library: undefined })], kinds: [], people: [] });
    const ctx = await historyPage(t, { server, url: `${AT}?library=cedar-yard`, undo: (id, apply) => (apply ? UNDONE : REHEARSED) });
    assert.equal(ctx.document.querySelector(".history-page h2").textContent, "History");
    assert.equal(ctx.document.querySelector(".activity-filter-library"), null);
    await ctx.press(12);
    await ctx.press(12, 8);
    assert.deepEqual(undos(ctx), [false, true].map((apply) => [`/${LIBRARY}/api/history/12/undo`, apply]));
    assert.deepEqual(server.urls().filter((u) => /api\/(activity|history\?)/.test(u)), Array(2).fill(`/${LIBRARY}/api/history?limit=20`));
    assert.match(ctx.document.cookie, new RegExp(`tagpup-changed-undone-${LIBRARY}=`));
  });
});

describe("leaving the page", () => {
  test("a rehearsal waiting for Confirm undo is dropped by another library: it goes, and no undo is made", async (t) => {
    const ctx = await historyPage(t);
    await ctx.press(12);
    await fromThePill(ctx, "cedar-yard");
    assert.equal(ctx.navigations(), 1);
    assert.deepEqual(ctx.posted(), [[12, false]]);
  });

  test("an undo being made keeps the page, saying so, until it is answered", async (t) => {
    const held = [];
    const ctx = await historyPage(t, { undo: (id, apply) => (apply ? new Promise((resolve) => held.push(resolve)) : REHEARSED) });
    await ctx.press(12);
    await ctx.press(12, 2);
    await fromThePill(ctx, "cedar-yard");
    click(ctx.window, ctx.document.querySelector('.rail [data-rail="faces"]'));
    await flush(ctx.window, 4);
    assert.equal(ctx.navigations(), 0);
    assert.equal(ctx.window.location.hash, "#admin/activity/changes");
    assert.match(ctx.status(), /being made: wait for it/);
    held[0](UNDONE);
    await flush(ctx.window, 8);
    await fromThePill(ctx, "cedar-yard");
    assert.equal(ctx.navigations(), 1);
  });
});

describe("coming back to the page left", () => {
  /** TagPup on its port, on a folder, sharing `jar` with the History page. */
  async function tagpupOn(t, jar) {
    const server = new FakeServer()
      .on("/api/taxonomy/tree", []).on("/api/people", []).on("/api/tags", [])
      .on("/api/databases", { databases: [LIBRARY] }).on("/api/people-with-counts", []).on("/api/photos", [])
      .on("/api/folder/suggest-status", { status: "idle" })
      .on("/api/folder/scan", []);
    const ctx = await loadApp("tagpup", { t, url: `http://localhost:8090/${LIBRARY}/?path=C%3A%5CPhotos%5CHarbour`, server, cookieJar: jar });
    await flush(ctx.window, 8);
    ctx.scans = () => server.calls.filter((c) => c.url.includes("/api/folder/scan")).length;
    ctx.trees = () => server.calls.filter((c) => c.url.includes("/api/taxonomy/tree")).length;
    ctx.shown = async () => {
      ctx.window.document.dispatchEvent(new ctx.window.Event("visibilitychange"));
      await flush(ctx.window, 8);
    };
    return ctx;
  }

  test("an undo on the other app's port is read on return; a return with no undo since reads nothing", async (t) => {
    const jar = new CookieJar();
    const tagpup = await tagpupOn(t, jar);
    const scanned = tagpup.scans();
    assert.ok(scanned >= 1, "the folder was never opened; this checks nothing");
    await tagpup.shown();
    assert.equal(tagpup.scans(), scanned, "a return with no undo read the folder again");

    const history = await historyPage(t, { cookieJar: jar, undo: (id, apply) => (apply ? UNDONE : REHEARSED) });
    await history.press(12);
    await history.press(12, 8);
    await tagpup.shown();
    assert.equal(tagpup.scans(), scanned + 1, "the undo was not read on return");
    await tagpup.shown();
    assert.equal(tagpup.scans(), scanned + 1, "read again at a second return with no undo since");
  });

  test("Back to TagPup from the browser's cache of pages reads an undo made since; an undo of another library does not", async (t) => {
    const jar = new CookieJar();
    const tagpup = await tagpupOn(t, jar);
    const scanned = tagpup.scans();
    const back = async () => {
      tagpup.window.dispatchEvent(new tagpup.window.PageTransitionEvent("pageshow", { persisted: true }));
      await flush(tagpup.window, 8);
    };
    // On the folder's own library's page, of a line of another library.
    const elsewhere = await historyPage(t, { cookieJar: jar, listed: () => [change(12, "rotate", { library: "cedar-yard" })],
                                             undo: (id, apply) => (apply ? UNDONE : REHEARSED) });
    await elsewhere.press(12);
    await elsewhere.press(12, 8);
    await back();
    await tagpup.shown();
    assert.equal(tagpup.scans(), scanned, "an undo of another library was read");
    const history = await historyPage(t, { cookieJar: jar, undo: (id, apply) => (apply ? UNDONE : REHEARSED) });
    await history.press(12);
    await history.press(12, 8);
    await back();
    assert.equal(tagpup.scans(), scanned + 1, "Back to the page did not read the undo");
  });

  test("an undo and a tag edit both made since the last look: each is followed once", async (t) => {
    const jar = new CookieJar();
    const tagpup = await tagpupOn(t, jar);
    const scanned = tagpup.scans();
    const trees = tagpup.trees();
    const history = await historyPage(t, { cookieJar: jar, undo: (id, apply) => (apply ? UNDONE : REHEARSED) });
    await history.press(12);
    await history.press(12, 8);
    pageExports(history.window, "web/common/changed-elsewhere.js").stampChanged("tags");   // the Tags page's, same browser
    await tagpup.shown();
    assert.equal(tagpup.scans(), scanned + 1, "the undo was not followed once");
    // Each follow reads the tree once: the tag edit's, and the undo's (which may have put back tags).
    assert.equal(tagpup.trees(), trees + 2, "each follow did not read once");
    await tagpup.shown();
    assert.deepEqual([tagpup.scans(), tagpup.trees()], [scanned + 1, trees + 2], "followed again with nothing since");
  });

  test("an undo that changed nothing, or only rehearsed, is not read on return", async (t) => {
    const jar = new CookieJar();
    const tagpup = await tagpupOn(t, jar);
    const scanned = tagpup.scans();
    const history = await historyPage(t, { cookieJar: jar, undo: (id, apply) => (apply ? { ...UNDONE, changed: 0 } : REHEARSED) });
    await history.press(12);
    await tagpup.shown();
    await history.press(12, 8);
    await tagpup.shown();
    assert.equal(tagpup.scans(), scanned);
  });
});

describe("from the other pages", () => {
  for (const app of ["tagpup", "faces"]) {
    test(`${app}: the rail's History goes to this library's History page`, async (t) => {
      const server = new FakeServer()
        .on("/api/databases", { databases: [LIBRARY] }).on("/api/tags", []).on("/api/people", [])
        .on("/api/taxonomy/tree", []).on("/api/photos", []).on("/api/people-with-counts", []);
      const ctx = await loadApp(app, { t, url: `http://localhost:8090/${LIBRARY}/`, server });
      await flush(ctx.window, 6);
      assert.equal(ctx.document.querySelector('.rail [data-rail="history"]').getAttribute("href"), `/${LIBRARY}/workbench/#history`);
      click(ctx.window, ctx.document.querySelector('.rail [data-rail="history"]'));
      await flush(ctx.window, 4);
      assert.deepEqual([...ctx.document.querySelectorAll(".rail .going")].map((a) => a.dataset.rail), ["history"]);
      assert.equal(ctx.document.getElementById("history-modal"), null, "a dialog opened");
    });
  }

  test("Status with no library opened in this browser: History is the address naming none, the server's to send on", async (t) => {
    const none = await loadApp("activity", { t, url: "http://localhost:8090/activity/", server: new FakeServer() });
    await flush(none.window, 4);
    const entry = none.document.querySelector('.rail [data-rail="history"]');
    // The server sends it to the page that chooses a library (workbench_routes.py), as Settings' (#4028).
    assert.equal(entry.getAttribute("href"), "/workbench/#history");
    assert.equal(entry.getAttribute("aria-disabled"), null);
  });
});

describe("Show more while a rehearsal is being asked", () => {
  const JOURNAL = (newest) => [newest, ...Array.from({ length: 29 }, (_, at) => change(900 - at, "save photo"))];
  /** The newest's rehearsal waits on `release`; Show more is pressed; the reply comes; the new row's button is pressed once. */
  const rehearsalThenShowMore = async (t, newest) => {
    let released = false;
    const release = [];
    const ctx = await historyPage(t, {
      listed: (limit) => JOURNAL(newest).slice(0, limit),
      undo: (id, apply) => (apply || released ? (apply ? UNDONE : REHEARSED) : new Promise((resolve) => release.push(() => resolve(REHEARSED)))),
    });
    const { document, window } = ctx;
    click(window, ctx.undoButton(newest.id));
    await flush(window, 4);
    click(window, document.querySelector(".history-foot button"));
    await flush(window, 6);
    assert.equal(document.querySelectorAll(".history-change").length, 30);
    released = true;
    release.forEach((go) => go());
    await flush(window, 6);
    click(window, ctx.undoButton(newest.id));
    await flush(window, 12);
    return ctx;
  };

  test("the reply to a rehearsal asked before the list was read again is dropped: one press rehearses again, never undoes", async (t) => {
    const ctx = await rehearsalThenShowMore(t, change(12, "add to all selected", { files: { done: 2 } }));
    assert.ok(ctx.posted().every(([, apply]) => apply === false), `an undo was made unconfirmed: ${JSON.stringify(ctx.posted())}`);
    assert.equal(ctx.posted().length, 2, "the second press did not rehearse again");
    assert.equal(ctx.undoButton(12).textContent, "Confirm undo");
  });

  test("a group's line: the same", async (t) => {
    const line = group(2, [{ id: 15, why_not: null }, { id: 14, why_not: null }]);
    const ctx = await rehearsalThenShowMore(t, line);
    assert.ok(ctx.posted().every(([, apply]) => apply === false), `an undo was made unconfirmed: ${JSON.stringify(ctx.posted())}`);
    assert.equal(ctx.posted().length, 4, "the second press did not rehearse again");
  });
});
