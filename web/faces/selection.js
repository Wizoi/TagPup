// Selecting faces in the Identify grid, and the selected face's details.
import { withIcon } from './common/icons.js';
import { api } from './common/api.js';
import { photoFileUrl } from './common/file-addresses.js';
import { attachPersonFaces } from './common/person-faces.js';
import { personLabelOf, personTitleOf, sortedTags } from './common/vocabulary.js';
import { buildElement, replaceContent } from './common/dom.js';
import { boxInContainedImage } from './common/image-zoom.js';
import { dialogOpen } from './common/dialog.js';
import { state } from './state.js';
import {
    btnExcludeSelected, btnNewPerson, btnReassignSelected, btnRestoreSelected,
    btnUnmatchSelected, inputReassignName, matchingFacesGrid,
} from './elements.js';
import { BUCKET } from './rules.js';
import { namingNote } from './shared.js';

const selectionBar = document.getElementById('selection-bar');
const moreActionsWrap = document.getElementById('more-actions-wrap');
const btnMoreActions = document.getElementById('btn-more-actions');
const moreActions = document.getElementById('more-actions');

/** A line the details sidebar shows while it loads, or in place of what it has none of. */
function detailNote(text, style = 'font-size:11px;color:var(--text-secondary);font-style:italic;', tag = 'span') {
    return buildElement(tag, { style, text });
}

// Face Matching Details Sidebar DOM Elements
const matchingDetailsSidebar = document.getElementById('matching-details-sidebar');
const matchingDetailImg = document.getElementById('matching-detail-img');
const matchingDetailBoundingBoxOverlay = document.getElementById('matching-detail-bounding-box-overlay');
const matchingDetailId = document.getElementById('matching-detail-id');
const matchingDetailConfidence = document.getElementById('matching-detail-confidence');
const matchingDetailBox = document.getElementById('matching-detail-box');
const matchingDetailPath = document.getElementById('matching-detail-path');
const matchingDetailTags = document.getElementById('matching-detail-tags');
const matchingDetailPeople = document.getElementById('matching-detail-people');
const matchingDetailDiagnostics = document.getElementById('matching-detail-diagnostics');

const matchingDetailCrop = document.getElementById('matching-detail-crop');
const matchingDetailCropSize = document.getElementById('matching-detail-crop-size');

const btnMatchingSelectAll = document.getElementById('btn-matching-select-all');

/**
 * Box the face on the pane's picture. The box is in the stored pixels of the full file; the
 * picture is a 512 px copy, whose own size says nothing about them (dividing by it put the box
 * outside the picture for 97.7% of faces, and its shadow dimmed everything: #787). So the box
 * waits for the file's size, which the photo's details carry, and for the picture; with no size
 * it is not drawn. The arithmetic is the zoom's (boxInContainedImage).
 */
function placePaneBox(face) {
    const overlay = matchingDetailBoundingBoxOverlay;
    overlay.style.width = '0';
    overlay.style.height = '0';
    const size = state.detailPhotoSize;
    if (!size || state.detailFace !== face) return;
    if (!matchingDetailImg.complete || !matchingDetailImg.naturalWidth) return;
    const placed = boxInContainedImage(
        { width: size[0], height: size[1] },
        { width: matchingDetailImg.clientWidth, height: matchingDetailImg.clientHeight },
        face.box);
    if (!placed) return;
    overlay.style.left = `${matchingDetailImg.offsetLeft + placed.left}px`;
    overlay.style.top = `${matchingDetailImg.offsetTop + placed.top}px`;
    overlay.style.width = `${placed.width}px`;
    overlay.style.height = `${placed.height}px`;
}

// Populate matching details sidebar
/** The photo a face is on, as photoFileUrl names it: by its row's id, with its path for a face that has none. */
export function photoOf(face) {
    return { id: face.photo_id, path: face.photo_path, mtime: face.mtime };
}

