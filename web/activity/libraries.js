// Libraries: a row a library, opening to what needs you, its sync, its folders to review with their list and its
// snapshots. Its photos, schema and last snapshot are /api/activity/libraries', asked when the tab is shown and by Try
// again; its sync is /api/activity/sync's once read, its snapshots' list /api/activity/snapshots', what runs in it Now's
// and what needs you the jobs'. Sync now is the sync job's Run now (jobs.js gives the control: its route, its
// confirmation). The table is drawn again when what it shows changes, a row opened staying open and the keyboard's
// focus on the button it was on.
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { answerOf } from './common/poll.js';
import { ago, bytes } from './format.js';
import { snapshotsOf } from './snapshots.js';
import { state } from './state.js';
import { notAnswering, syncOf } from './sync.js';
import { badge, cell, fill, none, readAt, rowsTable } from './view.js';

const COLUMNS = ['Library', 'Photos', 'In step with its folders', 'Now', 'Last snapshot', 'Schema', 'Needs you'];

/** A load of the section `part`, kept in the state and drawn in the rows. */
function loading(part) {
    return answerOf(api.site.json(`/api/activity/${part}`)).then(data => {
        if (!data || data.success === false) return data;
        state[part] = data;
        renderLibraries();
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

/** What needs you in the library: the jobs' answer, as Needs you is drawn from, or, not read, the row's. */
function needsOf(row) {
    if (!state.jobs) return row.needs || [];
    return state.jobs.needs_you.flatMap(group => (group.items || [])
        .filter(item => item.library === row.name).map(item => ({ kind: group.kind, job: item.job, sentence: item.sentence })));
}

const notRead = () => buildElement('span', { className: 'detail', text: 'not read' });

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

/** A part of an opened row: its heading, what stands beside it, and what is under it. */
function part(title, beside, content) {
    return buildElement('div', { className: 'library-part', data: { part: title } }, [
        buildElement('div', { className: 'fact' }, [buildElement('h3', { text: title }), ...beside]), ...content]);
}

function needsPart(row) {
    const needs = needsOf(row);
    if (!needs.length && !row.error) return null;
    return part('Needs you', [], [
        row.error ? buildElement('p', { className: 'error', text: `Could not read this library: ${row.error}` }) : null,
        ...needs.map(need => buildElement('p', { text: `${need.job}: ${need.sentence}` })),
    ]);
}

/** The library's folders to review, its roots walked for them now: one walk at a time, a second press sending nothing. */
function listReview(name) {
    if ((state.review[name] || {}).asking) return;
    state.review[name] = { asking: true };
    renderLibraries();
    api.inLibrary(name).json('/api/sync/review').then(answer => {
        state.review[name] = answer && answer.folders ? { folders: answer.folders }
            : { error: (answer && answer.error) || 'the server did not answer' };
    }, err => {
        state.review[name] = { error: err.message || String(err) };
    }).then(renderLibraries);
}

function reviewList(read) {
    if (!read) return null;
    if (read.asking) return none('Looking through its folders...');
    if (read.error) return buildElement('p', { className: 'error', text: `Could not list them: ${read.error}` });
    if (!read.folders.length) return none('No folders to review.');
    return buildElement('ul', { className: 'roots review-list' }, read.folders.map(folder => buildElement('li', {}, [
        buildElement('span', { className: 'path', text: folder.path }),
        buildElement('span', { className: 'detail', text: count(folder.photos, 'photo') }),
    ])));
}

function reviewPart(row) {
    const { review_folders: review } = inStep(row);
    const sync = named(state.sync, row.name);
    const read = state.review[row.name];
    const list = buildElement('button', { className: 'btn list-review', text: read ? 'List them again' : 'List them',
                                          attrs: { type: 'button' } });
    list.addEventListener('click', () => listReview(row.name));
    return part('Folders to review', [
        buildElement('span', { text: review === undefined ? 'not read' : review === null ? 'not counted yet' : String(review) }),
        review === 0 ? null : list,
        review && sync ? buildElement('a', { className: 'link', text: 'Review on the Faces page',
                                             attrs: { href: sync.review_url, target: '_blank', rel: 'noopener' } }) : null,
    ], [reviewList(read)]);
}

function detailRow(row) {
    const sync = named(state.sync, row.name);
    const snapshots = named(state.snapshots, row.name);
    const read = snapshots && !snapshots.error;
    return buildElement('tr', { className: 'library-detail', data: { library: row.name } }, [
        buildElement('td', { attrs: { colspan: COLUMNS.length } }, [
            needsPart(row),
            part('Sync', state.runControls ? state.runControls('sync', row.name, 'libraries') : [],
                 sync ? syncOf(sync) : [none('Not read yet.')]),
            reviewPart(row),
            part('Snapshots', read ? [buildElement('span', { className: 'detail', text: bytes(snapshots.bytes) })] : [],
                 snapshots ? snapshotsOf(snapshots) : [none('Not read yet.')]),
        ]),
    ]);
}

function libraryRows(row) {
    const said = [stepCell, nowCell, snapshotCell, schemaCell, needsCell];
    return [
        buildElement('tr', { className: 'library-row', data: { library: row.name } }, [
            cell('Library', opener(row.name)),
            cell('Photos', row.photos === undefined ? notRead() : row.photos.toLocaleString('en-US')),
            ...said.map((say, at) => cell(COLUMNS[at + 2], ...say(row))),
        ]),
        state.opened[row.name] ? detailRow(row) : null,
    ];
}

/** Where a control stands in its row: the part of the opened row it is in ('' for the row itself) and its place there. */
function placeOf(body, on) {
    const row = on.closest('tr[data-library]');
    const part = on.closest('.library-part');
    const group = part ? part.dataset.part : '';
    const among = [...row.querySelectorAll('button, a')].filter(each => (each.closest('.library-part') ? each.closest('.library-part').dataset.part : '') === group);
    return { library: row.dataset.library, group, at: among.indexOf(on) };
}

/** The keyboard's focus, in the table drawn again, on the control that stands in the place it was (a button that gave way
 *  to another there -- Sync now to Run -- keeps it), else the first in its part, or its row's opener, or the tab. */
function focusAgain(body, was) {
    const mine = [...body.querySelectorAll('tr[data-library] button, tr[data-library] a')]
        .filter(each => each.closest('tr[data-library]').dataset.library === was.library);
    const inGroup = mine.filter(each => (each.closest('.library-part') ? each.closest('.library-part').dataset.part : '') === was.group);
    const same = inGroup[Math.min(was.at, inGroup.length - 1)] || mine[0] || body.closest('[role="tabpanel"]');
    same.focus({ preventScroll: true });
}

/** Show what state.libraries holds, with what the sync, the snapshots, Now and the jobs last said of each. */
export function renderLibraries() {
    if (!state.libraries) return;
    const body = document.getElementById('libraries-body');
    const rows = state.libraries.libraries;
    const children = [
        state.sync && !state.sync.watching
            ? none('The folder watcher is not running in this server; the daily sync keeps each library in step.') : null,
        rows.length ? rowsTable(COLUMNS, rows.flatMap(libraryRows)) : none('No libraries.'),
        state.snapshots ? buildElement('p', { className: 'total', text: `Snapshots, all together: ${bytes(state.snapshots.bytes)}` }) : null,
    ].filter(Boolean);
    const drawn = children.map(child => child.outerHTML).join('');
    if (drawn === state.librariesDrawn) return;
    state.librariesDrawn = drawn;
    const on = body.contains(document.activeElement) ? document.activeElement : null;
    const was = on && placeOf(body, on);
    fill(body, ...children);
    if (was) focusAgain(body, was);
}
