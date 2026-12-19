// TagPup's page: a library view's photos -- the grid's second kind of source (docs/ARCHITECTURE.md,
// phase 9b-2). A folder on disk is walked and every photo's record is in the page; a view of the
// library is up to 200,000 photos, so the page holds only their ORDER (`ids`, one array, from
// GET /api/library/ids) and, for the photos near the window, their cards (GET /api/library/cards).
//
// The grid asks the three questions of its source interface -- count(), recordAt(i), indexOfKey(key) --
// and `recordAt` answers at once: the card if it is held, else a placeholder with the same stable key,
// asking for the cards around the window. A request is made at most every FETCH_DELAY_MS, for the
// window as it is THEN (a scroll that flies past asks for nothing it has left behind), two at a time,
// and one the window has left is cancelled. A batch that fails is tried once more and then given up:
// the placeholder says so and Refresh view tries again. Cards are kept by id, the last-used ones, at
// most CARDS_KEPT: the far ones go.
//
// Everything a view holds is the view object (newLibrary); this module has no state of its own. What
// the view asks of the page that shows it is the view's `host`: the desktop page's is DESKTOP (the view
// is `state.library`, state.js), the phone's is its Grid's (mobile-grid.js). A view that is closed or
// replaced is told apart from the one a reply was asked for by the object itself: a reply for a view its
// page no longer shows is dropped.
import { api } from './common/api.js';
import { baseName, pathKey } from './common/paths.js';
import { leafOf } from './common/vocabulary.js';
import { upper } from './hooks.js';
import { state } from './state.js';
import { forgetSelectedIds, newIdSelection, reconcileIdSelection } from './selected.js';
import { dropFromMonths } from './date-strip.js';

/**
 * The kinds a view is, as GET /api/library/ids names them: the sources a navigator row holds -- `keyword_only` a keyword's
 * node without the nodes under it, `year_other` the photos of a year whose date names no month of it, `untagged` the photos
 * with no keyword (#2837; no value, as `all`), `day` a window of month-days across a span of years (On This Day:
 * "12-27..01-02,1990..2025", the server's services.library_view.day_of) -- and `any_of`, the
 * union of a list of them (the rows selected together, #672; its value is the list, each { kind, value, recursive }) -- and
 * `search` (phase 9e): its value { all_of, any_of, none_of, words }, three lists of sources and the words typed (search.js) --
 * and `gathering` (docs/plans/gather-redesign.md, V1): its value a gathering's id, its candidates (each by its id negated) and
 * its folder's photos, narrowed by the server by `show` and `aside` (GATHERING_SHOWS, GATHERING_ASIDE); shown by itself, never
 * in a union or a search.
 */
export const LIBRARY_KINDS = ['all', 'folder', 'keyword', 'person', 'year', 'month', 'keyword_only', 'year_other', 'untagged', 'day', 'any_of', 'search', 'gathering'];
/** The kinds a union holds. */
export const MEMBER_KINDS = LIBRARY_KINDS.filter(kind => kind !== 'any_of' && kind !== 'search' && kind !== 'gathering');
/** What a gathering's view shows (Show), and which set aside it shows alone (Set aside): services.library_view.SHOWS, ASIDE. */
export const GATHERING_SHOWS = ['all', 'undecided', 'kept', 'rejected'];
export const GATHERING_ASIDE = ['library', 'dates', 'near'];
/** The kinds that name no value: the whole library, and the photos with no keyword. */
const VALUELESS = ['all', 'untagged'];
/** How the page names the photos with no keyword, said once: the navigator's row, the picker's entry, the chip, the view's label. */
export const UNTAGGED = {
    label: 'No tag', title: 'Photos with no tag in the tag tree', member: 'no tag', view: 'Photos with no tag',
    what: 'photos with no tag', words: ['no tag', 'untagged'],
    spec: () => ({ kind: 'untagged', value: null, recursive: false }),
};
/** A search's lists, in the order its address names them (the contract of phase 9e-1); `words` follows them. */
export const SEARCH_LISTS = ['all_of', 'any_of', 'none_of'];
/** The longest text of words a search reads (services.library_view.MAX_WORDS). */
export const MAX_WORDS = 500;
/** The most sources a union holds: as the server takes (services.library_view.MAX_MEMBERS). */
export const MAX_MEMBERS = 1000;
/**
 * The longest query an address of a view may have, in characters as it is sent (percent-encoded): the page's own address is
 * read by the same server, which reads at most 262,144 bytes of a request's first line and headers, so a longer one could
 * be shown but never reloaded or bookmarked. A union is asked of the server in a body, which has no such limit (#696):
 * this, not the 1,000 sources, is the limit that bites for long paths (about 1,000 rows of short ones, 400 of a share's).
 */
export const MAX_ADDRESS = 100000;

/**
 * The orders a view is read in (#671, #714), as the address and the server name them: a field and, `-desc`, the direction --
 * by Date Taken (photos with none after the dated ones, either way), by file name, by caption (photos with none after the
 * captioned ones, either way), or by file size (the owner, 2026-11-12: Videos and Largest first are the biggest clips first).
 * `taken-desc` (newest first; the owner, 2026-12-12) is the order an address naming none has, here and at the server.
 */
export const LIBRARY_ORDERS = ['taken', 'taken-desc', 'name', 'name-desc', 'caption', 'caption-desc', 'size', 'size-desc'];
export const DEFAULT_ORDER = 'taken-desc';
/**
 * The fields a view is sorted by, as Sort by's menu names them and in its order (sort-menu.js); `ways`, how a field's two
 * directions are said when "ascending" and "descending" say less; `first: 'desc'`, chosen it starts descending (owner,
 * 2026-12-12). The order `caption` (view_rules.json) is by the title: the photo's caption is another value (fields.caption_of).
 */
export const SORT_FIELDS = [
    { field: 'taken', label: 'Date Taken', first: 'desc' }, { field: 'caption', label: 'Title' }, { field: 'name', label: 'File name' },
    { field: 'size', label: 'File size', ways: ['smallest first', 'largest first'], first: 'desc' },
];

/** { field, descending } of an order (one that is none is the default). */
export function orderParts(order) {
    const known = LIBRARY_ORDERS.includes(order) ? order : DEFAULT_ORDER;
    return { field: known.replace(/-desc$/, ''), descending: known.endsWith('-desc') };
}

/** The order of a field, either way. */
export function orderOf(field, descending) {
    return `${field}${descending ? '-desc' : ''}`;
}

