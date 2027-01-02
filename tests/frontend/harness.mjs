/**
 * Test harness for TagPup's web pages.
 *
 * Each page is ES modules started from index.html (`<script type="module"
 * src="main.js">`), whose main closure runs on `DOMContentLoaded`. These tests load
 * the real page into jsdom, its modules as one script (below), stub the network, and
 * drive the app the way a user does -- through DOM events. What is under test is the
 * shipped files.
 *
 * The only dependency is jsdom; the runner is node's built-in `node --test`.
 */
import fs from "node:fs";
import path from "node:path";
import { after, mock } from "node:test";
import { fileURLToPath } from "node:url";
import { CookieJar, JSDOM, VirtualConsole } from "jsdom";
import { unmadeReply } from "./write-replies.mjs";
import { pathKey } from "../../web/common/paths.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = path.resolve(HERE, "..", "..");

export const APPS = {
  tagpup: { dir: "web/tagpup", defaultDb: "photo_index" },
  faces: { dir: "web/faces", page: "photo_index/faces", defaultDb: "photo_index" },
};

/** Every page: TagPup's and its Faces page (/<library>/faces/), each on a library, the Activity page, on none (it covers every library:
 *  tagpup.web.activity_routes), and a library's workbench page (tagpup.web.workbench_routes). `html` is a page's file
 *  when it is not index.html: the phone's page, mobile.html beside TagPup's index.html (docs/plans/phone-viewer.md). */
export const PAGES = {
  ...APPS,
  activity: { dir: "web/activity", page: "activity" },
  workbench: { dir: "web/workbench", page: "photo_index/workbench" },
  phone: { dir: "web/tagpup", html: "mobile.html", defaultDb: "photo_index" },
};

/** The file a page starts from: its html. */
export function htmlOf(app) {
  return app.html || "index.html";
}

// ---- A page's modules, as one script ----------------------------------------------
//
// jsdom cannot load ES modules, a bundler is a build step this project does not have,
// and modules run under node would keep their timers on node's clock, which closing a
// page's window cannot stop (docs/ARCHITECTURE.md, phase 6, decided 2026-09-25). So a
// page's modules are put in the order the browser runs them -- each module's imports
// before it, in the order it names them -- with the import lines dropped and the
// `export` words taken off, and evaluated in the page's window as one strict script.
// Each module runs in a function of its own, handed its imports and returning its
// exports, so each has its own scope, as in a browser.

/** Where the modules both pages share live: the server serves them at common/. */
export const COMMON_DIR = path.join(REPO_ROOT, "web", "common");

/** The page's own URL, which every module name is resolved against, as a browser does. */
const PAGE_URL = "http://page/";

/**
 * `import ... from "./x.js";` or `import "./x.js";`, anywhere a statement starts, over
 * as many lines as the braces take.
 */
