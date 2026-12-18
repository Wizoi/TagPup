/**
 * The Faces page: click the photo in Face Crop Details to see it as large as the window allows,
 * the face boxed where it sits.
 *
 * The pane's photo is a 512px copy, 220px tall. The zoom is the one TagPup uses
 * (web/common/image-zoom.js); here it asks for the original from the same route, the
 * pane's preview as its first frame, and the face's box in the stored pixels drawn over
 * it by the arithmetic of a picture fitted inside its window.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, click, closeAllApps, flush } from "./harness.mjs";
import { boxInContainedImage } from "../../web/common/image-zoom.js";

const NAME = "Unknown Faces";

function face(id, box) {
  return {
    id,
    photo_path: `D:\\xc\\photo${id}.jpg`,
    filename: `photo${id}.jpg`,
    box,
    prob: 0.99,
    mtime: 1700000000 + id,
    year: 2026,
    similarity: 0.0,
    cluster_id: -1,
    cluster_name: "Unclustered",
    other_names: [],
    suggested_name: null,
    suggested_similarity: 0,
    suggestion_strength: null,
  };
}

const FACES = [face(1, [1000, 500, 1400, 900]), face(2, [20, 30, 120, 130])];

async function open(t) {
  const server = new FakeServer()
    .on("/api/unmatched-faces/people", [{ name: NAME, count: FACES.length, unit: "face", photos: FACES.length }])
    .on("/api/unmatched-faces/person-matches", {
      faces: FACES, total: FACES.length, total_count: FACES.length, unclustered_total: FACES.length,
      unclustered_shown: FACES.length, has_more: false, page: 1, limit: -1,
    })
    .on("/api/people-with-counts", [])
    .on("/api/people", [])
    .on("/api/photo-details", { tags: [], people: [] })
    .on("/api/face-matches", []);
  const { window, document } = await loadApp("faces", {
    t, server,
    url: `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent(NAME)}`,
  });
  await new Promise((r) => window.setTimeout(r, 140));
  return { window, document };
}

const settle = (window) => new Promise((r) => window.setTimeout(r, 40));
const card = (document, id) => document.querySelector(`#matching-faces-grid .face-match-item[data-face-id="${id}"]`);
const pane = (document) => document.getElementById("matching-detail-img");
const overlay = (document) => document.getElementById("image-zoom");
const isOpen = (document) => !overlay(document).classList.contains("hidden");

async function selectFace(window, document, id) {
  click(window, card(document, id));
  await settle(window);
}

function press(window, document, key) {
  const ev = new window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
  (document.activeElement || document).dispatchEvent(ev);
  return ev;
}

/** The zoom's image as a browser that has loaded `w` by `h` into a window `area` large. */
function loaded(window, document, { w, h, area }) {
  const img = document.getElementById("image-zoom-img");
  Object.defineProperty(img, "complete", { value: true, configurable: true });
  Object.defineProperty(img, "naturalWidth", { value: w, configurable: true });
  Object.defineProperty(img, "naturalHeight", { value: h, configurable: true });
  const rect = (width, height) => ({ left: 0, top: 0, right: width, bottom: height, width, height });
  img.style.padding = "4px";                      // the stylesheet is not loaded here
  img.getBoundingClientRect = () => rect(area.width, area.height);
  overlay(document).getBoundingClientRect = () => rect(area.width, area.height);
  img.dispatchEvent(new window.Event("load"));
  return img;
}

afterEach(() => closeAllApps());

describe("where a box falls on a letterboxed picture", () => {
  test("a landscape photo in a taller window is centred, scaled by its width", () => {
    // 4000 x 3000 in 1000 x 1000: scale 0.25, 750 high, 125 above and below.
    const placed = boxInContainedImage({ width: 4000, height: 3000 }, { width: 1000, height: 1000 }, [1000, 500, 2000, 1500]);
    assert.deepEqual(placed, { left: 250, top: 125 + 125, width: 250, height: 250 });
  });

  test("a portrait photo in a wider window is centred, scaled by its height", () => {
    // 3000 x 4000 in 2000 x 1000: scale 0.25, 750 wide, 625 each side.
    const placed = boxInContainedImage({ width: 3000, height: 4000 }, { width: 2000, height: 1000 }, [0, 0, 400, 400]);
    assert.deepEqual(placed, { left: 625, top: 0, width: 100, height: 100 });
  });

  test("a box past the picture's edge is cut at it, and one outside it is not drawn", () => {
    const area = { width: 100, height: 100 };
    const natural = { width: 100, height: 100 };
    assert.deepEqual(boxInContainedImage(natural, area, [90, 90, 140, 140]), { left: 90, top: 90, width: 10, height: 10 });
    assert.equal(boxInContainedImage(natural, area, [120, 120, 140, 140]), null);
    assert.equal(boxInContainedImage(natural, area, [1, 2, 3]), null);
    assert.equal(boxInContainedImage(natural, area, [1, 2, NaN, 4]), null);
    assert.equal(boxInContainedImage({ width: 0, height: 0 }, area, [1, 2, 3, 4]), null);
  });
});

