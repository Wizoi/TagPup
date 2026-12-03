/**
 * Making a library: the + in the picker opens New library, which asks for the library's name and, if given, its root
 * (a name and a folder, Browse... fills the folder; the root's name is the owner's, the page offers none: the rule is the
 * server's); the person is told "library" (never "database"). The first load of the
 * new library opens Manage folders once, at the root's folder when it has one, saying what to do next. A refused
 * create keeps the dialog open with the server's sentence as it is; a double click on Create sends one request; a later reload
 * and a switch to an existing library open nothing. Both pages (web/common/library.js, new-library.js, wired in each
 * page's gear.js).
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, closeAllApps, click, flush } from "./harness.mjs";

const KEY = "tagpup.new-library";
const IDLE = { active: [], queued: [], busy: false, remaining: 0 };
const ROOT_FOLDER = "D:\\Harbour Photos";

afterEach(() => closeAllApps());

function serverFor(created = { success: true, db_name: "fresh_one" }) {
  return new FakeServer()
    .on("/api/databases/create", created)
    .on("/api/databases", { databases: ["alpha", "fresh_one"] })
    .on("/api/browse-folder", { path: ROOT_FOLDER })
    .on("/api/folder/subfolders", { parent: ROOT_FOLDER, own_images: 0, own_indexed: 0,
      folders: [{ path: ROOT_FOLDER + "\\2025 Regatta", name: "2025 Regatta", images: 4, indexed: 0 }] })
    .on("/api/folder/index-active", IDLE)
    .on("/api/folder/indexed", { folders: [] })
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", []);
}

const modalOpen = (document, id = "folder-manager-modal") => {
  const modal = document.getElementById(id);
  return !!modal && !modal.classList.contains("hidden");
};

/** The dialog's boxes and buttons, as the owner sees them. */
function newLibrary(document) {
  const modal = document.getElementById("new-library-modal");
  const [name, rootName, folder] = modal.querySelectorAll("input");
  const button = (text) => [...modal.querySelectorAll("button")].find((b) => b.textContent === text);
  return { modal, name, rootName, folder, browse: button("Browse..."), create: button("Create"),
    status: modal.querySelector('[role="status"]') };
}

async function openDialog(ctx) {
  click(ctx.window, ctx.document.getElementById("btn-create-db"));
  await flush(ctx.window, 2);
  return newLibrary(ctx.document);
}