const IMPORT = /^import\s+(?:([\w$\s{},*]+?)\s+from\s+)?(["'])([^"']+)\2\s*;?[ \t]*$/gm;

/** A declaration at the top of a module: what it may export. */
const DECLARATION = /^(export\s+)?(?:(?:async\s+)?function\s*\*?\s*|class\s+|(?:const|let|var)\s+)([\w$]+)/gm;

/** A top-level `const {a, b} = ...` or `let [a] = ...`: names the loader cannot read. */
const DESTRUCTURING = /^(?:export\s+)?(?:const|let|var)\s*[{[]/m;

/** Any other `export`: default, lists, re-exports, which the loader does not take. */
const OTHER_EXPORT = /^export\s+(?!(?:async\s+)?function\b|class\b|const\b|let\b|var\b)/m;

class PageModuleError extends Error {}

/** The file a module URL names: the page's own folder (a public link's page serves its own at /s/:
 *  tagpup/web/share_routes.py), or web/common/ at common/. */
function fileFor(url, pageDir, commonDir) {
  const { pathname } = new URL(url);
  const common = pathname.match(/^\/common\/([\w-]+\.js)$/);
  if (common) return path.join(commonDir, common[1]);
  const own = pathname.match(/^\/(?:s\/)?([\w-]+\.js)$/);
  if (own) return path.join(pageDir, own[1]);
  throw new PageModuleError(`${pathname} is not a module the server serves (a page's own, or common/)`);
}

/**
 * The classic scripts a page may hold, first in its <head>, each run before the first paint: the theme this browser
 * chose (web/common/theme-early.js), and on TagPup's desktop page the phone sent to the phone's page
 * (web/common/phone-early.js). Every other script of a page is its one module.
 */
export const THEME_SCRIPT = "common/theme-early.js";
const PHONE_SCRIPT = "common/phone-early.js";
const EARLY_SCRIPTS = [THEME_SCRIPT, PHONE_SCRIPT];

/** The entry module index.html starts: `<script type="module" src="main.js">`. */
export function entryModule(html) {
  const tags = [...html.matchAll(/<script\b([^>]*)>/g)].map((m) => m[1])
    .filter((attrs) => !EARLY_SCRIPTS.some((early) => new RegExp(`^\\s+src=["']${early}["']\\s*$`).test(attrs)));
  const modules = tags.filter((attrs) => /\btype=["']module["']/.test(attrs));
  if (tags.length !== 1 || modules.length !== 1) {
    throw new PageModuleError(
      `index.html should start the page with one <script type="module" src="...">; it has ${tags.length} script tag(s), ${modules.length} a module`
    );
  }
  const src = modules[0].match(/\bsrc=["']([^"']+)["']/);
  if (!src) throw new PageModuleError("the page's module script names no src");
  return src[1];
}

/** One module read and taken apart: what it imports, declares and exports. */
function readModule(file, url) {
  const source = fs.readFileSync(file, "utf8");
  const imports = [];
  for (const m of source.matchAll(IMPORT)) {
    const [, clause, , specifier] = m;
    if (!/^\.\.?\//.test(specifier)) {
      throw new PageModuleError(`${url} imports ${specifier}: only relative imports are loaded`);
    }
    const names = [];
    if (clause) {
      const braces = clause.trim().match(/^\{([\s\S]*)\}$/);
      if (!braces) {
        throw new PageModuleError(`${url}: import ${clause.trim()} -- the page loader takes only named imports, { a, b }`);
      }
      for (const name of braces[1].split(",").map((s) => s.trim()).filter(Boolean)) {
        if (!/^[\w$]+$/.test(name)) {
          throw new PageModuleError(`${url}: import { ${name} } -- the page loader takes no renamed import`);
        }
        names.push(name);
      }
    }
    imports.push({ url: new URL(specifier, url).href, names });
  }
  if (DESTRUCTURING.test(source)) {
    throw new PageModuleError(`${url} declares names by destructuring at its top; declare each by name`);
  }
  const other = source.match(OTHER_EXPORT);
  if (other) throw new PageModuleError(`${url}: "${other[0]}..." -- the page loader takes only exported declarations`);
  const declared = [];
  const exported = new Set();
  for (const m of source.matchAll(DECLARATION)) {
    declared.push(m[2]);
    if (m[1]) exported.add(m[2]);
  }
  const body = source.replace(IMPORT, "").replace(/^export\s+/gm, "");
  return { file, url, imports, declared, exported, body };
}

/**
 * A page's modules in the order the browser runs them, each read and taken apart.
 * `pageDir` is the page's folder; `commonDir` is what the server serves at common/; `htmlFile` the page's html.
 */
export function pageModules(pageDir, commonDir = COMMON_DIR, htmlFile = "index.html") {
  const html = fs.readFileSync(path.join(pageDir, htmlFile), "utf8");
  const ordered = [];
  const state = new Map(); // url -> "visiting" | module
  const visit = (url, from) => {
    const seen = state.get(url);
    if (seen === "visiting") throw new PageModuleError(`${from} and ${url} import each other`);
    if (seen) return seen;
    state.set(url, "visiting");
    const module = readModule(fileFor(url, pageDir, commonDir), url);
    for (const dependency of module.imports) {
      const target = visit(dependency.url, url);
      for (const name of dependency.names) {
        if (!target.exported.has(name)) {
          throw new PageModuleError(`${url} imports ${name} from ${dependency.url}, which does not export it`);
        }
      }
    }
    state.set(url, module);
    ordered.push(module);
    return module;
  };
  visit(new URL(entryModule(html), PAGE_URL).href, htmlFile);

  const owner = new Map();
  for (const module of ordered) {
    for (const name of module.declared) if (!owner.has(name)) owner.set(name, module.url);
  }

  // A module using another's top-level name without importing it -- exported or not --
  // fails in a browser. In the
  // tests it fails too -- each module has its own scope -- but only on a path a test
  // runs; this finds it on every path. A name the module binds itself (a parameter, a
  // local) is its own, not a use of the other module's.
  for (const module of ordered) {
    const imported = new Set(module.imports.flatMap((i) => i.names));
    const code = codeOf(module.body);
    const own = boundIn(code);
    for (const [name, where] of owner) {
      if (where === module.url || imported.has(name) || own.has(name) || module.declared.includes(name)) continue;
      // Not after a dot (a property) nor before a colon (an object's key).
      if (new RegExp(`(?<![\\w$.])${name.replace(/\$/g, "\\$")}(?![\\w$]|\\s*:)`).test(code)) {
        throw new PageModuleError(`${module.url} uses ${name} from ${where} without importing it; a browser would not find it`);
      }
    }
  }
  return ordered;
}

/** The names a module binds anywhere in it: declarations, parameters, catch variables. */
function boundIn(code) {
  const names = new Set();
  const add = (list) => {
    for (const part of list.replace(/[{}\[\]]/g, ",").split(",")) {
      const name = part.split("=")[0].replace(/\.\.\./, "").trim();
      if (/^[\w$]+$/.test(name)) names.add(name);
    }
  };
  for (const m of code.matchAll(/\b(?:const|let|var|function\*?|class)\s+([\w$]+)/g)) names.add(m[1]);
  for (const m of code.matchAll(/\b(?:const|let|var)\s*([{[][^=]*)=/g)) add(m[1]);
  for (const m of code.matchAll(/\bfunction\b[^(]*\(([^)]*)\)/g)) add(m[1]);
  for (const m of code.matchAll(/\(([^()]*)\)\s*=>/g)) add(m[1]);
  for (const m of code.matchAll(/(?<![\w$.])([\w$]+)\s*=>/g)) names.add(m[1]);
  for (const m of code.matchAll(/\bcatch\s*\(\s*([\w$]+)/g)) names.add(m[1]);
  return names;
}

/** A template literal's text emptied, its `${...}` expressions kept (they are code; the text is a sentence). */
function emptyTemplates(body) {
  let out = "";
  let i = 0;
  const template = () => {            // i is just past an opening backtick; leaves i on the closing one
    out += "``";
    while (i < body.length && body[i] !== "`") {
      if (body[i] === "\\") { i += 2; continue; }
      if (body[i] === "$" && body[i + 1] === "{") {
        i += 2;
        out += " ";
        let depth = 1;
        while (i < body.length) {
          const c = body[i];
          if (c === "`") { i += 1; template(); i += 1; continue; }
          if (c === "{") depth += 1;
          if (c === "}" && !(depth -= 1)) break;
          out += c;
          i += 1;
        }
        out += " ";
      }
      i += 1;
    }
  };
  while (i < body.length) {
    if (body[i] === "`") { i += 1; template(); } else out += body[i];
    i += 1;
  }
  return out;
}

/** A module's code with its comments and quoted strings emptied: where names are used (and where a native
 *  dialog is called: no-native-dialogs.test.mjs). */
export function codeOf(body) {
  return emptyTemplates(body)
    .replace(/'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"/g, "''")
    .replace(/\/\*[\s\S]*?\*\//g, " ")
    .replace(/(^|[^:\\])\/\/.*$/gm, "$1");
}

/** A page's modules as the one strict script the page's window evaluates. */
export function pageScript(pageDir, commonDir = COMMON_DIR, htmlFile = "index.html") {
  const modules = pageModules(pageDir, commonDir, htmlFile);
  const slot = new Map(modules.map((m, i) => [m.url, `__module${i}`]));
  const parts = modules.map((m) => {
    const imports = m.imports
      .filter((i) => i.names.length)
      .map((i) => `const { ${i.names.join(", ")} } = ${slot.get(i.url)};`)
      .join("\n");
    return [
      `// ---- ${path.relative(REPO_ROOT, m.file).split(path.sep).join("/")}`,
      `const ${slot.get(m.url)} = (() => {`,
      imports,
      m.body,
      `return { ${[...m.exported].join(", ")} };`,
      "})();",
    ].join("\n");
  });
  // What each module exports, by its file (web/tagpup/state.js), for a test that has to reach
  // into the page: the page's own state, or the grid it built. Tests only; a browser has no such line.
  const exposed = modules
    .map((m, i) => `${JSON.stringify(path.relative(REPO_ROOT, m.file).split(path.sep).join("/"))}: __module${i}`)
    .join(", ");
  return `"use strict";\n${parts.join("\n")}\nglobalThis.__pageModules = { ${exposed} };\n`;
}

const APP_SCRIPTS = new Map();

/**
 * A real app's page script, built once per test process. Building it reads and takes apart every module of the page
 * (about 0.4 s for the TagPup page) and the files do not change while a test file runs; a test that builds a page of its
 * own in a temporary folder calls `pageScript` and is not cached.
 */
function appScript(appName, app, appDir) {
  if (!APP_SCRIPTS.has(appName)) APP_SCRIPTS.set(appName, pageScript(appDir, COMMON_DIR, htmlOf(app)));
  return APP_SCRIPTS.get(appName);
}

/** A module of the page, as the page itself holds it: `pageExports(window, "web/tagpup/state.js").state`. */
export function pageExports(window, file) {
  return window.__pageModules[file];
}

/** Every line of a page's modules, for tests that read the page's source. */
export function pageSource(appName) {
  const app = PAGES[appName];
  return pageModules(path.join(REPO_ROOT, app.dir), COMMON_DIR, htmlOf(app)).map((m) => m.body).join("\n");
}

/**
 * What /api/rules answers: the rules of what may be set (tagpup/core/validation.py).
 * tests/test_validation.py holds the file to what the server publishes, and every
 * FakeServer answers it unless a test says otherwise, as every page asks it.
 */
export const PUBLISHED_RULES = JSON.parse(
  fs.readFileSync(path.join(REPO_ROOT, "tests", "validation_rules.json"), "utf8"));

/**
 * What /api/today answers a library holding no photo, as the real route wrote it (tests/test_opening_today.py): TagPup's
 * page opens on Home (web/tagpup/today-page.js), so every FakeServer answers it unless a test says otherwise.
 */
const NOTHING_TODAY = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "frontend", "fixtures", "today_replies.json"),
  "utf8")).nothing.reply;

const ANSWER = Symbol("answer");

/**
 * A fake route's reply with a status of its own, for a route that answers one request otherwise than the rest, as the
 * real one does: `answer(409, { success: false, changed_on_disk: true, ... })` from a route's function.
 */
export function answer(status, body) {
  return { [ANSWER]: { status, body } };
}

/**
 * GET /api/activity/now as the server answers it (tagpup/web/activity_routes.py now, tagpup/jobs/indexing.py
 * IndexQueue.now), for a test that moves `library`'s index queue on as IndexQueue.active lists it: `queue()` returns
 * {active: [{folder, name, percent, message}], queued: [{folder, name}]}, the folders of the run under way and of those
 * waiting. Each change of the run's folders is a run that ended and, if folders run, a new one, by a run tag of its own;
 * `ended` names the last ten, oldest first, each by its place among the queue's ends (`seq`), with how many ended
 * (`ended_count`) since its first run (`ended_from`). A queue that keeps its own runs -- one that can start and end between
 * two answers -- gives them: `run`, the tag of the run under way, and `ended`, every run that ended, [{run, paths}],
 * oldest first, and `from`, the tag of its first run (the first ended's, or the one under way, when it gives none). The
 * header's job line asks it (web/common/job-line.js), and tells the page.
 */
export function nowOfQueue(queue, library = "photo_index") {
  let run = null;
  let count = 0;
  const ended = [];
  return (url) => Promise.resolve(queue(url)).then((active) => {
    const running = active.active;
    const paths = running.map((each) => each.folder);
    if (run && run.paths.join("\n") !== paths.join("\n")) {
      ended.push({ run: run.run, paths: run.paths });
      run = null;
    }
    if (!run && paths.length) {
      count += 1;
      run = { run: `index:${library}:${count}`, paths };
    }
    if (active.ended) run = paths.length ? { run: active.run, paths } : null;
    const all = (active.ended || ended).map((each, at) => ({ ...each, seq: at + 1 }));
    const from = active.from || (all.length ? all[0].run : run ? run.run : null);
    const indexing = {
      running: run ? { ...run, name: running[0].name, folders: paths.length, percent: running[0].percent,
        message: running[0].message, said: null, state: "running" } : null,
      queued: active.queued.map((job) => ({ name: job.name, folders: 1, paths: [job.folder] })),
      ended: all.slice(-10), ended_count: all.length, ended_from: from,
    };
    return { at: "2026-12-09 10:00:00", syncing: null, watching: false,
      libraries: [{ name: library, indexing, suggesting: [], jobs: [], batches: [] }],
      server: { version: "1.0", taking_work: true, requests: 1, busy: false } };
  });
}

/**
 * A page's save of one photo's title, tags and Date Taken (web/common/photo-write.js postPhotoMetadata): POST
 * /api/photos/write, op `set`. A route matcher of FakeServer (tried before every URL route, so a test's route of the tag
 * writes to /api/photos/write does not answer a save), and of the calls (saveCalls).
 */
export const SAVE = (url, body) => url.includes("/api/photos/write") && Boolean(body) && body.op === "set";

/** A save's body as the page named its one photo in it: {path, id, title, tags, stamp, base, ...the rest it sent}. */
export function savedPhoto(body) {
  const [[path, own]] = Object.entries(body.changes);
  return { path, ...own };
}

/** The saves the page sent, in order, each {url, method, body: savedPhoto}. */
export function saveCalls(server) {
  return server.calls.filter((c) => SAVE(c.url, c.body)).map((c) => ({ ...c, body: savedPhoto(c.body) }));
}

/** The last save's body (savedPhoto), or undefined when the page sent none. */
export function lastSave(server) {
  const sent = saveCalls(server);
  return sent.length ? sent.at(-1).body : undefined;
}

/**
 * A save's replies as the real entry point made them (fixtures/save_replies.json, written by
 * tests/test_tag_a_photo_read_it_back_and_undo.py ASaveFromThePage), each by name, its status in `status`, its one photo
 * named "PHOTO": `no_rename` (a save that wrote), `rename_failed`, `picture_changed`, `changed_on_disk` (refused 409: the
 * file is no longer what the page read), `not_written` (a file ExifTool could not write: a 200 with the photo among its
 * `errors`), `named_a_face` (a person put on a photo whose one face was unnamed: the face named, in `named_faces`). Every
 * fake reply of a save below is one of them, so that its fields are the server's, not a list kept here.
 */
export const SAVE_REPLIES = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "save_replies.json"), "utf8"));

/**
 * The reply of a save that wrote, as the real entry point made it (SAVE_REPLIES.no_rename), a route's function of (url,
 * body): its photo's own part (`written[path]`) says the file holds now what this save sent -- its tags, title and
 * caption as the `base`, the caption it sent (trimmed, as the server writes it), else the one it named as read; else
 * none, though the server's base always carries the file's (tagging.save_photo): the fake does not know it, and inventing
 * one ("") would look like a page wiping the caption (#3752), so a test of a photo holding a caption saved without it
 * names its caption in `own.base`), `new_path` its path (not renamed), `people` as the server reads them (serverPeople), a
 * stamp after the one it sent -- `own` over it (mtime, size, base, new_path,
 * taken, rename_failed; `taken` is null unless `own` names it, as the server spells it); `top` over what it
 * says of the write (file_only, with_rows, the faces it changed, pictures_refused). A page that ignores `written` keeps
 * its own base and stamp, which a later save sends and its test reads.
 */
export function saved(own = {}, top = {}) {
  const real = SAVE_REPLIES.no_rename;
  return (url, body, server) => {
    const sent = savedPhoto(body);
    const tags = (sent.tags || []).slice();
    const stamp = sent.stamp ? { mtime: sent.stamp.mtime + 1, size: sent.stamp.size } : {};
    const caption = typeof sent.caption === "string" ? sent.caption.trim() : sent.base && sent.base.caption;
    const wrote = { ...real.written.PHOTO, new_path: sent.path, tags, people: serverPeople(server, sent.path, tags),
      base: { tags: tags.slice(), title: sent.title || "", ...(typeof caption === "string" ? { caption } : {}) }, ...stamp, ...own };
    return { ...real, ...top, written: { [sent.path]: wrote } };
  };
}

/**
 * A save's reply as the server made it (`reply`, an entry of save_replies.json, its one photo named "PHOTO"), for
 * the photo this save names, `own` over what the server said of it.
 */
export function savedAs(reply, own = {}) {
  return (url, body) => ({ ...reply, written: { [savedPhoto(body).path]: { ...reply.written.PHOTO, ...own } } });
}

/**
 * The reply of a save the server could not write (SAVE_REPLIES.not_written: a 200, nothing written, the photo among its
 * `errors`), named by the path and id this save sent, `why` its sentence.
 */
export function notSaved(why) {
  const real = SAVE_REPLIES.not_written;
  return (url, body) => {
    const { path, id } = savedPhoto(body);
    return answer(SAVE_REPLIES.status.not_written,
      { ...real, errors: real.errors.map((e) => ({ ...e, path, id, why: why ?? e.why })) });
  };
}

/**
 * The reply of a save refused because the file is no longer the one the page read, or the id's photo no longer at its
 * path (SAVE_REPLIES.changed_on_disk: 409, `changed_on_disk`, the envelope beside the error), `why` its sentence when
 * a test names one. Nothing written.
 */
export function changedOnDisk(why) {
  const real = SAVE_REPLIES.changed_on_disk;
  return () => answer(SAVE_REPLIES.status.changed_on_disk, { ...real, ...(why === undefined ? {} : { error: why }) });
}

export const DELETE_REPLIES = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "delete_replies.json"), "utf8"));

/**
 * A Delete's reply as the real route made it (POST /api/photo/delete; fixtures/delete_replies.json, written by
 * tests/test_delete_a_photo.py): `binned`, a photo of a folder the library holds, kept in TagPup's bin (`message`
 * "Kept in TagPup's bin for 30 days.", `keep_days` 30); `binned_file_only`, one of a folder it does not hold, under a
 * root, the file only, said in `message`; `not_kept`, one the bin's cap would not keep (400, named in `not_kept`,
 * `bin_full` 1), nothing deleted; `for_good`, that one again, confirmed; `refused`, a file that is not a photo (400). `top` over what it says (its `message`,
 * `error`, `not_kept`, `bin_full`). A delete that raised is the 500 every route makes ({success: false, error}).
 */
export function deletedAs(name, top = {}) {
  const { status, reply } = DELETE_REPLIES[name];
  return () => answer(status, { ...reply, ...top });
}

export const CONVERT_REPLIES = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "convert_replies.json"), "utf8"));

