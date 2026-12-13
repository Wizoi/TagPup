// Suggestions one decision at a time ("Is this Rowan? 88-94%": Yes, Someone else, Not a person, Skip), in place of the grid
// (docs/plans/faces-four-tabs.md, cut 3). A decision is the faces its card shows and nothing else: up to DECISION_CROPS of a
// group of the person's grid within one of its band tabs (faces alike each other), or a face in no group, from the grid the
// server sent (state.activePersonFaces); each is written by the grid's own writes
// (assign.js: /api/faces/match-bulk, /api/faces/exclude), and Z is the Undo bar's undo, History's undo of the change.
// One write at a time: the decision is held while its write is on its way (state.writing.decision), and the next is
// drawn when it ends, its crops asked for ahead so it shows at once.
import { api } from './common/api.js';
import { askName, askYes, somethingOver } from './common/dialog.js';
import { buildElement } from './common/dom.js';
import { state } from './state.js';
import { faceMatchingContent } from './elements.js';
import { upper } from './hooks.js';
import { BAND_OF, isBucket } from './rules.js';
import { personKeyOf, resolveTyped, suggestedLabel } from './shared.js';
import { showFaceDetails } from './selection.js';
import { mostWaitingFirst } from './tabs.js';
import { offerAssignUndo, postExcludeBulk, postMatchBulk, undoTheLastChange } from './assign.js';

const decisionView = document.getElementById('decision-view');
const decisionSwitch = document.getElementById('decision-switch');
const decisionViewOne = document.getElementById('decision-view-one');
const decisionViewAll = document.getElementById('decision-view-all');
const decisionGridCard = document.getElementById('matching-grid-card');

//: The view each mode was last left in, {mode: 'one' | 'all'}, as JSON: one key, so storage keys stay constants.
const DECISION_VIEWS_KEY = 'tagtuner.faceViews';

/** The most faces a decision holds: all of them shown on its card, so an answer acts on no face the owner did not see. */
const DECISION_CROPS = 12;

/** What a decision's write resolves to when its question was declined: nothing written, nothing to say. */
const DECLINED = Symbol('declined');

/** The view chosen for the mode: 'one' (a decision at a time, the first) or 'all' (the grid). */
function decisionViewOf(mode = state.mode) {
    try {
        const saved = (JSON.parse(localStorage.getItem(DECISION_VIEWS_KEY)) || {})[mode];
        if (saved === 'one' || saved === 'all') return saved;
    } catch (e) { /* not remembered, then */ }
    return 'one';
}

function chooseDecisionView(view) {
    try {
        const views = JSON.parse(localStorage.getItem(DECISION_VIEWS_KEY)) || {};
        localStorage.setItem(DECISION_VIEWS_KEY, JSON.stringify({ ...views, [state.mode]: view }));
    } catch (e) { /* the preference just will not stick */ }
    paintDecisions();
}

/** Whether the panel is a person's in Suggestions (not a bucket's, not People's): the two views are offered. */
function decisionsOffered() {
    return state.mode === 'unmatched-faces' && state.deciding.person !== null && state.deciding.isPerson;
}

/** Whether the decisions are on screen: offered, and the view is one at a time. */
function decisionsShown() {
    return decisionsOffered() && decisionViewOf() === 'one';
}

/** A person chosen (people.js selectPerson): their decisions wait for their grid. The same person again keeps what was skipped. */
export function waitForDecisions(key, name, id, label) {
    const d = state.deciding;
    if (d.person !== key) {
        d.front = new Set();
        d.written = new Map();
    }
    Object.assign(d, { person: key, name, id, label, isPerson: !isBucket(name), loaded: false, failed: false,
        error: null, finished: false });
    paintDecisions();
}

/** The person's grid answered (or failed): their decisions are drawn, unless another person was chosen since. */
export function decisionsLoaded(key, failed = false) {
    if (state.deciding.person !== key) return;
    state.deciding.loaded = !failed;
    state.deciding.failed = failed;
    paintDecisions();
}

/**
 * Whether the person `key` is finished on screen, so the list dropping them keeps the card offering the next (people.js).
 * Finished as soon as the last decision's faces leave the grid's list, not when its card is drawn: the list is read again
 * while a write's warning waits for its OK, before the write ends.
 */
export function finishedOn(key) {
    const d = state.deciding;
    return decisionsShown() && d.person === key && (d.finished || (d.loaded && !decisionsLeft().length));
}

/**
 * Faces an Undo put back (grid-parts.js putFacesBack, where both of its ways end, through upper): shown first. The grid behind holds only its open tab's
 * faces, so a decided face of another tab is put back from what was decided. A person the list let go is opened again.
 */
