/**
 * A length of time the server keeps, in words, and the end of one (docs/plans/security-page.md, "The mechanisms"): how
 * every page says a duration that is a security value. A page never types the number: it says the length a reply
 * gives (the lifetimes a public link may take, share_links.lifetimes in the collection's reply) or the instant a
 * reply says a thing ends (an invite's and a phone link's `expires_at`), so a value changed on the server reaches the
 * page at its next read, and a sentence the server makes (a confirm's window, accounts.RECENT_SIGN_IN) is shown as the
 * server said it, never made again here.
 *
 * `lengthSaid` is tagpup.core.durations.said's rule for the pages: whole units only, the largest that divides the length
 * exactly (86,400 seconds "1 day", 43,200 "12 hours", 90 "90 seconds"); a sentence is made by one of the two, never
 * both. An end is said as every page says an instant (devices.js `utc`).
 *
 * Two other ways a page says a length stay where they are, because neither says a value the server keeps:
 * `duration` of web/activity/format.js says how long a job or an install took, measured and rounded to the second in a
 * table's few characters ("1 min 5 s"); `howLong` of web/common/batch-strip.js says how long a write may still take,
 * an estimate ("about 3 minutes"). A value kept is exact and said in its own unit ("7 days", never "about 168 hours").
 */
import { utc } from './devices.js';

/** One day in seconds: the unit a lifetime kept in days is counted in. */
export const SECONDS_A_DAY = 86400;

/** The units a length is said in, the largest first: [seconds in one, its name for one, for more]. */
const UNITS = [[SECONDS_A_DAY, 'day', 'days'], [3600, 'hour', 'hours'], [60, 'minute', 'minutes'], [1, 'second', 'seconds']];

/** The largest unit that divides `seconds` (a whole number, none below 0) exactly: `size` its seconds, `one` and
 *  `more` its names; a field counts a length in it (Admin > Security, admin-security.js). */
export function unitOf(seconds) {
    if (!Number.isInteger(seconds) || seconds < 0) throw new RangeError(`not a whole number of seconds: ${seconds}`);
    const [size, one, more] = UNITS.find(([unit]) => seconds % unit === 0);
    return { size, one, more };
}

/** `seconds` (a whole number, none below 0) in words, in the largest unit that divides it exactly: "7 days". */
export function lengthSaid(seconds) {
    const { size, one, more } = unitOf(seconds);
    const count = seconds / size;
    return `${count} ${count === 1 ? one : more}`;
}

/** When a thing the reply gave ends, its `expires_at` said: "until 2027-01-08 03:54 UTC". */
export const endSaid = (instant) => `until ${utc(instant)}`;
