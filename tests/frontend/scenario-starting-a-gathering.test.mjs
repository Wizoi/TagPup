/**
 * Owner scenario (V55): the owner, in a folder, wants more of its photos from Google Photos, OneDrive and guests
 * (docs/plans/event-gathering.md, N1). The folder's Actions menu offers Gather photos for this folder (TagPup's page,
 * web/tagpup/gather-folder.js), which opens the workbench's Gather view for it: a folder with a gathering not finished
 * opens that one; otherwise the form, its dates from the folder's photos and the browser's zone, and one press of Create
 * (however many clicks) opens the new gathering with Add source showing (web/workbench/gather-new.js, gather-add.js,
 * gather-drop.js). Google: the days to search for, the picker in a tab of its own, the fetch started. OneDrive: the
 * gathering's dates first, or a folder browsed and used. The drop link with its passcode and QR code. Also: a refused
 * Create says the server's sentence; another gathering opened mid-browse draws nothing of the first's folder; an account
 * that needs signing in again offers no button, only the way to Settings; New gathering from an empty library.
 *
 * The server is a fake answering as the routes of docs/SPEC_TAGPUP_GUI.md do; G2's Google session and O1's OneDrive
 * folders, built beside this, are faked to the plan's contract. Fictional names.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { loadApp, FakeServer, flush, click, closeAllApps, answer, pageExports, testClock, advance } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

const GATHER = JSON.parse(fs.readFileSync(new URL("./fixtures/gather_replies.json", import.meta.url), "utf8"));

afterEach(() => closeAllApps());

const LIBRARY = "harbour";
const FOLDER = "D:\\Pictures\\2026\\Regatta";
/** The Source a session's reply carries, as the server's fixture shows it. */
const SESSION_SOURCE = { source: "google_picker", account_id: 3, state: "waiting", said: null, fetched: 0, seen: 0, failed: 0,
  folder: null, folder_name: null, updated_at: "2026-12-16T00:00:00Z" };
const at = (words) => `http://localhost:8090/${LIBRARY}/workbench/#gather${words}`;
const ACCOUNTS = [
  { id: 3, owner_person_id: 1, for_person_id: 1, for_name: "Wren Ashby", service: "google", service_account_id: "g3",
    account_name: "wren@example.com", status: "connected", last_used_at: null, created_at: "2026-12-01T00:00:00Z" },
  { id: 5, owner_person_id: 1, for_person_id: 2, for_name: "Ada Warden", service: "microsoft", service_account_id: "m5",
    account_name: "ada@example.com", status: "connected", last_used_at: null, created_at: "2026-12-01T00:00:00Z" },
];

function gatheringOf(id, own = {}) {
  return { id, folder: FOLDER, folder_name: "Regatta", window_start: "2026-07-11T23:00:00Z", window_end: "2026-07-14T22:59:59Z",
    zone: "Europe/London", sources: [], counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0 },
    created_at: "2026-12-16T00:00:00Z", finished_at: null, open: true, contributors: [], added: [], ...own };
}

