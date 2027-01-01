// A library's snapshots, in its row opened (libraries.js): each by kind, with when it was taken, its age and size, of
// /api/activity/snapshots. Read-only: restoring one is the CLI's.
import { buildElement } from './common/dom.js';
import { sizeSaid } from './common/sizes.js';
import { duration } from './format.js';
import { none } from './view.js';

function age(seconds) {
    return seconds < 86400 ? duration(seconds) : `${Math.floor(seconds / 86400)} d ${Math.round((seconds % 86400) / 3600)} h`;
}

/** What a library's opened row shows of its snapshots, `library` its block of /api/activity/snapshots. */
export function snapshotsOf(library) {
    if (library.error) return [buildElement('p', { className: 'error', text: library.error })];
    if (!library.snapshots.length) return [none('No snapshots yet.')];
    return [buildElement('table', { className: 'snapshots-table' }, [
        buildElement('thead', {}, [buildElement('tr', {}, ['Kind', 'Taken', 'Age', 'Size'].map(text => buildElement('th', { text })))]),
        buildElement('tbody', {}, library.snapshots.map(snapshot => buildElement('tr', { className: 'snapshot' }, [
            buildElement('td', { text: snapshot.kind }),
            buildElement('td', { text: snapshot.taken }),
            buildElement('td', { text: age(snapshot.age_seconds) }),
            buildElement('td', { text: sizeSaid(snapshot.bytes) }),
        ]))),
    ])];
}
