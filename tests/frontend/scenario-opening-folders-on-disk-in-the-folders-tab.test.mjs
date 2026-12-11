/**
 * V41: somebody opens the Folders tab of a library with roots and goes down it (docs/plans/workbench-cut-1-tree-lists-the-disk.md,
 * cut 1-3). The tab starts from the roots; a branch opens from the disk (GET /api/library/folder-children), each folder with its
 * mark and count, the library's own tree merged under the same rows by the key of their paths (a spelling that differs only by
 * case is one row); a year folder that is not the library's but holds folders that are shows their count; a folder the
 * library holds outside the roots is still a top. Around it: a library with no roots keeps its tree; a branch opened, closed
 * and opened while it is read is one read; a share that does not answer keeps what was drawn and says so, and opening the
 * branch again asks again; the roots refused at page open (a share waking) are asked again when the tab is shown again or a
 * branch is opened; the queue moving reads again only the listing naming the folder it moved (not the roots, not another
 * open branch, not one in flight), while Refresh reads the roots and every open branch again; a folder the library holds
 * that its parent's listing no longer names (renamed on the share), and a root the server says is gone, say "not on disk"
 * with the folders the library holds under them; a folder of 2,000
 * folders is drawn through the 1,500-row cap; a click on a folder on disk only opens it from the disk, a click on the year
 * its view; a page opened on another library asks that library's roots alone. Above the tree, All photos opens the whole
 * library (docs/plans/workbench-cut-3-the-rail.md, 3f: the gear's Browse the whole library), highlighted while it is open,
 * and Back returns to the view before it. The disk is a contributor's (docs/plans/logins-roles-and-public-access.md): a
 * viewer at the remote door is shown the library's tree and asked no listing; a contributor whose role is heard after the
 * tree lands is asked the roots then. The replies have the route's shape
 * (tests/test_the_folders_tab_lists_the_disk.py holds the route to it); every name is fictional.
 */
