/**
 * Today's cloud (docs/plans/on-this-day.md, cut 5b): under the stage, the people and keywords of the photos Today shows of
 * the window drawn (GET /api/today/cloud, at most CLOUD_MAX), each the larger the more often it is on these photos than on
 * the library's (its score; none below 0) under "Sort: Stands out", the larger the more photos it is on under "Most photos"
 * (owner 2026-12-11: a "Counts" toggle only reshuffled the same sizes). A click narrows Today to the photos
 * holding the item (owner 2026-12-11: the stage, the wall and the print shown large; today-page.js narrowToday), pressed
 * while it does; a second click, or "Show all", shows them all again. A narrowed card opens the grid of its year and the
 * item, a search of both (`cloudGrid`), which holds what the card counts; a person's mark hides them from Today
 * (today-hiding.js). Numbered as Today's own reads are: only the reply to the last ask, for the library still open, is
 * drawn.
 */
import { api, libraryIn } from './common/api.js';
import { buildElement, replaceContent } from './common/dom.js';
import { icon } from './common/icons.js';
import { leafOf } from './common/vocabulary.js';
import { searchValue } from './library-source.js';
import { state } from './state.js';
import { upper } from './hooks.js';
import { hideFromToday } from './today-hiding.js';

/** The most items the desktop's cloud lists (the server's CLOUD_DESKTOP; the phone asks 15). */
export const CLOUD_MAX = 30;

const byId = (id) => document.getElementById(id);

function current(asked, library) {
    return state.today.open && asked === state.today.cloudAsked && library === libraryIn(window.location.pathname);
}

/** The grid of a window narrowed to `item` ({source}): the window and the item, a search of both. */
export function cloudGrid(window, item) {
    return { kind: 'search', value: searchValue({ all_of: [window, item.source] }), recursive: false };
}

/** Does `source` name what `among` (Today narrowed to, or null) does? */
export function sameItem(among, source) {
    return Boolean(among) && among.source.kind === source.kind && String(among.source.value) === String(source.value);
}

/** How large an item is drawn: by what it is listed by (its score, or its count under "Most photos"). */
const measure = (item) => (state.today.raw ? item.count : Math.max(item.score, 0));

function itemOf(item, top) {
    const named = item.kind === 'person' ? item.name : leafOf(item.tag);
    const pressed = sameItem(state.today.among, item.source);
    const open = buildElement('button', {
        className: 'today-cloud-open',
        title: pressed ? `Show every photo again` : `${item.tag}: ${item.count.toLocaleString()} of these photos; show only these`,
        attrs: { type: 'button', 'aria-pressed': String(pressed) },
    }, [named, ' ', buildElement('span', { className: 'today-cloud-count', text: item.count.toLocaleString() })]);
    open.style.setProperty('--weight', String(top > 0 ? measure(item) / top : 0));
    open.addEventListener('click', () => upper.narrowToday({ source: item.source, named }));
    const hide = item.kind === 'person'
        ? buildElement('button', { className: 'today-cloud-hide', attrs: { type: 'button', 'aria-label': `Hide ${named} from Today` }, title: `Hide ${named} from Today` }, [icon('hide')])
        : null;
    if (hide) hide.addEventListener('click', () => hideFromToday('person', Number(item.person.slice(3)), named));
    return buildElement('span', { className: `today-cloud-item is-${item.kind}`, data: { kind: item.kind } }, [open, hide]);
}

/** Draw the cloud the state holds: its items, the one Today is narrowed to pressed. */
export function drawCloud() {
    const { cloud, cloudFailed, raw } = state.today;
    const items = cloud ? cloud.items : [];
    byId('today-cloud-by-score').setAttribute('aria-pressed', String(!raw));
    byId('today-cloud-by-count').setAttribute('aria-pressed', String(raw));
    const { among } = state.today;
    byId('today-cloud-all').hidden = !among;
    byId('today-cloud-all').textContent = among ? `Only ${among.named} \u00b7 Show all` : '';
    byId('today-cloud').hidden = !items.length && !cloudFailed && !among;
    if (cloudFailed) return replaceContent(byId('today-cloud-items'), buildElement('p', { className: 'today-cloud-said', text: cloudFailed }));
    const top = Math.max(0, ...items.map(measure));
    return replaceContent(byId('today-cloud-items'), ...items.map(item => itemOf(item, top)));
}

/** Ask the cloud of the window Today drew (none: no cloud); drawn only if it is still the last asked, of this library. */
export function askCloud() {
    const asked = ++state.today.cloudAsked;
    const library = libraryIn(window.location.pathname);
    const window_ = state.today.reply && state.today.reply.window;
    if (!window_) {
        state.today.cloud = null;
        state.today.cloudFailed = '';
        drawCloud();
        return Promise.resolve();
    }
    return api.fetch(`/api/today/cloud?window=${encodeURIComponent(window_.value)}&raw=${state.today.raw ? 1 : 0}&limit=${CLOUD_MAX}`)
        .then(res => api.answered(res, 'The cloud could not be read.'))
        .then(cloud => {
            if (!current(asked, library)) return;
            state.today.cloud = cloud;
            state.today.cloudFailed = '';
            drawCloud();
        }, err => {
            if (!current(asked, library)) return;
            state.today.cloud = null;
            state.today.cloudFailed = err && err.said ? err.message : 'The cloud could not be read: the server did not answer.';
            drawCloud();
        });
}

/** "Sort": the cloud by how particular to these photos each is, or by how many photos each is on; "Show all". */
export function wireCloud() {
    const sortBy = (raw) => () => {
        if (state.today.raw === raw) return;
        state.today.raw = raw;
        askCloud();
    };
    byId('today-cloud-by-score').addEventListener('click', sortBy(false));
    byId('today-cloud-by-count').addEventListener('click', sortBy(true));
    byId('today-cloud-all').addEventListener('click', () => upper.narrowToday(null));
}
