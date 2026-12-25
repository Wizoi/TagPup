/**
 * Sharing, a tab of Admin's People & access (`#admin/people/sharing`; admin-people.js; docs/plans/admin-redesign.md, AR9):
 * everything someone other than its maker can open, any library's, a row each: the public links (GET /api/shares), the
 * guests' drop links (GET /api/drop), and the collections shared with someone and the albums published (GET
 * /api/collections/shared, names and counts alone). A private collection is not told of, and not listed.
 *
 * A row says what it is, its library and how many photos, who made it, who sees it and when it ends. An album's link never
 * expires: its age is said, and its photos are those it shows now, not a count frozen when it was made. A public link
 * live, or paused while its maker may not share, has Revoke; a drop link open has Close; each asked first. What a link
 * was made of stays as it is. The ended ones are counted at the foot and shown on asking. A link's address is not here:
 * it was shown once, when it was made. Views are not counted by the server, so not shown.
 *
 * Each source is read on its own: one that fails is named, with Try again, and the rows of its last read stay. A write
 * holds its own button; whatever it answered, the lists are read again, so one ended meanwhile (by its maker, in another
 * tab) is said so and drawn so. A reply to a read asked before the last is dropped.
 */
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { baseName } from './common/paths.js';
import { filterSelect } from './activity-parts.js';
import { state } from './state.js';
import { ask, button, oldNotice, redrawn, sendFor, table } from './users.js';

/** Each source: what it is called where it could not be read, its route, and its rows. */
const SOURCES = {
    links: { what: 'The public links', route: '/api/shares', rows: said => said.shares.map(linkRow) },
    drops: { what: 'The drop links', route: '/api/drop', rows: said => said.links.map(dropRow) },
    shared: { what: 'The shared collections and albums', route: '/api/collections/shared',
              rows: said => [...said.collections.map(collectionRow), ...said.albums.map(albumRow)] },
};
const KINDS = ['Public link', 'Shared collection', 'Album', 'Guest drop link'];
const ALBUM_SEEN_BY = { family: 'Everyone who has the library', unlisted: 'Anyone with its link', passcode: 'Anyone with its link and passcode' };

const muted = text => buildElement('p', { className: 'users-muted', text });
const day = instant => instant.slice(0, 10);
const counted = (n, one) => `${n.toLocaleString()} ${one}${n === 1 ? '' : 's'}`;
const photos = n => (n === null ? 'photos not counted: its library could not be read' : counted(n, 'photo'));
const libraryName = file => (file ? `in ${file.replace(/\.db$/i, '')}` : '');
const linkSeenBy = link => `Anyone with the link${link.passcode ? ' and passcode' : ''}`;

/** How long ago a link was made: "made today", "made 3 days ago", "made 3 weeks ago", "made 2 months ago". */
function madeAgo(instant) {
    const days = Math.max(0, Math.floor((Date.now() - Date.parse(instant)) / 86400000));
    const said = (n, unit) => `made ${counted(n, unit)} ago`;
    if (days < 2) return days ? 'made yesterday' : 'made today';
    if (days < 14) return said(days, 'day');
    if (days < 61) return said(Math.floor(days / 7), 'week');
    return days < 730 ? said(Math.floor(days / 30), 'month') : said(Math.floor(days / 365), 'year');
}

// --- A row of each source: { key, kind, what, about, by, seenBy, ends, dated, ended, act } ---

function linkRow(link) {
    const what = link.collection || 'A deleted collection';
    const ended = !link.live && !link.paused;
    return { key: `link|${link.id}`, kind: 'Public link', what, by: link.made_by, seenBy: linkSeenBy(link), ended,
        about: [link.album && 'Album', link.title && `"${link.title}"`, libraryName(link.library), photos(link.count),
            link.album && link.live ? madeAgo(link.made_at) : `made ${day(link.made_at)}`],
        ends: ended ? (link.revoked_at ? `Revoked ${day(link.revoked_at)}` : 'Ended')
            : link.paused ? 'Paused: its maker may not share now' : link.expires_at ? day(link.expires_at) : 'Never',
        dated: Boolean(link.expires_at),
        act: { text: 'Revoke', title: 'End this link for everyone who holds it', route: '/api/shares/revoke', body: { id: link.id },
            question: `Revoke the public link to ${what}? Anyone holding it sees "This link has ended" from now on. The collection stays as it is.`,
            done: `The link to ${what} is revoked.`, already: `The link to ${what} had ended already.` } };
}

function dropRow(link) {
    const what = baseName(link.folder);
    return { key: `drop|${link.gathering}`, kind: 'Guest drop link', what, by: link.made_by, ended: !link.live,
        seenBy: `${linkSeenBy(link)}, to add photos`,
        about: ['A gathering', libraryName(link.library), counted(link.guests, 'guest'), counted(link.files, 'file')],
        ends: link.live ? `${day(link.closes_at)}${link.late ? ', past: still open' : ''}` : `Closed ${day(link.closed_at)}`, dated: true,
        act: { text: 'Close', title: 'Take no more files by this link', route: '/api/drop/close', body: { gathering: link.gathering },
            question: `Close the drop link of ${what}? Guests can add nothing more. What they sent stays.`,
            done: `The drop link of ${what} is closed.`, already: `The drop link of ${what} was closed already.` } };
}

function collectionRow({ id, name, library, made_by: by, members, count }) {
    return { key: `collection|${id}`, kind: 'Shared collection', what: name, by, about: [libraryName(library), photos(count)], ends: '',
        seenBy: members.map(member => `${member.name}${member.role === 'add' ? ' (may add)' : ''}`).join(', ') };
}

