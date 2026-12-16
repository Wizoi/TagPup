/**
 * Where a photo was taken, under its camera in Image Details (web/tagpup/photo-place.js; owner 2026-12-16): the GPS position its
 * file holds, from the record's raw metadata (Composite:GPSLatitude and GPSLongitude), as a link to it in Google Maps.
 *
 * The person tagging goes down a folder: a photo with a position shows it, the next one without shows no line (not the one
 * before's), and 0, 0 -- what a camera without a fix writes -- is no place. A row as stored holds the degrees as numbers, a
 * fresh read as text; both are a place.
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, closeAllApps, openFolder, click, PHOTO_WRITES } from "./harness.mjs";

const BASE = { tags: [], people: [], captions: [], title: "", writes: PHOTO_WRITES, camera: "", lens: "" };
const at = (filename, raw) => ({ ...BASE, path: "D:\\Pictures\\Trip\\" + filename, filename, raw_metadata: raw });
const PHOTOS = [
  at("a.jpg", { "Composite:GPSLatitude": 47.6062095, "Composite:GPSLongitude": -122.3320708 }),
  at("b.jpg", {}),
  at("c.jpg", { "Composite:GPSLatitude": "-33.8567844", "Composite:GPSLongitude": "151.213108" }),
  at("d.jpg", { "Composite:GPSLatitude": 0, "Composite:GPSLongitude": 0 }),
  at("e.jpg", { "Composite:GPSLatitude": 47.6, "Composite:GPSLongitude": "" }),
  { path: "D:\\Pictures\\Trip\\f.jpg", filename: "f.jpg", tags: [], people: [], captions: [], title: "", writes: PHOTO_WRITES },
];

function server() {
  return new FakeServer()
    .on("/api/folder/scan", PHOTOS)
    .on("/api/taxonomy/tree", [])
    .on("/api/people", [])
    .on("/api/tags", [])
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/folder/suggest-status", { status: "idle" });
}

const settle = (window, ms = 40) => new Promise((r) => window.setTimeout(r, ms));

afterEach(() => closeAllApps());

test("going down a folder, a photo with a GPS position links to it on the map, and one without shows no line", async (t) => {
  const { window, document } = await loadApp("tagpup", { server: server(), t });
  await openFolder({ document, window }, "D:\\Pictures\\Trip");
  await settle(window, 60);
  const shown = () => {
    const link = document.getElementById("detail-place");
    return {
      hidden: document.getElementById("detail-place-item").classList.contains("hidden"),
      text: link.querySelector(".detail-place-text").textContent,
      href: link.getAttribute("href"),
    };
  };
  const open = async (filename) => {
    const item = [...document.querySelectorAll(".photo-item-file")].find((el) => el.dataset.path.endsWith("\\" + filename));
    click(window, item);
    await settle(window);
  };

  await open("a.jpg");
  assert.deepEqual(shown(), { hidden: false, text: "47.60621, -122.33207",
                              href: "https://www.google.com/maps/search/?api=1&query=47.6062095,-122.3320708" });
  const link = document.getElementById("detail-place");
  assert.equal(link.target, "_blank", "the map opens beside TagPup, not in its place");
  assert.match(link.rel, /noopener/);
  await open("b.jpg");
  assert.deepEqual(shown(), { hidden: true, text: "", href: null }, "no position: no line, and not the photo before's");
  await open("c.jpg");
  assert.deepEqual(shown(), { hidden: false, text: "-33.85678, 151.21311",
                              href: "https://www.google.com/maps/search/?api=1&query=-33.8567844,151.213108" });
  await open("d.jpg");
  assert.equal(shown().hidden, true, "0, 0 is a camera without a fix");
  await open("e.jpg");
  assert.equal(shown().hidden, true, "a latitude without a longitude is no place");
  await open("f.jpg");
  assert.equal(shown().hidden, true, "a record with no raw metadata");
});
