/**
 * On This Day's image export (docs/plans/on-this-day.md, cut 7; DECISIONS 2026-12-08, THE EXPORT IS AN IMAGE THE SHARER
 * SHAPES): one picture of what Today shows -- one photo, or the years the sharer picks of the day, week or month, from
 * a row of its years' pictures, several at once (owner 2026-12-11; at most EXPORT_YEARS_MAX, the first WINDOW_YEARS when
 * it opens on the window, the one year when on a year) -- square, phone (9:16) or wide (16:9), painted on a canvas with the look the page drew: today-treatment.js's
 * taped print, its tilt seeded by the card's ids and the date (none under Calm), depth, vignette and collage, over the
 * first picture's colours (today-colours.js). The painter reads the numbers the page's CSS reads: no second copy.
 *
 * What it says: a title at the top, "On This Day" and the window shown in words with no year (always, whatever the
 * sharer ticked: #4088), then each year and how long ago. The date, the caption and the names only when the sharer ticks them for this
 * one share (each off whenever the sheet opens). The names are the ones Today's reply carried (each pick's people, named
 * once beside the cards: #3977), so a person renamed since says what the page showed, and nothing is asked a photo at a
 * time. The file's name holds no
 * name and no caption, and the date only when the picture shows it. The pixels are made again on the canvas, so the file
 * carries none of the photos' metadata. A clip is its poster. Only the picks the page was given are painted, so a photo
 * hidden from Today never is, and a Today narrowed to a cloud item shares the moments of that item alone.
 *
 * Nothing is written on the server: the pictures are read (GET) as blobs and opened with createImageBitmap, which a
 * canvas reads back untainted; the file goes to the device's share sheet (navigator.share, where canShare says it takes
 * the file) or is downloaded. Each change of the sheet's choices paints again, numbered: only the last is shown, and
 * Share hands over a file already made (the share sheet needs the press itself). A picture that cannot be read or opened
 * says which, and no file is made; a share cancelled is not an error; one share at a time.
 */
import { api, failureSaid } from './api.js';
import { buildElement, replaceContent } from './dom.js';
import { holdFocus, releaseFocus } from './dialog.js';
import { photoFileUrl } from './file-addresses.js';
import { COLLAGE_MAX, DEPTH_SHADOWS, FRAME_PAD, PAPER_TINT, TAPE, collageOf, cropOf, shapeOf, tiltsOf, vignetteOf } from './today-treatment.js';
import { paletteOf } from './today-colours.js';

/** The shapes offered, [width, height] in pixels, and their words. */
export const EXPORT_SHAPES = Object.freeze({ square: [1080, 1080], mobile: [1080, 1920], desktop: [1920, 1080] });
const EXPORT_SHAPE_WORDS = { square: 'Square', mobile: 'Phone 9:16', desktop: 'Wide 16:9' };
/** The years ticked when the sheet opens on the window: the first, newest first (the wall's own order). */
export const WINDOW_YEARS = 4;
/** The most years one picture shows: each year's collage still a picture on a 1,080 px side (3 x 4 on the square). */
export const EXPORT_YEARS_MAX = 12;
/** The details a sharer may add, each off when the sheet opens. */
const EXPORT_DETAILS = [['date', 'The date'], ['caption', 'The caption'], ['names', 'Names']];
/** The copies a print is painted from, by the long side it is painted at: the thumbnail, the phone's, the stage's. */
const EXPORT_COPIES = [300, 1080, 1600];
/** Words over a photo are in the system font (DECISIONS 2026-12-07, TODAY'S CAPTIONS USE THE SYSTEM FONT). */
const EXPORT_FONT = 'system-ui, sans-serif';

/** The sheet open now, or null: one at a time. */
let exportOpen = null;

/**
 * The years the picture shows, `{ card, picks, at }` each (`at`: the first pick's place on its card, for its tilt): the
 * photo `photoId` (`focus` 'photo'), else the cards of `years` ticked, newest first, at most EXPORT_YEARS_MAX.
 */
