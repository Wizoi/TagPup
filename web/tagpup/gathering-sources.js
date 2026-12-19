/**
 * The Select step's source cards on the TagPup page (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18): what the
 * cards share -- the step's own line, a press out per source, the connected accounts (read again without forgetting the
 * last read, so a read again on the page's focus draws no "Reading" between) and the card's frame with its service's logo
 * -- and the OneDrive card. gathering-google.js draws a card per Google account and gathering-drop.js the guest drop link;
 * gathering-select.js puts them in the step.
 *
 * OneDrive (ported from the workbench's Add source and sources, whose page is gone: V4): Look in OneDrive switches the account's Camera
 * Roll by the dates on (POST /api/gather/sources/add, which fetches nothing); a source not fetched yet asks GET
 * /api/gather/sources/count once for its window ("Found N in the dates", nothing copied), a count that fails or is slow
 * said on the card, which stays usable; Bring in fetches that source alone (POST /api/gather/fetch). A source done, pressed,
 * sends `again` (the owner's press: DECISIONS 2026-12-18, #5138): only what is not taken in yet comes. One press out a
 * source at a time (`out`), so presses sent fast make one request; a reply for a gathering no longer shown is dropped.
 * A connection Microsoft turned away (409 `sign_in_again`) is said, pointing to Settings, and the accounts read again.
 * Choose a folder… browses the account's folders (GET /api/gather/onedrive/folders: a folder by its reference, never a
 * path) and Use this folder adds that folder as a source of its own (sources/add with its reference and name), counted
 * like the dates' one; a read after the last asked, or for a gathering no longer shown, is dropped, a read refused said.
 */
import { api, failureSaid, libraryIn } from './common/api.js';
import { madeLibraryAddress } from './common/library.js';
import { buildElement } from './common/dom.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { reread } from './gathering-decide.js';
import { gatherSelectSaid } from './elements.js';

const SERVICE_NAME = Object.freeze({ google: 'Google', microsoft: 'Microsoft' });

/** The gathering `id` still the one the view and the step show: a reply for another is dropped. */
export const stillShown = id => state.gatherDecide.id === id && state.gatherSelect.for === id;

/** Say `text` on the step's own line, while the gathering `id` is shown. */
export function sayStep(id, text, problem = false) {
    if (!stillShown(id)) return;
    state.gatherSelect.said = text;
    gatherSelectSaid.textContent = text;
    gatherSelectSaid.classList.toggle('gather-problem', problem);
}

/** A request's answer (a GET, or a POST of `body`); a refusal rejects with the server's sentence (api.answered). */
export function sourcesAsk(path, body) {
    const sent = body === undefined ? api.fetch(path)
        : api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    return sent.then(res => api.answered(res, 'The server did not answer.'));
}

/** Settings, Connected accounts, of this library's workbench. */
export const toSettings = () => buildElement('a', { text: 'Settings, Connected accounts',
    attrs: { href: madeLibraryAddress(libraryIn(window.location.pathname)) } });

/** A request of gathering `id` refused: its sentence said; a connection to sign in again (409 `sign_in_again`) also reads
 * the accounts again. */
export function refusedOn(id, err, fallback) {
    const signIn = Boolean(err && err.extra && err.extra.sign_in_again);
    sayStep(id, failureSaid(err, fallback) + (signIn ? ' Sign the account in again in Settings, Connected accounts.' : ''), true);
    if (signIn) readAccounts();
}

/** Run `work` as the one press out for `key` of gathering `id`: a press while it is out is dropped; the step is read again after. */
export function pressOnce(id, key, work) {
    const sel = state.gatherSelect;
    if (sel.out.has(key) || !stillShown(id)) return Promise.resolve();
    sel.out.add(key);
    upper.drawSelect();
    return Promise.resolve().then(work).finally(() => {
        sel.out.delete(key);
        return stillShown(id) ? reread() : null;
    });
}

/** Read the connected accounts (a refusal kept as `problem`), one read at a time, the last read kept until it is answered,
 * and draw the step after. */
export function readAccounts() {
    const sel = state.gatherSelect;
    if (sel.reading) return Promise.resolve();
    sel.reading = true;
    return sourcesAsk('/api/connected').then(({ accounts }) => { sel.accounts = accounts; },
        (err) => { sel.accounts = { problem: failureSaid(err, 'The connected accounts could not be read.') }; })
        .then(() => {
            sel.reading = false;
            upper.drawSelect();
        });
}

