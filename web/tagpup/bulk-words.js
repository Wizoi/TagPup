// TagPup's page: what a bulk edit of a selection asks before it is written, and the words it names itself in, as plain functions
// of numbers and names. How it goes and how it ends is the shared strip's (web/common/batch-strip.js).
import { howLong, photosOf } from './common/batch-strip.js';
import { kindsSaid } from './library-source.js';

/** Photos a second the page assumes of a bulk edit: 9d-1 measured 15 to 23, and a write now reads each file to its end (about 53 ms a photo). */
export const ASSUMED_PER_SECOND = 15;

/**
 * Photos a second a Delete deletes, each its one-photo delete (measured when that was a move to another bin): 2026-10-04 on a sandbox copy of photo_index with throwaway files,
 * 15.7 and 16.0 a second (200 and 400 photos, 63.8 and 62.6 ms a photo, each the one-photo delete's own reads and writes) (#693).
 */
export const DELETE_PER_SECOND = 15;

/**
 * `count` of what a selection holds, by kind (#2645): `kinds` is the selection's `{ photos, videos }` (selected.js selectionKinds),
 * or null. A count that is the selection's is said as kindsSaid says one ("2 photos, 1 video"); a count the server answered
 * otherwise (photos that came into the view since, a delete that failed for some) by the kinds the selection held.
 */
export function itemsOf(count, kinds) {
    if (!kinds || !kinds.videos) return photosOf(count);
    if (kinds.photos + kinds.videos === count) return kindsSaid(kinds);
    const n = count.toLocaleString();
    if (!kinds.photos) return `${n} ${count === 1 ? 'video' : 'videos'}`;
    return `${n} ${count === 1 ? 'photo or video' : 'photos and videos'}`;
}

/**
 * What the edit is, in words: `{ op, verb, past, what, prep, kinds }` for Add or Remove of tags or people; `kinds` the selection's
 * by kind, which its counts are said in (itemsOf).
 */
export function describeTags({ op, add = [], remove = [], kinds = null }) {
    const names = (add.length ? add : remove).join(', ');
    if (add.length && remove.length) {
        return { op, verb: 'Change', past: 'Changed', what: `${add.join(', ')} and ${remove.join(', ')}`, prep: 'on', kinds };
    }
    if (add.length) {
        return { op, verb: 'Add', past: 'Added', what: names, prep: 'to', kinds };
    }
    return { op, verb: 'Remove', past: 'Removed', what: names, prep: 'from', kinds };
}

/**
 * What a Time shift is, in words: "Shift Date Taken (Tidewater TX) 30 minutes later on 12 photos". `camera`, the camera whose
 * photos it is, or null for every camera. A photo holding no Date Taken is left as it is, which the server counts `unchanged`
 * and the end sentence says in `unchanged`'s words (doneWords).
 */
export function describeShift({ minutes, camera = null, kinds = null }) {
    const n = Math.abs(minutes);
    const what = `Date Taken${camera ? ` (${camera})` : ''} ${n.toLocaleString()} ${n === 1 ? 'minute' : 'minutes'} ${minutes > 0 ? 'later' : 'earlier'}`;
    return { op: 'shift', verb: 'Shift', past: 'Shifted', what, prep: 'on', kinds, unchanged: 'had no Date Taken to move' };
}

/** "Delete 3,412 photos", "Added Trips/Coast to 1 photo, 2 videos": the words of `desc` for `count`, `form` 'verb' or 'past'. */
function phrase(desc, form, count, after = '') {
    return [desc[form], desc.what, desc.prep, itemsOf(count, desc.kinds)].filter(Boolean).join(' ') + after;
}

/**
 * What a Delete of the selection is, in words (#674): `count` the photos. How many went for good is the reply's (doneWords),
 * never the question's: a file the warning named may have failed to go.
 */