for (const app of ["tagpup", "tagtuner"]) {
  describe(`${app}: a new library`, () => {
    test("Browse fills the folder; Create sends the name and the root and remembers them for one load", async (t) => {
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/alpha/", server: serverFor(
        { success: true, db_name: "fresh_one", root: "harbour photos", folder: ROOT_FOLDER }) });
      const dialog = await openDialog(ctx);
      assert.ok(modalOpen(ctx.document, "new-library-modal"));
      assert.match(dialog.modal.textContent, /New library/);
      assert.doesNotMatch(dialog.modal.textContent, /database/i);
      dialog.name.value = "fresh_one";
      click(ctx.window, dialog.browse);
      await flush(ctx.window, 4);
      assert.equal(dialog.folder.value, ROOT_FOLDER);
      assert.equal(dialog.rootName.value, "", "the page offers a root's name: the rule is the server's");
      dialog.rootName.value = "harbour";
      click(ctx.window, dialog.create);
      await flush(ctx.window, 4);
      assert.deepEqual(ctx.server.lastBody("/api/databases/create"),
        { db_name: "fresh_one", root: { name: "harbour", folder: ROOT_FOLDER } });
      assert.deepEqual(JSON.parse(ctx.window.sessionStorage.getItem(KEY)), { library: "fresh_one", folder: ROOT_FOLDER });
    });

    test("with no root, only the name is sent", async (t) => {
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/alpha/", server: serverFor() });
      const dialog = await openDialog(ctx);
      dialog.name.value = "fresh_one";
      click(ctx.window, dialog.create);
      await flush(ctx.window, 4);
      assert.deepEqual(ctx.server.lastBody("/api/databases/create"), { db_name: "fresh_one" });
      assert.deepEqual(JSON.parse(ctx.window.sessionStorage.getItem(KEY)), { library: "fresh_one", folder: "" });
    });

    test("a refusal keeps the dialog open with the server's sentence and remembers nothing", async (t) => {
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/alpha/", server: serverFor(
        { success: false, error: "This machine keeps a root called harbour at E:\\Other already" }) });
      const dialog = await openDialog(ctx);
      dialog.name.value = "alpha2";
      dialog.rootName.value = "harbour";
      dialog.folder.value = ROOT_FOLDER;
      click(ctx.window, dialog.create);
      await flush(ctx.window, 4);
      assert.equal(ctx.window.sessionStorage.getItem(KEY), null);
      assert.equal(dialog.status.textContent, "This machine keeps a root called harbour at E:\\Other already");
      assert.ok(modalOpen(ctx.document, "new-library-modal"));
      assert.ok(!dialog.create.disabled, "Create stays pressable for another try");
      assert.ok(!modalOpen(ctx.document));
    });

    test("a double click on Create sends one request, and the dialog stays until its reply", async (t) => {
      let reply;
      const pending = new Promise((resolve) => { reply = resolve; });
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/alpha/", server: serverFor(() => pending) });
      const dialog = await openDialog(ctx);
      dialog.name.value = "fresh_one";
      click(ctx.window, dialog.create);
      click(ctx.window, dialog.create);
      await flush(ctx.window, 2);
      click(ctx.window, dialog.modal.querySelector(".close-btn"));
      await flush(ctx.window, 2);
      assert.equal(ctx.server.calls.filter((c) => c.url.includes("databases/create")).length, 1);
      assert.ok(modalOpen(ctx.document, "new-library-modal"), "closed while the library may be being made");
      reply({ success: false, error: "name taken" });
      await flush(ctx.window, 4);
      assert.ok(!dialog.create.disabled);
    });

    test("the new library opens Manage folders once, at its root; a reload does not", async (t) => {
      const before = (window) => window.sessionStorage.setItem(KEY, JSON.stringify({ library: "fresh_one", folder: ROOT_FOLDER }));
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/fresh_one/", server: serverFor(), before });
      await flush(ctx.window, 6);
      assert.ok(modalOpen(ctx.document), "Manage folders did not open on the new library");
      const manager = ctx.document.getElementById("folder-manager-modal");
      assert.match(manager.textContent, /2025 Regatta/, "the root's folders are not listed");
      assert.ok(ctx.server.urls().some((u) => u.includes("/api/folder/subfolders?path=" + encodeURIComponent(ROOT_FOLDER))));
      assert.equal(ctx.window.sessionStorage.getItem(KEY), null);

      // The same browser tab loading the library again: the mark is gone.
      const again = await loadApp(app, { t, url: "http://localhost:8090/fresh_one/", server: serverFor() });
      await flush(again.window, 4);
      assert.ok(!modalOpen(again.document));
    });

    test("a new library with no root opens Manage folders asking to browse", async (t) => {
      const before = (window) => window.sessionStorage.setItem(KEY, JSON.stringify({ library: "fresh_one", folder: "" }));
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/fresh_one/", server: serverFor(), before });
      await flush(ctx.window, 6);
      assert.match(ctx.document.getElementById("folder-manager-modal").textContent, /Add the folders this library holds/);
      assert.ok(!ctx.server.urls().some((u) => u.includes("/api/folder/subfolders")));
    });

    test("a mark an older page left (the library's name alone) is taken and opens nothing", async (t) => {
      const before = (window) => window.sessionStorage.setItem(KEY, "fresh_one");
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/fresh_one/", server: serverFor(), before });
      await flush(ctx.window, 4);
      assert.ok(!modalOpen(ctx.document));
      assert.equal(ctx.window.sessionStorage.getItem(KEY), null, "the mark stays for the next load");
    });

    test("an existing library, even with a mark left for another, opens nothing", async (t) => {
      const before = (window) => window.sessionStorage.setItem(KEY, JSON.stringify({ library: "fresh_one", folder: "" }));
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/alpha/", server: serverFor(), before });
      await flush(ctx.window, 4);
      assert.ok(!modalOpen(ctx.document));
      assert.equal(ctx.window.sessionStorage.getItem(KEY), null);
    });
  });
}