function albumRow({ id, title, library, made_by: by, visibility, count }) {
    return { key: `album|${id}`, kind: 'Album', what: title, by, about: [libraryName(library), photos(count)], ends: '',
        seenBy: ALBUM_SEEN_BY[visibility] };
}

// --- The list ---

const shown = () => state.adminPeople.sharing.parts;

/** Who made a row, `by` a login or an account's id, as the accounts name them (never a login); 0 is this PC, before anyone had one. */
function makerOf({ by }) {
    const { shared } = state.adminPeople.sharing.said;
    const person = shared && shared.people.find(each => each.login === by || each.id === by);
    return person && person.name ? person.name : by ? 'A former member' : 'This PC';
}

function filterRow(rows) {
    const { filters } = state.adminPeople.sharing;
    const select = (name, label, options) => filterSelect(name, label, filters[name], options, value => {
        filters[name] = value;
        draw();
    });
    const makers = [...new Set(rows.map(makerOf))].sort((a, b) => a.localeCompare(b));
    return buildElement('div', { className: 'people-filters' }, [
        select('kind', 'Kind', [['', 'Any kind'], ...KINDS.map(kind => [kind, kind])]),
        select('by', 'Made by', [['', 'Made by anyone'], ...makers.map(name => [name, name])]),
        select('ends', 'Ends', [['', 'Ends any time'], ['dated', 'Ends on a day'], ['never', 'Has no end']])]);
}

/** Its write, asked first: what it answered is said, and the lists read again whatever it answered. */
function stop({ key, act }) {
    return askYes(act.question, { yes: act.text }).then(yes => {
        const sent = yes && shown() && sendFor(key, () => ask(act.route, act.body));
        if (!sent) return null;
        const say = text => { if (shown()) shown().status.textContent = text; };
        return sent.then(({ changed }) => say(changed ? act.done : act.already), err => say(err.message))
            .then(() => Object.keys(SOURCES).forEach(name => read(name, key)));
    });
}

function tableRow(row) {
    return [[buildElement('span', {}, [buildElement('strong', { text: row.what }), buildElement('br'),
        buildElement('span', { className: 'users-muted', text: row.about.filter(Boolean).join(', ') })]),
    row.kind, makerOf(row), row.seenBy, row.ends,
    row.act && !row.ended ? button(row.act.text, row.act.title, () => stop(row), 'btn-secondary', row.key) : ''],
    { share: row.key, ...(row.ended ? { ended: 'yes' } : {}) }];
}

/** The rows of what was read, narrowed; the keyboard stays where it was, on `pressed` once its write was answered. */
function draw(pressed = '') {
    const s = state.adminPeople.sharing;
    const read_ = Object.keys(SOURCES).filter(name => s.said[name]);
    const waiting = Object.keys(SOURCES).some(name => !s.said[name] && !s.failed[name]);
    // No row is drawn before `shared` has answered or failed: its people name every maker, and a Made by chosen on a login would match nothing.
    const rows = s.said.shared || s.failed.shared ? read_.flatMap(name => SOURCES[name].rows(s.said[name])) : [];
    const { kind, by, ends } = s.filters;
    const passed = rows.filter(row => (!kind || row.kind === kind) && (!by || makerOf(row) === by)
        && (!ends || (ends === 'dated') === Boolean(row.dated)));
    const ended = passed.filter(row => row.ended).length;
    const listed = passed.filter(row => s.ended || !row.ended);
    const none = waiting ? 'Reading what is shared...' : rows.length ? 'Nothing now matches these filters.'
        : 'Nothing is shared yet. A collection is shared from its card in Collections, with Share.';
    const { body, status } = shown();
    redrawn(body, () => replaceContent(body,
        ...Object.keys(s.failed).map(name => oldNotice(s.said[name] ? `What is shown was read before: ${SOURCES[name].what.toLowerCase()}`
            : SOURCES[name].what, s.failed[name], () => read(name))),
        filterRow(rows),
        listed.length ? table(['What', 'Kind', 'Made by', 'Who sees it', 'Ends', ''], listed.map(tableRow), 'sharing-list') : muted(none),
        ended ? buildElement('div', { className: 'users-actions sharing-ended' }, [
            muted(s.ended ? '' : `${counted(ended, 'ended link')} not shown.`),
            button(s.ended ? 'Hide the ended links' : 'Show ended links', '', () => {
                s.ended = !s.ended;
                draw();
                shown().body.querySelector('.sharing-ended button').focus();
            })]) : null), pressed, status);
}

/** One source read again; a reply to a read of it asked before its last, or once the tab was left, is dropped. */
function read(name, pressed = '') {
    const s = state.adminPeople.sharing;
    const { parts } = s;
    if (!parts) return null;
    const asking = s.reads[name] = (s.reads[name] || 0) + 1;
    const answered = (work) => {
        if (parts !== s.parts || asking !== s.reads[name]) return;
        work();
        draw(pressed);
    };
    return ask(SOURCES[name].route).then(said => answered(() => {
        s.said[name] = said;
        delete s.failed[name];
    }), err => answered(() => { s.failed[name] = err.message; }));
}

function showSharing(main) {
    const parts = { status: buildElement('p', { className: 'users-status', attrs: { role: 'status', tabindex: '-1' } }), body: buildElement('div') };
    Object.assign(state.adminPeople.sharing, { parts, said: {}, failed: {}, ended: false });
    main.append(buildElement('div', { className: 'users-page' }, [buildElement('h2', { text: 'Sharing' }),
        muted('Everything someone other than its maker can open. A collection kept private is not listed.'), parts.body, parts.status]));
    draw();
    Object.keys(SOURCES).forEach(name => read(name));
}

function sharingLeaving(go) {
    state.adminPeople.sharing.parts = null;
    go();
}

export const sharingView = Object.freeze({ title: 'Sharing', show: showSharing, leaving: sharingLeaving });
