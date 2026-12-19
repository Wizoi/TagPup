/**
 * A gathering's steps on the TagPup page (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18, "three steps"): the
 * step strip in its head (Name the folder: gathering-name.js's, the step itself on the view with no value, what the
 * gathering was named with once made; Select photos; Approve) and the
 * Select step under it: the source cards (gathering-google.js's Google Photos, one a Google account, gathering-onedrive.js's
 * OneDrive, one a Microsoft connection, gathering-drop.js's guest drop link), each with its service's own logo, and a summary of what the gathering holds:
 * gathered, new, and those the library has, set aside. Select shows first for a gathering opened with no candidates yet,
 * and stays while its sources bring the first ones in (the step changes only at the owner's press); the strip's Select,
 * its one way in (DECISIONS 2026-12-19), shows it again, Approve or Next goes back to the grid. Drawn from the gathering the head
 * read (gathering-head.js readHead calls drawSelect), so a gathering ended in another tab shows no Select. While one of its
 * sources is fetched the gathering is read again every FETCHING_READ_MS (the grid's new cards and the cards' counts), one
 * reader at a time: while Google's poller asks for picks its rounds read it, and once it stops it draws the step, which
 * sets this read again. Step 2 shows done, like step 1, once a Google Photos or OneDrive source of the gathering has
 * brought photos in (selectDone, from the reply's sources; DECISIONS 2026-12-19); the step still changes only at a press.
 * What it holds is of the gathering shown (`state.gatherSelect.for`): another gathering opened resets it, its timers
 * stopped; another library is another page (common/library.js goToLibrary), so nothing of this one reaches it. The page
 * given the focus back while the step is shown reads the connected accounts again: one connected or removed in another
 * window (Connect another Google account's) shows on its card with no reload. Back from a connection's sign-in begun on
 * the step (a OneDrive card's Connect or Sign in again), the page opens on Select, the callback's sentence said once
 * (common/connected-back.js; readAccounts).
 */
import { replaceContent, buildElement } from './common/dom.js';
import { state } from './state.js';
import { reread } from './gathering-decide.js';
import { count, heldOnes, newOnes } from './gathering-view.js';
import { readAccounts, stillShown } from './gathering-sources.js';
import { takeCallbackWords } from './common/connected-back.js';
import { driveCards } from './gathering-onedrive.js';
import { googleCards } from './gathering-google.js';
import { dropCard, readDropLink } from './gathering-drop.js';
import { drawName } from './gathering-name.js';
import {
    btnGatherNext, btnGatherStepApprove, btnGatherStepName, btnGatherStepSelect, gatherSelect, gatherSelectCards, gatherSelectSaid,
    gatherSelectSummary, gatherSteps
} from './elements.js';

/** How often the gathering is read again while one of its sources is fetched. */
export const FETCHING_READ_MS = 4000;

/** The step's state made new for the gathering `id`: its timers stopped, what it read and said forgotten. */
function forgetFor(id) {
    const sel = state.gatherSelect;
    clearTimeout(sel.poll);
    if (sel.picks) clearTimeout(sel.picks.timer);
    Object.assign(sel, { for: id, step: '', out: new Set(), said: '', poll: null, picks: null, windows: new Map(), held: new Map(),
        refused: new Map(), back: null, drop: null, browse: null });
    gatherSelectSaid.textContent = '';
}

/** The summary row: gathered, new, and those the library has, set aside. */
function summary(g) {
    const fresh = newOnes(g);
    const had = count(g, 'duplicate');
    return [buildElement('span', {}, [buildElement('strong', { text: heldOnes(g).toLocaleString() }), ' gathered']),
        buildElement('span', { className: 'gather-summary-new', text: `${fresh.toLocaleString()} new` }),
        buildElement('span', { className: 'gather-muted', text: `${had.toLocaleString()} already in your library, set aside` })];
}

