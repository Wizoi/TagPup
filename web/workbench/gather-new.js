/**
 * A new gathering (docs/plans/event-gathering.md, N1), the Gather view's way in: `#gather?new` from New gathering on the
 * list, `#gather?folder=<path>` from a folder's Gather photos for this folder on TagPup's page (web/tagpup/gather-folder.js),
 * over GET /api/gather?folder=, POST /api/gather/create, POST /api/library/selection/tally and /api/folder/indexed
 * (docs/SPEC_TAGPUP_GUI.md).
 *
 * A folder that has a gathering not finished opens that one (the address replaced, so Back goes to the folder): a folder
 * is gathered once at a time, and a tab closed after Create leaves a gathering the next press finds. Otherwise the form:
 * the event folder (typed, one of the library's folders offered as it is typed, or Browse... at this PC; or none, a
 * backfill), the start and end, and the time zone (the browser's). The start and end come from the folder's photos'
 * Date Taken (the selection tally's `taken` of the folder's own photos): the first day's start to the last day's end, in
 * the zone, until the owner types a date; a span of more than SPAN_CHECKED_DAYS days is said under them, to check. Create asks again whether the folder has a gathering not finished (the form
 * may have stood open while another tab made one) and opens it, else makes one and opens it, its Add source panel shown
 * (gather-add.js); Create is held while it is answered, so a double click makes one; a refusal is the server's sentence.
 * A reply to a read asked before the last, or after the form was left, is dropped.
 */
import { api, failureSaid } from './common/api.js';
import { showHash } from './common/rail.js';
import { buildElement, replaceContent } from './common/dom.js';
import { can } from './common/me.js';
import { state } from './state.js';

/** The time zone this browser is in, an IANA name ("Europe/London"). */
export const browserZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;

const clock = (zone) => new Intl.DateTimeFormat('en-US', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit',
    day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });

/** The wall clock of instant `ms` in `zone`, "2026-07-12T14:05:09"; a RangeError for a zone this browser does not know. */
export function wallOf(ms, zone) {
    const part = Object.fromEntries(clock(zone).formatToParts(new Date(ms)).map(each => [each.type, each.value]));
    return `${part.year}-${part.month}-${part.day}T${part.hour}:${part.minute}:${part.second}`;
}

const asUtc = wall => Date.parse(`${wall}Z`);
const DAY_MS = 24 * 60 * 60 * 1000;
/** A folder whose photos span more days than this is said under the dates: an event is a few days (plan, S3). */
const SPAN_CHECKED_DAYS = 3;

/** The instant whose wall clock in `zone` is `wall` ("2026-07-12T00:00", seconds optional), as the server takes it: "...Z". */
export function instantOf(wall, zone) {
    const guess = asUtc(wall.length === 16 ? `${wall}:00` : wall);
    let at = guess - (asUtc(wallOf(guess, zone)) - guess);
    at = guess - (asUtc(wallOf(at, zone)) - at);
    return new Date(at).toISOString().replace(/\.\d{3}Z$/, 'Z');
}

/** The day of a Date Taken as the index records it ("2026:07:12 10:04:00"), "2026-07-12", or ''. */
const dayOf = taken => {
    const found = /^(\d{4})\D(\d{2})\D(\d{2})/.exec(taken || '');
    return found ? `${found[1]}-${found[2]}-${found[3]}` : '';
};

function send(path, body) {
    return api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The server did not answer.'));
}

/** POST /api/gather/create; a folder that has a gathering not finished (409 with its id) answers that one. */
function made(body) {
    return api.fetch('/api/gather/create', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => (res.status !== 409 ? api.answered(res, 'The server did not answer.')
            : res.clone().json().then(reply => (reply && reply.gathering ? { gathering: { id: reply.gathering } }
                : api.answered(res, 'The server did not answer.')))));
}

/** The folder's gathering not finished, or null. */
function openGatheringOf(folder) {
    return api.fetch(`/api/gather?folder=${encodeURIComponent(folder)}`)
        .then(res => api.answered(res, 'Could not read the gatherings.'))
        .then(({ gatherings }) => gatherings.find(each => !each.finished_at) || null);
}

/** Open gathering `id`, the address replaced: Back goes where the form was asked from. */
const openGathering = id => showHash(`#gather?id=${id}`);