/** How a field's direction is said: "ascending", or the field's own words ("largest first"). */
export function directionLabel(field, descending) {
    const named = SORT_FIELDS.find(each => each.field === field);
    return ((named && named.ways) || ['ascending', 'descending'])[descending ? 1 : 0];
}

/** What an order is called: "Date Taken, ascending", "File size, largest first". */
export function orderLabel(order) {
    const { field, descending } = orderParts(order);
    const named = SORT_FIELDS.find(each => each.field === field);
    return `${named ? named.label : field}, ${directionLabel(field, descending)}`;
}

/**
 * What a view shows of its source (the owner, 2026-11-08): its photos and videos both, its photos alone or its videos alone, as
 * the address and GET /api/library/ids name it (`media`; none for both). Both is what an address that names none shows, and what
 * a page loaded or reloaded opens on (library-view.js openViewFromAddress).
 */
export const LIBRARY_MEDIA = ['both', 'photo', 'video'];
export const DEFAULT_MEDIA = 'both';
/** What Show's menu calls each (filter-menu.js). */
export const MEDIA_CHOICES = [{ media: 'both', label: 'Both' }, { media: 'photo', label: 'Photos' }, { media: 'video', label: 'Videos' }];

/** What a view's `media` is called: "Both", "Photos", "Videos". */
export function mediaLabel(media) {
    return (MEDIA_CHOICES.find(each => each.media === media) || MEDIA_CHOICES[0]).label;
}

/** Cards in one request: the most the server answers (tagpup.services.library_view.MAX_CARDS; tests/fixtures/view_rules.json). */
export const BATCH = 200;
/** Cards the page keeps: the least recently used go. Not the server's cap on a request (BATCH). */
export const CARDS_KEPT = 2000;
/**
 * How long the window must stand still before its cards are asked for: a scroll that flies past asks for
 * nothing it leaves behind. A scroll that never stops is answered every MAX_REARMS delays all the same.
 */
export const FETCH_DELAY_MS = 100;
export const MAX_REARMS = 5;
/** Requests for cards under way at once. */
export const MAX_IN_FLIGHT = 2;
/** A card's batch fails this many times and its placeholder gives up. */
export const MAX_TRIES = 2;
/** After a failure, before the one more try. */
export const RETRY_MS = 2000;
/** The longest value an address may name. */
export const MAX_VALUE = 1000;

const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/;
const YEAR = /^\d{1,4}$/;
/** A `day` window as the server spells it: the month-days from and to, the years from and to. */
const DAY = /^(\d{2})-(\d{2})\.\.(\d{2})-(\d{2}),(\d{1,4})\.\.(\d{1,4})$/;

// ---- The address ----------------------------------------------------------------------

/**
 * The view an address names: null when it names none (`?view=` is absent), else { kind, value,
 * recursive }, or { error } when it names something that cannot be a view -- a sentence for the page
 * to show, never an exception.
 */
export function viewSpecFromSearch(search) {
    const params = new URLSearchParams(search || '');
    if (!params.has('view')) return null;
    const kind = params.get('view') || '';
    if (!LIBRARY_KINDS.includes(kind)) {
        return { error: `This address names a view of the library (“${kind.slice(0, 40)}”) that TagPup does not know. `
            + `The kinds are ${LIBRARY_KINDS.join(', ')}.` };
    }
    const order = params.get('order') || DEFAULT_ORDER;
    if (!LIBRARY_ORDERS.includes(order)) {
        return { error: `This address names an order (“${order.slice(0, 40)}”) that TagPup does not know. The orders are ${LIBRARY_ORDERS.join(', ')}.` };
    }
    const media = params.get('media') || DEFAULT_MEDIA;
    if (!LIBRARY_MEDIA.includes(media)) {
        return { error: `This address shows a kind of item (“${media.slice(0, 40)}”) that TagPup does not know. The kinds are photo and video.` };
    }
    if (VALUELESS.includes(kind)) return { kind, value: null, recursive: false, order, media };
    if (kind === 'any_of') {
        const members = unionFromText(params.get('value') || '');
        return members.error ? members : { kind, value: members, recursive: false, order, media };
    }
    if (kind === 'search') {
        const value = searchFromText(params.get('value') || '');
        return value.error ? value : { kind, value, recursive: false, order, media };
    }
    if (kind === 'gathering') return gatheringOf(params, order, media);
    const found = memberOf(kind, params.get('value'), ['1', 'true', 'yes'].includes((params.get('recursive') || '').toLowerCase()));
    return found.error ? found : { ...found, order, media };
}

/** A gathering's view as its address names it, or { error }: its id, and what it shows (GATHERING_SHOWS, GATHERING_ASIDE). */
function gatheringOf(params, order, media) {
    const value = (params.get('value') || '').trim();
    if (!/^[1-9][0-9]{0,17}$/.test(value)) return { error: 'This address names a gathering without saying which.' };
    if (order !== 'taken' && order !== 'taken-desc') return { error: 'A gathering is shown by Date Taken.' };
    const show = params.get('show') || 'all';
    const aside = params.get('aside') || '';
    if (!GATHERING_SHOWS.includes(show) || (aside && !GATHERING_ASIDE.includes(aside))) {
        return { error: 'This address shows a part of a gathering that TagPup does not know.' };
    }
    return { kind: 'gathering', value, recursive: false, order, media, show, aside };
}

/** One source as an address or a union names it: { kind, value, recursive }, or { error } saying why it is none. */
function memberOf(kind, raw, recursive) {
    if (!MEMBER_KINDS.includes(kind)) return { error: `A view of the library cannot hold “${String(kind).slice(0, 40)}”.` };
    if (VALUELESS.includes(kind)) return { kind, value: null, recursive: false };
    const value = (raw === null || raw === undefined ? '' : String(raw)).trim();
    if (!value) return { error: `This address names a ${kind} view without saying which.` };
    if (value.length > MAX_VALUE) return { error: `This address names a ${kind} too long to be one.` };
    if ((kind === 'year' || kind === 'year_other') && !YEAR.test(value)) return { error: 'A year is written as 2024.' };
    if (kind === 'month' && !MONTH.test(value)) return { error: 'A month is written as 2024-06.' };
    if (kind === 'day' && !DAY.test(value)) return { error: 'A day is written as 12-27..01-02,1990..2025.' };
    return { kind, value, recursive: kind === 'folder' && Boolean(recursive) };
}

