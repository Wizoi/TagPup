// Libraries: a row a library, opening to what needs you, its sync, its folders to review and its snapshots. Its photos
// and their size as indexed, its file's size, its schema and last snapshot are /api/activity/libraries', asked when the
// tab is shown and by Try again; its sync and its
// folders to review are /api/activity/sync's once read, its snapshots' list /api/activity/snapshots', what runs in it
// Now's and what needs you the jobs'. Sync now is the sync job's Run now (jobs.js gives the control: its route, its
// confirmation), and what looks for folders to review again. Each folder to review has Include and Ignore, a press sent
// once. `?review=<library>` (Needs attention's Review folders) opens that row at them, once. The table is drawn again
// when what it shows changes, a row opened staying open and the keyboard's focus on the button it was on.
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { answerOf, askAgain, askAgainIfAsked } from './common/poll.js';
import { ago, bytes } from './format.js';
import { snapshotsOf } from './snapshots.js';
import { state } from './state.js';
import { notAnswering, syncOf } from './sync.js';
import { badge, cell, fill, none, readAt, rowsTable } from './view.js';

const COLUMNS = ['Library', 'Photos', 'Database', 'In step with its folders', 'Now', 'Last snapshot', 'Schema',
                 'Needs you'];

/** A load of the section `part`, kept in the state and drawn in the rows. */
function loading(part) {
    return answerOf(api.site.json(`/api/activity/${part}`)).then(data => {
        if (!data || data.success === false) return data;
        state[part] = data;
        if (part === 'sync') forgetSettled(data);
        renderLibraries();
        openAsked();
        if (part === 'libraries') readAt('libraries');
        return data;
    });
}

/** Read a row a library. */
export function loadLibraries() {
    return loading('libraries');
}

/** Read each library's syncs. */
export function loadSync() {
    return loading('sync');
}

/** Read each library's snapshots. */
export function loadSnapshots() {
    return loading('snapshots');
}

/** The library `name` of a section's last answer, or null: not read yet, or it has none. */
function named(data, name) {
    return ((data && data.libraries) || []).find(each => each.name === name) || null;
}

/** Where the row's sync is said: the sync's own answer, or, not read, the row's. */
function inStep(row) {
    const sync = named(state.sync, row.name);
    return sync && !sync.error ? sync : row;
}

/** What needs you in the library: the jobs' answer, or, not read, the row's. */
function needsOf(row) {
    if (!state.jobs) return row.needs || [];
    return state.jobs.needs_you.flatMap(group => (group.items || [])
        .filter(item => item.library === row.name).map(item => ({ kind: group.kind, job: item.job, sentence: item.sentence })));
}

const notRead = () => buildElement('span', { className: 'detail', text: 'not read' });

/** The bytes the library's file takes with its `-wal`, or undefined when its file could not be looked at. Every row
 *  has its `database` (home_status._row). */
const onDisk = row => (!row.database.error ? row.database.bytes + row.database.wal_bytes : undefined);

/** The sum of `values`, a number of bytes each or undefined where it was not read, as said: "at least" when some were
 *  not read, "not read" when none was; never 0 for a size not read. */
function summed(values) {
    const read = values.filter(value => typeof value === 'number');
    if (!read.length) return 'not read';
    const said = bytes(read.reduce((all, value) => all + value, 0));
    return read.length < values.length ? `at least ${said}` : said;
}

/** Its photos and their size as indexed, which the server reads together or not at all (home_status._held). */
function photosCell(row) {
    if (row.photos === undefined) return [notRead()];
    return [row.photos.toLocaleString('en-US'),
            buildElement('span', { className: 'detail', text: ` \u00b7 ${bytes(row.photos_bytes)} as indexed` })];
}

function databaseCell(row) {
    const size = onDisk(row);
    if (size === undefined) return [buildElement('span', { className: 'detail', text: 'not read', title: row.database.error })];
    return [bytes(size)];
}

function stepCell(row) {
    const { roots, last_in_step: last } = inStep(row);
    if (!roots) return [notRead()];
    return [
        buildElement('span', { text: ago(last), title: last || '' }), ' ',
        ...roots.filter(root => !root.there).map(root => (root.answering === false ? badge(notAnswering(root), 'busy')
            : badge('a folder is missing', 'bad'))),
    ];
}

