/**
 * What people looked at away from this PC: Admin's Looked at (`#admin/activity/looked`; docs/plans/admin-redesign.md,
 * AR11), the admin's.
 *
 * Over every library (/api/activity/looked): what the server sent, today and its last `days` days (`sent`: photos sent
 * whole, smaller views, bytes; the home's, whoever asked, kept while recording is off; docs/plans/door-hardening.md,
 * DV8), the folders looked at on most days, each with its library and opening in it, and who looked, on how many days
 * and when last; by Who and When, a library not read named above.
 *
 * One library chosen (the Library filter) is read whole, by that library's own /api/usage/*
 * (docs/plans/usage-statistics-and-edit-audit.md, cut 2). Popular: the counts, the photos ranked (Show more asks the next
 * 50), areas of interest (each folder by its own photos, opening it alone) and quiet areas (a branch, opening with its
 * subfolders), for a period and a Rank by. People: each person's last day, days, counts and edits; one chosen (`who`)
 * has their folders and recently opened below, with a link to their changes in that library.
 *
 * The filters live in the address (activity-parts.js): library, who, days, show ('people'), rank. `show=recording` was
 * the switch and Clear, now in Settings, Everyone (recording.js): that address goes there. Every read is numbered: a
 * reply to one asked before the last is dropped, so rapid clicks draw the last ask's reply only. A read that fails says
 * the server's sentence, with Try again.
 */
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { photoFileUrl } from './common/file-addresses.js';
import { viewAddress } from './common/library.js';
import { adminAddress, showHash } from './common/rail.js';
import { addressWith, filterSelect, filtersOf, librarySelect, personWords, readLibraries, showWith, unreadLines } from './activity-parts.js';
import { state } from './state.js';

const FILTERS = ['library', 'who', 'days', 'show', 'rank'];
const TABS = [['popular', 'Popular'], ['people', 'People']];
/** The days a list over every library is counted for, those kept a day at a time; and one library's periods. */
const DAYS = [['7', 'Last 7 days'], ['', 'Last 30 days'], ['90', 'Last 90 days']];
const PERIODS = [['7', 'Last 7 days'], ['', 'Last 30 days'], ['365', 'Last year'], ['all', 'Everything kept']];
const RANKS = [['', 'Opened'], ['seen', 'Seen'], ['ms', 'Time open']];
const NOTHING = 'Nothing has been recorded yet. What people look at is counted when someone signed in away from this PC opens a library.';
const COUNTED = 'Counted by each person\'s browser: a photo half on screen for a second is seen, one shown large is opened. This PC is never counted.';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const SENT = 'People and links together, in every library; you and this PC are never counted. A day runs midnight to midnight UTC. Kept while recording is off, up to a minute behind.';

const u = () => state.looked;

/** Look again with `changed` among the filters. */
function filterBy(changed) {
    showWith({ ...u().filters, ...changed });
}

/** "Since Mar 2025 ...": a period reaching past the days kept starts at a month counted whole (`months_from`), or nothing. */
function since(monthsFrom) {
    if (!monthsFrom) return [];
    const [year, month] = monthsFrom.split('-');
    return [buildElement('p', { className: 'usage-muted usage-since',
        text: `Since ${MONTHS[Number(month) - 1]} ${year}: before the days kept, a month is counted whole.` })];
}

/** A read of the library chosen, or of every one. */
function ask(path) {
    const { library } = u().filters;
    return (library ? api.fetch(api.inLibrary(library).url(path)) : api.site.fetch(path)).then(res => api.answered(res, 'The server did not answer.'));
}

function button(text, onClick, kind = 'btn-secondary') {
    const made = buildElement('button', { className: `btn ${kind}`, text, attrs: { type: 'button' } });
    made.addEventListener('click', onClick);
    return made;
}

function say(text) {
    if (u().parts) u().parts.status.textContent = text || '';
}