/** The gather routes over `made` {id: gathering}; `instead(url, body)` a reply in place of the route's, or null. */
function server({ made = {}, accounts = ACCOUNTS, instead = () => null, more = false, taken = null } = {}) {
  let next = 7;
  const idOf = (url) => Number(new URL(url, "http://x").searchParams.get("id"));
  const or = (url, body, reply) => instead(url, body) || reply();
  return new FakeServer().on("/api/databases", { databases: [LIBRARY] })
    .on(/\/api\/gather\/create$/, (url, body) => or(url, body, () => {
      made[next] = gatheringOf(next, { folder: body.folder, window_start: body.window_start, window_end: body.window_end, zone: body.zone });
      return { success: true, gathering: made[next++] };
    }))
    .on(/\/api\/gather\/one\?/, (url) => or(url, null, () => ({ success: true, gathering: made[idOf(url)], fetching: false })))
    .on(/\/api\/gather\/candidates\?/, (url) => ({ success: true, candidates: [], total: 0, offset: 0 }))
    .on(/\/api\/gather\/suggestions\?/, (url) => ({ success: true, gathering: idOf(url), suggestions: [] }))
    .on(/\/api\/gather\/google\/session$/, (url, body) => or(url, body, () => ({ success: true, session: "s-1",
      picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5,
      source: { source: "google_picker", account_id: body.account, state: "waiting", said: null, fetched: 0, seen: 0, failed: 0,
        folder: null, folder_name: null, updated_at: "2026-12-16T00:00:00Z" } })))
    .on(/\/api\/gather\/fetch$/, (url, body) => or(url, body, () => GATHER.fetch.reply))
    .on(/\/api\/gather\/onedrive\/folders\?/, (url) => or(url, null, () => {
      const folder = new URL(url, "http://x").searchParams.get("folder");
      return folder ? { success: true, folder: { id: folder, name: "Shared regatta", path: "/Shared regatta" }, parent: "", folders: [], photos: 40, more: false }
        : more ? { success: true, folder: { id: "root", name: "OneDrive", path: "/" }, parent: null, photos: 0, more: true,
          folders: Array.from({ length: 1000 }, (_, n) => ({ id: `f-${n}`, name: `Folder ${n}`, child_count: 1 })) }
        : { success: true, folder: { id: "root", name: "OneDrive", path: "/" }, parent: null, photos: 0, more: false,
          folders: [{ id: "f-cam", name: "Camera Roll", child_count: 900 }, { id: "b!drive7:f-shared", name: "Shared regatta", child_count: 40 }] };
    }))
    .on(/\/api\/gather\/sources\/add$/, (url, body) => or(url, body, () => ({ success: true,
      source: { source: body.source, account_id: body.account, state: "waiting", said: null, fetched: 0, seen: 0, failed: 0, updated_at: "2026-12-16T00:00:00Z" } })))
    .on(/\/api\/gather(\?|$)/, (url) => {
      const folder = new URL(url, "http://x").searchParams.get("folder");
      return { success: true, gatherings: Object.values(made).filter((g) => !folder || g.folder === folder) };
    })
    .on(/\/api\/library\/selection\/tally$/, { total: 30, tags: [], more_tags: 0, people: [], more_people: 0, one_folder: null,
      taken: taken || { min: "2026:07:12 09:14:00", max: "2026:07:14 17:40:00", undated: 0 }, cameras: [] })
    .on(/\/api\/folder\/indexed$/, { folders: [{ path: FOLDER, photos: 30, own_photos: 30 }] })
    .on(/\/api\/connected$/, () => ({ success: true, accounts, said: null, can_return: true, no_address: "" }))
    .on(/\/api\/drop$/, (url, body) => or(url, body, () => ({ success: true, links: [] })))
    .on(/\/api\/drop\/make$/, (url, body) => ({ success: true, gathering: body.gathering, token: "t0k3n", path: "/s/t0k3n/drop", closes_at: body.closes_at,
      passcode: "K7mPq9RsTv2W", address: "https://pup.example.net/s/t0k3n/drop", note: null }));
}

/** The workbench at `words`, window.open recorded in `ctx.tabs`. */
async function page(t, fake, words) {
  const tabs = [];
  const ctx = await loadApp("workbench", { t, url: at(words), server: fake, before: (window) => {
    window.open = (url, target) => {
      const tab = { url, target, opener: {}, closed: false, location: { href: "" }, close() { this.closed = true; } };
      tabs.push(tab);
      return tab;
    };
  } });
  await flush(ctx.window, 12);
  ctx.tabs = tabs;
  ctx.button = (text) => [...ctx.document.querySelectorAll("#view button")].find((b) => b.textContent === text);
  ctx.press = async (text) => {
    const found = ctx.button(text);
    assert.ok(found, `no button ${text}`);
    click(ctx.window, found);
    await flush(ctx.window, 12);
  };
  ctx.field = (label) => ctx.document.querySelector(`#view [aria-label="${label}"]`);
  ctx.said = () => ctx.document.querySelector(".gather-add-said").textContent;
  ctx.sent = (tail) => fake.calls.filter((c) => c.url.split("?")[0].endsWith(tail));
  return ctx;
}