/** The sources a union's JSON names, or { error }: a list of at least two and at most MAX_MEMBERS, none a union. */
function unionFromText(text) {
    if (!text.trim()) return { error: 'This address names a view of several rows without saying which.' };
    if (text.length > MAX_ADDRESS) return { error: 'This address names more rows than a view can show at once.' };
    let found;
    try {
        found = JSON.parse(text);
    } catch (err) {
        return { error: 'This address names a view of several rows that cannot be read.' };
    }
    if (!Array.isArray(found) || found.length === 0) return { error: 'This address names a view of several rows that cannot be read.' };
    return unionMembers(found);
}

/** The sources of a union's list, or { error }: at most MAX_MEMBERS, none a union. */
function unionMembers(found) {
    if (found.length > MAX_MEMBERS) return { error: `This address names ${found.length.toLocaleString()} rows; a view shows at most ${MAX_MEMBERS.toLocaleString()} at once.` };
    const members = [];
    for (const each of found) {
        const member = each && typeof each === 'object' ? memberOf(each.kind, each.value, each.recursive) : { error: 'This address names a view of several rows that cannot be read.' };
        if (member.error) return member;
        members.push(member);
    }
    return members;
}

/** One source as its JSON holds it: short, `recursive` only where it is true; a union (in a search's lists) its sources so. */
function memberJson(m) {
    if (m.kind === 'any_of') return { kind: m.kind, value: (Array.isArray(m.value) ? m.value : []).map(memberJson) };
    return m.recursive ? { kind: m.kind, value: m.value, recursive: true } : { kind: m.kind, value: m.value };
}

/** A union's sources as its JSON holds them. */
function unionText(members) {
    return JSON.stringify(members.map(memberJson));
}

// ---- A search (phase 9e) ----------------------------------------------------------------

/** The text of the words a search asks: its blanks made single, trimmed. */
export function searchWords(text) {
    return String(text ?? '').trim().split(/\s+/).filter(Boolean).join(' ');
}

/**
 * Does this term say something to the server (store.search_index.terms)? A term with a letter or a digit does, and so does one of
 * three characters or more (it is looked for inside file names); one of a dash or a dot alone is dropped by the server.
 */
export function termSaysSomething(term) {
    return /[\p{L}\p{N}]/u.test(term) || [...term].length >= 3;
}

/**
 * A search's value as the page holds and the address names it: the parts in the order all_of, any_of, none_of, words, the empty
 * ones left out, a source named twice in a list once -- so one search has one address (`sameView` compares them).
 */
export function searchValue({ all_of: allOf = [], any_of: anyOf = [], none_of: noneOf = [], words = '' } = {}) {
    const value = {};
    for (const [part, list] of [['all_of', allOf], ['any_of', anyOf], ['none_of', noneOf]]) {
        const seen = new Set();
        const kept = [];
        for (const member of Array.isArray(list) ? list : []) {
            const json = memberJson(member);
            const key = JSON.stringify(json);
            if (seen.has(key)) continue;
            seen.add(key);
            kept.push(member.kind === 'any_of' ? { kind: 'any_of', value: json.value.map(each => ({ ...each, recursive: Boolean(each.recursive) })), recursive: false }
                : { kind: member.kind, value: member.value ?? null, recursive: Boolean(member.recursive) });
        }
        if (kept.length) value[part] = kept;
    }
    const text = searchWords(words);
    if (text) value.words = text;
    return value;
}

/** A search's value as its JSON holds it, in its one order. */
export function searchText(value) {
    const canonical = searchValue(value || {});
    const json = {};
    for (const part of SEARCH_LISTS) if (canonical[part]) json[part] = canonical[part].map(memberJson);
    if (canonical.words) json.words = canonical.words;
    return JSON.stringify(json);
}

/** Does a search's value ask anything: a source in a list, or words? */
export function searchAsksSomething(value) {
    return Boolean(value) && (SEARCH_LISTS.some(part => Array.isArray(value[part]) && value[part].length > 0) || Boolean(searchWords(value.words)));
}

/** A search's value as an address names it (its JSON), or { error } saying why it is none. Never an exception. */
function searchFromText(text) {
    const unreadable = { error: 'This address names a search that cannot be read.' };
    if (!text.trim()) return { error: 'This address names a search without saying what it looks for.' };
    if (text.length > MAX_ADDRESS) return { error: 'This address names a search longer than an address can hold.' };
    let found;
    try {
        found = JSON.parse(text);
    } catch (err) {
        return unreadable;
    }
    if (!found || typeof found !== 'object' || Array.isArray(found)) return unreadable;
    const unknown = Object.keys(found).filter(key => !SEARCH_LISTS.includes(key) && key !== 'words');
    if (unknown.length) return { error: `This address names a search with a part TagPup does not know (“${unknown[0].slice(0, 40)}”). The parts are ${[...SEARCH_LISTS, 'words'].join(', ')}.` };
    if (found.words !== undefined && found.words !== null && typeof found.words !== 'string') return unreadable;
    if (typeof found.words === 'string' && found.words.length > MAX_WORDS) return { error: `A search's words are at most ${MAX_WORDS} characters.` };
    const parts = { words: found.words || '' };
    for (const part of SEARCH_LISTS) {
        const list = found[part] ?? [];
        if (!Array.isArray(list)) return unreadable;
        if (list.length > MAX_MEMBERS) return { error: `This address names a search of ${list.length.toLocaleString()} sources in one list; a list holds at most ${MAX_MEMBERS.toLocaleString()}.` };
        const members = [];
        for (const each of list) {
            if (!each || typeof each !== 'object') return unreadable;
            if (each.kind === 'search') return { error: 'A search cannot hold a search.' };
            if (each.kind === 'any_of') {
                const union = Array.isArray(each.value) && each.value.length ? unionMembers(each.value) : unreadable;
                if (union.error) return union;
                members.push({ kind: 'any_of', value: union, recursive: false });
                continue;
            }
            const member = memberOf(each.kind, each.value, each.recursive);
            if (member.error) return member;
            members.push(member);
        }
        parts[part] = members;
    }
    const value = searchValue(parts);
    return searchAsksSomething(value) ? value : { error: 'This address names a search that asks for nothing.' };
}

/** The query string that opens a view: the inverse of viewSpecFromSearch. */
export function viewSearch(spec) {
    const params = new URLSearchParams();
    params.set('view', spec.kind);
    if (spec.kind === 'any_of') params.set('value', unionText(spec.value));
    else if (spec.kind === 'search') params.set('value', searchText(spec.value));
    else if (!VALUELESS.includes(spec.kind)) params.set('value', spec.value);
    if (spec.recursive) params.set('recursive', '1');
    if (spec.order && spec.order !== DEFAULT_ORDER) params.set('order', spec.order);
    if (spec.media && spec.media !== DEFAULT_MEDIA) params.set('media', spec.media);
    gatheringParts(spec).forEach(([name, value]) => params.set(name, value));
    return `?${params.toString()}`;
}

