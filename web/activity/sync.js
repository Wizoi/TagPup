// Sync & watcher: each library's root folders (on disk or missing, watched), when a change
// in its folders was last noticed, its last sync of one folder and of the whole library
// ("last in step"), and the folders to review, opening the Faces page's dialog
// (/api/activity/sync).
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { state } from './state.js';
import { answerOf } from './common/poll.js';
import { ago, counts } from './format.js';
import { badge, fill, none } from './view.js';
import { runLinks } from './logs.js';

/** Read each library's syncs, and show them. */
export function loadSync() {
    return answerOf(api.site.json('/api/activity/sync')).then(data => {
        if (!data || data.success === false) return data;
        state.sync = data;
        renderSync();
        return data;
    });
}

/** The folders a sync could not look at (a share asleep, a listing denied): their rows were neither missing nor moved. */
function notLookedAt(found) {
    const folders = found ? found.folders_not_looked_at : 0;
    if (!folders) return null;
    return buildElement('span', { className: 'detail',
        text: `${folders} folder${folders === 1 ? '' : 's'} not looked at (share not answering or not listable)` });
}

function syncLine(label, record, library) {
    if (!record) return buildElement('div', { className: 'fact' }, [
        buildElement('span', { className: 'label', text: label }), buildElement('span', { text: 'never' })]);
    return buildElement('div', { className: 'fact' }, [
        buildElement('span', { className: 'label', text: label }),
        buildElement('span', { text: ago(record.finished), title: record.finished }),
        badge(record.in_step ? 'in step' : 'not in step', record.in_step ? 'ok' : 'busy'),
        buildElement('span', { className: 'detail', text: counts(record.changed) || 'nothing changed' }),
        notLookedAt(record.found),
        ...runLinks(record.run, record.logs,
                    { title: `${label}, ${library}`, outcome: record.in_step ? 'in step' : 'not in step' }),
    ]);
}

// Since when, to the minute (away_since is "YYYY-MM-DD HH:MM:SS"). Null when the share answered between the root's look
// and the question since when (a look elsewhere heard it wake): it is then said without a time.
function notAnswering(root) {
    return root.away_since ? 'share not answering since ' + root.away_since.slice(11, 16) : 'share not answering';
}

function librarySync(library) {
    const roots = (library.roots || []).map(root => buildElement('li', {}, [
        buildElement('span', { className: 'path', text: root.path }),
        root.there ? badge('on disk', 'ok')
            : root.answering === false ? badge(notAnswering(root), 'busy') : badge('missing', 'bad'),
        badge(root.watched ? 'watched' : 'not watched', root.watched ? 'ok' : 'quiet'),
    ]));
    const watcher = library.watcher;
    const review = library.review_folders;
    const reviewLine = buildElement('div', { className: 'fact' }, [
        buildElement('span', { className: 'label', text: 'Folders to review' }),
        buildElement('span', { text: review === null || review === undefined ? 'not counted yet' : String(review) }),
        review && library.review_url ? buildElement('a', {
            className: 'link', text: 'Review on the Faces page',
            attrs: { href: library.review_url, target: '_blank', rel: 'noopener' } }) : null,
    ]);
    return buildElement('div', { className: 'card', data: { library: library.name } }, [
        buildElement('h3', { text: library.name }),
        roots.length ? buildElement('ul', { className: 'roots' }, roots)
            : none('No root folders: sync keeps the folders it holds in step, and offers none to review.'),
        buildElement('div', { className: 'fact' }, [
            buildElement('span', { className: 'label', text: 'Last change noticed' }),
            buildElement('span', { text: watcher && watcher.last_event ? ago(watcher.last_event) : 'none since the server started',
                                   title: (watcher && watcher.last_event) || '' }),
            watcher && watcher.not_watched ? badge('too many folders to watch', 'bad') : null,
        ]),
        syncLine('Last folder sync', library.last_folder, library.name),
        syncLine('Last whole sync', library.last_whole, library.name),
        buildElement('div', { className: 'fact' }, [
            buildElement('span', { className: 'label', text: 'Last in step' }),
            buildElement('span', { text: ago(library.last_in_step), title: library.last_in_step || '' }),
        ]),
        reviewLine,
        library.error ? buildElement('p', { className: 'error', text: library.error }) : null,
    ]);
}

/** Show what state.sync holds. */
export function renderSync() {
    const data = state.sync;
    if (!data) return;
    const cards = (data.libraries || []).map(librarySync);
    fill(document.getElementById('sync-body'),
        data.watching ? null : none('The folder watcher is not running in this server; the daily sync keeps each library in step.'),
        ...(cards.length ? cards : [none('No libraries.')]));
}
