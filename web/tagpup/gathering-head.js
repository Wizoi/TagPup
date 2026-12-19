/**
 * A gathering's head in its grid (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18, step 3): its name, how many it
 * brought that are new, kept and rejected, its dates, Save N to the folder (Save N more once it has saved into it), and the
 * menu: Keep all undecided, Change dates..., Finish and Cancel this gathering.... What it shows is the server's
 * (GET /api/gather/one), read as the view opens and after every press, so a gathering ended in another tab shows ended and
 * offers nothing. Each press is one request: a press while its request is out does nothing (the button is off, a question
 * open is not asked twice), so two Saves never go; the server makes one folder however many arrive. A refusal says the
 * server's sentence on the status line, never nothing; an update's 503 is waited out by api.js. A reply of a gathering no
 * longer open in the view is dropped. Another library is another page (common/library.js goToLibrary): nothing of this
 * one is sent once it is chosen.
 *
 * The step strip and "+ Add more" (V3b) take their place in the head's row, before Save.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement } from './common/dom.js';
import { askOwner } from './common/dialog.js';
import { READ_MOST, decideCandidates, decisionsSent } from './common/gather-decide.js';
import { browserZone, instantOf, wallOf } from './common/gather-dates.js';
import { state } from './state.js';
import { setStatus } from './status.js';
import { DECIDE_HOOKS, reread, showGatheringChips } from './gathering-decide.js';
import {
    btnGatherCancel, btnGatherDates, btnGatherFinish, btnGatherKeepAll, btnGatherMenu, btnGatherSave, gatherHeadCounts,
    gatherHeadDates, gatherHeadName, gatherMenu
} from './elements.js';

const NO_ANSWER = 'The server did not answer.';
const said = (text, problem = false) => setStatus(problem ? 'error' : 'ready', text, { transient: !problem });

/** A POST's answer; a refusal rejects with the server's sentence and what it said beside it (`extra`: still_approved, ended). */
function post(path, body) {
    return api.fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => (res.ok ? res.json() : res.clone().json().catch(() => ({})).then(extra => api.answered(res, NO_ANSWER)
            .catch((err) => { err.extra = extra || {}; throw err; }))));
}

const count = (gathering, status) => ((gathering && gathering.counts) || {})[status] || 0;

/** The gathering's dates as the owner reads them, in its own zone: "Dec 13, 2026 - Dec 14, 2026". */
function datesSaid(gathering) {
    const day = new Intl.DateTimeFormat(undefined, { timeZone: gathering.zone, month: 'short', day: 'numeric', year: 'numeric' });
    return `${day.format(new Date(gathering.window_start))} – ${day.format(new Date(gathering.window_end))}`;
}

/** The head drawn from the gathering read (state.gatherHead.shown), or the sentence of why none could be. */
function drawHead() {
    const h = state.gatherHead;
    const g = h.shown;
    const open = Boolean(g && g.open);
    gatherHeadName.textContent = g ? g.folder_name || 'A backfill' : '';
    gatherHeadDates.textContent = g ? datesSaid(g) : '';
    gatherHeadDates.hidden = !g;
    if (!g) gatherHeadCounts.textContent = h.problem;
    else {
        const unsaved = count(g, 'pending') + count(g, 'approved') + count(g, 'rejected');
        gatherHeadCounts.textContent = [`${unsaved} new`, `${count(g, 'approved')} kept`, `${count(g, 'rejected')} rejected`,
            count(g, 'imported') ? `${count(g, 'imported')} saved` : '', g.cancelled_at ? 'Cancelled' : open ? '' : 'Finished']
            .filter(Boolean).join(' · ');
    }
    const kept = count(g, 'approved');
    btnGatherSave.hidden = !open;
    btnGatherMenu.hidden = !open;
    if (!open) closeMenu();
    btnGatherSave.textContent = h.saving ? 'Saving...' : count(g, 'imported') ? `Save ${kept} more` : `Save ${kept} to the folder`;
    btnGatherSave.disabled = h.saving || !kept || !(g && g.folder_name);
    btnGatherSave.title = g && !g.folder_name ? 'A backfill is saved into folders from the suggested folders of the Gather page'
        : g && g.planned ? `Save the kept photos into ${g.folder_name}, a new folder the first Save makes` : 'Save the kept photos into the folder';
    btnGatherKeepAll.textContent = `Keep all ${count(g, 'pending')} undecided`;
    btnGatherKeepAll.disabled = !count(g, 'pending');
}

