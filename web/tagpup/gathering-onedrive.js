/**
 * The Select step's OneDrive cards (DECISIONS 2026-12-19, "A ONEDRIVE SOURCE IS AN ACCOUNT AND A FOLDER"): one card per
 * Microsoft connection, naming its account and the one folder it scans. A connection whose folder is still to choose
 * (just signed in) offers it once: Use Camera Roll, or Choose another folder… (GET /api/gather/onedrive/folders, a folder
 * by its reference, never a path) and Use this folder (POST /api/gather/onedrive/choose), or Remove this connection (POST
 * /api/connected/remove, Your accounts' own); a read after the last asked, or for a gathering no longer shown, is dropped. A chosen one has ONE verb, Bring in new photos (POST /api/gather/fetch with
 * `again`: the source added and fetched over the gathering's dates, only what is new, every decision kept), one press out
 * at a time (`pressOnce`), its line what came in and who holds the rest (broughtLine). A source of a folder the connection
 * no longer scans (`past`) shows its result, no verb; a source on no card of the admin's own connections (another admin's,
 * named by its sender as the reply sends it, or one removed: cardlessSources) is a card of its own with its result and no
 * verb, as Google's is. A connection to sign in again says so and offers Sign in again on its card; another folder is the
 * account connected again (Connect a OneDrive account), back on this page, both begun here and said on the step.
 */
import { buildElement } from './common/dom.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { signInNext } from './common/connected-back.js';
import { broughtLine, cardButton, cardlessNote, cardlessSources, pressOnce, sayStep, senderOf, sourceCard, sourcesAsk, stillShown }
    from './gathering-sources.js';
import { accountSaid, accountsOf, keepAccounts, refusedOn } from './gathering-accounts.js';

const VERB = 'Bring in new photos';

/** The folder a connection (or a source) scans, as its card names it: a chosen folder by the name the chooser sent. */
const folderSaid = account => (account.folder ? account.folder_name : 'Camera Roll');

/** The service sends the browser back here after `path` (a sign-in begun), or says why it cannot. */
function signIn(g, path, body, fallback) {
    return sourcesAsk(path, { ...body, next: signInNext() })
        .then(({ url }) => { window.location.assign(url); }, err => refusedOn(g.id, err, fallback));
}

/** The folder `folder` ('' the drive's top) of `account` read for Choose another folder…, drawn when still the last asked. */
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

function closeBrowse() {
    const sel = state.gatherSelect;
    sel.browse = null;
    sel.browseReads += 1;
    upper.drawSelect();
}

/** The connection's folder chosen once: the reply's connection kept in the accounts the step read, so every card shows it
 * (the gathering read again after, pressOnce). */
function choose(g, account, folder, name) {
    return pressOnce(g.id, `onedrive-choose|${account.id}`, () => sourcesAsk('/api/gather/onedrive/choose',
        { account: account.id, folder, folder_name: name })
        .then(({ account: kept }) => {
            state.gatherSelect.browse = null;
            keepAccounts(accounts => accounts.map(each => (each.id === kept.id ? kept : each)));
            sayStep(g.id, `${folderSaid(kept)} is this account's folder, for every gathering.`);
        }, err => refusedOn(g.id, err, 'The server did not answer: no folder was chosen.')));
}

/** The connection `account`, waiting for its folder, removed: the account connected again for the folder another of its
 * connections scans (choose refused SAME_FOLDER) leaves no card asking for a folder on every gathering. The service's
 * sentence on its access is said only when no other connection of the account is left: removing TagPup from the
 * account's permissions there would end that one too. */
function letGo(g, account) {
    return pressOnce(g.id, `onedrive-remove|${account.id}`, () => sourcesAsk('/api/connected/remove', { id: account.id })
        .then((answer) => {
            keepAccounts(accounts => accounts.filter(each => each.id !== account.id));
            const kept = (accountsOf('microsoft')[0] || []).some(each => each.service_account_id === account.service_account_id);
            const who = accountSaid(account);
            sayStep(g.id, !answer.changed ? `The connection of ${who} was removed already.`
                : (!kept && answer.said) || `The connection of ${who} waiting for its folder is removed; its other connection is kept.`);
        }, err => refusedOn(g.id, err, 'The server did not answer: the connection was not removed.')));
}

/** Choose once: Camera Roll first, or another folder browsed; or the connection removed (letGo). */
function chooseRows(g, account) {
    const browse = state.gatherSelect.browse;
    const out = state.gatherSelect.out.has(`onedrive-choose|${account.id}`);
    const removing = state.gatherSelect.out.has(`onedrive-remove|${account.id}`);
    const intro = buildElement('p', { className: 'gather-card-text',
        text: 'Choose the folder this account brings photos from, once: it is kept for every gathering. For another folder, connect the account again.' });
    if (!browse || browse.account !== account.id) {
        return [intro, buildElement('div', { className: 'gather-card-buttons' }, [
            cardButton('Use Camera Roll', () => choose(g, account, '', ''), { primary: true, disabled: out }),
            cardButton('Choose another folder…', () => browseTo(g, account, '')),
            cardButton('Remove this connection', () => letGo(g, account), { disabled: removing })])];
    }
    const shown = browse.reply;
    if (!shown) return [intro, buildElement('p', { className: 'gather-muted', text: 'Reading the folder...' }), cardButton('Close', closeBrowse)];
    const here = shown.folder;
    return [intro, buildElement('p', { className: 'gather-card-text', text: `${here.path || here.name} holds ${shown.photos.toLocaleString()} photos and videos.` }),
        buildElement('div', { className: 'gather-card-buttons' }, [
            shown.parent !== null ? cardButton('Up', () => browseTo(g, account, shown.parent)) : null,
            cardButton('Use this folder', () => choose(g, account, here.id, here.path || here.name), { primary: true, disabled: out }),
            cardButton('Close', closeBrowse)]),
        buildElement('div', { className: 'gather-card-buttons' }, shown.folders.length
            ? shown.folders.map(each => cardButton(`${each.name} (${each.child_count.toLocaleString()})`, () => browseTo(g, account, each.id)))
            : [buildElement('p', { className: 'gather-muted', text: 'No folder in it.' })])];
}

