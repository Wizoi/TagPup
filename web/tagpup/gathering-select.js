/**
 * A gathering's steps on the TagPup page (docs/plans/gather-redesign.md, V3, Y10; DECISIONS 2026-12-18, 2026-12-19): the
 * step strip in its head, 1 Name (gathering-name.js's, the step itself on the view with no value, what the gathering was
 * named with once made), 2 Select, 3 Approve (done once it has saved and no kept one waits to be saved), 4 Finish
 * (gathering-finish.js's: pressable at any time, never jumped to, its grid the gathering's Saved; done once finished, and
 * shown, read-only, for a finished gathering, whose other steps are off) and the
 * Select step under it: the gear (gathering-accounts.js, Your accounts: the admin's connected accounts), the source cards
 * (gathering-google.js's Google Photos, one a Google account, gathering-onedrive.js's
 * OneDrive, one a Microsoft connection, gathering-icloud.js's iCloud shared albums, one an album, gathering-drop.js's guest drop
 * link), each with its service's own logo, and a summary of what the gathering holds:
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
 * tab shows on its card, and in Your accounts, with no reload. Back from a connection's sign-in begun on the step (a
 * OneDrive card's Connect or Sign in again, or Your accounts'), the page opens on Select, the callback's sentence said
 * once, on the step or in Your accounts, opened again, where it began (common/connected-back.js; gathering-accounts.js
 * takeBack). Your accounts is put away when the Select step is no longer shown.
 */
import { replaceContent, buildElement } from './common/dom.js';
import { state } from './state.js';
import { reread } from './gathering-decide.js';
import { count, heldOnes, newOnes } from './gathering-view.js';
import { stillShown } from './gathering-sources.js';
import { accountsWanted, closeAccounts, readAccounts, takeBack } from './gathering-accounts.js';
import { driveCards } from './gathering-onedrive.js';
import { albumCards } from './gathering-icloud.js';
import { googleCards } from './gathering-google.js';
import { dropCard, readDropLink } from './gathering-drop.js';
import { drawName } from './gathering-name.js';
import { drawFinish } from './gathering-finish.js';
import { upper } from './hooks.js';
import {
    btnGatherNext, btnGatherStepApprove, btnGatherStepFinish, btnGatherStepName, btnGatherStepSelect, gatherSelect, gatherSelectCards, gatherSelectSaid,
    gatherSelectSummary, gatherSteps
} from './elements.js';

/** How often the gathering is read again while one of its sources is fetched. */
export const FETCHING_READ_MS = 4000;

