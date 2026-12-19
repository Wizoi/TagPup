/**
 * The guest drop link of the gathering open, a choice of Add source (gather-add.js; docs/plans/event-gathering.md, N1
 * over D1's routes: GET /api/drop, POST /api/drop/make; docs/SPEC_TAGPUP_GUI.md).
 *
 * The link the gathering has (GET /api/drop's entry for it) is said: open until when, open past its date (still taking
 * files, each marked late, until it is closed), or closed, and how many guests sent how many files. Its address and passcode are not kept by the server, so they are not shown again: Make a new link
 * replaces it (asked first: the old address then opens nothing). Make a drop link sends `closes_at` (7 days from now
 * first chosen, at most 30) and shows what the server gave once: the address with Copy and its QR code (the public
 * door's address only, web/common/qr.js, made on this PC), and the passcode with Copy, said as shown this once. What
 * was made stays shown while the gathering stays open.
 */
import { api, failureSaid } from './common/api.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { qrSvg } from './common/qr.js';
import { copyRow } from './common/share-sheet.js';
import { state } from './state.js';

/** How long a link stays open: the choices, 7 days first chosen; the server takes at most 30 days. */
const HOW_LONG = Object.freeze([['1', '1 day'], ['3', '3 days'], ['7', '7 days'], ['14', '14 days'], ['30', '30 days']]);
const DAY_MS = 24 * 60 * 60 * 1000;

const when = at => new Date(at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

/** The link the gathering has, in a sentence. */
function linkSaid(link) {
    const sent = `${link.guests.toLocaleString()} guests sent ${link.files.toLocaleString()} files`;
    if (!link.live) return `Its drop link is closed. ${sent}.`;
    const open = link.late ? `Its drop link is still open after its date, ${when(link.closes_at)}: files sent now are marked late.`
        : `Its drop link is open until ${when(link.closes_at)}.`;
    return `${open} ${sent}. Its address and passcode were shown when it was made; a new link replaces it.`;
}

/** What /api/drop/make gave: the address with Copy and its QR code, the passcode with Copy. */
function madePart(made, say) {
    const address = made.address || made.path;
    return buildElement('div', { className: 'gather-drop-made' }, [
        buildElement('p', { text: 'Give guests this address and the passcode. They type their name and send their photos and videos.' }),
        copyRow(address, { label: 'The drop link', noun: 'link', tell: say }),
        buildElement('p', {}, [buildElement('strong', { text: 'Passcode, shown this once: ' }), made.passcode]),
        copyRow(made.passcode, { label: 'The passcode', noun: 'passcode', tell: say }),
        made.address ? buildElement('figure', { className: 'share-qr' }, [qrSvg(made.address, 'QR code of the drop link'),
            buildElement('figcaption', { text: 'Scan to open' })]) : null,
        made.note ? buildElement('p', { className: 'gather-muted', text: made.note }) : null,
    ]);
}

/** Draw the drop part again, while the panel shows it. */
function redraw(panel, tools) {
    const body = panel.drop.body;
    if (state.gather.adding === panel && body && body.isConnected) replaceContent(body, ...dropParts(panel, tools));
}

function make(panel, tools, days) {
    const drop = panel.drop;
    const asked = drop.link && drop.link.live
        ? askYes('Make a new drop link? The old address then opens nothing, and its unfinished uploads are removed.',
            { title: 'New drop link', yes: 'Make a new link' })
        : Promise.resolve(true);
    asked.then(yes => {
        if (!yes) return;
        const closesAt = new Date(Date.now() + Number(days) * DAY_MS - 60 * 1000).toISOString().replace(/\.\d{3}Z$/, 'Z');
        tools.once(panel, () => api.fetch('/api/drop/make', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ gathering: panel.gathering, closes_at: closesAt }) })
            .then(res => api.answered(res, 'The server did not answer.'))
            .then(made => {
                drop.made = made;
                drop.link = { live: true, closes_at: made.closes_at, guests: 0, files: 0 };
                tools.say(panel, 'The drop link is made.');
                redraw(panel, tools);
            }, err => tools.say(panel, failureSaid(err, 'The server did not answer: no link was made.'), true)));
    });
}

function dropParts(panel, tools) {
    const drop = panel.drop;
    const howLong = buildElement('select', { className: 'gather-select', attrs: { 'aria-label': 'Open for' } },
        HOW_LONG.map(([days, text]) => buildElement('option', { text, attrs: { value: days } })));
    howLong.value = '7';
    const makeIt = buildElement('button', { className: 'btn btn-primary', text: drop.link ? 'Make a new link' : 'Make a drop link',
        attrs: { type: 'button' } });
    makeIt.addEventListener('click', () => make(panel, tools, howLong.value));
    let said;
    if (drop.problem) said = buildElement('p', { className: 'gather-problem', text: drop.problem });
    else if (drop.link) said = buildElement('p', { text: linkSaid(drop.link) });
    else said = buildElement('p', { className: 'gather-muted', text: drop.read ? 'This gathering has no drop link yet.' : 'Reading its drop link...' });
    return [said, drop.made ? madePart(drop.made, text => tools.say(panel, text)) : null,
        buildElement('div', { className: 'gather-toolbar' }, [buildElement('label', {}, ['Open for ', howLong]), makeIt])];
}

/**
 * The drop link's part of Add source for the panel's gathering, its link read when first shown. `tools`: gather-add.js's
 * `say(panel, text, problem)` and `once(panel, work)` (one request at a time).
 */
export function drawDrop(panel, tools) {
    const drop = panel.drop;
    drop.body = buildElement('div', { className: 'gather-drop' });
    replaceContent(drop.body, ...dropParts(panel, tools));
    if (!drop.asked) {
        drop.asked = true;
        api.fetch('/api/drop').then(res => api.answered(res, 'The server did not answer.')).then(({ links }) => {
            drop.problem = '';
            if (!drop.made) drop.link = links.find(each => each.gathering === panel.gathering) || null;
        }, err => {
            drop.problem = failureSaid(err, 'Its drop link could not be read.');
        }).then(() => {
            drop.read = true;
            redraw(panel, tools);
        });
    }
    return drop.body;
}