export function facesBack(ids) {
    const d = state.deciding;
    const held = new Set(state.activePersonFaces.map(face => face.id));
    ids.forEach(id => {
        d.front.add(id);
        if (!held.has(id) && d.written.has(id)) state.activePersonFaces.push(d.written.get(id));
    });
    if (decisionsShown() && d.finished && state.activePersonName === null) {
        upper.selectPerson(d.name, null, false, false, d.id);
        return;
    }
    paintDecisions();
}

/** The likeness to the person of the faces that have one, {low, high}, else null (nothing of theirs to compare with). */
function likenessOf(faces) {
    const known = faces.map(face => face.person_similarity).filter(Boolean);
    return known.length ? { low: Math.min(...known), high: Math.max(...known) } : null;
}

/**
 * A group's faces as decisions, the most like the person first: up to DECISION_CROPS each, and no two faces of one photo in
 * one (the server names no two faces of a photo one person, tagpup.services.faces.nameable), so each can be answered Yes.
 */
function decisionsOfGroup(faces) {
    let rest = faces.slice().sort((a, b) => ((b.person_similarity || 0) - (a.person_similarity || 0)) || (a.id - b.id));
    const decisions = [];
    while (rest.length) {
        const photos = new Set();
        const taken = [];
        const after = [];
        rest.forEach(face => {
            if (taken.length < DECISION_CROPS && !photos.has(face.photo_id)) {
                photos.add(face.photo_id);
                taken.push(face);
            } else {
                after.push(face);
            }
        });
        decisions.push(taken);
        rest = after;
    }
    return decisions;
}

/**
 * The person's decisions left, first first: each group of their grid within a band tab (as the grid groups them) cut into
 * decisions of the faces shown, each face in no group one; the faces an Undo put back first, then the most like the person
 * (by the most alike face of each, so a group's cardfuls keep their order), then the larger. A face skipped is left out until the skipped are gone through again.
 */
function decisionsLeft() {
    const skipped = state.deciding.skipped.get(state.deciding.person) || new Set();
    const groups = new Map();
    state.activePersonFaces.forEach(face => {
        if (skipped.has(face.id)) return;
        const key = face.cluster_id === -1 ? `face:${face.id}` : `${BAND_OF[face.band] || 'rest'}:${face.cluster_id}`;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(face);
    });
    const front = state.deciding.front;
    return [...groups.values()].flatMap(decisionsOfGroup)
        .map(faces => ({ faces, ids: faces.map(face => face.id), likeness: likenessOf(faces),
            first: faces.some(face => front.has(face.id)) ? 1 : 0 }))
        .sort((a, b) => (b.first - a.first) || ((b.likeness?.high ?? -1) - (a.likeness?.high ?? -1))
            || (b.faces.length - a.faces.length) || (a.ids[0] - b.ids[0]));
}

const plural = (n, one, many) => `${n.toLocaleString()} ${n === 1 ? one : many}`;
const cropUrl = id => api.image(`/api/face-crop?id=${id}`);

/** The person's face most like them (/api/people-faces, read once), or null: what they look like beside the question. */
function referenceFaceOf(id) {
    if (id === null || id === undefined) return null;
    const face = state.personFaces[`id:${id}`];
    if (face) return face;
    if (!state.deciding.referencesRead) {
        state.deciding.referencesRead = true;
        api.fetch('/api/people-faces')
            .then(res => (res.ok ? res.json() : {}))
            .then(answer => {
                Object.assign(state.personFaces, answer || {});
                if (answer && answer[`id:${id}`]) paintDecisions();
            })
            .catch(() => {});
    }
    return null;
}

function decisionButton(kind, words, key, title) {
    const writing = state.writing.decision;
    return buildElement('button', {
        className: `btn ${kind === 'yes' ? 'btn-primary' : 'btn-secondary'} decision-${kind}`,
        title, attrs: { type: 'button', disabled: Boolean(writing) }, data: { decision: kind },
    }, [writing === kind ? 'Writing...' : words, ' ', buildElement('kbd', { text: key })]);
}

