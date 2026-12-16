/**
 * Where a photo was taken, as both pages show it (owner 2026-12-16): Image Details' Location line (web/tagpup/photo-place.js)
 * and the phone's Location row (mobile-photo.js); a public share page shows none. The position is the record's raw
 * metadata's Composite:GPSLatitude and GPSLongitude (tagpup.core.fields.METADATA_FIELDS; signed decimal degrees, a number
 * in a row as stored, text in a fresh read), which the photo record carries (tagpup.services.photos.page_record). 0, 0 is no
 * place: a camera without a fix writes it (68 of photo_index's 1,645 photos holding a position, counted 2026-12-16).
 */

const LATITUDE = 'Composite:GPSLatitude';
const LONGITUDE = 'Composite:GPSLongitude';

/** A degree value of the raw metadata as a number within `limit`, or null: a number, or text of one. */
function degrees(value, limit) {
    if (Array.isArray(value)) value = value.length === 1 ? value[0] : null;
    if (typeof value === 'string') value = value.trim() === '' ? NaN : Number(value);
    if (typeof value !== 'number' || !Number.isFinite(value) || Math.abs(value) > limit) return null;
    return value;
}

/** `{ lat, lon }` of a photo record's raw metadata, or null when it holds no position (or 0, 0). */
export function locationOf(photo) {
    const raw = photo && photo.raw_metadata;
    if (!raw || typeof raw !== 'object') return null;
    const lat = degrees(raw[LATITUDE], 90);
    const lon = degrees(raw[LONGITUDE], 180);
    if (lat === null || lon === null || (lat === 0 && lon === 0)) return null;
    return { lat, lon };
}

/** The Google Maps page of a place: a pin at it, on a computer and on a phone (Maps' documented search URL). */
export function mapLink(place) {
    return `https://www.google.com/maps/search/?api=1&query=${place.lat},${place.lon}`;
}

/** A place as the pages say it: "47.60621, -122.33207". */
export function locationSaid(place) {
    return `${place.lat.toFixed(5)}, ${place.lon.toFixed(5)}`;
}