/** A button of a card. */
export function cardButton(text, onClick, { primary = false, disabled = false } = {}) {
    const made = buildElement('button', { className: `btn btn-sm ${primary ? 'btn-accent' : 'btn-secondary'}`, text,
        attrs: { type: 'button', 'data-needs': 'admin' } });
    made.disabled = disabled;
    made.addEventListener('click', onClick);
    return made;
}

/** A card: its logo (its service's image file under common/icons/, or an icon element), its name, its state line, then `body`. */
export function sourceCard(kind, logo, name, line, body, good = false) {
    const mark = typeof logo === 'string' ? buildElement('img', { className: 'gather-card-logo', attrs: { src: `common/icons/${logo}`, alt: '' } })
        : buildElement('span', { className: 'gather-card-logo gather-card-glyph' }, [logo]);
    return buildElement('section', { className: `gather-card gather-card-${kind}`, attrs: { 'aria-label': name } }, [
        buildElement('div', { className: 'gather-card-top' }, [mark, buildElement('div', {}, [
            buildElement('div', { className: 'gather-card-name', text: name }),
            buildElement('div', { className: `gather-card-line${good ? ' gather-card-good' : ''}`, text: line })])]),
        ...body]);
}

/** An account as its card names it: the name or address the connection shows, and whose it is when that is said. */
export const accountSaid = account => `${account.account_name}${account.for_name ? ` (${account.for_name})` : ''}`;

/** The service's connected accounts as the step read them last, or why they are not known: [the accounts (perhaps none) or
 * null, the parts to show while they are not known]. */
export function connectedOf(service) {
    const listed = state.gatherSelect.accounts;
    if (!listed) return [null, [buildElement('p', { className: 'gather-muted', text: 'Reading the connected accounts...' })]];
    if (listed.problem) return [null, [buildElement('p', { className: 'gather-problem', text: listed.problem })]];
    return [listed.filter(each => each.service === service), []];
}

/** The service's accounts, the one chosen (kept by service), or why there is none: [account or null, the parts to show]. */
function accountChoice(service) {
    const sel = state.gatherSelect;
    const [mine, unknown] = connectedOf(service);
    if (!mine) return [null, unknown];
    if (!mine.length) return [null, [buildElement('p', {}, [`No ${SERVICE_NAME[service]} account is connected. Connect one in `, toSettings(), '.'])]];
    const picked = mine.find(each => each.id === sel.account[service]) || mine[0];
    sel.account[service] = picked.id;
    const parts = [];
    if (mine.length > 1) {
        const select = buildElement('select', { className: 'gather-card-select', attrs: { 'aria-label': `${SERVICE_NAME[service]} account` } },
            mine.map(each => buildElement('option', { text: accountSaid(each), attrs: { value: each.id } })));
        select.value = String(picked.id);
        select.addEventListener('change', () => {
            sel.account[service] = Number(select.value);
            upper.drawSelect();
        });
        parts.push(select);
    }
    if (picked.status === 'needs_sign_in') {
        parts.push(buildElement('p', { className: 'gather-problem' }, ['This account needs signing in again in ', toSettings(), '.']));
        return [null, parts];
    }
    return [picked, parts];
}

/**
 * Who holds what a source skipped or a count left out (`held`, the server's: gather_duplicates.seen's answer), each said; `seen`, the
 * source's skipped count, says what no holder names (a source fetched before holders were kept) as skipped; `again`, the card's press
 * that brings in what a gathering ended since let go.
 */
function heldSaid(held, seen, again) {
    const h = held || { library: 0, here: 0, gatherings: [] };
    const n = count => count.toLocaleString();
    const said = h.gatherings.map((each) => {
        const name = each.folder_name ? `the ${each.open ? 'open ' : ''}gathering “${each.folder_name}”` : `${each.open ? 'an open' : 'a'} backfill`;
        return each.open ? `${n(each.count)} ${each.count === 1 ? 'is' : 'are'} held by ${name}`
            : `${n(each.count)} ${each.count === 1 ? 'was' : 'were'} held by ${name}, ended since: ${again} brings in any it let go`;
    });
    if (h.library) said.push(`${n(h.library)} already in the library`);
    if (h.here) said.push(`${n(h.here)} already in this gathering`);
    const named = h.library + h.here + h.gatherings.reduce((sum, each) => sum + each.count, 0);
    if (seen > named) said.push(`${n(seen - named)} skipped`);
    return said;
}

/** A source's line once its fetch is done, Google's card's and OneDrive's: "Brought in 0; 24 are held by an open backfill". */
export function broughtLine(source, again) {
    return [`Brought in ${source.fetched.toLocaleString()}`, ...heldSaid(source.held, source.seen, again)].join('; ');
}

/** A OneDrive source's own key: its account and place ('' its Camera Roll by date). */
const driveKey = source => `onedrive|${source.account_id}|${source.folder || ''}`;