describe("the box on the Face Crop Details photo (#787)", () => {
  /** The pane's picture as a browser that has loaded the 512 copy of a 4000 x 3000 photo. */
  function paneLoaded(window, document, { natural = [512, 384], shown = [200, 150] } = {}) {
    const img = pane(document);
    Object.defineProperty(img, "complete", { value: true, configurable: true });
    Object.defineProperty(img, "naturalWidth", { value: natural[0], configurable: true });
    Object.defineProperty(img, "naturalHeight", { value: natural[1], configurable: true });
    Object.defineProperty(img, "clientWidth", { value: shown[0], configurable: true });
    Object.defineProperty(img, "clientHeight", { value: shown[1], configurable: true });
    img.dispatchEvent(new window.Event("load"));
  }
  const overlayBox = (document) => document.getElementById("matching-detail-bounding-box-overlay");

  test("a box in the stored pixels of a 4000 x 3000 photo lands where the face is on the 512 copy", async (t) => {
    const server = new FakeServer()
      .on("/api/unmatched-faces/people", [{ name: NAME, count: FACES.length, unit: "face", photos: FACES.length }])
      .on("/api/unmatched-faces/person-matches", {
        faces: FACES, total: FACES.length, total_count: FACES.length, unclustered_total: FACES.length,
        unclustered_shown: FACES.length, has_more: false, page: 1, limit: -1,
      })
      .on("/api/people-with-counts", [])
      .on("/api/people", [])
      .on("/api/photo-details", { tags: [], people: [], size: [4000, 3000] })
      .on("/api/face-matches", []);
    const { window, document } = await loadApp("faces", {
      t, server,
      url: `http://localhost:8090/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent(NAME)}`,
    });
    await new Promise((r) => window.setTimeout(r, 140));
    await selectFace(window, document, 1);
    paneLoaded(window, document);
    await settle(window);
    const box = overlayBox(document);
    // [1000, 500, 1400, 900] of 4000 x 3000 on a picture shown 200 x 150.
    assert.equal(parseFloat(box.style.left), 50);
    assert.equal(parseFloat(box.style.top), 25);
    assert.equal(parseFloat(box.style.width), 20);
    assert.equal(parseFloat(box.style.height), 20);
  });

  test("with no stored size the box is not drawn, rather than drawn on the wrong face", async (t) => {
    const { window, document } = await open(t);       // details with no size
    await selectFace(window, document, 1);
    paneLoaded(window, document);
    await settle(window);
    assert.equal(parseFloat(overlayBox(document).style.width), 0);
  });
});

