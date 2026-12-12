/**
 * web/common/qr.js, the QR code of a public link's address, held to ISO/IEC 18004 and its published worked examples:
 * the Reed-Solomon codewords of the standard's annex I "01234567" 1-M and thonky.com's "HELLO WORLD" 1-M and 1-Q, the
 * format information table for level M and the version information table (annex D), the version picked at each
 * capacity edge, finders, timing and the dark module in place, and every one of the eight masks read back by a reader
 * written here from the standard (format bits from both copies, unmasked, the zigzag read, blocks de-interleaved, byte
 * mode parsed) to the address it was made of.
 */
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import { capacity, codewords, formatBits, qrMatrix, qrSvg, reedSolomon, versionBits, versionFor, QR_QUIET_ZONE } from "../../web/common/qr.js";

const ADDRESS = "https://photos.harbour.example.org/s/" + "Ab3_x-9QzLmN0pRsTuVwXy12".padEnd(43, "k");

describe("qr.js: Reed-Solomon over GF(256)", () => {
  test("ISO 18004 annex I, \"01234567\" at 1-M", () => {
    assert.deepEqual(reedSolomon([16, 32, 12, 86, 97, 128, 236, 17, 236, 17, 236, 17, 236, 17, 236, 17], 10),
      [165, 36, 212, 193, 237, 54, 199, 135, 44, 85]);
  });
  test("thonky.com, \"HELLO WORLD\" at 1-M and 1-Q", () => {
    const data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17];
    assert.deepEqual(reedSolomon(data, 10), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23]);
    assert.deepEqual(reedSolomon(data.slice(0, 13), 13), [168, 72, 22, 82, 217, 54, 156, 0, 46, 15, 180, 122, 16]);
  });
});

describe("qr.js: format and version information", () => {
  test("level M, masks 0 to 7, as the standard's table lists them", () => {
    const table = ["101010000010010", "101000100100101", "101111001111100", "101101101001011",
      "100010111111001", "100000011001110", "100111110010111", "100101010100000"];
    assert.deepEqual([0, 1, 2, 3, 4, 5, 6, 7].map((m) => formatBits(m).toString(2).padStart(15, "0")), table);
  });
  test("versions 7 to 10, as annex D lists them", () => {
    assert.deepEqual([7, 8, 9, 10].map(versionBits), [0x07C94, 0x085BC, 0x09A99, 0x0A4D3]);
  });
});

describe("qr.js: the version is the smallest that holds the address", () => {
  test("byte-mode capacities at M, and the version at each edge", () => {
    const capacities = [14, 26, 42, 62, 84, 106, 122, 152, 180, 213];
    assert.deepEqual(capacities.map((_c, i) => capacity(i + 1)), capacities);
    capacities.forEach((most, i) => {
      assert.equal(versionFor(most), i + 1, `${most} bytes`);
      assert.equal(versionFor(most + 1), i + 2 <= 10 ? i + 2 : null, `${most + 1} bytes`);
    });
    assert.equal(qrMatrix("x".repeat(214)), null, "longer than version 10: no code");
    assert.equal(qrMatrix(ADDRESS).length, 37, "an 80-byte address is version 5");
    assert.equal(qrMatrix("\u00e9".repeat(22)).length, 33, "a letter of two UTF-8 bytes counts two: 44 bytes is version 4");
  });
});

/** The modules no mask touches, written from the standard apart from qr.js. */
function functionModules(version) {
  const size = version * 4 + 17;
  const f = Array.from({ length: size }, () => new Array(size).fill(false));
  const box = (r0, c0, n) => { for (let r = r0; r < r0 + n; r++) for (let c = c0; c < c0 + n; c++) if (r >= 0 && c >= 0 && r < size && c < size) f[r][c] = true; };
  box(0, 0, 9); box(0, size - 8, 8); box(size - 8, 0, 8);
  for (let i = 0; i < size; i++) { f[6][i] = true; f[i][6] = true; }
  for (let i = 0; i < 9; i++) { f[8][i] = true; f[i][8] = true; }
  for (let i = 0; i < 8; i++) { f[8][size - 1 - i] = true; f[size - 1 - i][8] = true; }
  const centres = { 1: [], 5: [6, 30], 7: [6, 22, 38], 10: [6, 28, 50] }[version];
  // Every pair of centres but the three a finder holds (those on the timing lines too).
  for (const r of centres) for (const c of centres) if (!(r === 6 && c === 6) && !(r === 6 && c === size - 7) && !(r === size - 7 && c === 6)) box(r - 2, c - 2, 5);
  if (version >= 7) for (let i = 0; i < 6; i++) for (let j = 0; j < 3; j++) { f[i][size - 11 + j] = true; f[size - 11 + j][i] = true; }
  return f;
}

