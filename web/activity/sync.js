// A library's sync, in its row opened (libraries.js): its root folders (on disk or missing, watched), when a change in
// its folders was last noticed, its last sync of one folder and of the whole library, of /api/activity/sync.
import { buildElement } from './common/dom.js';
import { ago, counts } from './format.js';
import { badge, none } from './view.js';
import { runLinks } from './logs.js';

/** The folders a sync could not look at (a share asleep, a listing denied, a mount under a root not confirmed): their rows
 *  were neither missing nor moved. The roots no sync had recorded yet (off Windows) are among them, said apart: one
 *  with a mount under it not confirmed stays unrecorded sync after sync, so no "next sync" is promised. A record an
 *  older TagPup wrote has no `roots_not_recorded`: none. */
function notLookedAt(found) {
    const folders = (found && found.folders_not_looked_at) || 0;
    const first = (found && found.roots_not_recorded) || 0;
    const rest = folders - first;
    const said = [];
    if (first) said.push(buildElement('span', { className: 'detail',
        text: `${first} root${first === 1 ? '' : 's'} with no mounts recorded by an earlier sync: nothing removed under ${first === 1 ? 'it' : 'them'}. `
            + 'A sync that confirms every mount under a root records it, and the one after removes what is gone' }));
    if (rest) said.push(buildElement('span', { className: 'detail',
        text: `${rest} folder${rest === 1 ? '' : 's'} not looked at (a share not answering, a folder not listable, or a mount not confirmed)` }));
    return said;
}

/** The names a rename not finished holds (a Smart Rename stopped part way, or still being written): neither new nor
 *  missing, nothing indexed there, until it ends or TagPup's next start settles it. */
function renaming(found) {
    const names = found ? found.renaming : 0;
    if (!names) return null;
    return buildElement('span', { className: 'detail',
        text: `${names} name${names === 1 ? '' : 's'} held by a rename not finished (until it ends, or TagPup's next start settles it)` });
}

function syncLine(label, record, library) {
    if (!record) return buildElement('div', { className: 'fact' }, [
        buildElement('span', { className: 'label', text: label }), buildElement('span', { text: 'never' })]);
    return buildElement('div', { className: 'fact' }, [
        buildElement('span', { className: 'label', text: label }),
        buildElement('span', { text: ago(record.finished), title: record.finished }),
        badge(record.in_step ? 'in step' : 'not in step', record.in_step ? 'ok' : 'busy'),
        buildElement('span', { className: 'detail', text: counts(record.changed) || 'nothing changed' }),
        ...notLookedAt(record.found),
        renaming(record.found),
        ...runLinks(record.run, record.logs,
                    { title: `${label}, ${library}`, outcome: record.in_step ? 'in step' : 'not in step' }),
    ]);
}

// Since when, to the minute (away_since is "YYYY-MM-DD HH:MM:SS"). Null when the share answered between the root's look
// and the question since when (a look elsewhere heard it wake): it is then said without a time.
export function notAnswering(root) {
    return root.away_since ? 'share not answering since ' + root.away_since.slice(11, 16) : 'share not answering';
}

/** What a library's opened row shows of its sync, `library` its block of /api/activity/sync. */
export function syncOf(library) {
    if (library.error) return [buildElement('p', { className: 'error', text: library.error })];
    const roots = library.roots.map(root => buildElement('li', {}, [
        buildElement('span', { className: 'path', text: root.path }),
        root.there ? badge('on disk', 'ok')
            : root.answering === false ? badge(notAnswering(root), 'busy') : badge('missing', 'bad'),
        badge(root.watched ? 'watched' : 'not watched', root.watched ? 'ok' : 'quiet'),
    ]));
    const watcher = library.watcher;
    return [
        roots.length ? buildElement('ul', { className: 'roots' }, roots)
            : none('No root folders: sync keeps the folders it holds in step, and offers a new folder inside one of them to review.'),
        buildElement('div', { className: 'fact' }, [
            buildElement('span', { className: 'label', text: 'Last change noticed' }),
            buildElement('span', { text: watcher && watcher.last_event ? ago(watcher.last_event) : 'none since the server started',
                                   title: (watcher && watcher.last_event) || '' }),
            watcher && watcher.not_watched ? badge('too many folders to watch', 'bad') : null,
        ]),
        syncLine('Last folder sync', library.last_folder, library.name),
        syncLine('Last whole sync', library.last_whole, library.name),
    ];
}