describe("starting a gathering", () => {
  test("a folder's Actions menu offers Gather photos for this folder, which opens the Gather view for it", async (t) => {
    testClock(t);
    const ctx = await loadViewPage(t, { search: `?view=folder&value=${encodeURIComponent(FOLDER)}&recursive=1` });
    await ctx.settle(100);
    const item = ctx.document.getElementById("btn-gather-folder");
    assert.ok(!item.classList.contains("hidden") && !item.disabled, "a folder's view does not offer it");
    const { gatherAddress } = pageExports(ctx.window, "web/tagpup/gather-folder.js");
    const library = ctx.window.location.pathname.split("/")[1];
    assert.equal(gatherAddress(FOLDER), `/${library}/workbench/#gather?folder=${encodeURIComponent(FOLDER)}`);
    item.click();
    assert.ok(pageErrors().some((e) => /navigation/i.test(e)), "the page did not go to the Gather view");
  });

  test("from the folder: the form's dates from its photos, one gathering however fast the clicks, Google picked, OneDrive both ways, a drop link", async (t) => {
    const fake = server();
    const ctx = await page(t, fake, `?folder=${encodeURIComponent(FOLDER)}`);
    assert.equal(ctx.field("Event folder").value, FOLDER);
    assert.equal(ctx.field("Start").value, "2026-07-12T00:00");
    assert.equal(ctx.field("End").value, "2026-07-14T23:59");
    assert.equal(ctx.field("Time zone").value, Intl.DateTimeFormat().resolvedOptions().timeZone, "the browser's zone");
    assert.deepEqual(ctx.sent("/api/library/selection/tally")[0].body.selection.source, { kind: "folder", value: FOLDER, recursive: false });
    ctx.field("Time zone").value = "Europe/London";
    const create = ctx.button("Create");
    for (let n = 0; n < 4; n++) click(ctx.window, create);
    await flush(ctx.window, 20);
    assert.equal(ctx.sent("/api/gather/create").length, 1, "rapid clicks on Create made more than one gathering");
    assert.deepEqual(ctx.sent("/api/gather/create")[0].body, { folder: FOLDER, window_start: "2026-07-11T23:00:00Z",
      window_end: "2026-07-14T22:59:59Z", zone: "Europe/London", sources: [] });
    assert.equal(ctx.window.location.hash, "#gather?id=7");
    assert.ok(ctx.document.querySelector(".gather-add"), "Add source is not showing");

    // Google: the days to search for, the picker in its own tab, the fetch started.
    assert.match(ctx.document.querySelector(".gather-add-body").textContent, /In Google's picker, search for: Jul 12 2026 to Jul 14 2026/);
    await ctx.press("Pick in Google Photos");
    assert.deepEqual(ctx.sent("/api/gather/google/session")[0].body, { gathering: 7, account: 3 });
    assert.equal(ctx.tabs.length, 1);
    assert.equal(ctx.tabs[0].location.href, "https://photos.google.com/picker/s-1/autoclose", "Google's tab does not close after the picks");
    assert.equal(ctx.tabs[0].opener, null, "the picker's tab can reach back into TagPup");
    assert.match(ctx.said(), /Pick your photos in Google.s tab and press Done\. They come in here by themselves/);
    assert.deepEqual(ctx.sent("/api/gather/fetch").map((c) => c.body), [{ id: 7, source: "google_picker", account: 3, folder: "" }]);

    // OneDrive: the gathering's dates first; then a folder browsed and used.
    await ctx.press("OneDrive");
    await ctx.press("Photos from these dates (Jul 12 2026 to Jul 14 2026)");
    assert.deepEqual(ctx.sent("/api/gather/sources/add")[0].body, { id: 7, source: "onedrive", account: 5, folder: "", folder_name: "" });
    assert.deepEqual(ctx.sent("/api/gather/fetch").at(-1).body, { id: 7, source: "onedrive", account: 5, folder: "" }, "the added source's own fetch pressed");
    await ctx.press("Choose a folder...");
    await ctx.press("Shared regatta (40)");
    assert.match(ctx.document.querySelector(".gather-browse").textContent, /Shared regatta holds 40 photos and videos; only the photos near Jul 12 2026 to Jul 14 2026 will come\./);
    await ctx.press("Use this folder");
    assert.deepEqual(ctx.sent("/api/gather/sources/add")[1].body, { id: 7, source: "onedrive", account: 5, folder: "b!drive7:f-shared", folder_name: "Shared regatta" });

    // The drop link: made for 7 days, its address with a QR code and its passcode shown once.
    await ctx.press("Guest drop link");
    assert.match(ctx.document.querySelector(".gather-drop").textContent, /no drop link yet/);
    const before = Date.now();
    await ctx.press("Make a drop link");
    const asked = ctx.sent("/api/drop/make")[0].body;
    assert.equal(asked.gathering, 7);
    const days = (Date.parse(asked.closes_at) - before) / 86400000;
    assert.ok(days > 6.9 && days <= 7, `closes in ${days} days`);
    const made = ctx.document.querySelector(".gather-drop-made");
    assert.equal(made.querySelector('[aria-label="The drop link"]').value, "https://pup.example.net/s/t0k3n/drop");
    assert.equal(made.querySelector('[aria-label="The passcode"]').value, "K7mPq9RsTv2W");
    assert.match(made.textContent, /Passcode, shown this once/);
    assert.ok(made.querySelector(".share-qr svg"), "no QR code");
    assert.equal(ctx.document.querySelector(".gather-span"), null, "the form is gone once the gathering opened");
  });

  test("a folder whose photos span more than 3 days says so under the dates, keeping them as its default", async (t) => {
    const fake = server({ taken: { min: "1987:06:01 10:00:00", max: "2026:07:14 17:40:00", undated: 0 } });
    const ctx = await page(t, fake, `?folder=${encodeURIComponent(FOLDER)}`);
    assert.equal(ctx.field("Start").value, "1987-06-01T00:00");
    assert.match(ctx.document.querySelector(".gather-span").textContent, /^This folder's photos span 14,289 days \(from .*1987 to .*2026\): check the dates\.$/);
  });

  test("three days or fewer: nothing said under the dates", async (t) => {
    const ctx = await page(t, server(), `?folder=${encodeURIComponent(FOLDER)}`);
    assert.equal(ctx.document.querySelector(".gather-span").textContent, "");
  });

  test("Google's picks made after the first fetch said not ready come in by themselves, then the asking stops", async (t) => {
    testClock(t);
    const notReady = "Google has not finished the picks yet: Fetch again in a moment.";
    const g = gatheringOf(4);
    let picked = false;
    const google = (own) => ({ source: "google_picker", account_id: 3, state: "waiting", said: null, fetched: 0, seen: 0, failed: 0,
      updated_at: "2026-12-16T00:00:00Z", ...own });
    const fake = server({ made: { 4: g }, instead: (url) => {
      if (url.endsWith("/api/gather/google/session")) {
        g.added = [google()];
        return { success: true, session: "s-1", picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5, source: SESSION_SOURCE };
      }
      if (url.endsWith("/api/gather/fetch")) {
        g.added = [picked ? google({ state: "done", fetched: 12 }) : google({ said: notReady })];
        return GATHER.fetch.reply;
      }
      return null;
    } });
    const ctx = await page(t, fake, "?id=4");
    await ctx.press("Pick in Google Photos");
    assert.equal(ctx.said(), "Pick your photos in Google's tab and press Done. They come in here by themselves.");
    assert.equal(ctx.sent("/api/gather/fetch").length, 1);
    await advance(ctx.window, 5000);
    await flush(ctx.window, 12);
    assert.equal(ctx.sent("/api/gather/fetch").length, 2, "not asked again while Google has not finished the picks");
    picked = true;
    await advance(ctx.window, 5000);
    await flush(ctx.window, 12);
    assert.equal(ctx.sent("/api/gather/fetch").length, 3);
    assert.match(ctx.document.querySelector(".gather-sources-part").textContent, /Done\. 12 taken in/);
    await advance(ctx.window, 60000);
    await flush(ctx.window, 12);
    assert.equal(ctx.sent("/api/gather/fetch").length, 3, "still asked once the picks came in");
  });

  test("a drop link past its date is said still open, its files marked late, never closed", async (t) => {
    const link = { gathering: 4, library: LIBRARY, folder: FOLDER, passcode: true, closes_at: "2026-12-10T09:00:00Z",
      opened_at: "2026-12-03T09:00:00Z", closed_at: null, live: true, late: true, guests: 2, files: 5, uploading: 0 };
    const fake = server({ made: { 4: gatheringOf(4) },
      instead: (url) => (/\/api\/drop$/.test(url) ? { success: true, links: [link] } : null) });
    const ctx = await page(t, fake, "?id=4");
    await ctx.press("Guest drop link");
    const said = ctx.document.querySelector(".gather-drop").textContent;
    assert.match(said, /^Its drop link is still open after its date, .+: files sent now are marked late\. 2 guests sent 5 files\./);
    assert.doesNotMatch(said, /closed/);
  });

  test("a backfill's chosen OneDrive folder is said to come whole, not near dates", async (t) => {
    testClock(t);
    const ctx = await page(t, server({ made: { 4: gatheringOf(4, { folder: null, folder_name: null }) } }), "?id=4");
    await ctx.press("OneDrive");
    await ctx.press("Choose a folder...");
    await ctx.press("Shared regatta (40)");
    assert.equal(ctx.document.querySelector(".gather-browse p").textContent, "/Shared regatta holds 40 photos and videos.");
    await ctx.press("Use this folder");
    assert.equal(ctx.said(), "Fetching the photos of Shared regatta from OneDrive (ada@example.com).");
  });

  test("a gathering named with a new folder says its chosen OneDrive folder comes near its dates, as an event's", async (t) => {
    testClock(t);
    const planned = gatheringOf(4, { folder: null, folder_name: "Regatta", planned: "D:\\Pictures\\Regatta" });
    const ctx = await page(t, server({ made: { 4: planned } }), "?id=4");
    await ctx.press("OneDrive");
    await ctx.press("Choose a folder...");
    await ctx.press("Shared regatta (40)");
    assert.match(ctx.document.querySelector(".gather-browse").textContent, /only the photos near Jul 12 2026 to Jul 14 2026 will come\./);
  });

  test("a OneDrive source's Fetching line goes once a read shows it done or stopped, not at a read of an earlier run", async (t) => {
    testClock(t);
    const g = gatheringOf(4);
    const onedrive = (folder, own) => ({ source: "onedrive", account_id: 5, folder, folder_name: folder ? "Shared regatta" : "",
      state: "waiting", said: null, fetched: 0, seen: 0, failed: 0, updated_at: "2026-12-16T10:00:00Z", ...own });
    const earlier = onedrive("", { state: "done", fetched: 3, updated_at: "2026-12-15T08:00:00Z" });
    g.added = [earlier];
    let reads = 0;
    // The reads answer what the test sets in g.added; the add's reply is the source as its start wrote it.
    const fake = server({ made: { 4: g }, instead: (url, body) => {
      if (url.endsWith("/api/gather/sources/add")) return { success: true, source: onedrive(body.folder) };
      if (url.includes("/api/gather/one?")) {
        reads += 1;
        return { success: true, gathering: g, fetching: true };   // the job runs: the view reads it every few seconds
      }
      return null;
    } });
    const ctx = await page(t, fake, "?id=4");
    await ctx.press("OneDrive");
    const before = reads;
    await ctx.press("Photos from these dates (Jul 12 2026 to Jul 14 2026)");
    assert.ok(reads > before, "the gathering was not read again after the source was added");
    assert.equal(ctx.said(), "Fetching the photos of Jul 12 2026 to Jul 14 2026 from OneDrive (ada@example.com).",
      "a read of the source's earlier run, done before this start, ended the line");
    g.added = [onedrive("", { state: "fetching", fetched: 8, updated_at: "2026-12-16T10:00:03Z" })];
    await advance(ctx.window, 5000);
    await flush(ctx.window, 12);
    assert.match(ctx.said(), /^Fetching the photos of/, "gone while the source was still fetching");
    g.added = [onedrive("", { state: "done", fetched: 20, updated_at: "2026-12-16T10:00:09Z" })];
    await advance(ctx.window, 5000);
    await flush(ctx.window, 12);
    assert.match(ctx.document.querySelector(".gather-sources-part").textContent, /Done\. 20 taken in/);
    assert.equal(ctx.said(), "", "the Add source panel still says it is fetching a source that is done");

    // A folder's source that stops ends its line too.
    await ctx.press("Choose a folder...");
    await ctx.press("Shared regatta (40)");
    await ctx.press("Use this folder");
    assert.equal(ctx.said(), "Fetching the photos of Shared regatta near Jul 12 2026 to Jul 14 2026 from OneDrive (ada@example.com).");
    g.added = [...g.added, onedrive("b!drive7:f-shared", { state: "stopped", said: "OneDrive did not answer.", updated_at: "2026-12-16T10:01:00Z" })];
    await advance(ctx.window, 5000);
    await flush(ctx.window, 12);
    assert.equal(ctx.said(), "", "a stopped source's Fetching line stayed");
  });

  test("a Google source done in an earlier run does not end the Pick line of a new session, whose reply carries the instant it started", async (t) => {
    testClock(t);
    const g = gatheringOf(4);
    const google = (own) => ({ source: "google_picker", account_id: 3, state: "waiting", said: null, fetched: 0, seen: 0, failed: 0,
      updated_at: "2026-12-16T10:00:00Z", ...own });
    g.added = [google({ state: "done", fetched: 5, updated_at: "2026-12-15T08:00:00Z" })];
    const fake = server({ made: { 4: g }, instead: (url) => (url.endsWith("/api/gather/google/session")
      ? { success: true, session: "s-2", picker_uri: "https://photos.google.com/picker/s-2", poll_after: 5, source: google() } : null) });
    const ctx = await page(t, fake, "?id=4");
    await ctx.press("Pick in Google Photos");
    await advance(ctx.window, 5000);
    await flush(ctx.window, 12);
    assert.match(ctx.said(), /^Pick your photos in Google's tab/, "a read of the earlier run, done before this start, ended the line");
  });

  test("the real job marks the source fetching before it puts it back to waiting: the asking goes on through it until the picks are done", async (t) => {
    testClock(t);
    const g = gatheringOf(4);
    const google = (own) => ({ source: "google_picker", account_id: 3, state: "waiting", said: null, fetched: 0, seen: 0, failed: 0,
      updated_at: "2026-12-16T00:00:00Z", ...own });
    let runs = 0;
    let ran = null;
    const fake = server({ made: { 4: g }, instead: (url) => {
      if (url.endsWith("/api/gather/google/session")) {
        g.added = [google()];
        return { success: true, session: "s-1", picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5, source: SESSION_SOURCE };
      }
      if (url.endsWith("/api/gather/fetch")) {
        // as the server answers: a press queued is held by the job, so the read right after it says fetching and the
        // run's end shows by the next press (waiting, Google's picks not finished, twice; then done); a press on a done
        // source gets the server's own reply to it (fetching false: not queued), the source read as it is
        if (ran) [g.added, ran] = [[ran], null];
        const done = g.added[0].state === "done";
        const reply = done ? GATHER.fetch_done.reply : GATHER.fetch.reply;
        if (reply.fetching) {
          ran = done ? g.added[0] : ++runs < 3 ? google() : google({ state: "done", fetched: 9 });
          g.added = [google({ state: "fetching" })];
        }
        return reply;
      }
      return null;
    } });
    const ctx = await page(t, fake, "?id=4");
    await ctx.press("Pick in Google Photos");
    for (let n = 0; n < 4; n++) {
      await advance(ctx.window, 5000);
      await flush(ctx.window, 12);
    }
    assert.equal(ctx.sent("/api/gather/fetch").length, 4, "the asking stopped at a source that was fetching");
    assert.match(ctx.document.querySelector(".gather-sources-part").textContent, /Done\. 9 taken in/);
    await advance(ctx.window, 60000);
    await flush(ctx.window, 12);
    assert.equal(ctx.sent("/api/gather/fetch").length, 4, "still asked once the picks came in");
  });

  test("two Google accounts picked one after the other: one poller for the gathering, one fetch each time, until both are done or 30 minutes after the last press", async (t) => {
    testClock(t);
    const accounts = [...ACCOUNTS, { ...ACCOUNTS[0], id: 9, service_account_id: "g9", account_name: "ada.g@example.com", for_name: "Ada Warden" }];
    const g = gatheringOf(4);
    const google = (id, own) => ({ source: "google_picker", account_id: id, state: "waiting", said: null, fetched: 0, seen: 0, failed: 0,
      updated_at: "2026-12-16T00:00:00Z", ...own });
    let open = [], asked = 0;
    const fake = server({ made: { 4: g }, accounts, instead: (url, body) => {
      if (url.endsWith("/api/gather/google/session")) {
        open = [...new Set([...open, body.account])];
        g.added = open.map((id) => google(id));
        return { success: true, session: `s-${body.account}`, picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5, source: SESSION_SOURCE };
      }
      if (url.endsWith("/api/gather/fetch")) {   // the second account's picks come in first; the first account's never do
        asked += 1;
        g.added = open.map((id) => (id === 9 && asked >= 4 ? google(9, { state: "done", fetched: 4 }) : google(id)));
        return GATHER.fetch.reply;
      }
      return null;
    } });
    const ctx = await page(t, fake, "?id=4");
    await ctx.press("Pick in Google Photos");
    await advance(ctx.window, 2000);
    await flush(ctx.window, 12);
    const select = ctx.field("Google account");
    select.value = "9";
    select.dispatchEvent(new ctx.window.Event("change"));
    await flush(ctx.window, 4);
    await ctx.press("Pick in Google Photos");
    assert.equal(ctx.tabs.length, 2);
    const before = ctx.sent("/api/gather/fetch").length;
    await advance(ctx.window, 10000);
    await flush(ctx.window, 20);
    assert.ok(ctx.sent("/api/gather/fetch").length - before <= 6, `${ctx.sent("/api/gather/fetch").length - before} fetches in 10 s: a poller for each press (one round each 5 s, a fetch for each account's source)`);
    // twenty minutes on, still asking: the first press's 30 minutes are over at minute 30, the second's at minute 30 and a bit
    await advance(ctx.window, 28 * 60 * 1000);
    await flush(ctx.window, 12);
    const late = ctx.sent("/api/gather/fetch").length;
    await advance(ctx.window, 20000);
    await flush(ctx.window, 12);
    assert.ok(ctx.sent("/api/gather/fetch").length > late, "the second press's own 30 minutes were cut short by the first's");
    await advance(ctx.window, 3 * 60 * 1000);
    await flush(ctx.window, 12);
    const over = ctx.sent("/api/gather/fetch").length;
    await advance(ctx.window, 60000);
    await flush(ctx.window, 12);
    assert.equal(ctx.sent("/api/gather/fetch").length, over, "still asked after the time ran out");
    assert.match(ctx.said(), /picking time ran out/);
  });

  test("Pick pressed while the last request is out opens no second tab", async (t) => {
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const fake = server({ made: { 4: gatheringOf(4) },
      instead: (url) => (url.endsWith("/api/gather/google/session")
        ? held.then(() => ({ success: true, session: "s-1", picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5, source: SESSION_SOURCE })) : null) });
    const ctx = await page(t, fake, "?id=4");
    click(ctx.window, ctx.button("Pick in Google Photos"));
    click(ctx.window, ctx.button("Pick in Google Photos"));
    await flush(ctx.window, 4);
    assert.equal(ctx.tabs.length, 1, "a press while a request is out left a blank tab");
    assert.equal(ctx.said(), "Wait for the last request to be answered.");
    release();
    await flush(ctx.window, 12);
  });

  test("a gathering left before Google's session is answered closes the tab and fetches nothing", async (t) => {
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const fake = server({ made: { 4: gatheringOf(4), 6: gatheringOf(6, { folder_name: "Lantern walk" }) },
      instead: (url) => (url.endsWith("/api/gather/google/session")
        ? held.then(() => ({ success: true, session: "s-1", picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5, source: SESSION_SOURCE })) : null) });
    const ctx = await page(t, fake, "?id=4");
    click(ctx.window, ctx.button("Pick in Google Photos"));
    await flush(ctx.window, 4);
    ctx.window.location.hash = "#gather?id=6";
    await flush(ctx.window, 12);
    release();
    await flush(ctx.window, 12);
    assert.ok(ctx.tabs[0].closed, "the tab opened for the first gathering's picker stays open");
    assert.equal(ctx.tabs[0].location.href, "", "the picker was opened for a gathering no longer shown");
    assert.equal(ctx.sent("/api/gather/fetch").length, 0);
  });

  test("each OneDrive source says whether it reads the gathering's dates or a folder", async (t) => {
    const onedrive = (own) => ({ source: "onedrive", account_id: 5, state: "done", said: null, fetched: 3, seen: 0, failed: 0,
      updated_at: "2026-12-16T00:00:00Z", ...own });
    const noRoll = "This OneDrive account has no Camera Roll: choose a folder instead.";   // gather_fetch.NO_CAMERA_ROLL
    const g = gatheringOf(4, { added: [onedrive({ folder: "", folder_name: "" }), onedrive({ folder: "b!drive7:f-shared", folder_name: "Shared regatta" }),
      onedrive({ account_id: 6, folder: "", folder_name: "", state: "stopped", said: noRoll, fetched: 0 })] });
    const ctx = await page(t, server({ made: { 4: g } }), "?id=4");
    const lines = [...ctx.document.querySelectorAll(".gather-source")].map((li) => li.textContent);
    assert.match(lines[0], /^OneDrive · photos from these dates/);
    assert.match(lines[1], /^OneDrive · folder Shared regatta/);
    assert.match(lines[2], /^OneDrive · photos from these dates: Stopped\. 0 taken in\. This OneDrive account has no Camera Roll: choose a folder instead\.Fetch again$/);
  });

  test("a folder with a gathering not finished opens it, and makes none", async (t) => {
    const fake = server({ made: { 4: gatheringOf(4), 2: gatheringOf(2, { finished_at: "2026-08-01T00:00:00Z", open: false }) } });
    const ctx = await page(t, fake, `?folder=${encodeURIComponent(FOLDER)}`);
    assert.equal(ctx.window.location.hash, "#gather?id=4");
    assert.equal(ctx.sent("/api/gather/create").length, 0);
  });

  test("a gathering made in another tab while the form stood open is opened at Create, not made again", async (t) => {
    const made = {};
    const fake = server({ made });
    const ctx = await page(t, fake, `?folder=${encodeURIComponent(FOLDER)}`);
    made[9] = gatheringOf(9);
    await ctx.press("Create");
    assert.equal(ctx.window.location.hash, "#gather?id=9");
    assert.equal(ctx.sent("/api/gather/create").length, 0);
  });

  test("a Create the server answers with the folder's gathering not finished (409) opens that one", async (t) => {
    // Another tab's Create landed between this page's look for the folder's gathering and its own Create.
    const made = {};
    const fake = server({ made, instead: (url) => {
      if (!url.endsWith("/api/gather/create")) return null;
      made[11] = gatheringOf(11);
      return answer(409, { success: false, error: "This folder already has a gathering not finished.", gathering: 11 });
    } });
    const ctx = await page(t, fake, `?folder=${encodeURIComponent(FOLDER)}`);
    await ctx.press("Create");
    assert.equal(ctx.window.location.hash, "#gather?id=11");
    assert.doesNotMatch(ctx.document.body.textContent, /already has a gathering not finished/);
  });

  test("a refused Create says the server's sentence and stays on the form", async (t) => {
    const refused = "The folder is not one of the library's: add it to the library first.";
    const fake = server({ instead: (url) => (url.endsWith("/api/gather/create") ? answer(400, { success: false, error: refused }) : null) });
    const ctx = await page(t, fake, `?folder=${encodeURIComponent(FOLDER)}`);
    await ctx.press("Create");
    assert.equal(ctx.document.querySelector(".gather-new .gather-status-line").textContent, refused);
    assert.ok(!ctx.button("Create").disabled, "Create stays held after a refusal");
    assert.match(ctx.window.location.hash, /folder=/);
  });

  test("New gathering from an empty library: a backfill, no folder", async (t) => {
    const fake = server();
    const ctx = await page(t, fake, "");
    assert.match(ctx.document.querySelector("#view").textContent, /No gathering in this library yet/);
    click(ctx.window, [...ctx.document.querySelectorAll("#view a")].find((a) => a.textContent === "New gathering"));
    await flush(ctx.window, 12);
    ctx.document.querySelector(".gather-check input").click();
    ctx.field("Start").value = "2019-01-01T00:00";
    ctx.field("End").value = "2019-12-31T23:59";
    ctx.field("Time zone").value = "UTC";
    await ctx.press("Create");
    assert.deepEqual(ctx.sent("/api/gather/create")[0].body, { folder: null, window_start: "2019-01-01T00:00:00Z",
      window_end: "2019-12-31T23:59:59Z", zone: "UTC", sources: [] });
    assert.equal(ctx.window.location.hash, "#gather?id=7");
  });

  test("another gathering opened mid-browse draws nothing of the first's folders", async (t) => {
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const fake = server({ made: { 4: gatheringOf(4), 6: gatheringOf(6, { folder_name: "Lantern walk" }) },
      instead: (url) => (url.includes("/onedrive/folders") ? held.then(() => ({ success: true, folder: { id: "root", name: "OneDrive", path: "/" },
        parent: null, photos: 0, folders: [{ id: "f-old", name: "Of the first", child_count: 1 }] })) : null) });
    const ctx = await page(t, fake, "?id=4");
    await ctx.press("OneDrive");
    await ctx.press("Choose a folder...");
    ctx.window.location.hash = "#gather?id=6";
    await flush(ctx.window, 12);
    release();
    await flush(ctx.window, 12);
    assert.equal(ctx.document.querySelector(".gather-page h2").textContent, "Lantern walk");
    assert.ok(!/Of the first/.test(ctx.document.querySelector("#view").textContent), "the first gathering's browse was drawn");
    assert.ok(!ctx.document.querySelector(".gather-browse"), "the second gathering shows a browse it did not ask for");
  });

  test("a OneDrive folder of more than 1000 folders says it shows the first 1000", async (t) => {
    const ctx = await page(t, server({ made: { 4: gatheringOf(4) }, more: true }), "?id=4");
    await ctx.press("OneDrive");
    await ctx.press("Choose a folder...");
    assert.match(ctx.document.querySelector(".gather-browse").textContent, /Showing the first 1,000 folders/);
  });

  test("an account that needs signing in again offers no button, only the way to Settings; no account says so", async (t) => {
    const fake = server({ made: { 4: gatheringOf(4) }, accounts: [{ ...ACCOUNTS[0], status: "needs_sign_in" }] });
    const ctx = await page(t, fake, "?id=4");
    const body = () => ctx.document.querySelector(".gather-add-body");
    assert.match(body().textContent, /needs signing in again/);
    assert.ok(!ctx.button("Pick in Google Photos"), "Pick is offered on an account that needs signing in");
    assert.equal(body().querySelector('a[href="#settings"]').textContent, "Settings, Connected accounts");
    await ctx.press("OneDrive");
    assert.match(body().textContent, /No Microsoft account is connected/);
    assert.ok(body().querySelector('a[href="#settings"]'));
  });

  test("a connection the service turned away since the list was read: the sentence, the way to Settings, the accounts read again", async (t) => {
    const why = "Google turned this connection away: sign it in again under Connected accounts.";
    let turnedAway = false;
    const fake = server({ made: { 4: gatheringOf(4) }, instead: (url) => {
      if (!url.endsWith("/api/gather/google/session")) return null;
      turnedAway = true;
      return answer(409, { success: false, error: why, sign_in_again: true });
    } });
    const ctx = await page(t, fake, "?id=4");
    const reads = ctx.sent("/api/connected").length;
    await ctx.press("Pick in Google Photos");
    assert.ok(turnedAway);
    assert.equal(ctx.said(), why);
    assert.ok(ctx.tabs[0].closed, "the blank tab opened for the picker stays open");
    assert.equal(ctx.document.querySelector('.gather-add a[href="#settings"]').textContent, "Settings, Connected accounts");
    assert.equal(ctx.sent("/api/gather/fetch").length, 0, "a fetch was started with nothing picked");
    assert.equal(ctx.sent("/api/connected").length, reads + 1, "the accounts were not read again");
  });
});
