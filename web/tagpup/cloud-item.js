/**
 * One item of a cloud of people and keywords, as Today's (today-cloud.js), Recent's (recent-page.js) and a collection
 * open's (collections-page.js) draw it: a person by their name, a keyword by its leaf, with how many photos it is on, the
 * larger the more its `weight` (0 to 1, the page's measure over its largest), pressed while the page is narrowed to it.
 * What a press does, and what more the item holds (Today's hide), is the page's.
 */
import { buildElement } from './common/dom.js';
import { leafOf } from './common/vocabulary.js';

/** Does `source` name what `among` (a page narrowed to an item, {source, named}, or null) does? */
export function sameItem(among, source) {
    return Boolean(among) && among.source.kind === source.kind && String(among.source.value) === String(source.value);
}

/** What an item is called: a person's name, a keyword's leaf. */
export const cloudName = (item) => (item.kind === 'person' ? item.name : leafOf(item.tag));

/** The item drawn: its button (`title`, `press` on a click), then `extra` beside it. */
export function cloudItem(item, { pressed, weight, title, press, extra = null }) {
    const open = buildElement('button', {
        className: 'today-cloud-open', title, attrs: { type: 'button', 'aria-pressed': String(pressed) },
    }, [cloudName(item), ' ', buildElement('span', { className: 'today-cloud-count', text: item.count.toLocaleString() })]);
    open.style.setProperty('--weight', String(weight));
    open.addEventListener('click', press);
    return buildElement('span', { className: `today-cloud-item is-${item.kind}`, data: { kind: item.kind } }, [open, extra]);
}