/** Say `text` on the form's line. */
function say(form, text, problem = false) {
    form.parts.status.textContent = text;
    form.parts.status.classList.toggle('gather-problem', problem);
}

/** The form still shown: a reply for one left is dropped. */
const shown = form => state.gather.creating === form;

/** Fill the start and end from `folder`'s photos' Date Taken, unless the owner typed a date. */
function readSpan(form, folder) {
    const read = ++form.spanReads;
    if (!folder) return Promise.resolve();
    const body = { selection: { source: { kind: 'folder', value: folder, recursive: false } } };
    return send('/api/library/selection/tally', body).then(({ taken }) => {
        if (!shown(form) || read !== form.spanReads || form.typed) return;
        const first = dayOf(taken && taken.min);
        const last = dayOf(taken && taken.max);
        if (!first) {
            say(form, 'The folder holds no photo with a Date Taken: type the start and end.');
            return;
        }
        form.parts.start.value = `${first}T00:00`;
        form.parts.end.value = `${last || first}T23:59`;
        say(form, '');
        const days = Math.round((Date.parse(last || first) - Date.parse(first)) / DAY_MS) + 1;
        const shownDay = day => new Date(`${day}T00:00:00Z`).toLocaleDateString(undefined, { timeZone: 'UTC', dateStyle: 'medium' });
        form.parts.span.textContent = days > SPAN_CHECKED_DAYS
            ? `This folder's photos span ${days.toLocaleString()} days (from ${shownDay(first)} to ${shownDay(last || first)}): check the dates.` : '';
    }, err => {
        if (shown(form) && read === form.spanReads) say(form, failureSaid(err, "The folder's dates could not be read: type the start and end."), true);
    });
}

/**
 * A folder chooser: a path typed, one of the library's folders offered as it is typed (/api/folder/indexed), or
 * Browse... at this PC. The New gathering form's event folder, and Choose the folder where an import found it gone
 * (gather-import.js). `{ input, row }`; `listId` names its list of folders, `value` is typed in it, `shown()` says
 * whether it is still on the page (a pick after it was left is dropped), `said(text)` says a picker that did not open.
 */
export function folderChooser({ listId, value, label, shown, said }) {
    const input = buildElement('input', { attrs: { type: 'text', list: listId, value, placeholder: 'D:\\Photos\\2026\\An event', 'aria-label': label } });
    const folders = buildElement('datalist', { attrs: { id: listId } });
    const browse = can('this-pc') ? buildElement('button', { className: 'btn btn-secondary', text: 'Browse...', attrs: { type: 'button' } }) : null;
    if (browse) {
        browse.addEventListener('click', () => api.json('/api/browse-folder', { method: 'POST' }).then(data => {
            if (!shown() || !data || !data.path) return;
            input.value = data.path;
            input.dispatchEvent(new Event('change'));
        }, err => said(failureSaid(err, 'The folder picker did not open.'))));
    }
    api.fetch('/api/folder/indexed').then(res => api.answered(res, '')).then(reply => {
        if (!shown()) return;
        replaceContent(folders, ...reply.folders.filter(each => each.own_photos > 0)
            .map(each => buildElement('option', { attrs: { value: each.path } })));
    }, () => null);   // the field still takes a typed path
    return { input, row: buildElement('span', { className: 'gather-field-row' }, [input, browse, folders]) };
}

/** What the form asks the server for, or a sentence saying what is missing. */
function asked(form) {
    const { folder, backfill, start, end, zone } = form.parts;
    const chosen = backfill.checked ? null : folder.value.trim();
    if (chosen === '') return { problem: 'Choose the event folder, or tick No folder for a backfill.' };
    if (!start.value || !end.value) return { problem: 'Give the start and the end.' };
    try {
        return { body: { folder: chosen, window_start: instantOf(start.value, zone.value.trim()),
            window_end: instantOf(`${end.value}:59`, zone.value.trim()), zone: zone.value.trim(), sources: [] } };
    } catch (_) {
        return { problem: `“${zone.value.trim()}” is not a time zone this browser knows: try one offered, as “Europe/London”.` };
    }
}