export function exportBlocks(reply, { focus, years = [], photoId }) {
    const cards = reply ? reply.years : [];
    const collage = (card) => ({ card, picks: card.picks.slice(0, COLLAGE_MAX), at: 0 });
    if (focus === 'photo') {
        const card = cards.find(each => each.picks.some(pick => pick.id === photoId));
        return card ? [{ card, picks: card.picks.filter(pick => pick.id === photoId), at: card.picks.findIndex(pick => pick.id === photoId) }] : [];
    }
    return cards.filter(card => years.includes(card.year)).slice(0, EXPORT_YEARS_MAX).map(collage);
}

/** The years ticked when the sheet opens: on a year, that one; on a photo, its year; on the window, its first WINDOW_YEARS. */
export function yearsTicked(reply, { focus, year, photoId }) {
    const cards = reply ? reply.years : [];
    if (focus === 'year' && cards.some(card => card.year === year)) return [year];
    const held = focus === 'photo' ? cards.find(card => card.picks.some(pick => pick.id === photoId)) : null;
    return held ? [held.year] : cards.slice(0, WINDOW_YEARS).map(card => card.year);
}

/**
 * The words over a year: its year and how long ago; with `details.date` its date instead of the year alone (a photo's
 * own, a year's window), with `details.caption` its title, with `details.names` the `names` read. Nothing else reaches
 * the painter's words.
 */
export function exportLines({ card, picks }, focus, details, words, names = []) {
    const date = !details.date ? String(card.year) : focus === 'photo' ? words.when(picks[0].taken) : words.label(card.window);
    return [date, words.ago(card.ago), details.caption ? card.title : '', details.names ? names.join(', ') : ''].filter(Boolean);
}

/**
 * The window SHOWN in words, no year -- a day "June 14", a week "The week of June 14", a month "June": the page's title
 * over the stage and the picture's. What is shown, not what was asked: a fallback's week or month moves it, and the
 * nearest or busiest day names its own (the window's first day). `md` is the date asked ("MM-DD"), `scope` the width asked.
 * No years: every card says its own, and the window's span of years is the library's, not the day's.
 */
export function windowWords(reply, md, scope, words) {
    const shown = reply.fallback ? reply.fallback.shown : scope;
    const day = (shown === 'nearest' || shown === 'busiest') && reply.window ? String(reply.window.value).slice(0, 5) : md;
    return shown === 'week' ? `The week of ${words.monthDay(day)}` : shown === 'month' ? words.month(day) : words.monthDay(day);
}

/** The title over the picture: "On This Day" and the window shown (windowWords). */
export function exportTitle(reply, md, scope, words) {
    return `On This Day \u00b7 ${windowWords(reply, md, scope, words)}`;
}

/**
 * The file's name: no name, no caption; the year of a photo, or of the one year ticked of a window holding more; the date
 * only when the picture shows it, the first photo's month and day (what is shown, which a fallback moves off the date
 * asked). `held` is how many years the window holds.
 */
export function exportFileName(blocks, { focus, details }, held, stem = 'on-this-day') {
    const parts = [stem];
    const first = blocks[0];
    if (first && (focus === 'photo' || (blocks.length === 1 && held > 1))) parts.push(String(first.card.year));
    if (details.date && first) parts.push(String(first.picks[0].taken).slice(5, 10).replace(':', '-'));
    return `${parts.join('-')}.jpg`;
}

/** The margin of a picture of `size`, and the title's size and the band it takes at the top, margin above it included. */
function exportBand([width, height]) {
    const margin = Math.round(Math.min(width, height) * 0.05);
    const unit = Math.round(Math.min(width, height) * 0.065);
    return { margin, unit, band: margin + Math.round(unit * 1.3) };
}

/** The width of a card's collage on the wall, in rem: its rows are in rem (collageOf), so this gives it its own shape. */
const COLLAGE_WIDTH_REM = 22;

/** A year's collage's own shape (width / height), as the wall draws it: never stretched to a cell's (owner 2026-12-11). */
function collageAspect(picks) {
    const { rows } = collageOf(picks.length, shapeOf(picks[0]));
    return COLLAGE_WIDTH_REM / rows.split(' ').reduce((sum, row) => sum + parseFloat(row), 0);
}

