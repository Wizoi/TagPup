/**
 * What the library hides from Today, inside Today (docs/plans/on-this-day.md, cut 5b; GET /api/today/hidden): its photos
 * by thumbnail, its people by name -- one merged or deleted since as "no longer a person" --, its month-days, the last
 * hidden first, each with Unhide (today-hiding.js). Read when the sheet opens and again after each hide or unhide while it
 * is open (today-page.js todayChanged); numbered, and a reply for a library left since is dropped.
 */
import { api, libraryIn } from './common/api.js';
import { can } from './common/me.js';
import { buildElement, replaceContent } from './common/dom.js';
import { holdFocus, releaseFocus } from './common/dialog.js';
import { state } from './state.js';
import { monthDaySaid } from './format.js';
import { unhideFromToday } from './today-hiding.js';

const byId = (id) => document.getElementById(id);

const HELP = 'A hidden person takes every photo tagged with them out of Today, group photos too; a face of theirs no tag '
    + 'names can still show. A hidden photo removed and indexed again is a new photo, and shows again. Each hide and '
    + 'unhide is a line in History. The Library still shows all of them.';

function rowOf(kind, key, named, picture = null) {
    const unhide = buildElement('button', { className: 'today-pill', text: 'Unhide', attrs: { type: 'button', 'aria-label': `Unhide ${named}` } });
    unhide.addEventListener('click', () => unhideFromToday(kind, key, named));
    return buildElement('li', { className: `today-hidden-row is-${kind}`, data: { kind, key } }, [picture, buildElement('span', { text: named }), unhide]);
}

function part(title, rows) {
    return rows.length ? [buildElement('h3', { text: title }), buildElement('ul', { className: 'today-hidden-list' }, rows)] : [];
}

function drawHidden() {
    const { hidden, hiddenFailed } = state.today;
    const body = byId('today-hidden-body');
    if (hiddenFailed) return replaceContent(body, buildElement('p', { className: 'today-said problem', text: hiddenFailed }));
    if (!hidden) return replaceContent(body, buildElement('p', { className: 'today-said', text: 'Reading what is hidden...' }));
    const rows = [
        ...part('Photos', hidden.photos.map(photo => rowOf('photo', photo.id, photo.kind === 'video' ? 'A clip' : 'A photo',
            buildElement('img', { attrs: { alt: '', loading: 'lazy', src: api.image(photo.thumb) } })))),
        ...part('People', hidden.people.map(person => rowOf('person', person.id, person.name || `No longer a person (${person.id})`))),
        ...part('Days, every year', hidden.days.map(md => rowOf('day', md, monthDaySaid(md)))),
    ];
    return replaceContent(body, ...(rows.length ? rows : [buildElement('p', { className: 'today-said', text: 'Nothing is hidden from Today.' })]),
        buildElement('p', { className: 'today-said', text: HELP }));
}

/** Read what is hidden; drawn only if it is still the last asked, of this library, with the sheet open. */
export function askHidden() {
    if (!can('admin')) return Promise.resolve();   // the hidden list is the admin's: not asked for anyone else (#4318)
    const asked = ++state.today.hiddenAsked;
    const library = libraryIn(window.location.pathname);
    const current = () => state.today.hiddenOpen && asked === state.today.hiddenAsked && library === libraryIn(window.location.pathname);
    return api.fetch('/api/today/hidden')
        .then(res => api.answered(res, 'What is hidden could not be read.'))
        .then(hidden => {
            if (!current()) return;
            state.today.hidden = hidden;
            state.today.hiddenFailed = '';
            drawHidden();
        }, err => {
            if (!current()) return;
            state.today.hiddenFailed = err && err.said ? err.message : 'What is hidden could not be read: the server did not answer.';
            drawHidden();
        });
}

export function openHidden() {
    state.today.hiddenOpen = true;
    state.today.hidden = null;
    state.today.hiddenFailed = '';
    drawHidden();
    const sheet = byId('today-hidden');
    sheet.classList.add('active');
    holdFocus(sheet, { cancel: closeHidden, focus: byId('today-hidden-close') });
    return askHidden();
}

export function closeHidden() {
    if (!state.today.hiddenOpen) return;
    state.today.hiddenOpen = false;
    const sheet = byId('today-hidden');
    sheet.classList.remove('active');
    releaseFocus(sheet);
}

export function wireHidden() {
    const sheet = byId('today-hidden');
    byId('today-hidden-open').addEventListener('click', openHidden);
    byId('today-hidden-close').addEventListener('click', closeHidden);
    sheet.addEventListener('click', (event) => { if (event.target === sheet) closeHidden(); });
}