export function showFaceDetails(faceId) {
    if (state.sidebarDetailAbortController) {
        state.sidebarDetailAbortController.abort();
    }
    state.sidebarDetailAbortController = new AbortController();
    const signal = state.sidebarDetailAbortController.signal;

    const face = state.activePersonFaces.find(f => f.id === faceId);
    if (!face) return;

    state.detailFace = face;
    state.detailPhotoSize = null;
    matchingDetailsSidebar.classList.remove('collapsed');

    matchingDetailId.textContent = face.id;
    const confidence = face.prob !== null && face.prob !== undefined ? (face.prob * 100).toFixed(1) + '%' : 'N/A';
    matchingDetailConfidence.textContent = confidence;
    matchingDetailBox.textContent = `[${face.box.join(', ')}]`;
    matchingDetailPath.textContent = face.photo_path;

    // Reset overlay
    matchingDetailBoundingBoxOverlay.style.left = '0';
    matchingDetailBoundingBoxOverlay.style.top = '0';
    matchingDetailBoundingBoxOverlay.style.width = '0';
    matchingDetailBoundingBoxOverlay.style.height = '0';

    // The crop itself: what the matcher compares, and what you are being asked
    // to recognise. The panel promised it in its title and never showed it.
    if (matchingDetailCrop) {
        matchingDetailCrop.src = api.image(`/api/face-crop?id=${face.id}`);
    }
    if (matchingDetailCropSize && face.box && face.box.length === 4) {
        const w = Math.round(face.box[2] - face.box[0]);
        const h = Math.round(face.box[3] - face.box[1]);
        // A crop far below the detector's working size is worth seeing before
        // you trust a match made from it.
        matchingDetailCropSize.textContent = `${w} x ${h} px`;
        matchingDetailCropSize.classList.toggle('is-small', Math.min(w, h) < 40);
        matchingDetailCropSize.title = Math.min(w, h) < 40
            ? 'Small crops carry less to match on; treat a suggestion from one with care.'
            : '';
    }

    // Prepare image onload
    matchingDetailImg.onload = () => placePaneBox(face);

    // Load original preview: by the photo's id, as the remote door asks (a path is this PC's browser's alone, #4293)
    matchingDetailImg.src = photoFileUrl(photoOf(face), 512, { stored: true });
    // A cached image can already be complete, in which case the load event never
    // arrives and the box stays zero-sized -- with its 9999px shadow dimming the
    // whole preview behind it. Position it directly when there is nothing to wait for.
    if (matchingDetailImg.complete && matchingDetailImg.naturalWidth > 0) {
        matchingDetailImg.onload();
    }

    // Loading placeholders
    replaceContent(matchingDetailTags, detailNote('Loading tags...'));
    replaceContent(matchingDetailPeople, detailNote('Loading people...'));
    replaceContent(matchingDetailDiagnostics, detailNote('Loading diagnostics...'));

    api.fetch(`/api/photo-details?path=${encodeURIComponent(face.photo_path)}`, { signal })
        .then(res => {
            if (!res.ok) throw new Error('Failed to load photo details');
            return res.json();
        })
        .then(details => {
            state.detailPhotoSize = Array.isArray(details.size) && details.size.length === 2 ? details.size : null;
            placePaneBox(face);
            matchingDetailTags.innerHTML = '';
            const tagsList = details.tags || [];
            sortedTags(tagsList).forEach(tag => {
                const pill = document.createElement('span');
                pill.className = 'tag-pill';
                pill.textContent = tag;
                matchingDetailTags.appendChild(pill);
            });
            if (tagsList.length === 0) {
                replaceContent(matchingDetailTags, detailNote('No tags'));
            }

            matchingDetailPeople.innerHTML = '';
            const peopleList = details.people || [];
            sortedTags(peopleList).forEach(person => {
                const pill = document.createElement('span');
                pill.className = 'tag-pill people-tag';
                withIcon(pill, 'person', person);
                matchingDetailPeople.appendChild(pill);
            });
            if (peopleList.length === 0) {
                replaceContent(matchingDetailPeople, detailNote('No people resolved'));
            }
        })
        .catch(err => {
            if (err.name === 'AbortError') return;
            console.error('Error loading photo details:', err);
            replaceContent(matchingDetailTags, detailNote('Failed to load', 'font-size:11px;color:var(--danger);'));
            replaceContent(matchingDetailPeople, detailNote('Failed to load', 'font-size:11px;color:var(--danger);'));
        });

    api.fetch(`/api/face-matches?id=${face.id}`, { signal })
        .then(res => api.answered(res, 'Failed to load matches'))
        .then(diagnostics => {
            matchingDetailDiagnostics.innerHTML = '';
            if (!diagnostics || diagnostics.length === 0) {
                replaceContent(matchingDetailDiagnostics, detailNote('No diagnostic matches found',
                    'font-size:12px;color:var(--text-secondary);font-style:italic;padding:4px;', 'div'));
            } else {
                diagnostics.forEach(item => {
                    const itemDiv = document.createElement('div');
                    itemDiv.className = 'diagnostics-item';

                    const nameSpan = document.createElement('span');
                    nameSpan.className = 'diagnostics-name';
                    nameSpan.textContent = personLabelOf(item);
                    nameSpan.title = personTitleOf(item);

                    const simSpan = document.createElement('span');
                    simSpan.className = 'diagnostics-similarity';
                    const sim = item.similarity;
                    simSpan.textContent = sim.toFixed(3);
                    
                    simSpan.style.color = item.band === 'likely' ? 'var(--ok)'
                        : item.band === 'possible' ? 'var(--warn)' : 'var(--danger)';

                    itemDiv.appendChild(nameSpan);
                    itemDiv.appendChild(simSpan);
                    // A suggested person too: focusable, so the keyboard sees their faces as well.
                    itemDiv.tabIndex = 0;
                    attachPersonFaces(itemDiv, item.person);
                    matchingDetailDiagnostics.appendChild(itemDiv);
                });
            }
        })
        .catch(err => {
            if (err.name === 'AbortError') return;
            console.error('Error loading diagnostics:', err);
            replaceContent(matchingDetailDiagnostics, detailNote(err && err.said ? err.message : 'Failed to load diagnostics',
                'font-size:11px;color:var(--danger);padding:4px;', 'div'));
        });
}