/** A decision's card: the question and its likeness, the person's face beside the decision's, what Yes writes, the buttons. */
function decisionCard(decision, left) {
    const d = state.deciding;
    const { faces } = decision;
    const photos = new Set(faces.map(face => face.photo_path)).size;
    const these = faces.length === 1 ? 'this face' : `these ${faces.length} faces`;

    const question = buildElement('h3', { className: 'decision-question' }, [`Is this ${d.label}?`]);
    if (decision.likeness !== null) {
        // The least alike face's likeness, and the range when they differ: never a mean that hides the least alike.
        const [low, high] = [decision.likeness.low, decision.likeness.high].map(value => Math.round(value * 100));
        question.append(' ', buildElement('span', {
            className: 'decision-likeness', text: low === high ? `${low}%` : `${low}\u2013${high}%`,
            title: low === high ? `How much ${these} resemble the faces already named ${d.label}`
                : `How much these faces resemble the faces already named ${d.label}: the least alike ${low}%, the most ${high}%`,
        }));
    }

    const reference = referenceFaceOf(d.id);
    const referenceFigure = buildElement('figure', { className: 'decision-reference' }, [
        reference
            ? buildElement('img', { attrs: { src: cropUrl(reference), alt: `${d.label}, named` } })
            : buildElement('span', { className: 'decision-reference-blank', text: (d.label || '?').trim().charAt(0).toUpperCase() }),
        buildElement('figcaption', { text: reference ? d.label : `No face of ${d.label} named yet` }),
    ]);

    const crops = buildElement('div', { className: 'decision-crops' });
    faces.forEach(face => {
        const crop = buildElement('button', {
            className: 'decision-crop', title: `${face.photo_path}\nClick to see the photo`,
            attrs: { type: 'button' }, data: { faceId: String(face.id) },
        }, [buildElement('img', { attrs: { src: cropUrl(face.id), alt: `Face crop ${face.id}` } })]);
        if (faces.length > 1 && face.person_similarity) {
            crop.append(buildElement('span', { className: 'face-resemblance', text: `${Math.round(face.person_similarity * 100)}%` }));
        }
        crop.addEventListener('click', () => showFaceDetails(face.id));
        crops.append(crop);
    });

    const years = [...new Set(faces.map(face => face.year).filter(Boolean))].sort();
    const about = buildElement('p', { className: 'decision-about',
        text: `${plural(faces.length, 'face', 'faces')} in ${plural(photos, 'photo', 'photos')}`
            + (years.length ? `, ${years.length > 1 ? `${years[0]} to ${years[years.length - 1]}` : years[0]}` : '') });

    const card = buildElement('div', { className: 'decision-card', data: { faceIds: decision.ids.join(',') } },
        [question, buildElement('div', { className: 'decision-faces' }, [referenceFigure, crops]), about]);

    // Who the faces already named say it is, when that is somebody else: Someone else starts from them.
    const other = faces.find(face => face.suggested_name && face.suggested_person_id !== d.id);
    if (other) {
        card.append(buildElement('p', { className: 'decision-other',
            text: `The faces already named say ${these === 'this face' ? 'it looks' : 'they look'} like ${suggestedLabel(other)} `
                + `(${Math.round((other.suggested_similarity || 0) * 100)}%).` }));
    }
    if (d.error && decision.ids.some(id => d.error.ids.includes(id))) {
        card.append(buildElement('p', { className: 'decision-error', text: d.error.text, attrs: { role: 'alert' } }));
    }

    card.append(buildElement('div', { className: 'decision-buttons' }, [
        decisionButton('yes', 'Yes', 'Y', `Name ${these} ${d.label}`),
        decisionButton('someone', 'Someone else', 'S', `Name ${these} as somebody else`),
        decisionButton('not', 'Not a person', 'N', `Keep ${these} out of matching (the Excluded bucket; they can be put back)`),
        decisionButton('skip', 'Skip', 'Space', 'Leave these for now'),
    ]));
    // What each answer writes. A person's Suggestions are unnamed faces on photos already tagged with them (the queue is
    // keyword-driven, tagpup.services.identify): Yes names the faces and writes no file.
    const theirPhotos = photos === 1 ? 'its photo already carries' : 'their photos already carry';
    card.append(buildElement('p', { className: 'decision-writes',
        text: `Yes names ${these} ${d.label} (${theirPhotos} ${d.label}'s tag); Someone else writes that person's keyword `
            + `into ${photos === 1 ? 'the photo' : 'the photos'}; Not a person changes no file. `
            + 'Z undoes the last decision; History keeps every one.' }));
    card.append(buildElement('p', { className: 'decision-left', attrs: { 'aria-live': 'polite' },
        text: `${left.toLocaleString()} left for ${d.label}` + (state.activeFacesTotal ? ', more after these' : '') }));
    return card;
}