/**
 * A Convert's reply as the real routes made it (fixtures/convert_replies.json, written by tests/test_a_clip_converted.py
 * ThePanelButtons): `part` "start" (POST /api/clip/convert: `started`, `stale`) or "end" (GET /api/clip/converted:
 * `under_way`, `converted`, `not_smaller`, `not_its_plan`, `original_kept`), by `name`; `top` over what it says (the
 * test's own `new_path`, sizes and stamp).
 */
export function convertedAs(part, name, top = {}) {
  const { status, reply } = CONVERT_REPLIES[part][name];
  return () => answer(status, { ...reply, ...top });
}

export const RENAME_REPLIES = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "rename_replies.json"), "utf8"));

/**
 * A folder's Smart Rename's reply as the real route made it (POST /api/folder/rename-photos; fixtures/rename_replies.json,
 * written by tests/test_tag_a_photo_read_it_back_and_undo.py AFolderSmartRenameFromThePage): `chained`, three photos
 * renamed where an old name of one is the new name of another (IMG_0001.jpg -> Regatta - 1.jpg, Regatta - 1.jpg ->
 * Regatta - 2.jpg, Regatta - 2.jpg -> Regatta - 3.jpg; taken 10:00, 10:10, 10:20 on 2020:06:01), each stamp 1 and 1;
 * `swapped`, then Regatta - 1 dated 10:15 and Regatta - 2 10:05, the two Smart-Renamed again and each taking the other's
 * name (the reply's records the folder's three, each stamp 2 and 2); `part_way`, Scans\scan_01.jpg and Scans\scan_02.mp4
 * (a subfolder the library does not hold) renamed as "Harbour", the photo renamed and the clip left as it is (a clip of a
 * folder not held is not written): 500, the photo's new name in `updated_paths`, Scans' records in `updated_photos` (each
 * stamp 3 and 3), why the clip was left in `error`. (A rename is one folder's: of two, it is refused.)
 * Its folder, FOLDER, is named again `folder`, the folder the page test opened; `top` over what it says (the test's own
 * `updated_paths`, `updated_photos`, `error`).
 */