/** Read the gathering the view shows and draw the head; a reply after another view opened is dropped. */
export function readHead() {
    const h = state.gatherHead;
    const id = state.gatherDecide.id;
    const asked = ++h.asked;
    if (!id) {
        h.shown = null;
        h.problem = '';
        drawHead();
        return Promise.resolve();
    }
    return api.fetch(`/api/gather/one?id=${id}`).then(res => api.answered(res, NO_ANSWER)).then((answer) => {
        if (asked !== h.asked) return;
        h.shown = answer.gathering;
        h.problem = '';
        drawHead();
    }, (err) => {
        if (asked !== h.asked) return;
        h.shown = null;
        h.problem = failureSaid(err, 'The gathering could not be read: the server did not answer.');
        drawHead();
    });
}

/** The view changed (library-view.js headerMenusFollow, gathering-decide.js reread): its chips and its head follow. */
export function showGathering() {
    showGatheringChips();
    return readHead();
}

/** After a press is answered: the view and its head read again, if the gathering is still the one open. */
function readAgain(gathering) {
    if (state.gatherDecide.id === gathering) reread();
}

/** Save N to the folder: once the decisions pressed before it are answered, the kept ones copied into the folder. */
function save() {
    const h = state.gatherHead;
    const g = h.shown;
    if (!g || !g.open || h.saving) return;
    const gathering = g.id;
    h.saving = true;
    drawHead();
    said('Saving...');
    decisionsSent(state.gatherDecide).then(() => post('/api/gather/import', { id: gathering })).then((answer) => {
        const left = (answer.not_imported || []).length;
        const why = (answer.errors || []).map(([, sentence]) => sentence)[0];
        said(`Saved ${answer.changed}.` + (left ? ` ${left} left kept: Save again carries on where it stopped.` : '')
            + (why ? ` ${why}` : '') + (answer.indexing ? ' The folder is being indexed.' : ''), Boolean(left));
    }, err => said(failureSaid(err, 'The server did not answer: some may have been saved. The gathering is read again.'), true))
        .finally(() => {
            h.saving = false;
            drawHead();
            readAgain(gathering);
        });
}

/** Keep all undecided: the undecided ones as the server holds them now kept, by the gatherings' one sender. */
function keepAll(g) {
    const query = new URLSearchParams({ id: g.id, status: 'pending', limit: READ_MOST });
    return api.fetch(`/api/gather/candidates?${query}`).then(res => api.answered(res, NO_ANSWER))
        .then(({ candidates }) => decideCandidates(state.gatherDecide, candidates.map(each => each.id), 'approved', DECIDE_HOOKS),
            err => said(failureSaid(err, 'The undecided ones could not be read: nothing was kept.'), true));
}

/** The words of the dialog's field `label` around `input`. */
const field = (label, input) => buildElement('label', { className: 'gather-dates-field' }, [buildElement('span', { text: label }), input]);

/** Change dates...: From, To and a Time zone, sent once; what falls outside is said, and that nothing is deleted. */
function changeDates(g) {
    const zone = g.zone || browserZone();
    const from = buildElement('input', { attrs: { type: 'date', value: wallOf(Date.parse(g.window_start), zone).slice(0, 10) } });
    const to = buildElement('input', { attrs: { type: 'date', value: wallOf(Date.parse(g.window_end), zone).slice(0, 10) } });
    const zoneInput = buildElement('input', { attrs: { type: 'text', value: zone, list: 'gather-dates-zones', 'aria-label': 'Time zone' } });
    const zones = buildElement('datalist', { attrs: { id: 'gather-dates-zones' } },
        Intl.supportedValuesOf('timeZone').map(each => buildElement('option', { attrs: { value: each } })));
    const fields = buildElement('div', { className: 'gather-dates' }, [field('From', from), field('To', to), field('Time zone', zoneInput), zones,
        buildElement('p', { text: 'Photos outside new dates stay in this gathering, under Set aside: Outside the dates. Those you kept stay kept. Nothing is deleted.' }),
        buildElement('p', { text: 'Making the dates wider brings in nothing by itself.' })]);
    return askOwner({ title: 'Change dates', field: fields, key: `gather-dates-${g.id}`, className: 'gather-dates-question',
        choices: [['back', 'Back'], ['change', 'Change dates']], primary: 'change', cancel: 'back' }).then((choice) => {
        if (choice !== 'change') return null;
        const typed = zoneInput.value.trim();
        let body;
        try {
            body = { id: g.id, zone: typed, window_start: instantOf(`${from.value}T00:00:00`, typed), window_end: instantOf(`${to.value}T23:59:59`, typed) };
        } catch (_) {   // RangeError: a zone this browser does not know, or a date not typed whole
            said(`Not changed: give both dates and a time zone this browser knows, as “${browserZone()}”.`, true);
            return null;
        }
        return post('/api/gather/dates', body).then((answer) => {
            said(!answer.changed ? 'The gathering has those dates already.' : answer.outside
                ? `Dates changed. ${answer.outside} of the photos gathered are outside them: they stay in this gathering, under Outside the dates. Nothing is deleted.`
                : 'Dates changed. Every photo gathered is inside them.');
        }, err => said(failureSaid(err, 'The server did not answer: the dates may not be changed.'), true))
            .finally(() => readAgain(g.id));
    });
}

