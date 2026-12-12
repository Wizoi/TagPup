/**
 * On This Day's stage (docs/plans/on-this-day.md, cut 5a): one photo a year, full bleed, newest year first from the
 * hero's. Each is shown first as its 300 px thumbnail -- the copy the browser holds from the grid -- and swapped for the
 * 1,600 px copy, asked by its path, once that has loaded; a copy that never comes (a share asleep) leaves the thumbnail,
 * said by nothing. The hero's colours and its blurred fill are made from the thumbnail (today-colours.js); the motion is
 * the treatment's (today-treatment.js, as CSS variables on the page): Ken Burns towards the faces, the next year after
 * SLIDE_MS; none of it under Calm; nothing follows the pointer (#4086). A clip is never on the stage. The photo on show
 * is opened (web/common/usage.js) while nothing is over the stage (a print shown large, the Share sheet), and closed when
 * the stage stops.
 */
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { photoFileUrl } from './common/file-addresses.js';
import { SLIDE_MS, STAGE_YEARS, cropOf } from './common/today-treatment.js';
import { paletteOf } from './common/today-colours.js';
import { exportIsOpen } from './common/today-export.js';
import { usage } from './common/usage.js';
import { agoSaid } from './format.js';
import { state } from './state.js';

/** The long side of the copy the stage swaps in for the thumbnail (desktop; the phone asks 1,080). */
const HERO_PX = 1600;

const byId = (id) => document.getElementById(id);

/** The stage's years: each card's best photo (its first pick that is not a clip), from the hero's year on, at most STAGE_YEARS. */
export function heroesOf(reply) {
    const slides = reply.years.map(card => ({ card, pick: card.picks.find(pick => pick.kind !== 'video') }))
        .filter(slide => slide.pick);
    const first = Math.max(0, slides.findIndex(slide => slide.pick.id === reply.hero));
    return [...slides.slice(first), ...slides.slice(0, first)].slice(0, STAGE_YEARS);
}

/** The colours of `slide`'s thumbnail, once it has loaded: its bands and its fill, kept on the slide. */
function colour(slide, img) {
    const { colours, fill } = paletteOf(img, () => document.createElement('canvas'));
    colours.forEach((value, i) => slide.style.setProperty(`--today-band-${i + 1}`, value));
    slide.style.setProperty('--today-fill', `url("${fill}")`);
    if (slide.classList.contains('on')) byId('today-stage').style.setProperty('--today-band', colours[2]);
}

function slideOf({ pick }) {
    const img = buildElement('img', { className: 'today-hero', attrs: { alt: '', decoding: 'async', src: api.image(pick.thumb) } });
    const slide = buildElement('div', { className: 'today-slide', data: { id: pick.id } }, [buildElement('div', { className: 'today-fill' }), img]);
    const stage = byId('today-stage');
    const [x, y] = cropOf(pick.focus, pick.width && pick.height ? pick.width / pick.height : 0,
        stage.clientHeight ? stage.clientWidth / stage.clientHeight : 0);
    slide.style.setProperty('--focus-x', `${x}%`);
    slide.style.setProperty('--focus-y', `${y}%`);
    img.addEventListener('load', () => colour(slide, img), { once: true });
    return slide;
}

/** The 1,600 px copy of slide `at`, swapped in once it has loaded; asked once a slide. */
function enlarge(at) {
    const slide = byId('today-slides').children[at];
    const shown = state.today.slides[at];
    if (!slide || !shown || slide.dataset.large) return;
    slide.dataset.large = '1';
    const large = new Image();
    large.fetchPriority = 'high';   // the picture on show, ahead of the other slides' thumbnails and the wall's (#4115)
    large.addEventListener('load', () => {
        const img = slide.querySelector('.today-hero');
        if (img && img.isConnected) img.src = large.src;
    }, { once: true });
    large.src = photoFileUrl(shown.pick, HERO_PX);
}

/** Show slide `at`: its year's words, its dot, the large copy of it and of the next, and the timer to the next. */
export function showSlide(at) {
    const slides = state.today.slides;
    if (!slides.length) return;
    state.today.at = at;
    clearTimeout(state.today.timer);
    const stage = byId('today-stage');
    [...byId('today-slides').children].forEach((slide, i) => slide.classList.toggle('on', i === at));
    [...byId('today-dots').children].forEach((dot, i) => {
        dot.classList.toggle('on', i === at);
        dot.classList.toggle('done', i < at);
    });
    const { card } = slides[at];
    const shown = byId('today-slides').children[at];
    stage.style.setProperty('--today-band', shown.style.getPropertyValue('--today-band-3') || 'var(--scrim)');
    byId('today-ago').textContent = agoSaid(card.ago);
    byId('today-line').textContent = card.title ? `${card.year} · ${card.title}` : String(card.year);
    enlarge(at);
    enlarge((at + 1) % slides.length);
    if (!state.today.lightbox && !exportIsOpen()) usage.opened(slides[at].pick.id);
    if (!state.today.calm && slides.length > 1) state.today.timer = setTimeout(() => showSlide((at + 1) % slides.length), SLIDE_MS);
}

/** Stop the stage's turning (Today closed, or drawn again). */
export function stopStage() {
    clearTimeout(state.today.timer);
    state.today.timer = null;
    const shown = state.today.slides[state.today.at];
    if (shown) usage.closed(shown.pick.id);
}

/** Draw the stage of `reply` (none: an empty stage), on slide 0. */
export function drawStage(reply) {
    stopStage();
    state.today.slides = reply ? heroesOf(reply) : [];
    const slides = state.today.slides;
    replaceContent(byId('today-slides'), ...slides.map(slideOf));
    replaceContent(byId('today-dots'), ...slides.map((slide, i) => {
        const dot = buildElement('button', { attrs: { type: 'button', 'aria-label': `${slide.card.year}, ${agoSaid(slide.card.ago)}` } }, [buildElement('span')]);
        dot.addEventListener('click', () => showSlide(i));
        return dot;
    }));
    byId('today-stage').classList.toggle('empty', !slides.length);
    if (!slides.length) {
        byId('today-ago').textContent = '';
        byId('today-line').textContent = '';
        return;
    }
    showSlide(0);
}
