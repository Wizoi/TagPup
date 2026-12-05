// TagPup's page: the add boxes of the open photo's people and keywords, and the pencil that shows each (the caption's box too:
// caption-box.js).
//
// Adding a person or a keyword to the photo is the less common act: the pills show what the photo holds, and the box that
// takes a new one (with its button) is shown by the pencil beside the pills (owner, 2026-11-02). It stays open once opened,
// from photo to photo, so a run of tagging is not a click each; the pencil closes it again, except while a typed name
// waits to be added (that text is a change not saved: edits.js counts it).
import { addPeopleGroup, addTagsGroup, btnEditPeople, btnEditTags, inputAddPerson, inputAddTag } from './elements.js';

/** `group` shown (`open`) or hidden, its pencil `button` saying which. */
export function showGroup(button, group, open) {
    group.classList.toggle('hidden', !open);
    button.setAttribute('aria-expanded', String(open));
}

/**
 * The pencil `button` opens `group` and puts the caret in its `input`, and closes it again, but not while `waits()`: text
 * in it not saved yet, where the caret is put instead. A box's waiting text is any text typed in it, unless it says otherwise.
 */
export function wirePencil(button, group, input, waits = () => Boolean(input.value.trim())) {
    if (!button || !group) return;
    button.addEventListener('click', () => {
        const closing = !group.classList.contains('hidden');
        if (closing && waits()) {
            input.focus();
            return;
        }
        showGroup(button, group, !closing);
        if (!closing) input.focus();
    });
}

export function wireEditToggles() {
    wirePencil(btnEditPeople, addPeopleGroup, inputAddPerson);
    wirePencil(btnEditTags, addTagsGroup, inputAddTag);
}