/** How far a collage's box may lean from its own shape toward its cell's: its prints are cropped to their faces, never
 * stretched, so a little further fills a tall or wide cell without making strips of them. */
const COLLAGE_LEAN = 1.4;

/** The [width, height] of a collage of its own shape `aspect` as large as fits in `w` x `h`, leaning toward the cell's. */
function exportBox(w, h, aspect) {
    const shape = Math.min(aspect * COLLAGE_LEAN, Math.max(aspect / COLLAGE_LEAN, w / h));
    return w / h > shape ? [h * shape, h] : [w, w / shape];
}

/** The size of a year's words in a cell `w` x `h`, of `count` years. */
function exportUnit(count, w, h) {
    return Math.max(24, Math.round(Math.min(w, h) * (count > 1 ? 0.09 : 0.07)));
}

/** The cells' grid in a picture `width` x `height` under a title's `band`: `across`, its cells' size, its gaps. */
function exportGrid(count, across, [width, height], band) {
    const margin = Math.round(Math.min(width, height) * 0.05);
    const down = Math.ceil(count / across);
    // Under the title half a margin, between the rows of years half a margin: the years take the room (owner 2026-12-11).
    const gap = Math.round(margin / 2);
    return { across, margin, gap, w: (width - margin * (across + 1)) / across, h: (height - band - gap * down - margin) / down };
}

/**
 * The cells [x, y, width, height] the years of `aspects` (each its collage's shape) take in a picture of `size` under its
 * title's `band`: as many across as draws the smallest collage largest, each shape laid out for itself (owner 2026-12-11:
 * one layout squeezed into the wide shape made thin strips).
 */
function exportCells(aspects, size, band) {
    const count = aspects.length;
    const fitted = (grid) => {
        const head = exportUnit(count, grid.w, grid.h) * 1.8;
        return Math.min(...aspects.map(aspect => exportBox(grid.w, Math.max(1, grid.h - head), aspect).reduce((a, b) => a * b)));
    };
    let best = exportGrid(count, 1, size, band);
    for (let across = 2; across <= count; across++) {
        const grid = exportGrid(count, across, size, band);
        if (fitted(grid) > fitted(best)) best = grid;
    }
    const { across, margin, gap, w, h } = best;
    return Array.from({ length: count }, (_, i) => [margin + (i % across) * (w + margin), band + gap + Math.floor(i / across) * (h + gap), w, h]);
}

/** The slots of a card's prints in `area`: collageOf's grid, its tracks as weights, `gap` between. */
function exportSlots(picks, [x, y, w, h], gap) {
    const { areas, columns, rows } = collageOf(picks.length, shapeOf(picks[0]));
    const edges = (tracks, start, size) => {
        const weights = tracks.split(' ').map(parseFloat);
        const total = weights.reduce((sum, weight) => sum + weight, 0);
        let at = start;
        return [start, ...weights.map(weight => (at += (size * weight) / total))];
    };
    const xs = edges(columns, x, w), ys = edges(rows, y, h);
    const grid = areas.map(row => row.split(' '));
    return picks.map((_, i) => {
        const cells = grid.flatMap((row, r) => row.flatMap((name, c) => (name === 'abcde'[i] ? [[r, c]] : [])));
        const [r0, r1] = [Math.min(...cells.map(([r]) => r)), Math.max(...cells.map(([r]) => r))];
        const [c0, c1] = [Math.min(...cells.map(([, c]) => c)), Math.max(...cells.map(([, c]) => c))];
        return [xs[c0] + gap / 2, ys[r0] + gap / 2, xs[c1 + 1] - xs[c0] - gap, ys[r1 + 1] - ys[r0] - gap];
    });
}

/** One photo's print in `slot`: as large as it fits, the picture's own shape inside the frame. */
function exportFitted([x, y, w, h], aspect) {
    const [top, side, bottom] = FRAME_PAD.tape;
    const tall = (1 - 2 * side) / aspect + top + bottom;   // the print's height for a width of 1
    const width = Math.min(w, h / tall);
    return [x + (w - width) / 2, y + (h - width * tall) / 2, width, width * tall];
}

