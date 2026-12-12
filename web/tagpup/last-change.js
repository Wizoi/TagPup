/**
 * "Last changed by Tern Holloway, 2026-12-12 10:31" under a library photo's size and camera (docs/plans/
 * usage-statistics-and-edit-audit.md, cut 3; GET /api/history/last-change): the newest applied change with an actor that
 * wrote the photo's file or row. The server says it to the admin and this PC, and to the person who made it; to anyone
 * else, and for a photo no signed-in person changed (every change before accounts), it says nothing and the line is not
 * shown. Asked only of one who may contribute (a viewer made no change), each time a photo is shown; a reply for a photo
 * no longer shown is dropped.
 */
import { api } from './common/api.js';
import { can } from './common/me.js';
import { state } from './state.js';

const item = () => document.getElementById('detail-changed-item');

/** The line of `photo` (its record), asked of the server; hidden until it answers, and for a photo of no id. */
export function showLastChange(photo) {
    const line = item();
    if (!line) return Promise.resolve();
    line.classList.add('hidden');
    if (!photo || !Number.isInteger(photo.id) || !can('contribute')) return Promise.resolve();
    const asked = photo.path;
    return api.json(`/api/history/last-change?photo=${photo.id}`).then(data => {
        const last = data && data.last;
        if (!last || state.activePhotoPath !== asked) return;
        document.getElementById('detail-changed').textContent = `${last.by}, ${last.when}`;
        line.classList.remove('hidden');
    }).catch(err => console.error('Could not read who last changed the photo:', err));
}
