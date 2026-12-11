// The pages' icons are one mechanism (docs/plans/workbench-first-slice.md, S4): every icon a <symbol> of
// web/common/icons/icons.svg, named in markup as common/icons/icons.svg#name and in a module by icon('name') or
// withIcon(element, 'name', text) (web/common/icons.js). No emoji is an icon: an emoji is drawn by the system's
// colour font, in its own colours, in neither theme, and differs from Windows to the phone. So under web/ no page or
// module spells an emoji (a character, or its escape in a string or an entity), every name used is a symbol, and the
// sprite spells no colour of its own (tests/test_no_colour_or_corner_outside_the_theme.py holds the stylesheets).
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "web");
const SPRITE = fs.readFileSync(path.join(WEB, "common", "icons", "icons.svg"), "utf8");

function pages() {
  const found = [];
  const walk = (folder) => {
    for (const entry of fs.readdirSync(folder, { withFileTypes: true })) {
      const where = path.join(folder, entry.name);
      if (entry.isDirectory()) walk(where);
      else if (/\.(?:js|html)$/.test(entry.name)) found.push(where);
    }
  };
  walk(WEB);
  return found;
}

const relative = (file) => path.relative(WEB, file).replaceAll(path.sep, "/");

/** Each character the text spells, escapes read: `\u{1F5D1}`, `⚙`, `&#x1F4C2;`, `&#9999;`. */
function characters(text) {
  const escaped = /\\u\{([0-9a-fA-F]+)\}|\\u([0-9a-fA-F]{4})|&#x([0-9a-fA-F]+);|&#(\d+);/g;
  const read = [...text.matchAll(escaped)].map((m) =>
    String.fromCodePoint(m[4] ? Number(m[4]) : parseInt(m[1] || m[2] || m[3], 16)));
  return [...text.replace(escaped, ""), ...read];
}

test("no page or module under web/ spells an emoji", () => {
  const emoji = /[\p{Extended_Pictographic}️]/u;
  const spelt = [];
  for (const file of pages()) {
    fs.readFileSync(file, "utf8").split("\n").forEach((line, at) => {
      for (const c of characters(line)) {
        if (emoji.test(c)) spelt.push(`${relative(file)}:${at + 1}: U+${c.codePointAt(0).toString(16).toUpperCase()}`);
      }
    });
  }
  assert.deepEqual(spelt, [], "an icon is a symbol of web/common/icons/icons.svg: icon('name') or #name, not an emoji");
});

test("every icon a page or module names is a symbol of the sprite, by a name written out", () => {
  const symbols = new Set([...SPRITE.matchAll(/<symbol id="([\w-]+)"/g)].map((m) => m[1]));
  const unknown = [];
  const unnamed = [];
  let used = 0;
  for (const file of pages()) {
    if (relative(file) === "common/icons.js") continue;   // the module itself: its comment names `#name`
    const text = fs.readFileSync(file, "utf8");
    const names = [...text.matchAll(/icons\.svg#([\w-]+)/g), ...text.matchAll(/\bicon\(\s*'([\w-]+)'\s*\)/g),
                   ...text.matchAll(/\bwithIcon\([^,()]+,\s*'([\w-]+)'/g)].map((m) => m[1]);
    used += names.length;
    unknown.push(...names.filter((name) => !symbols.has(name)).map((name) => `${relative(file)}: ${name}`));
    const calls = text.match(/\b(?:icon|withIcon)\(/g) || [];
    const literal = text.match(/\bicon\(\s*'[\w-]+'\s*\)|\bwithIcon\([^,()]+,\s*'[\w-]+'/g) || [];
    if (calls.length !== literal.length) unnamed.push(relative(file));
  }
  assert.ok(used > 40, `the pages name their icons (${used} found)`);
  assert.deepEqual(unknown, [], "each name is a <symbol id> of web/common/icons/icons.svg");
  assert.deepEqual(unnamed, [], "an icon's name is written out where it is used, so this guard can read it");
});

test("the sprite spells no colour of its own: each symbol is drawn in the words' colour", () => {
  const colours = [...SPRITE.matchAll(/\b(?:fill|stroke|color|style)="([^"]*)"/g)].map((m) => m[1])
    .filter((value) => !["none", "currentColor"].includes(value));
  assert.deepEqual(colours, []);
  assert.doesNotMatch(SPRITE, /#[0-9a-f]{3,8}\b|rgba?\(/i);
});