/** What a gathering's view shows, as its address and its ids request name it: [[name, value]], none at the defaults. */
function gatheringParts(spec) {
    if (spec.kind !== 'gathering') return [];
    return [['show', spec.show && spec.show !== 'all' ? spec.show : ''], ['aside', spec.aside || '']].filter(([, value]) => value);
}

/** Are these the same view: the same source, read in the same order, showing the same? */
export function sameView(a, b) {
    if (!a || !b || a.kind !== b.kind || Boolean(a.recursive) !== Boolean(b.recursive)) return false;
    if ((a.order || DEFAULT_ORDER) !== (b.order || DEFAULT_ORDER)) return false;
    if ((a.media || DEFAULT_MEDIA) !== (b.media || DEFAULT_MEDIA)) return false;
    if (JSON.stringify(gatheringParts(a)) !== JSON.stringify(gatheringParts(b))) return false;
    if (a.kind === 'any_of') return unionText(a.value || []) === unionText(b.value || []);
    if (a.kind === 'search') return searchText(a.value) === searchText(b.value);
    return (a.value ?? null) === (b.value ?? null);
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
    'October', 'November', 'December'];

/** A `day` window in words: "June 14, 1990 to 2025", "December 27 to January 2, 2024"; its text when it is none. */
function dayLabel(value) {
    const found = DAY.exec(String(value));
    if (!found) return String(value);
    const [, monthFrom, dayFrom, monthTo, dayTo, firstYear, lastYear] = found;
    const said = (month, day) => `${MONTHS[Number(month) - 1] || month} ${Number(day)}`;
    const days = monthFrom === monthTo && dayFrom === dayTo ? said(monthFrom, dayFrom) : `${said(monthFrom, dayFrom)} to ${said(monthTo, dayTo)}`;
    return `${days}, ${firstYear === lastYear ? firstYear : `${firstYear} to ${lastYear}`}`;
}

/**
 * What one source of a union or a search's list is called, short. `leaf` (the folder view's title, which its badge crops)
 * names a keyword by its leaf too; the strip and the chips have room for the whole path.
 */
export function memberLabel(spec, leaf = false) {
    if (spec.kind === 'any_of') {
        const members = Array.isArray(spec.value) ? spec.value : [];
        const named = members.slice(0, 2).map(member => memberLabel(member, leaf));
        return members.length <= 2 ? named.join(' or ') : `${named.join(', ')} or ${(members.length - 2).toLocaleString()} more`;
    }
    if (spec.kind === 'month') {
        const [year, month] = String(spec.value).split('-');
        return `${MONTHS[Number(month) - 1] || month} ${year}`;
    }
    if (spec.kind === 'year') return String(spec.value);
    if (spec.kind === 'year_other') return `${spec.value} with no month`;
    if (spec.kind === 'day') return dayLabel(spec.value);
    if (spec.kind === 'keyword_only') return `${leaf ? leafOf(String(spec.value)) : spec.value} alone`;
    if (spec.kind === 'keyword' && leaf) return leafOf(String(spec.value));
    if (spec.kind === 'folder') return `${baseName(spec.value) || spec.value}${spec.recursive ? '' : ' alone'}`;
    if (spec.kind === 'all') return 'everything';
    if (spec.kind === 'gathering') return 'gathering';
    if (spec.kind === 'untagged') return UNTAGGED.member;
    if (spec.kind === 'person') return leafOf(String(spec.value));   // a person is asked for by their tag; the leaf is what is shown
    return String(spec.value);
}

/** A search's list, short: its first three sources and how many more. */
function listLabel(list, joiner) {
    const named = list.slice(0, 3).map(member => (member.kind === 'any_of' ? `(${memberLabel(member)})` : memberLabel(member)));
    if (list.length <= 3) return `${named.slice(0, -1).join(', ')}${list.length > 1 ? ` ${joiner} ` : ''}${named.at(-1) || ''}`;
    return `${named.join(', ')} ${joiner} ${(list.length - 3).toLocaleString()} more`;
}

/** What a search is called: "Search: “beach”; all of Trips/Coast and Rowan Thackeray; none of Places/Home". */
function searchLabel(value) {
    const parts = [];
    if (value.words) parts.push(`“${value.words}”`);
    if (value.all_of) parts.push(`all of ${listLabel(value.all_of, 'and')}`);
    if (value.any_of) parts.push(`any of ${listLabel(value.any_of, 'or')}`);
    if (value.none_of) parts.push(`none of ${listLabel(value.none_of, 'or')}`);
    return `Search: ${parts.join('; ')}`;
}

/** What a view is called, in the header. */
export function viewLabel(spec) {
    if (spec.kind === 'all') return 'The whole library';
    if (spec.kind === 'gathering') return 'Gathering';
    if (spec.kind === 'untagged') return UNTAGGED.view;
    if (spec.kind === 'search') return searchLabel(spec.value || {});
    if (spec.kind === 'any_of') {
        const members = Array.isArray(spec.value) ? spec.value : [];
        const named = members.slice(0, 3).map(member => memberLabel(member));
        if (members.length <= 3) return `${named.slice(0, -1).join(', ')}${members.length > 1 ? ' and ' : ''}${named.at(-1) || ''}`;
        return `${named.join(', ')} and ${(members.length - 3).toLocaleString()} more`;
    }
    if (spec.kind === 'keyword_only') return `Keyword ${spec.value}, without the keywords under it`;
    if (spec.kind === 'year_other') return `Photos of ${spec.value} whose date names no month`;
    if (['year', 'month', 'day'].includes(spec.kind)) return `Photos of ${memberLabel(spec)}`;
    if (spec.kind === 'keyword') return `Keyword ${spec.value}, and everything under it`;
    if (spec.kind === 'person') return `Photos of ${spec.value}`;
    return `Folder ${spec.value}${spec.recursive ? ', and its subfolders' : ''}`;
}

/**
 * What a view is called where the room is short (the folder view's title, which its stats badge crops): a folder or a
 * keyword by its leaf, the rest as viewLabel says it. viewLabel is the whole text, for the tooltip.
 */
