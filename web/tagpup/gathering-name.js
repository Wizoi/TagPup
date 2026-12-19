/**
 * A gathering's Name step on the TagPup page (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18, "three steps"; ported
 * the workbench's New gathering's rules, whose page is gone: V4), at the gathering view's address with no value
 * (`?view=gathering`: gathering-view.js gatheringOf), where the rail's Gather opens it. The folder named first, one of three
 * cards (DECISIONS 2026-12-19, "A NEW GATHERING'S KIND IS CHOSEN FROM THREE CARDS, EACH WITH ITS ICON"): a new folder (its
 * name, inside which folder; made by its first Save: gatherings.create's `new_folder`, `planned`), a folder the library has
 * (its dates from its photos' Date Taken, the selection tally's, until the owner types one), or none, a backfill. The cards
 * are one radio group: a press, an arrow key (round the ends; Home, End) or Space or Enter on one chooses it, and it shows its
 * fields alone; what was typed in another's stays, and is sent only with it. Then its days and zone, and Next: select photos makes it
 * (POST /api/gather/create) and opens it, its address replacing the Name step's, so Back goes where the step was asked from.
 *
 * Next is held while its request is out, so presses sent fast make one; the server makes one gathering of a folder however
 * many arrive, a planned one too: a folder (or a new folder) with a gathering not finished is answered 409 `gathering`, and
 * that one opens. A new folder whose name a folder holds already is answered 409 `folder`, its path: the step offers Gather
 * into that folder. An update's 503 is waited out by api.js; a request the page never heard back from may have made the
 * gathering, said so: pressed again, a folder's opens, a backfill's would be a second. A reply after the step was left (another view, another library: another
 * page) is dropped. The step of a gathering made, pressed on the strip, says what it was named with.
 *
 * Opened for a folder (`?view=gathering&folder=<path>`, a folder's Gather photos for this folder: gather-folder.js), the
 * folder's gathering not finished opens in the step's place, as Next would find it (GET /api/gather?folder=, this library's
 * gatherings alone: another library holding the folder has its own); with none the step has the folder chosen and its days
 * from its photos. Opened with no folder (the rail's Gather), the library's gatherings not finished are listed under the
 * form (GET /api/gather), each a link to its view: a backfill is reached again only from here.
 *
 * Gather is the admin's (every /api/gather route is): to anyone else, and until the server has said who is asking
 * (web/common/me.js), the step is a sentence that asks nothing, drawn again when the server says (`tagpup:me`); the phone
 * says its own sentence of the address (mobile-browse.js).
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, isPlainClick, replaceContent } from './common/dom.js';
import { icon } from './common/icons.js';
import { browserZone, datesSaid, dayWindow } from './common/gather-dates.js';
import { can } from './common/me.js';
import { folderOf } from './common/paths.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { folderField, forgetFolders } from './gathering-folders.js';
import { parseExifDateToLocalDate } from './format.js';
import { viewSearch } from './library-source.js';
import { gatheringOf } from './gathering-view.js';
import { gatherName } from './elements.js';

/**
 * The three kinds of a gathering, in the owner's words, each with its icon: the one table the Name step's cards, a
 * gathering's head (gathering-head.js, through kindMark) and the list of gatherings not finished read. The keys are the Name step's choice.
 */
const KINDS = {
    new: { title: 'A new folder', glyph: () => icon('folder-new'),
        text: 'For one event. Name the folder; TagPup makes it when you save the first photo, and everything you keep goes into it.' },
    have: { title: 'A folder you have', glyph: () => icon('folder'),
        text: 'Add more photos to a folder already in your library. Sources bring in photos from around its dates.' },
    backfill: { title: 'A backfill', glyph: () => icon('calendar-back'),
        text: 'Catch up on a stretch of time. Pick a rough date range, choose the photos, and name the folder each batch goes into as you save.' },
};

