/**
 * No page asks with the browser's own dialogs: every question is TagPup's (web/common/dialog.js askOwner, tellOwner, askName).
 *
 * A native confirm, alert or prompt holds every key and every timer of the page while it is open, wears the browser's
 * look and not the theme's, and cannot be told from a site's own (docs/plans/workbench-cut-5-inspector-and-dialogs.md,
 * Decided 3). Every shipped source under web/ is read, its comments and quoted words left out (`codeOf`, the harness's
 * reading of a module), and none may call `confirm(`, `alert(` or `prompt(`, bare or through `window.` (cut 5 took the
 * 112 calls of 2026-12-08 to none, file by file).
 *
 * Left native on purpose, and not counted: the `beforeunload` handlers, which set `event.returnValue` for the browser's
 * own question about leaving (a page's dialog cannot be shown then); no call is made.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT, codeOf } from "./harness.mjs";

const WEB = path.join(REPO_ROOT, "web");

/** A call of the browser's own dialog: bare, or through the window by any of its names; never a method of another. */
const NATIVE = /(?<![\w$.])(?:(?:window|globalThis|self)\.)?(confirm|alert|prompt)\s*\(/g;

/** The native calls in a source's code: its comments and its quoted words left out (an html page's, its comments). */
function nativeCalls(source, name = "a.js") {
  const code = name.endsWith(".html") ? source.replace(/<!--[\s\S]*?-->/g, " ") : codeOf(source);
  return [...code.matchAll(NATIVE)].map((match) => match[1]);
}

/** Every shipped source under web/: the pages' modules and their html, by path under web/, sorted. */
function shippedSources() {
  const found = [];
  const walk = (folder) => {
    for (const entry of fs.readdirSync(folder, { withFileTypes: true })) {
      const full = path.join(folder, entry.name);
      if (entry.isDirectory()) {
        if (entry.name !== "node_modules") walk(full);
      } else if (/\.(js|mjs|html)$/.test(entry.name)) {
        found.push(path.relative(WEB, full).split(path.sep).join("/"));
      }
    }
  };
  walk(WEB);
  return found.sort();
}

/** The files that call one, each with what it calls. */
function callers(counts) {
  return Object.entries(counts).filter(([, calls]) => calls.length).map(([name, calls]) => `${name}: ${calls.join(", ")}`);
}

function countsToday() {
  const counts = {};
  for (const name of shippedSources()) counts[name] = nativeCalls(fs.readFileSync(path.join(WEB, name), "utf8"), name);
  return counts;
}

test("no shipped file calls the browser's own confirm, alert or prompt", () => {
  assert.deepEqual(callers(countsToday()), [],
    "a page asks with the browser's own dialog: askOwner, tellOwner or askName (web/common/dialog.js) instead");
});

test("a call in any file fails, a new file included; a word in a comment or a string, or another's method, does not", () => {
  const added = { ...countsToday() };
  added["common/new-module.js"] = nativeCalls("export function go() { if (!window.confirm('Go?')) return; }");
  assert.deepEqual(callers(added), ["common/new-module.js: confirm"]);

  assert.deepEqual(nativeCalls("alert(a); window.prompt('Name?', b); globalThis.confirm (c); self.alert(d);"),
    ["alert", "prompt", "confirm", "alert"]);
  assert.deepEqual(nativeCalls([
    "// a native confirm() asked here once",
    "/* alert(x) */",
    "const words = 'press confirm(', more = `then alert(${n}) it`;",
    "api.confirm(x); question.prompt(y); askConfirm(z); confirmSentence(w);",
    "window.addEventListener('beforeunload', (event) => { event.returnValue = ''; });",
  ].join("\n")), []);
  assert.deepEqual(nativeCalls("<!-- A native confirm() cannot carry the checkbox -->\n<button onclick=\"alert(1)\">", "page.html"),
    ["alert"]);
});
