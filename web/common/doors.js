/** What each door is called on every page, by the word it is stored by (tagpup/web/security.py's REMOTE_DOOR, PUBLIC_DOOR). */
const DOORS = { remote: 'private door', public: 'public door' };

export function doorName(door) {
    return DOORS[door] || door;
}

/** How many are signed in at a door now, /api/activity/home's `sessions`: none can be at this PC, and one not read is no 0. */
export function signedInWords(sessions) {
    if (sessions === null) return '-';
    return typeof sessions === 'number' ? String(sessions) : `not read: ${sessions.error}`;
}
