/**
 * A gathering's candidate's title and caption, in a row under the grid (docs/plans/gather-redesign.md, V3; the canvas's
 * Approve step): the pencil on a candidate's card (decision-mark.js) opens it, as the editor's Title / Caption does, with
 * no panel beside the grid. Close gives the grid back and lets go of what was typed; Save (or Enter in the title) sends
 * POST /api/gather/describe, which the import writes into the file. The page's rules of a caption are caption-box.js's
 * (common/photo-write.js captionWithoutTitle, common/vocabulary.js titleProblem and captionProblem): a caption needs a
 * title, and the note under the row says why its Save is off. Only the title and caption are sent: the route leaves a field
 * left out as the candidate holds it, so tags given in another page stay. The row is kept in sight at the foot of the
 * grid's scroller (style.css), so the pencil on a card near the top does not scroll the grid away from it.
 *
 * One save at a time; its answer said on the status line: saved, the server's sentence of one it no longer changes (decided
 * or saved in another tab), or why nothing was saved (a refusal, or an update not waited out: api.js). A save answered
 * closes the row unless it was typed in since; the card is read again either way. The row keeps its gathering: one left
 * (another gathering, or no gathering) closes it, what was typed and not saved said so. The tab closed with it typed in is
 * asked, as the panel's typed text is (edits.js, describeTyped).
 */
import { api, failureSaid } from './common/api.js';
import { buildElement } from './common/dom.js';
import { captionWithoutTitle, sameCaption } from './common/photo-write.js';
import { captionProblem, titleProblem } from './common/vocabulary.js';
import { state } from './state.js';
import { setStatus } from './status.js';
import { thumbnailsGrid } from './elements.js';
import { refetchCards } from './library-source.js';

const said = (text, problem = false) => setStatus(problem ? 'error' : 'ready', text, { transient: !problem });

/** The row's parts, made the first time it opens, under the grid. */
function parts() {
    const d = state.gatherDescribe;
    if (d.parts) return d.parts;
    const title = buildElement('input', { className: 'gather-describe-title', attrs: { type: 'text', 'aria-label': 'Title' } });
    const caption = buildElement('textarea', { className: 'gather-describe-caption', attrs: { rows: 2, 'aria-label': 'Caption', placeholder: 'Add a caption...' } });
    const note = buildElement('div', { className: 'gather-describe-note hidden' });
    const close = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Close', attrs: { type: 'button' } });
    const save = buildElement('button', { className: 'btn btn-accent btn-sm', text: 'Save', attrs: { type: 'button', 'data-needs': 'admin' } });
    const picture = buildElement('img', { className: 'gather-describe-picture', attrs: { alt: '' } });
    const name = buildElement('div', { className: 'gather-describe-name' });
    const row = buildElement('div', { className: 'gather-describe-row hidden', attrs: { role: 'group', 'aria-label': 'Title and caption' } }, [
        picture,
        buildElement('div', { className: 'gather-describe-fields' }, [name,
            buildElement('label', { className: 'gather-describe-field' }, [buildElement('span', { text: 'Title' }), title]),
            buildElement('label', { className: 'gather-describe-field' }, [buildElement('span', { text: 'Caption' }), caption]), note]),
        buildElement('div', { className: 'gather-describe-acts' }, [close, save]),
    ]);
    thumbnailsGrid.after(row);
    d.parts = { row, picture, name, title, caption, note, save };
    title.addEventListener('input', sayProblem);
    caption.addEventListener('input', sayProblem);
    title.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
            event.preventDefault();
            saveDescribed();
        }
    });
    row.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            event.preventDefault();
            closeDescribe();
        }
    });
    close.addEventListener('click', () => closeDescribe());
    save.addEventListener('click', saveDescribed);
    return d.parts;
}

/** Why the title and caption typed cannot be saved as they are (caption-box.js's rules), or null. */
function problemNow() {
    const { title, caption } = state.gatherDescribe.parts;
    const open = state.gatherDescribe.open;
    return captionWithoutTitle(title.value, caption.value, open ? open.caption : '')
        || (title.value.trim() ? titleProblem(title.value.trim()) : null) || (caption.value.trim() ? captionProblem(caption.value.trim()) : null);
}

