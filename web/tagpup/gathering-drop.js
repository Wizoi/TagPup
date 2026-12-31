/**
 * The Select step's guest drop link card on the TagPup page (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18, #5124;
 * the workbench's guest link card, whose page is gone: V4). The gathering's link as GET /api/drop lists it (every library's links are listed:
 * the one of the gathering shown is taken, by its id): open until its date, open past it (still taking files, each marked
 * late, until it is closed), or closed, and how many guests sent how many files. Its address and passcode are kept by no
 * server (the token and passcode are given once, by POST /api/drop/make), so they are shown, with Copy link and Show QR,
 * only from the make's answer while this page stays on the gathering and the link listed is that make's (the same closing
 * instant: one made again on another page shows none of this one's); a link made earlier says so and offers a new one.
 * With no public name the make gives a path and a note, both said, and no QR. A new link is open the days the owner
 * chooses (LINK_DAYS; the server takes at most 30), files after them still taken, marked late, until Close.
 * Close link asks, then POST /api/drop/close: the link answers guests 410 from then on, the uploads being sent removed and
 * every file a guest was told was sent left to reach the review (`taking_in`; DECISIONS 2026-12-31), and says what it
 * closed. One press out at a time; the link read again after each.
 */
import { failureSaid } from './common/api.js';
import { askOwner, askYes } from './common/dialog.js';
import { buildElement } from './common/dom.js';
import { qrSvg } from './common/qr.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { cardButton, pressOnce, sayStep, sourceCard, sourcesAsk, stillShown } from './gathering-sources.js';

/** The days a new link may stay open before its date (the server takes at most 30); 7 chosen first (state.js `linkDays`). */
export const LINK_DAYS = Object.freeze([1, 3, 7, 14, 30]);
const DAY_MS = 24 * 60 * 60 * 1000;

