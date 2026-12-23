/**
 * The Select step's source cards on the TagPup page (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18): what the
 * cards share -- the step's own line, a press out per source, the card's frame with its service's logo, a fetched
 * source's line (broughtLine), and the sources drawn on no card of the admin's own accounts (cardlessSources): each a
 * card of its own with its result and no verb, saying whose its connection is as the reply's `connection` says it
 * (docs/plans/connections-per-admin.md, C2; cardlessNote). gathering-google.js draws a card per Google account,
 * gathering-onedrive.js a card per Microsoft connection, both from the accounts gathering-accounts.js reads,
 * gathering-icloud.js a card per iCloud shared album and gathering-drop.js the guest drop link; gathering-select.js puts
 * them in the step.
 */
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { sourceLogo } from './decision-mark.js';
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

/** A button of a card. */
export function cardButton(text, onClick, { primary = false, disabled = false } = {}) {
    const made = buildElement('button', { className: `btn btn-sm ${primary ? 'btn-accent' : 'btn-secondary'}`, text,
        attrs: { type: 'button', 'data-needs': 'admin' } });
    made.disabled = disabled;
    made.addEventListener('click', onClick);
    return made;
}

/** A card: the logo of its `source` (common/gather-decide.js SOURCE_SAID, its candidates' too), its name, its state line, then `body`. */
export function sourceCard(kind, source, name, line, body, good = false) {
    const mark = sourceLogo(source, 'gather-card-logo');
    return buildElement('section', { className: `gather-card gather-card-${kind}`, attrs: { 'aria-label': name } }, [
        buildElement('div', { className: 'gather-card-top' }, [mark, buildElement('div', {}, [
            buildElement('div', { className: 'gather-card-name', text: name }),
            buildElement('div', { className: `gather-card-line${good ? ' gather-card-good' : ''}`, text: line })])]),
        ...body]);
}

/** The sources of `kind` the gathering `g` holds drawn on no card of the admin's own accounts (`listed`, as
 * gathering-accounts.js accountsOf gives them, null while they are not known): another admin's connection's, one removed,
 * and one of the admin's own not among the accounts read (removed in another tab since the gathering was read, or the
 * accounts not known). Each is a card of its own with its result and no verb (cardlessNote). */
export const cardlessSources = (g, kind, listed) => (g.added || []).filter(each => each.source === kind
    && (each.connection !== 'yours' || !(listed || []).some(account => account.id === each.account_id)));

/** Who sent what the source `source` of the gathering `g` brought in, as the reply names its contributor: for another admin's
 * connection "Google account, connected by <them>" (owner, 2026-12-20: only the address hidden), shown as sent. */
export const senderOf = (g, source) => ((g.contributors || [])
    .find(each => each.source === source.source && each.account_id === source.account_id) || {}).display_name || '';

/** What the card of a cardless source says under its name: another admin's connection by its sender, as sent; one of the
 * admin's own while the accounts are not known, why (`unknown`, accountsOf's parts); else that it is no longer connected
 * (`service` its connection's). */
export function cardlessNote(g, source, service, unknown) {
    if (source.connection === 'another') return [buildElement('p', { className: 'gather-card-account', text: senderOf(g, source) })];
    if (source.connection === 'yours' && unknown.length) return unknown.map(part => part.cloneNode(true));
    return [buildElement('p', { className: 'gather-muted', text: `This ${service} account is no longer connected.` })];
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

/**
 * What a source of a card holds, said (every source card's: Google's, the OneDrive cards' and the albums'): `idle` before it
 * was added, `waiting` once added and not yet fetched, its count while it is fetched, the server's sentence once it stopped
 * (and that `verb`, the card's press, goes on, unless `goesOn` is false: a card with no verb, or one whose server's sentences
 * say what to do), what it brought in once done, with the server's sentence of a done run when it said one (an album that
 * listed 0 items). Each a sentence, with its full stop.
 */
export function lineOf(source, { verb, idle, waiting = 'Waiting to bring in.', goesOn = true }) {
    if (!source) return idle;
    if (source.state === 'fetching') return `Bringing in: ${source.fetched.toLocaleString()} so far.`;
    if (source.state === 'stopped') return `Stopped${source.said ? `: ${source.said}` : '.'}${goesOn ? ` ${verb} goes on.` : ''}`;
    if (source.state === 'done') return `${broughtLine(source, verb)}.${source.said ? ` ${source.said}` : ''}`;
    return waiting;
}