/** The kind of gathering `g`, of its reply as it is now (gatherings._shown, whose `folder` is null while `planned` is set):
 * named with a new folder not yet made, a folder, or neither. */
const kindOf = g => (g.planned ? 'new' : g.folder ? 'have' : 'backfill');

/** The icon of gathering `g`'s kind, the kind named to a screen reader and on hover: beside its name. */
export function kindMark(g) {
    const kind = KINDS[kindOf(g)];
    return buildElement('span', { className: 'gather-kind', title: kind.title, attrs: { role: 'img', 'aria-label': kind.title } }, [kind.glyph()]);
}

/** A folder whose photos span more days than this is said under its days, to check: an event is a few days. */
const SPAN_CHECKED_DAYS = 3;
const DAY_MS = 24 * 60 * 60 * 1000;

/** The day of a Date Taken as the index records it, read by format.js parseExifDateToLocalDate: "2026-07-12", or ''. */
const dayOf = (taken) => {
    const at = taken ? parseExifDateToLocalDate(taken) : null;
    return at ? [at.getFullYear(), at.getMonth() + 1, at.getDate()].map(n => String(n).padStart(2, '0')).join('-') : '';
};

const post = (path, body) => api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(res => api.answered(res, 'The server did not answer.'));

/** The step still shown for the view it was drawn in: a reply for one left is dropped. */
const shown = form => state.gatherName.form === form && state.library === form.lib;

function say(form, text, problem = false, offer = null) {
    replaceContent(form.parts.status, text, offer);
    form.parts.status.classList.toggle('gather-problem', problem);
}

/** Gathering `id`'s view, as its address opens it. */
const gatheringNumbered = id => gatheringOf(new URLSearchParams([['value', String(id)]]));

/** Open gathering `id` in the Name step's place. */
const openMade = id => upper.openLibraryView(gatheringNumbered(id), { history: 'replace' });

/** Fill From and To with the days of `folder`'s photos, unless the owner typed a date. */
function readSpan(form, folder) {
    const read = ++form.spanReads;
    if (!folder) return;
    post('/api/library/selection/tally', { selection: { source: { kind: 'folder', value: folder, recursive: false } } }).then(({ taken }) => {
        if (!shown(form) || read !== form.spanReads || form.typed) return;
        const first = dayOf(taken && taken.min);
        if (!first) {
            say(form, 'The folder holds no photo with a Date Taken: give its days.');
            return;
        }
        const last = dayOf(taken.max) || first;
        form.parts.from.value = first;
        form.parts.to.value = last;
        form.parts.anchor();
        const days = Math.round((Date.parse(last) - Date.parse(first)) / DAY_MS) + 1;
        say(form, days > SPAN_CHECKED_DAYS ? `This folder's photos span ${days.toLocaleString()} days: check From and To.` : '');
    }, (err) => {
        if (shown(form) && read === form.spanReads) say(form, failureSaid(err, "The folder's days could not be read: give them."), true);
    });
}

/** What Next asks the server for, or a sentence saying what is missing. */
function asked(form) {
    const { kind } = form;
    const { name, inside, have, from, to, zone } = form.parts;
    const chosen = kind === 'new' ? inside.value.trim() : kind === 'have' ? have.value.trim() : null;
    if (kind === 'new' && !name.value.trim()) return { problem: 'Name the new folder.' };
    if (chosen === '') return { problem: kind === 'new' ? 'Choose the folder the new one is made in.' : 'Choose the folder.' };
    let days;
    try {
        days = dayWindow(from.value, to.value, zone.value.trim());
    } catch (_) {   // RangeError: a day not given whole, or a zone this browser does not know
        return { problem: `Give both days and a time zone this browser knows, as “${browserZone()}”.` };
    }
    return { body: { folder: chosen, ...days, zone: zone.value.trim(), sources: [],
        ...(kind === 'new' ? { new_folder: name.value.trim() } : {}) } };
}