/** The key of a source's count: its gathering's window too, so changed dates count again. */
const countKey = (g, source) => `${g.id}|${g.window_start}|${g.window_end}|${driveKey(source)}`;

/** Ask how many the source's fetch would list, once for its window; the step drawn when answered. */
function countSource(g, source, asked = false) {
    const sel = state.gatherSelect;
    const key = countKey(g, source);
    if (sel.counts.has(key) && !asked) return;
    sel.counts.set(key, { counting: true });
    const query = new URLSearchParams({ id: g.id, source: 'onedrive', account: source.account_id, folder: source.folder || '' });
    sourcesAsk(`/api/gather/sources/count?${query}`).then(({ count, held }) => ({ count, held }),
        err => ({ problem: failureSaid(err, 'the server did not answer') })).then((counted) => {
        if (!stillShown(g.id)) return;
        sel.counts.set(key, counted);
        upper.drawSelect();
    });
}

/** What a source holds, said: counted, being fetched, brought in or stopped. */
function driveSaid(g, source) {
    const counted = state.gatherSelect.counts.get(countKey(g, source)) || {};
    const where = source.folder ? `in ${source.folder_name || 'the folder'}` : 'in the dates';
    const found = counted.counting ? 'Counting what is there...' : counted.problem ? `Could not count: ${counted.problem.replace(/\.$/, '')}. Bring in still works.`
        : counted.count !== undefined ? `${[`Found ${counted.count.toLocaleString()} ${where}`, ...heldSaid(counted.held, 0, 'Bring in')].join('; ')}. `
            + 'Nothing is copied until you press Bring in.' : '';
    if (source.state === 'fetching') return `Bringing in: ${source.fetched.toLocaleString()} so far.`;
    if (source.state === 'done') {
        return `${broughtLine(source, 'Look again')}. Look again brings only the new ones.`;
    }
    return [source.state === 'stopped' ? `Stopped${source.said ? `: ${source.said}` : '.'}` : '', found].filter(Boolean).join(' ');
}

/** Bring in (or, for a source done, Look again): that source alone fetched, `again` only on a done one's press. */
function bringIn(g, source) {
    const again = source.state === 'done';
    return pressOnce(g.id, driveKey(source), () => sourcesAsk('/api/gather/fetch', { id: g.id, source: 'onedrive',
        account: source.account_id, folder: source.folder || '', ...(again ? { again: true } : {}) })
        .then(answer => sayStep(g.id, !answer.fetching ? 'OneDrive has nothing more to bring in.'
            : again ? 'Looking in OneDrive again: only photos not brought in yet come.' : 'Bringing in from OneDrive...'),
        err => refusedOn(g.id, err, 'The server did not answer: nothing was brought in.')));
}

/** One OneDrive source's row: what it holds and its buttons. */
function driveRow(g, source) {
    if (source.state === 'waiting' || source.state === 'stopped') countSource(g, source);
    const counted = state.gatherSelect.counts.get(countKey(g, source)) || {};
    const out = state.gatherSelect.out.has(driveKey(source));
    const buttons = source.state === 'fetching' ? [] : [
        cardButton(source.state === 'done' ? 'Look again' : counted.count !== undefined ? `Bring in ${counted.count.toLocaleString()}` : 'Bring in',
            () => bringIn(g, source), { primary: true, disabled: out }),
        source.state === 'done' ? null : cardButton('Count again', () => countSource(g, source, true), { disabled: Boolean(counted.counting) }),
    ];
    return buildElement('div', { className: 'gather-card-row' }, [
        source.folder ? buildElement('strong', { text: source.folder_name || 'A folder' }) : null,
        buildElement('p', { className: 'gather-card-text', text: driveSaid(g, source) }),
        buildElement('div', { className: 'gather-card-buttons' }, buttons)]);
}

/** Look in OneDrive: the account's Camera Roll by the dates switched on (nothing fetched), then counted. */
function lookInDrive(g, account) {
    return pressOnce(g.id, `onedrive|${account.id}|`, () => sourcesAsk('/api/gather/sources/add',
        { id: g.id, source: 'onedrive', account: account.id, folder: '', folder_name: '' })
        .then(() => sayStep(g.id, 'OneDrive is looked in: its count follows. Nothing is copied until you press Bring in.'),
            err => refusedOn(g.id, err, 'The server did not answer: OneDrive was not looked in.')));
}

