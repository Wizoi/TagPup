/**
 * Public links, a view of the workbench page (/<library>/workbench/#links; docs/plans/public-share-links.md, cut 2b):
 * every public link of the home, over GET /api/shares (tagpup/web/share_routes.py), the admin's there and this PC's at
 * the local door. Each live link: its collection, who made it, how many photos, when it was made and when it ends,
 * whether it has a passcode, and Revoke (asked first). An album's link is marked Album: it never expires (it lasts until
 * the album goes back to Family or to a draft), so its age is shown ("made 3 weeks ago"), and its photos are what it
 * shows now, not a count frozen when it was made. Ended links (expired, revoked, their collection deleted) below,
 * greyed. A link's address is not here: it was shown once, when it was made (its token is kept only as a hash). Views
 * and last opened are not counted by the server, so not shown.
 *
 * One write at a time: a press while one is sent is told to wait, so rapid clicks post once. After each write the list
 * is read again, so what is shown is what the file holds; a reply to a read asked before the last is dropped. A link
 * revoked meanwhile (from its collection's sheet, in another tab) is said so.
 */
import { api } from './common/api.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './state.js';

const NONE = 'No public link yet. A collection is shared from its card in Collections, with Share.';

function said(text) {
    const parts = state.links.parts;
    if (parts) parts.status.textContent = text || '';
}

/** A request's JSON, or a rejection whose message is the server's sentence. */
function request(path, body) {
    const options = body === undefined ? undefined
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return api.fetch(path, options).then(res => api.answered(res, 'The server did not answer.'));
}

/** A day as the list shows it: `2026-12-12`, or the words for none. */
const day = (instant, none) => (instant ? instant.slice(0, 10) : none);

/** How long ago a link was made, at `now` (ms): "made today", "made 3 days ago", "made 3 weeks ago", "made 2 months ago". */
function madeAgo(instant, now = Date.now()) {
    const made = Date.parse(instant);
    if (Number.isNaN(made)) return '';
    const days = Math.max(0, Math.floor((now - made) / 86400000));
    const said = (n, unit) => `made ${n} ${unit}${n === 1 ? '' : 's'} ago`;
    if (days === 0) return 'made today';
    if (days === 1) return 'made yesterday';
    if (days < 14) return said(days, 'day');
    if (days < 61) return said(Math.floor(days / 7), 'week');
    if (days < 730) return said(Math.floor(days / 30), 'month');
    return said(Math.floor(days / 365), 'year');
}

function revoke(link) {
    const named = link.collection || 'a deleted collection';
    return askYes(`Revoke the public link to ${named}? Anyone holding it sees "This link has ended" from now on.`,
        { title: 'Revoke public link', yes: 'Revoke' }).then(yes => {
        if (!yes) return null;
        const l = state.links;
        if (l.busy) {
            said('Wait for the last change to be answered.');
            return null;
        }
        l.busy = true;
        return request('/api/shares/revoke', { id: link.id })
            .then(answer => said(answer.changed ? `The link to ${named} is revoked.` : `The link to ${named} had ended already.`),
                err => said(err.message || 'The server did not answer.'))
            .finally(() => {
                l.busy = false;
                readLinks();
            });
    });
}

function linkRow(link) {
    const revokeButton = buildElement('button', { className: 'btn btn-secondary', text: 'Revoke', attrs: { type: 'button' } });
    revokeButton.addEventListener('click', () => revoke(link));
    return buildElement('tr', { className: link.live ? '' : 'links-ended', data: { link: link.id } }, [
        buildElement('td', {}, [buildElement('strong', { text: link.collection || 'A deleted collection' }),
            link.album ? buildElement('span', { className: 'links-muted links-album', text: ' Album' }) : null,
            link.title ? buildElement('span', { className: 'links-muted', text: ` "${link.title}"` }) : null,
            link.library ? buildElement('span', { className: 'links-muted', text: ` in ${link.library.replace(/\.db$/i, '')}` }) : null]),
        buildElement('td', { text: link.made_by }),
        buildElement('td', { text: link.count.toLocaleString() }),
        buildElement('td', { text: link.album && link.live ? `${day(link.made_at, '')}, ${madeAgo(link.made_at)}` : day(link.made_at, '') }),
        buildElement('td', { text: link.live ? day(link.expires_at, 'Never')
            : link.paused ? 'Paused: its maker may not share now' : (link.revoked_at ? `Revoked ${day(link.revoked_at)}` : 'Ended') }),
        buildElement('td', { text: link.passcode ? 'Yes' : 'No' }),
        buildElement('td', {}, link.live || link.paused ? [revokeButton] : []),
    ]);
}

function linksTable(links, caption) {
    return buildElement('table', { className: 'links-table' }, [
        buildElement('caption', { text: caption }),
        buildElement('thead', {}, [buildElement('tr', {},
            ['Collection', 'Made by', 'Photos', 'Made', 'Ends', 'Passcode', ''].map(text => buildElement('th', { text })))]),
        buildElement('tbody', {}, links.map(linkRow)),
    ]);
}

/** The links read again; a reply to a read asked before the last is dropped. */
export function readLinks() {
    const l = state.links;
    if (!l.parts) return Promise.resolve();
    const read = ++l.reads;
    return request('/api/shares').then(({ shares }) => {
        if (read !== l.reads || !l.parts) return;
        const live = shares.filter(link => link.live);
        const ended = shares.filter(link => !link.live);
        replaceContent(l.parts.body, ...(!shares.length ? [buildElement('p', { className: 'links-muted', text: NONE })]
            : [live.length ? linksTable(live, 'Live') : buildElement('p', { className: 'links-muted', text: 'No live link.' }),
                ended.length ? linksTable(ended, 'Ended') : null]));
    }).catch(err => {
        if (read !== l.reads || !l.parts) return;
        replaceContent(l.parts.body, buildElement('p', { className: 'links-problem', text: err.message || 'Could not read the links.' }));
    });
}

function showLinks(main) {
    const status = buildElement('p', { className: 'links-status', attrs: { role: 'status' } });
    const body = buildElement('div', {}, [buildElement('p', { text: 'Reading the links...' })]);
    Object.assign(state.links, { parts: { status, body }, busy: false });
    main.append(buildElement('div', { className: 'links-page' }, [buildElement('h2', { text: 'Public links' }), status, body]));
    readLinks();
}

function linksLeaving(go) {
    state.links.parts = null;
    go();
}

export const linksView = Object.freeze({ title: 'Public links', show: showLinks, leaving: linksLeaving });