/** A failure the sheet says as it is. */
function exportFailure(message) {
    return Object.assign(new Error(message), { said: true });
}

/** The picture of `pick` for a print `px` long, read once a sheet: a blob opened as a bitmap, or a failure naming it. */
function exportPicture(session, pick, card, px) {
    const url = pick.kind === 'video' || px <= EXPORT_COPIES[0] ? api.image(pick.thumb)
        : photoFileUrl(pick, px <= EXPORT_COPIES[1] ? EXPORT_COPIES[1] : EXPORT_COPIES[2]);
    if (!session.pictures.has(url)) {
        const what = `${pick.kind === 'video' ? "A clip's poster" : 'A photo'} of ${card.year}`;
        const made = api.fetch(url).then(res => {
            if (!res.ok) throw exportFailure(`${what} could not be read (the server answered ${res.status}): no picture was made.`);
            return res.blob();
        }, () => { throw exportFailure(`${what} could not be read: the server did not answer. No picture was made.`); })
            .then(blob => createImageBitmap(blob).catch(() => {
                throw exportFailure(`${what} could not be opened as a picture: no picture was made.`);
            }));
        made.catch(() => session.pictures.delete(url));   // asked again on the next paint, not remembered as failed
        session.pictures.set(url, made);
    }
    return session.pictures.get(url);
}

/** Everyone on `picks`, each once, in the order the picks list them: the names Today's reply carried beside its cards. */
function exportNames(reply, { picks }) {
    const named = new Map(reply.people.map(person => [person.id, person.name]));
    return [...new Set(picks.flatMap(pick => pick.people))].map(id => named.get(id));
}

/** What the picture holds for the sheet's choices: its blocks' words and prints, each print's bitmap read. */
async function exportPlan(session) {
    const { choice } = session;
    const blocks = exportBlocks(session.reply, choice);
    if (!blocks.length) throw exportFailure('Today shows nothing to share here.');
    const size = EXPORT_SHAPES[choice.shape];
    const { margin, unit: titleUnit, band } = exportBand(size);
    const photo = choice.focus === 'photo';
    const aspects = blocks.map(block => (photo ? 1.5 : collageAspect(block.picks)));
    const cells = exportCells(aspects, size, band);
    const unit = exportUnit(blocks.length, cells[0][2], cells[0][3]);
    const laid = await Promise.all(blocks.map(async (block, i) => {
        const [cx, cy, cw, ch] = cells[i];
        const names = choice.details.names ? exportNames(session.reply, block) : [];
        const lines = exportLines(block, choice.focus, choice.details, session.words, names);
        const head = Math.round(unit * 1.3 + (lines.length - 1) * unit * 0.65 + unit * 0.5);
        // A collage keeps its own shape, its words over its left edge, the two in the middle of the cell.
        const [w, boxH] = photo ? [cw, ch - head] : exportBox(cw, ch - head, aspects[i]);
        const [x, y] = [cx + (cw - w) / 2, cy + (ch - head - boxH) / 2];
        const area = [x, y + head, w, boxH];
        const tilts = tiltsOf(block.card.picks.slice(0, COLLAGE_MAX), session.md, session.treatment);
        const slots = choice.focus === 'photo' ? [area] : exportSlots(block.picks, area, unit * 0.5);
        const prints = await Promise.all(block.picks.map(async (pick, j) => {
            const bitmap = await exportPicture(session, pick, block.card, Math.max(slots[j][2], slots[j][3]));
            const rect = choice.focus === 'photo' ? exportFitted(area, bitmap.width / bitmap.height) : slots[j];
            return { rect, tilt: tilts[block.at + j] || 0, bitmap, focus: pick.focus };
        }));
        return { lines, words: [x, y, w], unit, prints };
    }));
    const { colours } = paletteOf(laid[0].prints[0].bitmap, () => document.createElement('canvas'));
    const title = { lines: [session.title || exportTitle(session.reply, session.md, session.scope, session.words)], words: [margin, margin, size[0] - 2 * margin], unit: titleUnit };
    return { size, colours, title, blocks: laid };
}