/** The person who needs attention most and is not finished on this visit: the most faces waiting first. */
function nextPerson() {
    const done = state.deciding.done;
    return (state.allPeopleWithCounts || [])
        .filter(row => !isBucket(row.name) && !done.has(personKeyOf(row.name, row.person_id ?? null)))
        .sort(mostWaitingFirst)[0] || null;
}

/** The card of a person with nothing left: the skipped to go through again, more of theirs, and the next person. */
function finishedCard() {
    const d = state.deciding;
    const skipped = d.skipped.get(d.person);
    const card = buildElement('div', { className: 'decision-card decision-finished' },
        [buildElement('h3', { className: 'decision-question', text: `Done with ${d.label}` })]);
    const offer = (words, act) => {
        const button = buildElement('button', { className: 'btn btn-secondary', text: words, attrs: { type: 'button' } });
        button.addEventListener('click', act);
        return button;
    };
    if (skipped && skipped.size) {
        card.append(buildElement('p', {}, [`${plural(skipped.size, 'face', 'faces')} skipped. `,
            offer('Go through them again', () => {
                d.skipped.delete(d.person);
                paintDecisions();
            })]));
    }
    if (state.activeFacesTotal && state.activePersonName !== null) {
        card.append(buildElement('p', {}, [`More of ${d.label}'s faces wait after these. `,
            offer(`More of ${d.label}`, () => upper.selectPerson(d.name, null, false, false, d.id))]));
    }
    const next = nextPerson();
    let nextButton = null;
    if (next) {
        nextButton = buildElement('button', {
            className: 'btn btn-primary decision-next', attrs: { type: 'button' },
            text: `Next: ${next.person ? next.person.name : next.name} (${plural(next.count || 0, next.unit === 'face' ? 'face' : 'photo', next.unit === 'face' ? 'faces' : 'photos')})`,
        });
        nextButton.addEventListener('click', () => upper.selectPerson(next.name, null, false, false, next.person_id ?? null));
        card.append(nextButton);
    } else {
        card.append(buildElement('p', { text: 'Nobody else has faces waiting for a name.' }));
    }
    return { card, focus: nextButton };
}

/** The decision view drawn from the state, or the grid shown in its place. */
export function paintDecisions() {
    const d = state.deciding;
    const offered = decisionsOffered();
    const shown = offered && decisionViewOf() === 'one';
    decisionSwitch.classList.toggle('hidden', !offered);
    decisionViewOne.classList.toggle('active', shown);
    decisionViewOne.setAttribute('aria-pressed', String(shown));
    decisionViewAll.classList.toggle('active', offered && !shown);
    decisionViewAll.setAttribute('aria-pressed', String(offered && !shown));
    decisionGridCard.classList.toggle('deciding', shown);
    decisionView.classList.toggle('hidden', !shown);
    d.shown = null;
    if (!shown) return;

    if (!d.loaded) {
        decisionView.replaceChildren(buildElement('p', { className: 'decision-waiting',
            text: d.failed ? `${d.label}'s faces could not be loaded: choose them again to try once more.`
                : `Loading ${d.label}'s faces...` }));
        return;
    }
    const left = decisionsLeft();
    if (!left.length) {
        d.finished = true;
        d.done.add(d.person);
        const { card, focus } = finishedCard();
        decisionView.replaceChildren(card);
        if (focus) focus.focus();
        return;
    }
    d.finished = false;
    d.done.delete(d.person);
    d.shown = left[0];
    decisionView.replaceChildren(decisionCard(left[0], left.length));
    // The next decision's crops asked for now, so it shows at once when this one is decided.
    d.ahead = left.length > 1 ? left[1].ids.map(id => {
        const img = new Image();
        img.src = cropUrl(id);
        return img;
    }) : [];
}

/** Who Yes names: the person by the id of their node; a person chosen by a name alone (an address) is asked which. */
function decidedPerson() {
    const d = state.deciding;
    if (d.id !== null && d.id !== undefined) return Promise.resolve(state.people.ofId(d.id) || { id: d.id, name: d.name });
    return resolveTyped(d.name).then(found => (found ? found.person || found.name : null));
}

/**
 * A decision's write: the decision held (its buttons and keys) until it ends; then the next drawn, or this one again with
 * what failed. `send` resolves to the ids written, false or null when nothing was, DECLINED when a question was declined.
 * A person chosen while it was on its way is not drawn over: their own decisions are.
 */