export function viewHeading(spec) {
    if (spec.kind === 'keyword_only') return `Keyword ${leafOf(String(spec.value))}, without the keywords under it`;
    if (spec.kind === 'keyword') return `Keyword ${leafOf(String(spec.value))}, and everything under it`;
    if (spec.kind === 'folder') return `${baseName(spec.value) || spec.value}${spec.recursive ? ', and its subfolders' : ''}`;
    if (spec.kind === 'any_of') {
        const members = Array.isArray(spec.value) ? spec.value : [];
        const named = members.slice(0, 3).map(member => memberLabel(member, true));
        if (members.length <= 3) return `${named.slice(0, -1).join(', ')}${members.length > 1 ? ' and ' : ''}${named.at(-1) || ''}`;
        return `${named.join(', ')} and ${(members.length - 3).toLocaleString()} more`;
    }
    return viewLabel(spec);
}

/**
 * Why a view of photos alone, or videos alone, holds nothing while its source holds `of` of the other kind: "No videos here: the
 * 1,204 in this view are all photos. Choose Both to see them."
 */
function filteredSentence(spec) {
    const other = spec.media === 'video' ? 'photo' : 'video';
    const held = spec.of === 1 ? `the one in this view is a ${other}` : `the ${spec.of.toLocaleString()} in this view are all ${other}s`;
    return `No ${spec.media}s here: ${held}. Choose Both to see ${spec.of === 1 ? 'it' : 'them'}.`;
}

/** Why a view holds nothing, in a sentence. */
export function emptySentence(spec) {
    if (spec.media && spec.media !== DEFAULT_MEDIA && spec.of > 0) return filteredSentence(spec);
    if (spec.kind === 'all') return 'This library holds no photos.';
    if (spec.kind === 'untagged') return 'Every photo has a tag.';
    if (spec.kind === 'any_of') return 'None of the rows selected holds a photo, or the library no longer has them.';
    if (spec.kind === 'search') return 'Nothing in the library matches this search.';
    if (spec.kind === 'gathering') return 'Nothing gathered here is shown by this choice.';
    if (spec.kind === 'keyword_only') return `No photo carries the keyword “${spec.value}” itself, or the library's tag tree has no such keyword.`;
    if (spec.kind === 'year_other') return `Every photo of ${spec.value} has a month.`;
    if (spec.kind === 'day') return `The library holds no photo of ${dayLabel(spec.value)}.`;
    if (spec.kind === 'keyword') return `No photo carries the keyword “${spec.value}”, or the library's tag tree has no such keyword.`;
    if (spec.kind === 'person') return `No photo names ${spec.value}.`;
    if (spec.kind === 'folder') return `The library holds no photo in ${spec.value}${spec.recursive ? ' or below it' : ''}.`;
    return `The library holds no ${spec.kind === 'year' ? 'photo of the year' : 'photo of'} ${spec.value}.`;
}

/**
 * The list of a search's value that names more sources than the server takes in one (services.library_view.search_of): each
 * list, and each union in a list, holds at most MAX_MEMBERS. 'all_of', 'any_of' or 'none_of', or null when none does.
 */
export function listOverCap(value) {
    const over = named => named.length > MAX_MEMBERS;
    return SEARCH_LISTS.find(list => {
        const named = value[list] || [];
        return over(named) || named.some(member => member.kind === 'any_of' && over(member.value || []));
    }) || null;
}

/** Is the address of this view too long to be read again (MAX_ADDRESS)? */
export function addressTooLong(spec) {
    return viewSearch(spec).length > MAX_ADDRESS;
}

/**
 * The request for a view's ids: a GET of its address's words, or a POST of a union or a search, which may be longer than an
 * address (#696). `lib` is a view or any object of its names (kind, value, recursive, order, media): the phone's page asks
 * with its own.
 */
export function idsRequest(lib, signal) {
    if (lib.kind !== 'any_of' && lib.kind !== 'search') return [idsUrl(lib), { signal }];
    const body = { kind: lib.kind, value: JSON.parse(lib.kind === 'search' ? searchText(lib.value) : unionText(lib.value)) };
    if (lib.order && lib.order !== DEFAULT_ORDER) body.order = lib.order;
    if (lib.media !== DEFAULT_MEDIA) body.media = lib.media;
    return ['/api/library/ids', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
    }];
}

function idsUrl(lib) {
    const query = [`kind=${encodeURIComponent(lib.kind)}`];
    if (lib.kind === 'folder') query.push(`folder=${encodeURIComponent(lib.value)}`, `recursive=${lib.recursive ? 1 : 0}`);
    else if (lib.kind === 'any_of') query.push(`value=${encodeURIComponent(unionText(lib.value))}`);
    else if (lib.value !== null) query.push(`value=${encodeURIComponent(lib.value)}`);
    if (lib.order && lib.order !== DEFAULT_ORDER) query.push(`order=${encodeURIComponent(lib.order)}`);
    if (lib.media !== DEFAULT_MEDIA) query.push(`media=${encodeURIComponent(lib.media)}`);
    gatheringParts(lib).forEach(([name, value]) => query.push(`${name}=${encodeURIComponent(value)}`));
    return `/api/library/ids?${query.join('&')}`;
}

// ---- The view's state -----------------------------------------------------------------

/**
 * What a view asks of the page that shows it (its `host`), the desktop page's here:
 *   shows(lib)    is this the view the page shows: a reply for one it no longer shows is dropped
 *   grid()        the grid it is drawn in (vgrid.js), or null
 *   changed()     its status, count or notice changed: say so
 *   idsRead()     its ids were read again (the desktop's selection follows them)
 *   dropped(ids)  these photos left it (the desktop's selection lets them go)
 */
const DESKTOP = {
    shows: lib => lib === state.library,
    grid: () => state.grid,
    changed: () => upper.libraryChanged(),
    idsRead: () => reconcileIdSelection(),       // a photo the view no longer holds is no longer selected
    dropped: gone => {
        forgetSelectedIds(gone);
        upper.updateSelectedThumbnailsCount();   // the selection is the view's total less the excluded: the count moved
    },
};

