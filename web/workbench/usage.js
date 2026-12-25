/**
 * Usage, a view of the workbench page (/<library>/workbench/#usage; docs/plans/usage-statistics-and-edit-audit.md, cut
 * 2): what the family looked at away from this PC, the admin's, over /api/usage/* (tagpup/web/usage_routes.py).
 *
 * Three tabs. Popular: the counts, the photos ranked (Show more asks the next 50), areas of interest (each folder by its
 * own photos, opening it alone) and quiet areas (a branch, opening with its subfolders), for a period and a Rank by; a
 * photo or folder opens in Browse (a photo, its folder). People: each person's last day, days,
 * counts and edits; a row opens their folders and recently opened below, with a link to History filtered to them.
 * Recording: the switch, Clear recorded viewing for one person (any the usage file names, in any library) or everyone
 * (asked first), and who can see it.
 *
 * Every read is numbered: a reply to a tab or period asked before the last is dropped, so rapid clicks draw the last
 * ask's reply only. A read that fails says the server's sentence, with Try again. One write at a time.
 */
import { api, libraryIn } from './common/api.js';
import { askYes } from './common/dialog.js';
import { buildElement, replaceContent } from './common/dom.js';
import { photoFileUrl } from './common/file-addresses.js';
import { adminAddress } from './common/rail.js';
import { state } from './state.js';

const TABS = [['popular', 'Popular'], ['people', 'People'], ['recording', 'Recording']];
const PERIODS = [['7', 'Last 7 days'], ['30', 'Last 30 days'], ['365', 'Last year'], ['all', 'Everything kept']];
const RANKS = [['opened', 'Opened'], ['seen', 'Seen'], ['ms', 'Time open']];
const NOTHING = 'Nothing has been recorded yet. What people look at is counted when someone signed in away from this PC opens this library.';
const COUNTED = 'Counted by each person\'s browser: a photo half on screen for a second is seen, one shown large is opened. This PC is never counted.';
const WHO_SEES = 'Only the admin sees what is recorded, here. Viewers and contributors see no one\'s viewing, their own included. '
    + 'Each day\'s detail is kept 90 days, then kept as monthly totals. This PC\'s own browsing is never counted.';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const u = () => state.usage;

/** "Since Mar 2025 ...": a period reaching past the days kept starts at a month counted whole (`months_from`), or nothing. */
function since(monthsFrom) {
    if (!monthsFrom) return [];
    const [year, month] = monthsFrom.split('-');
    return [buildElement('p', { className: 'usage-muted usage-since',
        text: `Since ${MONTHS[Number(month) - 1]} ${year}: before the days kept, a month is counted whole.` })];
}

function ask(path, body) {
    const options = body === undefined ? undefined
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return api.fetch(path, options).then(res => api.answered(res, 'The server did not answer.'));
}