/** Read the gathering again in FETCHING_READ_MS while a source of it is fetched and Google's poller is not reading it. */
function readWhileFetched(g) {
    const sel = state.gatherSelect;
    if (sel.picks) {
        clearTimeout(sel.poll);
        sel.poll = null;
    }
    if (sel.poll || sel.picks || !(g.added || []).some(each => each.state === 'fetching')) return;
    sel.poll = setTimeout(() => {
        sel.poll = null;
        if (stillShown(g.id)) reread();
    }, FETCHING_READ_MS);
}

/** Is step 2 done for the gathering `g` (DECISIONS 2026-12-19)? Once a Google Photos or OneDrive source of it has
 * brought photos in: a source's `fetched` in the reply's `added`, as its card's "Brought in N" says. A drop link's
 * uploads do not count; a source removed is no longer in the reply, so what it brought no longer counts. The one
 * place the rule is asked. */
function selectDone(g) {
    return (g.added || []).some(each => (each.source === 'google_picker' || each.source === 'onedrive') && each.fetched > 0);
}

/** Draw the strip and the Select step for the gathering the head read (state.gatherHead.shown). */
export function drawSelect() {
    const g = state.gatherHead.shown;
    const id = state.gatherDecide.id;
    const sel = state.gatherSelect;
    if (sel.for !== id) forgetFor(id);
    const open = Boolean(g && g.open && g.id === id);
    const naming = Boolean(state.library && state.library.naming);
    gatherSteps.hidden = !open && !naming;
    btnGatherStepName.classList.toggle('gather-step-done', !naming);
    btnGatherStepName.firstElementChild.textContent = naming ? '1' : '\u2713';
    btnGatherStepSelect.disabled = naming;
    btnGatherStepApprove.disabled = naming;
    const done = open && selectDone(g);
    btnGatherStepSelect.classList.toggle('gather-step-done', done);
    btnGatherStepSelect.firstElementChild.textContent = done ? '\u2713' : '2';
    if (!open) {
        gatherSelect.classList.add('hidden');
        btnGatherStepName.setAttribute('aria-current', String(naming));
        drawName(naming ? 'form' : '');
        return;
    }
    if (!sel.step) {   // the first draw: back from a sign-in begun on Select, Select again
        sel.back = takeCallbackWords();
        sel.step = sel.back || !heldOnes(g) ? 'select' : 'approve';
    }
    const step = sel.step;
    btnGatherStepName.setAttribute('aria-current', String(step === 'name'));
    drawName(step === 'name' ? 'summary' : '');
    btnGatherStepSelect.setAttribute('aria-current', String(step === 'select'));
    btnGatherStepApprove.setAttribute('aria-current', String(step === 'approve'));
    btnGatherNext.textContent = `Next: approve ${newOnes(g).toLocaleString()}`;
    readWhileFetched(g);
    gatherSelect.classList.toggle('hidden', step !== 'select');
    if (step !== 'select') return;
    if (sel.accounts === null) readAccounts();
    replaceContent(gatherSelectCards, ...googleCards(g), ...driveCards(g), dropCard(g));
    replaceContent(gatherSelectSummary, ...summary(g), btnGatherNext);
}

/** The owner's step: Name (the strip's: what the gathering was named with), Select (the strip's Select; the
 * accounts asked again after a failed read, the guest link read again, made on another page perhaps) or Approve (the
 * strip's, Next). */
function stepTo(step) {
    const sel = state.gatherSelect;
    sel.step = step;
    if (step === 'select' && sel.accounts && sel.accounts.problem) sel.accounts = null;
    if (step === 'select' && sel.drop && !sel.drop.reading) readDropLink(sel.for);
    drawSelect();
}

export function wireGatheringSelect() {
    btnGatherStepName.addEventListener('click', () => { if (!state.library || !state.library.naming) stepTo('name'); });
    btnGatherStepSelect.addEventListener('click', () => stepTo('select'));
    btnGatherStepApprove.addEventListener('click', () => stepTo('approve'));
    btnGatherNext.addEventListener('click', () => stepTo('approve'));
    window.addEventListener('focus', () => {
        if (state.gatherSelect.for && !gatherSelect.classList.contains('hidden')) readAccounts();
    });
}