/** A view just opened, holding nothing yet. It is `state.library` from then until it is closed (the phone's: its Grid's). */
export function newLibrary(spec, host = DESKTOP) {
    state.libraryTokens += 1;
    return {
        token: state.libraryTokens,
        host,
        kind: spec.kind, value: spec.value ?? null, recursive: Boolean(spec.recursive),
        order: LIBRARY_ORDERS.includes(spec.order) ? spec.order : DEFAULT_ORDER,   // how the ids are ordered (#671)
        media: LIBRARY_MEDIA.includes(spec.media) ? spec.media : DEFAULT_MEDIA,    // what it shows of its source (filter-menu.js)
        show: spec.show || 'all', aside: spec.aside || '',  // a gathering's Show and Set aside (gatheringOf), asked of the server
        status: 'loading',            // loading | ready | empty | error
        message: '',                  // why it is empty or failed, in a sentence
        notice: '',                   // something that went wrong beside the view: a refresh, a selection
        failure: null,                // { status } of the ids request that failed: a search's 400 is said by the box (search.js)
        ids: [], total: 0, complete: true,
        of: 0,                        // how many the source holds of either kind: `total` itself when it shows both
        videos: new Set(),            // the ids of the view's clips, as the server read them with its ids (#2569)
        months: [], undated: 0,       // by Date Taken, the runs of the ids' months in their order, the undated after (date-strip.js)
        loading: false, controller: null,
        cards: new Map(),             // id -> card, least recently used first
        tries: new Map(),             // id -> failed batches
        requested: new Set(),         // ids in a batch under way
        inflight: new Map(),          // batch number -> { ids, lo, hi, controller }
        batches: 0, timer: 0, retryTimer: 0, more: false, baseline: null, rearms: 0,
        activeId: null, wantedId: null, lastId: null, openToken: 0,
        previous: null,               // { of, tags, from }: the photo before the open one `of`, as the library holds it (photo.js)
        readsOut: new Set(),          // each read of a photo out (fetchLibraryRecord): the pathKeys a write's reply named meanwhile
        sel: newIdSelection(),        // what is selected, by photo id (selected.js): survives Refresh view and edits
    };
}

/** Stop everything a view has under way: its requests and its timers. The view is then to be dropped. */
export function destroyLibrary(lib) {
    if (!lib) return;
    if (lib.controller) lib.controller.abort();
    for (const batch of lib.inflight.values()) batch.controller.abort();
    lib.inflight.clear();
    lib.requested.clear();
    window.clearTimeout(lib.timer);
    window.clearTimeout(lib.retryTimer);
    lib.timer = 0;
    lib.retryTimer = 0;
}

/**
 * Ask for the view's order: its ids and total. Resolves true when they were replaced. A server being updated is waited out by
 * api.js; any other refusal is the view's sentence. A view replaced meanwhile drops the answer.
 */
export function loadLibraryIds(lib, refreshing = false) {
    if (lib.controller) lib.controller.abort();
    const controller = new AbortController();
    lib.controller = controller;
    lib.loading = true;
    if (!refreshing) lib.status = 'loading';
    lib.host.changed();
    const current = () => lib.host.shows(lib) && controller === lib.controller;
    return api.fetch(...idsRequest(lib, controller.signal))
        .then(res => res.json().catch(() => ({})).then(body => ({ ok: res.ok, status: res.status, body })))
        .then(({ ok, status, body }) => {
            if (!current()) return false;
            if (!ok) {
                const failure = new Error((body && body.error) || 'The library could not be asked.');
                failure.status = status;
                throw failure;
            }
            lib.failure = null;
            lib.loading = false;
            lib.ids = Array.isArray(body.ids) ? body.ids : [];
            lib.total = Number.isFinite(body.total) ? body.total : lib.ids.length;
            lib.of = body.of;   // the server's, always sent (tagpup.services.library_view.ids)
            lib.complete = body.complete !== false;
            lib.videos = new Set(body.videos);
            lib.months = Array.isArray(body.months) ? body.months : [];
            lib.undated = Number(body.undated) || 0;
            lib.status = lib.ids.length === 0 ? 'empty' : 'ready';
            lib.message = lib.ids.length === 0 ? emptySentence(lib) : '';
            lib.notice = '';
            lib.host.idsRead();
            return true;
        })
        .catch(err => {
            if (err.name === 'AbortError' || !current()) return false;
            lib.loading = false;
            lib.failure = { status: err.status || 0 };
            if (refreshing) lib.notice = `Could not refresh the view: ${err.message}`;
            else {
                lib.status = 'error';
                lib.message = err.message;
            }
            return false;
        })
        .then(replaced => {
            if (lib.host.shows(lib)) lib.host.changed();
            return replaced;
        });
}

/** Forget the cards and what failed, to be asked for again (Refresh view). */
export function forgetCards(lib) {
    for (const batch of lib.inflight.values()) batch.controller.abort();
    lib.inflight.clear();
    lib.requested.clear();
    lib.cards.clear();
    lib.tries.clear();
}

/**
 * The view's count by kind, `{ photos, videos }`: its clips are the ids the server answered as videos (GET /api/library/ids,
 * read in its transaction with the list), less those dropped since; the rest of the total are photos. Counted on the server
 * only (#2569).
 */
export function libraryKinds(lib) {
    return { photos: Math.max(0, lib.total - lib.videos.size), videos: lib.videos.size };
}

/** A count by kind, `{ photos, videos }`, as folder.js's countSaid spells one: a folder's records, or a library view's (#2569). */
export function kindsSaid({ photos, videos }) {
    const said = (n, one) => `${n.toLocaleString()} ${one}${n === 1 ? '' : 's'}`;
    if (!videos) return said(photos, 'photo');
    return photos ? `${said(photos, 'photo')}, ${said(videos, 'video')}` : said(videos, 'video');
}

/**
 * The open library view's count, as the server counted it (libraryKinds): "9 photos, 3 videos"; under Show's Photos or Videos
 * (filter-menu.js), what the source holds of either kind beside it once it is read: "3 videos (of 1,204)".
 */
export function viewCountSaid(lib) {
    const said = lib.media === 'video' && !lib.total ? '0 videos' : kindsSaid(libraryKinds(lib));
    const read = lib.status === 'ready' || lib.status === 'empty';
    return lib.media !== DEFAULT_MEDIA && read ? `${said} (of ${lib.of.toLocaleString()})` : said;
}

// ---- The grid's source ----------------------------------------------------------------

export function libraryCount() {
    return state.library ? state.library.ids.length : 0;
}

/** The key a card, or the placeholder in its place, is drawn under: the photo's id, so a rename redraws nothing. */
export function libraryCardKey(record) {
    return `#${record.id}`;
}

export function libraryIndexOfKey(key) {
    return indexOfCardKey(state.library, key);
}

/** Where in a view the card of this key is, or -1. */
export function indexOfCardKey(lib, key) {
    if (!lib || typeof key !== 'string' || key[0] !== '#') return -1;
    return lib.ids.indexOf(Number(key.slice(1)));
}

export function libraryRecordAt(index) {
    return cardAt(state.library, index);
}

