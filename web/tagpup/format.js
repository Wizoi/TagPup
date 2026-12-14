// TagPup's page: how it words a photo's name, when it was taken and how big its file is.
import { TAKEN_DIGITS } from './common/photo-write.js';
import { state } from './state.js';

/** When a photo was taken, as the server says (`taken`, from tagpup.core.dates):
 *  "YYYY:MM:DD HH:MM:SS", or null. The page read fields of its own, and took the
 *  date the file was last modified for the date it was taken (#67). */
export function takenOf(photo) {
    return (photo && photo.taken) || null;
}

/** "1 album", "3 shelves" (`many` when it is not `one` and an s): a count with its noun. */
export const several = (count, one, many = `${one}s`) => (count === 1 ? `1 ${one}` : `${count.toLocaleString()} ${many}`);

/** "1 photo", "93 photos": a folder's or a collection's count (Recent, Collections, the phone's Collections). */
export function countSaid(count) {
    return count === 1 ? '1 photo' : `${count.toLocaleString()} photos`;
}

/**
 * A time of day on a 12-hour clock: hours 0-23, minutes (and seconds, when given) as two digits: "12:05 AM", "3:42:07 PM".
 * The one spelling of the clock for the phone's facts and the grid.
 */
export function clockSaid(hours, minutes, seconds) {
    const hour = Number(hours);
    return `${hour % 12 || 12}:${minutes}${seconds === undefined ? '' : `:${seconds}`} ${hour >= 12 ? 'PM' : 'AM'}`;
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
    'November', 'December'];
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

/**
 * When a photo was taken, read at a glance on the phone's Photo screen: "Sat, June 14, 2019, 3:42 PM"; '' for a photo with
 * none. The digits of the stored Date Taken as they are, a wall-clock time, never through a Date; the weekday is the
 * date's own (Date.UTC of the day alone: no zone, no clock that skips an hour).
 */
export function whenSaid(taken) {
    const match = TAKEN_DIGITS.exec(String(taken || '').trim());
    if (!match) return '';
    const [, year, month, day, hours, minutes] = match;
    const weekday = WEEKDAYS[new Date(Date.UTC(Number(year), Number(month) - 1, Number(day))).getUTCDay()];
    return `${weekday}, ${MONTHS[Number(month) - 1]} ${Number(day)}, ${year}, ${clockSaid(hours, minutes)}`;
}

/** "This year", "1 year ago", "7 years ago": a Today card's distance from the date asked (both pages, the export). */
export function agoSaid(ago) {
    return ago === 0 ? 'This year' : ago === 1 ? '1 year ago' : `${ago} years ago`;
}

/** The device's date, local: "YYYY-MM-DD" (Today opens on it; a day ends at local midnight, owner 2026-12-07). */
export function deviceDate(now = new Date()) {
    return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map(n => String(n).padStart(2, '0')).join('-');
}

/** A month-day "MM-DD" as words: "June 14". */
export function monthDaySaid(md) {
    const [month, day] = String(md).split('-').map(Number);
    return `${MONTHS[month - 1]} ${day}`;
}

/** The month of a month-day "MM-DD" as a word: "June". */
export function monthSaid(md) {
    return MONTHS[Number(String(md).split('-')[0]) - 1];
}

/** A file's size as a person reads it: "820 KB", "3.4 MB", "1.2 GB" (of 1,024); "" for a size not read. */
export function fileSizeSaid(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return '';
    const units = ['bytes', 'KB', 'MB', 'GB', 'TB'];
    let at = 0;
    let shown = bytes;
    while (shown >= 1024 && at < units.length - 1) { shown /= 1024; at += 1; }
    return `${at === 0 || shown >= 100 ? Math.round(shown) : shown.toFixed(1)} ${units[at]}`;
}

export function parseExifDateToLocalDate(rawStr) {
    const match = String(rawStr).trim().match(TAKEN_DIGITS);
    if (!match) return null;
    
    return new Date(
        parseInt(match[1], 10),
        parseInt(match[2], 10) - 1,
        parseInt(match[3], 10),
        parseInt(match[4], 10),
        parseInt(match[5], 10),
        parseInt(match[6], 10)
    );
}

export function getFolderDateStats() {
    // A library view spans years: every date is written whole.
    if (state.library) return { allWithin7Days: false, sameYearAcrossFolder: false };
    const dates = [];
    state.folderPhotos.forEach(photo => {
        const localD = takenOf(photo) && parseExifDateToLocalDate(takenOf(photo));
        if (localD) dates.push(localD);
    });

    if (dates.length === 0) {
        return {
            allWithin7Days: false,
            sameYearAcrossFolder: false
        };
    }

    let minT = dates[0].getTime();
    let maxT = dates[0].getTime();
    const years = new Set();
    dates.forEach(d => {
        const t = d.getTime();
        if (t < minT) minT = t;
        if (t > maxT) maxT = t;
        years.add(d.getFullYear());
    });

    const spanDays = (maxT - minT) / (1000 * 60 * 60 * 24);
    return {
        allWithin7Days: spanDays <= 7.0,
        sameYearAcrossFolder: years.size <= 1
    };
}

export function getFriendlyDatePart(d, stats) {
    const pad = (n) => String(n).padStart(2, '0');
    if (stats.allWithin7Days) {
        const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
        return weekdays[d.getDay()];
    } else if (stats.sameYearAcrossFolder) {
        const month = pad(d.getMonth() + 1);
        const day = pad(d.getDate());
        return `${month}/${day}`;
    } else {
        const month = pad(d.getMonth() + 1);
        const day = pad(d.getDate());
        const year = String(d.getFullYear()).slice(-2);
        return `${month}/${day}/${year}`;
    }
}

export function format12HourTime(d) {
    return clockSaid(d.getHours(), String(d.getMinutes()).padStart(2, '0'), String(d.getSeconds()).padStart(2, '0'));
}

export function formatFriendlyDateSingle(d, stats) {
    const datePart = getFriendlyDatePart(d, stats);
    const timePart = format12HourTime(d);
    return `${datePart} ${timePart}`;
}

/**
 * The selection's Date Taken as the panel says it, {label, value}: from its earliest and latest (Dates; null when none is
 * dated) and how many hold none. The one spelling of the range: a folder's, from its records (selection.js), and a view's,
 * from the server's tally `taken` (tally.js), which counts the whole selection, not the cards the page holds.
 */
export function dateTakenSaid(low, high, undated = 0) {
    if (!low || !high) return { label: 'Date Taken', value: 'Unknown' };
    const none = undated ? `; ${undated.toLocaleString()} undated` : '';
    if (low.getTime() === high.getTime()) return { label: 'Date Taken', value: formatFriendlyDateSingle(low, getFolderDateStats()) + none };
    return { label: 'Date Taken Range', value: formatFriendlyDateRange(low, high) + none };
}

export function formatFriendlyDateRange(minDate, maxDate) {
    const stats = getFolderDateStats();
    const d1Str = formatFriendlyDateSingle(minDate, stats);
    const d2Str = formatFriendlyDateSingle(maxDate, stats);
    
    if (minDate.getTime() === maxDate.getTime()) {
        return d1Str;
    }
    
    const sameDay = minDate.getFullYear() === maxDate.getFullYear() &&
                    minDate.getMonth() === maxDate.getMonth() &&
                    minDate.getDate() === maxDate.getDate();
                    
    if (sameDay) {
        const datePart = getFriendlyDatePart(minDate, stats);
        return `${datePart} ${format12HourTime(minDate)} - ${format12HourTime(maxDate)}`;
    } else {
        return `${d1Str} - ${d2Str}`;
    }
}
