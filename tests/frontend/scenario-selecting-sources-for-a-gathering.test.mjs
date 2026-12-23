/**
 * Owner scenario V61: selecting a gathering's sources on its Select step on the TagPup page (docs/plans/gather-redesign.md,
 * V3; DECISIONS 2026-12-18). A gathering with no candidates opens on Select: the strip's Select current, the Google
 * Photos, OneDrive and guest drop link cards with the services' own logos, and the summary (the OneDrive cards themselves:
 * V68, scenario-a-onedrive-source-is-an-account-and-a-folder.test.mjs). Google's picker opens in its account's named window, and its
 * poller never sends `again`; a window closed with nothing picked stops it, said. The drop card shows a link made here with
 * Copy link and Show QR, and Close link asks, then closes it. A library switched mid-gathering on Select is another page:
 * nothing of library A's sources, presses or drop link reaches B; another gathering opened mid-press says nothing of the
 * first's.
 * While a source is fetched the gathering is read every 4 s, on after Google's poller stops, and the step stays where the
 * owner is when the first candidates land; step 2 shows done once a Google Photos or OneDrive source has brought photos
 * in, never for a drop link's uploads alone, and the step changes only at a press. A guest link is made for the days chosen; one with no public name says so; a
 * link made again on another page shows none of this page's earlier address; a read sent before a make never drops the make's address; the 30 days keep a minute's margin. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { click, closeAllApps, answer, testClock } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const gathering = (id, counts = {}, extra = {}) => ({
  id, folder: "D:\\Pictures\\2026-06-14 Harbour Day", folder_name: "2026-06-14 Harbour Day", planned: null,
  window_start: "2026-06-13T23:00:00Z", window_end: "2026-06-15T22:59:59Z", zone: "Europe/London", sources: [],
  counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0, ...counts }, created_at: "2026-06-16T09:00:00Z",
  finished_at: null, cancelled_at: null, open: true, contributors: [], added: [], ...extra,
});
const drive = (state, extra = {}) => ({ source: "onedrive", account_id: 7, connection: "yours", folder: "", folder_name: "", state, said: null, fetched: 0,
  seen: 0, failed: 0, updated_at: "2026-06-16T09:00:00Z", ...extra });
const picker = (state) => ({ source: "google_picker", account_id: 4, connection: "yours", folder: null, folder_name: null, state, said: null, fetched: 0,
  seen: 0, failed: 0, updated_at: "2026-06-16T09:00:00Z" });
const ACCOUNTS = [
  { id: 4, service: "google", account_name: "wren.ashby@example.net", for_name: null, status: "connected" },
  { id: 7, service: "microsoft", account_name: "wren.ashby@example.org", for_name: null, status: "connected", folder: "", folder_name: "" },
];
const link = (gathering, extra = {}) => ({ gathering, library: "photo_index", folder: "", passcode: true, closes_at: "2026-06-21T22:00:00Z",
  opened_at: "2026-06-14T09:00:00Z", closed_at: null, live: true, late: false, guests: 3, files: 28, uploading: 0, ...extra });

/** The TagPup page on gathering `id` of `library`, the gathering as `held` says; window.open recorded in `ctx.windows`. */
async function open(t, { library = "photo_index", id = 3, held, links = [] } = {}) {
  const windows = [];
  const ctx = await loadViewPage(t, {
    library, search: `?view=gathering&value=${id}`,
    before: (window) => {
      window.open = (url, name, features) => {
        const made = { url, name, features, opener: {}, closed: false, location: { href: "" }, close() { this.closed = true; } };
        windows.push(made);
        return made;
      };
    },
    onIds: () => ({ source: {}, total: 0, ids: [], videos: [], complete: true, of: 0, months: [], undated: 0 }),
    onCards: (asked) => ({ cards: asked.map((each) => cardOf(each)) }),
  });
  const g = { held };
  ctx.g = g;
  ctx.windows = windows;
  ctx.server.first("/api/gather/one", () => ({ success: true, gathering: g.held, fetching: false }))
    .first("/api/connected", { success: true, accounts: ACCOUNTS, said: null, can_return: true, no_address: "" })
    .first(/\/api\/drop$/, () => ({ success: true, links }))
    .first("/api/gather/fetch", () => ({ success: true, fetching: true }));
  ctx.posts = (route) => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes(route));
  ctx.asked = (route) => ctx.server.calls.filter((call) => call.url.includes(route));
  ctx.card = (kind) => ctx.document.querySelector(`.gather-card-${kind}`);
  ctx.button = (kind, words) => [...ctx.card(kind).querySelectorAll("button")].find((b) => b.textContent === words);
  ctx.said = () => ctx.document.getElementById("gather-select-said").textContent;
  ctx.selectShown = () => !ctx.document.getElementById("gather-select").classList.contains("hidden");
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(100);
  return ctx;
}