const linkWhen = at => new Date(at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

/** The make `made` still the live link of the read `read` (the same closing instant), else null; kept while the link could not be read. */
const madeStill = (made, read) => (made && (read.problem || (read.link && read.link.live && read.link.closes_at === made.closes_at)) ? made : null);

/** Read the link of the gathering `id`, kept for it (a reply for another gathering or from before a make dropped), and draw the step. */
export function readDropLink(id) {
    const sel = state.gatherSelect;
    const mine = ++sel.dropAsks;
    sel.drop = { ...(sel.drop || {}), reading: true };
    return sourcesAsk('/api/drop').then(({ links }) => ({ link: links.find(each => each.gathering === id) || null, problem: '' }),
        err => ({ link: null, problem: failureSaid(err, 'Its guest link could not be read.') })).then((read) => {
        if (!stillShown(id) || mine !== sel.dropAsks) return;
        sel.drop = { made: madeStill(sel.drop && sel.drop.made, read), ...read, reading: false };
        upper.drawSelect();
    });
}

/** How long a new link is open, chosen on the card. */
function daysChoice() {
    const sel = state.gatherSelect;
    const select = buildElement('select', { className: 'gather-card-select', attrs: { 'aria-label': 'Days the link is open' } },
        LINK_DAYS.map(days => buildElement('option', { text: days === 1 ? '1 day' : `${days} days`, attrs: { value: days } })));
    select.value = String(sel.linkDays);
    select.addEventListener('change', () => { sel.linkDays = Number(select.value); });
    return buildElement('label', { className: 'gather-card-text', attrs: { 'data-needs': 'admin' } }, ['Open for ', select]);
}

/** Make a link (a new one replaces the old, asked first), open the days chosen; its address and passcode kept to show. */
function makeLink(g) {
    const live = state.gatherSelect.drop.link && state.gatherSelect.drop.link.live;
    return (live ? askYes('Make a new guest link? The old address then opens nothing, and its unfinished uploads are removed.',
        { title: 'New guest link', yes: 'Make a new link' }) : Promise.resolve(true)).then((yes) => {
        if (!yes) return null;
        const closesAt = new Date(Date.now() + state.gatherSelect.linkDays * DAY_MS - 60 * 1000).toISOString().replace(/\.\d{3}Z$/, 'Z');
        return pressOnce(g.id, 'drop', () => sourcesAsk('/api/drop/make', { gathering: g.id, closes_at: closesAt }).then((made) => {
            if (!stillShown(g.id)) return null;
            state.gatherSelect.dropAsks += 1;   // a read sent before this make holds no passcode
            state.gatherSelect.drop.made = made;
            sayStep(g.id, 'The guest link is made: give guests its address and passcode.');
            return readDropLink(g.id);
        }, err => sayStep(g.id, failureSaid(err, 'The server did not answer: no link was made.'), true)));
    });
}

/** What a Close left to reach the review: the files its guests were told were sent, `count` of them. */
const sentBeforeClose = count => (count === 1 ? ' 1 file sent before it closed will be in the review.'
    : ` ${count.toLocaleString()} files sent before it closed will be in the review.`);

/** Close link: asked first, then closed, said as the server answered. */
function closeLink(g) {
    return askYes('Close the guest link? Guests can send nothing more through it, and uploads under way are removed. '
        + 'The photos they sent stay in this gathering.', { title: 'Close the guest link', yes: 'Close link' }).then((yes) => {
        if (!yes) return null;
        return pressOnce(g.id, 'drop', () => sourcesAsk('/api/drop/close', { gathering: g.id }).then((answer) => {
            if (!stillShown(g.id)) return null;
            state.gatherSelect.drop.made = null;
            sayStep(g.id, !answer.changed ? 'The guest link was closed already.'
                : `The guest link is closed.${answer.removed ? ` ${answer.removed} unfinished uploads removed.` : ''}${
                    answer.taking_in ? sentBeforeClose(answer.taking_in) : ''}`);
            return readDropLink(g.id);
        }, err => sayStep(g.id, failureSaid(err, 'The server did not answer: the link may not be closed.'), true)));
    });
}

/** Copy link: the address to the clipboard, said either way. */
function copyLink(id, address) {
    const copied = navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(address) : Promise.reject(new Error('none'));
    copied.then(() => sayStep(id, 'The link is copied.'), () => sayStep(id, `Copy the link by hand: ${address}`, true));
}

/** Show QR: the address's QR code (made on this PC, web/common/qr.js) in a dialog. */
function showQr(address) {
    return askOwner({ title: 'Guest link', key: 'gather-drop-qr', className: 'gather-drop-qr',
        field: buildElement('figure', { className: 'share-qr' }, [qrSvg(address, 'QR code of the guest link'), buildElement('figcaption', { text: 'Scan to open' })]),
        choices: [['done', 'Done']], primary: 'done', cancel: 'done' });
}

/** The card's line: open until when, late, or closed, and who sent what. */
function dropLine(link) {
    if (!link) return 'No guest link yet';
    const sent = `${link.guests.toLocaleString()} people sent ${link.files.toLocaleString()}`;
    if (!link.live) return `Closed · ${sent}`;
    return `${link.late ? `Past its date, ${linkWhen(link.closes_at)}: files sent now come in marked late` : `Open until ${linkWhen(link.closes_at)}`} · ${sent}`;
}

/** The guest drop link card of the gathering `g`. */
export function dropCard(g) {
    const sel = state.gatherSelect;
    if (!sel.drop) readDropLink(g.id);
    const drop = sel.drop || { reading: true };
    const out = sel.out.has('drop');
    const made = drop.made;
    const address = made && (made.address || made.path);
    const link = drop.link;
    const body = [];
    if (drop.problem) body.push(buildElement('p', { className: 'gather-problem', text: drop.problem }));
    else if (drop.reading && !link) body.push(buildElement('p', { className: 'gather-muted', text: 'Reading its guest link...' }));
    if (link && link.live && address) {
        body.push(buildElement('p', { className: 'gather-card-mono', text: `${address} · passcode ${made.passcode}` }),
            made.address || !made.note ? null : buildElement('p', { className: 'gather-problem', text: made.note }),
            buildElement('p', { className: 'gather-card-text', text: 'Guests see only what they sent. Anything sent after its date still comes in, marked late.' }),
            buildElement('div', { className: 'gather-card-buttons' }, [cardButton('Copy link', () => copyLink(g.id, address)),
                made.address ? cardButton('Show QR', () => showQr(made.address)) : null, cardButton('Close link', () => closeLink(g), { disabled: out })]));
    } else if (link && link.live) {
        body.push(buildElement('p', { className: 'gather-card-text', text: 'Its address and passcode were shown when it was made; a new link shows new ones, and the old address then opens nothing.' }),
            daysChoice(), buildElement('div', { className: 'gather-card-buttons' }, [cardButton('Make a new link', () => makeLink(g), { disabled: out }),
                cardButton('Close link', () => closeLink(g), { disabled: out })]));
    } else if (!drop.reading || link) {
        body.push(buildElement('p', { className: 'gather-card-text', text: 'Guests open a link, type a passcode and their name, and send their photos and videos. What comes after its days still arrives, marked late, until you close it.' }),
            daysChoice(), buildElement('div', { className: 'gather-card-buttons' }, [cardButton(link ? 'Make a new link' : 'Make a guest link', () => makeLink(g), { primary: true, disabled: out })]));
    }
    return sourceCard('drop', 'drop', 'Guest drop link', dropLine(link), body, Boolean(link && link.live));
}
