/**
 * Owner scenario (D12): undoing a change on the library's History page (/<library>/workbench/#history;
 * web/workbench/history.js; docs/plans/workbench-cut-3-the-rail.md, cut 3d; docs/findings.md, #266). Lifted from
 * history-dialog.test.mjs, the dialog, deleted into the page.
 *
 * The page lists the library's last changes as /api/history answers them, twenty at a time with Show more, Undo beside
 * each that can be undone: the first press rehearses (apply false) and says what would be put back, the button becoming
 * Confirm undo; the second makes it and reads the list again. A refusal is said; the writes of one action are one line
 * whose Undo posts each newest first; stopped part-way, the page says what the server answered it put back, never what
 * was attempted; an undo the server began and stopped part-way is made in part, never "Cannot be undone" (#4217), the list
 * read again and the rest said to be put back by the library's next settle. Two presses at once ask one undo; leaving drops a rehearsal and waits for an undo being made. The owner
 * comes back to TagPup (Back, or its tab, on the other app's port too): the folder is read again only when an undo of
 * its library changed something since, once beside a tag edit made since too (web/common/changed-elsewhere.js). The rail's entry, Settings' Elsewhere row and the batch strip's
 * History all go to the page. Each line says who made it: the name of the person signed in at the remote door, or "this
 * PC" (the plan's cut 4, "Who made a change"). Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { CookieJar } from "jsdom";
import { loadApp, FakeServer, flush, click, closeAllApps, fromThePill, pageExports } from "./harness.mjs";

afterEach(() => closeAllApps());

const LIBRARY = "hollow-farm";
const AT = `http://localhost:8080/${LIBRARY}/workbench/#history`;

function change(id, operation, extra = {}) {
  return { id, operation, status: "applied", created: "2026-12-08 10:00:00", applied: "2026-12-08 10:00:01",
           undone: null, summary: {}, rows: {}, files: {}, actor: null, undoable: true, ...extra };
}

const REHEARSED = { success: true, dry_run: true, change: 12, attempted: 2, changed: 0, refused: null,
                    errors: [], differences: [], would_put_back: 2 };
const UNDONE = { success: true, dry_run: false, change: 12, attempted: 2, changed: 2, refused: null,
                 errors: [], differences: [] };

const CHANGES = [
  change(12, "add to all selected", { files: { done: 2 }, actor: "Tern Holloway" }),
  change(11, "change settings", { rows: { settings: { update: 1 } } }),
  change(10, "stamp settings with the defaults", { undoable: false, rows: { settings: { insert: 9 } },
                                                   why_not: "A library's first settings cannot be undone; change them instead." }),
];

/** A group's line, as /api/history sends one (tagpup.web.history_routes._listed). */
const group = (photos, members) => change(15, "add to all selected", { summary: { group: "drain-1", photos },
  files: { done: photos }, group: "drain-1", writes: members.length, members });

/**
 * The History page of LIBRARY. `undo(id, apply)` answers each POST; `listed(limit)` the list (CHANGES by default).
 * `cookieJar`: the browser's, shared with another page.
 */
async function historyPage(t, { undo = () => REHEARSED, listed = () => CHANGES, cookieJar, url = AT } = {}) {
  const server = new FakeServer()
    .on("/api/apps", { this: "tuner", apps: {} })
    .on("/api/databases", { databases: [LIBRARY, "cedar-yard"] })
    .on(/\/api\/history\/\d+\/undo/, (u, body) => undo(Number(u.match(/history\/(\d+)\/undo/)[1]), Boolean(body && body.apply)))
    .on("/api/history", (u) => ({ library: LIBRARY, changes: listed(Number(new URL(u, "http://x").searchParams.get("limit"))) }));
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
    assert.equal(document.title, "TagPup - History");
    assert.deepEqual([...document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["history"]);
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
    assert.deepEqual(server.urls().filter((u) => u.includes("/api/history")), [20, 40, 60].map((n) => `/${LIBRARY}/api/history?limit=${n}`));
  });

  test("a read that fails says so with Try again; a reply to an earlier read is dropped", async (t) => {
    const held = [];
    let reads = 0;
    const server = new FakeServer().on("/api/databases", { databases: [LIBRARY] })
      .on("/api/history", () => (reads++ === 0 ? { error: "The library is busy." } : new Promise((resolve) => held.push(resolve))));
    const { document, window } = await loadApp("workbench", { t, url: AT, server });
    await flush(window, 6);
    assert.equal(document.querySelector(".history-body .validation-error").textContent, "The library is busy.");
    const again = () => [...document.querySelectorAll(".history-body button")].find((b) => b.textContent === "Try again");
    click(window, again());
    click(window, again());
    await flush(window, 4);
    held[1]({ library: LIBRARY, changes: CHANGES });
    await flush(window, 4);
    held[0]({ library: LIBRARY, changes: [] });
    await flush(window, 4);
    assert.equal(document.querySelectorAll(".history-change").length, 3, "the earlier read's late reply replaced the list");
  });
});

