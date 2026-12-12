// A photo's details and the strip of its faces.
import { icon, withIcon } from './common/icons.js';
import { api } from './common/api.js';
import { photoFileUrl } from './common/file-addresses.js';
import { attachPersonFaces } from './common/person-faces.js';
import { buildElement, replaceContent } from './common/dom.js';
import { samePath } from './common/paths.js';
import {
    nameProblem, personFields, personLabelOf, personTitle, personTitleOf, sameRecord, samePerson, sortedTags,
} from './common/vocabulary.js';
import { state } from './state.js';
import { emptyState, panelContent, photoList } from './elements.js';
import { UNKNOWN_YEAR } from './rules.js';
import { askYes, holdWhileAsked, tellOwner } from './common/dialog.js';
import { NAMING_WRITES_THE_FILE, personGone, resolveTyped, showGroup, updateURLParams } from './shared.js';
import { openNewPersonModal } from './new-person.js';

const mainImage = document.getElementById('main-image');
const detailPath = document.getElementById('detail-path');
const detailFilename = document.getElementById('detail-filename');
const detailTitle = document.getElementById('detail-title');
const detailTags = document.getElementById('detail-tags');
const detailYear = document.getElementById('detail-year');
const facesGrid = document.getElementById('faces-grid');
const btnAutomatchAll = document.getElementById('btn-automatch-all');
const btnUnmatchAll = document.getElementById('btn-unmatch-all');

// Select a photo and load details
export function selectPhoto(path, element) {
    // Remove active class from all items and add to clicked
    const items = photoList.getElementsByClassName('photo-item');
    Array.from(items).forEach(item => item.classList.remove('active'));
    
    let activeEl = element;
    if (!activeEl) {
        // Find the item matching path in list
        activeEl = Array.from(items).find(item => item.photo && samePath(item.photo.path, path));
    }
    if (activeEl) {
        activeEl.classList.add('active');
        
        // Traverse up to expand year/folder content containers if collapsed
        let parent = activeEl.parentElement;
        while (parent && parent !== photoList) {
            if (parent.classList.contains('folder-content') || parent.classList.contains('year-content')) {
                showGroup(parent.previousElementSibling, parent, true);
            }
            parent = parent.parentElement;
        }
    }

    state.activePhotoPath = path;
    updateURLParams();
    
    // Abort any ongoing details fetches
    if (state.detailsAbortController) {
        state.detailsAbortController.abort();
        // A grid load cancelled here is no longer on its way, so the sidebar
        // must be free to ask for it again.
        state.loadingPersonName = null;
    }
    state.detailsAbortController = new AbortController();

    // Show loading state or request
    api.fetch(`/api/photo-details?path=${encodeURIComponent(path)}`, { signal: state.detailsAbortController.signal })
        .then(res => {
            if (!res.ok) throw new Error('Failed to load details');
            return res.json();
        })
        .then(details => {
            renderPhotoDetails(details);
        })
        .catch(err => {
            if (err.name === 'AbortError') return;
            console.error('Error loading photo details:', err);
            tellOwner('Error loading photo details');
        });
}