// Clear matching details sidebar
export function clearFaceDetails() {
    if (state.sidebarDetailAbortController) {
        state.sidebarDetailAbortController.abort();
    }
    // Folded until a face is selected: the grid has the width.
    matchingDetailsSidebar.classList.add('collapsed');
    matchingDetailImg.onload = null;
    matchingDetailImg.src = '';
}

/**
 * Select a face the way a file list does.
 *
 * Plain click selects only that face. Ctrl (or Cmd) adds and removes one at a
 * time. Shift takes everything between it and the last face clicked on its own,
 * and Ctrl+Shift adds that run to what is already selected.
 *
 * Every click used to toggle, which is fine for two faces and unusable for two
 * hundred: picking a run meant two hundred clicks, and one stray click in the
 * middle of it silently removed a face from a selection about to be assigned.
 */
export function selectFace(faceId, event) {
    const additive = event && (event.ctrlKey || event.metaKey);
    const ranged = event && event.shiftKey;

    if (ranged && state.selectionAnchorId !== null) {
        const from = state.renderedFaceOrder.indexOf(state.selectionAnchorId);
        const to = state.renderedFaceOrder.indexOf(faceId);
        if (from > -1 && to > -1) {
            const run = state.renderedFaceOrder.slice(Math.min(from, to), Math.max(from, to) + 1);
            // Ctrl+Shift extends; Shift alone replaces, so a second Shift-click
            // re-measures from the same anchor rather than growing forever.
            state.selectedFaceIds = additive
                ? [...new Set([...state.selectedFaceIds, ...run])]
                : run;
            applyFaceSelection(faceId);
            return;
        }
    }

    if (additive) {
        const at = state.selectedFaceIds.indexOf(faceId);
        if (at > -1) state.selectedFaceIds.splice(at, 1);
        else state.selectedFaceIds.push(faceId);
    } else {
        // Plain click starts again, unless it lands on the only thing selected --
        // then it clears, so there is a way back to nothing without the keyboard.
        const onlyThis = state.selectedFaceIds.length === 1 && state.selectedFaceIds[0] === faceId;
        state.selectedFaceIds = onlyThis ? [] : [faceId];
    }
    state.selectionAnchorId = faceId;
    applyFaceSelection(faceId);
}

/** Paint the selection onto the grid, and show the face just acted on. */
function applyFaceSelection(focusFaceId) {
    forgetStaleBadgeName();
    const chosen = new Set(state.selectedFaceIds);
    matchingFacesGrid.querySelectorAll('.face-match-item').forEach(item => {
        const id = Number(item.dataset.faceId);
        item.classList.toggle('selected', chosen.has(id));
    });
    updateMatchingSelectionUI();

    if (state.selectedFaceIds.length === 0) {
        clearFaceDetails();
        return;
    }
    const show = chosen.has(focusFaceId)
        ? focusFaceId
        : state.selectedFaceIds[state.selectedFaceIds.length - 1];
    showFaceDetails(show);
}

