/**
 * The Select step's iCloud shared albums (docs/plans/icloud-shared-album-link.md, SA2; owner, 2026-12-22: "the primary way
 * other photos are shared with us"): Add a shared album asks for the album's link in a field whose text is hidden as a
 * password's (common/dialog.js askName) and sends it once, in a POST body (/api/gather/sources/add, `link`): the server
 * reads the album once to name its card, and the dialog says it is reading the album until it answers; a refusal's
 * sentence is said in the dialog, the field kept for a second try, nothing kept. The link is a key to photos of the family,
 * many of them children: it is in no address, no query, no GET, nothing of the page's state and no log, and once pasted it
 * is never shown again. One card per album the gathering holds (the reply's `added`, source icloud_link, keyed by its
 * place, the link's SHA-256, never the link): the album's name as Apple gave it, that its photos are Apple's reduced
 * copies, the server's line (gathering-sources.js lineOf: what it brought in, the album no longer opening, an album that
 * listed 0 items), Fetch (only what is new; one press out at a time, pressOnce) and Remove (what it brought in stays). Any
 * admin may fetch an album another added: it is no connection of theirs (gatherings.one's `connection` null).
 */
import { failureSaid } from './common/api.js';
import { askName, askYes } from './common/dialog.js';
import { buildElement } from './common/dom.js';
import { refusedOn } from './gathering-accounts.js';
import { cardButton, lineOf, pressOnce, sayStep, sourceCard, sourcesAsk } from './gathering-sources.js';
import { state } from './state.js';

const SOURCE = 'icloud_link';
const VERB = 'Fetch';
const ADD = 'Add a shared album';
/** The paste's field, as the owner finds the link on their phone. */
export const PASTE = "Paste the album's link (iCloud > the album > Share > Public Website)";
/** What every album's photos are (the plan: Apple's reduced copies, the owner's limits accepted 2026-12-22). */
export const COPIES = "Apple's reduced copies (photos about 2048 px, videos 720p)";

/** An album's name as its card says it: Apple's, as the server kept it (icloud_link.UNNAMED for an album Apple names not). */
const nameOf = source => source.folder_name;

/** The album's line (lineOf): its server's sentences say what to do, so no "Fetch goes on" is added to them. */
const albumLine = source => lineOf(source, { verb: VERB, goesOn: false,
    idle: `Nothing brought in yet: ${VERB} brings in the album's photos and videos taken in the dates.` });

/** Add a shared album: the link asked for and sent, the dialog open until the server named the album or said why not. */
function addAlbum(g) {
    return pressOnce(g.id, `${SOURCE}-add`, () => {
        let added = null;
        const send = link => sourcesAsk('/api/gather/sources/add', { id: g.id, source: SOURCE, link }).then((answer) => {
            added = answer.source;
            return true;
        }, err => failureSaid(err, 'The server did not answer: no album was added.'));
        return askName(PASTE, '', { type: 'password', check: send, checking: 'Reading the album...' }).then(() => {
            if (added) sayStep(g.id, `${nameOf(added)} is added: ${VERB} brings in its photos and videos.`);
        });
    });
}

/** Fetch: the album asked for what it holds and only what is new brought in. */
function fetchAlbum(g, source) {
    return pressOnce(g.id, `${SOURCE}|${source.folder}`, () => sourcesAsk('/api/gather/fetch',
        { id: g.id, source: SOURCE, account: 0, folder: source.folder, again: true })
        .then(answer => sayStep(g.id, answer.fetching ? `Fetching ${nameOf(source)}: only what was not brought in yet comes.`
            : `${nameOf(source)} has nothing more to bring in.`),
        err => refusedOn(g.id, err, 'The server did not answer: nothing was fetched.')));
}

/** Remove: the album taken off the gathering, its link forgotten; what it brought in stays. */
function removeAlbum(g, source) {
    return pressOnce(g.id, `${SOURCE}-remove|${source.folder}`, () => askYes(
        `What ${nameOf(source)} brought in stays in the gathering. To fetch from it again, paste its link again.`,
        { title: `Remove ${nameOf(source)}?`, yes: 'Remove' }).then(yes => (!yes ? null
        : sourcesAsk('/api/gather/sources/remove', { id: g.id, source: SOURCE, account: 0, folder: source.folder })
            .then(answer => sayStep(g.id, answer.changed ? `${nameOf(source)} is removed.` : `${nameOf(source)} was removed already.`),
                err => refusedOn(g.id, err, 'The server did not answer: the album was not removed.')))));
}

/** One album's card. */
function albumCard(g, source) {
    const out = state.gatherSelect.out;
    const fetching = source.state === 'fetching';
    const card = sourceCard('icloud', SOURCE, nameOf(source), COPIES, [
        buildElement('p', { className: 'gather-card-text', text: albumLine(source) }),
        buildElement('div', { className: 'gather-card-buttons' }, [
            cardButton(VERB, () => fetchAlbum(g, source), { primary: true, disabled: fetching || out.has(`${SOURCE}|${source.folder}`) }),
            cardButton('Remove', () => removeAlbum(g, source), { disabled: out.has(`${SOURCE}-remove|${source.folder}`) })])],
    source.state === 'done');
    card.dataset.album = source.folder;
    return card;
}

/** The iCloud shared-album cards of the gathering `g`: one per album it holds, the last with Add a shared album; one card
 * saying none is added, with it, when it holds none. */
export function albumCards(g) {
    const albums = (g.added || []).filter(each => each.source === SOURCE);
    const cards = albums.map(source => albumCard(g, source));
    if (!cards.length) {
        cards.push(sourceCard('icloud', SOURCE, 'iCloud shared album', 'No album added', [buildElement('p', {
            className: 'gather-card-text', text: `A shared album's link brings in its photos and videos: ${COPIES}.` })]));
    }
    cards[cards.length - 1].append(buildElement('div', { className: 'gather-card-buttons' }, [
        cardButton(ADD, () => addAlbum(g), { disabled: state.gatherSelect.out.has(`${SOURCE}-add`) })]));
    return cards;
}
