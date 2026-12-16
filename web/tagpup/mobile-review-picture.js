/**
 * A candidate's picture on the phone's review card (docs/plans/event-gathering.md, F7): the one place the review asks
 * for what a candidate's held file looks like. F5 is adding the route to its contract (a candidate's thumbnail and full
 * view by its id; a video's poster and a playable copy); until that contract lands, its path below is the one line to
 * change. The card is the whole screen, so it shows the full view.
 */
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';

/** The route of a candidate's picture, by its id (F5's contract, pending: the path is the coordinator's to confirm). */
export const CANDIDATE_PICTURE = '/api/gather/picture';

/** The address of `candidate`'s picture at `size` ('thumb' or 'full'). */
export const candidatePictureUrl = (candidate, size = 'full') => api.image(`${CANDIDATE_PICTURE}?id=${candidate.id}&size=${size}`);

/** The picture of `candidate` for the card: an image, never dragged (the card is swiped). */
export function candidatePicture(candidate) {
    return buildElement('img', { className: 'review-picture', attrs: {
        alt: candidate.original_name, decoding: 'async', draggable: 'false', src: candidatePictureUrl(candidate) } });
}