/** Bring in new photos: the connection's source added or run again, only what is new coming. */
function bringIn(g, account) {
    return pressOnce(g.id, `onedrive|${account.id}`, () => sourcesAsk('/api/gather/fetch', { id: g.id, source: 'onedrive', account: account.id, again: true })
        .then(answer => sayStep(g.id, answer.fetching ? `Bringing in from ${folderSaid(account)}: only photos not brought in yet come.`
            : 'OneDrive has nothing more to bring in.'),
        err => refusedOn(g.id, err, 'The server did not answer: nothing was brought in.')));
}

/** What the connection's source holds, said; `account` null for a source whose connection was removed (no verb). */
function lineOf(source, account) {
    if (!source) return `Nothing brought in yet: ${VERB} reads ${folderSaid(account)} for the photos taken in the dates.`;
    if (source.state === 'fetching') return `Bringing in: ${source.fetched.toLocaleString()} so far.`;
    if (source.state === 'stopped') return `Stopped${source.said ? `: ${source.said}` : '.'}${account ? ` ${VERB} goes on.` : ''}`;
    if (source.state === 'done') return `${broughtLine(source, VERB)}.`;
    return 'Waiting to bring in.';
}

/** One Microsoft connection's card; its name carries its folder when another of `mine` is the same account, so the
 * two cards of one account connected for two folders are told apart by name. */
function accountCard(g, account, mine) {
    const added = (g.added || []).filter(each => each.source === 'onedrive' && each.account_id === account.id);
    const source = added.find(each => !each.past);
    const twice = mine.some(other => other.id !== account.id && other.service_account_id === account.service_account_id);
    const folder = account.folder === null ? 'folder to choose' : folderSaid(account);
    const name = `OneDrive: ${accountSaid(account)}${twice ? ` (${folder})` : ''}`;
    const body = [];
    let line = account.folder === null ? 'Choose its folder' : folderSaid(account);
    if (account.status === 'needs_sign_in') {
        line = 'Needs signing in again';
        body.push(buildElement('p', { className: 'gather-problem', text: 'Microsoft turned this account away: sign it in again.' }),
            buildElement('div', { className: 'gather-card-buttons' }, [cardButton('Sign in again',
                () => signIn(g, '/api/connected/sign-in-again', { id: account.id }, 'The sign-in could not be begun.'), { primary: true })]));
    } else if (account.folder === null) {
        body.push(...chooseRows(g, account));
    } else {
        const fetching = Boolean(source && source.state === 'fetching');
        body.push(buildElement('p', { className: 'gather-card-text', text: lineOf(source, account) }),
            buildElement('div', { className: 'gather-card-buttons' }, [cardButton(VERB, () => bringIn(g, account),
                { primary: true, disabled: fetching || state.gatherSelect.out.has(`onedrive|${account.id}`) })]));
    }
    for (const past of added.filter(each => each.past)) {
        body.push(buildElement('p', { className: 'gather-muted', text: `Earlier, from ${past.folder_name}: ${broughtLine(past, VERB)}.` }));
    }
    return sourceCard('onedrive', 'onedrive', name, line, body, Boolean(source && source.state === 'done'));
}

/** A source on no card of the admin's own connections (cardlessSources): the folder it scanned, whose it is or that it is no
 * longer connected (cardlessNote, `unknown` while the connections are not known), and its result, no verb. */
function cardlessCard(g, source, unknown) {
    const card = sourceCard('onedrive', 'onedrive', 'OneDrive', folderSaid(source), [...cardlessNote(g, source, 'Microsoft', unknown),
        buildElement('p', { className: 'gather-card-text', text: lineOf(source, null) })], source.state === 'done');
    card.dataset.account = String(source.account_id);
    if (source.connection === 'another') card.setAttribute('aria-label', `OneDrive, ${senderOf(g, source)}`);
    return card;
}

/** The OneDrive cards of the gathering `g`: one per Microsoft connection of the admin's own, one per source on no such card,
 * then, once the connections are read, Connect a OneDrive account. */
export function driveCards(g) {
    const [mine, unknown] = accountsOf('microsoft');
    const cards = [...(mine || []).map(account => accountCard(g, account, mine)),
        ...cardlessSources(g, 'onedrive', mine).map(source => cardlessCard(g, source, unknown))];
    if (!mine) return cards.length ? cards : [sourceCard('onedrive', 'onedrive', 'OneDrive', '', unknown)];
    if (!mine.length) {
        cards.push(sourceCard('onedrive', 'onedrive', 'OneDrive', 'No account connected', [buildElement('p', {
            text: 'No Microsoft account is connected. Connect one here, or add one in Your accounts.' })]));
    }
    const connect = () => signIn(g, '/api/connected/start', { service: 'microsoft' }, 'The sign-in could not be begun.');
    cards[cards.length - 1].append(buildElement('div', { className: 'gather-card-buttons' }, [cardButton('Connect a OneDrive account', connect)]));
    return cards;
}