describe("selecting a gathering's sources", () => {
  test("a gathering with none opens on Select: the cards with their logos and the summary; Approve, and the strip's Select back", async (t) => {
    const ctx = await open(t, { held: gathering(3) });
    assert.ok(ctx.selectShown(), "Select first for a gathering with no candidates");
    assert.equal(ctx.document.getElementById("btn-gather-step-select").getAttribute("aria-current"), "true");
    assert.deepEqual([...ctx.document.querySelectorAll(".gather-card img.gather-card-logo")].map((img) => img.getAttribute("src")),
      ["common/icons/google-photos.svg", "common/icons/onedrive.svg", "common/icons/icloud.svg"]);
    assert.match(ctx.card("google").textContent, /search does not take a range of dates: browse to Jun 14 2026 to Jun 15 2026/, "#5062");
    assert.match(ctx.document.getElementById("gather-select-summary").textContent, /0 gathered0 new0 already in your library, set aside/);
    click(ctx.window, ctx.document.getElementById("btn-gather-step-approve"));
    assert.ok(!ctx.selectShown());
    assert.equal(ctx.document.getElementById("btn-gather-add"), null, "no + Add more: the strip is the one way in (#5310)");
    click(ctx.window, ctx.document.getElementById("btn-gather-step-select"));
    assert.ok(ctx.selectShown(), "the strip's Select shows Select");
    await ctx.settle(60);
    assert.equal(ctx.server.calls.filter((call) => /\/api\/drop$/.test(call.url)).length, 2, "the guest link read again on the strip's Select");
  });

  test("step 2 shows done once a Google Photos or OneDrive source has brought photos in, never for a drop link's uploads", async (t) => {
    const ctx = await open(t, { held: gathering(3, {}, { added: [drive("done", { fetched: 0 })] }), links: [link(3)] });
    const step2 = ctx.document.getElementById("btn-gather-step-select");
    const approve = ctx.document.getElementById("btn-gather-step-approve");
    const done = () => step2.classList.contains("gather-step-done");
    const read = async (held) => {   // the gathering read again, as a fetch's 4 s read does while the owner is on Select
      ctx.g.held = held;
      await ctx.module("gathering-head.js").readHead();
      await ctx.settle(20);
    };
    assert.ok(!done(), "a source with nothing brought in: step 2 not done");
    assert.equal(step2.firstElementChild.textContent, "2");
    assert.ok(!approve.disabled, "Approve as before");
    await read(gathering(3, { pending: 28 }, { added: [drive("done", { fetched: 0 })] }));
    assert.match(ctx.card("drop").textContent, /3 people sent 28/);
    assert.ok(!done(), "a drop link's uploads alone do not count");
    await read(gathering(3, { pending: 33 }, { added: [drive("done", { fetched: 5 })] }));
    assert.ok(done(), "a OneDrive source that brought photos in: step 2 done");
    assert.equal(step2.firstElementChild.textContent, "\u2713", "the green check, like step 1");
    assert.ok(!approve.disabled, "Approve pressable");
    assert.ok(ctx.selectShown() && step2.getAttribute("aria-current") === "true", "no jump: the owner is still on Select");
    click(ctx.window, approve);
    assert.ok(!ctx.selectShown(), "Approve pressed: the grid");
    assert.ok(done() && !step2.disabled, "step 2 still done, and pressable to go back");
    click(ctx.window, step2);
    assert.ok(ctx.selectShown(), "back on Select");
    await read(gathering(3, { pending: 33 }, { added: [] }));
    assert.ok(!done(), "the source removed: the reply says nothing brought in");
    await read(gathering(3, { pending: 36 }, { added: [{ ...picker("done"), fetched: 3 }] }));
    assert.ok(done(), "a Google Photos source that brought photos in: step 2 done");
    await ctx.popTo("?view=gathering&value=8");   // another gathering opened: the green state is the one shown's
    ctx.g.held = gathering(8, {}, { id: 8 });
    await ctx.module("gathering-head.js").readHead();
    await ctx.settle(20);
    assert.ok(!done(), "gathering 8 has brought nothing in");
    assert.equal(step2.firstElementChild.textContent, "2");
  });

  test("Google: one named window, its poller never sends again, a window closed with nothing picked stops it", async (t) => {
    const ctx = await open(t, { held: gathering(3) });
    ctx.server.first("/api/gather/google/session", () => {
      ctx.g.held = gathering(3, {}, { added: [picker("waiting")] });
      return { success: true, session: "s-1", picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5, source: picker("waiting") };
    });
    click(ctx.window, ctx.button("google", "Look in Google Photos"));
    click(ctx.window, ctx.button("google", "Look in Google Photos"));
    await ctx.settle(100);
    assert.equal(ctx.windows.length, 1, "a press while the session is asked opens no second window");
    assert.equal(ctx.windows[0].name, "tagpup-google-picker-4");
    assert.equal(ctx.windows[0].location.href, "https://photos.google.com/picker/s-1/autoclose");
    assert.equal(ctx.posts("/api/gather/session").length + ctx.posts("/api/gather/google/session").length, 1);
    await ctx.settle(5100);
    ctx.windows[0].closed = true;   // the owner closes Google's window without picking
    for (let n = 0; n < 4; n++) await ctx.settle(5100);
    const fetches = ctx.posts("/api/gather/fetch");
    assert.ok(fetches.length >= 3);
    assert.ok(fetches.every((call) => !("again" in call.body)), "the poller never sends again");
    assert.match(ctx.said(), /Google's window was closed with nothing picked/);
    const stopped = fetches.length;
    await ctx.settle(20000);
    assert.equal(ctx.posts("/api/gather/fetch").length, stopped, "nothing asked once stopped");
  });

  test("the drop link: one made here shows its address and passcode; Close link asks, then closes it", async (t) => {
    const links = [link(9), link(3, { late: true })];
    const ctx = await open(t, { held: gathering(3), links });
    assert.match(ctx.card("drop").textContent, /Past its date, .*: files sent now come in marked late · 3 people sent 28/, "gathering 3's link, not 9's");
    assert.ok(ctx.button("drop", "Make a new link") && !ctx.button("drop", "Copy link"), "its address was given once, when it was made");
    ctx.server.first("/api/drop/make", (url, body) => {
      links[1] = link(3, { closes_at: body.closes_at });
      return { success: true, gathering: body.gathering, token: "t0k3n", path: "/s/t0k3n/drop",
        closes_at: body.closes_at, passcode: "K7mPq9RsTv2W", address: "https://pup.example.net/s/t0k3n/drop", note: null };
    });
    ctx.dialogs.answer = () => true;
    click(ctx.window, ctx.button("drop", "Make a new link"));
    await ctx.settle(100);
    assert.match(ctx.card("drop").textContent, /https:\/\/pup\.example\.net\/s\/t0k3n\/drop · passcode K7mPq9RsTv2W/);
    assert.ok(ctx.button("drop", "Copy link") && ctx.button("drop", "Show QR"));
    const asked = [];
    ctx.dialogs.answer = (question) => { asked.push(question.title); return false; };
    click(ctx.window, ctx.button("drop", "Close link"));
    await ctx.settle(60);
    assert.equal(ctx.posts("/api/drop/close").length, 0, "Close asks first; No sends nothing");
    ctx.server.first("/api/drop/close", () => {
      links[1] = link(3, { live: false, closed_at: "2026-06-16T10:00:00Z" });
      return { success: true, changed: 1, removed: 1 };
    });
    ctx.dialogs.answer = () => true;
    click(ctx.window, ctx.button("drop", "Close link"));
    await ctx.settle(100);
    assert.deepEqual(asked, ["Close the guest link"]);
    assert.deepEqual(ctx.posts("/api/drop/close").map((call) => call.body), [{ gathering: 3 }]);
    assert.equal(ctx.said(), "The guest link is closed. 1 unfinished uploads removed.");
    assert.match(ctx.card("drop").textContent, /Closed · 3 people sent 28/);
  });

  test("a OneDrive source fetched while Google's picks come in: read every 4 s, on after Google's poller stops", async (t) => {
    const ctx = await open(t, { held: gathering(3, {}, { added: [drive("fetching", { fetched: 12 })] }) });
    assert.match(ctx.card("onedrive").textContent, /Bringing in: 12 so far/);
    ctx.server.first("/api/gather/google/session", () => {
      ctx.g.held = gathering(3, {}, { added: [drive("fetching", { fetched: 12 }), picker("waiting")] });
      return { success: true, session: "s-1", picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5, source: picker("waiting") };
    });
    click(ctx.window, ctx.button("google", "Look in Google Photos"));
    await ctx.settle(100);
    ctx.g.held = gathering(3, {}, { added: [drive("fetching", { fetched: 20 }), picker("done")] });   // Done pressed in Google's window
    await ctx.settle(5100);   // the poller's round sees Google done and stops
    ctx.g.held = gathering(3, {}, { added: [drive("fetching", { fetched: 30 }), picker("done")] });
    const reads = ctx.asked("/api/gather/one").length;
    await ctx.settle(4100);
    assert.ok(ctx.asked("/api/gather/one").length > reads, "the gathering read again 4 s after Google's poller stopped");
    assert.match(ctx.card("onedrive").textContent, /Bringing in: 30 so far/);
    ctx.g.held = gathering(3, {}, { added: [drive("done", { fetched: 46 }), picker("done")] });
    await ctx.settle(4100);
    assert.match(ctx.card("onedrive").textContent, /Brought in 46\./);
    const done = ctx.asked("/api/gather/one").length;
    await ctx.settle(20000);
    assert.equal(ctx.asked("/api/gather/one").length, done, "no read once nothing is fetched");
    assert.ok(ctx.posts("/api/gather/fetch").every((call) => !("again" in call.body)), "no read nor round sends again");
  });

  test("a read of the gathering that fails while a source is fetched: its cards stay and the head says why", async (t) => {
    const ctx = await open(t, { held: gathering(3, {}, { added: [drive("fetching", { fetched: 12 })] }) });
    const cards = ctx.document.querySelectorAll("#thumbnails-grid .thumbnail").length;
    ctx.server.first("/api/gather/one", () => answer(500, { success: false, error: "The gather file could not be read: it is locked by another program." }));
    await ctx.settle(4100);
    assert.match(ctx.document.getElementById("gather-head-counts").textContent, /The gather file could not be read: it is locked by another program\./);
    assert.equal(ctx.document.querySelectorAll("#thumbnails-grid .thumbnail").length, cards, "the grid's cards stay");
  });

  test("a gathering left before Google's session is answered: its window closed, nothing fetched", async (t) => {
    const ctx = await open(t, { held: gathering(3) });
    let answerSession;
    ctx.server.first("/api/gather/google/session", () => new Promise((resolve) => { answerSession = () => resolve(
      { success: true, session: "s-1", picker_uri: "https://photos.google.com/picker/s-1", poll_after: 5, source: picker("waiting") }); }));
    click(ctx.window, ctx.button("google", "Look in Google Photos"));
    await ctx.settle(20);
    assert.equal(ctx.windows.length, 1, "opened at the press");
    await ctx.popTo("?view=all");   // Back to the library before Google's session is made
    await ctx.settle(60);
    answerSession();
    await ctx.settle(100);
    assert.ok(ctx.windows[0].closed, "Google's window closed again");
    assert.equal(ctx.windows[0].location.href, "", "never pointed at the picker");
    await ctx.settle(11000);
    assert.equal(ctx.posts("/api/gather/fetch").length, 0, "nothing fetched for the gathering left");
  });

  test("a connection to sign in again is said and the accounts read once again; a failed read is asked again on Select", async (t) => {
    let refused = 0;
    const ctx = await open(t, { held: gathering(3, {}, { added: [drive("waiting")] }) });
    ctx.server.first("/api/connected", () => (refused++ === 0 ? answer(503, { success: false, error: "The accounts are not readable now." })
      : { success: true, accounts: ACCOUNTS, said: null, can_return: true, no_address: "" }));
    const refusal = "Google refused this account's sign-in: sign it in again in Your accounts, the gear on a gathering's "
      + "Select step, then try again.";
    ctx.server.first("/api/gather/google/session", () => answer(409, { success: false, error: refusal, sign_in_again: true }));
    const connected = ctx.asked("/api/connected").length;
    click(ctx.window, ctx.button("google", "Look in Google Photos"));
    await ctx.settle(100);
    assert.equal(ctx.said(), refusal, "the server's sentence names Your accounts; the page adds no second place");
    assert.ok(ctx.windows[0].closed, "the window opened for the press closed again");
    assert.equal(ctx.asked("/api/connected").length, connected + 1, "the accounts read once again, not once a draw");
    assert.match(ctx.card("onedrive").textContent, /The accounts are not readable now\./);
    click(ctx.window, ctx.document.getElementById("btn-gather-step-select"));
    await ctx.settle(100);
    assert.equal(ctx.asked("/api/connected").length, connected + 2, "Select asks a failed read again");
    assert.ok(ctx.button("onedrive", "Bring in new photos"), "the accounts read: the card usable again");
  });

  test("the first candidates landing under the owner on Select leave the step on Select until Next", async (t) => {
    const ctx = await open(t, { held: gathering(3, {}, { added: [drive("waiting")] }) });
    assert.ok(ctx.selectShown());
    ctx.server.first("/api/gather/fetch", () => {
      ctx.g.held = gathering(3, { pending: 12 }, { added: [drive("fetching", { fetched: 12 })] });
      return { success: true, fetching: true };
    });
    click(ctx.window, ctx.button("onedrive", "Bring in new photos"));
    await ctx.settle(100);
    assert.ok(ctx.selectShown(), "Select stays while its sources bring the first candidates in");
    assert.match(ctx.card("onedrive").textContent, /Bringing in: 12 so far/);
    assert.match(ctx.document.getElementById("gather-select-summary").textContent, /12 gathered12 new/);
    click(ctx.window, ctx.document.getElementById("btn-gather-next"));
    assert.ok(!ctx.selectShown(), "Next: approve goes to the grid");
  });

  test("a guest link: open the days chosen; no public name said; one made again elsewhere hides this page's address", async (t) => {
    const links = [];
    const ctx = await open(t, { held: gathering(3), links });
    const days = ctx.card("drop").querySelector("select");
    assert.deepEqual([...days.options].map((option) => option.value), ["1", "3", "7", "14", "30"]);
    assert.equal(days.value, "7");
    days.value = "14";
    days.dispatchEvent(new ctx.window.Event("change"));
    ctx.server.first("/api/drop/make", (url, body) => {
      links[0] = link(3, { closes_at: body.closes_at });
      return { success: true, gathering: body.gathering, token: "t0k3n", path: "/s/t0k3n/drop", closes_at: body.closes_at,
        passcode: "K7mPq9RsTv2W", address: null, note: "No public address is set: put the public door's address before it." };
    });
    click(ctx.window, ctx.button("drop", "Make a guest link"));
    await ctx.settle(100);
    const asked = ctx.posts("/api/drop/make")[0].body;
    const open14 = Date.parse(asked.closes_at) - ctx.window.Date.now();
    assert.ok(Math.abs(open14 - (14 * 24 * 3600 * 1000 - 60000)) < 5000, "open the 14 days chosen, a minute inside");
    assert.match(ctx.card("drop").textContent, /\/s\/t0k3n\/drop · passcode K7mPq9RsTv2W/);
    assert.match(ctx.card("drop").textContent, /No public address is set: put the public door's address before it\./);
    assert.ok(!ctx.button("drop", "Show QR"), "no QR of a bare path");
    links[0] = link(3, { closes_at: "2026-06-30T10:00:00Z" });   // made again on the workbench's Gather view
    click(ctx.window, ctx.document.getElementById("btn-gather-step-approve"));
    click(ctx.window, ctx.document.getElementById("btn-gather-step-select"));
    await ctx.settle(100);
    assert.doesNotMatch(ctx.card("drop").textContent, /t0k3n/, "the earlier make's address is not the live link's");
    assert.ok(ctx.button("drop", "Make a new link") && !ctx.button("drop", "Copy link"));
  });

  test("a guest link read out when the link is made: the make's address and passcode are still shown when the read lands", async (t) => {
    const links = [link(3)];
    const ctx = await open(t, { held: gathering(3), links });
    ctx.dialogs.answer = () => true;
    let release = null;
    let holding = true;
    ctx.server.first((url) => url.endsWith("/api/drop"), () => {
      const snapshot = JSON.parse(JSON.stringify(links));
      if (!holding) return { success: true, links: snapshot };
      holding = false;
      return new Promise((resolve) => { release = () => resolve({ success: true, links: snapshot }); });
    });
    ctx.server.first("/api/drop/make", (url, body) => {
      links[0] = link(3, { closes_at: body.closes_at });
      return { success: true, gathering: body.gathering, token: "t0k3n", path: "/s/t0k3n/drop", closes_at: body.closes_at,
        passcode: "K7mPq9RsTv2W", address: "https://pup.example.net/s/t0k3n/drop", note: null };
    });
    click(ctx.window, ctx.document.getElementById("btn-gather-step-select"));   // the guest link read again: held
    await ctx.settle(20);
    click(ctx.window, ctx.button("drop", "Make a new link"));
    await ctx.settle(100);
    release();   // the read sent before the make answers after it
    await ctx.settle(100);
    assert.match(ctx.card("drop").textContent, /K7mPq9RsTv2W/, "the make's passcode, given once, is not thrown away");
    assert.ok(ctx.button("drop", "Copy link"));
  });

  test("a guest link open 30 days is made with the margin the server needs when this clock is ahead", async (t) => {
    const links = [];
    const ctx = await open(t, { held: gathering(3), links });
    const days = ctx.card("drop").querySelector("select");
    days.value = "30";
    days.dispatchEvent(new ctx.window.Event("change"));
    ctx.server.first("/api/drop/make", (url, body) => ({ success: true, gathering: body.gathering, token: "t0k3n", path: "/s/t0k3n/drop",
      closes_at: body.closes_at, passcode: "K7mPq9RsTv2W", address: null, note: null }));
    click(ctx.window, ctx.button("drop", "Make a guest link"));
    await ctx.settle(100);
    const open30 = Date.parse(ctx.posts("/api/drop/make")[0].body.closes_at) - ctx.window.Date.now();
    assert.ok(open30 <= 30 * 24 * 3600 * 1000 - 59000, "a minute inside the server's 30 days");
  });

  test("switching library mid-gathering on Select: nothing of A's sources, presses or drop link reaches B", async (t) => {
    let release;
    const a = await open(t, { held: gathering(3, {}, { added: [drive("waiting")] }), links: [link(3)] });
    a.server.first("/api/gather/fetch", () => new Promise((resolve) => { release = () => resolve({ success: true, fetching: true }); }));
    click(a.window, a.button("onedrive", "Bring in new photos"));
    await a.settle(20);
    assert.ok(a.button("onedrive", "Bring in new photos").disabled, "one press out at a time");
    await a.popTo("?view=gathering&value=8");   // another gathering of A opened while gathering 3's press is out
    a.g.held = gathering(8, {}, { id: 8 });
    await a.module("gathering-head.js").readHead();
    await a.settle(20);
    assert.ok(!a.button("onedrive", "Bring in new photos").disabled, "gathering 8's card is its own to press");
    release();
    await a.settle(100);
    assert.doesNotMatch(a.said(), /Bringing in/, "gathering 3's answer says nothing on gathering 8");

    const b = await open(t, { library: "other", id: 5, held: gathering(5, {}, { added: [drive("done", { fetched: 12 })] }),
      links: [link(3), link(5, { guests: 1, files: 4 })] });
    assert.ok(b.server.calls.filter((call) => /\/api\/(gather|drop|connected)/.test(call.url)).every((call) => call.url.startsWith("/other/")));
    assert.match(b.card("drop").textContent, /1 people sent 4/, "B's own link, not A's");
    assert.ok(!b.button("drop", "Copy link"), "no address of A's link shown on B");
    click(b.window, b.button("onedrive", "Bring in new photos"));
    await b.settle(100);
    assert.deepEqual(b.posts("/api/gather/fetch").map((call) => call.body), [{ id: 5, source: "onedrive", account: 7, again: true }]);
  });
});