/** A view's card at an index, or a placeholder with the same key (and a request for the window's cards on its way). */
export function cardAt(lib, index) {
    const id = lib.ids[index];
    const card = lib.cards.get(id);
    if (card) {
        lib.cards.delete(id);        // used just now: the last to go
        lib.cards.set(id, card);
        return card;
    }
    askForCards(lib);
    return { id, placeholder: true, failed: (lib.tries.get(id) || 0) >= MAX_TRIES };
}

function askForCards(lib) {
    if (lib.timer || lib.status !== 'ready' || !lib.host.shows(lib)) return;
    lib.rearms = 0;
    lib.baseline = null;
    // The first window of a view is asked for at once; later ones once the window has stood still.
    lib.timer = window.setTimeout(() => checkWindow(lib), lib.batches === 0 ? 0 : FETCH_DELAY_MS);
    // Where the window is, once the draw that missed a card is done (it is mid-draw now).
    window.setTimeout(() => {
        const grid = lib.host.grid();
        if (lib.timer && grid) lib.baseline = grid.extent().first;
    }, 0);
}

function checkWindow(lib) {
    lib.timer = 0;
    const grid = lib.host.grid();
    if (!lib.host.shows(lib) || !grid) return;
    const first = grid.extent().first;
    if (lib.batches > 0 && lib.baseline !== null && first !== lib.baseline && lib.rearms < MAX_REARMS) {
        // The window moved while we waited: wait for it to stop.
        lib.rearms += 1;
        lib.baseline = first;
        lib.timer = window.setTimeout(() => checkWindow(lib), FETCH_DELAY_MS);
        return;
    }
    fetchWindow(lib);
}

/** The cards missing around the window, as the window is now: nearest the top first, in batches. */
function fetchWindow(lib) {
    const grid = lib.host.grid();
    if (!lib.host.shows(lib) || !grid) return;
    const extent = grid.extent();
    const span = Math.max(extent.end - extent.first, 1);
    const from = Math.max(0, extent.first - (span >> 1));
    const to = Math.min(lib.ids.length, extent.end + (span >> 1));
    for (const [key, batch] of lib.inflight) {
        // A batch for a part of the view the window has left is of no use: cancel it.
        if (batch.hi < from || batch.lo >= to) {
            batch.controller.abort();
            lib.inflight.delete(key);
            batch.ids.forEach(id => lib.requested.delete(id));
        }
    }
    const missing = [];
    for (let i = from; i < to; i++) {
        const id = lib.ids[i];
        if (lib.cards.has(id) || lib.requested.has(id) || (lib.tries.get(id) || 0) >= MAX_TRIES) continue;
        missing.push(i);
    }
    lib.more = false;
    for (let start = 0; start < missing.length; start += BATCH) {
        if (lib.inflight.size >= MAX_IN_FLIGHT) {
            lib.more = true;
            break;
        }
        sendBatch(lib, missing.slice(start, start + BATCH));
    }
}

function sendBatch(lib, indexes) {
    const ids = indexes.map(i => lib.ids[i]);
    const controller = new AbortController();
    lib.batches += 1;
    const number = lib.batches;
    const batch = { ids, lo: indexes[0], hi: indexes[indexes.length - 1], controller };
    lib.inflight.set(number, batch);
    ids.forEach(id => lib.requested.add(id));
    const settle = () => {
        if (lib.inflight.get(number) === batch) lib.inflight.delete(number);
        ids.forEach(id => lib.requested.delete(id));
    };
    // A gathering's cards are its own (its candidates by their ids negated): the server is told whose.
    const whose = lib.kind === 'gathering' ? `kind=gathering&value=${encodeURIComponent(lib.value)}&` : '';
    api.fetch(`/api/library/cards?${whose}ids=${ids.join(',')}`, { signal: controller.signal })
        .then(res => res.json().catch(() => ({})).then(body => {
            if (!res.ok) throw new Error((body && body.error) || `The library answered ${res.status}`);
            return body;
        }))
        .then(body => {
            if (!lib.host.shows(lib) || controller.signal.aborted) return;
            settle();
            cardsArrived(lib, ids, Array.isArray(body.cards) ? body.cards : []);
        })
        .catch(err => {
            if (err.name === 'AbortError' || !lib.host.shows(lib)) return;
            settle();
            cardsFailed(lib, ids, err);
        });
}

/** The badge's words for a card's `stale` (stale.js says what each means), or ''. */
export function staleText(stale) {
    if (stale === 'missing') return 'missing';
    if (stale === 'changed') return 'changed on disk';
    return '';
}

/** Keep a card as the page reads it: `filename` is what a folder's record calls its name. */
function held(card) {
    card.filename = card.name;
    return card;
}

function trim(lib) {
    if (lib.cards.size <= CARDS_KEPT) return;
    let over = lib.cards.size - Math.floor(CARDS_KEPT * 0.9);
    for (const id of lib.cards.keys()) {
        if (over-- <= 0) break;
        lib.cards.delete(id);
    }
}

/**
 * Keep `cards` in the view as the grid's own, and say the ids kept: the grid's windows, and the phone's Photo screen's
 * ask around the photo open (mobile-photo.js), so a swipe past the windows and Back to the grid ask none of them again.
 */
export function keepCards(lib, cards) {
    const got = new Set();
    for (const card of cards) {
        if (!card || !Number.isInteger(card.id)) continue;
        lib.cards.set(card.id, held(card));
        lib.tries.delete(card.id);
        got.add(card.id);
    }
    trim(lib);
    return got;
}

function cardsArrived(lib, asked, cards) {
    const got = keepCards(lib, cards);
    // A photo the library no longer has when its card is asked for is dropped, quietly.
    const gone = asked.filter(id => !got.has(id));
    if (gone.length) dropPhotos(lib, gone);
    const grid = lib.host.grid();
    if (grid) {
        grid.patch([...got].map(id => `#${id}`));
        if (gone.length) grid.refresh();
    }
    if (lib.more) askForCards(lib);
}

function cardsFailed(lib, asked, err) {
    console.error('Could not fetch cards of the library:', err);
    const fresh = [];
    for (const id of asked) {
        const tries = (lib.tries.get(id) || 0) + 1;
        lib.tries.set(id, tries);
        if (tries >= MAX_TRIES) fresh.push(`#${id}`);
    }
    const grid = lib.host.grid();
    if (fresh.length && grid) grid.patch(fresh);   // their placeholders say they gave up
    lib.notice = fresh.length ? 'Some photos could not be loaded. Refresh view asks again.' : '';
    // One more try, soon, whether or not anyone scrolls; then the placeholders give up.
    if (asked.some(id => (lib.tries.get(id) || 0) < MAX_TRIES)) {
        window.clearTimeout(lib.retryTimer);
        lib.retryTimer = window.setTimeout(() => askForCards(lib), RETRY_MS);
    }
    lib.host.changed();
}

