/**
 * A candidate's picture on the phone's review card (docs/plans/event-gathering.md, F7): the one place the review asks
 * for what a candidate's held file looks like, through F5's `/api/gather/picture?candidate=<id>&view=thumb|full`
 * (docs/SPEC_TAGPUP_GUI.md). The card is the whole screen, so it shows the full view.
 *
 * - A photo is an image of its full view.
 * - A video's `thumb` is its poster and its `full` what a browser plays (held_clips, F8), both made the first time they
 *   are asked. The page asks `full` for its first byte: a 202 `{under_way}` is said as being made and asked again after
 *   PICTURE_AGAIN_MS; once answered, the video plays over its poster, muted and looped (the card is swiped, so it takes
 *   no taps); refused (nothing can be made of it, no ffmpeg on the server) or not answered, its poster (the placeholder
 *   when there is none) and the sentence. Still being made after PICTURE_GIVE_UP_MS of asking, it is given up: its
 *   poster and a sentence saying so.
 *
 * The poll is keyed to the candidate, not to its box: it ends when another candidate's picture is kept, and pauses
 * while this one is not on the card shown (decided and gone, the list or another tab up); pictureShown, called each
 * time the card is drawn, asks again from where it paused (the candidate back after Undo, Review shown again).
 *
 * The card is drawn again at every change of the queue (a decision answered, what is on its way said): the picture of
 * the candidate shown is kept (`state.review.picture`) and the same element drawn again, so a video is not started
 * over nor asked for again. A kept video taken off the card and put back was paused by the browser: it is played again.
 */
import { api, failureSaid } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { state } from './mobile-state.js';

/** The route of a candidate's picture, by its id (F5's contract). */
export const CANDIDATE_PICTURE = '/api/gather/picture';

/** How long a video being made waits before it is asked for again. */
export const PICTURE_AGAIN_MS = 2000;

/** How long a video is asked for, on the card, before it is given up as not made. */
export const PICTURE_GIVE_UP_MS = 10 * 60 * 1000;

const MAKING = 'This video is being made ready to play...';
const NOT_PLAYED = 'This video cannot be played: the server did not answer.';
const GAVE_UP = 'This video was not made ready to play in ten minutes: its poster is shown.';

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

/** Is `kept` still the picture of the candidate on the card of the screen shown? */
const onCard = (kept) => state.review.picture === kept && state.screen === 'review' && state.review.gathering !== null
    && Boolean(state.review.queue[0]) && state.review.queue[0].id === kept.id;

/** The video's poster on the card and `said`: it is not played. */
const posterSaid = (kept, said) => replaceContent(kept.element, imageOf(kept.candidate, 'thumb'),
    buildElement('span', { className: 'review-picture-said', text: said }));

/** Ask whether the video of `kept` plays yet; asked again while it is being made and on the card (else paused). */
function askClip(kept) {
    const candidate = kept.candidate;
    const box = kept.element;
    kept.asking = true;
    api.fetch(candidatePictureUrl(candidate, 'full'), { headers: { Range: 'bytes=0-0' } }).then(async (res) => {
        if (state.review.picture !== kept) return;   // another candidate's picture kept: this poll ends
        if (res.status === 202) {
            if (Date.now() - kept.since >= PICTURE_GIVE_UP_MS) {
                kept.asking = false;
                kept.done = true;
                return posterSaid(kept, GAVE_UP);
            }
            box.querySelector('.review-picture-said').textContent = MAKING;
            setTimeout(() => {
                kept.asking = false;
                if (onCard(kept)) askClip(kept);   // not on the card: paused until pictureShown
            }, PICTURE_AGAIN_MS);
            return null;
        }
        if (!res.ok) await api.answered(res, NOT_PLAYED);
        kept.asking = false;
        kept.done = true;
        return replaceContent(box, videoOf(candidate));
    }).catch((err) => {
        if (state.review.picture !== kept) return;
        kept.asking = false;
        kept.done = true;
        posterSaid(kept, failureSaid(err, NOT_PLAYED));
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
    state.review.picture = { id: candidate.id, element, candidate, video, asking: false, done: !video, since: Date.now() };
    if (video) askClip(state.review.picture);
    return element;
}

/**
 * The card was drawn with the kept picture on it: a video's poll paused while it was off the card asks again (its ten
 * minutes counted afresh), and a video the browser paused when it was taken off the card plays again.
 */
export function pictureShown() {
    const kept = state.review.picture;
    if (!kept || !kept.video || !onCard(kept)) return;
    if (!kept.done && !kept.asking) {
        kept.since = Date.now();
        askClip(kept);
    }
    const video = kept.element.querySelector('video');
    if (video && video.paused) {
        const playing = video.play();
        if (playing && playing.catch) playing.catch(() => {});   // a browser that refuses autoplay keeps the poster
    }
}