/** The theme's colours a print is painted in (the page's tokens: what its CSS shows). */
function exportLook(treatment, scale) {
    const style = getComputedStyle(document.documentElement);
    const token = (name) => style.getPropertyValue(name).trim();
    return { treatment, scale, scrim: token('--scrim'), paper: token('--on-scrim'), accent: token('--accent'), words: token('--on-scrim') };
}

/** `text` cut to `width` with "..." where it does not fit. */
function exportFit(context, text, width) {
    let fitted = text;
    while (fitted.length > 4 && context.measureText(fitted).width > width) fitted = `${fitted.slice(0, -4)}...`;
    return fitted;
}

function exportPaintWords(context, { lines, words: [x, y, w], unit }, look) {
    context.save();
    context.fillStyle = look.words;
    context.shadowColor = look.scrim;
    context.shadowBlur = 2 * look.scale;
    context.textBaseline = 'top';
    let at = y;
    lines.forEach((line, i) => {
        let px = i === 0 ? unit : Math.round(unit * 0.5);
        context.font = `${i === 0 ? 600 : 400} ${px}px ${EXPORT_FONT}`;
        // The first line shrinks to fit, down to three fifths of its size, before it is cut (owner 2026-12-11: the
        // title of a week, "On This Day · The week of December 10", was cut at its size).
        const width = context.measureText(line).width;
        if (i === 0 && width > w) {
            px = Math.max(Math.round(unit * 0.6), Math.floor((px * w) / width));
            context.font = `600 ${px}px ${EXPORT_FONT}`;
        }
        context.fillText(exportFit(context, line, w), x, at + (i === 0 ? (unit - px) / 2 : 0));
        at += (i === 0 ? unit : px) * 1.3;
    });
    context.restore();
}

/** A taped print, as today.css draws one: paper, shadows, the picture cropped to its faces, the vignette, the tape. */
function exportPaintPrint(context, { rect: [x, y, w, h], tilt, bitmap, focus }, look) {
    const [top, side, bottom] = FRAME_PAD[look.treatment.frame];
    const turn = (degrees) => (degrees * Math.PI) / 180;
    context.save();
    context.translate(x + w / 2, y + h / 2);
    context.rotate(turn(tilt));
    context.translate(-w / 2, -h / 2);
    if (look.treatment.depth > 0) {
        for (const [down, blur, share] of DEPTH_SHADOWS) {
            context.save();
            Object.assign(context, { globalAlpha: share, shadowColor: look.scrim, shadowBlur: blur * look.scale, shadowOffsetY: down * look.scale, fillStyle: look.paper });
            context.fillRect(0, 0, w, h);
            context.restore();
        }
    }
    context.fillStyle = look.paper;
    context.fillRect(0, 0, w, h);
    context.save();
    Object.assign(context, { globalAlpha: PAPER_TINT, fillStyle: look.accent });
    context.fillRect(0, 0, w, h);
    context.restore();
    const pic = [w * side, w * top, w * (1 - 2 * side), h - w * (top + bottom)];
    const aspect = bitmap.width / bitmap.height, box = pic[2] / pic[3];
    const [px, py] = cropOf(focus, aspect, box);
    const sw = aspect > box ? bitmap.height * box : bitmap.width, sh = aspect > box ? bitmap.height : bitmap.width / box;
    context.drawImage(bitmap, ((bitmap.width - sw) * px) / 100, ((bitmap.height - sh) * py) / 100, sw, sh, ...pic);
    const { edge, strength } = vignetteOf(look.treatment);
    const [cx, cy] = [pic[0] + pic[2] / 2, pic[1] + pic[3] / 2];
    const shade = context.createRadialGradient(cx, cy, 0, cx, cy, Math.hypot(pic[2], pic[3]) / 2);
    shade.addColorStop(edge, 'transparent');
    shade.addColorStop(1, look.scrim);
    context.save();
    Object.assign(context, { globalAlpha: strength, fillStyle: shade });
    context.fillRect(...pic);
    context.restore();
    context.save();
    context.translate(w / 2, w * (TAPE.top + TAPE.height / 2));
    context.rotate(turn(tilt * TAPE.turn));
    const [tw, th] = [w * TAPE.width, w * TAPE.height];
    context.beginPath();
    TAPE.edge.forEach(([ex, ey], i) => context[i ? 'lineTo' : 'moveTo'](tw * (ex / 100 - 0.5), th * (ey / 100 - 0.5)));
    context.closePath();
    Object.assign(context, { globalAlpha: TAPE.accent, fillStyle: look.accent });
    context.fill();
    context.restore();
    context.restore();
}