// Render photo details inside main panel
function renderPhotoDetails(details) {
    state.currentPhotoDetails = details;
    // Update inline badge count on the sidebar list item (if present)
    const items = photoList.getElementsByClassName('photo-item');
    const activeEl = Array.from(items).find(item => item.photo && samePath(item.photo.path, details.path));
    if (activeEl && activeEl.photo) {
        // Count unmatched and matched faces in details.faces. An excluded face is neither,
        // as in the list's counts: counting it here put it back in the badge, and
        // Re-examine then added it to the matched one (docs/findings.md, #655).
        const unmatchedCount = (details.faces || []).filter(f => !f.name && !f.excluded).length;
        const matchedCount = (details.faces || []).filter(f => f.name).length;
        activeEl.photo.unmatched_count = unmatchedCount;
        activeEl.photo.matched_count = matchedCount;
        if (activeEl.photo.badgeEl) {
            activeEl.photo.badgeEl.textContent = `${unmatchedCount} unmatched`;
        }
        if (activeEl.photo.badgeMatchedEl) {
            activeEl.photo.badgeMatchedEl.textContent = `${matchedCount} matched`;
        }
    }

    // Switch views
    emptyState.classList.add('hidden');
    panelContent.classList.remove('hidden');

    // Main original image (loaded as optimized preview size to speed up UI)
    mainImage.src = photoFileUrl(details, 1024, { stored: true });
    mainImage.alt = details.filename;

    // Metadata details
    detailPath.textContent = details.path;
    detailFilename.textContent = details.filename;
    if (detailYear) {
        detailYear.textContent = details.year || UNKNOWN_YEAR;
    }
    detailTitle.textContent = details.caption || 'No description available';

    // Tag pills
    detailTags.innerHTML = '';
    
    // People pills
    const peopleList = details.people || [];
    const tagsList = details.tags || [];
    // A keyword that is a person's path is that person, whoever else is called alike: shown by label (identity by id), so two
    // people called Sam are two pills. The names the photo lists that no such keyword accounts for are shown as names.
    const taggedPeople = tagsList.map(tag => ({ tag, person: state.people.ofTag(tag) })).filter(each => each.person);
    const unaccounted = peopleList.slice();
    taggedPeople.forEach(({ person }) => {
        const at = unaccounted.findIndex(name => samePerson(name, person.name));
        if (at !== -1) unaccounted.splice(at, 1);
    });
    const personPills = [
        ...taggedPeople.map(({ person }) => ({ text: person.name, title: personTitle(person) })),
        ...unaccounted.map(name => ({ text: name, title: name })),
    ];
    sortedTags(personPills, each => each.text).forEach(each => {
        const pill = document.createElement('span');
        pill.className = 'tag-pill people-tag';
        withIcon(pill, 'person', each.text);
        pill.title = each.title;
        detailTags.appendChild(pill);
    });

    // Category / Keyword tags
    sortedTags(tagsList).forEach(tag => {
        // A keyword that names somebody already shown as a person is not repeated.
        if (taggedPeople.some(each => each.tag === tag) || peopleList.some(p => samePerson(p, tag))) {
            return;
        }
        const pill = document.createElement('span');
        pill.className = 'tag-pill';
        pill.textContent = tag;
        detailTags.appendChild(pill);
    });

    if (peopleList.length === 0 && tagsList.length === 0) {
        const emptyTags = document.createElement('span');
        emptyTags.style.color = 'var(--text-secondary)';
        emptyTags.style.fontSize = '13px';
        emptyTags.textContent = 'No tags present';
        detailTags.appendChild(emptyTags);
    }

    // Render detected faces
    facesGrid.innerHTML = '';
    const faces = details.faces || [];

    // Sort faces: matched faces first, then sorted by max correlation (similarity) to known faces descending
    faces.sort((a, b) => {
        const aMatched = a.name ? 1 : 0;
        const bMatched = b.name ? 1 : 0;
        if (aMatched !== bMatched) {
            return bMatched - aMatched;
        }
        return (b.max_similarity || 0) - (a.max_similarity || 0);
    });

    faces.forEach(face => {
        const card = document.createElement('div');
        card.className = 'face-card';

        const header = document.createElement('div');
        header.className = 'face-card-header';

        const cropContainer = document.createElement('div');
        cropContainer.className = 'face-crop-container';

        const cropImg = document.createElement('img');
        cropImg.src = api.image(`/api/face-crop?id=${face.id}`);
        cropImg.alt = face.name ? personLabelOf(face) : 'Unmatched Face';
        cropContainer.appendChild(cropImg);

        const info = document.createElement('div');
        info.className = 'face-info';

        const name = document.createElement('span');
        name.className = 'face-name';
        name.textContent = face.name ? personLabelOf(face) : 'Unmatched';
        if (face.name) name.title = personTitleOf(face);

        const status = document.createElement('span');
        if (face.name) {
            status.className = 'face-status resolved';
            status.textContent = 'Resolved';
        } else {
            status.className = 'face-status unknown';
            status.textContent = 'Unmatched';
        }

        // The face's id and box are for a question about the data, not for naming: behind a small "details".
        const ids = document.createElement('details');
        ids.className = 'face-ids';
        const idsSummary = document.createElement('summary');
        idsSummary.textContent = 'details';
        const label = document.createElement('span');
        label.className = 'face-label';
        label.textContent = `Face ID: ${face.id}`;
        const coords = document.createElement('span');
        coords.className = 'face-coords';
        coords.textContent = `Coords: [${face.box.join(', ')}]`;
        ids.append(idsSummary, label, coords);

        info.appendChild(name);
        info.appendChild(status);

        header.appendChild(cropContainer);
        header.appendChild(info);
        card.appendChild(header);
        // The keyboard's way in: Tab reaches the header, and Enter or Space opens the face's
        // panel as a click on the card does. The panel's field and buttons are stops after it.
        header.tabIndex = 0;
        header.setAttribute('role', 'button');
        header.addEventListener('keydown', (e) => {
            if (e.key !== 'Enter' && e.key !== ' ') return;
            e.preventDefault();   // Space would scroll the panel
            card.click();
        });

        // Edit Panel (initially hidden)
        const editPanel = document.createElement('div');
        editPanel.className = 'face-edit-panel hidden';
        
        // Stop click events inside the edit panel from bubbling to card
        editPanel.addEventListener('click', (e) => {
            e.stopPropagation();
        });

        // Group 1: Suggestions list (top 5 matches)
        const suggestionsGroup = document.createElement('div');
        suggestionsGroup.className = 'face-edit-group';
        
        const suggestionsTitle = document.createElement('span');
        suggestionsTitle.className = 'face-edit-title';
        suggestionsTitle.textContent = 'Suggestions';
        suggestionsGroup.appendChild(suggestionsTitle);

        const suggestionsList = document.createElement('div');
        suggestionsList.className = 'suggestions-list';
        suggestionsGroup.appendChild(suggestionsList);
        editPanel.appendChild(suggestionsGroup);

        // Group 2: Match input selector
        const matchGroup = document.createElement('div');
        matchGroup.className = 'face-edit-group';

        const matchTitle = document.createElement('span');
        matchTitle.className = 'face-edit-title';
        matchTitle.textContent = 'Match to Person';
        matchGroup.appendChild(matchTitle);

        const customGroup = document.createElement('div');
        customGroup.className = 'custom-match-group';

        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'custom-match-input';
        input.placeholder = 'Search or enter name...';
        input.setAttribute('list', 'people-datalist');
        customGroup.appendChild(input);

        const btnMatch = document.createElement('button');
        btnMatch.className = 'btn btn-primary';
        btnMatch.textContent = 'Match';
        customGroup.appendChild(btnMatch);

        const btnNewPersonUnmatched = document.createElement('button');
        btnNewPersonUnmatched.className = 'btn btn-secondary';
        btnNewPersonUnmatched.append(icon('person-add'));
        btnNewPersonUnmatched.title = 'Create new person profile';
        btnNewPersonUnmatched.style.padding = '6px 10px';
        btnNewPersonUnmatched.addEventListener('click', (e) => {
            e.stopPropagation();
            state.selectedFaceIds = [face.id];
            openNewPersonModal(face.id);
        });
        customGroup.appendChild(btnNewPersonUnmatched);

        matchGroup.appendChild(customGroup);

        const valError = document.createElement('div');
        valError.className = 'validation-error hidden';
        matchGroup.appendChild(valError);
        const writesNote = document.createElement('p');
        writesNote.className = 'writes-note';
        writesNote.textContent = NAMING_WRITES_THE_FILE;
        matchGroup.appendChild(writesNote);
        editPanel.appendChild(matchGroup);

        // Group 3: Action buttons (Unmatch / Cancel)
        const actionsBar = document.createElement('div');
        actionsBar.className = 'edit-actions-bar';

        if (face.name) {
            const btnUnmatch = document.createElement('button');
            btnUnmatch.className = 'btn btn-danger';
            btnUnmatch.textContent = 'Unmatch Face';
            btnUnmatch.addEventListener('click', (e) => {
                e.stopPropagation();
                postUnmatch(face.id);
            });
            actionsBar.appendChild(btnUnmatch);
        }

        const btnCancel = document.createElement('button');
        btnCancel.className = 'btn btn-secondary';
        btnCancel.textContent = 'Cancel';
        btnCancel.addEventListener('click', (e) => {
            e.stopPropagation();
            deselectAllFaceCards();
        });
        actionsBar.appendChild(btnCancel);
        editPanel.appendChild(actionsBar);

        card.appendChild(editPanel);
        // Last: the header is the face's stop and its panel follows it; the details are asked for after.
        card.appendChild(ids);

        // Click card selection handler
        card.addEventListener('click', (e) => {
            if (card.classList.contains('selected')) {
                return;
            }
            
            deselectAllFaceCards();
            card.classList.add('selected');
            editPanel.classList.remove('hidden');
            
            input.value = '';
            valError.classList.add('hidden');
            valError.textContent = '';

            // Fetch matches
            replaceContent(suggestionsList, buildElement('span', {
                style: 'font-size:11px;color:var(--text-secondary);font-style:italic;', text: 'Loading matches...',
            }));
            api.fetch(`/api/face-matches?id=${face.id}`)
                .then(res => api.answered(res, 'Failed to load matches'))
                .then(matches => {
                    suggestionsList.innerHTML = '';
                    if (!matches || matches.length === 0) {
                        const noSugg = document.createElement('span');
                        noSugg.className = 'no-suggestions';
                        noSugg.textContent = 'No visual matches found';
                        suggestionsList.appendChild(noSugg);
                    } else {
                        matches.forEach(item => {
                            // A person is named by the id of their node (item.person): two people called alike are two pills.
                            const who = typeof item === 'string' ? item : (item.person && item.person.id !== null ? item.person : item.name);
                            const pill = document.createElement('button');
                            pill.className = 'suggestion-pill';
                            pill.textContent = typeof item === 'string' ? item : personLabelOf(item);
                            pill.title = typeof item === 'string' ? item : personTitleOf(item);
                            attachPersonFaces(pill, who);
                            pill.addEventListener('click', (e) => {
                                e.stopPropagation();
                                holdWhileAsked(pill, () => postMatch(face.id, who));
                            });
                            suggestionsList.appendChild(pill);
                        });
                    }
                })
                .catch(err => {
                    console.error('Error fetching face matches:', err);
                    replaceContent(suggestionsList, buildElement('span', {
                        style: 'font-size:11px;color:var(--danger);', text: err && err.said ? err.message : 'Failed to load',
                    }));
                });
        });

        // Match button handler
        btnMatch.addEventListener('click', (e) => {
            e.stopPropagation();
            const nameVal = input.value.trim();
            if (!nameVal) {
                valError.textContent = 'Please enter a name.';
                valError.classList.remove('hidden');
                return;
            }
            // Who the text is: a person (after asking which when two have the name), or a name nobody has.
            holdWhileAsked(btnMatch, () => resolveTyped(nameVal).then(found => {
                if (!found) return null;
                const asked = found.person ? Promise.resolve(true)
                    : askYes(`"${found.name}" is not currently in the database. Do you want to create a new person tag with this name?`, { yes: 'Create' });
                return asked.then((yes) => {
                    if (!yes) return;
                    valError.classList.add('hidden');
                    return postMatch(face.id, found.person || found.name);
                });
            }));
        });

        // Input enter key handler
        input.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                btnMatch.click();
            }
        });

        facesGrid.appendChild(card);
    });

    if (faces.length === 0) {
        const noFaces = document.createElement('div');
        noFaces.style.gridColumn = '1 / -1';
        noFaces.style.textAlign = 'center';
        noFaces.style.padding = '20px';
        noFaces.style.color = 'var(--text-secondary)';
        noFaces.textContent = 'No faces detected for this photo in the index.';
        facesGrid.appendChild(noFaces);
    }
}

