/**
 * On This Day's wall (docs/plans/on-this-day.md, cut 5a): one collage card a year, newest first, its picks as taped
 * prints, each tilted as today-treatment.js seeds it from the card's photo ids and the date (none under Calm), laid out by
 * how many there are and the first one's shape (collageOf); "+N" on the last when the year holds more, and the card's
 * grid in the Library a click away. A clip is its poster with a play mark, and plays where it is on a tap. A click on a
 * print shows it large (today-lightbox.js); its hide mark hides it from Today (today-hiding.js). A print is seen once half
 * of it has been on screen a second (web/common/usage.js).
 */
import { api } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { videoRoute } from './common/file-addresses.js';
import { COLLAGE_MAX, collageOf, cropOf, shapeOf, tiltsOf } from './common/today-treatment.js';
import { icon } from './common/icons.js';
import { usage } from './common/usage.js';
import { agoSaid } from './format.js';
import { openLightbox, pickNamed } from './today-lightbox.js';
import { hideFromToday } from './today-hiding.js';

/** A clip's poster becomes the clip, playing, with its controls. */
function play(print, pick) {
    const clip = buildElement('video', {
        className: 'today-clip',
        attrs: { controls: true, autoplay: true, playsinline: true, poster: api.image(pick.thumb), src: api.url(videoRoute(pick)) },
    });
    replaceContent(print.querySelector('.today-pic'), clip);
    print.classList.add('playing');
}

function printOf(pick, tilt, area, more) {
    const img = buildElement('img', { attrs: { alt: '', loading: 'lazy', decoding: 'async', src: api.image(pick.thumb) } });
    const [x, y] = cropOf(pick.focus, pick.width && pick.height ? pick.width / pick.height : 0, 1);
    img.style.objectPosition = `${x}% ${y}%`;
    const clip = pick.kind === 'video';
    const print = buildElement('figure', { className: clip ? 'today-print is-clip' : 'today-print', data: { id: pick.id, kind: pick.kind } }, [
        buildElement('div', { className: 'today-pic' }, [img]),
        more ? buildElement('span', { className: 'today-more', text: `+${more.toLocaleString()}` }) : null,
    ]);
    print.style.gridArea = area;
    usage.watch(print, pick.id);
    print.style.setProperty('--tilt', `${tilt}deg`);
    print.querySelector('.today-pic').addEventListener('click', () => { if (!print.classList.contains('playing')) openLightbox(pick.id); });
    const named = pickNamed(pick);
    const hide = buildElement('button', {
        className: 'today-hide', title: `Hide ${named.toLowerCase()} from Today`, attrs: { type: 'button', 'aria-label': `Hide ${named.toLowerCase()} from Today` },
    }, [icon('hide')]);
    hide.addEventListener('click', () => hideFromToday('photo', pick.id, named));
    print.append(hide);
    if (clip) {
        const button = buildElement('button', { className: 'today-play', attrs: { type: 'button', 'aria-label': 'Play the clip' } });
        button.addEventListener('click', () => play(print, pick));
        print.append(button);
    }
    return print;
}

function cardOf(card, md, treatment, seeAll) {
    const picks = card.picks.slice(0, COLLAGE_MAX);
    const tilts = tiltsOf(picks, md, treatment);
    const layout = collageOf(picks.length, shapeOf(picks[0]));
    const collage = buildElement('div', { className: 'today-collage' },
        picks.map((pick, i) => printOf(pick, tilts[i], 'abcde'[i], i === picks.length - 1 ? card.more : 0)));
    collage.style.gridTemplateAreas = layout.areas.map(row => `"${row}"`).join(' ');
    collage.style.gridTemplateColumns = layout.columns;
    collage.style.gridTemplateRows = layout.rows;
    const total = card.picks.length + card.more;
    const open = buildElement('button', {
        className: 'today-see-all', text: `See all ${total.toLocaleString()} in the Library`, attrs: { type: 'button' },
    });
    open.addEventListener('click', () => seeAll(card.window));
    return buildElement('article', { className: 'today-card', data: { year: card.year } }, [
        buildElement('header', {}, [
            buildElement('b', { text: card.year }),
            buildElement('span', { text: agoSaid(card.ago) }),
            card.title ? buildElement('span', { className: 'today-caption', text: card.title }) : null,
        ]),
        collage,
        open,
    ]);
}

/** Draw the cards of `reply` (none: an empty wall). `md` the date asked ("MM-DD"), which seeds the tilts with the ids. */
export function drawWall(reply, md, treatment, seeAll) {
    replaceContent(document.getElementById('today-wall'), ...(reply ? reply.years : []).map(card => cardOf(card, md, treatment, seeAll)));
}
