/**
 * A card's face mark (owner 2026-12-16, in place of the "AI" badge, which read as a picture made by AI): a small people
 * icon when every face of the photo is named, the same icon dotted when one still waits for a name, and nothing for a
 * photo with no faces. The server says which (`faces`: tagpup.services.faces.mark_of); the desktop's cards and folder
 * rows (grid.js, folder.js) and the phone's cards (mobile-grid.js) draw it here.
 */
import { icon } from './common/icons.js';
import { buildElement } from './common/dom.js';

/** What a mark says, to the pointer's tooltip and a screen reader. */
export const FACE_MARK_SAID = {
    named: 'Everyone in this photo is named',
    unnamed: 'A face in this photo needs a name',
};

/** The mark `mark` ('named' or 'unnamed') as an element of class `className`, or null for no mark. */
export function faceMark(mark, className) {
    const said = FACE_MARK_SAID[mark];
    if (!said) return null;
    return buildElement('span', {
        className: `face-mark face-mark-${mark} ${className}`, title: said, attrs: { role: 'img', 'aria-label': said },
    }, [icon('people')]);
}

/**
 * The mark of the open photo's faces strip (/api/photo-faces, or the page's copy of it after a naming): the faces its card's
 * mark is read from, a nameless face in the background already left out by the server (tagpup.services.faces.panel), so a
 * face ruled out is neither and one face waiting is 'unnamed' (tagpup.services.faces.mark_of). Undefined for no mark.
 */
export function markOf(faces) {
    const inPlay = (faces || []).filter(face => !face.excluded);
    if (inPlay.some(face => !face.name)) return 'unnamed';
    return inPlay.length ? 'named' : undefined;
}