// Deselect all face cards and hide their edit panels
function deselectAllFaceCards() {
    const cards = facesGrid.getElementsByClassName('face-card');
    Array.from(cards).forEach(card => {
        card.classList.remove('selected');
        const panel = card.querySelector('.face-edit-panel');
        if (panel) {
            panel.classList.add('hidden');
        }
    });
}

/**
 * Say why a write of a face was refused, in the server's own words: a name is also the person on the photo (#861), so a refusal
 * can be about the photo's file ("was not added to the photo, so the face is not named: ...").
 */
async function whyRefused(res, fallback) {
    try {
        const body = await res.json();
        return (body && (body.error || body.message)) || fallback;
    } catch (error) {
        return fallback;
    }
}

// POST face match update
// `who` is a person ({id, name, ...}: named by the id of their node) or a name no tag has.
function postMatch(faceId, who) {
    const personName = typeof who === 'string' ? who : who.name;
    const problem = nameProblem(personName);
    if (problem) {
        tellOwner(problem);
        return;
    }
    // Client-side conflict check to prevent second match in same photo: the same PERSON, by id (two people may be called alike).
    if (state.currentPhotoDetails && state.currentPhotoDetails.faces) {
        const alreadyMatched = state.currentPhotoDetails.faces.some(f => f.id !== faceId && f.name
            && typeof who !== 'string' && sameRecord(f.person, who));
        if (alreadyMatched) {
            tellOwner(`Cannot match: "${personLabelOf(typeof who === 'string' ? { name: who } : { person: who })}" is already tagged on another face in this photo.`);
            return;
        }
    }

    return api.fetch('/api/face/match', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ face_id: faceId, ...personFields(who) })
    })
    .then(async res => {
        if (!res.ok) {
            let errMsg = 'Match operation failed';
            try {
                const errData = await res.json();
                if (errData && errData.error) errMsg = errData.error;
            } catch(e) {}
            const failure = new Error(errMsg);
            failure.status = res.status;
            throw failure;
        }
        return res.json();
    })
    .then(data => {
        if (data.success) {
            // Refresh photo details
            if (state.activePhotoPath) {
                selectPhoto(state.activePhotoPath);
            }
        } else {
            tellOwner('Failed to match face');
        }
    })
    .catch(err => {
        console.error('Error matching face:', err);
        tellOwner('Error matching face: ' + err.message);
        personGone(err.status);
    });
}