/** A duration as a person reads it: 45 s, 3 min, 2 h 5 min. */
function lasted(ms) {
    const seconds = Math.round((ms || 0) / 1000);
    if (seconds < 60) return `${seconds} s`;
    const minutes = Math.round(seconds / 60);
    return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** A number of bytes as a person reads it: 950 bytes, 4.2 MB, 31 GB. */
function bytesSaid(count) {
    let value = Number(count) || 0;
    const units = ['bytes', 'KB', 'MB', 'GB', 'TB'];
    let unit = 0;
    while (value >= 1000 && unit < units.length - 1) {
        value /= 1000;
        unit += 1;
    }
    return unit ? `${value.toFixed(value < 10 ? 1 : 0)} ${units[unit]}` : `${value} bytes`;
}

/** A folder's name, opening it in Browse in its own library (`recursive`: with its subfolders). */
function folderLink(folder, recursive, library = u().filters.library) {
    return buildElement('a', { className: 'usage-folder', text: folder.name, title: folder.path,
        attrs: { href: browseAt(library, folder.path, recursive) } });
}

function browseAt(library, folder, recursive) {
    return `/${library}/${viewAddress('folder', folder, [['recursive', recursive ? '1' : '0']])}`;
}

/** Read what is shown: `work()` gives a promise of what to draw; a reply to a read asked before the last is dropped. */
function read(work) {
    const asked = ++u().reads;
    replaceContent(u().parts.body, buildElement('p', { className: 'usage-muted', text: 'Reading...' }));
    return work().then(draw => {
        if (asked !== u().reads || !u().parts) return;
        replaceContent(u().parts.body, ...draw());
    }).catch(err => {
        if (asked !== u().reads || !u().parts) return;
        replaceContent(u().parts.body, buildElement('p', { className: 'usage-problem', text: err.message || 'Could not read.' }),
            button('Try again', () => read(work)));
    });
}

function photoCard(photo) {
    const { library } = u().filters;
    const card = buildElement('a', { className: 'usage-photo', title: `${photo.name} in ${photo.folder}`,
        attrs: { href: browseAt(library, photo.folder, false) } }, [
        buildElement('img', { attrs: { src: photoFileUrl(photo, 240, { library }), alt: '', loading: 'lazy' } }),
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
    const { days, rank } = u().filters;
    const query = `period=${days || '30'}&rank=${rank || 'opened'}`;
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

function bars(person, days) {
    const most = Math.max(1, ...person.bars.map(([seen, opened]) => seen + opened));
    return buildElement('span', { className: 'usage-bars', attrs: { 'aria-hidden': 'true' } }, person.bars.map(([seen, opened], i) =>
        buildElement('span', { className: 'usage-bar', title: `${days[i]}: ${seen} seen, ${opened} opened`,
            attrs: { style: `height: ${Math.round(((seen + opened) / most) * 100)}%` } })));
}

function personDetail(person) {
    const box = u().parts.detail;
    const asked = ++u().reads;
    replaceContent(box, buildElement('p', { className: 'usage-muted', text: `Reading ${personWords(person)}...` }));
    ask(`/api/usage/person?period=${u().filters.days || '30'}&login=${encodeURIComponent(person.login)}`).then(found => {
        if (asked !== u().reads || !u().parts) return;
        replaceContent(box, buildElement('h3', { text: personWords(person) }),
            buildElement('a', { className: 'usage-history', text: 'Their changes in History',
                attrs: { href: adminAddress('activity', 'changes', new URLSearchParams({ library: u().filters.library, by: person.login })) } }),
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

/** A person's words, choosing them: their detail in one library, their folders alone over every one. */
function personLink(person) {
    return buildElement('a', { text: personWords(person), attrs: { href: addressWith({ ...u().filters, who: person.login }),
        'aria-current': person.login === u().filters.who && 'true' } });
}

function peopleTab() {
    return ask(`/api/usage/people?period=${u().filters.days || '30'}`).then(found => () => {
        const rows = found.people.map(person => {
            const row = buildElement('tr', { className: 'usage-person', data: { login: person.login } }, [
                buildElement('td', {}, [personLink(person)]),
                buildElement('td', { text: person.last_seen || 'Never' }),
                buildElement('td', { text: String(person.active_days) }),
                buildElement('td', {}, [bars(person, found.days)]),
                buildElement('td', { text: String(person.seen) }),
                buildElement('td', { text: String(person.opened) }),
                buildElement('td', { text: String(person.edits) }),
                buildElement('td', {}, [person.top_folder ? folderLink(person.top_folder, false) : '']),
            ]);
            row.addEventListener('click', event => {
                if (!event.target.closest('a')) filterBy({ who: person.login });
            });
            return row;
        });
        const chosen = found.people.find(person => person.login === u().filters.who);
        if (chosen) personDetail(chosen);
        else if (u().filters.who) {
            replaceContent(u().parts.detail, buildElement('p', { className: 'usage-muted', text: `Nothing of ${u().filters.who} was recorded in this library.` }));
        }
        return [
            ...since(found.months_from),
            buildElement('div', { className: 'usage-scroll' }, [buildElement('table', { className: 'usage-table' }, [
                buildElement('thead', {}, [buildElement('tr', {}, ['Person', 'Last seen', 'Days', 'Last 30 days', 'Seen', 'Opened',
                    'Edits', 'Looks at most'].map(text => buildElement('th', { text })))]),
                buildElement('tbody', {}, rows)])]),
            buildElement('p', { className: 'usage-muted', text: COUNTED }), u().parts.detail];
    });
}

/** A table of the two over every library: its heading, its columns, its rows' cells ([[...]]), or why there are none. */
function listOf(title, columns, rows, none) {
    return buildElement('section', {}, [buildElement('h3', { text: title }), rows.length
        ? buildElement('table', { className: 'usage-table' }, [
            buildElement('thead', {}, [buildElement('tr', {}, columns.map(text => buildElement('th', { text })))]),
            buildElement('tbody', {}, rows.map(cells => buildElement('tr', {}, cells.map(cell => buildElement('td', {}, [cell])))))])
        : buildElement('p', { className: 'usage-muted', text: none })]);
}

/** What the server sent: today and the last `days` days, UTC days as the usage file keys them (said: the admin
 * west of UTC reads Today after midnight UTC), each its photos sent whole, views and bytes. */
function sentTable({ today, days, last_days: lastDays }) {
    const cells = (when, counts) => [when, String(counts.full), String(counts.views), bytesSaid(counts.bytes)];
    return buildElement('div', { className: 'usage-sent' }, [
        listOf('What was sent', ['', 'Photos sent whole', 'Smaller views', 'Data'],
            [cells('Today (UTC)', today), cells(`Last ${days} days`, lastDays)], ''),
        buildElement('p', { className: 'usage-muted', text: SENT })]);
}

function everyLibrary() {
    const { who, days } = u().filters;
    const words = new URLSearchParams({ days: days || '30' });
    if (who) words.set('who', who);
    return ask(`/api/activity/looked?${words}`).then(found => () => {
        u().people = found.people;
        drawFilters();
        return [
            ...unreadLines(found.unread),
            sentTable(found.sent),
            found.recording ? null : buildElement('p', { className: 'usage-problem', text: 'Recording is off: nothing new is recorded.' }),
            buildElement('div', { className: 'usage-lists' }, [
                listOf('Popular folders', ['Folder', 'Library', 'Days looked at'],
                    found.folders.map(folder => [folderLink(folder, false, folder.library), folder.library, String(folder.days)]),
                    'No folder was looked at in these days.'),
                listOf('Who looked', ['Person', 'Days', 'Last'],
                    found.people.map(person => [personLink(person), String(person.days), person.last || 'Never']), NOTHING)]),
            buildElement('p', { className: 'activity-foot',
                text: `Each day is kept ${found.detail_days} days; a library chosen has the months before them too.` }),
        ].filter(Boolean);
    });
}

/** The filters, from what they are and the people last read. */
function drawFilters() {
    const { filters: f, parts, people } = u();
    if (!parts) return;
    const choose = library => filterBy({ library, show: '', rank: '' });
    replaceContent(parts.filters,
        librarySelect(f.library, choose),
        f.library ? null : filterSelect('who', 'Who', f.who, [['', 'Everyone'], ...people.map(each => [each.login, personWords(each)])],
            who => filterBy({ who })),
        filterSelect('days', 'When', f.days, f.library ? PERIODS : DAYS, days => filterBy({ days })),
        f.library && f.show !== 'people' ? buildElement('label', { className: 'usage-rank' }, ['Rank by ',
            filterSelect('rank', 'Rank by', f.rank, RANKS, rank => filterBy({ rank }))]) : null);
}

/** The filters of the address, a period the list has not (chosen in the other) its 30 days; a person named in one library
 * is looked for in its People. */
function filtersNow() {
    const f = filtersOf(FILTERS);
    if (!(f.library ? PERIODS : DAYS).some(([days]) => days === f.days)) f.days = '';
    if (f.library && f.who && !f.show) f.show = 'people';
    return f;
}

/** One library's two lists, each its button. */
function libraryTabs({ show }) {
    return buildElement('div', { className: 'usage-tabs', attrs: { role: 'group', 'aria-label': 'What of this library' } }, TABS.map(([name, words]) => {
        const tab = buildElement('button', { className: 'usage-tab', text: words,
            attrs: { type: 'button', 'aria-pressed': String(name === (show || 'popular')) }, data: { tab: name } });
        tab.addEventListener('click', () => filterBy({ show: name === 'popular' ? '' : name, who: '' }));
        return tab;
    }));
}

function showLooked(main) {
    const filters = filtersNow();
    if (filters.show === 'recording') {
        showHash(adminAddress('settings', 'home'));   // whose hashchange shows it
        return;
    }
    const parts = { filters: buildElement('div', { className: 'activity-filters', attrs: { role: 'group', 'aria-label': 'Filters' } }),
        status: buildElement('p', { className: 'usage-status', attrs: { role: 'status' } }),
        body: buildElement('div', { className: 'usage-body' }), detail: buildElement('section', { className: 'usage-detail' }) };
    Object.assign(state.looked, { parts, filters });
    main.append(buildElement('div', { className: 'usage-page' }, [buildElement('h2', { text: 'Looked at' }), parts.filters,
        filters.library ? libraryTabs(filters) : null, parts.status, parts.body,
        buildElement('p', { className: 'activity-foot' }, ['Whether it is recorded, and clearing it: ',
            buildElement('a', { className: 'usage-recording', text: 'Settings, Everyone', attrs: { href: adminAddress('settings', 'home') } }), '.'])]));
    drawFilters();
    readLibraries(drawFilters);
    if (!filters.library) read(everyLibrary);
    else read(filters.show === 'people' ? peopleTab : popularTab);
}

function lookedLeaving(go) {
    state.looked.parts = null;
    go();
}

export const lookedView = Object.freeze({ show: showLooked, leaving: lookedLeaving });
