// TagPup's page: a gathering's view in the library's grid (docs/plans/gather-redesign.md, V1), the parts library-source.js
// asks of it: its address, what it shows (Show and Set aside, which the server narrows by: services.library_view.SHOWS,
// ASIDE) and whose its cards are. Its candidates are their ids negated; it is shown by itself, never in a union or a search.

/** What a gathering's view shows (Show), and which set aside it shows alone (Set aside). */
export const GATHERING_SHOWS = ['all', 'undecided', 'kept', 'rejected', 'saved'];
export const GATHERING_ASIDE = ['library', 'dates', 'near'];
/** The one field a gathering is sorted by (services.library_view.GATHERING_ORDERS: Date Taken, either way; #5088). */
export const GATHERING_FIELDS = ['taken'];

/**
 * Is this id of a view a gathering's candidate (gathering_ids: its id negated)? A candidate is no photo of the library: no
 * library route is asked of it (grid.js gives its card no path, heart, face mark, usage or file; opened, it is its own
 * picture in the library's zoom, gathering-decide.js; a gathering's view has no Selection details panel, selection.js,
 * and offers only the verbs whose row names it, verbs.js; the server refuses a gathering as a selection's source,
 * services.library_view SHOWN_ALONE).
 */
export const isCandidate = (id) => Number(id) < 0;

/** A candidate's own picture (gather_routes /api/gather/picture): as large as it is shown (view full), or a video's poster
 * (view thumb; what a browser plays of it is its full). */
export const candidatePicture = (candidate, view = 'full') => `/api/gather/picture?candidate=${candidate}&view=${view}`;

/** How many of a gathering's (GET /api/gather/one's) candidates hold `status` (pending, approved, rejected, imported,
 * duplicate); 0 for none, or no gathering. */
export const count = (gathering, status) => ((gathering && gathering.counts) || {})[status] || 0;

/** The photos a gathering brought that are new to the library and not saved yet, set aside or not: the head's "N new",
 * the Cancel dialog's and the Select step's. A duplicate is not new. */
export const newOnes = gathering => count(gathering, 'pending') + count(gathering, 'approved') + count(gathering, 'rejected');

/** Every candidate a gathering holds: new, saved, or one the library has: the Select step's "N gathered". */
export const heldOnes = gathering => newOnes(gathering) + count(gathering, 'imported') + count(gathering, 'duplicate');

/** A gathering is shown oldest first unless its address names an order: the order an address naming none opens in. */
export const GATHERING_ORDER = 'taken';

/** A gathering's view as its address names it, or { error }: its id, by Date Taken alone (oldest first when the address
 * names no order: a bookmark, a link and every way in open it alike), and what it shows; with no value the Name step of a
 * new one (`naming`: gathering-name.js), which holds no candidate and asks the server for none, opened for `folder` by a
 * folder's Gather photos for this folder (gather-folder.js). `media` none: the navigator's (openLibraryView). */
export function gatheringOf(params, media) {
    const value = (params.get('value') || '').trim();
    const order = params.get('order') || GATHERING_ORDER;
    if (!value) {
        const folder = (params.get('folder') || '').trim();
        return { kind: 'gathering', value: null, naming: true, folder, recursive: false, order: GATHERING_ORDER, media, show: 'all', aside: '' };
    }
    if (!/^[1-9][0-9]{0,17}$/.test(value)) return { error: 'This address names a gathering without saying which.' };
    if (order !== 'taken' && order !== 'taken-desc') return { error: 'A gathering is shown by Date Taken.' };
    const show = params.get('show') || 'all';
    const aside = params.get('aside') || '';
    if (!GATHERING_SHOWS.includes(show) || (aside && !GATHERING_ASIDE.includes(aside))) {
        return { error: 'This address shows a part of a gathering that TagPup does not know.' };
    }
    return { kind: 'gathering', value, recursive: false, order, media, show, aside };
}

/** What a gathering's view shows, as its address and its ids request name it, and the folder its Name step was opened
 * for: [[name, value]], none at the defaults. */
export function gatheringParts(spec) {
    if (spec.kind !== 'gathering') return [];
    return [['folder', spec.value ? '' : spec.folder || ''], ['show', spec.show && spec.show !== 'all' ? spec.show : ''],
        ['aside', spec.aside || '']].filter(([, value]) => value);
}

/** A gathering is the view that is open, its Name step too (the navigator is hidden for both). */
export function gatheringOpen(lib) {
    return Boolean(lib && !lib.invalid && lib.kind === 'gathering');
}

/** The gathering open, made: not its Name step, which holds nothing yet to show, filter or select. */
export function gatheringMade(lib) {
    return gatheringOpen(lib) && !lib.naming;
}

/** A view's Show and Set aside, for a menu that reopens it in another order or filter: {} for the library's. */
export function gatheringShown(lib) {
    return lib.kind === 'gathering' ? { show: lib.show, aside: lib.aside } : {};
}

/**
 * A gathering's count, in its filter strip (library-source.js viewCountSaid): what its grid shows (its candidates are no
 * photos of the library), of how many of either kind (`withOf`, under Photos or Videos), and with no Set aside chosen what
 * that leaves out, as the server counted it (gathering_ids `set_aside`): "16 shown, 1 outside the dates", so it is not read
 * against the head's "17 new" (status counts) as one number.
 */
export function gatheringCountSaid(lib, withOf) {
    let said = `${lib.total.toLocaleString()} shown`;
    if (withOf) said += ` (of ${lib.of.toLocaleString()})`;
    const aside = (!lib.aside && lib.setAside) || {};
    if (aside.dates) said += `, ${aside.dates.toLocaleString()} outside the dates`;
    if (aside.library) said += `, ${aside.library.toLocaleString()} already in the library`;
    return said;
}

/** Whose cards a view's batch asks for: a gathering's are its own (its candidates by their ids negated), '' for the library's. */
export function cardsWhose(lib) {
    return lib.kind === 'gathering' ? `kind=gathering&value=${encodeURIComponent(lib.value)}&` : '';
}
