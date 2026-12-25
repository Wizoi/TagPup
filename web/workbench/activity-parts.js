/**
 * What Activity's lists share (history.js, looked.js, recording.js; docs/plans/admin-redesign.md, AR11): filters that
 * live in the address after its `?` (`#admin/activity/changes?library=meadow&by=wren`), so Back, a link and another
 * library chosen in the header keep them; the Library filter; the line that names a library not read; a person's words.
 */
import { buildElement } from './common/dom.js';
import { listLibraries } from './common/library.js';
import { state } from './state.js';

/** The filters `names` of the address, each '' when it does not name it. */
export function filtersOf(names) {
    const words = new URLSearchParams(window.location.hash.split('?')[1] || '');
    return Object.fromEntries(names.map(name => [name, words.get(name) || '']));
}

/** The address of the place shown with `filters`, those not '', in place of its own. */
export function addressWith(filters) {
    const words = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
    return `${window.location.hash.split('?')[0]}${words.toString() ? `?${words}` : ''}`;
}

/** Show the place again by `filters`: a change of the address is the one way, so Back undoes it. */
export function showWith(filters) {
    window.location.hash = addressWith(filters);
}

/** A select of `options` ([value, words]) holding `value`, offered too when they do not hold it; `chosen(value)` at a change. */
export function filterSelect(name, label, value, options, chosen) {
    const offered = options.some(([each]) => each === value) ? options : [...options, [value, value]];
    const select = buildElement('select', { className: `activity-filter-${name}`, attrs: { 'aria-label': label }, data: { press: `filter|${name}` } },
        offered.map(([each, words]) => buildElement('option', { text: words, attrs: { value: each } })));
    select.value = value;
    select.addEventListener('change', () => chosen(select.value));
    return select;
}

/** The Library filter: every library, or one. */
export function librarySelect(value, chosen) {
    return filterSelect('library', 'Library', value, [['', 'Every library'], ...state.libraries.map(name => [name, name])], chosen);
}

/** Ask which libraries there are, and `draw` the filters again when they are not the ones offered. One failed leaves those. */
export function readLibraries(draw) {
    listLibraries().then(names => {
        if (names.join() === state.libraries.join()) return;
        state.libraries = names;
        draw();
    }, err => console.error('Could not list the libraries:', err));
}

/** A line for each library a list over every library could not read, with why. */
export function unreadLines(unread) {
    return (unread || []).map(({ name, error }) =>
        buildElement('p', { className: 'activity-unread', text: `${name} could not be read: ${error}` }));
}

/** A person as Activity names them: their name and login, and that they are disabled or no longer in the accounts. */
export function personWords(person) {
    const name = person.name ? `${person.name} (${person.login})` : person.login;
    if (person.status === 'gone') return `${name}, no longer in the accounts`;
    return person.status === 'disabled' ? `${name}, disabled` : name;
}