function button(text, onClick, kind = 'btn-secondary') {
    const made = buildElement('button', { className: `btn ${kind}`, text, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

function select(choices, chosen, onChange, label) {
    const made = buildElement('select', { className: 'usage-select', attrs: { 'aria-label': label } },
        choices.map(([value, words]) => buildElement('option', { text: words, attrs: { value, selected: value === chosen } })));
    made.addEventListener('change', () => onChange(made.value));
    return made;
}

function say(text) {
    if (u().parts) u().parts.status.textContent = text || '';
}

/** A duration as a person reads it: 45 s, 3 min, 2 h 5 min. */
export function lasted(ms) {
    const seconds = Math.round((ms || 0) / 1000);
    if (seconds < 60) return `${seconds} s`;
    const minutes = Math.round(seconds / 60);
    return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** Browse at a folder (with its subfolders, or alone). */
function browseAt(folder, recursive) {
    const query = `view=folder&value=${encodeURIComponent(folder)}&recursive=${recursive ? 1 : 0}`;
    return `/${libraryIn(window.location.pathname)}/?${query}`;
}

function folderLink(folder, recursive) {
    return buildElement('a', { className: 'usage-folder', text: folder.name, title: folder.path,
        attrs: { href: browseAt(folder.path, recursive) } });
}

/** Read the shown tab: `work()` gives a promise of what to draw; a reply to a read asked before the last is dropped. */
function read(work) {
    const read = ++u().reads;
    replaceContent(u().parts.body, buildElement('p', { className: 'usage-muted', text: 'Reading...' }));
    return work().then(draw => {
        if (read !== u().reads || !u().parts) return;
        replaceContent(u().parts.body, ...draw());
    }).catch(err => {
        if (read !== u().reads || !u().parts) return;
        replaceContent(u().parts.body, buildElement('p', { className: 'usage-problem', text: err.message || 'Could not read.' }),
            button('Try again', () => showTab()));
    });
}

function photoCard(photo) {
    const card = buildElement('a', { className: 'usage-photo', title: `${photo.name} in ${photo.folder}`,
        attrs: { href: browseAt(photo.folder, false) } }, [
        buildElement('img', { attrs: { src: photoFileUrl(photo, 240), alt: '', loading: 'lazy' } }),
        buildElement('span', { className: 'usage-photo-name', text: photo.name }),
        buildElement('span', { className: 'usage-muted',
            text: `${photo.opened} opened, ${photo.seen} seen, ${lasted(photo.ms)}; ${photo.people} ${photo.people === 1 ? 'person' : 'people'}` })]);
    return card;
}

/** A list of folders, each a link to Browse (`recursive`: with its subfolders) and what was counted in it. */
function folderRows(folders, counted, recursive = false) {
    return buildElement('ul', { className: 'usage-folders' }, folders.map(folder => buildElement('li', {}, [
        folderLink(folder, recursive), buildElement('span', { className: 'usage-muted', text: counted(folder) })])));
}

function popularTab() {
    const { period, rank } = u();
    const query = `period=${period}&rank=${rank}`;
    return ask(`/api/usage/summary?${query}`)   // its first photos too: one read of the period
        .then(summary => () => {
            if (!summary.recorded) return [buildElement('p', { className: 'usage-empty', text: NOTHING })];
            const t = summary.totals;
            const popular = summary.popular;
            const grid = buildElement('div', { className: 'usage-photos' }, popular.photos.map(photoCard));
            let offset = popular.next_offset;   // the server's: past a photo it dropped too
            const more = button('Show more', () => {
                more.disabled = true;
                const asked = u().reads;
                ask(`/api/usage/popular?${query}&offset=${offset}`).then(next => {
                    if (asked !== u().reads) return;
                    grid.append(...next.photos.map(photoCard));
                    offset = next.next_offset;
                    more.disabled = false;
                    more.hidden = !next.more;
                }, err => {
                    if (asked !== u().reads) return;
                    say(err.message);
                    more.disabled = false;   // asked again by a second press
                });
            });
            more.hidden = !popular.more;
            return [
                ...since(summary.months_from),
                buildElement('p', { className: 'usage-totals',
                    text: `${t.seen} photos seen, ${t.opened} opened, in ${t.folders} folders, by ${t.people} ${t.people === 1 ? 'person' : 'people'}.` }),
                buildElement('p', { className: 'usage-muted', text: COUNTED }),
                buildElement('h3', { text: 'Popular photos' }),
                popular.photos.length ? grid : buildElement('p', { className: 'usage-muted', text: 'Nothing opened in this period.' }),
                more,
                buildElement('h3', { text: 'Areas of interest' }),
                summary.areas.length ? folderRows(summary.areas, f => `${f.opened} opened, ${f.seen} seen, ${lasted(f.ms)}`)
                    : buildElement('p', { className: 'usage-muted', text: 'Nothing ranked in this period.' }),
                buildElement('h3', { text: 'Quiet areas' }),
                summary.quiet.length ? folderRows(summary.quiet, f => `${f.photos} photos, none opened`, true)
                    : buildElement('p', { className: 'usage-muted', text: 'Every folder had a photo opened.' })];
        });
}

function marked(person) {
    const name = person.name ? `${person.name} (${person.login})` : person.login;
    if (person.status === 'gone') return `${name}, no longer in the accounts`;
    return person.status === 'disabled' ? `${name}, disabled` : name;
}

function bars(person, days) {
    const most = Math.max(1, ...person.bars.map(([seen, opened]) => seen + opened));
    return buildElement('span', { className: 'usage-bars', attrs: { 'aria-hidden': 'true' } }, person.bars.map(([seen, opened], i) =>
        buildElement('span', { className: 'usage-bar', title: `${days[i]}: ${seen} seen, ${opened} opened`,
            attrs: { style: `height: ${Math.round(((seen + opened) / most) * 100)}%` } })));
}

function personDetail(person) {
    const box = u().parts.detail;
    const asked = ++u().reads;
    u().person = person.login;
    replaceContent(box, buildElement('p', { className: 'usage-muted', text: `Reading ${marked(person)}...` }));
    ask(`/api/usage/person?period=${u().period}&login=${encodeURIComponent(person.login)}`).then(found => {
        if (asked !== u().reads || !u().parts) return;
        replaceContent(box, buildElement('h3', { text: marked(person) }),
            buildElement('a', { className: 'usage-history', text: 'Their changes in History',
                attrs: { href: adminAddress('activity', 'changes', `by=${encodeURIComponent(person.login)}`) } }),
            buildElement('h4', { text: 'Folders, by time' }),
            found.folders.length ? folderRows(found.folders, f => `${lasted(f.ms)}, ${f.opened} opened, ${f.seen} seen`)
                : buildElement('p', { className: 'usage-muted', text: 'Nothing in this period.' }),
            buildElement('h4', { text: 'Recently opened' }),
            found.opened.length ? buildElement('ul', { className: 'usage-folders' }, found.opened.map(line => buildElement('li', {}, [
                buildElement('span', { className: 'usage-day', text: line.day }), folderLink(line, false),
                buildElement('span', { className: 'usage-muted', text: `${line.opened} opened, ${lasted(line.ms)}` })])))
                : buildElement('p', { className: 'usage-muted', text: 'Nothing opened in the days kept.' }));
    }, err => {
        if (asked !== u().reads || !u().parts) return;
        replaceContent(box, buildElement('p', { className: 'usage-problem', text: err.message }), button('Try again', () => personDetail(person)));
    });
}

function peopleTab() {
    return ask(`/api/usage/people?period=${u().period}`).then(found => () => {
        const rows = found.people.map(person => {
            const row = buildElement('tr', { className: 'usage-person', attrs: { 'data-login': person.login, tabindex: '0' } }, [
                buildElement('td', { text: marked(person) }),
                buildElement('td', { text: person.last_seen || 'Never' }),
                buildElement('td', { text: String(person.active_days) }),
                buildElement('td', {}, [bars(person, found.days)]),
                buildElement('td', { text: String(person.seen) }),
                buildElement('td', { text: String(person.opened) }),
                buildElement('td', { text: String(person.edits) }),
                buildElement('td', {}, [person.top_folder ? folderLink(person.top_folder, false) : '']),
            ]);
            row.addEventListener('click', event => {
                if (!event.target.closest('a')) personDetail(person);
            });
            return row;
        });
        return [
            ...since(found.months_from),
            buildElement('table', { className: 'usage-table' }, [
                buildElement('thead', {}, [buildElement('tr', {}, ['Person', 'Last seen', 'Days', 'Last 30 days', 'Seen', 'Opened',
                    'Edits', 'Looks at most'].map(text => buildElement('th', { text })))]),
                buildElement('tbody', {}, rows)]),
            buildElement('p', { className: 'usage-muted', text: COUNTED }), u().parts.detail];
    });
}

function oneWrite(work) {
    if (u().busy) {
        say('Wait for the last change to be answered.');
        return Promise.resolve(null);
    }
    u().busy = true;
    return work().catch(err => say(err.message || 'The server did not answer.')).finally(() => {
        u().busy = false;
        showTab();
    });
}

function recordingTab() {
    return ask('/api/usage/recording').then(found => () => {
        const on = buildElement('input', { attrs: { type: 'checkbox', checked: found.recording } });
        on.addEventListener('change', () => oneWrite(() => ask('/api/usage/recording', { on: on.checked })
            .then(reply => say(reply.recording ? 'Recording is on.' : 'Recording is off: nothing new is recorded.'))));
        const who = select([['', 'Everyone'], ...found.people.map(p => [p.login, marked(p)])], '', () => {}, 'Whose viewing');
        const clear = button('Clear recorded viewing', () => {
            const login = who.value;
            const whom = login ? login : 'everyone';
            askYes(`Clear what was recorded of ${whom}, in every library? This cannot be undone.`, { yes: 'Clear' }).then(yes => {
                if (!yes) return null;
                return oneWrite(() => ask('/api/usage/clear', login ? { who: login } : { everyone: true })
                    .then(reply => say(`${reply.cleared} recorded row(s) of ${whom} cleared.`)));
            });
        });
        return [
            buildElement('label', { className: 'usage-switch' }, [on, ' Record what people look at']),
            buildElement('p', { className: 'usage-muted', text: `Detail is kept ${found.detail_days} days, then monthly totals.` }),
            buildElement('h3', { text: 'Clear recorded viewing' }),
            buildElement('div', { className: 'usage-clear' }, [who, clear]),
            buildElement('h3', { text: 'Who can see it' }),
            buildElement('p', { text: WHO_SEES })];
    });
}

/** Draw the tab chosen, with the period (and Popular's Rank by) above it. */
function showTab() {
    const parts = u().parts;
    if (!parts) return Promise.resolve();
    for (const tab of parts.tabs.children) tab.setAttribute('aria-selected', String(tab.dataset.tab === u().tab));
    const controls = [];
    if (u().tab !== 'recording') {
        controls.push(select(PERIODS, u().period, value => { u().period = value; showTab(); }, 'Period'));
    }
    if (u().tab === 'popular') {
        controls.push(buildElement('label', { className: 'usage-rank' }, ['Rank by ',
            select(RANKS, u().rank, value => { u().rank = value; showTab(); }, 'Rank by')]));
    }
    replaceContent(parts.controls, ...controls);
    replaceContent(parts.detail);
    return read({ popular: popularTab, people: peopleTab, recording: recordingTab }[u().tab]);
}

function showUsage(main) {
    const tabs = buildElement('div', { className: 'usage-tabs', attrs: { role: 'tablist' } }, TABS.map(([name, words]) => {
        const tab = buildElement('button', { className: 'usage-tab', text: words, attrs: { type: 'button', role: 'tab', 'data-tab': name } });
        tab.addEventListener('click', () => {
            u().tab = name;
            showTab();
        });
        return tab;
    }));
    const parts = { tabs, controls: buildElement('div', { className: 'usage-controls' }),
        status: buildElement('p', { className: 'usage-status', attrs: { role: 'status' } }),
        body: buildElement('div', { className: 'usage-body' }), detail: buildElement('section', { className: 'usage-detail' }) };
    Object.assign(state.usage, { parts, busy: false });
    main.append(buildElement('div', { className: 'usage-page' }, [buildElement('h2', { text: 'Usage' }), tabs, parts.controls,
        parts.status, parts.body]));
    showTab();
}

function usageLeaving(go) {
    state.usage.parts = null;
    go();
}

export const usageView = Object.freeze({ title: 'Usage', show: showUsage, leaving: usageLeaving });
