/**
 * A candidate's picture in the Gather view: the one place the review asks for it (GET /api/gather/picture, by the
 * candidate's id alone; docs/SPEC_TAGPUP_GUI.md). `thumb` is a card's (a photo's small picture, a video's poster),
 * `full` the details panel's (a photo at most 2048 px, a video what a browser plays). A video's poster or playable copy
 * still being made answers 202 `{under_way}`: the picture says it is being made and is asked for again until it is
 * there, while it is shown. Anything else that fails is the kind of file, with the server's sentence for a video that
 * cannot be played. An imported candidate's file is no longer held, nor a finished gathering's: neither is asked.
 */
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { icon } from './common/icons.js';

/** How long a picture being made waits before it is asked for again. */
export const MADE_AGAIN_MS = 3000;

const pictureUrl = (candidate, view) => api.url(`/api/gather/picture?candidate=${candidate.id}&view=${view}`);

function noPicture(candidate, said = '') {
    return buildElement('div', { className: 'gather-picture gather-no-picture', attrs: said ? { title: said } : {} },
        [candidate.kind === 'video' ? icon('play') : icon('photo'), said ? buildElement('span', { text: said }) : null]);
}

/**
 * `media` (an <img> or <video>) shows `url`; when it fails, the server is asked why: a 202 shows "Being made..." and
 * asks again, anything else puts the kind of file (and the server's sentence) in its place. A picture no longer shown
 * is not asked again.
 */
function shown(media, url, candidate) {
    const frame = buildElement('div', { className: 'gather-frame' }, [media]);
    let tries = 0;
    media.addEventListener('error', () => {
        api.fetch(url, { headers: { Range: 'bytes=0-0' } }).then(res => {
            if (res.status === 202) return { making: true };
            return res.json().then(body => ({ said: (body && body.error) || '' }), () => ({ said: '' }));
        }, () => ({ said: '' })).then(({ making, said }) => {
            if (!frame.isConnected) return;
            if (!making) {
                frame.replaceWith(noPicture(candidate, said));
                return;
            }
            frame.classList.add('gather-making');
            frame.dataset.making = 'Being made...';
            setTimeout(() => {
                if (!frame.isConnected) return;
                tries += 1;
                frame.classList.remove('gather-making');
                media.setAttribute('src', `${url}&again=${tries}`);
            }, MADE_AGAIN_MS);
        });
    });
    media.setAttribute('src', url);
    return frame;
}

const held = (candidate, gathering) => candidate.status !== 'imported' && !(gathering && gathering.finished_at);

/** The card's picture of `candidate`, of `gathering`: its thumb (a video's poster), or the kind of file. */
export function candidatePicture(candidate, gathering) {
    if (!held(candidate, gathering)) return noPicture(candidate);
    const img = buildElement('img', { className: 'gather-picture', attrs: { alt: '', loading: 'lazy' } });
    const frame = shown(img, pictureUrl(candidate, 'thumb'), candidate);
    if (candidate.kind === 'video') frame.append(buildElement('span', { className: 'gather-play', attrs: { 'aria-label': 'Video' } }, [icon('play')]));
    return frame;
}

/** The details panel's view of `candidate`: the photo at its full view, or the video playing. */
export function candidateFull(candidate, gathering) {
    if (!held(candidate, gathering)) return null;
    const media = candidate.kind === 'video'
        ? buildElement('video', { className: 'gather-full', attrs: { controls: '', preload: 'metadata' } })
        : buildElement('img', { className: 'gather-full', attrs: { alt: candidate.original_name } });
    return shown(media, pictureUrl(candidate, 'full'), candidate);
}