describe("undoing a change", () => {
  test("Undo rehearses first, then Confirm undo makes it and the list is read again", async (t) => {
    let listed = CHANGES;
    const ctx = await historyPage(t, { listed: () => listed, undo: (id, apply) => {
      if (apply) listed = listed.map((c) => (c.id === 12 ? { ...c, status: "undone", undoable: false } : c));
      return apply ? UNDONE : REHEARSED;
    } });
    await ctx.press(12);
    assert.deepEqual(ctx.posted(), [[12, false]], "the first press did not only rehearse");
    assert.equal(ctx.undoButton(12).textContent, "Confirm undo");
    assert.match(ctx.note(12).textContent, /would put back 2/);
    await ctx.press(12, 8);
    assert.deepEqual(ctx.posted(), [[12, false], [12, true]]);
    assert.equal(ctx.document.querySelector('.history-change[data-change="12"] .history-status').textContent, "undone");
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
    assert.equal(ctx.server.urls().filter((u) => u.includes("/api/history?")).length, 2, "the list was not read again");
  });

  // The server's answer of an undo begun and stopped on an error (tagpup.services.file_changes._stopped's sentence).
  const STOPPED = (put) => ({ success: false, dry_run: false, change: 12, attempted: 2, changed: put, errors: [], differences: [],
    begun: true, error: "stopped", refused: `It stopped on an error: the share went away. Before it stopped at least ${put} file(s) `
      + "were put back; the others are put back the next time the library is settled (the next change of photo files, or the next start)." });

  test("an undo begun and stopped before its first file is made in part: said so, the list read again, no Undo offered", async (t) => {
    let listed = CHANGES;
    const ctx = await historyPage(t, { listed: () => listed, undo: (id, apply) => {
      if (!apply) return REHEARSED;
      listed = listed.map((c) => (c.id === 12 ? { ...c, status: "planned", undoable: false, why_not: "change 12 is not applied" } : c));
      return STOPPED(0);
    } });
    await ctx.press(12);
    await ctx.press(12, 8);
    assert.doesNotMatch(ctx.status(), /Cannot be undone/, "an undo the server began was read as refused");
    assert.match(ctx.status(), /^Undone: 0 put back; then it stopped: .*the others are put back the next time the library is settled/);
    assert.equal(ctx.server.urls().filter((u) => u.includes("/api/history?")).length, 2, "the list was not read again");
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
    click(ctx.window, ctx.document.querySelector('.rail [data-rail="settings"]'));
    await flush(ctx.window, 4);
    assert.equal(ctx.navigations(), 0);
    assert.equal(ctx.window.location.hash, "#history");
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
      .on("/api/apps", { this: "tagpup", apps: {} }).on("/api/taxonomy/tree", []).on("/api/people", []).on("/api/tags", [])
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
    const elsewhere = await historyPage(t, { cookieJar: jar, url: "http://localhost:8080/cedar-yard/workbench/#history",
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
  for (const app of ["tagpup", "tagtuner"]) {
    test(`${app}: the rail's History goes to this library's History page`, async (t) => {
      const server = new FakeServer().on("/api/apps", { this: "tagpup", apps: {} })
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

  test("Settings' Elsewhere row goes to History on the same page", async (t) => {
    const ctx = await historyPage(t, { url: `http://localhost:8080/${LIBRARY}/workbench/#settings` });
    const link = [...ctx.document.querySelectorAll(".settings-elsewhere a")].find((a) => a.textContent === "History");
    assert.equal(link.getAttribute("href"), "#history");
    ctx.window.location.hash = "#history";
    await flush(ctx.window, 6);
    assert.equal(ctx.document.querySelectorAll(".history-change").length, 3);
  });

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