/**
 * Forget a badge-filled name once it no longer describes the selection.
 *
 * Clicking a badge puts that person in the box. Select some other faces afterwards
 * and the name stays behind, so Assign Selected would send all of them to whoever
 * the first badge named -- silently, because the box looks the same whether a name
 * was typed or filled in. A name the user typed is theirs and is left alone.
 */
function forgetStaleBadgeName() {
    if (!state.nameFilledForFaceIds || !inputReassignName) return;
    const same = state.nameFilledForFaceIds.length === state.selectedFaceIds.length
        && state.nameFilledForFaceIds.every(id => state.selectedFaceIds.includes(id));
    if (same) return;
    inputReassignName.value = '';
    state.nameFilledForFaceIds = null;
}

/** Open or close the More menu (Unmatch, Exclude); it stays open while the question one of them asked is answered. */
function showMoreActions(open) {
    if (!moreActions || !btnMoreActions) return;
    moreActions.classList.toggle('hidden', !open);
    btnMoreActions.setAttribute('aria-expanded', open ? 'true' : 'false');
}

export function updateMatchingSelectionUI() {
    if (!btnUnmatchSelected) return;
    const count = state.selectedFaceIds.length;
    // Shown only while something is selected: no dimmed "Assign 0 to ...", no "(0)". A selection cleared with the More
    // menu open closes it, so the next selection opens on the bar alone.
    if (selectionBar) selectionBar.classList.toggle('hidden', count === 0);
    // What a name writes, said for the grid the selection is in (shared.js namingNote).
    const writesNote = document.getElementById('writes-note');
    if (writesNote && count) writesNote.textContent = namingNote();
    if (count === 0) showMoreActions(false);
    withIcon(btnUnmatchSelected, 'person-remove', `Unmatch (${count})`);
    // Each write holds its button while it runs (assign.js) and calls this when it ends: here they are freed again.
    btnUnmatchSelected.disabled = count === 0 || state.writing.unmatch;

    // A selection whose faces each resemble somebody different cannot be assigned
    // to one typed name, and asking for one is what made this box confusing. The
    // badges already say who each face is, so the button uses them.
    const suggested = state.selectedFaceIds
        .map(id => state.suggestionByFaceId.get(id))
        .filter(Boolean);
    const distinct = new Set(suggested);
    // Not every selected face needs a badge. The Unclustered bucket is mostly
    // faces that resemble nothing, so requiring all of them to carry a suggestion
    // meant this never appeared in the one place it was for: a single unmatched
    // face in the selection disabled the button outright.
    const assignByBadge = count > 1 && distinct.size > 1
        && !inputReassignName.value.trim();

    // When the selection agrees about who it is, say so in the box. Selecting
    // four faces all badged with one name left it empty and the button dead --
    // the easiest case in the bucket, and the only one that needed typing, while
    // a selection of four different people worked by itself.
    //
    // Filled rather than assumed: it is visible, it is editable, and it clears
    // when the selection changes, like any other badge-filled name.
    // "Agrees" means every selected face carries that one badge. One badged face
    // among nine unbadged ones filled the box with its name, and all ten went to
    // that person -- while the by-badge path leaves unbadged faces alone.
    const agreed = count > 0 && distinct.size === 1 && suggested.length === count;
    if (inputReassignName && agreed && !inputReassignName.value.trim()) {
        inputReassignName.value = [...distinct][0];
        state.nameFilledForFaceIds = [...state.selectedFaceIds];
    }
    if (inputReassignName) {
        inputReassignName.placeholder = assignByBadge
            ? `Multiple (${distinct.size} people) — or type one name for all`
            : 'Assign to name...';
        inputReassignName.classList.toggle('is-multiple', assignByBadge);
    }

    if (btnReassignSelected) {
        btnReassignSelected.disabled = count === 0
            || (!inputReassignName.value.trim() && !assignByBadge);
        // The label names who the click will send them to: the box, which is what
        // the click reads. It named the badges' person, so in Rowan's grid three
        // faces badged Imogen read "Assign 3 to Imogen" and went to Rowan.
        const sending = inputReassignName.value.trim();
        btnReassignSelected.textContent = assignByBadge
            ? `Assign ${suggested.length} to their matches`
            : (sending ? `Assign ${count} to ${sending}` : 'Assign Selected');
        btnReassignSelected.title = assignByBadge
            ? 'Each selected face goes to the person its badge names'
            : '';
        btnReassignSelected.dataset.byBadge = assignByBadge ? '1' : '';
    }

    if (btnNewPerson) {
        btnNewPerson.disabled = count !== 1;
    }

    // In the Excluded bucket the useful action is the opposite one, so the two
    // buttons swap rather than sitting side by side offering a contradiction.
    const viewingExcluded = state.activePersonName === BUCKET.EXCLUDED;
    // Identify Faces' faces carry no name, so there is none to take off.
    const nameless = state.mode === 'unmatched-faces';
    if (btnExcludeSelected) {
        btnExcludeSelected.classList.toggle('hidden', viewingExcluded);
        withIcon(btnExcludeSelected, 'exclude', `Exclude (${count})`);
        btnExcludeSelected.disabled = count === 0 || state.writing.exclude;
    }
    if (btnRestoreSelected) {
        btnRestoreSelected.classList.toggle('hidden', !viewingExcluded);
        withIcon(btnRestoreSelected, 'undo', `Restore (${count})`);
        btnRestoreSelected.disabled = count === 0 || state.writing.restore;
    }
    btnUnmatchSelected.classList.toggle('hidden', viewingExcluded || nameless);
    if (moreActionsWrap) moreActionsWrap.classList.toggle('hidden', viewingExcluded);

    const btnMatchingSelectAll = document.getElementById('btn-matching-select-all');
    if (btnMatchingSelectAll) {
        // Every card of the grid, drawn or still to draw (a screenful at a time, grid.js).
        const faceIds = state.renderedFaceOrder;
        if (faceIds.length === 0) {
            btnMatchingSelectAll.disabled = true;
            btnMatchingSelectAll.textContent = 'Select All';
        } else {
            btnMatchingSelectAll.disabled = false;
            const selected = new Set(state.selectedFaceIds);
            const allSelected = faceIds.every(id => selected.has(id));
            btnMatchingSelectAll.textContent = allSelected ? 'Select None' : 'Select All';
        }
    }
}