/** The text a matrix holds, read as a reader does: [mask, text]. */
function read(m, version, blocks) {
  const size = m.length;
  const bit = (r, c) => (m[r][c] ? 1 : 0);
  let first = 0, second = 0;
  const one = [[0, 8], [1, 8], [2, 8], [3, 8], [4, 8], [5, 8], [7, 8], [8, 8], [8, 7], [8, 5], [8, 4], [8, 3], [8, 2], [8, 1], [8, 0]];
  one.forEach(([r, c], i) => { first |= bit(r, c) << i; });
  for (let i = 0; i < 8; i++) second |= bit(8, size - 1 - i) << i;
  for (let i = 8; i < 15; i++) second |= bit(size - 15 + i, 8) << i;
  assert.equal(first, second, "both copies of the format agree");
  const format = first ^ 0x5412;
  assert.equal(format >> 13, 0, "level M");
  const mask = (format >> 10) & 7;
  const flip = [(r, c) => (r + c) % 2 === 0, (r) => r % 2 === 0, (r, c) => c % 3 === 0, (r, c) => (r + c) % 3 === 0,
    (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0, (r, c) => (r * c) % 2 + (r * c) % 3 === 0,
    (r, c) => ((r * c) % 2 + (r * c) % 3) % 2 === 0, (r, c) => ((r + c) % 2 + (r * c) % 3) % 2 === 0][mask];
  const fixed = functionModules(version);
  const bits = [];
  for (let right = size - 1, up = true; right > 0; right -= 2, up = !up) {
    if (right === 6) right = 5;
    for (let k = 0; k < size; k++) {
      const r = up ? size - 1 - k : k;
      for (const c of [right, right - 1]) if (!fixed[r][c]) bits.push(bit(r, c) ^ (flip(r, c) ? 1 : 0));
    }
  }
  const words = [];
  for (let i = 0; i + 8 <= bits.length; i += 8) words.push(parseInt(bits.slice(i, i + 8).join(""), 2));
  // De-interleave: blocks [[count, data codewords]], the data first, then each block's EC.
  const lengths = blocks.flatMap(([n, k]) => new Array(n).fill(k));
  const data = lengths.map(() => []);
  let at = 0;
  for (let i = 0; i < Math.max(...lengths); i++) lengths.forEach((k, b) => { if (i < k) data[b].push(words[at++]); });
  const stream = data.flat().map((w) => w.toString(2).padStart(8, "0")).join("");
  assert.equal(stream.slice(0, 4), "0100", "byte mode");
  const countBits = version < 10 ? 8 : 16;
  const n = parseInt(stream.slice(4, 4 + countBits), 2);
  const bytes = [];
  for (let i = 0; i < n; i++) bytes.push(parseInt(stream.slice(4 + countBits + 8 * i, 12 + countBits + 8 * i), 2));
  return [mask, new TextDecoder().decode(new Uint8Array(bytes))];
}

describe("qr.js: the matrix", () => {
  test("finders, timing and the dark module in place", () => {
    const m = qrMatrix(ADDRESS);
    const size = m.length;
    const finder = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"];
    for (const [r0, c0] of [[0, 0], [0, size - 7], [size - 7, 0]]) {
      finder.forEach((row, r) => assert.equal(m[r0 + r].slice(c0, c0 + 7).map(Number).join(""), row));
    }
    for (let i = 8; i < size - 8; i++) { assert.equal(m[6][i], i % 2 === 0); assert.equal(m[i][6], i % 2 === 0); }
    assert.equal(m[size - 8][8], true, "the dark module");
    for (let i = 0; i < 8; i++) assert.equal(m[7][i] || m[i][7], false, "the separator");
  });

  test("each of the eight masks reads back to the address, with its own format bits", () => {
    for (let mask = 0; mask < 8; mask++) {
      const [read_mask, text] = read(qrMatrix(ADDRESS, mask), 5, [[2, 43]]);
      assert.equal(read_mask, mask);
      assert.equal(text, ADDRESS);
    }
  });

  test("versions 1, 7 and 10 (alignment patterns, version information, mixed blocks) read back too", () => {
    for (const [text, version, blocks] of [["https://a.b/s", 1, [[1, 16]]], ["y".repeat(110), 7, [[4, 31]]], ["z".repeat(200), 10, [[4, 43], [1, 44]]]]) {
      const m = qrMatrix(text);
      assert.equal(m.length, version * 4 + 17);
      assert.equal(read(m, version, blocks)[1], text);
      if (version >= 7) {
        let bits = 0;
        for (let i = 0; i < 18; i++) bits |= (m[Math.floor(i / 3)][m.length - 11 + (i % 3)] ? 1 : 0) << i;
        assert.equal(bits, versionBits(version));
      }
    }
    assert.equal(codewords([1, 2, 3], 10).length, 346, "version 10 holds 346 codewords");
  });
});

describe("qr.js: the drawing", () => {
  test("dark rects on a white square with a quiet zone of four, no markup", () => {
    const { window } = new JSDOM("<!doctype html><body></body>");
    globalThis.document = window.document;
    try {
      const svg = qrSvg(ADDRESS);
      const m = qrMatrix(ADDRESS);
      assert.equal(svg.namespaceURI, "http://www.w3.org/2000/svg");
      assert.equal(svg.getAttribute("viewBox"), `0 0 ${m.length + 2 * QR_QUIET_ZONE} ${m.length + 2 * QR_QUIET_ZONE}`);
      const [ground, ...dark] = [...svg.querySelectorAll("rect")];
      assert.equal(ground.getAttribute("fill"), "#fff");
      const drawn = Array.from({ length: m.length }, () => new Array(m.length).fill(false));
      for (const rect of dark) {
        assert.equal(rect.getAttribute("fill"), "#000");
        const x = Number(rect.getAttribute("x")) - QR_QUIET_ZONE, y = Number(rect.getAttribute("y")) - QR_QUIET_ZONE;
        assert.ok(x >= 0 && y >= 0, "nothing drawn in the quiet zone");
        for (let c = x; c < x + Number(rect.getAttribute("width")); c++) drawn[y][c] = true;
      }
      assert.deepEqual(drawn, m);
    } finally {
      delete globalThis.document;
    }
  });
});