/** A 409's offer: a gathering not finished of that folder opened; a folder standing at the new one's name offered. A request
 * never answered may have made it: pressed again, a folder's (`body.folder`) is opened, a backfill's would be a second. */
function refusedCreate(form, err, body) {
    const extra = err.extra || {};
    if (extra.gathering) {
        openMade(extra.gathering);
        return;
    }
    if (!extra.folder) {
        say(form, failureSaid(err, body.folder ? 'The server did not answer: the gathering may be made. Press again: a folder\'s gathering is opened, never made twice.'
            : 'The server did not answer: the gathering may be made. Look in the list of gatherings before pressing again: a second backfill would be made.'), true);
        return;
    }
    const into = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Gather into that folder', attrs: { type: 'button' } });
    into.addEventListener('click', () => {
        form.parts.have.value = extra.folder;
        choose(form, 'have');
        say(form, 'Press Next to gather into it.');
    });
    say(form, `${failureSaid(err, 'A folder stands there already.')} `, true, into);
}

/** Next: select photos: the gathering made and opened, held while it is answered. */
function create(form) {
    if (form.busy) return;
    const { body, problem } = asked(form);
    if (problem) {
        say(form, problem, true);
        return;
    }
    form.busy = true;
    form.parts.next.disabled = true;
    say(form, 'Making the gathering...');
    post('/api/gather/create', body).then(({ gathering }) => {
        if (shown(form)) openMade(gathering.id);
    }, (err) => {
        if (shown(form)) refusedCreate(form, err, body);
    }).finally(() => {
        form.busy = false;
        if (shown(form)) form.parts.next.disabled = false;
    });
}

/** The card `kind` chosen, the one the Tab key reaches, and its fields shown, the others' hidden (what they hold kept). */
function choose(form, kind) {
    form.kind = kind;
    const { cards, newRow, haveRow } = form.parts;
    for (const card of cards) {
        const chosen = card.dataset.kind === kind;
        card.setAttribute('aria-checked', String(chosen));
        card.tabIndex = chosen ? 0 : -1;
    }
    newRow.hidden = kind !== 'new';
    haveRow.hidden = kind !== 'have';
}

/** The arrow keys' step through the cards, round the ends; Home and End the first and the last. */
const STEPS = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

/** The cards of the three kinds: one radio group, "The folder", in a row (stacked at phone width: style.css). */
function kindCards(form) {
    const cards = Object.entries(KINDS).map(([kind, said]) => {
        const card = buildElement('button', { className: 'gather-kind-card', data: { kind },
            attrs: { type: 'button', role: 'radio', 'aria-labelledby': `gather-kind-${kind}`, 'aria-describedby': `gather-kind-${kind}-text`,
                'aria-checked': 'false' } }, [
            buildElement('span', { className: 'gather-card-top' }, [buildElement('span', { className: 'gather-card-logo gather-card-glyph' }, [said.glyph()]),
                buildElement('span', { className: 'gather-card-name', id: `gather-kind-${kind}`, text: said.title })]),
            buildElement('span', { className: 'gather-card-text', id: `gather-kind-${kind}-text`, text: said.text })]);
        card.addEventListener('click', () => choose(form, kind));
        return card;
    });
    const group = buildElement('div', { className: 'gather-kinds', attrs: { role: 'radiogroup', 'aria-label': 'The folder' } }, cards);
    group.addEventListener('keydown', (event) => {
        const at = cards.indexOf(event.target);
        if (at < 0) return;
        let to = null;
        if (event.key in STEPS) to = (at + STEPS[event.key] + cards.length) % cards.length;
        else if (event.key === 'Home') to = 0;
        else if (event.key === 'End') to = cards.length - 1;
        else if (event.key === ' ' || event.key === 'Enter') to = at;
        else return;
        event.preventDefault();   // no scroll, and no click besides: the key chooses
        choose(form, cards[to].dataset.kind);
        cards[to].focus();
    });
    return { group, cards };
}

