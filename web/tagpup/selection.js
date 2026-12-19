// TagPup's page: what the selected photos hold, and tagging them all at once.
import { icon } from './common/icons.js';
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { leafOf, peopleListHas, photoAlreadyHas, sortedTags } from './common/vocabulary.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import {
    btnApplyRename, folderSelectionSidebar,
    selectedThumbnailsCount, selectionEmptyHint,
    selectionNote,
    selectionPeopleList, selectionSuggestedPeopleList, selectionSuggestedTagsList,
    selectionSummaryCount, selectionSummaryScroll, selectionTagsList
} from './elements.js';
import { dateTakenSaid, parseExifDateToLocalDate, takenOf } from './format.js';
import { namesAPerson } from './tags.js';
import { isSelected, selectionCount, selectionProblem } from './selected.js';
import { addTypedToSelection, editByPill, editPhotos } from './bulk-edit.js';
import { paintDeleteSelection } from './bulk-run.js';
import { gatheringOpen } from './gathering-view.js';
import { paintSelectAll } from './grid.js';
import { clearTally, selectionTallied } from './tally.js';
import { paintVerbs } from './verbs.js';
import { drawDateTaken, drawJumpNote, showPanelFor } from './selection-panel.js';
import { askSelectionFaces } from './selection-faces.js';
import { paintCollections } from './collections-add.js';

/**
 * A library view's selection that a request cannot carry says why beside the panel, the moment it is so, not when a bulk
 * edit is refused (selected.js selectionProblem; nothing is asked of the server).
 */
function updateSelectionNote() {
    if (!selectionNote) return;
    const problem = state.library ? selectionProblem() : '';
    selectionNote.textContent = problem;
    selectionNote.classList.toggle('hidden', !problem);
}

