/**
 * Recent's stage (docs/plans/recent-redesign.md, cut A), in Home's look (today.css, today-stage.js): the newest folders,
 * up to STAGE_FOLDERS, one a slide, full bleed: its cover (the photo Today would pick of it) over the blurred fill of its
 * own colours, Ken Burns towards its faces, a collage of its next picks as taped prints beside it, and on the band of its
 * colour its chip, its name without the date, its dates and count, and its three actions (recent-wall.js actionsOf). The
 * next folder after SLIDE_MS; under Calm (reduced motion) no Ken Burns, no turning and no tilt (cssOf). The thumbnail is
 * shown first and the 1,600 px copy swapped in once it has loaded. A folder of clips alone shows its poster.
 *
 * The cover on show is seen (web/common/usage.js usage.shown) while nothing is over the stage (the slideshow, the Share
 * sheet), never opened: the stage turns by itself; a clip's poster is not counted.
 */
import { buildElement, replaceContent } from './common/dom.js';
import { photoFileUrl } from './common/file-addresses.js';
import { SLIDE_MS, tiltsOf } from './common/today-treatment.js';
import { paletteOf } from './common/today-colours.js';
import { exportIsOpen } from './common/today-export.js';
import { slideshowIsOpen } from './common/slideshow.js';
import { usage } from './common/usage.js';
import { folderPicture, spanSaid, whenChip } from './common/recent-folders.js';
import { actionsOf } from './recent-wall.js';
import { countSaid } from './format.js';
import { state } from './state.js';

/** The newest folders the stage turns through. */
export const STAGE_FOLDERS = 3;
/** The prints beside the cover. */
const PRINTS = 3;
const HERO_PX = 1600;

const byId = (id) => document.getElementById(id);

/** The photo id slide `at` shows large, or null (none, or a clip's poster). */
function coverId(at) {
    const folder = state.recent.slides[at];
    const cover = folder && folder.picks[0];
    return cover && cover.kind !== 'video' ? cover.id : null;
}

function slideOf(folder) {
    const [cover, ...rest] = folder.picks;
    const stage = byId('recent-stage');
    const img = folderPicture(cover, stage.clientHeight ? stage.clientWidth / stage.clientHeight : 1.6, 'today-hero');
    img.removeAttribute('loading');
    img.addEventListener('load', () => {
        const { colours, fill } = paletteOf(img, () => document.createElement('canvas'));
        colours.forEach((value, i) => slide.style.setProperty(`--today-band-${i + 1}`, value));
        slide.style.setProperty('--today-fill', `url("${fill}")`);
        if (slide.classList.contains('on')) stage.style.setProperty('--today-band', colours[2]);
    }, { once: true });
    const prints = rest.slice(0, PRINTS);
    const tilts = tiltsOf(prints, String(folder.newest).slice(5, 10), state.recent.treatment);
    const slide = buildElement('div', { className: 'today-slide', data: { path: folder.path } }, [
        buildElement('div', { className: 'today-fill' }), img,
        prints.length ? buildElement('div', { className: 'recent-prints' }, prints.map((pick, i) => {
            const print = buildElement('figure', { className: 'today-print' }, [buildElement('div', { className: 'today-pic' }, [folderPicture(pick, 4 / 3)])]);
            print.style.setProperty('--tilt', `${tilts[i]}deg`);
            return print;
        })) : null,
    ]);
    return slide;
}

/** The 1,600 px copy of slide `at`'s cover, once a slide; a clip's poster stays. */
function enlarge(at) {
    const slide = byId('recent-slides').children[at];
    const folder = state.recent.slides[at];
    if (!slide || !folder || slide.dataset.large || folder.picks[0].kind === 'video') return;
    slide.dataset.large = '1';
    const large = new Image();
    large.addEventListener('load', () => {
        const img = slide.querySelector('.today-hero');
        if (img && img.isConnected) img.src = large.src;
    }, { once: true });
    large.src = photoFileUrl(folder.picks[0], HERO_PX);
}

/** Show slide `at`: its words, its actions, its dot, the large copy, and the timer to the next. */
export function showSlide(at) {
    const slides = state.recent.slides;
    if (!slides.length) return;
    state.recent.at = at;
    clearTimeout(state.recent.timer);
    [...byId('recent-slides').children].forEach((slide, i) => slide.classList.toggle('on', i === at));
    [...byId('recent-dots').children].forEach((dot, i) => {
        dot.classList.toggle('on', i === at);
        dot.classList.toggle('done', i < at);
    });
    const folder = slides[at];
    const shown = byId('recent-slides').children[at];
    byId('recent-stage').style.setProperty('--today-band', shown.style.getPropertyValue('--today-band-3') || 'var(--scrim)');
    byId('recent-ago').textContent = at === 0 ? `Newest · ${whenChip(folder.newest, state.recent.today)}` : whenChip(folder.newest, state.recent.today);
    byId('recent-title').textContent = folder.title;
    byId('recent-line').textContent = `${spanSaid(folder.newest, folder.oldest)} · ${countSaid(folder.count)}`;
    replaceContent(byId('recent-stage-actions'), ...actionsOf(folder, 'today-pill', { today: state.recent.today, open: () => state.recent.opener(folder) }));
    enlarge(at);
    if (coverId(at) !== null && !slideshowIsOpen() && !exportIsOpen()) usage.shown(coverId(at));
    if (!state.recent.calm && slides.length > 1) state.recent.timer = setTimeout(() => showSlide((at + 1) % slides.length), SLIDE_MS);
}

/** Stop the stage's turning (Recent closed, or drawn again). */
export function stopStage() {
    clearTimeout(state.recent.timer);
    state.recent.timer = null;
}

/** Draw the stage of the first STAGE_FOLDERS of `folders` (none: an empty stage); `open(folder)` opens one in Browse. */
export function drawStage(folders, open) {
    stopStage();
    state.recent.opener = open;
    state.recent.slides = folders.filter(folder => folder.picks.length).slice(0, STAGE_FOLDERS);
    const slides = state.recent.slides;
    replaceContent(byId('recent-slides'), ...slides.map(slideOf));
    replaceContent(byId('recent-dots'), ...slides.map((folder, i) => {
        const dot = buildElement('button', { attrs: { type: 'button', 'aria-label': folder.title } }, [buildElement('span')]);
        dot.addEventListener('click', () => showSlide(i));
        return dot;
    }));
    byId('recent-stage').classList.toggle('empty', !slides.length);
    if (!slides.length) {
        ['recent-ago', 'recent-title', 'recent-line'].forEach(id => { byId(id).textContent = ''; });
        replaceContent(byId('recent-stage-actions'));
        return;
    }
    showSlide(0);
}
