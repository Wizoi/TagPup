/**
 * The three kinds of a gathering (DECISIONS 2026-12-19, "A NEW GATHERING'S KIND IS CHOSEN FROM THREE CARDS, EACH WITH ITS
 * ICON"), the one place that says which kind a gathering is, what it is called and what its icon is: the TagPup page's Name
 * step, head, open list and Save, and the phone's review read this and no page tests `folder_name` or `planned` for a kind.
 * The keys are the Name step's choice.
 */
import { buildElement } from './dom.js';
import { icon } from './icons.js';

export const KINDS = {
    new: { title: 'A new folder', glyph: () => icon('folder-new'),
        text: 'For one event. Name the folder; TagPup makes it when you save the first photo, and everything you keep goes into it.' },
    have: { title: 'A folder you have', glyph: () => icon('folder'),
        text: 'Add more photos to a folder already in your library. Sources bring in photos from around its dates.' },
    backfill: { title: 'A backfill', glyph: () => icon('calendar-back'),
        text: 'Catch up on a stretch of time. Pick a rough date range, choose the photos, and name the folder each batch goes into as you save.' },
};

/**
 * The kind of gathering `g`, of its reply as the server shows it (gatherings._shown: `folder_name` is the folder's or the
 * planned folder's name, null for neither): a new folder not yet made, a folder, or a backfill. A held-photos entry that
 * carries only `folder_name` reads the same.
 */
export const kindOf = g => (g.planned ? 'new' : g.folder_name ? 'have' : 'backfill');

export const isBackfill = g => kindOf(g) === 'backfill';

/** The name said of gathering `g`: its folder's, or its kind's title for a backfill. */
export const kindName = g => g.folder_name || KINDS.backfill.title;

/**
 * The icon of gathering `g`'s kind, beside its name. A folder kind names the kind to a screen reader and on hover; a
 * backfill's name is its kind's title, said beside the icon already, so its mark is only a picture.
 */
export function kindMark(g) {
    const kind = KINDS[kindOf(g)];
    if (isBackfill(g)) return buildElement('span', { className: 'gather-kind', attrs: { 'aria-hidden': 'true' } }, [kind.glyph()]);
    return buildElement('span', { className: 'gather-kind', title: kind.title, attrs: { role: 'img', 'aria-label': kind.title } }, [kind.glyph()]);
}
