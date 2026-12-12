/**
 * A QR code of a public link's address (docs/plans/public-share-links.md), made here: no package, no download, no
 * service, so the address never leaves this PC. ISO/IEC 18004 in its smallest useful part: byte mode, error correction
 * level M, versions 1 to 10 chosen by length (213 bytes at most; an address is about 80), Reed-Solomon over GF(256)
 * (0x11D) in interleaved blocks, all eight masks scored by the standard's four penalty rules and the lowest taken,
 * format and version information. `qrMatrix(text)` is the module matrix (rows of booleans, true dark, no quiet zone);
 * `qrSvg(text)` draws it with a quiet zone of QR_QUIET_ZONE modules, dark on white whatever the theme, as a reader needs.
 * tests/frontend/qr-code.test.mjs holds it to the standard's worked examples.
 */
export const QR_QUIET_ZONE = 4;
const SVG = 'http://www.w3.org/2000/svg';

/** Per version 1-10 at level M: [EC codewords a block, [blocks, data codewords each]...], ISO 18004 table 9. */
const BLOCKS = [null,
    [10, [1, 16]], [16, [1, 28]], [26, [1, 44]], [18, [2, 32]], [24, [2, 43]],
    [16, [4, 27]], [18, [4, 31]], [22, [2, 38], [2, 39]], [22, [3, 36], [2, 37]], [26, [4, 43], [1, 44]]];
