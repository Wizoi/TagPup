// Storage, on the Resources tab (GET /api/activity/storage, tagpup.services.storage.look; docs/plans/storage-view.md,
// SV4): a row for every folder TagPup fills on its own beside the libraries, in the reply's order and words -- its path,
// its size, its files, its oldest item and its disk's free space -- with the lines the reply gives under it (each
// library's snapshots and cache, each folder of copies made before a repair), and the holding row opening to each
// gathering a held file waits for, linked in its library (web/common/rail.js pageAddress). A folder that could not be
// read says why, never 0; a walk cut short or a part refused says "at least" and why. Asked once when the tab is first
// shown, at Look again (sent once, its button disabled while it is on its way), and on the tab's half-minute poll
// (resources.js loadResources) only while the page has no whole answer: none yet, a look under way, or the last ask
// unanswered. The server keeps a walk 5 minutes, and "as of" says when it looked. A page newer than its server (a 404)
// says to reload after the update.
import { api, failureSaid } from './common/api.js';
import { buildElement } from './common/dom.js';
import { viewAddress } from './common/library.js';
import { pageAddress } from './common/rail.js';
import { state } from './state.js';
import { bytes } from './format.js';
import { badge, cell, fill, none, rowsTable } from './view.js';

const STORAGE = '/api/activity/storage';

/** What a page newer than its server says: the route is not there yet. */
export const OLDER_SERVER = 'This server is older than the page: reload after the update.';

const COLUMNS = ['Folder', 'Size', 'Files', 'Oldest', 'Its disk'];

function files(number) {
    return `${Number(number).toLocaleString('en-US')} file${number === 1 ? '' : 's'}`;
}

/** The page holds a whole answer: a look's, not one given while another was under way, and the last ask answered. */
function answered() {
    return Boolean(state.storage && state.storage.at && !state.storage.under_way && !state.storageSaid);
}

/**
 * Ask for the storage answer: `again` is Look again (`?again=1`, the server walks now). Unasked otherwise when the page
 * holds a whole answer (answered), or the server is older than the page. One request at a time: a second ask while one
 * is on its way sends nothing. Never rejects: what could not be asked or drawn is said, or logged.
 */
export function askStorage(again = false) {
    if (state.storageAsking) return Promise.resolve();
    if (!again && (state.storageOlder || answered())) return Promise.resolve();
    state.storageAsking = true;
    renderStorage();
    return api.site.fetch(STORAGE + (again ? '?again=1' : ''))
        .then((res) => {
            state.storageOlder = res.status === 404;
            return state.storageOlder ? null : api.answered(res, 'The server could not look at its folders.');
        })
        .then((data) => {
            if (data) state.storage = data;
            state.storageSaid = '';
        }, (err) => {
            state.storageSaid = failureSaid(err, 'The server did not answer: it is asked again with the next refresh of the tab.');
        })
        .then(() => {
            state.storageAsking = false;
            renderStorage();
        })
        .catch((err) => console.error('Could not draw the storage section:', err));
}

/** Look again asks now; a press while one is on its way finds the button disabled, and sends nothing. */
export function wireStorage() {
    document.getElementById('storage-again').addEventListener('click', () => askStorage(true));
}

/** Why a row has no numbers, said once (in its Size), or '' when it has them: one not there whose look was cut (a file's
 *  folder on a share that did not answer) was not reached, never "not made yet". */
function unsaid(folder) {
    if (folder.error) return 'not read';
    if (folder.said) return 'not looked at';
    if (folder.there) return '';
    return folder.cut ? 'not reached' : 'not made yet';
}

/** A row's size or count: "at least" where the walk was cut or a part refused. */
function amount(folder, text) {
    return (folder.at_least ? 'at least ' : '') + text;
}

function disk(folder) {
    if (folder.free === null || folder.total === null) return 'not read';
    return `${bytes(folder.free)} free of ${bytes(folder.total)}`;
}

/** Why a row's numbers are "at least", and what was not counted. */
function notes(folder) {
    const said = [];
    if (folder.cut) said.push('The look stopped at its bound (200,000 entries or 5 seconds), or where a share did not answer.');
    if (folder.refused) said.push(`${folder.refused.toLocaleString('en-US')} could not be read.`);
    if (folder.elsewhere) said.push(`${files(folder.elsewhere)} not on this disk (OneDrive's on demand): not counted.`);
    return said.map((text) => buildElement('p', { className: 'about', text }));
}

