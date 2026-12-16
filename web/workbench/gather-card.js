/**
 * A candidate of a gathering's review queue as the Gather view draws it (gather.js; docs/plans/event-gathering.md, F6):
 * its picture, who sent it and from where, when it was taken, and its marks (out of the window, a duplicate, a service's
 * compressed copy, its status). The queue's near-match stacks are drawn together, the larger original first.
 *
 * The picture is the address the server gives in the candidate's `poster` (a photo's picture, a video's poster frame;
 * F5's Candidate has none yet: the plan's F8 fills it, and playback with it); with none the tile shows the kind of file
 * and its name.
 */
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { icon } from './common/icons.js';

/** Each source as the owner reads it. */
export const SOURCE_NAMES = Object.freeze({
    drop: 'the drop link', google_picker: 'Google Photos', onedrive: 'OneDrive', takeout: 'a Google Takeout',
});

const STATUS_WORDS = Object.freeze({
    pending: 'Pending', approved: 'Approved', rejected: 'Rejected', imported: 'Imported', duplicate: 'Duplicate',
});

/** When `candidate` was taken, as this browser says a time; the undated said so. */
export function takenWhen(candidate) {
    return candidate.taken_at ? new Date(candidate.taken_at).toLocaleString() : 'No date taken';
}

/** Who sent `candidate` and through what: "From Wren Ashby, by Google Photos". */
export function sentBy(candidate) {
    return `From ${candidate.contributor || 'someone unnamed'}, by ${SOURCE_NAMES[candidate.source] || candidate.source}`;
}

/** The marks the owner reads a candidate by, as words. */
export function marksOf(candidate) {
    return [
        candidate.out_of_window ? 'Out of the window' : '',
        candidate.kind === 'video' ? 'Video' : '',
        candidate.compressed ? 'Compressed copy' : '',
        candidate.duplicate_of_photo_id ? 'Already in the library' : candidate.duplicate_of ? 'A copy of another sent' : '',
    ].filter(Boolean);
}

const pixelsOf = each => (each.width || 0) * (each.height || 0);

/**
 * The candidates in the queue's order as groups `{ stack, members }`: each near-match stack together at its first
 * member's place, its larger original (the stack's own id) first, then the rest by pixels and bytes; a candidate in no
 * stack its own group.
 */
export function stacked(candidates) {
    const groups = new Map();
    for (const each of candidates) {
        const key = each.stack === null || each.stack === undefined ? `one-${each.id}` : `stack-${each.stack}`;
        if (!groups.has(key)) groups.set(key, { stack: each.stack ?? null, members: [] });
        groups.get(key).members.push(each);
    }
    for (const group of groups.values()) {
        group.members.sort((a, b) => (b.id === group.stack) - (a.id === group.stack) || pixelsOf(b) - pixelsOf(a)
            || (b.size || 0) - (a.size || 0) || a.id - b.id);
    }
    return [...groups.values()];
}

function cardPicture(candidate) {
    if (candidate.poster) {
        return buildElement('img', { className: 'gather-picture', attrs: { src: api.image(candidate.poster), alt: '', loading: 'lazy' } });
    }
    return buildElement('div', { className: 'gather-picture gather-no-picture' }, [candidate.kind === 'video' ? icon('play') : icon('photo')]);
}

/** A card's button: both Approve and Reject are always drawn, the status shown pressed, so a double click lands twice
 * on the same button and never on the one that moved into its place. */
function cardAct(word, name, candidate, status) {
    return buildElement('button', { className: 'btn btn-secondary gather-act', text: word,
        attrs: { type: 'button', 'aria-pressed': name === 'keep' ? null : String(status === name) }, data: { act: name, candidate: candidate.id } });
}

/**
 * The tile of `candidate`: `selected` marks it chosen; `wanted`, a status pressed and not answered yet, is shown as its
 * status, marked saving; `inStack`, it is one of a near-match stack (it offers Keep this one).
 */
export function candidateCard(candidate, { selected = false, wanted = '', inStack = false } = {}) {
    const status = wanted || candidate.status;
    const open = status === 'pending' || status === 'approved' || status === 'rejected';
    const marks = marksOf(candidate);
    return buildElement('div', {
        className: `gather-card gather-${status}${candidate.out_of_window ? ' gather-out' : ''}${selected ? ' gather-selected' : ''}`,
        attrs: { role: 'option', tabindex: '0', 'aria-selected': selected ? 'true' : 'false',
            'aria-label': `${candidate.original_name}, ${STATUS_WORDS[status] || status}` },
        data: { candidate: candidate.id },
    }, [
        cardPicture(candidate),
        buildElement('div', { className: 'gather-name', text: candidate.original_name }),
        buildElement('div', { className: 'gather-from', text: sentBy(candidate) }),
        buildElement('div', { className: 'gather-when', text: takenWhen(candidate) }),
        marks.length ? buildElement('div', { className: 'gather-marks', text: marks.join(' · ') }) : null,
        buildElement('div', { className: 'gather-status', text: (STATUS_WORDS[status] || status) + (wanted ? ', saving...' : '') }),
        open ? buildElement('div', { className: 'gather-acts' }, [
            cardAct('Approve', 'approved', candidate, status),
            cardAct('Reject', 'rejected', candidate, status),
            inStack ? cardAct('Keep this one', 'keep', candidate, status) : null,
        ]) : null,
    ]);
}
