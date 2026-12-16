/**
 * Where a photo was taken, under its camera in Image Details (owner 2026-12-16): the GPS position its file holds, as a link
 * that opens it in Google Maps in a new tab. The position is the raw metadata's Composite:GPSLatitude and GPSLongitude
 * (tagpup.core.fields.METADATA_FIELDS; signed decimal degrees, a number in a row as stored, text in a fresh read), which
 * the page's photo record carries (tagpup.services.photos.page_record). The line is hidden for a photo with none, and for
 * 0, 0: a camera without a fix writes it (68 of photo_index's 1,645 photos holding a position, counted 2026-12-16), and
 * no photo of the library was taken in the Gulf of Guinea.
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

/** Show `photo`'s place in Image Details, or hide the line for a photo with none (and for no photo). */
export function showLocation(photo) {
    const item = document.getElementById('detail-place-item');
    const link = document.getElementById('detail-place');
    if (!item || !link) return;
    const place = locationOf(photo);
    item.classList.toggle('hidden', !place);
    if (!place) {
        link.removeAttribute('href');
        link.querySelector('.detail-place-text').textContent = '';
        return;
    }
    const said = `${place.lat.toFixed(5)}, ${place.lon.toFixed(5)}`;
    link.href = mapLink(place);
    link.querySelector('.detail-place-text').textContent = said;
    link.title = `Open ${said} in Google Maps`;
}