/** Paint `plan` on `canvas`: the first picture's colours top to bottom, the title, then each year's words and prints. */
function exportPaint(canvas, plan, treatment) {
    const [width, height] = plan.size;
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    const look = exportLook(treatment, Math.min(width, height) / 540);
    const ground = context.createLinearGradient(0, 0, 0, height);
    plan.colours.forEach((colour, i) => ground.addColorStop(i / (plan.colours.length - 1), colour));
    context.fillStyle = ground;
    context.fillRect(0, 0, width, height);
    exportPaintWords(context, plan.title, look);
    for (const block of plan.blocks) {
        block.prints.forEach(print => exportPaintPrint(context, print, look));
        exportPaintWords(context, block, look);
    }
}

/** The sheet's line: what it is doing, or what failed (`problem`). */
function exportSay(session, text, problem = false) {
    const said = session.sheet.querySelector('.today-export-said');
    said.textContent = text;
    said.classList.toggle('problem', problem);
}

/** Can this device's share sheet take `file`? Else Share is a download. */
function exportShares(file) {
    const { navigator } = window;
    return Boolean(file && navigator.share && navigator.canShare && navigator.canShare({ files: [file] }));
}

function exportButton(session) {
    const button = session.sheet.querySelector('.today-export-go');
    button.disabled = !session.file || session.sharing;
    button.textContent = exportShares(session.file) ? 'Share' : 'Download';
}

/** Paint the sheet's choices again; only the last asked is shown and made the file. */
async function exportRender(session) {
    const asked = ++session.asked;
    const current = () => asked === session.asked && exportOpen === session;
    session.file = null;
    exportButton(session);
    exportSay(session, 'Making the picture...');
    try {
        const plan = await exportPlan(session);
        if (!current()) return;
        const canvas = document.createElement('canvas');
        exportPaint(canvas, plan, session.treatment);
        const blob = await new Promise((resolve, reject) => {
            canvas.toBlob(made => (made ? resolve(made) : reject(new Error('no image'))), 'image/jpeg', 0.92);
        });
        if (!current()) return;
        const name = exportFileName(exportBlocks(session.reply, session.choice), session.choice, session.reply.years.length, session.stem);
        session.file = new File([blob], name, { type: 'image/jpeg' });
        replaceContent(session.sheet.querySelector('.today-export-preview'), canvas);
        exportSay(session, '');
    } catch (err) {
        if (!current()) return;
        replaceContent(session.sheet.querySelector('.today-export-preview'));
        exportSay(session, failureSaid(err, `This browser would not make the picture (${err.name || err.message}): nothing was saved.`), true);
    }
    exportButton(session);
}

/** How long a second press of Download, on the file just saved, is the same press (ms). */
const DOWNLOAD_ONCE_MS = 1000;