export function renamedAs(name, folder, top = {}) {
  const { status, reply } = RENAME_REPLIES[name];
  const text = JSON.stringify(reply).replaceAll("FOLDER", JSON.stringify(folder).slice(1, -1));
  return () => answer(status, { ...JSON.parse(text), ...top });
}

/** A route matcher of FakeServer for a page's tag change (web/common/photo-write.js): POST /api/photos/write, op `tags`. */
export const TAGS = (url, body) => url.includes("/api/photos/write") && Boolean(body) && body.op === "tags";

export const TAGS_REPLIES = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "tags_replies.json"), "utf8"));

/**
 * A tag change's reply as the real entry point made it (fixtures/tags_replies.json, written by
 * tests/test_a_write_through_the_one_entry_point.py): `written`, every photo it named written (200: each photo's
 * `tags` as the file holds them, its stamp); `renamed_since`, refused 409 `changed_on_disk`, the first photo it named
 * no longer at its path, nothing written, the envelope beside the error. The reply is for the photos this request named
 * (the real one's two photos, PHOTO_0 and PHOTO_1, taken for each path of `body.changes`), the counts its own;
 * `own(path, n)` the fields over what it says of the photo at `path` (`tags`, `mtime`, `size`).
 * `not_written`, a share that stopped answering (400): the photo failed, nothing written, the failure said in `error`
 * (the page says that first) and in `errors`, one for each photo of `body.changes` with its id as sent; `said` is the
 * words the test's share says in their place (the real ones name the photo by its number and the share).
 */
export function taggedAs(name, own = () => ({}), said = null) {
  const { status, reply } = TAGS_REPLIES[name];
  return (url, body) => {
    const sent = Object.keys(body.changes);
    if (reply.errors && reply.errors.length) {
      const why = (each) => said || each.why;
      const errors = sent.map((path) => ({ ...reply.errors[0], path, id: body.changes[path].id, why: why(reply.errors[0]) }));
      return answer(status, { ...reply, attempted: sent.length, error_count: sent.length, errors, error: said || reply.error,
        stopped: { ...reply.stopped, of: sent.length } });
    }
    if (!reply.written || !Object.keys(reply.written).length) {
      const said = reply.error.replace(/^.*(?= is not the photo)/, sent[0].split(/[\\/]/).pop());
      return answer(status, { ...reply, attempted: sent.length, error: said });
    }
    const written = Object.fromEntries(sent.map((file, n) => [file, { ...reply.written.PHOTO_0, ...own(file, n) }]));
    return answer(status, { ...reply, attempted: sent.length, changed: sent.length, with_rows: sent.length, written });
  };
}

/**
 * Files that hold what the test's `records` hold (photo records as its scan gave them; a path not among them holds no
 * tag), answering each tag change as the real entry point does (fixtures/tags_replies.json): the route's function of
 * FakeServer, and `reply(body, how)` for a test that holds the request and answers it when it chooses. Each photo of the
 * request written is named in `written` with the tags its file holds after it -- its own, `remove` taken off and `add`
 * put on after them, the order the real write leaves them in -- and holds them from then on (`holds(path)`), its stamp a
 * second later. `how`: `fails` {path: why} (or a path's `why` true, the real one's), photos ExifTool cannot write
 * (`partly_written`: 200, `success` false, each among `errors` with its id as sent, nothing in `error`: the page says
 * the photo's `why`); `gone` [path], photos gone from their folder (`missing`: 200, each `skipped`); `unnamed`
 * [{id, name}], the faces a person taken off unnamed (`unnamed`, #908); `top` over what it says of the write
 * (`file_only`, `with_rows`: a folder the library does not hold); `server`, the FakeServer whose people and named faces
 * each photo's `people` are read by (serverPeople; the route's own). Otherwise every photo written (`written`).
 */
export function tagFiles(records = []) {
  const held = new Map(records.map((r) => [pathKey(r.path), { tags: (r.tags || []).slice(), mtime: r.mtime ?? 1, size: r.size ?? 1 }]));
  const reply = (body, { fails = {}, gone = [], unnamed = [], top = {}, server = null } = {}) => {
    const failing = new Map(Object.entries(fails).map(([p, why]) => [pathKey(p), why]));
    const missing = new Set(gone.map(pathKey));
    const sent = Object.keys(body.changes);
    const name = unnamed.length ? "unnamed" : failing.size ? "partly_written" : missing.size ? "missing" : "written";
    const { status, reply: real } = TAGS_REPLIES[name];
    const [error] = TAGS_REPLIES.partly_written.reply.errors;
    const [skip] = TAGS_REPLIES.missing.reply.skipped;
    const written = {};
    const errors = [];
    const skipped = [];
    for (const file of sent) {
      const key = pathKey(file);
      if (failing.has(key)) {
        const why = failing.get(key);
        errors.push({ ...error, path: file, id: body.changes[file].id ?? null, why: why === true ? error.why : why });
      } else if (missing.has(key)) {
        skipped.push({ ...skip, path: file });
      } else {
        const { add = [], remove = [] } = body.changes[file];
        const was = held.get(key) || { tags: [], mtime: 1, size: 1 };
        const tags = was.tags.filter((tag) => !remove.includes(tag));
        add.forEach((tag) => { if (!tags.includes(tag)) tags.push(tag); });
        const now = { tags, mtime: was.mtime + 1, size: was.size };
        held.set(key, now);
        written[file] = { ...real.written.PHOTO_0, tags: tags.slice(), people: serverPeople(server, file, tags), mtime: now.mtime,
          size: now.size };
      }
    }
    const count = Object.keys(written).length;
    return answer(status, { ...real, attempted: sent.length, changed: count, with_rows: count, error_count: errors.length,
      errors, skipped, skipped_missing: skipped.length, success: !errors.length, written,
      ...(unnamed.length ? { unnamed_faces: unnamed } : {}), ...top });
  };
  return Object.assign((url, body, server) => reply(body, { server }),
    { reply, holds: (file) => (held.get(pathKey(file)) || { tags: [] }).tags.slice() });
}

/**
 * Everyone in a photo at `path` holding `tags`, as the server reads it after a write (tagpup.web.tagpup_routes.records_written,
 * photos.people_of_each): whom its keywords name -- each tag that is the tag of one of the people `server` answers
 * /api/people with ({name, tag}: peopleRecordsOf), never a tag's leaf alone -- then the name each of its named faces
 * carries (`server.faceNames`, {path: [name]}: the faces the test's library has named) not listed yet. None without a server.
 */
export function serverPeople(server, path, tags) {
  if (!server) return [];
  const route = server.routes.find((each) => each.match === PEOPLE_ROUTE);
  const byTag = new Map((route && Array.isArray(route.body) ? route.body : []).map((person) => [person.tag.toLowerCase(), person.name]));
  const names = [];
  for (const name of tags.map((tag) => byTag.get(tag.toLowerCase()))) if (name && !names.includes(name)) names.push(name);
  const faces = Object.entries(server.faceNames).find(([named]) => pathKey(named) === pathKey(path));
  for (const name of faces ? faces[1] : []) if (!names.includes(name)) names.push(name);
  return names;
}

/**
 * A bulk edit's replies as the real route made them (fixtures/bulk_edit_replies.json, written by tests/test_bulk_edits.py
 * RepliesForThePage), each {status, reply} by name: `tags`, `people`, `shift`, `refused` (view-page.mjs editReply).
 */
export const BULK_EDIT_REPLIES = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "bulk_edit_replies.json"), "utf8"));

/**
 * The write replies the FakeServers of this test file gave that no route makes (write-replies.mjs unmadeReply), each once:
 * when its tests have run, the file fails if there is one, whatever the page did with the reply (a page that
 * swallows a failed request would otherwise pass on it; #3342). Answer each from its route's fixture (harness.mjs
 * saved, taggedAs, tagFiles, renamedAs, deletedAs, convertedAs).
 */