/** The words `label` around `input`: a field of the Name step and of Change dates (gathering-head.js). */
export const field = (label, input) => buildElement('label', { className: 'gather-dates-field' }, [buildElement('span', { text: label }), input]);

/** To anchored to From: no day before From's, and From's day when it has none or an earlier one, so its picker opens at
 * From's month (the owner, 2026-12-19). */
function anchorTo(from, to) {
    to.min = from.value;
    if (from.value && (!to.value || to.value < from.value)) to.value = from.value;
}

/**
 * The one From and To of a gathering's days ("YYYY-MM-DD"), the Name step's and Change dates' (gathering-head.js): two date
 * inputs, To anchored to From as From is typed; `anchor` anchors it again after both were filled by the page.
 */
export function datePair({ first = '', last = '', className = '' } = {}) {
    const day = (label, value) => buildElement('input', { className, attrs: { type: 'date', 'aria-label': label, ...(value ? { value } : {}) } });
    const from = day('From', first);
    const to = day('To', last);
    const anchor = () => anchorTo(from, to);
    from.addEventListener('input', anchor);
    from.addEventListener('change', anchor);
    anchor();
    return { from, to, anchor };
}

function drawForm(form, folder = '') {
    const input = attrs => buildElement('input', { className: 'gather-name-input', attrs });
    const days = datePair({ className: 'gather-name-input' });
    const keep = { shown: () => shown(form), said: text => say(form, text, true) };
    forgetFolders();   // a folder made or added since the last step is offered
    const inside = folderField({ listId: 'gather-name-inside', label: 'Inside', place: true, ...keep });
    const have = folderField({ listId: 'gather-name-have', label: 'A folder you have', ...keep });
    const kinds = kindCards(form);
    const parts = {
        cards: kinds.cards, inside: inside.input, have: have.input,
        name: input({ type: 'text', 'aria-label': 'Folder name', placeholder: '2026-12-13 Winter Concert' }),
        from: days.from, to: days.to, anchor: days.anchor,
        zone: input({ type: 'text', list: 'gather-name-zones', value: browserZone(), 'aria-label': 'Time zone' }),
        status: buildElement('p', { className: 'gather-select-said', attrs: { role: 'status' } }),
        next: buildElement('button', { className: 'btn btn-accent btn-sm', text: 'Next: select photos', attrs: { type: 'button', 'data-needs': 'admin' } }),
    };
    parts.newRow = buildElement('div', { className: 'gather-name-row' }, [field('Folder name', parts.name), field('Inside', inside.row)]);
    parts.haveRow = buildElement('div', { className: 'gather-name-row' }, [field('Folder', have.row)]);
    form.parts = parts;
    parts.have.addEventListener('change', () => readSpan(form, parts.have.value.trim()));
    for (const typed of [parts.from, parts.to]) typed.addEventListener('input', () => { form.typed = true; });
    parts.next.addEventListener('click', () => create(form));
    replaceContent(gatherName, kinds.group, parts.newRow, parts.haveRow,
        buildElement('div', { className: 'gather-name-row' }, [field('From', parts.from), field('To', parts.to),
            field('Time zone', parts.zone), buildElement('datalist', { attrs: { id: 'gather-name-zones' } },
                Intl.supportedValuesOf('timeZone').map(zone => buildElement('option', { attrs: { value: zone } })))]),
        buildElement('div', { className: 'gather-card-buttons' }, [parts.next]), parts.status);
    if (folder) parts.have.value = folder;
    choose(form, folder ? 'have' : 'new');   // A new folder, as the dropdown's first choice was; a folder's address its folder
    if (folder) readSpan(form, folder);
}

const gatheringsOf = query => api.fetch(`/api/gather${query}`).then(res => api.answered(res, 'The server did not answer.'))
    .then(reply => (reply.gatherings || []).filter(each => each.open));