/** Share the file made, or download it; a share sheet closed without sharing is said, not shown as a failure. */
function exportGo(session) {
    const file = session.file;
    if (!file || session.sharing) return;
    if (!exportShares(file)) {
        // one press saves once: a second press of the same file within a moment is a double click (#3981)
        if (session.savedFile === file && Date.now() - session.savedAt < DOWNLOAD_ONCE_MS) return;
        session.savedFile = file;
        session.savedAt = Date.now();
        const url = URL.createObjectURL(file);
        session.urls.push(url);
        const link = buildElement('a', { attrs: { href: url, download: file.name } });
        document.body.append(link);
        link.click();
        link.remove();
        exportSay(session, `Downloading ${file.name}.`);
        return;
    }
    session.sharing = true;
    exportButton(session);
    window.navigator.share({ files: [file] }).then(() => exportSay(session, 'Shared.'), (err) => {
        if (err && err.name === 'AbortError') exportSay(session, 'Not shared.');
        else exportSay(session, `Not shared: ${(err && err.message) || 'the share sheet failed'}.`, true);
    }).finally(() => {
        session.sharing = false;
        if (exportOpen === session) exportButton(session);
    });
}

/** Is the sheet open: what is under it (a print shown large) does not move. */
export function exportIsOpen() {
    return exportOpen !== null;
}

/** Put the sheet away: a paint still out is dropped, the bitmaps and the downloads' addresses let go. */
export function closeExport() {
    const session = exportOpen;
    if (!session) return;
    exportOpen = null;
    session.asked += 1;
    for (const made of session.pictures.values()) made.then(bitmap => bitmap.close && bitmap.close(), () => {});
    session.urls.forEach(url => URL.revokeObjectURL(url));
    releaseFocus(session.sheet);
    session.sheet.remove();
}

/** A year of the window to tick: its first pick's thumbnail and the year, a checkbox. */
function exportYearTile(card, ticked, words) {
    const [first] = card.picks;
    return buildElement('label', { className: 'today-export-tile', title: `${card.year}, ${words.ago(card.ago)}` }, [
        buildElement('input', { attrs: { type: 'checkbox', name: 'today-export-year', value: card.year, checked: ticked } }),
        first ? buildElement('img', { attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(first.thumb) } }) : null,
        buildElement('span', { text: card.year }),
    ]);
}

/** The years' boxes as the choice says: ticked, and the rest not offered once EXPORT_YEARS_MAX are. */
function exportShowYears(session) {
    const boxes = [...session.sheet.querySelectorAll('[name="today-export-year"]')];
    const full = session.choice.years.length >= EXPORT_YEARS_MAX;
    for (const box of boxes) {
        box.checked = session.choice.years.includes(Number(box.value));
        box.disabled = full && !box.checked;
    }
}

function exportChoices(session, scope) {
    const radio = (group, value, text, checked) => buildElement('label', { className: 'today-export-choice' }, [
        buildElement('input', { attrs: { type: 'radio', name: `today-export-${group}`, value, checked } }), ` ${text}`]);
    const { choice } = session;
    const photo = exportBlocks(session.reply, { focus: 'photo', photoId: choice.photoId }).length > 0;
    const cards = session.reply.years;
    const many = cards.length > 1;
    return [
        buildElement('fieldset', {}, [buildElement('legend', { text: 'Show' }),
            photo ? radio('focus', 'photo', 'This photo', choice.focus === 'photo') : null,
            radio('focus', 'years', many ? `Years of the ${scope}` : `The ${scope}`, choice.focus === 'years'),
            many ? buildElement('div', { className: 'today-export-years', attrs: { role: 'group', 'aria-label': `The years, up to ${EXPORT_YEARS_MAX}` } },
                cards.map(card => exportYearTile(card, choice.years.includes(card.year), session.words))) : null,
            many ? buildElement('div', { className: 'today-export-all' }, [
                buildElement('button', { className: 'today-export-every', text: cards.length > EXPORT_YEARS_MAX ? `The newest ${EXPORT_YEARS_MAX}` : 'All', attrs: { type: 'button' } }),
                buildElement('button', { className: 'today-export-newest', text: 'Newest only', attrs: { type: 'button' } }),
            ]) : null]),
        buildElement('fieldset', {}, [buildElement('legend', { text: 'Shape' }),
            ...Object.entries(EXPORT_SHAPE_WORDS).map(([value, text]) => radio('shape', value, text, choice.shape === value))]),
        buildElement('fieldset', {}, [buildElement('legend', { text: 'Add' }),
            ...EXPORT_DETAILS.map(([value, text]) => buildElement('label', { className: 'today-export-choice' }, [
                buildElement('input', { attrs: { type: 'checkbox', name: 'today-export-detail', value } }), ` ${text}`]))]),
    ];
}