export function describeDelete(where, count, kinds = null) {
    return { op: 'delete', verb: 'Delete', past: 'Deleted', what: '', prep: '', binned: " to TagPup's bin", kinds };
}

// Why a file is deleted for good rather than kept in TagPup's bin, as the first question says it (the second, forGoodQuestion,
// names the files): the bin keeps none larger than its cap and none under no root of the library (tagpup/files/recycle_bin.py).
const GOOD_WHY = "TagPup's bin keeps no file larger than the share of its disk it may hold, and none from a folder in none of "
    + "the library's root folders";
// Why, when the bin is full, or full by the time it comes to it (the delete-check's `bin_full`; owner, 2026-11-12).
const BIN_FULL_WHY = "TagPup's bin is full, or full by the time it comes to it";

/**
 * The question before a Delete: how many, that the files are kept in TagPup's bin for the library's days (`keep_days`), which
 * are deleted for good instead and why, how long, and that the rows go too. `selected`, a folder's (Organize names its photos
 * by path): how many were selected, of which the server's `missing` have no row in the library (copied in, not indexed yet)
 * and are left where they are, said after the count.
 */
export function deleteQuestion(where, count, kinds = null, selected = null) {
    const missing = selected === null ? 0 : Math.min((where && where.missing) || 0, selected);
    const head = `Delete ${itemsOf(count, kinds)}?` + (!missing ? '' : ` ${missing.toLocaleString()} of the ${selected.toLocaleString()} `
        + `selected ${missing === 1 ? 'is' : 'are'} not in the library (not indexed yet) and ${missing === 1 ? 'is left where it is' : 'are left where they are'}.`);
    const rows = count === 1 ? ' Its row leaves the library, with its faces.' : ' Their rows leave the library, with their faces.';
    const job = ` It takes ${howLong(count / DELETE_PER_SECOND)}; TagPup is busy until it is done, and saving a photo elsewhere waits `
        + 'for the photos being deleted at that moment. It cannot be undone in TagPup.';
    // Files deleted for good (the delete-check's `for_good`, as many as the server counts): said so here, before the second
    // question names them (a start that did not confirm that deletes none of them).
    const good = Math.min((where && where.for_good && where.for_good.count) || 0, count);
    // Those there only because the bin is full (`bin_full`) are said so.
    const full = Math.min((where && where.bin_full) || 0, good);
    const goodWhy = !full ? GOOD_WHY : full >= good ? BIN_FULL_WHY : `${GOOD_WHY}; or ${BIN_FULL_WHY}`;
    const goodWords = !good ? '' : good >= count
        ? ` ${count === 1 ? 'It is' : 'They are'} deleted for good, not kept in TagPup's bin (${goodWhy}); you are asked next, by name.`
        : ` ${good.toLocaleString()} of them ${good === 1 ? 'is' : 'are'} deleted for good, not kept in TagPup's bin (${goodWhy}); `
            + 'you are asked next, by name.';
    if (good >= count) return `${head}${goodWords}${rows}${job}`;
    const days = Number(where && where.keep_days) || 0;
    const kept = days ? ` for ${days.toLocaleString()} ${days === 1 ? 'day' : 'days'}` : '';
    const rest = count - good;
    const bin = good
        ? ` The other ${rest.toLocaleString()} ${rest === 1 ? 'is' : 'are'} kept in TagPup's bin${kept}.`
        : (count === 1 ? ` The file is kept in TagPup's bin${kept}.` : ` The files are kept in TagPup's bin${kept}.`);
    return `${head}${goodWords}${bin}${rows}${job}`;
}

/**
 * The warning before files are deleted for good (DECISIONS 2026-11-08): `names` the file names the server gave (the
 * delete-check's `for_good.names`, as many as it names: selection.MOST_FOR_GOOD_NAMED; or the one file of the panel's
 * delete), `count` how many in all, the rest counted. The owner's OK is the only way the server deletes one for good; Cancel
 * deletes nothing. `binFull`: how many of them only because TagPup's bin is full (the reply's `bin_full`): the question then
 * asks in those words (owner, 2026-11-12).
 */