/** The step opened for `folder`: its gathering not finished opened in the step's place, else the step with it chosen. */
function nameFolder(form, folder) {
    replaceContent(gatherName, buildElement('p', { className: 'gather-muted', text: 'Looking for a gathering of this folder...' }));
    gatheringsOf(`?folder=${encodeURIComponent(folder)}`).then((open) => {
        if (!shown(form)) return;
        if (open.length) openMade(open[0].id);
        else drawForm(form, folder);
    }, (err) => {
        if (!shown(form)) return;
        drawForm(form, folder);   // its days' read says on the status line: this stays beside it
        gatherName.append(buildElement('p', { className: 'gather-muted gather-problem',
            text: failureSaid(err, 'Could not read whether this folder has a gathering: Next opens it if it has one.') }));
    });
}

/** A gathering not finished as a link to its view: a plain click opens it in this page, a modified one is the browser's. */
function gatheringLink(g) {
    const spec = gatheringNumbered(g.id);
    const link = buildElement('a', { text: g.folder_name || 'A backfill', attrs: { href: viewSearch(spec) } });
    link.addEventListener('click', (event) => {
        if (!isPlainClick(event)) return;
        event.preventDefault();
        upper.openLibraryView(spec);
    });
    return buildElement('li', {}, [kindMark(g), link, ` · ${datesSaid(g)} · ${(g.counts.pending || 0).toLocaleString()} undecided`]);
}

/** The library's gatherings not finished, under the step; none, nothing. */
function listOpen(form) {
    gatheringsOf('').then((open) => {
        if (!shown(form) || !open.length) return;
        gatherName.append(buildElement('div', { className: 'gather-name-open' }, [
            buildElement('p', { className: 'gather-muted', text: 'Or open a gathering not finished:' }),
            buildElement('ul', {}, open.map(gatheringLink))]));
    }, (err) => {
        if (shown(form)) gatherName.append(buildElement('p', { className: 'gather-muted', text: failureSaid(err, 'The gatherings not finished could not be listed.') }));
    });
}

/** What the gathering `g` was named with, said on its Name step. */
function namedSaid(g) {
    if (g.planned) return `${g.folder_name}: a new folder in ${folderOf(g.planned)}, made by its first Save.`;
    if (g.folder) return `Saves into ${g.folder}.`;
    return 'A backfill: its kept photos are saved into folders from its suggested folders.';
}

/**
 * The Name step: `form` on the gathering view with no value (drawn once a view: what is typed stays while the head is drawn
 * again), `summary` for the gathering shown, '' hidden.
 */
export function drawName(mode) {
    const n = state.gatherName;
    gatherName.classList.toggle('hidden', !mode);
    if (mode !== 'form') n.form = null;
    if (mode === 'summary') {
        replaceContent(gatherName, buildElement('p', { className: 'gather-card-text', text: namedSaid(state.gatherHead.shown) }),
            buildElement('p', { className: 'gather-muted', text: 'Its days are changed from the ⋯ menu: Change dates.' }));
    } else if (mode === 'form' && !(n.form && n.form.lib === state.library && n.form.admin === can('admin'))) {
        n.form = { lib: state.library, admin: can('admin'), parts: null, kind: 'new', busy: false, typed: false, spanReads: 0 };
        if (!n.form.admin) {
            replaceContent(gatherName, buildElement('p', { className: 'gather-muted', text: "Gather is the admin's: a new gathering is named by the library's admin." }));
        } else if (state.library.folder) {
            nameFolder(n.form, state.library.folder);
        } else {
            drawForm(n.form);
            listOpen(n.form);
        }
    }
}

/** The Name step shown drawn again when the server says who is asking: a role known after the step was drawn. */
export function wireGatheringName() {
    document.addEventListener('tagpup:me', () => {
        if (state.gatherName.form) drawName('form');
    });
}