function nowCell(row) {
    const words = row.error ? null : state.running[row.name];
    if (!words) return [notRead()];
    return words.length ? words.map(text => buildElement('div', { text })) : [buildElement('span', { className: 'detail', text: 'idle' })];
}

function snapshotCell(row) {
    if (!row.snapshots) return [notRead()];
    const { last, kept } = row.snapshots;
    return last ? [buildElement('span', { text: ago(last), title: last }),
                   buildElement('span', { className: 'detail', text: ` (${kept} kept)` })] : ['none yet'];
}

function schemaCell(row) {
    if (!row.schema) return [notRead()];
    return [`${row.schema.version} `, row.schema.pending ? badge(`${row.schema.pending} to migrate`, 'busy') : null];
}

function count(number, what) {
    return `${number.toLocaleString('en-US')} ${what}${number === 1 ? '' : 's'}`;
}

function needsCell(row) {
    const review = inStep(row).review_folders;
    const said = [row.error ? badge('cannot be read', 'bad') : null,
                  ...needsOf(row).map(need => badge(`${need.job}: ${need.kind}`, 'bad')),
                  review ? badge(`${count(review, 'folder')} to review`, 'busy') : null].filter(Boolean);
    return said.length ? said : ['-'];
}

function opener(name) {
    const open = !!state.opened[name];
    const button = buildElement('button', { className: 'link open-library', text: name,
                                            attrs: { type: 'button', 'aria-expanded': open ? 'true' : 'false' } });
    button.addEventListener('click', () => {
        state.opened[name] = !open;
        renderLibraries();
    });
    return button;
}

/** A part of an opened row: the key it is found by, its heading, what stands beside it, and what is under it. */
function part(key, title, beside, content) {
    return buildElement('div', { className: 'library-part', data: { part: key } }, [
        buildElement('div', { className: 'fact' }, [buildElement('h3', { text: title }), ...beside]), ...content]);
}

/** The part of an opened row saying what of its file's size is its `-wal`, only while it is above 0. Not what waits
 *  to be written into the file: a checkpoint writes the log's pages there and starts it again from the top, never
 *  shrinking it, so it keeps its size until the last process that has the library open closes it. */
function databasePart(row) {
    if (!(onDisk(row) !== undefined && row.database.wal_bytes > 0)) return null;
    return part('database', 'Database', [], [
        buildElement('p', { text: `${bytes(onDisk(row))}, of it ${bytes(row.database.wal_bytes)} in its write-ahead log` })]);
}

function needsPart(row) {
    const needs = needsOf(row);
    if (!needs.length && !row.error) return null;
    return part('needs', 'Needs you', [], [
        row.error ? buildElement('p', { className: 'error', text: `Could not read this library: ${row.error}` }) : null,
        ...needs.map(need => buildElement('p', { text: `${need.job}: ${need.sentence}` })),
    ]);
}

const pressKey = (library, folder) => `${library}|${folder}`;

/** Forget what was pressed on each folder its library, read, no longer lists. */
function forgetSettled(sync) {
    for (const [key, press] of state.pressed) {
        const { review } = named(sync, press.library) || {};
        if (review && !review.folders.some(folder => folder.path === press.folder)) state.pressed.delete(key);
    }
}

/**
 * Include or Ignore (`what`) a folder to review of `library`: one request a folder, both its buttons gone from the press
 * until an answer no longer lists it (an answer asked before the press still does), or the press is refused.
 */
