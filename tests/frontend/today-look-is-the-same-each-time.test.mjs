/**
 * On This Day's look (web/common/today-treatment.js, today-colours.js; docs/plans/on-this-day.md, "Determinism"): the
 * tilts and the collage are seeded by the photo ids and the date, so a reload, the phone and the export draw what the
 * screen drew; Calm under reduced motion stills every motion and every tilt; the hero's colours carry white words at
 * 4.5:1; a full-bleed crop keeps the faces in the box. Picks come from the fixture the real route wrote
 * (fixtures/today_replies.json, tests/test_opening_today.py).
 */
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { REPO_ROOT } from "./harness.mjs";

const COMMON = path.join(REPO_ROOT, "web", "common");
const look = await import(pathToFileURL(path.join(COMMON, "today-treatment.js")).href);
const colours = await import(pathToFileURL(path.join(COMMON, "today-colours.js")).href);
const REPLIES = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "frontend", "fixtures", "today_replies.json"), "utf8"));
const PICKS = REPLIES.day.reply.years[0].picks;

describe("the same date draws the same wall", () => {
  test("a card's tilts are the same on a reload, and another date tilts them otherwise", () => {
    const first = look.tiltsOf(PICKS, "06-14");
    assert.deepEqual(look.tiltsOf(PICKS.map((pick) => ({ ...pick })), "06-14"), first, "asked again: the same");
    assert.notDeepEqual(look.tiltsOf(PICKS, "06-15"), first, "another date, other tilts");
    for (const tilt of first) assert.ok(Math.abs(tilt) <= look.TREATMENT.tilt, `${tilt} within the owner's 5 degrees`);
  });

  test("Calm under reduced motion: no tilt, no Ken Burns", () => {
    const calm = look.treatmentFor({ reduceMotion: true });
    assert.deepEqual([calm.calm, calm.kenBurns], [true, false]);
    assert.deepEqual(look.tiltsOf(PICKS, "06-14", calm), PICKS.map(() => 0));
    const css = look.cssOf(calm);
    assert.equal(css["--today-kb-to"], css["--today-kb-from"], "the hero holds still");
    assert.equal(look.treatmentFor({ reduceMotion: false }).kenBurns, true, "on otherwise, as the owner chose");
  });

  test("the hero does not follow the pointer: it moves by Ken Burns alone (#4086, owner 2026-12-08)", () => {
    assert.ok(!("parallax" in look.treatmentFor()), "no parallax in the treatment");
    assert.ok(!("--today-parallax" in look.cssOf(look.treatmentFor())));
    const page = fs.readFileSync(path.join(REPO_ROOT, "web", "tagpup", "today-page.js"), "utf8");
    const stage = fs.readFileSync(path.join(REPO_ROOT, "web", "tagpup", "today-stage.js"), "utf8");
    const css = fs.readFileSync(path.join(REPO_ROOT, "web", "common", "today.css"), "utf8");
    assert.doesNotMatch(page + stage, /pointermove|mousemove/, "nothing on Home follows the pointer");
    assert.doesNotMatch(css, /--mx|--my/);
  });

  test("the dots run as long as a slide stays: one value, SLIDE_MS (#3957)", () => {
    assert.equal(look.cssOf(look.treatmentFor())["--today-slide"], `${look.SLIDE_MS}ms`);
  });

  test("the effects spell colours only as theme tokens", () => {
    for (const value of Object.values(look.cssOf(look.treatmentFor()))) {
      assert.doesNotMatch(value, /#[0-9a-f]{3,8}\b|\brgba?\(|\bhsla?\(/i, value);
    }
  });

  test("a collage holds as many areas as prints, the tall slot for a tall first print", () => {
    for (let count = 1; count <= look.COLLAGE_MAX; count++) {
      for (const shape of ["tall", "wide"]) {
        const areas = new Set(look.collageOf(count, shape).areas.join(" ").split(" "));
        assert.equal(areas.size, count, `${count} ${shape}`);
      }
    }
    assert.match(look.collageOf(3, "tall").areas.join("|"), /^a b\|a c$/);
  });

  test("a full-bleed crop keeps the faces in the box", () => {
    assert.deepEqual(look.cropOf(null, 1.5, 2), [50, 50], "no face: the middle");
    assert.deepEqual(look.cropOf([0.5, 0.1], 1.5, 3), [50, 0], "a wide box keeps a face at the top");
    assert.deepEqual(look.cropOf([0.95, 0.5], 1.5, 0.5), [100, 50], "a tall box keeps a face at the right");
  });
});

describe("the hero's colours", () => {
  test("three bands, top to bottom, each darkened until white words read 4.5:1", () => {
    const width = 2, height = 3, data = [];
    for (const rgb of [[250, 250, 240], [40, 90, 160], [10, 10, 10]]) {
      for (let x = 0; x < width; x++) data.push(...rgb, 255);
    }
    const bands = colours.bandsOf(data, width, height);
    assert.deepEqual(bands, [[250, 250, 240], [40, 90, 160], [10, 10, 10]]);
    for (const band of bands.map(colours.darkenedForWords)) assert.ok(colours.contrastWithWhite(band) >= 4.5, String(band));
    assert.deepEqual(colours.darkenedForWords([10, 10, 10]), [10, 10, 10], "a dark band is kept");
  });
});
