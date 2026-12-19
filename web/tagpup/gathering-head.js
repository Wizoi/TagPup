/**
 * A gathering's head in its grid (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18, step 3): its name, how many it
 * brought that are new, kept and rejected, its dates, Save N to the folder (Save N more once it has saved into it), and the
 * menu: Keep all undecided, Change dates..., Finish and Cancel this gathering.... What it shows is the server's
 * (GET /api/gather/one), read as the view opens and after every press, so a gathering ended in another tab shows ended and
 * offers nothing. One press at a time: while its request is out, and until the head is read again after it, Save and the
 * menu are off (state.gatherHead.out), so two Saves never go and none is pressed on a stale count; the server makes one
 * folder however many arrive. A refusal says the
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
import { browserZone, dayWindow, wallOf } from './common/gather-dates.js';
import { state } from './state.js';
import { setStatus } from './status.js';
import { DECIDE_HOOKS, reread, showGatheringChips } from './gathering-decide.js';
import { idsRequest } from './library-source.js';
import { isCandidate } from './gathering-view.js';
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

/** The photos a gathering brought that are new to the library and not saved yet, set aside or not: the head's "N new" and
 * the Cancel dialog's. A duplicate is not new; the grid shows those set aside under their Set aside alone. */
const newOnes = gathering => count(gathering, 'pending') + count(gathering, 'approved') + count(gathering, 'rejected');

/** A guest link an end closed, said; none said of a link it did not close (closed earlier, or none). */
const linkSaid = answer => (answer.link_closed ? ' Its guest link is closed.' : '');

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
        gatherHeadCounts.textContent = [`${newOnes(g)} new`, `${count(g, 'approved')} kept`, `${count(g, 'rejected')} rejected`,
            count(g, 'imported') ? `${count(g, 'imported')} saved` : '', g.cancelled_at ? 'Cancelled' : open ? '' : 'Finished']
            .filter(Boolean).join(' · ');
    }
    const kept = count(g, 'approved');
    btnGatherSave.hidden = !open;
    btnGatherMenu.hidden = !open;
    if (!open) closeMenu();
    btnGatherSave.textContent = h.out === 'save' ? 'Saving...' : count(g, 'imported') ? `Save ${kept} more` : `Save ${kept} to the folder`;
    btnGatherSave.disabled = Boolean(h.out) || !kept || !(g && g.folder_name);
    btnGatherMenu.disabled = Boolean(h.out);
    btnGatherSave.title = g && !g.folder_name ? 'A backfill is saved into folders from the suggested folders of the Gather page'
        : g && g.planned ? `Save the kept photos into ${g.folder_name}, a new folder the first Save makes` : 'Save the kept photos into the folder';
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
    return state.gatherDecide.id === gathering ? reread() : Promise.resolve();
}

/** Save N to the folder: once the decisions pressed before it are answered, the kept ones copied into the folder, then the
 * view and its head read again. Resolves whether every kept one was saved. */
function saveKept(g) {
    said('Saving...');
    return decisionsSent(state.gatherDecide).then(() => post('/api/gather/import', { id: g.id })).then((answer) => {
        const left = (answer.not_imported || []).length;
        const why = (answer.errors || []).map(([, sentence]) => sentence)[0];
        said(`Saved ${answer.changed}.` + (left ? ` ${left} left kept: Save again carries on where it stopped.` : '')
            + (why ? ` ${why}` : '') + (answer.indexing ? ' The folder is being indexed.' : ''), Boolean(left));
        return !left;
    }, (err) => {
        said(failureSaid(err, 'The server did not answer: some may have been saved. The gathering is read again.'), true);
        return false;
    }).then(whole => readAgain(g.id).then(() => whole));
}

/**
 * Keep all undecided: exactly the undecided ones the grid shows, asked of the grid's own rule (GET /api/library/ids,
 * show undecided, no Set aside: services.library_view.gathering_ids), so none set aside -- taken outside the dates, one the
 * library has -- is kept unseen; both frames of a near match are, as the grid shows both. Kept by the gatherings' one
 * sender; the head read again once it is answered.
 */
function keepAll(g) {
    const lib = state.library;
    if (!lib || state.gatherDecide.id !== g.id) return null;
    return decisionsSent(state.gatherDecide).then(() => api.fetch(...idsRequest({ ...lib, show: 'undecided', aside: '' })))
        .then(res => api.answered(res, NO_ANSWER)).then(({ ids }) => {
        const undecided = ids.filter(isCandidate).map(id => -id);
        if (!undecided.length) {
            said('Nothing undecided is shown: those set aside are kept from their own Set aside.');
            return null;
        }
        decideCandidates(state.gatherDecide, undecided, 'approved', DECIDE_HOOKS);
        return decisionsSent(state.gatherDecide).then(readHead);
    }, err => said(failureSaid(err, 'The undecided ones could not be read: nothing was kept.'), true));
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
            body = { id: g.id, zone: typed, ...dayWindow(from.value, to.value, typed) };
        } catch (_) {   // RangeError: a zone this browser does not know, or a date not typed whole
            said(`Not changed: give both dates and a time zone this browser knows, as “${browserZone()}”.`, true);
            return null;
        }
        return post('/api/gather/dates', body).then((answer) => {
            said(!answer.changed ? 'The gathering has those dates already.' : answer.outside
                ? `Dates changed. ${answer.outside} of the photos gathered are outside them: they stay in this gathering, under Outside the dates. Nothing is deleted.`
                : 'Dates changed. Every photo gathered is inside them.');
        }, err => said(failureSaid(err, 'The server did not answer: the dates may not be changed.'), true))
            .then(() => readAgain(g.id));
    });
}