// Its listeners, which main.js adds once the page has loaded.
export function wireSelection() {
    if (btnMoreActions && moreActions) {
        btnMoreActions.addEventListener('click', () => showMoreActions(moreActions.classList.contains('hidden')));
        // A press anywhere else closes it -- but not one in a dialog its item opened: Cancel gives the focus back to the item.
        document.addEventListener('pointerdown', (e) => {
            if (moreActions.classList.contains('hidden') || dialogOpen()) return;
            if (e.target instanceof Node && moreActionsWrap.contains(e.target)) return;
            showMoreActions(false);
        });
        moreActionsWrap.addEventListener('keydown', (e) => {
            if (e.key !== 'Escape' || moreActions.classList.contains('hidden')) return;
            e.preventDefault();
            showMoreActions(false);
            btnMoreActions.focus();
        });
    }
    if (btnMatchingSelectAll) {
        btnMatchingSelectAll.addEventListener('click', () => {
            // All the grid's cards, not only those drawn yet: a screenful at a time (grid.js) is how it is drawn,
            // not what it holds.
            const faceItems = matchingFacesGrid.querySelectorAll('.face-match-item');
            const faceIds = [...state.renderedFaceOrder];
            // Sets, not Array.includes inside a loop over every card: on a grid of
            // 24,000 faces that was hundreds of millions of comparisons per click.
            const selected = new Set(state.selectedFaceIds);
            const onScreen = new Set(faceIds);

            const allSelected = faceIds.every(id => selected.has(id));

            if (allSelected) {
                state.selectedFaceIds = state.selectedFaceIds.filter(id => !onScreen.has(id));
                faceItems.forEach(item => item.classList.remove('selected'));
            } else {
                faceIds.forEach(id => {
                    if (!selected.has(id)) {
                        selected.add(id);
                        state.selectedFaceIds.push(id);
                    }
                });
                faceItems.forEach(item => item.classList.add('selected'));
            }
            
            updateMatchingSelectionUI();
            
            if (state.selectedFaceIds.length > 0) {
                showFaceDetails(state.selectedFaceIds[state.selectedFaceIds.length - 1]);
            } else {
                clearFaceDetails();
            }
        });
    }
}