export function forGoodQuestion(names, count, binFull = 0) {
    const shown = names || [];
    const total = Math.max(count || 0, shown.length);
    const more = total - shown.length;
    const one = total === 1;
    const list = shown.map(name => `  ${name}`).join('\n') + (more > 0 ? `\n  and ${more.toLocaleString()} more` : '');
    const full = Math.min(binFull || 0, total);
    if (full) {
        const which = full >= total ? (one ? 'This file is' : 'These files are')
            : `${full.toLocaleString()} of these ${total.toLocaleString()} files ${full === 1 ? 'is' : 'are'}`;
        const others = full >= total ? '' : ` The other ${(total - full).toLocaleString()} would not be kept by it either `
            + "(larger than the bin keeps, or in none of the library's root folders).";
        return "TagPup's bin is full: delete permanently instead?\n\n"
            + `${which} headed for TagPup's bin, which holds as much as its setting lets it. `
            + `Deleted permanently, ${full === 1 ? 'it' : 'they'} cannot be restored.${others}`
            + `\n\n${list}\n\nOK deletes ${one ? 'it' : 'them'} permanently; Cancel deletes nothing.`;
    }
    return `${one ? 'This file' : 'These files'} would be deleted for good, not kept in TagPup's bin: it would not `
        + `keep ${one ? 'it' : 'them'} (larger than the bin keeps, or in none of the library's root folders).`
        + `\n\n${list}\n\nOK deletes ${one ? 'it' : 'them'} for good; Cancel deletes nothing.`;
}

/**
 * The question before a bulk edit: it names the write and the count, what it touches, how long, and how to undo it. `fileOnly`: a
 * folder the library does not hold all of (Just look): its photos of folders the library does not hold are written to their files
 * only, which History cannot undo (plan workbench-cut-4, Decided 2).
 */
export function confirmSentence(desc, count, fileOnly = false) {
    const head = `${desc.verb} ${desc.what} ${desc.prep} ${itemsOf(count, desc.kinds)}?`;
    const undo = fileOnly
        ? 'The library does not hold all of this folder: the photos of folders it does not hold are written to their files only, '
            + 'and History cannot undo those; it lists the rest as one change and can undo it.'
        : 'History lists it as one change and can undo it.';
    return `${head} This changes the photo files and takes ${howLong(count / ASSUMED_PER_SECOND)}. ${undo}`;
}

/**
 * Smart Rename's question: `said`, what it renames, as the page counted it when it was asked (itemsOf a view's selection, a
 * folder's countSaid): the photos and the videos selected, numbered together (DECISIONS 2026-11-08, A5).
 */
export function renameQuestion(said) {
    return `Are you sure you want to smart-rename the ${said} selected?`;
}

/**
 * What an edit that is done says first: "Added Trips/Coast to 3 photos", "Deleted 2 photos to TagPup's bin". `count` and, of a
 * Delete, `forGood` are the server's reply (`changed`, `for_good`: the files really removed for good), what was done, not asked;
 * `unchanged`, the reply's too, said in the edit's own words when it has them (`desc.unchanged`: a shift's undated photos).
 */
export function doneWords(desc, count, forGood = 0, unchanged = 0) {
    if (desc.unchanged) return phrase(desc, 'past', count, unchanged ? `; ${unchanged.toLocaleString()} ${desc.unchanged}` : '');
    if (desc.op !== 'delete') return phrase(desc, 'past', count);
    const gone = Math.min(forGood || 0, count);
    // A file deleted for good is never said to have gone to the bin.
    const after = !gone ? desc.binned : gone >= count ? ' for good' : `${desc.binned}, ${gone.toLocaleString()} of them for good`;
    return phrase(desc, 'past', count, after);
}