/** Take photos out of the order and the total: deleted, or no longer in the library. One pass. */
export function dropPhotos(lib, ids) {
    const gone = new Set(ids);
    dropFromMonths(lib, gone);
    lib.ids = lib.ids.filter(id => !gone.has(id));
    lib.total = Math.max(0, lib.total - gone.size);
    lib.of = Math.max(0, lib.of - gone.size);
    for (const id of gone) {
        lib.cards.delete(id);
        lib.tries.delete(id);
        lib.videos.delete(id);
    }
    lib.host.dropped(gone);
    if (lib.ids.length === 0) {
        lib.status = 'empty';
        lib.message = emptySentence(lib);
    }
    lib.host.changed();
}

/** A photo deleted from the page: its card goes and the total drops. */
export function forgetPhoto(id) {
    const lib = state.library;
    if (!lib) return;
    dropPhotos(lib, [id]);
    if (state.grid) state.grid.refresh();
}

/** Ask again for these photos' cards (a rotate changed the file's stamp: the thumbnail's URL has a new `v`). */
export function refetchCards(ids) {
    const lib = state.library;
    if (!lib || !ids.length) return Promise.resolve();
    return api.json(`/api/library/cards?ids=${ids.join(',')}`).then(body => {
        if (lib !== state.library) return;
        const got = [];
        for (const card of (body && body.cards) || []) {
            lib.cards.set(card.id, held(card));
            got.push(`#${card.id}`);
        }
        if (state.grid && got.length) state.grid.patch(got);
    }).catch(err => console.error('Could not ask for the card again:', err));
}

// ---- A card and the photo it stands for ------------------------------------------------

/** The id of the held card whose photo is at this path, or null. */
export function libraryIdOfPath(path) {
    const lib = state.library;
    if (!lib || !path) return null;
    for (const card of lib.cards.values()) if (card.path === path) return card.id;
    const key = pathKey(path);
    for (const card of lib.cards.values()) if (pathKey(card.path) === key) return card.id;
    return null;
}

/**
 * A photo as the details panel reads it (GET /api/library/photo), the one place a read of one lands: resolves the record, or
 * null when the library no longer has the photo (it is then dropped from the view, quietly) or the view changed since.
 * A read out when a write's reply to the photo is taken (writtenWhileRead) may hold the file as it was before the write: the
 * server read it first and the reply came back first. It is not trusted over the reply: the photo is read again (#4101).
 */
export function fetchLibraryRecord(id) {
    const lib = state.library;
    if (!lib) return Promise.resolve(null);
    const written = new Set();   // the pathKeys a write's reply named while this read is out (writtenWhileRead)
    lib.readsOut.add(written);
    return api.fetch(`/api/library/photo?id=${id}`).then(res => res.json().catch(() => ({})).then(body => {
        if (lib !== state.library) return null;
        if (res.status === 404) {
            dropPhotos(lib, [id]);
            if (state.grid) state.grid.refresh();
            return null;
        }
        if (!res.ok || !body.photo) throw new Error((body && body.error) || `The library answered ${res.status}`);
        if (written.has(pathKey(body.photo.path))) return fetchLibraryRecord(id);
        return body.photo;
    })).finally(() => lib.readsOut.delete(written));
}

/** A write's reply to the photos at `paths` was taken (cache.js photosWritten): a read of one out reads it again (above). */
export function writtenWhileRead(paths) {
    for (const written of state.library ? state.library.readsOut : []) paths.forEach(path => written.add(pathKey(path)));
}

/**
 * The cards of the photos the details panel has edited, brought up to date in place: the photo keeps its
 * place in the order (the order is not recomputed until the view is refreshed). Called after any edit, for `records`: the open view's by default; a
 * photo read again while another is open (photo.js reloadChangedPhoto) names its own.
 */
export function applyEditedRecords(records = state.folderPhotos) {
    const lib = state.library;
    if (!lib || !state.grid) return;
    const changed = [];
    for (const record of records) {
        const card = record.id !== undefined ? lib.cards.get(record.id) : null;
        if (!card) continue;
        const title = record.title || '';
        const taken = record.taken || null;
        if (card.path === record.path && (card.title || '') === title && (card.taken || null) === taken) continue;
        card.path = record.path;
        card.name = record.filename;
        card.filename = record.filename;
        card.title = title;
        card.taken = taken;
        changed.push(`#${card.id}`);
    }
    if (changed.length) state.grid.patch(changed);
}

/**
 * A bulk edit has rewritten files: the cards in the window are asked for again (their `thumb` carries the file's new stamp,
 * and `stale` is what the file is now), and the others are let go, to be asked for when they are scrolled to. Resolves when
 * the window's cards have arrived.
 */
export function refreshHeldCards() {
    const lib = state.library;
    if (!lib || !state.grid) return Promise.resolve();
    const extent = state.grid.extent();
    const near = lib.ids.slice(extent.first, extent.end);
    const keep = new Set(near);
    for (const id of [...lib.cards.keys()]) if (!keep.has(id)) lib.cards.delete(id);
    lib.tries.clear();
    const asking = [];
    for (let start = 0; start < near.length; start += BATCH) asking.push(refetchCards(near.slice(start, start + BATCH)));
    return Promise.all(asking);
}

/** Which photo comes `delta` after the open one in the view's order: its id, or null at either end. */
export function libraryStepTarget(delta) {
    const lib = state.library;
    if (!lib || lib.ids.length === 0) return null;
    // From the photo being opened, if one is: two quick presses go two photos on.
    const from = lib.wantedId !== null ? lib.wantedId : lib.activeId;
    const at = from === null ? -1 : lib.ids.indexOf(from);
    let next;
    if (at === -1) next = delta > 0 ? 0 : lib.ids.length - 1;
    else next = Math.min(Math.max(at + delta, 0), lib.ids.length - 1);
    return next === at ? null : lib.ids[next];
}

/** Where the open photo is in the view: { index, total } (1-based), or null. */
export function libraryPosition() {
    const lib = state.library;
    if (!lib || lib.activeId === null) return null;
    const at = lib.ids.indexOf(lib.activeId);
    return at === -1 ? null : { index: at + 1, total: lib.ids.length };
}