/** Read the OneDrive folder `folder` ('' the top) of `account` for Choose a folder, drawn when it is still the last asked. */
function browseTo(g, account, folder) {
    const sel = state.gatherSelect;
    const asked = ++sel.browseReads;
    sel.browse = { account: account.id, reply: null };
    upper.drawSelect();
    sourcesAsk(`/api/gather/onedrive/folders?${new URLSearchParams({ account: account.id, folder })}`).then((reply) => {
        if (!stillShown(g.id) || asked !== sel.browseReads || !sel.browse) return;
        sel.browse.reply = reply;
        upper.drawSelect();
    }, (err) => {
        if (!stillShown(g.id) || asked !== sel.browseReads) return;
        sel.browse = null;
        refusedOn(g.id, err, 'The OneDrive folder could not be read.');
        upper.drawSelect();
    });
}

/** Choose a folder closed: a read still out is dropped. */
function closeBrowse() {
    const sel = state.gatherSelect;
    sel.browse = null;
    sel.browseReads += 1;
    upper.drawSelect();
}

/** Use this folder: the folder added as a source of its own (nothing fetched), then counted. Its name goes as OneDrive gave
 * it: the server's is the one cap (gatherings.MOST_FOLDER_NAME), its refusal said. */
function useFolder(g, account, here) {
    return pressOnce(g.id, `onedrive|${account.id}|${here.id}`, () => sourcesAsk('/api/gather/sources/add',
        { id: g.id, source: 'onedrive', account: account.id, folder: here.id, folder_name: here.name || '' })
        .then(() => {
            if (stillShown(g.id)) state.gatherSelect.browse = null;
            sayStep(g.id, `${here.name || 'The folder'} is added: its count follows. Nothing is copied until you press Bring in.`);
        }, err => refusedOn(g.id, err, 'The server did not answer: the folder was not added.')));
}

/** The folder browsed: where it is and what it holds, Up, Use this folder, Close, and its own folders to open. */
function browseRows(g, account) {
    const shown = state.gatherSelect.browse.reply;
    if (!shown) return [buildElement('p', { className: 'gather-muted', text: 'Reading the folder...' }), cardButton('Close', closeBrowse)];
    const here = shown.folder;
    return [buildElement('p', { className: 'gather-card-text', text: `${here.path || here.name || 'OneDrive'} holds ${shown.photos.toLocaleString()} photos and videos.` }),
        buildElement('div', { className: 'gather-card-buttons' }, [
            shown.parent !== null ? cardButton('Up', () => browseTo(g, account, shown.parent)) : null,
            cardButton('Use this folder', () => useFolder(g, account, here), { primary: true }), cardButton('Close', closeBrowse)]),
        shown.more ? buildElement('p', { className: 'gather-muted', text: `Showing the first ${shown.folders.length.toLocaleString()} folders.` }) : null,
        buildElement('div', { className: 'gather-card-buttons' }, shown.folders.length
            ? shown.folders.map(each => cardButton(`${each.name} (${each.child_count.toLocaleString()})`, () => browseTo(g, account, each.id)))
            : [buildElement('p', { className: 'gather-muted', text: 'No folder in it.' })])];
}

/** The OneDrive card of the gathering `g`. */
export function driveCard(g) {
    const [account, parts] = accountChoice('microsoft');
    const sources = account ? (g.added || []).filter(each => each.source === 'onedrive' && each.account_id === account.id) : [];
    const byDate = sources.find(each => !each.folder);
    const counted = byDate ? state.gatherSelect.counts.get(countKey(g, byDate)) || {} : {};
    const line = !byDate ? 'Not looked in yet' : byDate.state === 'done' ? `Brought in ${byDate.fetched.toLocaleString()}`
        : byDate.state === 'fetching' ? 'Bringing in' : counted.count !== undefined ? `Found ${counted.count.toLocaleString()} in the dates` : 'Looked in';
    const body = [...parts, ...sources.map(each => driveRow(g, each))];
    if (account && !byDate) {
        body.push(buildElement('p', { className: 'gather-card-text', text: "Reads the account's Camera Roll for the photos taken in the dates. Nothing is copied until you press Bring in." }),
            buildElement('div', { className: 'gather-card-buttons' }, [cardButton('Look in OneDrive', () => lookInDrive(g, account),
                { primary: true, disabled: state.gatherSelect.out.has(`onedrive|${account.id}|`) })]));
    }
    const browse = state.gatherSelect.browse;
    if (account && browse && browse.account === account.id) body.push(...browseRows(g, account));
    else if (account) body.push(buildElement('div', { className: 'gather-card-buttons' }, [cardButton('Choose a folder…', () => browseTo(g, account, ''))]));
    return sourceCard('onedrive', 'onedrive.svg', 'OneDrive', line, body, counted.count !== undefined || (byDate && byDate.state === 'done'));
}