const UNMADE = new Set();
after(() => {
  if (UNMADE.size) {
    throw new Error(`${path.basename(process.argv[1] || "")}: ${UNMADE.size} write replies no route makes:`
      + [...UNMADE].map((each) => `\n  ${each}`).join(""));
  }
});

/** A fetch stub that routes by URL substring and records every call. */
export class FakeServer {
  constructor() {
    this.calls = [];
    this.routes = [];
    this.imageRequests = [];
    /** The names each photo's named faces carry, {path: [name]}, as the test's library holds them (serverPeople). */
    this.faceNames = {};
  }

  /**
   * Reply with `body` (JSON-encoded) for any URL containing `match` (a string), or that `match` (a RegExp) matches, or
   * for which `match` (a function of the URL and the request's body, parsed: SAVE) is true.
   *
   * `body` may be a function of the URL (and the request's body, parsed, and this server) returning the body or a promise of it, for a
   * reply that has to arrive later -- a scan still running while someone types -- or one with a status of its own
   * (`answer`).
   */
  on(match, body, { status = 200, headers = {} } = {}) {
    this.routes.push({ match, body, status, headers });
    return this;
  }

  /** Like on(), ahead of every route there is: for a test that answers a longer path than one a page set up. */
  first(match, body, { status = 200, headers = {} } = {}) {
    this.routes.unshift({ match, body, status, headers });
    return this;
  }

  urls() {
    return this.calls.map((c) => c.url);
  }

  /** URLs whose path begins with the given prefix, e.g. "/ridge-track/api/". */
  urlsStartingWith(prefix) {
    return this.urls().filter((u) => u.startsWith(prefix));
  }

  lastBody(match) {
    for (let i = this.calls.length - 1; i >= 0; i--) {
      if (this.calls[i].url.includes(match)) return this.calls[i].body;
    }
    return undefined;
  }

