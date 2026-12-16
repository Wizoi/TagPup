/**
 * A candidate's picture in the Gather view (gather-card.js): the one place the review asks for it. F5 is adding the
 * route (a thumbnail and a full view by candidate id; a video answers its poster and a playable copy: the plan's F8);
 * until its contract lands this shows the address the candidate carries in `poster`, and with none the kind of file.
 * When the route lands, only this module changes.
 */
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { icon } from './common/icons.js';

/** The tile's picture of `candidate`. */
export function candidatePicture(candidate) {
    if (candidate.poster) {
        return buildElement('img', { className: 'gather-picture', attrs: { src: api.image(candidate.poster), alt: '', loading: 'lazy' } });
    }
    return buildElement('div', { className: 'gather-picture gather-no-picture' }, [candidate.kind === 'video' ? icon('play') : icon('photo')]);
}
