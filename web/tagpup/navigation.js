// TagPup's page: moving between photos, by key, swipe or drag.
import { can } from './common/me.js';
import { state } from './state.js';
import { pathKey } from './common/paths.js';
import { dialogOpen } from './common/dialog.js';
import { imageZoomOpen } from './common/image-zoom.js';
import { btnDeletePhoto, btnDeleteSelection, inputAddPerson, inputAddTag, mainVideo, photoList, photoSearch } from './elements.js';
import { hasUnsavedEdits, leavePhotoThen, letHeldMoveGo, openPhotoWrite } from './edits.js';
import { carryTagsForward, openLibraryPhoto, selectPhoto } from './photo.js';
import { libraryStepTarget } from './library-source.js';
import { undoLastOperation } from './undo.js';
import { backToView } from './view-left.js';
import { heartByKey } from './favorite.js';
import { decideByKey } from './gathering-decide.js';
import { closeCandidateInfo } from './decision-mark.js';

/**
 * Move the selection through the list by a number of steps.
 *
 * The list order is the photo order, so this is what both the up/down keys and
 * the left/right keys use -- "the row below" and "the next photo" are the same
 * move, and someone flipping through a shoot should not have to know that.
 */
export function stepPhoto(delta) {
    // Ask before working out where to go, so the list does not scroll to a
    // photo you then decide not to leave for.
    if (hasUnsavedEdits() || openPhotoWrite()) {
        leavePhotoThen(() => stepPhoto(delta));
        return false;
    }
    // A library view steps through its own order (its ids), not through rows of a list.
    if (state.library) {
        const id = libraryStepTarget(delta);
        if (id === null) return false;
        openLibraryPhoto(id);
        return true;
    }
    const items = Array.from(photoList.querySelectorAll('.photo-item-file'));
    if (items.length === 0) return false;

    const currentIndex = items.findIndex(
        item => item.getAttribute('data-path') === state.activePhotoPath
    );
    let nextIndex;
    if (currentIndex === -1) {
        // Nothing selected yet: forwards starts at the top, backwards at the end.
        nextIndex = delta > 0 ? 0 : items.length - 1;
    } else {
        nextIndex = Math.min(Math.max(currentIndex + delta, 0), items.length - 1);
    }
    if (nextIndex === currentIndex) return false;

    selectPhoto(items[nextIndex].getAttribute('data-path'));
    // Through the grid, which keeps the card below the header floating over it (#3185); the card's place in the grid is
    // its place among the shown photos, which the filter shares with the list.
    const at = state.shownIndex.get(pathKey(items[nextIndex].getAttribute('data-path')));
    if (at !== undefined) state.grid.scrollToIndex(at, 'nearest');
    return true;
}

/**
 * Should a keystroke be left to the field the caret is in?
 *
 * Only where the keystroke means something to the text being typed. The filter
 * box is not such a field: it is a search control, and the natural move is to
 * narrow the list and then walk the results with the arrow keys. A blanket INPUT
 * check used to catch it and return before preventDefault, so the browser
 * scrolled the page instead -- the keys looked broken in the one place you most
 * wanted them.
 */
export function keystrokeBelongsToField(el) {
    if (!el) return false;
    if (el === photoSearch) return false;
    return el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable;
}

/**
 * Does Left or Right in the tag or person box step to the photo before or after (#2835)? Only where the caret has nowhere to
 * go: Left at the start, Right at the end, either in an empty box. A selection is the box's to collapse, Shift selects,
 * Ctrl and Alt move by words; Up and Down walk the box's list. Text left in the box is asked about, as leaving always does.
 */