function writeDecision(kind, decision, send) {
    const d = state.deciding;
    const person = d.person;
    state.writing.decision = kind;
    d.error = null;
    paintDecisions();
    return Promise.resolve()
        .then(send)
        .then(written => {
            if (d.person !== person || written === DECLINED) return;
            if (!written) {
                d.error = { ids: decision.ids, text: 'Not written: these faces are as they were. Try again, or Skip.' };
                return;
            }
            const still = new Set(state.activePersonFaces.map(face => face.id));
            const left = decision.ids.filter(id => still.has(id));
            decision.faces.filter(face => !still.has(face.id)).forEach(face => d.written.set(face.id, face));
            if (left.length) {
                d.error = { ids: left, text: `${plural(left.length, 'face was', 'faces were')} not written (a photo file could not be); shown again.` };
            }
        })
        .catch(err => {
            console.error('A decision was not written:', err);
            if (d.person === person) d.error = { ids: decision.ids, text: `Not written: ${err.message}` };
        })
        .finally(() => {
            state.writing.decision = false;
            paintDecisions();
        });
}

/** A decision made: Yes, Someone else, Not a person, Skip. Nothing while one is written. */
function decide(kind) {
    const d = state.deciding;
    const decision = d.shown;
    if (!decision || state.writing.decision) return;
    const ids = decision.ids.slice();
    if (kind === 'skip') {
        if (!d.skipped.has(d.person)) d.skipped.set(d.person, new Set());
        ids.forEach(id => d.skipped.get(d.person).add(id));
        d.error = null;
        paintDecisions();
        return;
    }
    const name = (who, label) => postMatchBulk(ids, who, { stay: true }).then(named => {
        if (named && named.length) offerAssignUndo(named, label, 'assign');
        return named;
    });
    if (kind === 'yes') {
        writeDecision(kind, decision, () => decidedPerson().then(who => (who ? name(who, d.label) : DECLINED)));
    } else if (kind === 'someone') {
        // The assign picker the grid's Assign Cluster asks with; a name no tag has is asked about first.
        const other = decision.faces.find(face => face.suggested_name && face.suggested_person_id !== d.id);
        const these = ids.length === 1 ? 'this face' : `these ${ids.length} faces`;
        writeDecision(kind, decision, () => askName(`Who is ${these}?`, other ? suggestedLabel(other) : '', { list: 'people-datalist' })
            .then(typed => (typed ? resolveTyped(typed) : null))
            .then(found => {
                if (!found) return DECLINED;
                if (found.person) return name(found.person, found.person.name);
                return askYes(`"${found.name}" is not currently in the database. Do you want to create a new person tag and name ${these} as them?`,
                    { yes: 'Create' }).then(yes => (yes ? name(found.name, found.name) : DECLINED));
            }));
    } else if (kind === 'not') {
        // No reason asked: the server gives an exclusion with none its default, not a person (tagpup.services.faces.exclude).
        writeDecision(kind, decision, () => postExcludeBulk(ids, '').then(done => {
            if (done && done.length) offerAssignUndo(done, null, 'ignore');
            return done;
        }));
    }
}

/** The keys of a decision: Y, S, N, Space or Right for Skip, Z for Undo. Not while a field has them, nor while a dialog, the
 * enlarged photo or a menu is over the decision (dialog.js somethingOver). */
function decisionKey(e) {
    if (!decisionsShown() || faceMatchingContent.classList.contains('hidden') || somethingOver()) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const focused = document.activeElement;
    if (focused && (['INPUT', 'TEXTAREA', 'SELECT'].includes(focused.tagName) || focused.isContentEditable)) return;
    if (e.target && e.target.closest && e.target.closest('[role="tab"]')) return;
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    const action = { y: 'yes', s: 'someone', n: 'not', ' ': 'skip', ArrowRight: 'skip', z: 'undo' }[key];
    if (!action || (action !== 'undo' && !state.deciding.shown)) return;
    e.preventDefault();
    // A key held down is one decision, not one for each repeat.
    if (e.repeat) return;
    if (action !== 'undo') {
        decide(action);
    } else if (!state.writing.decision && !undoTheLastChange()) {
        state.deciding.error = null;
        const said = decisionView.querySelector('.decision-left');
        if (said) said.textContent = 'Nothing to undo here: History keeps every change.';
    }
}

// Its listeners, which main.js adds once the page has loaded.
export function wireDecisions() {
    decisionViewOne.addEventListener('click', () => chooseDecisionView('one'));
    decisionViewAll.addEventListener('click', () => chooseDecisionView('all'));
    decisionView.addEventListener('click', e => {
        const button = e.target.closest('[data-decision]');
        if (button && !button.disabled) decide(button.dataset.decision);
    });
    document.addEventListener('keydown', decisionKey);
}