// POST face unmatch update
function postUnmatch(faceId) {
    api.fetch('/api/face/unmatch', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ face_id: faceId })
    })
    .then(async res => {
        if (!res.ok) throw new Error(await whyRefused(res, 'Unmatch operation failed'));
        return res.json();
    })
    .then(data => {
        if (data.success) {
            // Refresh photo details
            if (state.activePhotoPath) {
                selectPhoto(state.activePhotoPath);
            }
            // The person comes off the photo with the name; when that could not be done the face is unnamed all the same.
            if (data.warning) tellOwner(data.warning);
        } else {
            tellOwner('Failed to unmatch face');
        }
    })
    .catch(err => {
        console.error('Error unmatching face:', err);
        tellOwner('Error unmatching face: ' + err.message);
    });
}

// POST automatch all faces for active photo
function postAutoMatchAll(photoPath) {
    btnAutomatchAll.disabled = true;
    const original = [...btnAutomatchAll.childNodes];
    btnAutomatchAll.textContent = 'AutoMatching...';

    api.fetch('/api/photo/automatch', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ photo_path: photoPath })
    })
    .then(async res => {
        if (!res.ok) throw new Error(await whyRefused(res, 'AutoMatch operation failed'));
        return res.json();
    })
    .then(data => {
        if (data.success) {
            selectPhoto(photoPath);
        } else {
            tellOwner('Failed to AutoMatch faces.');
        }
    })
    .catch(err => {
        console.error('Error during AutoMatch:', err);
        tellOwner('Error during AutoMatch: ' + err.message);
    })
    .finally(() => {
        btnAutomatchAll.disabled = false;
        btnAutomatchAll.replaceChildren(...original);
    });
}

