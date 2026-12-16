/**
 * The details of the candidate open in the Gather view (gather.js): its full view (a photo, or a video playing;
 * gather-picture.js), who sent it, from which source, when it was taken, its size and marks, and the tags, title and
 * caption its import writes into its file. This module is the one that sets them (POST /api/gather/describe). The
 * editor is offered while the candidate is pending or approved; the server decides which it takes (one whose import
 * has copied it is refused, said as the server says it). The full view is made again only when another candidate is
 * opened: a queue drawn again (a decision, a read) leaves a video playing. A finished gathering's candidate is shown
 * read-only: nothing more is decided or described in it.
 *
 * Tags are full tag paths, one a line (Events/Harbour Day). One save at a time; what the server says is shown, and
 * the queue read again. A save answered leaves the fields unsaved when they were typed in after it was sent. Fields
 * typed and not saved are kept while the queue is drawn again, and the view asks before it is left with them or another
 * photo is opened (gather.js); a gathering finished elsewhere meanwhile turns them read-only, kept to be copied.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { marksOf, sentBy, takenWhen } from './gather-card.js';
import { candidateFull } from './gather-picture.js';
import { state } from './state.js';

function detailField(label, control) {
    return buildElement('label', { className: 'gather-field' }, [buildElement('span', { text: label }), control]);
}

function saveReview(candidate, inputs, hooks) {
    const g = state.gather;
    if (g.describing) {
        hooks.said('Wait for the last save to be answered.', { problem: true });
        return;
    }
    const act = hooks.act();
    g.describing = true;
    const typed = () => JSON.stringify([inputs.tags.value, inputs.title.value, inputs.caption.value]);
    const sent = typed();
    const body = { id: g.id, candidate: candidate.id, tags: inputs.tags.value.split('\n').map(each => each.trim()).filter(Boolean),
        title: inputs.title.value, caption: inputs.caption.value };
    api.fetch('/api/gather/describe', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(res => api.answered(res, 'The server did not answer.'))
        .then(answer => {
            if (answer.changed) {
                if (g.open === candidate.id && typed() === sent) g.dirty = false;   // typed in since: still not saved
                hooks.said(`Saved the tags, title and caption of ${candidate.original_name}.`, { act });
            } else {
                hooks.said((answer.skipped && answer.skipped[0] && answer.skipped[0][1]) || 'Nothing was changed.', { problem: true });
            }
        }, err => hooks.said(failureSaid(err, 'The server did not answer: nothing was saved.'), { problem: true }))
        .finally(() => {
            g.describing = false;
            hooks.reread();
        });
}

/** The details' two parts: the candidate's full view, made again only for another candidate, and what is said of it. */
function partsOf(container, candidate, gathering) {
    let view = container.querySelector(':scope > .gather-view');
    let about = container.querySelector(':scope > .gather-about');
    if (!view || !about) {
        view = buildElement('div', { className: 'gather-view' });
        about = buildElement('div', { className: 'gather-about' });
        replaceContent(container, view, about);
    }
    const id = candidate ? String(candidate.id) : '';
    if (view.dataset.candidate !== id) {
        view.dataset.candidate = id;
        replaceContent(view, candidate ? candidateFull(candidate, gathering) : null);
    }
    return about;
}

/** The fields typed and not saved in `container`, of a gathering finished meanwhile: read-only, kept to be copied. */
export function lockEditor(container) {
    const about = container.querySelector(':scope > .gather-about');
    if (!about || about.querySelector('.gather-locked')) return;
    about.querySelectorAll('textarea, input').forEach(each => { each.readOnly = true; });
    const save = about.querySelector('.gather-save');
    if (save) save.remove();
    about.append(buildElement('p', { className: 'gather-muted gather-locked',
        text: 'This gathering was finished elsewhere: what is typed here is not saved. Copy it from here to keep it.' }));
}

/**
 * Draw the details of `candidate` of `gathering` (or a sentence, for none) into `container`. `hooks`: `said`, `reread`.
 */
export function drawDetails(container, candidate, hooks, gathering = null) {
    const about = partsOf(container, candidate, gathering);
    if (!candidate) {
        replaceContent(about, buildElement('p', { className: 'gather-muted', text: 'Click a photo to see who sent it, and to tag it.' }));
        return;
    }
    const facts = [
        buildElement('h3', { text: candidate.original_name }),
        buildElement('p', { text: sentBy(candidate) }),
        buildElement('p', { text: takenWhen(candidate) }),
        candidate.width ? buildElement('p', { text: `${candidate.width} × ${candidate.height}, ${Math.round((candidate.size || 0) / 1024).toLocaleString()} KB` }) : null,
        ...marksOf(candidate).map(text => buildElement('p', { className: 'gather-mark', text })),
    ];
    const finished = Boolean(gathering && gathering.finished_at);
    if (finished || (candidate.status !== 'pending' && candidate.status !== 'approved')) {
        const kept = [candidate.tags.length ? `Tags: ${candidate.tags.join(', ')}` : '', candidate.title ? `Title: ${candidate.title}` : '',
            candidate.caption ? `Caption: ${candidate.caption}` : ''].filter(Boolean);
        replaceContent(about, ...facts, ...kept.map(text => buildElement('p', { text })),
            finished ? buildElement('p', { className: 'gather-muted', text: 'This gathering is finished: nothing more changes in it.' })
                : candidate.status === 'imported' ? null
                    : buildElement('p', { className: 'gather-muted', text: 'Its tags, title and caption change while it is pending or approved.' }));
        return;
    }
    const inputs = {
        tags: buildElement('textarea', { className: 'gather-tags', attrs: { rows: 3, placeholder: 'Events/Harbour Day' } }),
        title: buildElement('input', { className: 'gather-title', attrs: { type: 'text' } }),
        caption: buildElement('textarea', { className: 'gather-caption', attrs: { rows: 2 } }),
    };
    inputs.tags.value = candidate.tags.join('\n');
    inputs.title.value = candidate.title || '';
    inputs.caption.value = candidate.caption || '';
    Object.values(inputs).forEach(input => input.addEventListener('input', () => { state.gather.dirty = true; }));
    const button = buildElement('button', { className: 'btn btn-primary gather-save', text: 'Save', attrs: { type: 'button' } });
    button.addEventListener('click', () => saveReview(candidate, inputs, hooks));
    replaceContent(about, ...facts, detailField('Tags, one full tag a line', inputs.tags), detailField('Title', inputs.title),
        detailField('Caption', inputs.caption), button);
}