export function updateSelectedThumbnailsCount() {
    paintDeleteSelection();     // the selection's Delete: in Organize, shown while something is selected
    // A folder's selection is paths; a library view's is photo ids, and the count is the ids' (selected.js).
    const count = selectionCount();
    const shown = state.library ? count.toLocaleString() : String(count);
    // The head says the count only while something is selected; its checkbox says all, some or none.
    selectedThumbnailsCount.textContent = count ? `${shown} selected` : '';
    selectedThumbnailsCount.classList.toggle('hidden', count === 0);
    paintSelectAll();
    // A gathering's view has no Selection details panel (DECISIONS 2026-12-19; navigator.js navigatorFollows): nothing
    // is counted or asked for it, and only the verbs follow the selection (Keep, Reject and Undo). Leaving the gathering,
    // the view opened paints the panel again.
    if (gatheringOpen(state.library)) {
        paintVerbs();
        return;
    }
    updateSelectionNote();
    selectionSummaryCount.textContent = `Selected: ${shown}`;
    
    // The panel stays mounted whether or not anything is selected. It used to be
    // hidden on an empty selection, so clearing and re-selecting made the whole
    // right-hand column collapse and reflow on every click.
    folderSelectionSidebar.classList.remove('hidden');
    if (selectionEmptyHint) {
        selectionEmptyHint.classList.toggle('hidden', count > 0);
    }
    if (selectionSummaryScroll) {
        selectionSummaryScroll.classList.toggle('hidden', count === 0);
    }

    showPanelFor(Boolean(state.library));
    paintCollections();
    if (state.library) {
        showLibrarySelection();
        return;
    }
    // A folder's panel: Date Taken (shown where verbs.js's table offers the range).
    if (state.selectedThumbnails.length > 0) {
        
        // Gather statistics
        // As each record holds its tags: a selection edit's end reads the folder again (bulk-run.js), and its chips follow.
        const selectedPhotos = state.folderPhotos.filter(p => isSelected(p.path));
        askSelectionFaces(selectedPhotos.map(p => p.path));

        // The Date Taken range from the folder's own records (a folder's panel has no tally: its photos not indexed yet are
        // in no row), spelt as a view's is (format.js dateTakenSaid).
        const dates = selectedPhotos.map(photo => takenOf(photo) && parseExifDateToLocalDate(takenOf(photo)))
            .filter(Boolean).sort((a, b) => a - b);
        drawDateTaken(dateTakenSaid(dates[0] || null, dates[dates.length - 1] || null, selectedPhotos.length - dates.length));

        // One chip per person, but remembering every spelling their name actually
        // takes across the selection. The chip is labelled with the leaf and used
        // to be actioned with it too, so removing someone sent "Hazel Brookmire"
        // for a photo tagged "People/Hazel Brookmire": the server removes by exact
        // match, so nothing came off, and every selected file was rewritten anyway.
        const peopleCounts = {};
        const tagCounts = {};

        selectedPhotos.forEach(photo => {
            const photoPeople = photo.people || [];
            const tags = photo.tags || [];

            tags.forEach(tag => {
                const isPerson = namesAPerson(tag);
                if (isPerson) {
                    // One entry per PERSON: a tag the people records know is that person's id, so two people called Sam are two chips.
                    const leaf = leafOf(tag);
                    const known = state.people.ofText(tag);
                    const key = known ? `id:${known.id}` : leaf;
                    if (!peopleCounts[key]) peopleCounts[key] = { count: 0, tags: [], shown: known ? known.name : leaf, title: known ? known.tag : '' };
                    peopleCounts[key].count++;
                    if (!peopleCounts[key].tags.includes(tag)) {
                        peopleCounts[key].tags.push(tag);
                    }
                } else {
                    tagCounts[tag] = (tagCounts[tag] || 0) + 1;
                }
            });
        });
        
        // Render People List
        selectionPeopleList.innerHTML = '';
        const peopleKeys = sortedTags(Object.keys(peopleCounts), key => peopleCounts[key].shown);
        if (peopleKeys.length === 0) {
            replaceContent(selectionPeopleList, noneChip());
        } else {
            peopleKeys.forEach(key => {
                const { count, tags: spellings, shown: p } = peopleCounts[key];
                // Apply the pathed form where the selection has one, so applying a
                // person never introduces the bare name the keywords must not hold.
                const applyAs = spellings.find(t => t.includes('/')) || spellings[0];
                const chip = document.createElement('span');
                chip.className = 'selection-summary-chip';
                chip.textContent = `${p} (${count})`;
                chip.title = spellings.join(', ');

                // Show apply arrow only if it's not present on ALL selected photos
                if (count < state.selectedThumbnails.length) {
                    const applyIcon = document.createElement('span');
                    applyIcon.className = 'selection-summary-chip-apply';
                    applyIcon.append(icon('apply'));
                    applyIcon.title = `Apply "${applyAs}" to all selected photos`;
                    applyIcon.addEventListener('click', (e) => {
                        e.stopPropagation();
                        editByPill({ kind: 'person', name: p, tags: [applyAs], remove: false });
                    });
                    chip.appendChild(applyIcon);
                }

                // Remove icon. Every spelling goes, or a person tagged both ways
                // across the selection comes half off and the chip stays put.
                const removeIcon = document.createElement('span');
                removeIcon.className = 'selection-summary-chip-remove';
                removeIcon.textContent = ' ×';
                removeIcon.title = `Remove "${p}" from all selected photos`;
                removeIcon.addEventListener('click', (e) => {
                    e.stopPropagation();
                    editByPill({ kind: 'person', name: p, tags: spellings.slice(), remove: true });
                });
                chip.appendChild(removeIcon);

                selectionPeopleList.appendChild(chip);
            });
        }
        
        // Render Tags List
        selectionTagsList.innerHTML = '';
        const tagKeys = sortedTags(Object.keys(tagCounts));
        if (tagKeys.length === 0) {
            replaceContent(selectionTagsList, noneChip());
        } else {
            tagKeys.forEach(t => {
                const count = tagCounts[t];
                const chip = document.createElement('span');
                chip.className = 'selection-summary-chip';
                chip.textContent = `${t} (${count})`;
                
                // Show apply arrow only if it's not present on ALL selected photos
                if (count < state.selectedThumbnails.length) {
                    const applyIcon = document.createElement('span');
                    applyIcon.className = 'selection-summary-chip-apply';
                    applyIcon.append(icon('apply'));
                    applyIcon.title = `Apply "${t}" to all selected photos`;
                    applyIcon.addEventListener('click', (e) => {
                        e.stopPropagation();
                        editByPill({ kind: 'tag', name: t, remove: false });
                    });
                    chip.appendChild(applyIcon);
                }
                
                // Remove icon
                const removeIcon = document.createElement('span');
                removeIcon.className = 'selection-summary-chip-remove';
                removeIcon.textContent = ' ×';
                removeIcon.title = `Remove "${t}" from all selected photos`;
                removeIcon.addEventListener('click', (e) => {
                    e.stopPropagation();
                    editByPill({ kind: 'tag', name: t, remove: true });
                });
                chip.appendChild(removeIcon);
                selectionTagsList.appendChild(chip);
            });
        }

        // Tally suggested tags & people from folderSuggestions, and the people the photos' unnamed faces look like
        // (selection-faces.js): a photo counts once for a person, whichever said so.
        const suggPeopleCounts = {};
        const suggTagCounts = {};

        selectedPhotos.forEach(photo => {
            (state.selectionFaces[photo.path] || []).forEach(({ person, similarity }) => {
                if (photoAlreadyHas(photo, person.tag, namesAPerson, state.people)
                    || peopleListHas(photo.people || [], leafOf(person.name), state.people)) return;
                noteSuggestion(suggPeopleCounts, person.tag, photo.path, similarity, false);
            });
            const sugg = state.folderSuggestions[photo.path];
            if (sugg) {
                const photoPeople = photo.people || [];
                const tags = photo.tags || [];
                
                // Suggestions might contain people
                if (sugg.people) {
                    sugg.people.forEach(p => {
                        const leaf = leafOf(p.name);
                        // Only suggest someone this photo does not already name.
                        // `tags.includes(leaf)` compares a bare suggestion against
                        // tags that are paths, so it never matched; the list was
                        // right only because photo.people happens to hold leaves,
                        // and would have offered everybody the moment it did not.
                        const alreadyAdded =
                            photoAlreadyHas(photo, p.name, namesAPerson, state.people)
                            || peopleListHas(photoPeople, leaf, state.people);
                        if (!alreadyAdded) {
                            // A person is counted, and applied, by their tag: not as the other Sam.
                            const known = state.people.ofText(p.name);
                            noteSuggestion(suggPeopleCounts, known ? known.tag : leaf, photo.path, p.score);
                        }
                    });
                }
                
                // Suggestions might contain general tags
                if (sugg.tags) {
                    sugg.tags.forEach(t => {
                        const leaf = t.tag;
                        const isPerson = namesAPerson(leaf);
                        // photoAlreadyHas compares people by who they are, so a
                        // suggested "Kira Bao" counts as present on a photo tagged
                        // "People/Kira Bao". A plain keyword still matches exactly.
                        if (photoAlreadyHas(photo, leaf, namesAPerson, state.people)) return;
                        if (isPerson) {
                            const cleanLeaf = leafOf(leaf);
                            if (peopleListHas(photoPeople, cleanLeaf, state.people)) return;
                            const known = state.people.ofText(leaf);
                            noteSuggestion(suggPeopleCounts, known ? known.tag : cleanLeaf, photo.path, t.score);
                        } else {
                            noteSuggestion(suggTagCounts, leaf, photo.path, t.score);
                        }
                    });
                }
            }
        });
        
        renderSuggestionChips(selectionSuggestedPeopleList, suggPeopleCounts, true);
        renderSuggestionChips(selectionSuggestedTagsList, suggTagCounts, false);

        btnApplyRename.disabled = false;
        upper.updateFolderAutoApplyState();
    } else {
        // Empty selection: keep the panel, clear what it was showing.
        askSelectionFaces([]);
        drawDateTaken({ label: 'Date Taken', value: '--' });
        if (selectionPeopleList) selectionPeopleList.innerHTML = '';
        if (selectionTagsList) selectionTagsList.innerHTML = '';
        if (selectionSuggestedPeopleList) selectionSuggestedPeopleList.innerHTML = '';
        if (selectionSuggestedTagsList) selectionSuggestedTagsList.innerHTML = '';
        btnApplyRename.disabled = true;
        upper.updateFolderAutoApplyState();
    }
}

