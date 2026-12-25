/** What each door is called on every page, by the word it is stored by (tagpup/web/security.py's REMOTE_DOOR, PUBLIC_DOOR). */
const DOORS = { remote: 'private door', public: 'public door' };

export function doorName(door) {
    return DOORS[door] || door;
}