describe("zooming the Face Crop Details photo", () => {
  test("the photo says it zooms, and can be reached by keyboard", async (t) => {
    const { document } = await open(t);
    const img = pane(document);
    assert.match(img.title, /full size/i);
    assert.ok(img.classList.contains("zoomable"));
    assert.equal(img.tabIndex, 0);
  });

  test("a click opens the original from the pane's route, the pane's copy behind it", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    assert.equal(isOpen(document), false);
    click(window, pane(document));
    assert.equal(isOpen(document), true, "the click did not open the zoom");
    const img = document.getElementById("image-zoom-img");
    const src = new URL(img.src);
    assert.match(src.pathname, /\/ridge-track\/api\/photo-file$/);
    assert.equal(src.searchParams.get("path"), "D:\\xc\\photo1.jpg");
    assert.equal(src.searchParams.has("size"), false, "the zoom loads a smaller copy");
    assert.match(img.style.backgroundImage, /size=512/);
  });

  test("a photo turned in TagPup is a new address in the pane and the zoom (#3154)", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    assert.equal(new URL(pane(document).src).searchParams.get("v"), "1700000001");
    click(window, pane(document));
    const src = new URL(document.getElementById("image-zoom-img").src);
    assert.equal(src.searchParams.get("v"), "1700000001");
  });

  test("Enter and Space on the focused photo open it", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    for (const key of ["Enter", " "]) {
      pane(document).focus();
      const ev = press(window, document, key);
      assert.equal(isOpen(document), true, `${JSON.stringify(key)} did not open it`);
      assert.equal(ev.defaultPrevented, true);
      press(window, document, "Escape");
      assert.equal(isOpen(document), false);
    }
  });

  test("the box is drawn over the original, in the same place as on the picture", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    click(window, pane(document));
    const boxEl = document.querySelector(".image-zoom-box");
    assert.ok(boxEl.classList.contains("hidden"), "a box before there is a picture to put it on");
    // 4000 x 3000 original in a 1000 x 1000 window (the zoom image has 4px of padding).
    loaded(window, document, { w: 4000, h: 3000, area: { width: 1008, height: 1008 } });
    assert.equal(boxEl.classList.contains("hidden"), false);
    // scale 1000/4000; image offset by 4px padding, centred 125px down.
    assert.equal(parseFloat(boxEl.style.left), 4 + 250);
    assert.equal(parseFloat(boxEl.style.top), 4 + 125 + 125);
    assert.equal(parseFloat(boxEl.style.width), 100);
    assert.equal(parseFloat(boxEl.style.height), 100);
    assert.equal(document.getElementById("image-zoom-img").style.backgroundImage, "");
  });

  test("a photo that will not load says so, after trying the smaller copy once", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    click(window, pane(document));
    const img = document.getElementById("image-zoom-img");
    const note = document.querySelector(".image-zoom-note");
    img.dispatchEvent(new window.Event("error"));
    assert.match(new URL(img.src).searchParams.get("size"), /512/, "did not fall back to the copy");
    assert.match(note.textContent, /smaller copy/);
    assert.equal(document.querySelector(".image-zoom-box").classList.contains("hidden"), true,
      "a box drawn on a copy whose pixels are not the original's");
    img.dispatchEvent(new window.Event("error"));
    assert.equal(img.getAttribute("src"), null, "tried the copy again, and again");
    assert.match(note.textContent, /could not be loaded/);
    assert.equal(note.classList.contains("hidden"), false);
  });

  test("Escape closes it from a text box, leaves the text, and gives the focus back", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    const typed = document.getElementById("input-reassign-name");
    typed.value = "Rory";
    pane(document).focus();
    click(window, pane(document));
    typed.focus();                                  // the focus is in a box elsewhere
    press(window, document, "Escape");
    assert.equal(isOpen(document), false);
    assert.equal(typed.value, "Rory");
    assert.equal(document.activeElement, pane(document), "the focus did not go back to the photo");
  });

  test("the arrow keys do not move the page behind it", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    click(window, pane(document));
    const ev = press(window, document, "ArrowDown");
    assert.equal(ev.defaultPrevented, true);
    assert.equal(isOpen(document), true);
  });

  test("a different face selected behind it does not change what it shows", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    click(window, pane(document));
    await selectFace(window, document, 2);          // a refresh, or a key the page still heard
    const src = new URL(document.getElementById("image-zoom-img").src);
    assert.equal(src.searchParams.get("path"), "D:\\xc\\photo1.jpg");
    assert.equal(isOpen(document), true);
    // Closed and opened again, it is the face now in the pane.
    press(window, document, "Escape");
    click(window, pane(document));
    assert.equal(new URL(document.getElementById("image-zoom-img").src).searchParams.get("path"), "D:\\xc\\photo2.jpg");
    loaded(window, document, { w: 200, h: 200, area: { width: 208, height: 208 } });
    assert.equal(parseFloat(document.querySelector(".image-zoom-box").style.width), 100,
      "the box of the face that was open before");
  });

  test("rapid clicks open it once and one Escape closes it", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    for (let i = 0; i < 5; i++) click(window, pane(document));
    assert.equal(document.querySelectorAll("#image-zoom").length, 1);
    press(window, document, "Escape");
    assert.equal(isOpen(document), false);
    assert.equal(document.getElementById("image-zoom-img").getAttribute("src"), null);
  });

  test("a click on the overlay closes it", async (t) => {
    const { window, document } = await open(t);
    await selectFace(window, document, 1);
    click(window, pane(document));
    click(window, document.getElementById("image-zoom-img"));
    assert.equal(isOpen(document), false);
  });

  test("the Original Image of the photo being tuned opens the same zoom, no box", async (t) => {
    const { window, document } = await open(t);
    const main = document.getElementById("main-image");
    main.src = "/ridge-track/api/photo-file?path=D%3A%5Cxc%5Cphoto1.jpg&size=1024";
    click(window, main);
    assert.equal(isOpen(document), true);
    const src = new URL(document.getElementById("image-zoom-img").src);
    assert.equal(src.searchParams.get("path"), "D:\\xc\\photo1.jpg");
    assert.equal(src.searchParams.has("size"), false);
    loaded(window, document, { w: 400, h: 300, area: { width: 400, height: 300 } });
    assert.equal(document.querySelector(".image-zoom-box").classList.contains("hidden"), true);
  });
});