import { readFileSync } from "node:fs";
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { answer, click, closeAllApps, pageExports, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

const PICTURES = "D:\\Pictures";
const SEASON = `${PICTURES}\\Season`;
const YEAR = `${SEASON}\\2019`;
const AWAY_SENTENCE = `The network share ${SEASON}\\Archive is not answering just now. Try again when it is back.`;

/** The library's tree (GET /api/library/navigator?section=folders): Pictures above the root, a folder outside it. */
const TREE = {
  folders: [
    { path: PICTURES, name: "Pictures", parent: null, direct: 0, recursive: 6, queue: null },
    { path: SEASON, name: "Season", parent: PICTURES, direct: 0, recursive: 5, queue: null },
    { path: YEAR, name: "2019", parent: SEASON, direct: 0, recursive: 3, queue: null },
    { path: `${YEAR}\\Meet 1`, name: "Meet 1", parent: YEAR, direct: 3, recursive: 3, queue: null },
    { path: `${SEASON}\\Meet 2`, name: "Meet 2", parent: SEASON, direct: 2, recursive: 2, queue: null },
    { path: `${PICTURES}\\Elsewhere`, name: "Elsewhere", parent: PICTURES, direct: 1, recursive: 1, queue: null },
  ],
};

const row = (path, name, mark, own, held, folders) => ({ path, name, own, held, folders, mark });
/** What the disk holds, folder by folder, as the route answers it (no path: the roots). */
const DISK = {
  "": [row(SEASON, "Season", "held", 0, 0, true)],
  [SEASON]: [
    row(YEAR, "2019", "disk_only", 0, 0, true),
    row(`${SEASON}\\Archive`, "Archive", "disk_only", 0, 0, true),
    row(`${SEASON}\\MEET 2`, "MEET 2", "new_files", 4, 2, false),
    row(`${SEASON}\\Relay Day`, "Relay Day", "disk_only", 2, 0, false),
  ],
  [YEAR]: [row(`${YEAR}\\Meet 1`, "Meet 1", "held", 3, 3, false)],
  [`${SEASON}\\Archive`]: [],
};

/** The library's tree with Relay Day, which it holds no photo of, as the queue holds it (`queue`: null, "queued", "indexing"). */
const treeQueueing = (queue) => ({
  folders: [...TREE.folders, ...(queue ? [{ path: `${SEASON}\\Relay Day`, name: "Relay Day", parent: SEASON, direct: 0, recursive: 0, queue }] : [])],
});

const asked = (url) => new URL(url, "http://localhost").searchParams.get("path") || "";

/** The page on a view of the library, its Folders tab shown; `disk(path)` answers a listing (DISK's by default), `navigator`
 * the library's tree (TREE, or a function of the URL). */
async function openTab(t, { disk = (path) => ({ parent: path || null, own: path ? 0 : null, folders: DISK[path] || [] }), search = "?view=all", library,
  navigator = TREE, me } = {}) {
  const ctx = await loadViewPage(t, { search, library, me, navigator: { folders: navigator }, children: (url) => disk(asked(url)) });
  ctx.listings = () => ctx.server.urls().filter((url) => url.includes("/api/library/folder-children")).map(asked);
  ctx.labels = () => ctx.rows("folders").map((each) => each.querySelector(".nav-label").textContent);
  ctx.said = (label) => {
    const found = ctx.rowByLabel("folders", label);
    return found ? [found.querySelector(".nav-hint").textContent, found.querySelector(".nav-count").textContent] : null;
  };
  ctx.twisty = async (label) => {
    click(ctx.window, ctx.rowByLabel("folders", label).querySelector(".nav-twisty"));
    await ctx.settle(20);
  };
  return ctx;
}

describe("the Folders tab of a library with roots", () => {
  test("starts from the roots; a branch opens from the disk with each folder's mark, the library's counts on the same rows", async (t) => {
    const ctx = await openTab(t);
    assert.deepEqual(ctx.labels(), ["Season", "Elsewhere"], "the root is the top, the folder held outside it a top of its own");
    assert.deepEqual(ctx.said("Season"), ["", "5"]);
    assert.deepEqual(ctx.said("Elsewhere"), ["", "1"]);
    await ctx.twisty("Season");
    assert.deepEqual(ctx.labels(), ["Season", "2019", "Archive", "Meet 2", "Relay Day", "Elsewhere"],
      "the disk's folders under the root, Meet 2 one row by the library's name whatever the disk's spelling");
    assert.deepEqual(ctx.said("2019"), ["", "3"], "a year that is not the library's, holding folders that are: their count");
    assert.deepEqual(ctx.said("Meet 2"), ["new files", "2"]);
    assert.deepEqual(ctx.said("Relay Day"), ["on disk only", "2"], "on disk only: its own photos on disk");
    assert.deepEqual(ctx.said("Archive"), ["on disk only", ""], "no photo of its own: no count");
    assert.ok(ctx.rowByLabel("folders", "Archive").classList.contains("dim"));
    assert.ok(!ctx.rowByLabel("folders", "Relay Day").classList.contains("dim"));
    await ctx.twisty("2019");
    assert.deepEqual(ctx.said("Meet 1"), ["", "3"]);
    assert.deepEqual(ctx.listings(), ["", SEASON, YEAR], "one read a branch");
  });

  test("a library with no roots keeps the library's tree, and asks the disk for no branch", async (t) => {
    const ctx = await openTab(t, { disk: () => ({ parent: null, own: null, folders: [] }) });
    assert.deepEqual(ctx.labels(), ["Pictures"]);
    await ctx.twisty("Pictures");
    assert.deepEqual(ctx.labels(), ["Pictures", "Season", "Elsewhere"]);
    assert.deepEqual(ctx.listings(), [""], "only the roots were asked");
  });

  test("a viewer at the remote door is shown the library's tree and asked no listing the role refuses", async (t) => {
    const ctx = await openTab(t, { me: { success: true, this_pc: false, role: "viewer", can: ["view"] } });
    assert.deepEqual(ctx.labels(), ["Pictures"], "the library's tree, not the roots");
    await ctx.twisty("Pictures");
    await ctx.twisty("Season");
    assert.deepEqual(ctx.labels(), ["Pictures", "Season", "2019", "Meet 2", "Elsewhere"]);
    assert.deepEqual(ctx.said("Meet 2"), ["", "2"]);
    click(ctx.window, ctx.window.document.getElementById("nav-tab-keywords"));
    await ctx.settle(20);
    click(ctx.window, ctx.window.document.getElementById("nav-tab-folders"));
    await ctx.settle(20);
    assert.deepEqual(ctx.listings(), [], "no folder on disk asked, the tab shown again or a branch opened");
    assert.ok(!ctx.window.document.body.textContent.includes("does not allow"), "no refusal said");
  });

  test("a contributor whose role is heard after the tree lands is asked the roots then, once", async (t) => {
    let release;
    const heard = new Promise((resolve) => { release = resolve; });
    const contributor = { success: true, this_pc: false, role: "contributor", can: ["view", "contribute"] };
    const ctx = await openTab(t, { me: () => heard.then(() => contributor) });
    assert.deepEqual(ctx.labels(), ["Pictures"], "the tree, while who is asking is not answered");
    assert.deepEqual(ctx.listings(), []);
    release();
    await ctx.settle(20);
    assert.deepEqual(ctx.labels(), ["Season", "Elsewhere"], "the roots, merged once they came");
    assert.deepEqual(ctx.listings(), [""]);
  });

  test("a branch opened, closed and opened while it is read is one read, drawn when it comes", async (t) => {
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const ctx = await openTab(t, { disk: (path) => (path === SEASON ? held.then(() => ({ parent: path, own: 0, folders: DISK[SEASON] }))
      : { parent: null, own: null, folders: DISK[path] || [] }) });
    await ctx.twisty("Season");
    await ctx.twisty("Season");
    await ctx.twisty("Season");
    assert.deepEqual(ctx.listings().filter((path) => path === SEASON).length, 1, "asked more than once");
    release();
    await ctx.settle(20);
    assert.ok(ctx.rowByLabel("folders", "Relay Day"), "the answer was not drawn");
  });

  test("a share that does not answer keeps what was drawn and says so; the branch opened again asks again", async (t) => {
    let away = true;
    const ctx = await openTab(t, { disk: (path) => (path.endsWith("Archive") && away ? answer(503, { success: false, error: AWAY_SENTENCE })
      : { parent: path || null, own: 0, folders: DISK[path] || [] }) });
    await ctx.twisty("Season");
    await ctx.twisty("Archive");
    assert.equal(ctx.status("folders"), AWAY_SENTENCE);
    assert.deepEqual(ctx.said("Archive")[0], "not read");
    assert.deepEqual(ctx.labels(), ["Season", "2019", "Archive", "Meet 2", "Relay Day", "Elsewhere"], "what was drawn went");
    const before = ctx.listings().length;
    await ctx.settle(2000);
    assert.equal(ctx.listings().length, before, "a refused branch is asked again by itself");
    away = false;
    await ctx.twisty("Archive");
    await ctx.twisty("Archive");
    assert.equal(ctx.listings().length, before + 1);
    assert.equal(ctx.status("folders"), "", "the sentence stayed after the share answered");
    assert.deepEqual(ctx.said("Archive"), ["on disk only", ""]);
  });

  test("the roots refused at page open are asked again when the tab is shown again, and when a branch is opened", async (t) => {
    let away = true;
    const ctx = await openTab(t, { disk: (path) => (path === "" && away ? answer(503, { success: false, error: AWAY_SENTENCE })
      : { parent: path || null, own: path ? 0 : null, folders: DISK[path] || [] }) });
    assert.deepEqual(ctx.labels(), ["Pictures"], "the library's tree while the roots are not read");
    assert.equal(ctx.status("folders"), AWAY_SENTENCE);
    await ctx.settle(2000);
    assert.deepEqual(ctx.listings(), [""], "refused roots are asked again by themselves");
    await ctx.twisty("Pictures");
    assert.deepEqual(ctx.listings(), ["", ""], "a branch opened did not ask the refused roots again");
    away = false;
    click(ctx.window, ctx.window.document.getElementById("nav-tab-keywords"));
    await ctx.settle(20);
    click(ctx.window, ctx.window.document.getElementById("nav-tab-folders"));
    await ctx.settle(20);
    assert.deepEqual(ctx.listings(), ["", "", ""], "the tab shown again did not ask the refused roots again");
    assert.deepEqual(ctx.labels(), ["Season", "Elsewhere"], "the roots answered are not the tab's tops");
    assert.equal(ctx.status("folders"), "", "the sentence stayed after the share answered");
    click(ctx.window, ctx.window.document.getElementById("nav-tab-keywords"));
    await ctx.settle(20);
    click(ctx.window, ctx.window.document.getElementById("nav-tab-folders"));
    await ctx.settle(20);
    assert.deepEqual(ctx.listings(), ["", "", ""], "roots that answered are asked again as the tab is shown");
  });

  test("the queue moving reads again the listing naming the folder it moved, no other open branch, and its mark follows", async (t) => {
    let relay = null;
    const ctx = await openTab(t, { navigator: () => treeQueueing(relay), disk: (path) => ({ parent: path || null, own: 0,
      folders: (DISK[path] || []).map((each) => (each.name === "Relay Day" ? { ...each, mark: relay || "disk_only" } : each)) }) });
    await ctx.twisty("Season");
    await ctx.twisty("2019");
    const tick = async () => {
      ctx.module("navigator.js").navigatorCountsChanged({ section: "folders", now: true });
      await ctx.settle(60);
    };
    let before = ctx.listings().length;
    relay = "queued";
    await tick();
    assert.deepEqual(ctx.listings().slice(before), [SEASON], "only the listing naming the folder queued");
    assert.deepEqual(ctx.said("Relay Day")[0], "queued");
    before = ctx.listings().length;
    await tick();
    assert.deepEqual(ctx.listings().slice(before), [], "the queue holding the same folders read the disk again");
    relay = "indexing";
    await tick();
    assert.deepEqual(ctx.listings().slice(before), [SEASON], "the folder started: only the listing naming it");
    assert.deepEqual(ctx.said("Relay Day")[0], "indexing");
    before = ctx.listings().length;
    ctx.module("navigator.js").navigatorCountsChanged({ now: true });
    await ctx.settle(60);
    assert.deepEqual(ctx.listings().slice(before).sort(), ["", SEASON, YEAR], "Refresh reads the roots and every open branch again");
  });

  test("a listing in flight as the queue moves is not read again as it lands unless it names the folder moved", async (t) => {
    let relay = null;
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const ctx = await openTab(t, { navigator: () => treeQueueing(relay), disk: (path) => {
      const reply = { parent: path || null, own: 0, folders: (DISK[path] || []).map((each) => (each.name === "Relay Day" ? { ...each, mark: relay || "disk_only" } : each)) };
      return path === YEAR ? held.then(() => reply) : reply;
    } });
    await ctx.twisty("Season");
    await ctx.twisty("2019");
    relay = "queued";
    ctx.module("navigator.js").navigatorCountsChanged({ section: "folders", now: true });
    await ctx.settle(60);
    release();
    await ctx.settle(60);
    assert.deepEqual(ctx.listings().filter((path) => path === YEAR).length, 1, "the branch in flight was read again as it landed");
    assert.deepEqual(ctx.said("Meet 1"), ["", "3"]);
  });

  test("a folder the library holds that its parent's listing no longer names says it is not on disk, and so do those under it", async (t) => {
    const renamed = { folders: [...TREE.folders,
      { path: `${SEASON}\\Meet 3`, name: "Meet 3", parent: SEASON, direct: 1, recursive: 4, queue: null },
      { path: `${SEASON}\\Meet 3\\Heat A`, name: "Heat A", parent: `${SEASON}\\Meet 3`, direct: 3, recursive: 3, queue: null }] };
    const ctx = await openTab(t, { navigator: renamed });
    await ctx.twisty("Season");
    assert.deepEqual(ctx.said("Meet 3"), ["not on disk", "4"], "a folder renamed on the share is shown with no word");
    assert.deepEqual(ctx.said("Relay Day"), ["on disk only", "2"]);
    await ctx.twisty("Meet 3");
    assert.deepEqual(ctx.said("Heat A"), ["not on disk", "3"]);
    assert.ok(!ctx.listings().includes(`${SEASON}\\Meet 3`), "a folder not on disk was asked of the disk");
  });

  test("a folder another process indexed, read with the queue's move, is the disk's once its listing is read again, never not on disk", async (t) => {
    let made = false;
    const finals = { path: `${SEASON}\\Finals`, name: "Finals", parent: SEASON, direct: 2, recursive: 2, queue: null };
    const ctx = await openTab(t, { navigator: () => ({ folders: [...TREE.folders, ...(made ? [finals] : [])] }),
      disk: (path) => ({ parent: path || null, own: 0,
        folders: [...(DISK[path] || []), ...(made && path === SEASON ? [row(finals.path, "Finals", "held", 2, 2, false)] : [])] }) });
    await ctx.twisty("Season");
    made = true;   // made on the share and indexed by the CLI: the library's tree names it at the next read
    ctx.module("navigator.js").navigatorCountsChanged({ section: "folders", now: true });
    await ctx.settle(60);
    assert.deepEqual(ctx.said("Finals"), ["", "2"], "a folder new to the library's tree was said not to be on disk");
  });

  test("a root the server says is gone says it is not on disk, with the library's folders under it, and is not listed", async (t) => {
    const ctx = await openTab(t, { disk: (path) => ({ parent: path || null, own: path ? 0 : null,
      folders: path ? DISK[path] || [] : [row(SEASON, "Season", "gone", null, 0, false)] }) });
    assert.deepEqual(ctx.said("Season"), ["not on disk", "5"]);
    await ctx.twisty("Season");
    assert.deepEqual(ctx.labels(), ["Season", "2019", "Meet 2", "Elsewhere"], "the library's folders under the root went");
    assert.deepEqual(ctx.said("Meet 2"), ["not on disk", "2"]);
    assert.deepEqual(ctx.listings(), [""], "a root not on disk was asked of the disk");
  });

  test("a folder of 2,000 folders is drawn through the 1,500-row cap and says how many are left out", async (t) => {
    const many = Array.from({ length: 2000 }, (_, i) => row(`${SEASON}\\Heat ${String(i).padStart(4, "0")}`, `Heat ${String(i).padStart(4, "0")}`,
      "disk_only", 1, 0, false));
    const ctx = await openTab(t, { disk: (path) => ({ parent: path || null, own: 0, folders: path === SEASON ? many : DISK[path] || [] }) });
    await ctx.twisty("Season");
    assert.equal(ctx.rows("folders").length, 1500);
    // Season, its 2,000 and the library's two it holds there that the listing does not name (2019, Meet 2), Elsewhere.
    assert.match(ctx.note("folders"), /^504 more are not shown\. Type in the filter/);
  });

  test("a click on a folder on disk only opens it from the disk; a click on the year opens its view", async (t) => {
    const ctx = await openTab(t);
    await ctx.twisty("Season");
    const views = ctx.idsAsked.length;
    click(ctx.window, ctx.rowByLabel("folders", "Relay Day"));
    await ctx.settle();
    assert.equal(ctx.idsAsked.length, views, "an empty library view was opened");
    assert.ok(ctx.server.urls().some((url) => url.includes("/api/folder/scan") && url.includes(encodeURIComponent(`${SEASON}\\Relay Day`))),
      "the folder was not read from the disk");
  });

  test("the year opens its view of the library", async (t) => {
    const ctx = await openTab(t);
    await ctx.twisty("Season");
    click(ctx.window, ctx.rowByLabel("folders", "2019"));
    await ctx.settle();
    assert.match(ctx.idsAsked.at(-1), /kind=folder&folder=D%3A%5CPictures%5CSeason%5C2019&recursive=1$/);
  });

  test("a year with one new photo of its own and held folders below opens the year's view, its new photo told by its mark", async (t) => {
    const ctx = await openTab(t, { disk: (path) => ({ parent: path || null, own: 0, folders: (DISK[path] || []).map((each) => (each.name === "2019"
      ? { ...each, mark: "new_files", own: 1 } : each)) }) });
    await ctx.twisty("Season");
    assert.deepEqual(ctx.said("2019"), ["new files", "3"]);
    click(ctx.window, ctx.rowByLabel("folders", "2019"));
    await ctx.settle();
    assert.match(ctx.idsAsked.at(-1) || "", /kind=folder&folder=D%3A%5CPictures%5CSeason%5C2019&recursive=1$/, "the year was opened from the disk");
    assert.ok(!ctx.server.urls().some((url) => url.includes("/api/folder/scan")), "the year was scanned");
  });

  test("every mark the server gives a folder (tagpup/services/folder_marks.py MARKS) is a word the page says, and no other", async (t) => {
    const source = readFileSync(new URL("../../tagpup/services/folder_marks.py", import.meta.url), "utf-8");
    const words = {};
    for (const [, names, values] of source.matchAll(/^([A-Z_]+(?:, [A-Z_]+)*) = ("[a-z_]+"(?:, "[a-z_]+")*)$/gm)) {
      const said = values.split(", ").map((each) => each.slice(1, -1));
      names.split(", ").forEach((name, i) => { words[name] = said[i]; });
    }
    const marks = source.match(/^MARKS = \(([^)]*)\)$/m)[1].split(",").map((name) => words[name.trim()]);
    assert.equal(marks.length, 8);
    const ctx = await openTab(t);
    const { FOLDER_SAID } = ctx.module("navigator-model.js");
    assert.deepEqual(Object.keys(FOLDER_SAID).sort(), marks.filter((mark) => mark !== "held").sort(), "held says nothing; every other mark a word");
  });

  test("All photos, above the tree, opens the whole library and is highlighted while it is open; Back returns", async (t) => {
    const ctx = await openTab(t);
    await ctx.twisty("Season");
    click(ctx.window, ctx.rowByLabel("folders", "2019"));
    await ctx.settle();
    const all = ctx.window.document.getElementById("nav-all-photos");
    assert.equal(all.textContent, "All photos");
    assert.equal(all.closest(".nav-tree"), null, "All photos is a row of the tree, filtered and capped with it");
    assert.equal(all.classList.contains("current"), false, "All photos is highlighted on a folder's view");
    click(ctx.window, all);
    await ctx.settle();
    assert.match(ctx.idsAsked.at(-1), /kind=all/, "the whole library was not opened");
    assert.equal(ctx.state.library.kind, "all");
    assert.equal(all.classList.contains("current"), true, "All photos is not highlighted on the whole library");
    ctx.window.history.back();
    await ctx.settle(200);
    assert.equal(ctx.state.library.kind, "folder", "Back did not return to the year's view");
    assert.match(ctx.idsAsked.at(-1), /kind=folder&folder=D%3A%5CPictures%5CSeason%5C2019&recursive=1$/);
    assert.equal(all.classList.contains("current"), false, "All photos stayed highlighted after Back");
  });

  test("a page opened on another library asks that library's roots, and none of the branches open in the one left", async (t) => {
    const first = await openTab(t);
    await first.twisty("Season");
    const other = await openTab(t, { library: "other", disk: () => ({ parent: null, own: null, folders: [] }) });
    assert.deepEqual(other.server.urls().filter((url) => url.includes("folder-children")), ["/other/api/library/folder-children"]);
  });
});

describe("Open in Manage folders, with a view open", () => {
  test("closes the view onto the folder as a new place in the history: Back returns to the view (#4050)", async (t) => {
    const ctx = await openTab(t);
    ctx.server.on("/api/folder/indexed", { folders: [] }).on("/api/roots", { roots: [] }).on("/api/folder/on-disk", { folders: [] });
    pageExports(ctx.window, "web/tagpup/manage-folders.js").manageFolders();
    await ctx.settle(8);
    const modal = ctx.window.document.getElementById("folder-manager-modal");
    modal.querySelector(".folder-manager-path").value = YEAR;
    click(ctx.window, [...modal.querySelectorAll("button")].find((b) => b.textContent === "Open"));
    await ctx.settle(20);
    assert.equal(ctx.state.library, null, "the view was not left");
    assert.equal(ctx.state.scannedFolder, YEAR);
    ctx.window.history.back();
    await ctx.settle(20);
    assert.ok(ctx.state.library, "Back did not return to the view");
  });
});