function lines(folder) {
    if (!folder.lines || !folder.lines.length) return null;
    return buildElement('ul', { className: 'storage-lines' }, folder.lines.map((line) => buildElement('li', {}, [
        buildElement('span', { className: 'path', text: line.name }),
        ` ${bytes(line.bytes)}, ${files(line.files)}`])));
}

/** One gathering a held file waits for: a link to it in its library, or its library gone, and its files. */
function gathering(line) {
    const name = `Gathering ${line.gathering}`;
    const facts = `${files(line.files)}, ${bytes(line.bytes)}` + (line.shared ? `, ${line.shared.toLocaleString('en-US')} also in another gathering` : '');
    if (!line.library) {
        return buildElement('li', {}, [name, ' ', badge('library gone', 'bad'), ` ${facts}. ${line.said || ''}`]);
    }
    const link = buildElement('a', { text: name, attrs: { href: pageAddress('tagpup', viewAddress('gathering', line.gathering), line.library) } });
    return buildElement('li', {}, [link, ` in ${line.library}: ${facts}`]);
}

/** The holding row's own: Show what each gathering waits for, opened, and what arrives or no gathering wants. */
function held(folder) {
    if (folder.gatherings_error) return buildElement('p', { className: 'error', text: folder.gatherings_error });
    const gatherings = folder.gatherings || [];
    const unwanted = folder.unwanted && folder.unwanted.files ? folder.unwanted : null;
    const parts = [];
    if (folder.arriving) parts.push(buildElement('p', { className: 'about', text: `${bytes(folder.arriving)} arriving now.` }));
    if (!gatherings.length && !unwanted) return parts;
    const open = state.storageOpen;
    const count = gatherings.length;
    const button = buildElement('button', {
        className: 'link open-row open-held',
        text: count ? `Waiting for ${count} gathering${count === 1 ? '' : 's'}` : 'Held for no gathering',
        attrs: { type: 'button', 'aria-expanded': open ? 'true' : 'false' } });
    button.addEventListener('click', () => {
        state.storageOpen = !state.storageOpen;
        renderStorage();
        document.querySelector('#storage-body .open-held').focus();
    });
    parts.push(button);
    if (open) {
        const items = gatherings.map(gathering);
        if (unwanted) items.push(buildElement('li', { text: `${files(unwanted.files)}, ${bytes(unwanted.bytes)}: ${unwanted.said}` }));
        parts.push(buildElement('ul', { className: 'storage-lines storage-gatherings' }, items));
    }
    return parts;
}

function row(folder) {
    const about = [
        buildElement('strong', { text: folder.words }),
        ...folder.paths.map((path) => buildElement('span', { className: 'path storage-path', text: path })),
        folder.error ? buildElement('p', { className: 'error', text: folder.error }) : null,
        folder.said ? buildElement('p', { className: 'about', text: folder.said }) : null,
        ...notes(folder),
        lines(folder),
        ...(folder.key === 'holding' ? [].concat(held(folder)) : []),
    ];
    return buildElement('tr', { data: { folder: folder.key } }, [
        cell('Folder', ...about),
        cell('Size', unsaid(folder) || amount(folder, bytes(folder.bytes))),
        cell('Files', unsaid(folder) ? '' : amount(folder, Number(folder.files).toLocaleString('en-US'))),
        cell('Oldest', folder.oldest && !unsaid(folder) ? folder.oldest.slice(0, 16) : ''),
        cell('Its disk', disk(folder)),
    ]);
}

/** Show what state.storage holds, and whether a look is on its way. */
export function renderStorage() {
    const data = state.storage;
    document.getElementById('storage-again').disabled = state.storageAsking;
    const at = data && data.at ? `as of ${data.at}` + (data.seconds !== null ? `, a look of ${data.seconds} s` : '') : '';
    document.getElementById('storage-at').textContent = state.storageAsking ? 'looking...' : at;
    const said = state.storageOlder ? OLDER_SERVER : state.storageSaid || (data && data.said) || '';
    document.getElementById('storage-status').textContent = said;
    const body = document.getElementById('storage-body');
    if (!data || !data.folders.length) {
        fill(body, state.storageAsking || !said ? none('Asking...') : null);
        return;
    }
    fill(body, rowsTable(COLUMNS, data.folders.map(row)));
}
