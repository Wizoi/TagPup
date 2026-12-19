// The page's four jobs, as tabs in the header: Suggestions, Unknown faces, People, Folders; and what each mode's list is.
//
// Each tab is a link to its view over the modes the address reads (`?mode=`; Unknown faces is the Unknown Faces bucket of
// Name faces, `&person=`), so a saved link, the rail and a tab opened in a new window show what the tab does. Which tab
// is chosen follows the state -- the mode and the person chosen in it -- and is painted wherever the address is written
// (shared.js updateURLParams); a click asks sidebar.js, which owns the mode, to open the tab's view.
import { api } from './common/api.js';
import { isPlainClick } from './common/dom.js';
import { compareTagNames } from './common/vocabulary.js';
import { state } from './state.js';
import { BUCKET, isBucket } from './rules.js';

const tabList = document.getElementById('task-tabs');

/** The modes the address may name (`?mode=`); the first, Suggestions', is the page's when it names none (state.js). */
export const MODES = Object.freeze(['unmatched-faces', 'face-matching', 'folder-match']);

/**
 * The modes whose list is of people, each with its list's route, the order it starts on before one is chosen, and the
 * words of its count order ([the option, its title]). Suggestions starts by who needs attention: the most faces waiting
 * that may be them first (docs/plans/faces-four-tabs.md). People by name (#793): its list carries no count of the faces
 * that may not be them, the attention it would want, only the named faces, which is its other order.
 */
export const PEOPLE_LISTS = Object.freeze({
    'unmatched-faces': {
        route: '/api/unmatched-faces/people', firstOrder: 'count',
        countOrder: ['Needs attention first', 'The people with the most unnamed faces that may be them first'],
    },
    'face-matching': {
        route: '/api/people-with-counts', firstOrder: 'name',
        countOrder: ['Most faces first', 'The people with the most named faces first'],
    },
});

/** Whether the mode's list is of people (Name faces, Check people), not of photos (Folders). */
export const listsPeople = (mode = state.mode) => Object.hasOwn(PEOPLE_LISTS, mode);

/** Who needs attention first: the most faces waiting (a list row's count), the alphabet breaking a tie, so the order is not the server's. */
export const mostWaitingFirst = (a, b) => ((b.count || 0) - (a.count || 0)) || compareTagNames(a.name, b.name);

/** The tabs, in their order: each one's words, its mode, and the person it opens (Unknown faces' bucket), else null. */
export const TABS = Object.freeze([
    { key: 'suggestions', label: 'Suggestions', mode: 'unmatched-faces', person: null },
    { key: 'unknown', label: 'Unknown faces', mode: 'unmatched-faces', person: BUCKET.UNKNOWN },
    { key: 'people', label: 'People', mode: 'face-matching', person: null },
    { key: 'folders', label: 'Folders', mode: 'folder-match', person: null },
]);

/** The tab a mode, and the person chosen in it, are: Name faces' Unknown Faces bucket is Unknown faces, the rest of it Suggestions. */
export function tabOf(mode, person) {
    if (mode === 'unmatched-faces') return person === BUCKET.UNKNOWN ? 'unknown' : 'suggestions';
    return mode === 'face-matching' ? 'people' : 'folders';
}

/** The address of a tab's view, relative to the page, so the library in the path is kept. */
function hrefOf(tab) {
    const params = new URLSearchParams({ mode: tab.mode });
    if (tab.person) params.set('person', tab.person);
    return `?${params.toString()}`;
}

const tabEls = () => [...tabList.querySelectorAll('[role="tab"]')];

/** The chosen tab marked, and each tab's count as the list it opens last said; a list not read yet shows none. */
export function paintTabs() {
    const chosen = tabOf(state.mode, state.activePersonName);
    tabEls().forEach(el => {
        const on = el.dataset.tab === chosen;
        el.classList.toggle('active', on);
        el.setAttribute('aria-selected', String(on));
        // Roving: Tab reaches the chosen one, the arrows the others.
        el.tabIndex = on ? 0 : -1;
        const counted = state.tabCounts[el.dataset.tab];
        const count = el.querySelector('.task-count');
        count.textContent = counted ? counted.count.toLocaleString() : '';
        count.classList.toggle('hidden', !counted);
        el.title = counted ? counted.says : '';
    });
}

const plural = (n, one, many) => `${n.toLocaleString()} ${n === 1 ? one : many}`;

/** How many people a people list holds: its rows less the buckets. The list's heading and its tab's count both say it. */
export const peopleIn = rows => rows.filter(row => !isBucket(row.name)).length;

