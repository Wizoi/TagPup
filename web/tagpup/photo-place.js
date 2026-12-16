/**
 * Where a photo was taken, under its camera in Image Details (owner 2026-12-16): the GPS position its file holds, as a link
 * that opens it in Google Maps in a new tab; the line is hidden for a photo with none. What a position is, its link and its
 * words are both pages' (web/common/photo-location.js).
 */
import { locationOf, locationSaid, mapLink } from './common/photo-location.js';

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
    const said = locationSaid(place);
    link.href = mapLink(place);
    link.querySelector('.detail-place-text').textContent = said;
    link.title = `Open ${said} in Google Maps`;
}