  install(window) {
    const self = this;
    window.fetch = function (input, init) {
      const url = typeof input === "string" ? input : String(input && input.url);
      let body;
      if (init && init.body) {
        try {
          body = JSON.parse(init.body);
        } catch {
          body = init.body;
        }
      }
      const method = (init && init.method) || "GET";
      self.calls.push({ url, method, body });

      // Match on the path regardless of a leading slash: the apps issue both
      // absolute ("/api/x") and relative ("api/x") URLs, and a relative one would
      // otherwise fall through to the default empty reply.
      // A function route (SAVE) is of the request's body too, and is tried first.
      const route = self.routes.find((r) => typeof r.match === "function" && r.match(url, body))
        || self.routes.find((r) => (typeof r.match === "string"
          ? url.includes(r.match) || url.includes(r.match.replace(/^\//, ""))
          : r.match instanceof RegExp && r.match.test(url)))
        || (url.includes("api/rules") ? { body: PUBLISHED_RULES, status: 200 } : undefined)
        // Who is asking (GET /api/me, web/common/me.js): this PC, which may do everything, unless a test answers it.
        || (/\/api\/me(\?|$)/.test(url) ? { body: { success: true, this_pc: true, role: "admin", can: ["view", "contribute", "admin", "this-pc"] }, status: 200 } : undefined)
        // What waits for an admin (the rail's Admin, web/common/rail.js): nothing, unless a test answers it.
        || (/\/api\/activity\/attention$/.test(url) ? { body: { success: true, items: [], count: 0, stale: [] }, status: 200 } : undefined)
        || (/api\/today\?/.test(url) ? { body: structuredClone(NOTHING_TODAY), status: 200 } : undefined)
        // The selection panel's Collections (collections-add.js): a person with none, unless a test answers it.
        || (/\/api\/collections(\?|$)/.test(url) ? { body: { success: true, collections: [], shared: [] }, status: 200 } : undefined)
        // Which cards are hearted (favorite.js): none, unless a test answers it.
        || (/\/api\/collections\/favorites\?/.test(url) ? { body: { success: true, hearted: [] }, status: 200 } : undefined)
        // What TagPup's bin keeps (Settings' Deleted photos group, settings-deleted.js): nothing, unless a test answers it.
        || (/\/api\/deleted$/.test(url) ? { body: { success: true, files: [], count: 0, bytes: 0, cut: false, away: [], seen: "" }, status: 200 } : undefined);
      const headers = (route && route.headers) || {};
      const reply = (sent) => {
        const { status, body: payload } = sent && sent[ANSWER] ? sent[ANSWER] : { status: route ? route.status : 200, body: sent };
        const unmade = route && unmadeReply(url, method, body, status, payload);
        if (unmade) UNMADE.add(unmade);
        return {
          ok: status >= 200 && status < 300,
          status,
          headers: { get: (name) => headers[name] ?? null },
          clone: () => reply(sent),
          json: () => Promise.resolve(payload),
          text: () => Promise.resolve(JSON.stringify(payload)),
        };
      };
      const answer = route && typeof route.body === "function"
        ? Promise.resolve(route.body(url, body, self)).then(reply)
        : Promise.resolve(reply(route ? route.body : []));
      // An aborted request rejects with AbortError, as a browser's does. Ignoring the
      // signal hid every bug where one request cancelled another's.
      const signal = init && init.signal;
      if (!signal) return answer;
      const aborted = () => new window.DOMException("The operation was aborted.", "AbortError");
      if (signal.aborted) return Promise.reject(aborted());
      return new Promise((resolve, reject) => {
        signal.addEventListener("abort", () => reject(aborted()), { once: true });
        answer.then(resolve, reject);
      });
    };
    return this;
  }
}

/** The real server when tests/page_server.py started it ({tagpup: url}); none under a plain `node --test`. */
export const REAL = process.env.TAGPUP_PAGE_SERVERS ? JSON.parse(process.env.TAGPUP_PAGE_SERVERS) : null;

/**
 * The real app in a FakeServer's place (contract table, rows 12 and 22): the page's `fetch` goes to the server at `base`; a
 * reply is read whole before the page sees it, status and headers kept (a 4xx keeps its JSON, a 503 its X-TagPup-Updating).
 */
export class RealServer extends FakeServer {
  constructor(base) {
    super();
    this.base = base;
    this.waiting = [];
    this.replied = [];   // the URLs answered whole
    this.inFlight = 0;   // requests sent and not answered yet
  }

  /**
   * Resolves once the page has no request out and its replies' renders have run: what a test's end waits for before its
   * window is closed. A reply landing on a closed window drew into a document that was gone ("generated asynchronous
   * activity after the test ended ... reading 'createElement'", #2598). At most `seconds`, so a page that never settles
   * cannot hold the run.
   */
  async quiet(window, seconds = 10) {
    const deadline = Date.now() + seconds * 1000;
    while (Date.now() < deadline) {
      await flush(window, 4);
      if (this.inFlight === 0) {
        await flush(window, 4);
        if (this.inFlight === 0) return;
      }
      await Promise.race([this.nextReply(), new Promise((resolve) => setTimeout(resolve, 200))]);
    }
  }

  nextReply() {
    return new Promise((resolve) => this.waiting.push(resolve));
  }

  install(window) {
    window.fetch = async (input, init = {}) => {
      const url = typeof input === "string" ? input : String(input.url);
      const body = typeof init.body === "string" && /^[\[{]/.test(init.body) ? JSON.parse(init.body) : init.body;
      this.calls.push({ url, method: init.method || "GET", body });
      this.inFlight += 1;
      const target = new URL(url, "http://page/");
      const abort = new AbortController();
      if (init.signal) init.signal.addEventListener("abort", () => abort.abort(), { once: true });
      try {
        const sent = await fetch(this.base + target.pathname + target.search, { ...init, signal: abort.signal });
        this.replied.push(url);
        return new Response([204, 304].includes(sent.status) ? null : await sent.arrayBuffer(), { status: sent.status, headers: sent.headers });
      } catch (error) {
        if (init.signal && init.signal.aborted) throw new window.DOMException("The operation was aborted.", "AbortError");
        throw error;
      } finally {
        this.inFlight -= 1;
        this.waiting.splice(0).forEach((resolve) => resolve());
      }
    };
    return this;
  }
}

/**
 * The match of the people reads alone -- /api/people and /api/people?include_hidden=1 -- not of /api/people-with-counts,
 * /api/people-faces and the rest, which the text "/api/people" is the start of.
 */
export const PEOPLE_ROUTE = /\/api\/people(\?|$)/;

/**
 * The people /api/people?include_hidden=1 answers for the tree `nodes` (as /api/taxonomy/tree sends it), as
 * tagpup.store.person_ids.People.read makes them: each node marked as holding faces with no node under it, but an
 * empty People (where a new library files people), as {id, name, tag}. A page told of a tree with people and of no
 * records holds a shape no server sends (docs/findings.md, #1358).
 */
export function peopleRecordsOf(nodes) {
  const parents = new Set(nodes.map((node) => node.parent_id));
  return nodes
    .filter((node) => node.has_face === 1 && !parents.has(node.id) && node.tag.toLowerCase() !== "people")
    .map((node) => ({ id: node.id, name: node.name, tag: node.tag }));
}

/** A library of the test's own, made by the Python seed `seed`: `{library, server, url, ...what the seed says}` to load a page on. */
export async function realLibrary(seed, appName = "tagpup") {
  const facts = await (await fetch(`${REAL.tagpup}/__seed/${seed}`)).json();
  const page = appName === "faces" ? "faces/" : "";
  return { ...facts, server: new RealServer(REAL.tagpup), url: `http://localhost:8090/${facts.library}/${page}` };
}

/** The real timers, taken before any test mocks them: a test's clock must not stop a deadline (`until` gives up after
 *  real seconds, not mocked ones, or a condition that never comes true would hang the file instead of failing). */
const REAL_SET_TIMEOUT = globalThis.setTimeout;
const REAL_CLEAR_TIMEOUT = globalThis.clearTimeout;

/** Wait on replies, not on time, until `done()` holds; after `seconds` it fails saying what it waited for (`what`, or a function of it). */
export async function until(ctx, done, what, seconds = 30) {
  let timer;
  const gaveUp = new Promise((_, reject) => {
    timer = REAL_SET_TIMEOUT(() => reject(new Error(`gave up waiting for ${typeof what === "function" ? what() : what}`)), seconds * 1000);
  });
  gaveUp.catch(() => {});
  try {
    for (;;) {
      await flush(ctx.window, 2);
      if (done()) return;
      await Promise.race([ctx.server.nextReply(), gaveUp]);
    }
  } finally {
    REAL_CLEAR_TIMEOUT(timer);
  }
}

/** Windows still open, so a failing test cannot leave timers running forever; each with the server its page talks to. */
const openWindows = new Map();

function closeWindow(window) {
  try {
    window.close();
  } catch {
    /* already closed */
  }
}

/** Close a window; one on a real server once its page has no request out (RealServer.quiet), so no reply lands on it closed. */
function closeSettled(window, server) {
  if (!server || typeof server.quiet !== "function") {
    closeWindow(window);
    return Promise.resolve();
  }
  return server.quiet(window).then(() => closeWindow(window), () => closeWindow(window));
}

/** The page left for another tab of the browser, and looked at again. */
export async function lookAway(window) {
  for (const seen of ["hidden", "visible"]) {
    Object.defineProperty(window.document, "visibilityState", { value: seen, configurable: true });
    window.document.dispatchEvent(new window.Event("visibilitychange"));
  }
  await flush(window, 8);
}

/**
 * Close every open jsdom window, stopping its polling timers. A window on a fake server is closed at once; one on the real
 * server when its replies are in: `afterEach(() => closeAllApps())` returns the promise, which the runner waits for.
 */
export function closeAllApps() {
  const closing = [...openWindows].map(([window, server]) => closeSettled(window, server));
  openWindows.clear();
  return Promise.all(closing);
}

/**
 * Load an app into jsdom and run it.
 *
 * Pass the test context as `t` so the window is closed when the test ends. The apps
 * poll on intervals, and an open window keeps node's event loop alive -- without this
 * the test run hangs instead of finishing.
 *
 * `before(window)` runs once the window exists and before the app does: where a test
 * puts what the browser remembers (localStorage) from an earlier visit.
 *
 * `cookieJar` is the browser's cookies (jsdom's CookieJar, by host and path, never by port): two pages given one jar
 * are two tabs of one browser. The page's theme script (THEME_SCRIPT) runs first where its head holds it, as the
 * browser runs it; the phone's page holds none (#3896).
 *
 * @param {"tagpup"|"faces"|"activity"|"workbench"|"phone"} appName
 * @param {{url?: string, server?: FakeServer, t?: object, before?: function, cookieJar?: CookieJar}} options
 */
export async function loadApp(appName, { url, server = new FakeServer(), t, before, cookieJar } = {}) {
  const app = PAGES[appName];
  if (!app) throw new Error(`unknown app: ${appName}`);

  const appDir = path.join(REPO_ROOT, app.dir);
  const html = fs.readFileSync(path.join(appDir, htmlOf(app)), "utf8");
  const script = appScript(appName, app, appDir);

  // Silence expected console noise from the app; surface real jsdom errors.
  const virtualConsole = new VirtualConsole();
  const consoleErrors = [];
  virtualConsole.on("jsdomError", (e) => consoleErrors.push(e));
  virtualConsole.on("error", (...args) => consoleErrors.push(args.join(" ")));

  const dom = new JSDOM(html, {
    url: url || `http://localhost:8090/${app.page || app.defaultDb}/${app.html || ""}`,
    runScripts: "outside-only",
    pretendToBeVisual: true,
    virtualConsole,
    cookieJar: cookieJar || new CookieJar(),
  });

  const { window } = dom;

  // jsdom does not implement CSS.escape, and the apps use it to build attribute
  // selectors. Without it selectPhoto throws before it can open the details panel,
  // which looks like an application bug and is purely an environment gap.
  if (!window.CSS) window.CSS = {};
  if (typeof window.CSS.escape !== "function") {
    // Enough of the spec for building attribute selectors: backslash-escape
    // every character that is not a safe identifier character. Non-ASCII is
    // left alone, as the real CSS.escape does.
    window.CSS.escape = (value) =>
      String(value).replace(/[^\w\u00A0-\uFFFF-]/g, (ch) => "\\" + ch);
  }

  // jsdom has no scrollIntoView, and both apps call it after moving the selection.
  // Unshimmed it throws, and where that call sits inside a promise chain the rejection
  // is caught by an outer .catch and surfaces as "Error loading people" -- an
  // environment gap wearing the costume of an application bug.
  if (typeof window.Element.prototype.scrollIntoView !== "function") {
    window.Element.prototype.scrollIntoView = function () {};
  }

  // jsdom has no document.fonts: a page whose fonts are in, as they are once a page has been opened before; a test of
  // fonts arriving late gives its own in `before`.
  if (!window.document.fonts) {
    Object.defineProperty(window.document, "fonts", { value: { status: "loaded", ready: Promise.resolve() }, configurable: true });
  }

  // jsdom has no matchMedia, and Today asks it whether the device wants reduced motion: no media query matches, as on a
  // phone that asks for nothing; a test of Calm gives its own in `before`.
  if (typeof window.matchMedia !== "function") window.matchMedia = (query) => ({ matches: false, media: query });

  // jsdom has no IntersectionObserver, and the phone's Browse watches its rows' covers with one. Nothing is reported
  // near the screen until a test says so (`intersect`), as jsdom lays nothing out.
  if (typeof window.IntersectionObserver !== "function") {
    const observers = new Set();
    OBSERVERS.set(window, observers);
    window.IntersectionObserver = class {
      constructor(callback, options = {}) {
        this.callback = callback;
        this.rootMargin = options.rootMargin || "0px";
        this.targets = new Set();
        observers.add(this);
      }

      observe(target) {
        this.targets.add(target);
      }

      unobserve(target) {
        this.targets.delete(target);
      }

      disconnect() {
        this.targets.clear();
      }

      takeRecords() {
        return [];
      }
    };
  }

  openWindows.set(window, server);
  if (t && typeof t.after === "function") {
    t.after(() => {
      const open = openWindows.delete(window);
      return open ? closeSettled(window, server) : undefined;
    });
  }
  server.install(window);
  if (clockIsTheTests) dateOnTheTestsClock(window);
  if (before) before(window);

  // Record image loads instead of attempting them, and keep the src rewriting
  // interceptor observable.
  Object.defineProperty(window.HTMLImageElement.prototype, "loading", {
    set() {},
    get() {
      return "lazy";
    },
    configurable: true,
  });

  // Every desktop page's head starts with the theme's (tests/test_the_pages_wear_one_theme.py); TagPup's, the phone's after it.
  for (const early of EARLY_SCRIPTS) {
    if (html.includes(`<script src="${early}"></script>`)) {
      window.eval(fs.readFileSync(path.join(COMMON_DIR, path.basename(early)), "utf8"));
    }
  }

  // Evaluate the app before the document finishes parsing when possible, so its
  // DOMContentLoaded listener runs exactly once -- dispatching a second event by
  // hand would initialise the app twice and double every listener. A browser runs a
  // page's modules at the same moment: after parsing, before DOMContentLoaded.
  if (window.document.readyState === "loading") {
    window.eval(script);
    await new Promise((resolve) =>
      window.document.addEventListener("DOMContentLoaded", resolve, { once: true })
    );
  } else {
    window.eval(script);
    window.document.dispatchEvent(
      new window.Event("DOMContentLoaded", { bubbles: true, cancelable: false })
    );
  }

  await flush(window);

  return { dom, window, document: window.document, server, consoleErrors };
}

/** The fake IntersectionObservers of each window (loadApp), for `intersect` and `observed`. */
const OBSERVERS = new WeakMap();

/** The elements the page's IntersectionObservers watch now. */
export function observed(window) {
  return [...(OBSERVERS.get(window) || [])].flatMap((observer) => [...observer.targets]);
}

/**
 * `elements` came near the screen (`near`), or left it: each of the page's IntersectionObservers watching one of them is
 * told, in one call as a browser batches a frame's, and what it started settles. An element no observer watches is not
 * reported, as a browser reports none.
 */
export async function intersect(window, elements, near = true) {
  for (const observer of OBSERVERS.get(window) || []) {
    const entries = [...elements].filter((target) => observer.targets.has(target))
      .map((target) => ({ target, isIntersecting: near, intersectionRatio: near ? 1 : 0 }));
    if (entries.length) observer.callback(entries, observer);
  }
  await flush(window);
}

/**
 * Let pending promise callbacks and timers settle: `times` steps, each FLUSH_STEP_MS of real time on an event loop that
 * keeps turning, so the page's replies' promises run and each of its timers that is due by then fires (a page's
 * setTimeout(fn, 0) is due after 1 ms). A step is not node's setTimeout(0): on Windows that sleeps a whole timer tick,
 * 15.6 ms, and the page tests' flushes slept about a third of the page tier's time (work row #3375, cut 7).
 */
/** TagPup's Ctrl+Z, as the page hears it (navigation.js): the header has no Undo button (owner, 2026-12-11). */
export function pressCtrlZ(ctx) {
  ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "z", ctrlKey: true, bubbles: true, cancelable: true }));
}

/** Whether TagPup's Ctrl+Z would take a write back now: undo.js's record, held, not refused and not being undone. */
export function undoOffered(ctx) {
  const record = pageExports(ctx.window, "web/tagpup/state.js").state.lastUndoable;
  return Boolean(record && !record.why && !record.asked);
}

export async function flush(window, times = 3) {
  for (let i = 0; i < times; i++) await (clockIsTheTests ? tickBy(FLUSH_STEP_MS) : turnFor(FLUSH_STEP_MS));
}

/** How long one step of `flush` lets the page run: past the 1 ms a zero-delay timer waits. */
export const FLUSH_STEP_MS = 2;

/** Resolves after `ms` of real time, the event loop turning meanwhile (setImmediate: no OS timer, so no 15.6 ms tick). */
function turnFor(ms) {
  const end = performance.now() + ms;
  return new Promise((resolve) => {
    const turn = () => (performance.now() >= end ? resolve() : setImmediate(turn));
    setImmediate(turn);
  });
}

/** Whether the test holds the clock (testClock): flush and advance move it themselves. */
let clockIsTheTests = false;
/** The real time the test took the clock at, and how far it has moved it since, in ms: the page's Date.now(). */
let clockStarted = 0;
let clockMoved = 0;

/** The page's Date reads the test's clock: Date.now() and new Date() are when the test took it plus how far it moved. */
function dateOnTheTestsClock(window) {
  const PageDate = window.Date;
  window.Date = class extends PageDate {
    constructor(...given) {
      if (given.length) super(...given);
      else super(clockStarted + clockMoved);
    }

    static now() {
      return clockStarted + clockMoved;
    }
  };
}

/**
 * The page's clock is the test's from here to the test's end (node:test's mock timers: the page's setTimeout and
 * setInterval, and jsdom's animation frames, which run on an interval): time passes only when the test says so, through
 * `advance` and `flush`. Call it before loadApp: a timer set before stays on the real clock. Nothing runs by itself, so a
 * check that a debounce or the 5 s undo has NOT fired yet holds however busy the machine is, and costs no real time.
 * The page's Date follows it too (the grid asks for a card's picture once it has been in view 120 ms by Date.now); the
 * test's own Date keeps real time. A test's own node timers are on it as well: a reply that waits on node's setTimeout
 * waits for `advance`. A second page in the test is on the same clock.
 */
export function testClock(t) {
  if (clockIsTheTests) return;
  mock.timers.enable({ apis: ["setTimeout", "setInterval"] });
  clockIsTheTests = true;
  clockStarted = Date.now();
  clockMoved = 0;
  t.after(async () => {
    await closeAllApps();   // the page's timers cleared on the test's clock, before it goes
    mock.timers.reset();
    clockIsTheTests = false;
  });
}

/**
 * The page's timers of the next `ms` run, and what each started settles, as on a browser: on the test's clock (testClock)
 * one millisecond at a time, the loop turning after each, so a reply that lands between two timers is seen by the second.
 * Only on the test's clock: a test that has not taken it is told so, rather than waiting real time (work row #3375).
 */
export async function advance(window, ms) {
  holdsTheClock("advance");
  await tickBy(ms);
}

/** The next animation frame has run: one of jsdom's frames (1000/60 ms) on the test's clock. */
export async function frame(window) {
  holdsTheClock("frame");
  let ran = false;
  window.requestAnimationFrame(() => {
    ran = true;
  });
  for (let ms = 0; !ran && ms < 100; ms++) await tickBy(1);
  if (!ran) throw new Error("no animation frame in 100 ms of the test's clock");
}

/** `what` moves the test's clock: a test that calls it takes the clock first (beforeEach((t) => testClock(t))). */
function holdsTheClock(what) {
  if (!clockIsTheTests) throw new Error(`${what} moves the test's clock: take it first, beforeEach((t) => testClock(t))`);
}

/** The test's clock moves on `ms`, a millisecond at a time, the event loop turning after each (setImmediate: not mocked). */
async function tickBy(ms) {
  for (let i = 0; i < ms; i++) {
    mock.timers.tick(1);
    clockMoved += 1;
    await new Promise((resolve) => setImmediate(resolve));
  }
}

/** Fire a click, optionally with modifiers, the way a browser would. */
export function click(window, element, { shiftKey = false, ctrlKey = false, metaKey = false } = {}) {
  const event = new window.MouseEvent("click", {
    bubbles: true,
    cancelable: true,
    shiftKey,
    ctrlKey,
    metaKey,
  });
  element.dispatchEvent(event);
  return event;
}

/**
 * Answer the page's own questions (web/common/dialog.js askOwner, tellOwner, askName) as the owner would, each as it opens, from the
 * buttons and the field the owner has.
 * `answer` (read at each question, so a test may change `answers.answer` between two) is `true` (the primary: OK, the
 * focused choice), `false` or `null` (cancel: the button of the cancel value), a choice's value (askOwner), a name typed
 * (askName), or a function given the question ({ kind: "ask"|"say"|"name", title, text, choices: [[value, words]] })
 * returning one of those, or LEAVE_OPEN for the test to answer by hand. A sentence (tellOwner) is answered OK whatever it is told. The
 * question also gives its `message` (its title and words, a blank line between) and `person` ("Which person?",
 * web/common/person-choice.js). Returns { asked, answer, stop }: `asked` the questions, in the order they opened, each with its `answered`.
 */
export const LEAVE_OPEN = Symbol("left open for the test");

export function answerDialogs(ctx, answer) {
  const { window, document } = ctx;
  const answers = { asked: [], answer, stop: () => observer.disconnect() };
  const seen = new WeakSet();
  const reply = (overlay) => {
    if (!overlay.isConnected || seen.has(overlay)) return;
    seen.add(overlay);
    const kind = overlay.dataset.question;
    const buttons = [...overlay.querySelectorAll(".modal-footer button")];
    const question = {
      kind,
      title: overlay.querySelector(".modal-header h2")?.textContent ?? "",
      text: overlay.querySelector(".page-question-text")?.textContent ?? "",
      choices: buttons.filter((b) => b.dataset.choice !== undefined).map((b) => [b.dataset.choice, b.textContent]),
      person: overlay.classList.contains("person-choice"),
      // A checklist's boxes (collections-calls.js collectionsAsked): [value, words, ticked, held], and a tick as a click.
      checks: [...overlay.querySelectorAll("input[type=checkbox]")].map((box) =>
        [box.value, box.closest("label")?.querySelector("span")?.textContent ?? "", box.checked, box.disabled]),
      tick: (value) => click(window, overlay.querySelector(`input[type=checkbox][value="${value}"]`)),
    };
    question.message = [question.title, question.text].filter(Boolean).join("\n\n");
    const said = typeof answers.answer === "function" ? answers.answer(question) : answers.answer;
    answers.asked.push({ ...question, answered: said });
    if (said === LEAVE_OPEN) return;
    const primary = overlay.querySelector(".btn-primary");
    if (kind === "say" || said === true) {
      click(window, primary);
    } else if (said === false || said === null || said === undefined) {
      const cancel = overlay.querySelector(".btn-cancel");
      if (!cancel) throw new Error(`answerDialogs: "${question.title || question.text}" offers no button of its cancel value`);
      click(window, cancel);
    } else if (kind === "name") {
      const field = overlay.querySelector("input");
      field.value = String(said);
      field.dispatchEvent(new window.Event("input", { bubbles: true }));
      click(window, primary);
    } else {
      const chosen = buttons.find((b) => b.dataset.choice === String(said));
      if (!chosen) throw new Error(`answerDialogs: "${question.title || question.text}" offers no ${said}: ${JSON.stringify(question.choices)}`);
      click(window, chosen);
    }
  };
  const observer = new window.MutationObserver((records) => {
    for (const record of records) {
      for (const node of record.addedNodes) if (node.nodeType === 1 && node.matches(".page-question")) reply(node);
    }
  });
  observer.observe(document.body, { childList: true });
  document.querySelectorAll(".page-question").forEach(reply);
  return answers;
}

/**
 * Choose `text` (a library's name, or "New library...") from the header's library pill (web/common/chrome.js), as a
 * click does: the list opened, read, and the row clicked. `listed`, when given, is what /api/databases answers, for a
 * page whose fake server does not list the libraries.
 */
export async function fromThePill(ctx, text, listed = null) {
  if (listed) ctx.server.first("/api/databases", { databases: listed });
  const button = ctx.document.querySelector("#chrome .chrome-pill-button");
  if (button.getAttribute("aria-expanded") !== "true") click(ctx.window, button);
  await flush(ctx.window, 4);
  const row = [...ctx.document.querySelectorAll("#chrome-libraries [role=option]")].find((li) => li.textContent === text);
  if (!row) throw new Error(`the pill does not list ${text}`);
  click(ctx.window, row);
  await flush(ctx.window, 4);
}

/** A photo record in the shape /api/folder/scan returns. */
/** A record's `writes` as tagpup.services.photos.page_record gives it (field_values.writes): a photo's, and a clip's. */
export const PHOTO_WRITES = ["tags", "title", "date", "rotate", "name", "caption"];
export const CLIP_WRITES = ["tags", "title", "name", "date"];

export function photoRecord(overrides = {}) {
  const filename = overrides.filename || "IMG_0001.jpg";
  return {
    path: `D:\\Library\\2020\\${filename}`,
    filename,
    tags: [],
    people: [],
    title: "",
    caption: "",
    mtime: 1600000000,
    size: 1024,
    year: "2020",
    raw_metadata: {},
    writes: PHOTO_WRITES,
    ...overrides,
  };
}

/**
 * A folder's scan as the real route sends it (GET /api/folder/scan, its records in the route's order; fixtures/
 * scan_replies.json, written by tests/test_folder_scan_follows_the_library.py AFolderScanFromThePage): `folder`, two
 * photos dated (IMG_0002.jpg 10:00, IMG_0001.jpg 10:20, on 2020:06:01) and IMG_0003.jpg holding no Date Taken, its file
 * time 1600000000, after them; each size 1, its folder FOLDER.
 */
export const SCAN_REPLIES = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "scan_replies.json"), "utf8"));

