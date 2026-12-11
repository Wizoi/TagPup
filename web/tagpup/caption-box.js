// TagPup's page: the open photo's caption, the longer text beside its title (docs/plans/photo-caption-field.md).
//
// Few photos hold one, so its box is closed under a pencil beside the Title / Caption label (owner, 2026-12-03); a photo
// that holds a caption opens it, or the caption would never be seen (DECISIONS 2026-12-04, THE CAPTION FIELD). The pencil
// does not close it over a caption typed and not saved. Enter in it is a new line; its Save, the header's Save and Ctrl+S
// write it (edits.js, which counts it among the panel's unsaved edits). The caption is the record's `caption`
// (fields.caption_of): a photo with no title of its own has none, its Description being the title it shows, so a caption
// needs a title, which the same save may give (tagging.CAPTION_NEEDS_TITLE); the box says so and its Save waits for one.
// Nor is the title of a photo holding a caption cleared under it (tagging.TITLE_UNDER_CAPTION), in the panel or on a card.
// A clip's box is inert and its pencil disabled, its tooltip saying why: its `writes` leave the caption out (stale.js).
import { samePath } from './common/paths.js';
import { captionWithoutTitle, sameCaption } from './common/photo-write.js';
import { captionProblem } from './common/vocabulary.js';
import { state } from './state.js';
import { btnEditCaption, btnSaveCaption, captionGroup, captionNote, inputPhotoCaption, inputPhotoTitle } from './elements.js';
import { showGroup, wirePencil } from './edit-toggles.js';

/** The caption typed, as a save sends it: the blanks around it gone, its lines as typed. */
export function typedCaption() {
    return inputPhotoCaption.value.trim();
}

/** Does the box hold another caption than `photo`'s? */
export function captionChanged(photo) {
    return Boolean(photo) && !sameCaption(inputPhotoCaption.value, photo.caption);
}

/** The open photo's record, or null. */
function openPhoto() {
    return state.activePhotoPath ? state.folderPhotos.find(p => samePath(p.path, state.activePhotoPath)) || null : null;
}

/** captionWithoutTitle of the panel as it stands: the title and the caption typed, on the open photo. */
export function panelCaptionWithoutTitle() {
    const photo = openPhoto();
    return captionWithoutTitle(inputPhotoTitle.value, typedCaption(), photo ? photo.caption : '');
}

/** The box put back to `photo`'s caption (Escape, Discard, no photo). */
export function resetCaption(photo) {
    inputPhotoCaption.value = (photo && photo.caption) || '';
    if (photo) state.captionShown = { path: photo.path, caption: photo.caption || '' };
    sayCaption();
}

/**
 * `photo` shown at `path` (photo.js showPhoto): its caption in the box, unless the same photo is shown again (a refresh)
 * while another caption is being typed in it. A photo newly shown opens the box when it holds a caption and closes it
 * when not; shown again, a caption opens it. Never focused: a refresh does not take the title being typed away.
 */
export function showCaption(photo, path) {
    const caption = (photo && photo.caption) || '';
    const again = samePath(state.captionShown.path, path);
    const typing = again && !sameCaption(inputPhotoCaption.value, state.captionShown.caption);
    if (!typing) inputPhotoCaption.value = caption;
    state.captionShown = { path, caption };
    if (!again || typedCaption()) showGroup(btnEditCaption, captionGroup, Boolean(typedCaption()));
    sayCaption();
}

/** A save wrote the caption the box holds: what it shows is the photo's now, not text being typed. */
export function captionWritten(photo) {
    if (photo && samePath(state.activePhotoPath, photo.path) && !captionChanged(photo)) {
        state.captionShown = { path: state.captionShown.path, caption: photo.caption || '' };
    }
}

/**
 * The note under the box and its Save, after any change of the title or the caption typed: why the caption cannot be
 * saved as it is (no title as the save would leave it, or a caption the rules refuse), its Save off while it cannot.
 */
export function sayCaption() {
    const typed = typedCaption();
    const problem = panelCaptionWithoutTitle() || (typed ? captionProblem(typed) : null);
    captionNote.textContent = problem || '';
    captionNote.classList.toggle('hidden', !problem);
    btnSaveCaption.disabled = Boolean(problem);
}

export function wireCaptionBox() {
    wirePencil(btnEditCaption, captionGroup, inputPhotoCaption, () => captionChanged(openPhoto()));
}