/** How an end the server refused is said: ended already (another tab) by its own words, else the server's sentence. */
function endRefused(err, fallback) {
    const ended = err.extra && err.extra.ended;
    said(ended ? `This gathering was ${ended} already, perhaps in another tab.` : failureSaid(err, fallback), true);
}

/** Finish: asks only when kept ones are not saved yet (409 still_approved): save them first, then finish, or let them go
 * (rejected), then finish; the view and its head read again after. */
function finish(g) {
    return finishOnce(g).then(() => readAgain(g.id));
}

function finishOnce(g) {
    const h = state.gatherHead;
    return post('/api/gather/finish', { id: g.id }).then(answer => said(`Finished: nothing more is saved into it.${linkSaid(answer)}`), (err) => {
        const kept = err.extra && err.extra.still_approved;
        if (!kept) return endRefused(err, 'The server did not answer: the gathering may not be finished.');
        return askOwner({ title: 'Finish this gathering?', text: `${kept} kept photos are not saved yet: save ${kept} first, or let them go?`,
            choices: [['back', 'Back'], ['let-go', 'Let them go'], ['save', `Save ${kept} first`]], primary: 'save', cancel: 'back' })
            .then((choice) => {
                if (choice === 'save') {
                    h.out = 'save';
                    drawHead();
                    return saveKept(g).then((whole) => {
                        h.out = 'finish';
                        drawHead();
                        return whole ? finishOnce(g) : null;   // a Save cut short has said why: the gathering stays open
                    });
                }
                if (choice !== 'let-go') return null;
                const query = new URLSearchParams({ id: g.id, status: 'approved', limit: READ_MOST });
                return api.fetch(`/api/gather/candidates?${query}`).then(res => api.answered(res, NO_ANSWER))
                    .then(({ candidates }) => post('/api/gather/decide', { id: g.id, candidates: candidates.map(each => each.id), status: 'rejected' }))
                    .then(() => finishOnce(g), err2 => said(failureSaid(err2, 'The server did not answer: the gathering is not finished.'), true));
            });
    });
}

/** Cancel this gathering...: the dialog as drawn, then every photo not saved let go. */
function cancel(g) {
    const saved = count(g, 'imported');
    const lines = [`The ${newOnes(g)} new photos not saved yet are let go, the ${count(g, 'approved')} you kept among them. Nothing reaches your library.`,
        `Its guest link closes, if it has one.${saved ? ` The ${saved} photos already saved${g.folder_name ? ` to “${g.folder_name}”` : ''} stay where they were saved.` : ''}`,
        'You can gather the same photos again later: a cancelled gathering does not count them as sent.'];
    return askOwner({ title: 'Cancel this gathering?', key: `gather-cancel-${g.id}`, className: 'gather-cancel-question',
        field: buildElement('div', {}, lines.map(text => buildElement('p', { className: 'page-question-text', text }))),
        choices: [['keep', 'Keep working'], ['cancel', 'Cancel gathering']], primary: 'keep', cancel: 'keep' }).then((choice) => {
        if (choice !== 'cancel') return null;
        return post('/api/gather/cancel', { id: g.id }).then(answer => said(`Cancelled: ${answer.fetching
            ? 'its fetch is stopping, and its photos are let go once it stops.' : `${answer.files} held files let go.`}${linkSaid(answer)}`),
        err => endRefused(err, 'The server did not answer: the gathering may not be cancelled.')).then(() => readAgain(g.id));
    });
}

const ITEMS = [[btnGatherKeepAll, 'keep', keepAll], [btnGatherDates, 'dates', changeDates], [btnGatherFinish, 'finish', finish],
    [btnGatherCancel, 'cancel', cancel]];

function closeMenu() {
    gatherMenu.classList.add('hidden');
    btnGatherMenu.setAttribute('aria-expanded', 'false');
}

/** A press of the head (Save, or a menu item): its work, none while another's request is out (state.gatherHead.out),
 * Save and the menu off until the work, and the head's read after it, are done. */
function pressed(verb, work) {
    const h = state.gatherHead;
    closeMenu();
    const g = h.shown;
    if (!g || !g.open || h.out) return Promise.resolve();
    h.out = verb;
    drawHead();
    return Promise.resolve().then(() => work(g)).finally(() => {
        h.out = '';
        drawHead();
    });
}

export function wireGatheringHead() {
    btnGatherSave.addEventListener('click', () => pressed('save', saveKept));
    btnGatherMenu.addEventListener('click', (event) => {
        event.stopPropagation();
        const opening = gatherMenu.classList.contains('hidden');
        gatherMenu.classList.toggle('hidden', !opening);
        btnGatherMenu.setAttribute('aria-expanded', String(opening));
    });
    gatherMenu.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeMenu(); });
    document.addEventListener('click', (event) => { if (!gatherMenu.contains(event.target)) closeMenu(); });
    for (const [button, verb, work] of ITEMS) button.addEventListener('click', () => pressed(verb, work));
}