/**
 * The selection panel for a selection in a library view. The page holds only the cards near the window, so what the
 * selection carries is counted by the server (tally.js).
 */
function showLibrarySelection() {
    if (selectionSuggestedPeopleList) selectionSuggestedPeopleList.innerHTML = '';
    if (selectionSuggestedTagsList) selectionSuggestedTagsList.innerHTML = '';
    // What the selection carries is counted by the server, 250 ms after the selection stops changing (tally.js); none, nothing.
    if (selectionCount() === 0) {
        clearTally();
        drawDateTaken({ label: 'Date Taken', value: '--' });
        if (selectionPeopleList) selectionPeopleList.innerHTML = '';
        if (selectionTagsList) selectionTagsList.innerHTML = '';
        drawJumpNote('');
    } else {
        selectionTallied();
    }
    btnApplyRename.disabled = selectionCount() === 0;     // whether it may: verbs.js's table, by the tally's one_folder
    upper.updateFolderAutoApplyState();
}

//: Auto-apply writes everything the panel offers, so there is no bar to be below
//: any more. The score is still shown, because how sure the machine was is worth
//: knowing before you press a button that writes to every selected photo -- but it
//: no longer decides anything, and a suggestion left on screen after Apply All
//: would now be a bug rather than a threshold.
export const CONFIDENT_ENOUGH_TO_LOOK_SURE = 0.75;

