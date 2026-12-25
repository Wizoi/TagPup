/**
 * The pages show the library's text as text, never as markup.
 *
 * Tag names, people's names, captions and paths come from the photo files, written by
 * other programs. Written into innerHTML, one holding "<" is an element or a script and
 * one holding a quote breaks the attribute it is in; TagPup's placement question did
 * exactly that with the typed tag and every tag path it offered. web/common/dom.js
 * builds elements from text, and this fails a page module that writes anything but a
 * fixed string into innerHTML, outerHTML or insertAdjacentHTML. `innerHTML = ''` and a
 * string with nothing put into it are allowed: they carry no value.
 *
 * And no page says "door": a person reads "address" (DECISIONS 2026-12-25, #5840). The word stays a name in the code; the
 * sentences the server gives a page are held to it by tests/test_rules_have_one_owner.py.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT, loadApp, FakeServer, photoRecord, flush, openFolder, closeAllApps } from "./harness.mjs";

afterEach(() => closeAllApps());

/** A string literal starting at `i`: its end, and whether a value is put into it. */
function literalAt(source, i) {
  const quote = source[i];
  if (!`'"\``.includes(quote)) return null;
  for (let j = i + 1; j < source.length; j++) {
    if (source[j] === "\\") { j++; continue; }
    if (quote === "`" && source[j] === "$" && source[j + 1] === "{") return { end: j, interpolated: true };
    if (source[j] === quote) return { end: j + 1, interpolated: false };
    if (quote !== "`" && source[j] === "\n") return null;
  }
  return null;
}

/** Does a fixed string stand alone at `i` -- nothing added to it, nothing chosen between? */
function fixedStringAt(source, i, closers) {
  const literal = literalAt(source, i);
  if (!literal || literal.interpolated) return false;
  const rest = source.slice(literal.end).match(/^\s*(.)/s);
  return !rest || closers.includes(rest[1]);
}

