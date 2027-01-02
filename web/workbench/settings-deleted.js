/**
 * What TagPup's bin keeps, in the Deleted photos group of Settings, This library (settings.js; docs/plans/linux-install.md,
 * "See and empty"; scenario F28): each file it keeps, by its path below its day, the day it was deleted, the day the
 * daily job removes it and its size, never a picture; Remove for good for one, Empty the bin for all, each after its
 * confirm naming the count and the size. What the server removed is said, and the bin listed again as it is now.
 *
 * Nothing here is a path the page makes: a file is sent back as /api/deleted listed it, and the server removes only
 * what its own listing gives. A whole Empty is held to the listing shown (`seen`): a delete since, or another tab's
 * Empty, refuses it, nothing removed, and the bin is shown as it is now. A root folder that did not answer is said,
 * its files neither listed nor emptied. One read is shown: a reply to a read asked before the last is dropped. A read
 * asked while an Empty is removing waits for it: taken part-way through, it would replace the Empty's own listing.
 */
import { api, failureSaid } from './common/api.js';
import { askYes, holdWhileAsked } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { sizeSaid } from './common/sizes.js';
import { state } from './state.js';

/** What names a file of the bin to the server, as /api/deleted lists it. */
const NAMED = ['root', 'top', 'day', 'path', 'size'];

const filesSaid = count => `${count.toLocaleString()} file${count === 1 ? '' : 's'}`;

/** The bin's place in the Deleted photos group: made once, moved into the group each time the groups are drawn. */
export function binSection() {
    const bin = state.settings.bin;
    if (!bin.parts) {
        const summary = buildElement('p', { className: 'settings-info settings-bin-summary', text: 'Reading what the bin keeps...' });
        const list = buildElement('div', { className: 'settings-bin-list' });
        const status = buildElement('span', { className: 'settings-bin-status', attrs: { role: 'status' } });
        const empty = buildElement('button', { className: 'btn btn-secondary btn-sm settings-bin-empty',
            text: 'Empty the bin...', title: 'Remove every file TagPup keeps of this library for good',
            attrs: { type: 'button', disabled: true } });
        empty.addEventListener('click', () => holdWhileAsked(empty, emptyAll));
        const section = buildElement('div', { className: 'settings-bin' }, [
            buildElement('h4', { text: "What TagPup's bin keeps" }), summary, list,
            buildElement('div', { className: 'settings-bin-actions' }, [empty, status]),
        ]);
        bin.parts = { section, summary, list, status, empty };
    }
    return bin.parts.section;
}

function say(text) {
    state.settings.bin.parts.status.textContent = text;
}

/** One kept file's row: its path, its days and its size, and Remove for good. */
function fileRow(file) {
    const remove = buildElement('button', { className: 'btn btn-secondary btn-sm settings-bin-remove', text: 'Remove for good',
        title: `Remove ${file.path} for good`, attrs: { type: 'button' } });
    remove.addEventListener('click', () => holdWhileAsked(remove, () => emptyOne(file)));
    const where = file.top ? `${file.root} (${file.top})` : file.root;
    return buildElement('li', { className: 'settings-bin-file', data: { path: file.path } }, [
        buildElement('span', { className: 'settings-bin-path', text: file.path, title: `Under ${where}` }),
        buildElement('span', { className: 'settings-bin-days', text: `deleted ${file.day}, goes ${file.goes}` }),
        buildElement('span', { className: 'settings-bin-size', text: sizeSaid(file.size) }),
        remove,
    ]);
}

/** Show `listing` (/api/deleted's answer, or an Empty's, which lists it again). */
function showListing(listing) {
    const bin = state.settings.bin;
    bin.listing = listing;
    const { summary, list, empty } = bin.parts;
    const away = listing.away.map(root => buildElement('p', { className: 'validation-error settings-bin-away',
        text: `${root} did not answer: what TagPup keeps there is not listed, and is not emptied.` }));
    summary.textContent = listing.count ? `${filesSaid(listing.count)}, ${sizeSaid(listing.bytes)}.`
        : 'Nothing is kept.';
    const rows = listing.files.map(fileRow);
    const cut = listing.cut ? [buildElement('p', { className: 'settings-info',
        text: `The first ${listing.files.length.toLocaleString()} are listed; Empty the bin removes all ${listing.count.toLocaleString()}.` })] : [];
    const shown = listing.count ? [buildElement('details', { className: 'settings-bin-details' }, [
        buildElement('summary', { text: listing.count === 1 ? 'Show the file' : 'Show each file' }),
        buildElement('ul', { className: 'settings-bin-files' }, rows), ...cut])] : [];
    replaceContent(list, ...away, ...shown);
    empty.disabled = !listing.count;
}

/** Read what the bin keeps and show it. */
export function readBin() {
    if (state.settings.emptying) return state.settings.emptying.then(readBin);
    const bin = state.settings.bin;
    const read = ++bin.reads;
    return api.fetch('/api/deleted').then(res => api.answered(res, "Could not read what TagPup's bin keeps."))
        .then((listing) => {
            if (read === bin.reads && bin.parts) showListing(listing);
        }, (err) => {
            if (read !== bin.reads || !bin.parts) return;
            bin.parts.summary.textContent = failureSaid(err, "Could not read what TagPup's bin keeps.");
        });
}

/** Send `body` to the Empty, say what it removed, or why it removed nothing, and show the bin as it is now. */
function sendEmpty(body) {
    const bin = state.settings.bin;
    const read = ++bin.reads;
    say('Removing...');
    const sent = api.fetch('/api/deleted/empty', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body) }).then(res => api.answered(res, 'Nothing was removed.'))
        .then((reply) => {
            say(reply.message);
            if (read === bin.reads) showListing(reply);
        }, (err) => {
            say(failureSaid(err, 'Nothing was removed.'));
            if (err.extra && Array.isArray(err.extra.files) && read === bin.reads) showListing(err.extra);
        });
    // Every Empty in flight, this one with those before it: a second Remove may be asked while the first removes.
    const all = Promise.allSettled([state.settings.emptying, sent]).then(() => {
        if (state.settings.emptying === all) state.settings.emptying = null;
    });
    state.settings.emptying = all;
    return sent;
}

async function emptyOne(file) {
    const yes = await askYes(`Remove ${file.path} (${sizeSaid(file.size)}) for good? It cannot be put back.`,
        { title: 'Remove for good', yes: 'Remove for good' });
    if (!yes) return;
    await sendEmpty({ item: Object.fromEntries(NAMED.map(key => [key, file[key]])) });
}

async function emptyAll() {
    const { listing } = state.settings.bin;
    if (!listing || !listing.count) return;
    const yes = await askYes(`Remove all ${filesSaid(listing.count)} (${sizeSaid(listing.bytes)}) TagPup keeps of this `
        + 'library for good? They cannot be put back.', { title: 'Empty the bin', yes: 'Empty the bin' });
    if (!yes) return;
    await sendEmpty({ all: true, seen: listing.seen });
}
