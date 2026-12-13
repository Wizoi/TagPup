// What every feature uses: the address bar, the names the library knows.
import { api } from './common/api.js';
import { choosePerson } from './common/person-choice.js';
import { PeopleDirectory, personTitle, sortedTags } from './common/vocabulary.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { showMatchedToggle } from './elements.js';
import { listsPeople, paintTabs } from './tabs.js';
import { isBucket } from './rules.js';

/**
 * What naming a face does to its photo, said where a name is given (the selection bar, a face's Match): the person's tag is
 * written into the file (tagpup/services/face_people.py), and unnaming, moving or excluding the face takes it off unless
 * another face of the photo is that person. Undone from History.
 */
export const NAMING_WRITES_THE_FILE = "Naming a face writes the person's tag into the photo file; "
    + 'taking the name off (Unmatch, Exclude, or naming someone else) removes it, '
    + 'unless another face in the photo is that person. Undo in History.';

/**
 * What naming does in a person's Suggestions grid: its faces are unnamed faces on photos already tagged with the person (the
 * queue is keyword-driven, tagpup.services.identify), so naming one as them writes no file; naming someone else writes theirs.
 */
export const NAMING_IN_THEIR_PHOTOS = "These faces' photos already carry this person's tag: naming a face as them writes "
    + "nothing into the file; naming someone else writes that person's tag into the photo file. Undo in History.";

/** The selection bar's note on what a name writes: NAMING_IN_THEIR_PHOTOS in a person's Suggestions grid, else NAMING_WRITES_THE_FILE. */
export function namingNote() {
    return state.mode === 'unmatched-faces' && state.activePersonName && !isBucket(state.activePersonName)
        ? NAMING_IN_THEIR_PHOTOS : NAMING_WRITES_THE_FILE;
}

/** "left / total" with its sentence, the faces still to name over the faces named or not (an excluded face is neither). */
function figure(el, left, total) {
    el.textContent = `${left} / ${total}`;
    el.title = `${left} of ${total} face${total === 1 ? '' : 's'} left to name`;
}

/**
 * Folder Matches' figures, one painter for each: a photo's (`photo.figureEl`) and its folder's (`group.countEl`), from the
 * counts the list was sent and each write since keeps (the list itself, a face named in the strip, Re-examine).
 */
export function paintPhotoCount(photo) {
    if (photo.figureEl) figure(photo.figureEl, photo.unmatched_count, photo.unmatched_count + (photo.matched_count || 0));
}

/**
 * A folder's pill: its faces left to name. Not over a total: the list holds a folder's finished photos only while Show
 * matched is on, so a sum of its photos' faces said 125 / 197 with it off and 125 / 507 with it on, for one folder.
 */
export function paintFolderCount(group) {
    if (!group || !group.countEl) return;
    const left = group.photos.reduce((sum, p) => sum + p.unmatched_count, 0);
    group.countEl.textContent = `${left} left`;
    group.countEl.title = `${left} face${left === 1 ? '' : 's'} in this folder left to name`;
}

// ------------------------------------------------------------------ paths --
// Every photo and folder path the server sends is already in one spelling -- the
// native absolute path, exactly as the database holds it -- so server paths can
// be compared with `===` and are never rewritten here. pathKey and samePath
// (web/common/paths.js) are for paths from anywhere else: the ?photo= in the URL,
// or what the native Browse dialog returned (forward slashes). tests/frontend/
// path-helpers.test.mjs fails on a separator conversion anywhere else.

export function updateURLParams() {
    const params = new URLSearchParams(window.location.search);
    params.set('mode', state.mode);
    const mode = state.mode;
    if (listsPeople(mode)) {
        if (state.activePersonName) {
            params.set('person', state.activePersonName);
        } else {
            params.delete('person');
        }
        if (state.activePersonName && state.activePersonId !== null) {
            params.set('person_id', String(state.activePersonId));
        } else {
            params.delete('person_id');
        }
        params.delete('photo');
        params.delete('show_matched');
    } else {
        if (state.activePhotoPath) {
            params.set('photo', state.activePhotoPath);
        } else {
            params.delete('photo');
        }
        params.delete('person');
        if (showMatchedToggle && showMatchedToggle.checked) {
            params.set('show_matched', 'true');
        } else {
            params.delete('show_matched');
        }
    }
    window.history.replaceState({}, '', `${window.location.pathname}?${params.toString()}`);
    // The tab chosen is the address's view: it is marked as the address changes (tabs.js).
    paintTabs();
}

