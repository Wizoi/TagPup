/**
 * The library in every request, in both web apps (web/common/api.js).
 *
 * Every request the pages make must carry the database segment from the URL, or the
 * server resolves it against the startup database instead. This is the client half of
 * the multi-database defect that made the folder-indexing and suggestion buttons hang;
 * it had no coverage at all. The pages used to get it by replacing `fetch` and the
 * image `src` setter; now each request is built by api.js, and these tests hold it to
 * the same behaviour.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, openFolder, pageModules, PAGES, REPO_ROOT, PEOPLE_ROUTE } from "./harness.mjs";
import path from "node:path";
import { api, libraryIn } from "../../web/common/api.js";

/** api.js read on a page at `url`, as the page reads it: location, at each call. */
function onPage(url, server = new FakeServer()) {
  globalThis.location = new URL(url);
  server.install(globalThis);
  return server;
}

const realFetch = globalThis.fetch;
afterEach(() => {
  delete globalThis.location;
  globalThis.fetch = realFetch;
});

const baseRoutes = (server) =>
  server
    .on("/api/tags", ["Activity", "Trips/Texas"])
    .on(PEOPLE_ROUTE, [])                   // an empty tree: nobody
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["photo_index", "ridge-track"], selected: "ridge-track" })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" });

// Each page of a library, and where it is under the library's address: the apps' at /<library>/, the workbench's below.
for (const [app, page] of [["tagpup", ""], ["faces", ""], ["workbench", "workbench/"]]) {
  describe(`${app}: database prefix routing`, () => {
    test("API calls carry the database segment from the URL", async (t) => {
      const server = baseRoutes(new FakeServer());
      await loadApp(app, { t, url: "http://localhost:8090/ridge-track/" + page, server });

      const apiCalls = server.urls().filter((u) => u.startsWith("/"));
      assert.ok(apiCalls.length > 0, "the app made no absolute API calls");
      for (const url of apiCalls) {
        assert.ok(
          url.startsWith("/ridge-track/api/") || url.startsWith("/api/activity/"),     // the batches of every library: the strip
          `request escaped the database prefix: ${url}`
        );
      }
    });

    test("a different database in the URL routes elsewhere", async (t) => {
      const server = baseRoutes(new FakeServer());
      await loadApp(app, { t, url: "http://localhost:8090/photo_index/" + page, server });

      for (const url of server.urls().filter((u) => u.startsWith("/"))) {
        assert.ok(
          url.startsWith("/photo_index/api/") || url.startsWith("/api/activity/"),
          `request went to the wrong database: ${url}`
        );
      }
    });

    test("prefixes are never applied twice", async (t) => {
      const server = baseRoutes(new FakeServer());
      await loadApp(app, { t, url: "http://localhost:8090/ridge-track/" + page, server });

      for (const url of server.urls()) {
        assert.ok(
          !url.includes("/ridge-track/ridge-track/"),
          `prefix was applied twice: ${url}`
        );
      }
    });

    test("no request and no /api/ image is made but through api.js", () => {
      // What made the monkeypatches safe to delete: nothing left for them to catch.
      const offenders = [];
      for (const module of pageModules(path.join(REPO_ROOT, PAGES[app].dir))) {
        if (module.url.endsWith("/common/api.js")) continue;
        module.body.split(/\r?\n/).forEach((line, i) => {
          if (line.trimStart().startsWith("//") || line.trimStart().startsWith("*")) return;
          if (/(?<!\bapi\.(?:site\.)?)\bfetch\(/.test(line) || /\.src\s*=\s*[`'"]\/?api\//.test(line)) {
            offenders.push(`${module.url}:${i + 1}: ${line.trim()}`);
          }
        });
      }
      assert.deepEqual(offenders, []);
    });
  });
}

describe("api.js: the library from the page's URL", () => {
  test("an API path is put under the page's library", () => {
    onPage("http://localhost:8090/ridge-track/?path=D%3A%5CRun");
    assert.equal(api.url("/api/people"), "/ridge-track/api/people");
    assert.equal(api.url("api/databases"), "/ridge-track/api/databases");
    assert.equal(api.image("/api/face-crop?id=3"), "/ridge-track/api/face-crop?id=3");
  });

  test("an already-prefixed request is left alone", async () => {
    const server = onPage("http://localhost:8090/ridge-track/");
    assert.equal(api.url("/ridge-track/api/people"), "/ridge-track/api/people");
    await api.fetch("/ridge-track/api/people");
    assert.equal(server.urls().at(-1), "/ridge-track/api/people");
  });

  test("non-API requests are not rewritten", async () => {
    const server = onPage("http://localhost:8090/ridge-track/");
    assert.equal(api.url("/style.css"), "/style.css");
    await api.fetch("/style.css");
    assert.equal(server.urls().at(-1), "/style.css");
  });

  test("the library is read at each call, and fetch looked up at each call", async () => {
    const server = onPage("http://localhost:8090/ridge-track/");
    await api.fetch("/api/people");
    const later = new FakeServer().on("/api/tags", ["Activity"]);
    onPage("http://localhost:8090/photo_index/", later);
    assert.deepEqual(await api.json("/api/tags"), ["Activity"]);
    assert.deepEqual(server.urls(), ["/ridge-track/api/people"]);
    assert.deepEqual(later.urls(), ["/photo_index/api/tags"]);
  });

  test("with no library only the picker is asked", async () => {
    const server = onPage("http://localhost:8090/");
    await assert.rejects(api.fetch("/api/tags"), /No library is open/);
    await assert.rejects(api.json("/api/people"), /No library is open/);
    await api.json("/api/databases");
    await api.fetch("/api/databases/create", { method: "POST" });
    assert.deepEqual(server.urls(), ["/api/databases", "/api/databases/create"]);
  });

  test("routes and files are not a library's name", () => {
    assert.equal(libraryIn("/ridge-track/"), "ridge-track");
    assert.equal(libraryIn("/"), "");
    assert.equal(libraryIn("/index.html"), "");
    assert.equal(libraryIn("/api/"), "");
    assert.equal(libraryIn("/common/api.js"), "");
    assert.equal(libraryIn("/photo_index/main.js"), "photo_index");
  });
});

describe("tagpup: image sources are routed too", () => {
  test("thumbnail src attributes carry the database prefix", async (t) => {
    const server = baseRoutes(new FakeServer()).on("/api/folder/scan", [
      photoRecord({ filename: "a.jpg" }),
      photoRecord({ filename: "b.jpg" }),
    ]);

    const { window, document } = await loadApp("tagpup", { t,
      url: "http://localhost:8090/ridge-track/",
      server,
    });

    await openFolder({ document, window }, "D:\\Library\\2020", { settle: 6 });

    const images = [...document.querySelectorAll("img")].filter((img) =>
      (img.getAttribute("src") || "").includes("/api/photo-file")
    );
    assert.ok(images.length > 0, "no thumbnails were rendered");
    for (const img of images) {
      const src = img.getAttribute("src");
      assert.ok(
        src.startsWith("/ridge-track/api/photo-file"),
        `image bypassed the database prefix: ${src}`
      );
      assert.ok(!src.includes("/ridge-track/ridge-track/"), `double prefix: ${src}`);
    }
  });
});

describe("tagpup: routing with no database segment", () => {
  test("requests are left unprefixed at the site root", async (t) => {
    const server = baseRoutes(new FakeServer());
    await loadApp("tagpup", { t, url: "http://localhost:8090/", server });

    // With no database segment the page asks only which libraries there are
    // (library-memory.test.mjs), and must not invent a prefix for that.
    for (const url of server.urls().filter((u) => u.startsWith("/"))) {
      assert.ok(
        url.startsWith("/api/"),
        `a prefix was invented where the URL had none: ${url}`
      );
    }
  });

  test("reserved path segments are not treated as a database name", async (t) => {
    const server = baseRoutes(new FakeServer());
    await loadApp("tagpup", { t, url: "http://localhost:8090/index.html", server });

    for (const url of server.urls().filter((u) => u.startsWith("/"))) {
      assert.ok(
        !url.startsWith("/index.html/"),
        `a reserved segment became a database prefix: ${url}`
      );
    }
  });
});

describe("the server's sentence, else ours, is said in one place", () => {
  test("no page spells `err.said ? err.message : fallback`: failureSaid (web/common/api.js) does", async () => {
    const { readdirSync, readFileSync } = await import("node:fs");
    const found = [];
    const walk = (dir) => {
      for (const entry of readdirSync(dir, { withFileTypes: true })) {
        const at = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(at);
        else if (entry.name.endsWith(".js") && !at.endsWith(path.join("common", "api.js"))
                 && /\b(err|error|e)\s*(&&\s*\w+\.said|\.said)\s*\?\s*\w+\.message\b/.test(readFileSync(at, "utf8"))) found.push(at);
      }
    };
    walk(path.join(REPO_ROOT, "web"));
    assert.deepEqual(found, [], "use failureSaid(err, fallback) from web/common/api.js");
  });
});

describe("a library other than the page's (api.inLibrary)", () => {
  test("its routes are under its name, whatever the page's URL names; a path that is no /api/ route is refused", async () => {
    const server = onPage("http://localhost:8090/activity/")
      .on("/east-pier/api/folder/indexed", { folders: [] });
    assert.equal(api.inLibrary("east-pier").url("/api/folder/indexed"), "/east-pier/api/folder/indexed");
    assert.deepEqual(await api.inLibrary("east-pier").json("/api/folder/indexed"), { folders: [] });
    await assert.rejects(api.inLibrary("east-pier").json("/other/route"), /not an \/api\/ path/);
    assert.ok(server);
  });
});