/**
 * Open the sheet over the page: `reply` the Today reply drawn, `md` the date asked ("MM-DD", which seeds the tilts as the
 * wall's), `treatment` the page's (Calm under reduced motion), `scope` its width's word ("day", "week", "month"), `focus` what it starts on
 * ('photo' with `photoId`, 'year' with `year`, 'window'), and `words` the page's ways of saying a card's distance
 * (`ago`), a window (`label`), a photo's date (`when`), and a month-day and a month for the title (`monthDay`, `month`). Asked again while open: the sheet open stays.
 * Recent shares a folder so (recent-wall.js): its `title` over the picture in place of Today's, its file named from `stem`.
 */
export function openExport({ reply, md, treatment, scope, focus = 'window', photoId = null, year = null, words, title = '', stem = 'on-this-day' }) {
    if (exportOpen || !reply || !reply.years.length) return;
    const session = {
        reply, md, treatment, scope, words, title, stem, asked: 0, file: null, sharing: false, pictures: new Map(), urls: [],
        choice: {
            focus: focus === 'photo' ? 'photo' : 'years', photoId, years: yearsTicked(reply, { focus, year, photoId }),
            shape: 'square', details: { date: false, caption: false, names: false },
        },
    };
    session.sheet = buildElement('div', { className: 'today-export', attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Share as a picture' } }, [
        buildElement('div', { className: 'today-export-box' }, [
            buildElement('div', { className: 'today-export-preview' }),
            buildElement('form', { className: 'today-export-form' }, exportChoices(session, scope)),
            buildElement('p', { className: 'today-export-said', attrs: { role: 'status' } }),
            buildElement('div', { className: 'today-export-buttons' }, [
                buildElement('button', { className: 'today-export-close', text: 'Close', attrs: { type: 'button' } }),
                buildElement('button', { className: 'today-export-go btn-primary', text: 'Share', attrs: { type: 'button' } }),
            ]),
        ]),
    ]);
    const form = session.sheet.querySelector('form');
    const yearsPicked = (years) => {
        // a year ticked is the years asked for: a tick alone shows nothing under "This photo" (#3984); one year at least
        form.querySelector('[name="today-export-focus"][value="years"]').checked = true;
        session.choice.years = years.length ? years : session.choice.years;
        exportShowYears(session);
    };
    form.addEventListener('change', (event) => {
        if (event.target.name === 'today-export-year') {
            yearsPicked([...form.querySelectorAll('[name="today-export-year"]:checked')].map(box => Number(box.value)));
        }
        const ticked = new Set([...form.querySelectorAll('[name="today-export-detail"]:checked')].map(box => box.value));
        Object.assign(session.choice, {
            focus: form.querySelector('[name="today-export-focus"]:checked').value,
            shape: form.querySelector('[name="today-export-shape"]:checked').value,
            details: { date: ticked.has('date'), caption: ticked.has('caption'), names: ticked.has('names') },
        });
        exportRender(session);
    });
    const choose = (years) => {
        yearsPicked(years);
        form.dispatchEvent(new Event('change'));
    };
    const every = form.querySelector('.today-export-every');
    if (every) every.addEventListener('click', () => choose(session.reply.years.slice(0, EXPORT_YEARS_MAX).map(card => card.year)));
    const newest = form.querySelector('.today-export-newest');
    if (newest) newest.addEventListener('click', () => choose([session.reply.years[0].year]));
    form.addEventListener('submit', event => event.preventDefault());
    session.sheet.querySelector('.today-export-close').addEventListener('click', closeExport);
    session.sheet.querySelector('.today-export-go').addEventListener('click', () => exportGo(session));
    exportOpen = session;
    exportShowYears(session);
    document.body.append(session.sheet);
    holdFocus(session.sheet, { cancel: closeExport });
    exportRender(session);
}
