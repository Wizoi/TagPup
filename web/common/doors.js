/** What each door is called on every page, by the word it is stored by (tagpup/web/security.py's REMOTE_DOOR, PUBLIC_DOOR):
 * a person reads "address", never "door" (DECISIONS 2026-12-25). The server's sentences: accounts.py's door_words. */
const DOORS = { remote: 'private address', public: 'public address' };

export function doorName(door) {
    return DOORS[door] || door;
}

/** A stored event's detail in the words of now. Events are kept a year as written, in two shapes from before: "door remote",
 * and "..., signed in at the public door". Nothing else of the text is touched: it may hold a name someone chose. */
export function inTodaysWords(detail) {
    return detail.replace(/door (remote|public)/, (_said, door) => doorName(door))
        .replace(/(signed in at the (?:private|public)) door/, '$1 address');
}

/** How many are signed in at a door now, /api/activity/home's `sessions`: none can be at this PC, and one not read is no 0. */
export function signedInWords(sessions) {
    if (sessions === null) return '-';
    return typeof sessions === 'number' ? String(sessions) : `not read: ${sessions.error}`;
}