/**
 * Record a suggestion, remembering which photos asked for it and how strongly: a photo counts once, however often asked.
 * `stored` is whether a Suggest run stored it for the photo (Apply All writes only those); a photo's faces alone say false.
 */
export function noteSuggestion(into, key, photoPath, score, stored = true) {
    const entry = into[key] || (into[key] = { count: 0, paths: [], stored: [], score: 0 });
    if (!entry.paths.includes(photoPath)) {
        entry.paths.push(photoPath);
        entry.count++;
    }
    if (stored && !entry.stored.includes(photoPath)) entry.stored.push(photoPath);
    entry.score = Math.max(entry.score, Number(score) || 0);
}

/**
 * Render one list of suggestion chips.
 *
 * Each chip carries its confidence and applies to the photos that actually asked
 * for it. It used to apply to the whole selection: clicking "Anh Tran (1)" with
 * 77 photos selected put her on all 77, which is the opposite of what a suggestion
 * for one photo means.
 */
export function renderSuggestionChips(container, counts, isPerson) {
    container.innerHTML = '';
    // A person who shares a name is keyed by their tag (what a click writes); shown by their label.
    const shownOf = name => (isPerson && state.people.ofTag(name) ? state.people.ofTag(name).name : name);
    const keys = sortedTags(Object.keys(counts), shownOf);
    if (keys.length === 0) {
        replaceContent(container, noneChip());
        return;
    }
    keys.forEach(name => {
        const { count, paths, stored, score } = counts[name];
        const pct = Math.round(score * 100);
        const unsure = score < CONFIDENT_ENOUGH_TO_LOOK_SURE;

        const chip = document.createElement('span');
        chip.className = 'suggestion-chip' + (unsure ? ' suggestion-chip-unsure' : '');
        chip.style.cursor = 'pointer';
        chip.textContent = `${shownOf(name)} (${count}) · ${pct}%`;
        // Apply All writes what a Suggest run stored: a chip the photos' faces alone offer is written by its click only.
        chip.title = `${pct}% confident— click to add it to ${count} photo(s) now`
            + (stored.length === count ? `, or leave it for Apply All, which writes everything here.`
                : `. Apply All writes only what Suggest stored, so it leaves out ${count - stored.length} of them.`);
        chip.addEventListener('click', (e) => {
            e.stopPropagation();
            editPhotos({ name, isPerson, paths: paths.slice() });
        });
        container.appendChild(chip);
    });
}

/**
 * Add the people, or the tags, typed in the selection's panel to every selected photo: in a library view and a folder alike, one
 * asked edit (bulk-edit.js addTypedToSelection).
 */
export function bulkAddPeopleToSelection() {
    return addTypedToSelection(true);
}

export function bulkAddTagsToSelection() {
    return addTypedToSelection(false);
}


/** What a selection's list shows when it holds nothing. */
function noneChip() {
    return buildElement('span', { style: 'color: var(--text-secondary); font-size: 12px; padding: 4px 0;', text: 'None' });
}