/** The counts in the Name faces list (/api/unmatched-faces/people): who has faces that may be them, and the Unknown Faces bucket. */
export function countQueue(rows) {
    const people = peopleIn(rows);
    state.tabCounts.suggestions = { count: people, says: `${plural(people, 'person', 'people')} with unnamed faces that may be them` };
    const unknown = rows.find(row => row.name === BUCKET.UNKNOWN);
    // The server sends the bucket only when it holds a face, and always with its photos (tagpup.services.identify.queue).
    state.tabCounts.unknown = unknown
        ? { count: unknown.count, says: `${plural(unknown.count, 'face', 'faces')} like nobody named, in ${plural(unknown.photos, 'photo', 'photos')}` }
        : { count: 0, says: '0 faces like nobody named' };
    paintTabs();
}

/** The count in the Check people list (/api/people-with-counts): the people with named faces. */
export function countPeople(rows) {
    const people = peopleIn(rows);
    state.tabCounts.people = { count: people, says: `${plural(people, 'person', 'people')} with named faces` };
    paintTabs();
}

/** The count in the Folders list (/api/photos): the photos with a face left to name (Show matched lists the rest too). */
export function countPhotos(photos) {
    const left = photos.filter(photo => photo.unmatched_count > 0).length;
    state.tabCounts.folders = { count: left, says: `${plural(left, 'photo', 'photos')} with a face left to name` };
    paintTabs();
}

const COUNT_OF = { 'unmatched-faces': countQueue, 'face-matching': countPeople };

/**
 * A mode's people list, as the server answers it: the read already on its way when there is one and `fresh` is not asked
 * (the Name faces queue is built for seconds on a large library, and a tab clicked while the counts read it must not
 * build it twice), else a new read. A list read again after a write asks `fresh`: a read started before the write is
 * not what it wrote. Rejects on a failed read.
 */
export function readPeopleList(mode, { fresh = false } = {}) {
    const reading = state.peopleListsReading;
    // A read started before a write since (wireTabs: every write spends the reads on their way) is not what it wrote.
    const writes = state.writesSeen;
    if (!fresh && reading[mode] && reading[mode].writes === writes) return reading[mode];
    const read = api.fetch(PEOPLE_LISTS[mode].route)
        .then(res => {
            if (!res.ok) throw new Error('Network response was not ok');
            return res.json();
        })
        .finally(() => {
            if (reading[mode] === read) delete reading[mode];
        });
    read.writes = writes;
    reading[mode] = read;
    // A spent read paints no count over the one read after the write.
    read.then(rows => { if (state.writesSeen === writes) COUNT_OF[mode](rows); }, () => {});
    return read;
}

/**
 * The counts of the people lists the open view does not read, once, after the open view's own list has answered (so the
 * queue's build does not hold up the first list asked for). Folders' list is every photo with a face to name, megabytes on
 * a large library: its count shows once it has been opened. A list that fails leaves its tab without a count. The counts
 * of other tabs are not read again after a write: the queue is built again after every naming (seconds on a large library)
 * and the photos are megabytes, so a tab's count is brought up to date when its list is read, opening it.
 */
export function readTabCounts() {
    if (state.tabCountsRead) return;
    state.tabCountsRead = true;
    Object.keys(PEOPLE_LISTS).filter(mode => mode !== state.mode).forEach(mode => readPeopleList(mode));
}

/**
 * The tabs drawn from TABS, `open(tab)` called with the tab chosen: a click, or Enter or Space on the focused one. The
 * arrows, Home and End move the focus along them (a tablist); a click with Ctrl, Shift or the middle button is the link's own.
 */
export function wireTabs(open) {
    // Every write the page sends is announced by api.js as it starts and as it ends: the people lists read before it are spent.
    document.addEventListener('tagpup:writes', () => { state.writesSeen += 1; });
    TABS.forEach(tab => {
        const el = document.createElement('a');
        el.id = `task-${tab.key}`;
        el.className = 'task-tab';
        el.setAttribute('role', 'tab');
        el.dataset.tab = tab.key;
        el.href = hrefOf(tab);
        const count = document.createElement('span');
        count.className = 'task-count hidden';
        el.append(`${tab.label} `, count);
        tabList.appendChild(el);
    });
    tabList.addEventListener('click', e => {
        const el = e.target.closest('[role="tab"]');
        if (!el || !isPlainClick(e)) return;
        e.preventDefault();
        open(TABS.find(tab => tab.key === el.dataset.tab));
    });
    tabList.addEventListener('keydown', e => {
        const els = tabEls();
        const at = els.indexOf(document.activeElement);
        if (at === -1) return;
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            els[at].click();
            return;
        }
        const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: els.length - 1 }[e.key];
        if (to === undefined) return;
        e.preventDefault();
        els[(to + els.length) % els.length].focus();
    });
    paintTabs();
}