/**
 * The `order` of `example`, a record of SCAN_REPLIES, with `real`, what the server made it of, put back as `wanted`.
 * Throws when the order no longer holds what it was made of: the server's key is then not one a test can make from a
 * date or a file time, and the tests say so rather than sort by a key the server never sends.
 */
function respelled(example, real, wanted) {
  if (!example.order.includes(real)) {
    throw new Error(`scan_replies.json: ${example.filename}'s order ${JSON.stringify(example.order)} does not hold ${real}`);
  }
  return example.order.replace(real, wanted);
}

/**
 * The `order` the server gives a photo taken at `taken` (as the server spells a Date Taken; null for none) whose file
 * time is `mtime` (tagpup.core.dates taken_sort_key: what a scan's record carries, and a write's reply of a photo it
 * dated), spelled as the real scan spelled its dated record and its undated one (SCAN_REPLIES.folder). An undated photo's
 * file time is a whole second, as the scan's is.
 */
export function orderOf(taken, mtime) {
  const records = SCAN_REPLIES.folder.reply;
  if (taken !== null && taken !== undefined) {
    const dated = records.find((record) => record.taken !== null);
    return respelled(dated, dated.taken, taken);
  }
  if (!Number.isInteger(mtime)) throw new Error(`orderOf: an undated photo's file time a whole second, as the scan's, not ${mtime}`);
  const undated = records.find((record) => record.taken === null);
  return respelled(undated, String(undated.mtime), String(mtime));
}