/** Each write of a value into markup in `source`: [line, what was written]. */
export function markupWrites(source) {
  const found = [];
  const lineOf = (index) => source.slice(0, index).split("\n").length;
  for (const match of source.matchAll(/\.(innerHTML|outerHTML)\s*(\+?=)(?!=)\s*/g)) {
    const at = match.index + match[0].length;
    if (match[2] === "+=" || !fixedStringAt(source, at, ";,)}\n")) {
      found.push([lineOf(match.index), source.slice(match.index, at + 40).split("\n")[0]]);
    }
  }
  for (const match of source.matchAll(/\.insertAdjacentHTML\s*\(\s*/g)) {
    const first = literalAt(source, match.index + match[0].length);
    const comma = first && source.slice(first.end).match(/^\s*,\s*/);
    const second = comma ? first.end + comma[0].length : -1;
    if (!comma || !fixedStringAt(source, second, ")")) {
      found.push([lineOf(match.index), source.slice(match.index, match.index + 60).split("\n")[0]]);
    }
  }
  return found;
}

/** Every module the server serves the pages: the apps', and the doors' (a public link's, sign-in's) a stranger sees. */
function pageModules() {
  const files = [];
  for (const dir of ["web/common", "web/tagpup", "web/faces", "web/activity", "web/workbench", "web/share", "web/signin"]) {
    for (const name of fs.readdirSync(path.join(REPO_ROOT, dir))) {
      if (name.endsWith(".js")) files.push(path.join(REPO_ROOT, dir, name));
    }
  }
  return files;
}

describe("no page writes a value into markup", () => {
  test("the guard sees what it is for", () => {
    const allowed = [
      "el.innerHTML = '';",
      "el.innerHTML = \"\";",
      "el.innerHTML = '<b>Loading</b>';",
      "el.innerHTML = `<b>Loading</b>`;\n",
      "el.innerHTML = `\n  <div class=\"x\">fixed</div>\n`;",
      "el.insertAdjacentHTML('beforeend', '<hr>');",
      "const saved = el.innerHTML;",
      "if (el.innerHTML === '') go();",
    ];
    const refused = [
      "el.innerHTML = name;",
      "el.innerHTML = `<b>${name}</b>`;",
      "el.innerHTML = '<b>' + name + '</b>';",
      "el.innerHTML = cold ? '<b>a</b>' : '<b>b</b>';",
      "el.innerHTML += '<hr>';",
      "el.outerHTML = markup;",
      "el.insertAdjacentHTML('beforeend', markup);",
      "el.insertAdjacentHTML(where, '<hr>');",
      "el.innerHTML =\n    '<p>' + more;",
    ];
    for (const source of allowed) assert.deepEqual(markupWrites(source), [], source);
    for (const source of refused) assert.equal(markupWrites(source).length, 1, source);
  });

  test("in any module the pages load", () => {
    const writes = [];
    for (const file of pageModules()) {
      for (const [line, text] of markupWrites(fs.readFileSync(file, "utf8"))) {
        writes.push(`${path.relative(REPO_ROOT, file)}:${line}: ${text}`);
      }
    }
    assert.deepEqual(writes, [], "build the elements with web/common/dom.js");
  });
});

/** The text of each string of a module, a template's fixed parts each one: [index, text]. No comment, no regular expression. */
export function stringsOf(source) {
  const found = [];
  const open = [];   // the braces open inside each template's ${...}
  let before = "";   // what stands before a slash: a value, and it divides; else it opens a regular expression
  let i = 0;
  const fixedPart = (start) => {
    let end = start;
    while (end < source.length && source[end] !== "`" && !source.startsWith("${", end)) end += source[end] === "\\" ? 2 : 1;
    found.push([start, source.slice(start, end)]);
    if (source[end] === "`") { before = "x"; return end + 1; }
    open.push(0);
    before = "(";
    return end + 2;
  };
  while (i < source.length) {
    const char = source[i];
    if (source.startsWith("//", i)) {
      while (i < source.length && source[i] !== "\n") i++;
    } else if (source.startsWith("/*", i)) {
      i = source.indexOf("*/", i) + 2;
    } else if (char === "'" || char === '"') {
      let end = i + 1;
      while (source[end] !== char) end += source[end] === "\\" ? 2 : 1;
      found.push([i, source.slice(i + 1, end)]);
      before = "x";
      i = end + 1;
    } else if (char === "`") {
      i = fixedPart(i + 1);
    } else if (char === "}" && open.at(-1) === 0) {
      open.pop();
      i = fixedPart(i + 1);
    } else if (char === "/" && !/[\w$)\]]$|^$/.test(before.replace(/^(return|typeof|case)$/, "("))) {
      let end = i + 1;
      for (let inClass = false; inClass || source[end] !== "/"; end++) {
        if (source[end] === "\\") end++;
        else if (source[end] === "[") inClass = true;
        else if (source[end] === "]") inClass = false;
      }
      before = "x";
      i = end + 1;
    } else if (/[\w$]/.test(char)) {
      [before] = source.slice(i).match(/^[\w$]+/);
      i += before.length;
    } else {
      if (open.length && "{}".includes(char)) open[open.length - 1] += char === "{" ? 1 : -1;
      if (!/\s/.test(char)) before = char;
      i++;
    }
  }
  return found;
}

