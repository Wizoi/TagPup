/**
 * Share publicly, a collection's (docs/plans/public-share-links.md, cut 2b): the sheet a collection's Share opens. The
 * admin (and this PC) sees, for a collection with no live link, its options -- a title, how long (the lifetimes the
 * server takes and the one it gives unless another is chosen, `link_lifetimes` of the collection's reply,
 * share_links.lifetimes; Never asks once more), "Show my name" (off), an optional passcode of SHORTEST_PASSCODE
 * characters or more -- and Make link; once made, the address to give (the public door's, as the server says: never this PC's) with Copy and its QR
 * code to scan from the screen (web/common/qr.js, made here: the address leaves this PC only as the person gives it;
 * none when there is no public name, since a path alone opens nothing on another device). A collection
 * with a live link shows its address again with Copy (/api/shares/address, the admin's alone), its options, how many new
 * photos it holds since it was shared, Update link and Revoke. Anyone else is told to ask the admin, and nothing is
 * made.
 *
 * One write at a time (sharing.busy): a second press while one is sent does nothing, so rapid clicks make one
 * link. Someone with limits on a link is offered only what they allow (`link_limits` of the collection's reply); a
 * reply that offers no lifetimes (their sharing turned off since the page was opened) shows what to ask instead.
 * After each write the collection is read again (/api/collections/photos, whose `link` the server counts) and the
 * sheet drawn from what it holds: a link revoked from Admin's Sharing meanwhile, or the collection deleted, is
 * said in the server's sentence and the sheet shows what is there now.
 */
import { api, failureSaid } from './api.js';
import { askYes, holdFocus, releaseFocus, tellOwner } from './dialog.js';
import { buildElement, replaceContent } from './dom.js';
import { SECONDS_A_DAY, lengthSaid } from './durations.js';
import { can } from './me.js';
import { qrSvg } from './qr.js';
/** The sheet's own state (both pages; this module alone writes it): `busy` while a link's write is sent (one at a time), `sheet`
 * the sheet open ({kept, overlay, body, said}) or null. */
const sharing = { busy: false, sheet: null };
import { openedPath, readCollections } from './collections-calls.js';

/** What a person who may not share is told. */
export const ASK_THE_ADMIN = 'Ask the admin to share this. Only the admin, or someone the admin allows, makes public links.';
/** How long a new link may last, [value, words] each: the lifetimes the server takes (`days` of share_links.lifetimes,
 * null for none), within `limits` (link_tokens.limits: a sharer's longest, and no link without an end). */
const howLong = ({ days }, limits) => days.filter(lasts => !limits || (lasts !== null && lasts <= limits.days))
    .map(lasts => (lasts === null ? ['never', 'Never'] : [String(lasts), lengthSaid(lasts * SECONDS_A_DAY)]));
const SHORTEST_PASSCODE = 6;

/** May the person make public links: the admin (this PC's own door among them) or someone the admin allows (the server's `share`)? */
export const maySharePublicly = () => can('admin') || can('share');