/** How an end the server refused is said: ended already (another tab) by its own words, else the server's sentence. */
function endRefused(err, fallback) {
    const ended = err.extra && err.extra.ended;
    said(ended ? `This gathering was ${ended} already, perhaps in another tab.` : failureSaid(err, fallback), true);
}

/** Finish: asks only when kept ones are not saved yet (409 still_approved): save them first, or let them go (rejected). */
function finish(g) {
    return post('/api/gather/finish', { id: g.id }).then(() => said('Finished: nothing more is saved into it, and its guest link is closed.'), (err) => {
        const kept = err.extra && err.extra.still_approved;
        if (!kept) return endRefused(err, 'The server did not answer: the gathering may not be finished.');
        return askOwner({ title: 'Finish this gathering?', text: `${kept} kept photos are not saved yet: save ${kept} first, or let them go?`,
            choices: [['back', 'Back'], ['let-go', 'Let them go'], ['save', `Save ${kept} first`]], primary: 'save', cancel: 'back' })
            .then((choice) => {
                if (choice === 'save') return save();
                if (choice !== 'let-go') return null;
                const query = new URLSearchParams({ id: g.id, status: 'approved', limit: READ_MOST });
                return api.fetch(`/api/gather/candidates?${query}`).then(res => api.answered(res, NO_ANSWER))
                    .then(({ candidates }) => post('/api/gather/decide', { id: g.id, candidates: candidates.map(each => each.id), status: 'rejected' }))
                    .then(() => finish(g), err2 => said(failureSaid(err2, 'The server did not answer: the gathering is not finished.'), true));
            });
    }).finally(() => readAgain(g.id));
}

/** Cancel this gathering...: the dialog as drawn, then every photo not saved let go. */
function cancel(g) {
    const unsaved = count(g, 'pending') + count(g, 'approved') + count(g, 'rejected') + count(g, 'duplicate');
    const saved = count(g, 'imported');
    const lines = [`The ${unsaved} photos not saved yet are let go, the ${count(g, 'approved')} you kept among them. Nothing reaches your library.`,
        `Its guest link closes, if it has one.${saved ? ` The ${saved} photos already saved${g.folder_name ? ` to “${g.folder_name}”` : ''} stay where they were saved.` : ''}`,
        'You can gather the same photos again later: a cancelled gathering does not count them as sent.'];
    return askOwner({ title: 'Cancel this gathering?', key: `gather-cancel-${g.id}`, className: 'gather-cancel-question',
        field: buildElement('div', {}, lines.map(text => buildElement('p', { className: 'page-question-text', text }))),
        choices: [['keep', 'Keep working'], ['cancel', 'Cancel gathering']], primary: 'keep', cancel: 'keep' }).then((choice) => {
        if (choice !== 'cancel') return null;
        return post('/api/gather/cancel', { id: g.id }).then(answer => said(`Cancelled: ${answer.fetching
            ? 'its fetch is stopping, and its photos are let go once it stops.' : `${answer.files} held files let go.`}`
            + (answer.link_closed ? ' Its guest link is closed.' : '')),
        err => endRefused(err, 'The server did not answer: the gathering may not be cancelled.')).finally(() => readAgain(g.id));
    });
}

const ITEMS = [[btnGatherKeepAll, keepAll], [btnGatherDates, changeDates], [btnGatherFinish, finish], [btnGatherCancel, cancel]];

function closeMenu() {
    gatherMenu.classList.add('hidden');
    btnGatherMenu.setAttribute('aria-expanded', 'false');
}

/** A menu item pressed: its one request, none while another of the menu's is out (state.gatherHead.busy). */
function pressed(work) {
    const h = state.gatherHead;
    closeMenu();
    if (!h.shown || !h.shown.open || h.busy) return;
    h.busy = true;
    Promise.resolve(work(h.shown)).finally(() => { h.busy = false; });
}

export function wireGatheringHead() {
    btnGatherSave.addEventListener('click', save);
    btnGatherMenu.addEventListener('click', (event) => {
        event.stopPropagation();
        const opening = gatherMenu.classList.contains('hidden');
        gatherMenu.classList.toggle('hidden', !opening);
        btnGatherMenu.setAttribute('aria-expanded', String(opening));
    });
    gatherMenu.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeMenu(); });
    document.addEventListener('click', (event) => { if (!gatherMenu.contains(event.target)) closeMenu(); });
    for (const [button, work] of ITEMS) button.addEventListener('click', () => pressed(work));
}
