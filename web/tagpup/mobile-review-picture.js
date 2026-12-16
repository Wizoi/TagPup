/**
 * A candidate's picture on the phone's review card (docs/plans/event-gathering.md, F7): the one place the review asks
 * for what a candidate's held file looks like, through F5's `/api/gather/picture?candidate=<id>&view=thumb|full`
 * (docs/SPEC_TAGPUP_GUI.md). The card is the whole screen, so it shows the full view.
 *
 * - A photo is an image of its full view.
 * - A video's `thumb` is its poster and its `full` what a browser plays (held_clips, F8), both made the first time they
 *   are asked. The page asks `full` for its first byte: a 202 `{under_way}` is said as being made and asked again after
 *   PICTURE_AGAIN_MS, while the card still shows that video; once answered, the video plays over its poster, muted and
 *   looped (the card is swiped, so it takes no taps); refused (nothing can be made of it, no ffmpeg on the server) or
 *   not answered, its poster (the placeholder when there is none) and the sentence.
 *
 * The card is drawn again at every change of the queue (a decision answered, what is on its way said): the picture of
 * the candidate shown is kept (`state.review.picture`) and the same element drawn again, so a video is not started
 * over nor asked for again.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './mobile-state.js';

/** The route of a candidate's picture, by its id (F5's contract). */
export const CANDIDATE_PICTURE = '/api/gather/picture';

/** How long a video being made waits before it is asked for again. */
export const PICTURE_AGAIN_MS = 2000;

const MAKING = 'This video is being made ready to play...';
const NOT_PLAYED = 'This video cannot be played: the server did not answer.';

/** The address of `candidate`'s picture as `view` ('thumb' or 'full'). */
export const candidatePictureUrl = (candidate, view = 'full') =>
    api.image(`${CANDIDATE_PICTURE}?candidate=${candidate.id}&view=${view}`);

/** An image of `candidate` as `view`, never dragged (the card is swiped). */
const imageOf = (candidate, view) => buildElement('img', { className: 'review-picture', attrs: {
    alt: candidate.original_name, decoding: 'async', draggable: 'false', src: candidatePictureUrl(candidate, view) } });

/** The video `candidate` plays, over its poster: muted, looped, inline, taking no taps. */
const videoOf = (candidate) => buildElement('video', { className: 'review-picture', attrs: {
    autoplay: true, loop: true, muted: true, playsinline: true, preload: 'metadata', 'aria-label': candidate.original_name,
    poster: candidatePictureUrl(candidate, 'thumb'), src: candidatePictureUrl(candidate, 'full') } });

/** Ask whether the video of `box` plays yet; drawn into `box` while it is still on the card. */
function askClip(box, candidate) {
    const shown = () => box.isConnected && state.review.picture && state.review.picture.element === box;
    api.fetch(candidatePictureUrl(candidate, 'full'), { headers: { Range: 'bytes=0-0' } }).then(async (res) => {
        if (!shown()) return;
        if (res.status === 202) {
            box.querySelector('.review-picture-said').textContent = MAKING;
            setTimeout(() => { if (shown()) askClip(box, candidate); }, PICTURE_AGAIN_MS);
            return;
        }
        if (!res.ok) await api.answered(res, NOT_PLAYED);
        replaceContent(box, videoOf(candidate));
    }).catch((err) => {
        if (!shown()) return;
        replaceContent(box, imageOf(candidate, 'thumb'),
            buildElement('span', { className: 'review-picture-said', text: failureSaid(err, NOT_PLAYED) }));
    });
}

/** The picture of `candidate` for the card: the one drawn last when it is the same candidate's. */
export function candidatePicture(candidate) {
    const kept = state.review.picture;
    if (kept && kept.id === candidate.id) return kept.element;
    const video = candidate.kind === 'video';
    const element = video
        ? buildElement('div', { className: 'review-clip' }, [buildElement('span', { className: 'review-picture-said' })])
        : imageOf(candidate, 'full');
    state.review.picture = { id: candidate.id, element };
    if (video) askClip(element, candidate);
    return element;
}