function settle(library, folder, what) {
    const before = state.pressed.get(pressKey(library, folder));
    if (before && !before.refused) return;
    const press = { library, folder, what, refused: '' };
    state.pressed.set(pressKey(library, folder), press);
    renderLibraries();
    const refused = why => {
        press.refused = `Could not ${what} it: ${why || 'the server did not answer'}`;
        renderLibraries();
    };
    api.inLibrary(library).json(`/api/sync/review/${what}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder }),
    }).then(answer => {
        if (!answer || !answer.success) refused(answer && answer.error);
        else askAgain('sync', 'now').then(() => askAgainIfAsked('attention'));   // an Include queues an index: Now's
    }, err => refused(err.message));
}

function settleButton(library, folder, what, text, title) {
    const why = what === 'ignore' ? folder.ignore_refused : null;
    const button = buildElement('button', { className: 'btn', text, title: why || title, data: { does: what },
                                            attrs: { type: 'button', disabled: !!why, 'aria-label': `${text} ${folder.path}` } });
    // A double click's second click may land on the next folder's button, moved up into the place of the one settled.
    button.addEventListener('click', event => {
        if (event.detail < 2) settle(library, folder.path, what);
    });
    return button;
}

const SETTLING = { include: 'Adding it to the library...', ignore: 'Ignoring it...' };

function reviewLine(library, folder) {
    const press = state.pressed.get(pressKey(library, folder.path));
    const settling = press && !press.refused;
    return buildElement('li', { data: { folder: folder.path }, attrs: { tabindex: '-1' } }, [
        buildElement('span', { className: 'path', text: folder.path }),
        buildElement('span', { className: 'detail', text: count(folder.photos, 'photo') }),
        ...(settling ? [buildElement('span', { className: 'detail', text: SETTLING[press.what] })] : [
            settleButton(library, folder, 'include', 'Include', 'Add this folder and its subfolders to the library'),
            settleButton(library, folder, 'ignore', 'Ignore', 'Never offer this folder, or one under it, again'),
            folder.ignore_refused
                ? buildElement('span', { className: 'detail', text: `Cannot be ignored: ${folder.ignore_refused}` }) : null,
            press ? buildElement('span', { className: 'said bad', text: press.refused }) : null,
        ]),
    ]);
}

function reviewPart(row) {
    const sync = named(state.sync, row.name);
    const read = sync && !sync.error;
    const review = read ? sync.review : null;
    const looked = review ? `Looked for at ${review.looked_for.slice(0, 16)}. Sync now looks again.` : '';
    const some = review && review.folders.length;
    const built = part('review', 'Folders to review', [!read ? notRead() : some ? buildElement('span', { text: String(some) }) : null], [
        !read ? null
            : !review ? none('Not counted yet. Sync now looks for them.')
                : !some ? none(`None: every folder found is in the library or ignored. ${looked}`)
                    : buildElement('p', { className: 'detail', text: `${looked} Include adds a folder and its subfolders to the `
                        + 'library; an Ignore can be undone in History.' }),
        some ? buildElement('ul', { className: 'roots review-list' }, review.folders.map(folder => reviewLine(row.name, folder))) : null,
    ]);
    built.tabIndex = -1;   // where Review folders leads, and where the focus goes when the folder it was on is settled
    return built;
}

function detailRow(row) {
    const sync = named(state.sync, row.name);
    const snapshots = named(state.snapshots, row.name);
    const read = snapshots && !snapshots.error;
    return buildElement('tr', { className: 'library-detail', data: { library: row.name } }, [
        buildElement('td', { attrs: { colspan: COLUMNS.length } }, [
            needsPart(row),
            databasePart(row),
            part('sync', 'Sync', state.runControls ? state.runControls('sync', row.name) : [],
                 sync ? syncOf(sync) : [none('Not read yet.')]),
            reviewPart(row),
            part('snapshots', 'Snapshots', read ? [buildElement('span', { className: 'detail', text: bytes(snapshots.bytes) })] : [],
                 snapshots ? snapshotsOf(snapshots) : [none('Not read yet.')]),
        ]),
    ]);
}

function libraryRows(row) {
    const said = [photosCell, databaseCell, stepCell, nowCell, snapshotCell, schemaCell, needsCell];
    return [
        buildElement('tr', { className: 'library-row', data: { library: row.name } }, [
            cell('Library', opener(row.name)),
            ...said.map((say, at) => cell(COLUMNS[at + 1], ...say(row))),
        ]),
        state.opened[row.name] ? detailRow(row) : null,
    ];
}

const partOf = control => (control.closest('.library-part') ? control.closest('.library-part').dataset.part : '');

/** Where the focus stands in its row: the part of the opened row it is in ('' for the row itself) and its place there, and
 *  the folder to review it is on with which of its buttons. */
function placeOf(on) {
    const row = on.closest('tr[data-library]');
    const group = partOf(on);
    const line = on.closest('li[data-folder]');
    const among = [...row.querySelectorAll('button, a')].filter(each => partOf(each) === group);
    return { library: row.dataset.library, group, at: among.indexOf(on), folder: line && line.dataset.folder, does: on.dataset.does };
}

/** The focus, in the table drawn again, on the control that stands in the place it was (a button that gave way to another
 *  there -- Sync now to Run -- keeps it), else the first in its part, or its row's opener, or the tab. On a folder to
 *  review: the same button of the same folder, else its line, else the part -- never another folder's button, which the
 *  key pressed again would press. */
function focusAgain(body, was) {
    const mine = selector => [...body.querySelectorAll(selector)]
        .filter(each => each.closest('tr[data-library]').dataset.library === was.library);
    const line = was.folder && mine('li[data-folder]').find(each => each.dataset.folder === was.folder);
    const button = line && was.does && line.querySelector(`[data-does="${was.does}"]`);
    const within = (was.folder || was.at < 0) && mine('.library-part').find(each => each.dataset.part === was.group);
    const controls = mine('button, a');
    const inGroup = controls.filter(each => partOf(each) === was.group);
    const same = button || line || within || inGroup[Math.min(was.at, inGroup.length - 1)] || controls[0]
        || body.closest('[role="tabpanel"]');
    same.focus({ preventScroll: true });
}

/** The row the address asks for (`?review=<library>`), once the libraries and their folders to review have been read:
 *  opened, the focus on them, and the asking taken out of the address, so neither a poll nor a reload does it again. They
 *  are kept in view (keepInView) until the admin scrolls, clicks or types, and brought back once the page's fonts are in.
 *  A library there is not opens nothing. */
function openAsked() {
    if (state.reviewAsked === null || !state.libraries || !state.sync) return;
    const name = state.reviewAsked;
    state.reviewAsked = null;
    const address = new URL(window.location.href);
    address.searchParams.delete('review');
    window.history.replaceState(window.history.state, '', address);
    if (!named(state.libraries, name)) return;
    state.opened[name] = true;
    state.landing = name;
    for (const does of ['wheel', 'touchmove', 'pointerdown', 'keydown']) {
        window.addEventListener(does, () => { state.landing = null; }, { once: true, passive: true });
    }
    renderLibraries();
    reviewPartOf(name).focus({ preventScroll: true });
    document.fonts.ready.then(keepInView);
}

/** The folders to review of the library `name`, in its row, open. */
function reviewPartOf(name) {
    return [...document.querySelectorAll('#libraries-body [data-part="review"]')]
        .find(each => each.closest('tr').dataset.library === name);
}

/** The folders to review the address asked for, scrolled into view after each draw until all that the row shows has been
 *  read and drawn in the page's own fonts: what is above them grows as the jobs and Now answer, and as IBM Plex replaces
 *  the fallback (the paths rewrap: 15px at a phone's width with a longer home folder, #5879), and pushed them below a
 *  phone's window. */
function keepInView() {
    if (state.landing === null) return;
    const asked = reviewPartOf(state.landing);
    if (asked) asked.scrollIntoView({ block: 'nearest' });
    const drawn = state.now && state.jobs && state.snapshots && document.fonts.status === 'loaded';
    if (!asked || drawn) state.landing = null;
}

/** Show what state.libraries holds, with what the sync, the snapshots, Now and the jobs last said of each. */
export function renderLibraries() {
    if (!state.libraries) return;
    draw();
    keepInView();
}

/** What every library takes, their photos as indexed and the snapshots, below the rows. The snapshots are their own
 *  ask, beside the libraries': until it has answered they are "not read yet", as in an opened row. */
function totalOf(rows) {
    const photos = summed(rows.map(row => row.photos_bytes));
    return `Libraries ${summed(rows.map(onDisk))}, their photos ${photos}${photos === 'not read' ? '' : ' as indexed'}, `
        + `snapshots ${state.snapshots ? bytes(state.snapshots.bytes) : 'not read yet'}`;
}

function draw() {
    const body = document.getElementById('libraries-body');
    const rows = state.libraries.libraries;
    const children = [
        state.sync && !state.sync.watching
            ? none('The folder watcher is not running in this server; the daily sync keeps each library in step.') : null,
        rows.length ? rowsTable(COLUMNS, rows.flatMap(libraryRows)) : none('No libraries.'),
        rows.length ? buildElement('p', { className: 'total', text: totalOf(rows) }) : null,
    ].filter(Boolean);
    const drawn = children.map(child => child.outerHTML).join('');
    if (drawn === state.librariesDrawn) return;
    state.librariesDrawn = drawn;
    const on = body.contains(document.activeElement) ? document.activeElement : null;
    const was = on && placeOf(on);
    fill(body, ...children);
    if (was) focusAgain(body, was);
}