describe("at the remote door the Faces page asks for its photos by id (#4293)", () => {
  // A path is answered only to this PC's own browser; a family member's photos are named by their row's id.
  const ON_PHOTO = 7;
  const PHOTO = "D:\\xc\\harbour.jpg";
  const withId = (id, box) => ({ ...face(id, box), photo_id: ON_PHOTO, photo_path: PHOTO });

  async function grid(t) {
    const faces = [withId(1, [10, 10, 40, 40])];
    const server = new FakeServer()
      .on("/api/unmatched-faces/people", [{ name: NAME, count: 1, unit: "face", photos: 1 }])
      .on("/api/unmatched-faces/person-matches", {
        faces, total: 1, total_count: 1, unclustered_total: 1, unclustered_shown: 1, has_more: false, page: 1, limit: -1,
      })
      .on("/api/people-with-counts", [])
      .on("/api/people", [])
      .on("/api/photo-details", { tags: [], people: [] })
      .on("/api/face-matches", []);
    const { window, document } = await loadApp("faces", {
      t, server,
      url: `https://photos.example.org/ridge-track/faces/?mode=unmatched-faces&person=${encodeURIComponent(NAME)}`,
    });
    await new Promise((r) => window.setTimeout(r, 140));
    return { window, document };
  }

  async function folder(t, id) {
    const server = new FakeServer()
      .on("/api/photos", () => [{ path: PHOTO, filename: "harbour.jpg", unmatched_count: 1, matched_count: 0, mtime: 5,
        year: "2026", folder: "D:\\xc" }])
      .on("/api/photo-details", { id, path: PHOTO, filename: "harbour.jpg", year: "2026", caption: "", tags: [],
        people: [], faces: [], mtime: 5, size: [80, 60] })
      .on("/api/people-with-counts", [])
      .on("/api/people", [])
      .on("/api/face-matches", []);
    const ctx = await loadApp("faces", {
      t, server, url: `https://photos.example.org/ridge-track/faces/?mode=folder-match&photo=${encodeURIComponent(PHOTO)}`,
    });
    await flush(ctx.window, 8);
    return ctx;
  }

  const asked = (src) => new URL(src).searchParams;

  test("a face's photo in Face Crop Details, and its zoom, are its photo's id", async (t) => {
    const { window, document } = await grid(t);
    await selectFace(window, document, 1);
    const shown = asked(pane(document).src);
    assert.equal(shown.get("id"), String(ON_PHOTO));
    assert.equal(shown.has("path"), false, "a path the remote door refuses");
    assert.equal(shown.get("size"), "512");
    click(window, pane(document));
    const zoomed = asked(document.getElementById("image-zoom-img").src);
    assert.equal(zoomed.get("id"), String(ON_PHOTO));
    assert.equal(zoomed.has("path"), false);
    assert.equal(zoomed.has("size"), false, "the zoom loads a smaller copy");
  });

  test("the Original Image of a photo whose details carry its id, and its zoom, are that id", async (t) => {
    const { window, document } = await folder(t, ON_PHOTO);
    const main = document.getElementById("main-image");
    assert.equal(asked(main.src).get("id"), String(ON_PHOTO));
    assert.equal(asked(main.src).has("path"), false);
    click(window, main);
    assert.equal(isOpen(document), true);
    const zoomed = asked(document.getElementById("image-zoom-img").src);
    assert.equal(zoomed.get("id"), String(ON_PHOTO));
    assert.equal(zoomed.has("path"), false);
    assert.equal(zoomed.get("v"), "5");
  });

  test("a file with no row (this PC's own browser) is still asked for by its path", async (t) => {
    const { document } = await folder(t, null);
    const main = asked(document.getElementById("main-image").src);
    assert.equal(main.get("path"), PHOTO);
    assert.equal(main.has("id"), false);
  });
});