/** `record` (photoRecord's, a clip's) as a scan's reply gives it: with the `order` the server gives it (orderOf). */
export function scanned(record) {
  return { ...record, order: orderOf(record.taken ?? null, record.mtime) };
}

/**
 * The covers of browse rows as the real route sends them (GET /api/library/covers; fixtures/covers_replies.json, written
 * by tests/test_library_covers.py): `folders`, a row whose source holds a photo (`found`) and one whose holds none
 * (`none`). The tests answer from these two, never a cover spelled by hand.
 */
export const COVERS_REPLIES = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "covers_replies.json"), "utf8"));

/** The rows a covers request names (its `rows`, as the page sent them). */
export function coverRowsOf(url) {
  return JSON.parse(new URL(url, "http://page/").searchParams.get("rows"));
}

/**
 * The route's reply to the covers request `url`: each row asked, in the order asked, with the cover `photoOf(row)` names
 * (a photo id, as the route's `found` row, its thumbnail's address respelled for it), or none (null, as `none`).
 */
export function coveredAs(url, photoOf = () => null) {
  const { reply } = COVERS_REPLIES.folders;
  const [found, none] = reply.covers;
  if (!found.thumb.includes(`id=${found.photo}&`)) throw new Error(`covers_replies.json: ${found.thumb} does not name id=${found.photo}`);
  return {
    ...reply,
    section: new URL(url, "http://page/").searchParams.get("section"),
    covers: coverRowsOf(url).map((row) => {
      const photo = photoOf(row);
      if (photo === null) return { ...none, id: row.id };
      return { ...found, id: row.id, photo, thumb: found.thumb.replace(`id=${found.photo}&`, `id=${photo}&`) };
    }),
  };
}

/**
 * Open a folder from the disk, as a click on a folder of the Folders tab the library holds nothing in does, and a `?path=`
 * address: through the page's one door for it (web/tagpup/folder.js openFolder; the path box went with Organize, cut 1-4 of
 * docs/plans/workbench-cut-1-tree-lists-the-disk.md). On Home (TagPup opens on it, its sidebar hidden) the rail's Browse is
 * pressed first, as the user does to reach the tree. A test of the click itself clicks the row
 * (scenario-opening-folders-on-disk-in-the-folders-tab.test.mjs). Routed through here so the next change to that mechanism is
 * one edit, not eighty.
 */
export async function openFolder(ctx, folderPath, { settle = 6 } = {}) {
  const home = ctx.document.getElementById("today-page");
  if (home && !home.hidden) {
    click(ctx.window, ctx.document.querySelector('.rail [data-rail="browse"]'));
    await flush(ctx.window);
  }
  pageExports(ctx.window, "web/tagpup/folder.js").openFolder(folderPath);
  await flush(ctx.window, settle);
  return ctx;
}