/** The step's state made new for the gathering `id`: its timers stopped, what it read and said forgotten. */
function forgetFor(id) {
    const sel = state.gatherSelect;
    clearTimeout(sel.poll);
    if (sel.picks) clearTimeout(sel.picks.timer);
    Object.assign(sel, { for: id, step: '', finishSaid: '', before: null, out: new Set(), said: '', poll: null, picks: null, windows: new Map(), held: new Map(),
        refused: new Map(), drop: null, browse: null });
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

/** Read the gathering again in FETCHING_READ_MS while the server says its fetch or settle runs or waits (a guest's file
 * being taken in among them: no source of `added`) or a source of it is fetched, and Google's poller is not reading it. */
function readWhileFetched(g) {
    const sel = state.gatherSelect;
    if (sel.picks) {
        clearTimeout(sel.poll);
        sel.poll = null;
    }
    const fetching = state.gatherHead.fetching || (g.added || []).some(each => each.state === 'fetching');
    if (sel.poll || sel.picks || !fetching) return;
    sel.poll = setTimeout(() => {
        sel.poll = null;
        if (stillShown(g.id)) reread();
    }, FETCHING_READ_MS);
}

/** Is step 2 done for the gathering `g` (DECISIONS 2026-12-19)? Once a Google Photos or OneDrive source of it has
 * brought photos in: a source's `fetched` in the reply's `added`, as its card's "Brought in N" says. A drop link's
 * uploads are not in `added`, so never count; a source removed is no longer in the reply, so what it brought no longer counts. The one
 * place the rule is asked. */
function selectDone(g) {
    return (g.added || []).some(each => each.fetched > 0);
}

/** A step's mark: its number, or a tick once done. */
function marked(button, done, number) {
    button.classList.toggle('gather-step-done', done);
    button.firstElementChild.textContent = done ? '\u2713' : number;
}

/** Draw the strip and the Select step for the gathering the head read (state.gatherHead.shown). */
export function drawSelect() {
    const g = state.gatherHead.shown;
    const id = state.gatherDecide.id;
    const sel = state.gatherSelect;
    if (sel.for !== id) forgetFor(id);
    const open = Boolean(g && g.open && g.id === id);
    const finished = Boolean(g && g.id === id && !g.open && !g.cancelled_at);
    const naming = Boolean(state.library && state.library.naming);
    gatherSteps.hidden = !open && !naming && !finished;
    btnGatherStepName.classList.toggle('gather-step-done', !naming);
    btnGatherStepName.firstElementChild.textContent = naming ? '1' : '\u2713';
    btnGatherStepSelect.disabled = naming || finished;
    btnGatherStepApprove.disabled = naming || finished;
    btnGatherStepFinish.disabled = naming;
    marked(btnGatherStepSelect, finished || (open && selectDone(g)), '2');
    marked(btnGatherStepApprove, finished || (open && !count(g, 'approved') && count(g, 'imported') > 0), '3');
    marked(btnGatherStepFinish, finished, '4');
    if (sel.step === 'finish' && state.library && state.library.show !== 'saved') {   // its grid left Saved: Back, Showing
        sel.step = 'approve';
        sel.before = null;
    }
    if (!open) {
        gatherSelect.classList.add('hidden');
        closeAccounts();
        btnGatherStepName.setAttribute('aria-current', String(naming));
        btnGatherStepFinish.setAttribute('aria-current', String(finished && sel.step === 'finish'));
        drawName(naming ? 'form' : '');
        drawFinish(finished && sel.step === 'finish' ? g : null, () => stepTo('approve'));
        return;
    }
    if (!sel.step) sel.step = takeBack(id) || !heldOnes(g) ? 'select' : 'approve';   // the first draw: back from a sign-in begun on Select, Select again
    const step = sel.step;
    btnGatherStepName.setAttribute('aria-current', String(step === 'name'));
    drawName(step === 'name' ? 'summary' : '');
    btnGatherStepSelect.setAttribute('aria-current', String(step === 'select'));
    btnGatherStepApprove.setAttribute('aria-current', String(step === 'approve'));
    btnGatherStepFinish.setAttribute('aria-current', String(step === 'finish'));
    drawFinish(step === 'finish' ? g : null, () => stepTo('approve'));
    btnGatherNext.textContent = `Next: approve ${newOnes(g).toLocaleString()}`;
    readWhileFetched(g);
    gatherSelect.classList.toggle('hidden', step !== 'select');
    if (step !== 'select') {
        closeAccounts();
        return;
    }
    accountsWanted();
    replaceContent(gatherSelectCards, ...googleCards(g), ...driveCards(g), ...albumCards(g), dropCard(g));
    replaceContent(gatherSelectSummary, ...summary(g), btnGatherNext);
}

/**
 * The grid of a step: step 4's the gathering's Saved, the Show and Set aside held before it given back on leaving it (Approve's
 * every one when it opened on Saved); the others keep the Show chosen. The address is replaced, never pushed: a step is no place
 * for Back to return to, and a grid that leaves Saved any other way (Back, the Showing menu) takes the step to Approve (drawSelect).
 */
function gridOf(step) {
    const lib = state.library;
    const sel = state.gatherSelect;
    let want = null;
    if (step === 'finish') {
        if (lib.show !== 'saved') sel.before = { show: lib.show || 'all', aside: lib.aside || '' };
        want = { show: 'saved', aside: '' };
    } else if (lib.show === 'saved' && (sel.before || step === 'approve')) {
        want = sel.before || { show: 'all', aside: '' };
        sel.before = null;
    }
    if (want && (want.show !== lib.show || want.aside !== (lib.aside || ''))) {
        upper.openLibraryView({ kind: lib.kind, value: lib.value, recursive: false, order: lib.order, media: lib.media, ...want },
            { history: 'replace' });
    }
}

/** The owner's step: Name (the strip's: what the gathering was named with), Select (the strip's Select; the
 * accounts read again after a failed read, the guest link read again, made on another page perhaps), Approve (the
 * strip's, Next, step 4's Back to Approve) or Finish (the strip's). */
function stepTo(step) {
    const sel = state.gatherSelect;
    sel.step = step;
    gridOf(step);
    if (step === 'select') accountsWanted(true);
    if (step === 'select' && sel.drop && !sel.drop.reading) readDropLink(sel.for);
    drawSelect();
}

export function wireGatheringSelect() {
    btnGatherStepName.addEventListener('click', () => { if (!state.library || !state.library.naming) stepTo('name'); });
    btnGatherStepSelect.addEventListener('click', () => stepTo('select'));
    btnGatherStepApprove.addEventListener('click', () => stepTo('approve'));
    btnGatherStepFinish.addEventListener('click', () => stepTo('finish'));
    btnGatherNext.addEventListener('click', () => stepTo('approve'));
    window.addEventListener('focus', () => {
        if (state.gatherSelect.for && !gatherSelect.classList.contains('hidden')) readAccounts();
    });
}