/** POST `body` to /api/shares/<verb>: its reply, or a rejection in the server's sentence. */
function sendShares(verb, body) {
    return api.fetch(`/api/shares/${verb}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The link could not be changed: the server did not answer.'));
}

/** What Update link answers, in words. */
export const updatedSaid = (reply) => `Updated: ${reply.added.toLocaleString()} added, ${reply.removed.toLocaleString()} taken out. `
    + `The link shows ${reply.count.toLocaleString()} photos, at the same address.`;

/** Update link `id`: resolves the words of its answer; rejects with the server's sentence. One at a time. */
export function updateLink(id) {
    return oneAtATime(() => sendShares('update', { id }).then(updatedSaid));
}

/** `work()` unless a write is being sent: then nothing (null). */
function oneAtATime(work) {
    const s = sharing;
    if (s.busy) return Promise.resolve(null);
    s.busy = true;
    return Promise.resolve().then(work).finally(() => { s.busy = false; });
}

const day = (instant) => instant.slice(0, 10);

function sheetButton(text, onClick, primary = false) {
    const made = buildElement('button', { className: `btn ${primary ? 'btn-primary' : 'btn-secondary'}`, text, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

function closeSheet() {
    const sheet = sharing.sheet;
    if (!sheet) return;
    sharing.sheet = null;
    sheet.overlay.remove();
    releaseFocus(sheet.overlay);
}

function tell(text) {
    if (sharing.sheet) sharing.sheet.said.textContent = text || '';
}

/** The address of a live link, as the server makes it again (/api/shares/address): its reply, or {error} said. */
function addressOf(link) {
    return api.fetch(`/api/shares/address?id=${encodeURIComponent(link.id)}`)
        .then(res => api.answered(res, 'Its address could not be read.'))
        .catch(err => ({ error: failureSaid(err, 'Its address could not be read.') }));
}

/**
 * `value` in a field to read, with Copy: `tell(sentence)` says it was copied ("The link is copied."), or, where the
 * browser refuses the clipboard, to press Ctrl+C on it, selected. `noun` names it; `label` the field. The share sheet's
 * address.
 */
function copyRow(value, { label, noun, tell: told }) {
    const field = buildElement('input', { className: 'share-address', attrs: { type: 'text', readonly: true, value, 'aria-label': label } });
    const copy = sheetButton('Copy', () => {
        field.select();
        const copied = navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(value) : Promise.reject(new Error('none'));
        copied.then(() => told(`The ${noun} is copied.`), () => told(`Press Ctrl+C to copy the selected ${noun}.`));
    }, true);
    return buildElement('div', { className: 'share-address-row' }, [field, copy]);
}

/** The link's address with Copy and its QR code (the public door's address only), or why there is none. */
function addressBox(made) {
    if (made.error) return buildElement('p', { className: 'share-note', text: made.error });
    const address = made.address || made.path;
    const code = made.address ? qrSvg(made.address, 'QR code of the link') : null;
    return buildElement('div', { className: 'share-made' }, [
        buildElement('p', { text: 'Give this address to the people you share with.' }),
        copyRow(address, { label: 'The link', noun: 'link', tell }),
        code ? buildElement('figure', { className: 'share-qr' }, [code, buildElement('figcaption', { text: 'Scan to open' })]) : null,
        made.note ? buildElement('p', { className: 'share-note', text: made.note }) : null]);
}

/** What a live link is, its new photos, Update link and Revoke. */
function linkParts(link, made) {
    const facts = [`${link.count.toLocaleString()} photos, shared ${day(link.made_at)}`,
        link.expires_at ? `ends ${day(link.expires_at)}` : 'until revoked',
        link.passcode ? 'with a passcode' : 'no passcode', link.show_name ? 'shows your name' : 'does not show your name'];
    return [
        made ? addressBox(made) : null,
        buildElement('p', { text: (link.title ? `"${link.title}": ` : '') + facts.join(', ') + '.' }),
        link.new ? buildElement('p', { className: 'share-new', text: `${link.new.toLocaleString()} new photos since you shared.` }) : null,
        buildElement('div', { className: 'share-actions' }, [
            sheetButton('Update link', () => updateFromSheet(link)), sheetButton('Revoke', () => revokeFromSheet(link))]),
    ];
}

/** The options of a new link, and Make link; `lifetimes` ({days, default}, the server's) the lengths offered, its
 * default chosen, and `limits` ({days, open, most, live}, the server's, or null) leaves out what it would refuse, and
 * says how many live links one person has at most. No lifetimes: the person may not share now, and is told whom to ask. */
function newLinkParts(kept, limits, lifetimes) {
    if (!lifetimes) return [buildElement('p', { className: 'share-note', text: ASK_THE_ADMIN })];
    const offered = howLong(lifetimes, limits);
    const chosen = String(lifetimes.default);
    const needed = limits
        ? `optional up to ${limits.open} photos, needed past that, ${limits.most} at most` : 'optional';
    const title = buildElement('input', { attrs: { type: 'text', maxlength: 80, value: kept.name, autocomplete: 'off' } });
    const lasts = buildElement('select', {}, offered.map(([value, words]) => buildElement('option', { text: words, attrs: { value, selected: value === chosen } })));
    const showName = buildElement('input', { attrs: { type: 'checkbox' } });
    const passcode = buildElement('input', { attrs: { type: 'text', autocomplete: 'off', spellcheck: 'false', placeholder: 'None' } });
    const row = (words, control) => buildElement('label', { className: 'share-field' }, [buildElement('span', { text: words }), control]);
    const make = sheetButton('Make link', () => makeFromSheet(kept, { title, lasts, showName, passcode, make }), true);
    return [row('Title', title), row('Lasts', lasts), row('Show my name', showName),
        row(`Passcode (${SHORTEST_PASSCODE} characters or more, ${needed})`, passcode),
        limits ? buildElement('p', { text: `You can have ${limits.live} live links at once.` }) : null,
        buildElement('div', { className: 'share-actions' }, [make])];
}

/** The sheet drawn from the collection's `reply`: its live link (with `made`, its address), or a new link's options. */
function draw(kept, reply, made = null) {
    const sheet = sharing.sheet;
    if (!sheet || sheet.kept.id !== kept.id) return;
    replaceContent(sheet.body, ...(reply.link ? linkParts(reply.link, made) : newLinkParts(kept, reply.link_limits, reply.link_lifetimes)));
}

/**
 * The collection read again and the sheet drawn from it, a live link with its address (`made`'s, or asked again), `said`
 * then said (the server's sentence when it is gone).
 */
function redraw(kept, said, made = null) {
    return readCollections(openedPath(kept.id)).then(reply => (reply.link && !made ? addressOf(reply.link) : Promise.resolve(made))
        .then(given => {
            draw(kept, reply, given);
            tell(said);
        }), err => {
        if (sharing.sheet) replaceContent(sharing.sheet.body);
        tell(failureSaid(err, 'The collection could not be read.'));
    });
}

function makeFromSheet(kept, { title, lasts, showName, passcode, make }) {
    const typed = passcode.value;
    if (typed && typed.length < SHORTEST_PASSCODE) {
        tell(`A passcode is ${SHORTEST_PASSCODE} characters or more, or none.`);
        return Promise.resolve(null);
    }
    const never = lasts.value === 'never';
    return oneAtATime(() => {
        make.disabled = true;
        return (never ? askYes('A link that never ends works until you revoke it. Make it so?', { title: 'Share publicly', yes: 'Make link' })
            : Promise.resolve(true)).then(yes => {
            if (!yes) { make.disabled = false; return null; }
            const body = { collection: kept.id, title: title.value, days: never ? null : Number(lasts.value), show_name: showName.checked,
                passcode: typed || null };
            // Refused (a live link made in another tab meanwhile, the collection deleted): the sheet shows what is there now.
            return sendShares('make', body).then(made => redraw(kept, '', made),
                err => redraw(kept, failureSaid(err, 'The link could not be made.')));
        });
    });
}

function updateFromSheet(link) {
    const { kept } = sharing.sheet;
    return updateLink(link.id).then(said => said && redraw(kept, said), err => redraw(kept, failureSaid(err, 'The link could not be updated.')));
}

function revokeFromSheet(link) {
    const { kept } = sharing.sheet;
    return askYes(`Revoke the link to ${kept.name}? Anyone holding it sees "This link has ended" from now on.`, { title: 'Revoke public link', yes: 'Revoke' })
        .then(yes => yes && oneAtATime(() => sendShares('revoke', { id: link.id })
            .then(reply => redraw(kept, reply.changed ? 'The link is revoked.' : 'The link had ended already.'),
                err => redraw(kept, failureSaid(err, 'The link could not be revoked.')))));
}

/** Share publicly the collection `kept` ({id, name}): the sheet, or, to a person who may not, what to ask. */
export function shareCollection(kept) {
    if (!maySharePublicly()) return tellOwner(ASK_THE_ADMIN, { title: 'Share publicly' });
    closeSheet();
    const said = buildElement('p', { className: 'share-said', attrs: { role: 'status' } });
    const body = buildElement('div', { className: 'share-body' }, [buildElement('p', { text: 'Reading the collection...' })]);
    const close = sheetButton('Close', closeSheet);
    const overlay = buildElement('div', { className: 'modal-overlay active share-sheet', attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-label': `Share ${kept.name} publicly` } }, [
        buildElement('div', { className: 'modal-container' }, [
            buildElement('div', { className: 'modal-header' }, [buildElement('h2', { text: `Share publicly: ${kept.name}` })]),
            buildElement('div', { className: 'modal-body' }, [body, said]),
            buildElement('div', { className: 'modal-footer' }, [close])])]);
    sharing.sheet = { kept, overlay, body, said };
    document.body.append(overlay);
    holdFocus(overlay, { cancel: closeSheet, focus: close });
    return redraw(kept, '');
}