export function arrowStepsFromBox(e) {
    const box = e.target;
    if (box !== inputAddTag && box !== inputAddPerson) return false;
    if (e.shiftKey || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return false;
    if (box.selectionStart !== box.selectionEnd) return false;
    if (e.key === 'ArrowLeft') return box.selectionStart === 0;
    if (e.key === 'ArrowRight') return box.selectionEnd === box.value.length;
    return false;
}

/** Is focus in something that takes the arrow keys for itself (marked `data-own-keys` in the page)? */
export function ownsItsKeys(el) {
    return Boolean(el && typeof el.closest === 'function' && el.closest('[data-own-keys]'));
}

/** Is this button one a person can press now: not under a hidden ancestor, not disabled? */
function canPress(button) {
    return Boolean(button) && !button.disabled && button.getAttribute('aria-disabled') !== 'true' && !button.closest('.hidden');
}

/**
 * The Delete key presses the red Delete button that is showing, as a click does (its confirmation, its busy and Just look
 * rules are the button's own): the open photo's, else the selection's (the smaller delete first). Not a held key (one press, one
 * question), not in a field (there it edits text), not with the button hidden or disabled.
 */
function pressDelete(e) {
    if (e.repeat || e.defaultPrevented) return;
    if (keystrokeBelongsToField(e.target) || e.target === photoSearch) return;
    if (state.faceBoxes.open !== null || ownsItsKeys(document.activeElement)) return;
    const button = [btnDeletePhoto, btnDeleteSelection].find(canPress);
    if (!button) return;
    e.preventDefault();
    button.click();
}

export function wireKeyboard() {
    document.addEventListener('keydown', (e) => {
        if (state.leavePrompt) return;   // "Save changes?" is open; its keys are its own
        if (dialogOpen()) return;        // so are any other dialog's (web/common/dialog.js)
        // Escape lets a move waiting for the photo's save go, before it means anything else (edits.js).
        if (e.key === 'Escape' && state.faceBoxes.open === null && !keystrokeBelongsToField(e.target) && letHeldMoveGo()) {
            e.preventDefault();
            return;
        }
        if (keystrokeBelongsToField(document.activeElement) && !arrowStepsFromBox(e)) return;

        // Ctrl+D copies the previous photo's tags onto this one, so that tagging a
        // shoot is: tag the first, then arrow across and repeat. It is checked
        // before the modifier guard below, which exists to leave browser shortcuts
        // alone.
        if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === 'd' || e.key === 'D')) {
            e.preventDefault();
            if (can('contribute')) carryTagsForward();
            return;
        }
        if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === 'z' || e.key === 'Z')) {
            e.preventDefault();
            undoLastOperation();
            return;
        }
        if (e.ctrlKey || e.metaKey || e.altKey) return;
        // F hearts the open photo, else the grid's card the keys are on (favorite.js): under the open photo's zoom too.
        if ((e.key === 'f' || e.key === 'F') && !e.shiftKey) {
            if (heartByKey()) e.preventDefault();
            return;
        }
        // The zoom hears Escape and the arrows before this does; under it the keys that move the page or decide wait: Delete,
        // Escape's Back, and K, X and U, which would decide the selection, not a candidate shown large (image-zoom.js).
        if (imageZoomOpen()) return;
        // With a candidate's details open, Delete puts them away and deletes nothing (decision-mark.js).
        if (e.key === 'Delete') {
            if (closeCandidateInfo()) e.preventDefault();
            else if (!e.shiftKey && can('admin')) pressDelete(e);
            return;
        }

        // Escape closes a photo opened over a library view: back to the view as it was left (view-left.js, #780). What has the key
        // first keeps it: the zoom (it hears it before this does), a face's panel, and a field it was pressed in -- which empties
        // itself and lets go of the focus, so the focus is no longer where the key was pressed: the event's target says.
        if (e.key === 'Escape') {
            if (!e.defaultPrevented && state.library && state.activePhotoPath && state.faceBoxes.open === null
                && !keystrokeBelongsToField(e.target)) {
                e.preventDefault();
                backToView();
            }
            return;
        }

        // K, X and U keep, reject and undo a gathering's candidates selected (gathering-decide.js), while that row is shown.
        if (!e.repeat && decideByKey(e.key)) {
            e.preventDefault();
            return;
        }

        // Left/right are the same move as up/down. Up/down reads as "the row below"
        // in the list; left/right reads as "the next photo" over the image. Both are
        // offered because which one a person reaches for depends on where they are
        // looking, and there is no reason to make them guess right.
        const steps = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 };
        if (!(e.key in steps)) return;
        // The navigator's trees and tabs, the sidebar's switch and the grid move by their own arrow keys; Ctrl+D and
        // Ctrl+Z above are everyone's, wherever the focus is.
        if (ownsItsKeys(document.activeElement)) return;

        // The clip's player, focused, seeks on left/right by the browser's own 5 s (#2468); up/down still step.
        if (mainVideo && document.activeElement === mainVideo && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
            if (mainVideo.readyState < 1) return;   // nothing loaded to seek in
            e.preventDefault();
            const to = mainVideo.currentTime + (e.key === 'ArrowRight' ? 5 : -5);
            mainVideo.currentTime = Math.max(0, Math.min(to, mainVideo.duration || to));
            return;
        }

        e.preventDefault();
        stepPhoto(steps[e.key]);
    });
}