// POST unmatch all faces for active photo
function postUnmatchAll(photoPath) {
    btnUnmatchAll.disabled = true;
    const original = [...btnUnmatchAll.childNodes];
    btnUnmatchAll.textContent = 'Unmatching...';

    return api.fetch('/api/photo/unmatch-all', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ photo_path: photoPath })
    })
    .then(async res => {
        if (!res.ok) throw new Error(await whyRefused(res, 'Unmatch-all operation failed'));
        return res.json();
    })
    .then(data => {
        if (data.success) {
            selectPhoto(photoPath);
            if (data.warning) tellOwner(data.warning);
        } else {
            tellOwner('Failed to unmatch all faces.');
        }
    })
    .catch(err => {
        console.error('Error unmatching all faces:', err);
        tellOwner('Error unmatching all faces: ' + err.message);
    })
    .finally(() => {
        btnUnmatchAll.disabled = false;
        btnUnmatchAll.replaceChildren(...original);
    });
}

// Its listeners, which main.js adds once the page has loaded.
export function wireFacesStrip() {
    if (btnAutomatchAll) {
        btnAutomatchAll.addEventListener('click', () => {
            if (!state.activePhotoPath) return;
            postAutoMatchAll(state.activePhotoPath);
        });
    }
    if (btnUnmatchAll) {
        btnUnmatchAll.addEventListener('click', () => {
            if (!state.activePhotoPath) return;
            const path = state.activePhotoPath;   // the photo the question is about
            holdWhileAsked(btnUnmatchAll, () => askYes('Are you sure you want to unmatch all faces in this photo?', { yes: 'Unmatch all' })
                .then((yes) => (yes ? postUnmatchAll(path) : null)));
        });
    }
}