// ------------------------------------------------------------ the sidebar's groups --
// A year or folder of Folder Matches, opened or closed: its list shown, the chevron, and
// what its toggle button tells the keyboard (aria-expanded). Every place that opens a
// group comes here: the header's click, the search, and the photo the page selects.
export function showGroup(header, content, open) {
    content.style.display = open ? 'block' : 'none';
    const chevron = header.querySelector('.chevron-icon');
    if (chevron) chevron.textContent = open ? '\u25BE' : '\u25B8';
    const toggle = header.querySelector('.tree-toggle');
    if (toggle) toggle.setAttribute('aria-expanded', String(open));
}

// The people with a tag, by id: everyone, hidden from autocomplete or not -- who a typed name is and the label of each
// (identity by id) -- and, read apart, those not hidden: what is offered while typing.
export function fetchKnownPeople() {
    const read = (url) => api.fetch(url).then(res => (res.ok ? res.json() : []));
    read('/api/people?include_hidden=1')
        .then(data => { state.people = new PeopleDirectory(data); })
        .catch(err => console.error('Error fetching the people:', err));
    read('/api/people')
        .then(data => {
            state.offeredPeople = new PeopleDirectory(data);
            updatePeopleDatalist();
        })
        .catch(err => console.error('Error fetching the people offered:', err));
}

/**
 * Who typed text means: the person (their id with them), after asking which when two people have the name, or a name no tag has.
 * Resolves to {person}, or {name} -- a new person: every person has a tag, the hidden ones too -- or null when nothing was typed
 * or the question was declined.
 */
export function resolveTyped(text, title = 'Which person?') {
    const found = state.people.match(text);
    if (found.kind === 'person') return Promise.resolve({ person: found.person });
    if (found.kind === 'new') {
        return Promise.resolve({ name: found.name });
    }
    if (found.kind === 'choose') {
        return choosePerson(found.people, {
            title, about: `${found.people.length} people are called ${found.people[0].name}.`,
        }).then(person => (person ? { person } : null));
    }
    return Promise.resolve(null);
}

/**
 * A write refused with 404 says the person it named is gone (merged or deleted in another window; identity by id never makes
 * anyone of a stale id): what this page holds of the people is out of date, so it reads the lists again. The refusal's own words
 * are the caller's to show.
 */
export function personGone(status) {
    if (status !== 404) return;
    fetchKnownPeople();
    if (upper.fetchPeopleWithCounts) upper.fetchPeopleWithCounts(true, true);
}

/**
 * What identifies a person in the list: the id of their node (two people called alike are two rows), else the name of a bucket
 * such as Unknown Faces. Never the label, which is only what is shown.
 */
export function personKeyOf(name, personId) {
    return personId !== null && personId !== undefined ? `id:${personId}` : String(name);
}

/** The name of the person a list row names (its nested `person`, else the id looked up, else the name). */
export function labelOfPerson(name, personId = null, person = null) {
    const found = person || (personId !== null && personId !== undefined ? state.people.ofId(personId) : null);
    return found ? found.name : String(name ?? '');
}

/** The person a face's suggestion names, as a request names them: {id, name} (the id when the server sent it). */
export function suggestedWho(face) {
    const id = face.suggested_person_id !== undefined ? face.suggested_person_id : null;
    const known = id !== null ? state.people.ofId(id) : null;
    return known || { id, name: face.suggested_name };
}

/** What shows for a face's suggested person: their name. */
export function suggestedLabel(face) {
    return labelOfPerson(face.suggested_name, face.suggested_person_id !== undefined ? face.suggested_person_id : null);
}

/** The hover text for the same: the full tag. */
export function titleOfPerson(name, personId = null, person = null) {
    const found = person || (personId !== null && personId !== undefined ? state.people.ofId(personId) : null);
    return found ? personTitle(found) : String(name ?? '');
}

// Update global datalist elements with known people: a name (two people who share it are one entry: typing it asks which).
function updatePeopleDatalist() {
    const datalist = document.getElementById('people-datalist');
    if (!datalist) return;
    datalist.innerHTML = '';
    const offered = new Map();
    // A person is offered by their name, with their tag as the hover; one hidden from autocomplete is not offered.
    for (const person of state.offeredPeople.all()) offered.set(person.name, person);
    sortedTags(offered.keys()).forEach(text => {
        const option = document.createElement('option');
        option.value = text;
        const person = offered.get(text);
        if (person) option.title = personTitle(person);
        datalist.appendChild(option);
    });
}