/** Alignment pattern centres per version (table E.1). */
const ALIGN = [null, [], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
const MASKS = [
    (r, c) => (r + c) % 2 === 0, (r) => r % 2 === 0, (r, c) => c % 3 === 0, (r, c) => (r + c) % 3 === 0,
    (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0, (r, c) => (r * c) % 2 + (r * c) % 3 === 0,
    (r, c) => ((r * c) % 2 + (r * c) % 3) % 2 === 0, (r, c) => ((r + c) % 2 + (r * c) % 3) % 2 === 0];

const EXP = new Array(512);
const LOG = new Array(256);
for (let i = 0, x = 1; i < 255; i++, x = (x << 1) ^ (x & 0x80 ? 0x11D : 0)) { EXP[i] = x; LOG[x] = i; }
for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
const times = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

/** The data codewords a version holds. */
const dataCount = (version) => BLOCKS[version].slice(1).reduce((sum, [n, k]) => sum + n * k, 0);
/** The most bytes a version holds in byte mode at M: 4 bits of mode, the count (8 bits; 16 from version 10). */
export const capacity = (version) => Math.floor((dataCount(version) * 8 - 4 - (version < 10 ? 8 : 16)) / 8);

/** The smallest version (1-10) holding `length` bytes, or null when none does. */
export function versionFor(length) {
    for (let v = 1; v <= 10; v++) if (length <= capacity(v)) return v;
    return null;
}

/** The `count` Reed-Solomon codewords of `data` (bytes), generator roots alpha^0..alpha^(count-1). */
export function reedSolomon(data, count) {
    let gen = [1];
    for (let i = 0; i < count; i++) {
        const next = new Array(gen.length + 1).fill(0);
        gen.forEach((g, j) => { next[j] ^= g; next[j + 1] ^= times(g, EXP[i]); });
        gen = next;
    }
    const rest = new Array(count).fill(0);
    for (const byte of data) {
        const factor = byte ^ rest.shift();
        rest.push(0);
        for (let j = 0; j < count; j++) rest[j] ^= times(gen[j + 1], factor);
    }
    return rest;
}

/** The 15 format bits of level M and `mask`, BCH(15,5) masked by 0x5412. */
export function formatBits(mask) {
    let rem = mask;
    for (let i = 0; i < 10; i++) rem = (rem << 1) ^ ((rem >>> 9) * 0x537);
    return ((mask << 10) | rem) ^ 0x5412;
}

/** The 18 version bits of `version` (7 and up), BCH(18,6). */
export function versionBits(version) {
    let rem = version;
    for (let i = 0; i < 12; i++) rem = (rem << 1) ^ ((rem >>> 11) * 0x1F25);
    return (version << 12) | rem;
}

/** The codewords of `bytes` in `version`: data in byte mode, padded, split into blocks, each with its EC, interleaved. */
export function codewords(bytes, version) {
    const bits = [];
    const put = (value, length) => { for (let i = length - 1; i >= 0; i--) bits.push((value >>> i) & 1); };
    const total = dataCount(version) * 8;
    put(4, 4);
    put(bytes.length, version < 10 ? 8 : 16);
    bytes.forEach(b => put(b, 8));
    put(0, Math.min(4, total - bits.length));
    put(0, (8 - bits.length % 8) % 8);
    for (let pad = 0xEC; bits.length < total; pad ^= 0xEC ^ 0x11) put(pad, 8);
    const data = [];
    for (let i = 0; i < bits.length; i += 8) data.push(bits.slice(i, i + 8).reduce((byte, bit) => (byte << 1) | bit, 0));
    const [ecCount, ...groups] = BLOCKS[version];
    const blocks = [];
    let at = 0;
    for (const [n, k] of groups) for (let b = 0; b < n; b++, at += k) blocks.push(data.slice(at, at + k));
    const ecs = blocks.map(block => reedSolomon(block, ecCount));
    const out = [];
    const longest = Math.max(...blocks.map(b => b.length));
    for (let i = 0; i < longest; i++) blocks.forEach(block => { if (i < block.length) out.push(block[i]); });
    for (let i = 0; i < ecCount; i++) ecs.forEach(ec => out.push(ec[i]));
    return out;
}

/** The modules every mask leaves alone, drawn: finders, separators, timing, alignment, the dark module, and the
 * format (mask 0 for now) and version areas. [modules, isFunction]. */
function frame(version) {
    const size = version * 4 + 17;
    const modules = Array.from({ length: size }, () => new Array(size).fill(false));
    const fixed = Array.from({ length: size }, () => new Array(size).fill(false));
    const set = (r, c, dark) => { modules[r][c] = dark; fixed[r][c] = true; };
    for (let i = 0; i < size; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
    for (const [r0, c0] of [[3, 3], [3, size - 4], [size - 4, 3]]) {
        for (let dr = -4; dr <= 4; dr++) for (let dc = -4; dc <= 4; dc++) {
            const r = r0 + dr, c = c0 + dc, ring = Math.max(Math.abs(dr), Math.abs(dc));
            if (r >= 0 && r < size && c >= 0 && c < size) set(r, c, ring !== 2 && ring !== 4);
        }
    }
    const centres = ALIGN[version];
    const last = centres.length - 1;
    centres.forEach((r0, i) => centres.forEach((c0, j) => {
        if ((i === 0 && j === 0) || (i === 0 && j === last) || (i === last && j === 0)) return;
        for (let dr = -2; dr <= 2; dr++) for (let dc = -2; dc <= 2; dc++) set(r0 + dr, c0 + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1);
    }));
    drawFormat(set, size, 0);
    if (version >= 7) {
        const bits = versionBits(version);
        for (let i = 0; i < 18; i++) {
            const dark = ((bits >>> i) & 1) === 1, a = size - 11 + i % 3, b = Math.floor(i / 3);
            set(b, a, dark);
            set(a, b, dark);
        }
    }
    return [modules, fixed];
}

/** The format bits of `mask` in both their places, and the dark module (set(row, col, dark)). */
function drawFormat(set, size, mask) {
    const bits = formatBits(mask);
    const bit = (i) => ((bits >>> i) & 1) === 1;
    for (let i = 0; i <= 5; i++) set(i, 8, bit(i));
    set(7, 8, bit(6));
    set(8, 8, bit(7));
    set(8, 7, bit(8));
    for (let i = 9; i < 15; i++) set(8, 14 - i, bit(i));
    for (let i = 0; i < 8; i++) set(8, size - 1 - i, bit(i));
    for (let i = 8; i < 15; i++) set(size - 15 + i, 8, bit(i));
    set(size - 8, 8, true);
}

/** The standard's penalty of `m` (rules N1 to N4): the mask with the lowest is drawn. */
export function penalty(m) {
    const size = m.length;
    let score = 0;
    const lines = [];
    for (let i = 0; i < size; i++) { lines.push(m[i]); lines.push(m.map(row => row[i])); }
    const finderLike = [[1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0], [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]];
    for (const line of lines) {
        for (let i = 0, run = 1; i < size; i++, run++) {
            if (i === size - 1 || line[i + 1] !== line[i]) { if (run >= 5) score += run - 2; run = 0; }
        }
        for (let i = 0; i + 11 <= size; i++) {
            for (const shape of finderLike) if (shape.every((dark, k) => line[i + k] === (dark === 1))) score += 40;
        }
    }
    let dark = 0;
    for (let r = 0; r < size; r++) for (let c = 0; c < size; c++) {
        if (m[r][c]) dark++;
        if (r + 1 < size && c + 1 < size && m[r][c] === m[r][c + 1] && m[r][c] === m[r + 1][c] && m[r][c] === m[r + 1][c + 1]) score += 3;
    }
    return score + 10 * Math.floor(Math.abs(dark * 100 / (size * size) - 50) / 5);
}

/** The module matrix of `text` (UTF-8) with `mask`, or the lowest-penalty mask when none is named; null when too long. */
export function qrMatrix(text, mask = null) {
    // UTF-8 by encodeURIComponent: a page's window may have no TextEncoder (the tests' jsdom has none).
    const bytes = [];
    encodeURIComponent(text).replace(/%([0-9A-F]{2})|./g, (one, hex) => { bytes.push(hex ? parseInt(hex, 16) : one.charCodeAt(0)); return ''; });
    const version = versionFor(bytes.length);
    if (version === null) return null;
    const words = codewords(bytes, version);
    const [base, fixed] = frame(version);
    const size = base.length;
    const placed = base.map(row => row.slice());
    let i = 0;
    for (let right = size - 1; right >= 1; right -= 2) {
        if (right === 6) right = 5;
        const upward = ((right + 1) & 2) === 0;
        for (let vert = 0; vert < size; vert++) {
            const r = upward ? size - 1 - vert : vert;
            for (const c of [right, right - 1]) {
                if (fixed[r][c] || i >= words.length * 8) continue;
                placed[r][c] = ((words[i >>> 3] >>> (7 - (i & 7))) & 1) === 1;
                i++;
            }
        }
    }
    const masked = (k) => {
        const m = placed.map((row, r) => row.map((dark, c) => (fixed[r][c] ? dark : dark !== MASKS[k](r, c))));
        drawFormat((r, c, dark) => { m[r][c] = dark; }, size, k);
        return m;
    };
    if (mask !== null) return masked(mask);
    let best = null;
    for (let k = 0; k < 8; k++) {
        const m = masked(k);
        const score = penalty(m);
        if (!best || score < best.score) best = { m, score };
    }
    return best.m;
}

/** `text` as a QR code: an <svg> of rects (one a run of dark modules in a row) on white, with a quiet zone of QR_QUIET_ZONE;
 * null when it is too long for version 10. Sized by CSS; `label` read by a screen reader. */
export function qrSvg(text, label = 'QR code of the link') {
    const m = qrMatrix(text);
    if (!m) return null;
    const side = m.length + 2 * QR_QUIET_ZONE;
    const svg = document.createElementNS(SVG, 'svg');
    const attrs = (node, values) => { for (const [k, v] of Object.entries(values)) node.setAttribute(k, String(v)); return node; };
    attrs(svg, { class: 'qr-code', viewBox: `0 0 ${side} ${side}`, role: 'img', 'aria-label': label, 'shape-rendering': 'crispEdges' });
    svg.append(attrs(document.createElementNS(SVG, 'rect'), { width: side, height: side, fill: '#fff' }));
    m.forEach((row, r) => {
        for (let c = 0; c < row.length; c++) {
            if (!row[c]) continue;
            let end = c;
            while (end + 1 < row.length && row[end + 1]) end++;
            svg.append(attrs(document.createElementNS(SVG, 'rect'), { x: c + QR_QUIET_ZONE, y: r + QR_QUIET_ZONE, width: end - c + 1, height: 1, fill: '#000' }));
            c = end;
        }
    });
    return svg;
}
