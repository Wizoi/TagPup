/**
 * A gathering's step 4, Finish, on the TagPup page (docs/plans/gather-redesign.md, Y10; DECISIONS 2026-12-19, "A GATHERING
 * ENDS AT ITS STEP 4, FINISH, WITH ONE BUTTON"): what the gathering saved to its folder (the count; the grid shows them,
 * Show Saved, opened by the strip's Finish: gathering-select.js), the kept ones not saved yet, "N undecided will be let go"
 * with a way back to Approve, and while its guest link is open "Finishing closes the guest link (N uploads so far)". Every
 * count is GET /api/gather/one's, read again after every press. Its one button, "Save N and finish" while kept ones wait,
 * else "Finish", sends POST /api/gather/finish once the decisions pressed before it are answered: the server saves them
 * first and finishes only when every one was placed, so nothing here can half run; a Save refused or cut short leaves the
 * gathering open, the step shows what was saved and what is left (read again) and why, and the button stays. One press at
 * a time, the head's (gathering-head.js pressGathering, through `upper`): Save, the menu and this button are off while one
 * is out. A finished gathering shows its step read-only; a backfill's kept ones are saved into folders from the head's
 * Save first (the server would refuse them with no folder).
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { decisionsSent } from './common/gather-decide.js';
import { isBackfill } from './common/gather-kinds.js';
import { state } from './state.js';
import { setStatus } from './status.js';
import { upper } from './hooks.js';
import { count } from './gathering-view.js';
import { followSaveReply } from './gathering-save.js';
import { gatherFinish } from './elements.js';

/** A guest link an end closed, said; none said of a link it did not close (closed earlier, or none). */
export const linkSaid = answer => (answer.link_closed ? ' Its guest link is closed.' : '');

const said = (text, problem = false) => setStatus(problem ? 'error' : 'ready', text, { transient: !problem });

/** The uploads being sent that a Finish refused for a guest's file removed, said. */
const unfinishedSaid = count => (!count ? '' : count === 1 ? ' 1 upload still being sent was removed.'
    : ` ${count.toLocaleString()} uploads still being sent were removed.`);

/** What the finish's answer says: what it saved, that it finished, the link it closed, the index it queued. */
function finishedSaid(answer, g) {
    const into = isBackfill(g) ? '' : ` to “${g.folder_name}”`;
    return `${answer.saved ? `Saved ${answer.saved}${into}. ` : ''}Finished: nothing more is saved into it.${linkSaid(answer)}`
        + (answer.indexing ? ' The folder is being indexed.' : '');
}

/**
 * An event gathering's finish answered and the gathering read again: its folder's view opens (owner, 2026-12-19: Finish
 * goes to the folder just added), unless the owner moved to another view meanwhile (not pulled back), or no photo was ever
 * saved so no folder was made (`folder` stays null: said instead). Returns what the status line adds.
 */
function openFolderOf(g) {
    const shown = state.gatherHead.shown;
    if (isBackfill(g) || state.gatherDecide.id !== g.id || !shown || shown.id !== g.id) return '';
    if (!shown.folder) return ` No photo was saved, so the folder “${g.folder_name}” was not made.`;
    upper.openLibraryView({ kind: 'folder', value: shown.folder, recursive: true });
    return '';
}

/** The one button pressed: the finish sent after the decisions pressed before it; what it did, or why not, said. */
function finishPressed() {
    let finished = null;   // this press's answer and gathering: a second press, refused by the head, opens nothing
    let sentFor = null;
    upper.pressGathering('finish', g => decisionsSent(state.gatherDecide).then(() => api.fetch('/api/gather/finish', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: g.id }) }))
        .then(res => api.answered(res, 'The server did not answer.')).then((answer) => {
            state.gatherSelect.finishSaid = '';
            finished = answer;
            sentFor = g;
            said(finishedSaid(answer, g));
        }, (err) => {
            const extra = err.extra || {};
            followSaveReply(g, extra);
            const why = extra.ended ? `This gathering was ${extra.ended} already, perhaps in another tab.`
                : failureSaid(err, 'The server did not answer: some may have been saved, and it may not be finished. The gathering is read again.')
                    + linkSaid(extra) + unfinishedSaid(extra.uploads);   // what a refusal for a guest's file still closed
            state.gatherSelect.finishSaid = why;
            said(why, true);
        })).then(() => {
        if (finished) said(finishedSaid(finished, sentFor) + openFolderOf(sentFor));
    });
}

/** Step 4 of the gathering `g` drawn (null: hidden), `toApprove` the way back to step 3. */
export function drawFinish(g, toApprove) {
    gatherFinish.classList.toggle('hidden', !g);
    if (!g) return;
    const saved = count(g, 'imported');
    const kept = count(g, 'approved');
    const undecided = count(g, 'pending');
    const line = (text, className = 'gather-card-text') => buildElement('p', { className, text });
    const where = !isBackfill(g) ? ` to “${g.folder_name}”` : ' into folders';
    const parts = [line(saved ? `${saved.toLocaleString()} saved${where}: the grid shows those the library has.` : 'Nothing saved yet.')];
    if (!g.open) {
        replaceContent(gatherFinish, line(g.cancelled_at ? 'Cancelled.' : 'Finished: nothing more is saved into it.'), ...parts);
        return;
    }
    if (kept) parts.push(line(`${kept.toLocaleString()} kept, not saved yet.`));
    if (undecided) {
        const back = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Back to Approve', attrs: { type: 'button' } });
        back.addEventListener('click', toApprove);
        parts.push(buildElement('p', { className: 'gather-card-text' }, [`${undecided.toLocaleString()} undecided will be let go. `, back]));
    }
    if (g.guest_link) parts.push(line(`Finishing closes the guest link (${g.guest_link.files.toLocaleString()} uploads so far).`));
    const backfillWaits = Boolean(kept && isBackfill(g));
    if (backfillWaits) parts.push(line('A backfill’s kept ones are saved into folders from Save above first.', 'gather-muted'));
    const finishSaid = state.gatherSelect.finishSaid;
    if (finishSaid) parts.push(line(finishSaid, 'gather-card-text gather-problem'));
    const button = buildElement('button', { className: 'btn btn-accent btn-sm', text: kept ? `Save ${kept.toLocaleString()} and finish` : 'Finish',
        attrs: { type: 'button', 'data-needs': 'admin', id: 'btn-gather-finish-now' } });
    button.disabled = Boolean(state.gatherHead.out) || backfillWaits;
    button.addEventListener('click', finishPressed);
    replaceContent(gatherFinish, ...parts, buildElement('div', { className: 'gather-card-buttons' }, [button]));
}