/** The note under the row and its Save, after each change typed: Save off while a save is out or the rules refuse. */
function sayProblem() {
    const { note, save } = state.gatherDescribe.parts;
    const problem = problemNow();
    note.textContent = problem || '';
    note.classList.toggle('hidden', !problem);
    save.disabled = Boolean(problem) || state.gatherDescribe.saving;
}

/** Does the row hold another title or caption than its candidate's? */
function typedSince(open) {
    const { title, caption } = state.gatherDescribe.parts;
    return title.value.trim() !== open.title.trim() || !sameCaption(caption.value, open.caption);
}

/** Does the row hold a title or caption typed and not saved? (edits.js asks before the tab goes.) */
export function describeTyped() {
    const open = state.gatherDescribe.open;
    return Boolean(open) && typedSince(open);
}

/** Close the row: what was typed in it and not saved goes with it. */
export function closeDescribe() {
    const d = state.gatherDescribe;
    d.open = null;
    if (d.parts) d.parts.row.classList.add('hidden');
}

/**
 * The pencil of the candidate card `photo` (a gathering's card record: gathering_cards) pressed: its title and caption in
 * the row. The row open on it already keeps what is typed and takes the focus; another candidate's typed and not saved
 * stays open, said so.
 */
export function openDescribe(photo) {
    const d = state.gatherDescribe;
    const gathering = state.gatherDecide.id;
    if (!gathering) return;
    const p = parts();
    if (d.open && d.open.gathering === gathering && d.open.candidate === photo.candidate) {
        p.title.focus({ preventScroll: true });
        return;
    }
    if (d.open && typedSince(d.open)) {
        said(`Save or Close the title and caption of ${d.open.name} first.`, true);
        p.title.focus({ preventScroll: true });
        return;
    }
    d.open = { gathering, candidate: photo.candidate, name: photo.name, title: photo.title || '', caption: photo.caption || '' };
    p.name.textContent = photo.name;
    if (photo.thumb) p.picture.src = api.image(photo.thumb);
    else p.picture.removeAttribute('src');
    p.title.value = d.open.title;
    p.caption.value = d.open.caption;
    p.row.classList.remove('hidden');
    sayProblem();
    p.title.focus({ preventScroll: true });
}

/** Save: the title and caption typed, sent once; what the server did said. */
function saveDescribed() {
    const d = state.gatherDescribe;
    const open = d.open;
    if (!open || d.saving || problemNow()) return;
    const { title, caption } = d.parts;
    const sent = { title: title.value.trim(), caption: caption.value.trim() };
    d.saving = true;
    sayProblem();
    api.fetch('/api/gather/describe', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: open.gathering, candidate: open.candidate, ...sent }) })
        .then(res => api.answered(res, 'The server did not answer.'))
        .then((answer) => {
            if (!answer.changed) {
                said((answer.skipped && answer.skipped[0] && answer.skipped[0][1]) || 'Nothing was changed.', true);
                return;
            }
            said(`Saved the title and caption of ${open.name}.`);
            Object.assign(open, sent);
            if (d.open === open && !typedSince(open)) closeDescribe();
            if (state.gatherDecide.id === open.gathering) refetchCards([-open.candidate]);
        }, err => said(failureSaid(err, 'The server did not answer: the title and caption were not saved.'), true))
        .finally(() => {
            d.saving = false;
            sayProblem();
        });
}

/** The view changed (gathering-decide.js showGatheringFilter): a row of a gathering no longer shown closes, said when typed in. */
export function describeFollowsView() {
    const open = state.gatherDescribe.open;
    if (!open || open.gathering === state.gatherDecide.id) return;
    if (typedSince(open)) said(`The title and caption typed for ${open.name} were not saved: its gathering was left.`, true);
    closeDescribe();
}