/** What a page's HTML shows or reads out: its text, and the attributes that are words. */
function textsOf(html) {
  const bare = html.replace(/<!--.*?-->/gs, "").replace(/<(script|style)\b.*?<\/\1>/gs, "");
  return [...bare.replace(/<[^>]*>/g, "\n").split("\n"),
    ...[...bare.matchAll(/\s(?:title|alt|aria-label|placeholder|content)="([^"]*)"/g)].map((match) => match[1])];
}

/** The names that hold the word and are no words of a page: keys, parts, ids, classes, hashes, a file, a route, a header. */
const DOOR_NAMES = new Set(["door", "doors", "doors-body", "signin-doors", "share-door", "./common/doors.js", "../common/doors.js",
  "/door", "X-Share-Door"]);
const DOOR_CLASS = /(^|\s)(door-(band|button|other|field|said|hint)|albums-band|phone-albums-band)(?=\s|$)/g;

/** What of `texts` says "door" to a person. */
const sayingDoor = (texts) => texts.filter((text) => !DOOR_NAMES.has(text) && /\bdoors?\b/i.test(text.replace(DOOR_CLASS, "")));

describe('a person reads "address", never "door"', () => {
  test("the guard reads the strings and the text a page draws, and nothing else", () => {
    const source = "// at the door\nconst a = 'door'; /* 'a door' */ const b = `the ${at ? `inner ${x}` : \"Any door\"} door`;\n"
      + "const c = n / 2 / m; said.replace(/a 'door' [/]/, 'Door');\ncall({ className: 'door-button wide' }, () => { go('Doors'); });";
    assert.deepEqual(sayingDoor(stringsOf(source).map(([, text]) => text)), ["Any door", " door", "Door", "Doors"]);
    assert.deepEqual(sayingDoor(textsOf('<!-- a door --><h2 class="door-band" id="doors">Doors <b title="this door">x</b></h2>')),
                     ["Doors ", "this door"]);
  });

  test("in any module and any page the server serves", () => {
    const said = [];
    for (const file of pageModules()) {
      said.push(...sayingDoor(stringsOf(fs.readFileSync(file, "utf8")).map(([, text]) => text))
        .map((text) => `${path.relative(REPO_ROOT, file)}: ${text}`));
    }
    const pages = fs.readdirSync(path.join(REPO_ROOT, "web"), { recursive: true }).filter((name) => name.endsWith(".html"));
    assert.ok(pages.length > 10, "the pages were not found");
    for (const name of pages) {
      said.push(...sayingDoor(textsOf(fs.readFileSync(path.join(REPO_ROOT, "web", name), "utf8"))).map((text) => `${name}: ${text}`));
    }
    assert.deepEqual(said, [], "a door's name is doorName's, web/common/doors.js");
  });

  test("an event kept as it was written reads in today's words, a name someone chose untouched", async () => {
    const { inTodaysWords } = await import("../../web/common/doors.js");
    assert.equal(inTodaysWords("door public"), "public address");
    assert.equal(inTodaysWords("the admin, at door public"), "the admin, at the public address");
    assert.equal(inTodaysWords("the admin, by password at door remote"), "the admin, by password at the private address");
    assert.equal(inTodaysWords("signed in at the public address"), "signed in at the public address");
  });
});

describe("TagPup's placement question shows the tag as typed", () => {
  test("a tag holding markup and quotes is text, and each place is offered as it is spelled", async (t) => {
    const roots = [
      { id: 1, tag: "People", name: "People", parent_id: null, has_face: 1 },
      { id: 2, tag: "Activity", name: "Activity", parent_id: null, has_face: 0 },
      { id: 3, tag: 'Kids "Club"', name: 'Kids "Club"', parent_id: null, has_face: 0 },
    ];
    const server = new FakeServer()
      .on("/api/tags", [])
      .on("/api/people", [])
      .on("/api/taxonomy/tree", roots)
      .on("/api/taxonomy/create", { success: true })
      .on("/api/databases", { databases: ["photo_index"] })
      .on("/api/folder/suggest-status", { status: "idle" })
      .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
      .on("/api/folder/scan", [photoRecord({ filename: "a.jpg" })])
      .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 });
    const ctx = await loadApp("tagpup", { t, server });
    await openFolder(ctx, "D:/Library/2020", { settle: 6 });
    ctx.document.querySelector("li[data-path]").click();
    await flush(ctx.window, 8);

    const input = ctx.document.getElementById("input-add-tag");
    input.value = 'Relay <img src="x"> team';
    input.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    await flush(ctx.window, 8);

    const modal = ctx.document.querySelector(".modal-overlay.active");
    assert.ok(modal, "the placement question did not open");
    assert.equal(modal.querySelector("img"), null, "the typed tag became an element");
    assert.match(modal.querySelector(".modal-body p").textContent, /"Relay <img src="x"> team" is new/);
    const offered = [...modal.querySelectorAll('input[name="placement-opt"]')].map((r) => r.value);
    assert.deepEqual(offered, ["Activity", 'Kids "Club"', "__new_root__"]);
    assert.equal(modal.querySelector('input[name="placement-opt"]:checked').value, "Activity");
    assert.equal(modal.querySelector(".modal-header h2").textContent, "Resolve New Tag");
  });
});
