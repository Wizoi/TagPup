/**
 * A gathering's dates as the owner types them and the server takes them, both pages' (the workbench's New gathering,
 * gather-new.js; TagPup's Change dates, gathering-head.js): a wall clock in a named time zone to and from an instant.
 */

/** A gathering's dates as the owner reads them, in its own zone: "Dec 13, 2026 – Dec 14, 2026" (its head, the Name step's
 * list of gatherings not finished). */
export function datesSaid(gathering) {
    const day = new Intl.DateTimeFormat(undefined, { timeZone: gathering.zone, month: 'short', day: 'numeric', year: 'numeric' });
    return `${day.format(new Date(gathering.window_start))} – ${day.format(new Date(gathering.window_end))}`;
}

/** The time zone this browser is in, an IANA name ("Europe/London"). */
export const browserZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;

const clock = (zone) => new Intl.DateTimeFormat('en-US', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit',
    day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });

/** The wall clock of instant `ms` in `zone`, "2026-07-12T14:05:09"; a RangeError for a zone this browser does not know. */
export function wallOf(ms, zone) {
    const part = Object.fromEntries(clock(zone).formatToParts(new Date(ms)).map(each => [each.type, each.value]));
    return `${part.year}-${part.month}-${part.day}T${part.hour}:${part.minute}:${part.second}`;
}

const asUtc = wall => Date.parse(`${wall}Z`);

/** The instant whose wall clock in `zone` is `wall` ("2026-07-12T00:00", seconds optional), as the server takes it: "...Z". */
export function instantOf(wall, zone) {
    const guess = asUtc(wall.length === 16 ? `${wall}:00` : wall);
    let at = guess - (asUtc(wallOf(guess, zone)) - guess);
    at = guess - (asUtc(wallOf(at, zone)) - at);
    return new Date(at).toISOString().replace(/\.\d{3}Z$/, 'Z');
}

/** A window of whole days, the days "2026-07-12" `first` and `last`, as wall clocks: from the first's 00:00:00 to the last's
 * 23:59:59 (DECISIONS 2026-12-18: a gathering's dates are days). */
export const dayEdges = (first, last) => [`${first}T00:00:00`, `${last}T23:59:59`];

/** That window in `zone` as the server takes it: { window_start, window_end }; a RangeError for a zone this browser does
 * not know, or a day not given whole. */
export function dayWindow(first, last, zone) {
    const [start, end] = dayEdges(first, last);
    return { window_start: instantOf(start, zone), window_end: instantOf(end, zone) };
}