/** Create: the folder's gathering not finished opened, else one made and opened; held while answered. */
function create(form) {
    if (form.busy) return;
    const { body, problem } = asked(form);
    if (problem) {
        say(form, problem, true);
        return;
    }
    form.busy = true;
    form.parts.create.disabled = true;
    say(form, 'Making the gathering...');
    (body.folder ? openGatheringOf(body.folder) : Promise.resolve(null))
        .then(found => (found ? { gathering: found } : made(body)))
        .then(({ gathering }) => {
            if (shown(form)) openGathering(gathering.id);
        }, err => {
            if (shown(form)) say(form, failureSaid(err, 'The server did not answer: the gathering may not be made. Open Gather to see.'), true);
        })
        .finally(() => {
            form.busy = false;
            if (shown(form)) form.parts.create.disabled = false;
        });
}

function field(label, input) {
    return buildElement('label', { className: 'gather-field' }, [buildElement('span', { text: label }), input]);
}

/** The form, with `folder` chosen ('' none). */
function drawForm(main, form, folder) {
    const input = (attrs) => buildElement('input', { attrs });
    const chooser = folderChooser({ listId: 'gather-new-folders', value: folder, label: 'Event folder', shown: () => shown(form),
        said: text => say(form, text, true) });
    const parts = {
        folder: chooser.input,
        backfill: input({ type: 'checkbox' }),
        start: input({ type: 'datetime-local', 'aria-label': 'Start' }),
        end: input({ type: 'datetime-local', 'aria-label': 'End' }),
        zone: input({ type: 'text', list: 'gather-new-zones', value: browserZone(), 'aria-label': 'Time zone' }),
        status: buildElement('p', { className: 'gather-status-line', attrs: { role: 'status' } }),
        span: buildElement('p', { className: 'gather-muted gather-span' }),
        create: buildElement('button', { className: 'btn btn-primary', text: 'Create', attrs: { type: 'button' } }),
    };
    form.parts = parts;
    const zones = Intl.supportedValuesOf('timeZone');
    parts.folder.addEventListener('change', () => readSpan(form, parts.folder.value.trim()));
    parts.backfill.addEventListener('change', () => { parts.folder.disabled = parts.backfill.checked; });
    for (const typed of [parts.start, parts.end]) typed.addEventListener('input', () => { form.typed = true; });
    parts.create.addEventListener('click', () => create(form));
    main.append(buildElement('div', { className: 'gather-page gather-new' }, [
        buildElement('a', { className: 'gather-back', text: 'All gatherings', attrs: { href: '#gather' } }),
        buildElement('h2', { text: 'New gathering' }),
        buildElement('p', { className: 'gather-muted', text: "Gather an event's photos and videos from Google Photos, OneDrive, "
            + 'a Takeout and guests into one review, then file the keepers into its folder.' }),
        field('Event folder', chooser.row),
        buildElement('label', { className: 'gather-check' }, [parts.backfill, ' No folder: a backfill, filed into folders later']),
        field('From', parts.start), field('To', parts.end), parts.span,
        field('Time zone', buildElement('span', {}, [parts.zone, buildElement('datalist', { attrs: { id: 'gather-new-zones' } },
            zones.map(zone => buildElement('option', { attrs: { value: zone } })))])),
        buildElement('div', { className: 'gather-toolbar' }, [parts.create]),
        parts.status,
    ]));
    if (folder) readSpan(form, folder);
}

/**
 * Show the new gathering's form in `main`, for `folder` ('' none): a folder with a gathering not finished opens it instead.
 */
export function showNew(main, folder) {
    const form = { parts: null, busy: false, typed: false, spanReads: 0 };
    state.gather.creating = form;
    if (!folder) {
        drawForm(main, form, '');
        return;
    }
    const waiting = buildElement('p', { text: 'Looking for a gathering of this folder...' });
    main.append(waiting);
    openGatheringOf(folder).then(found => {
        if (!shown(form)) return;
        if (found) {
            openGathering(found.id);
            return;
        }
        waiting.remove();
        drawForm(main, form, folder);
    }, err => {
        if (!shown(form)) return;
        waiting.remove();
        drawForm(main, form, folder);
        say(form, failureSaid(err, 'Could not read whether this folder has a gathering.'), true);
    });
}
