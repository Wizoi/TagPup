/**
 * The Select step's source cards on the TagPup page (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18): what the
 * cards share -- the step's own line, a press out per source, the connected accounts (read again without forgetting the
 * last read, so a read again on the page's focus draws no "Reading" between), the card's frame with its service's logo,
 * a fetched source's line (broughtLine) and the sources whose connection is no longer listed (goneSources). gathering-google.js draws a card per Google account, gathering-onedrive.js a
 * card per Microsoft connection and gathering-drop.js the guest drop link; gathering-select.js puts them in the step.
 */
import { api, failureSaid, libraryIn } from './common/api.js';
import { madeLibraryAddress } from './common/library.js';
import { connectedRead } from './common/connected-back.js';
import { buildElement } from './common/dom.js';
import { isBackfill } from './common/gather-kinds.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { reread } from './gathering-decide.js';
import { gatherSelectSaid } from './elements.js';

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

/** Is `err` a refusal of a connection to sign in again (409 `sign_in_again`)? */
export const toSignInAgain = err => Boolean(err && err.extra && err.extra.sign_in_again);

/** A request of gathering `id` refused: its sentence said; a connection to sign in again (toSignInAgain) also reads
 * the accounts again. */
export function refusedOn(id, err, fallback) {
    const signIn = toSignInAgain(err);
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
 * and draw the step after. The words a connection's callback left (`back`, gathering-select.js) ask its sentence of the
 * read, said on the step's line once; a read that fails keeps them for the next. */
export function readAccounts() {
    const sel = state.gatherSelect;
    if (sel.reading) return Promise.resolve();
    sel.reading = true;
    const { back, for: id } = sel;
    sel.back = null;
    return sourcesAsk(connectedRead(back)).then(({ accounts, said }) => {
        sel.accounts = accounts;
        if (back && said) sayStep(id, said);
    }, (err) => {
        sel.accounts = { problem: failureSaid(err, 'The connected accounts could not be read.') };
        if (sel.for === id) sel.back = sel.back || back;
    }).then(() => {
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

/** The sources of `kind` the gathering `g` holds whose connection `listed` (connectedOf's) no longer holds, removed in
 * Settings, Connected accounts: each is a card of its own with its result and no verb, saying so (goneNote), Google's
 * (googleCards) and OneDrive's (driveCards) alike. */
export const goneSources = (g, kind, listed) => (g.added || [])
    .filter(each => each.source === kind && !listed.some(account => account.id === each.account_id));

/** What a card of a source whose connection is no longer listed says (goneSources), `service` the connection's. */
export const goneNote = service => buildElement('p', { className: 'gather-muted', text: `This ${service} account is no longer connected.` });

/**
 * Who holds what a source skipped or a count left out (`held`, the server's: gather_duplicates.seen's answer), each said; `seen`, the
 * source's skipped count, says what no holder names (a source fetched before holders were kept) as skipped; `again`, the card's press
 * that brings in what a gathering ended since let go.
 */
function heldSaid(held, seen, again) {
    const h = held || { library: 0, here: 0, gatherings: [] };
    const n = count => count.toLocaleString();
    const said = h.gatherings.map((each) => {
        const name = !isBackfill(each) ? `the ${each.open ? 'open ' : ''}gathering “${each.folder_name}”` : `${each.open ? 'an open' : 'a'} backfill`;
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
