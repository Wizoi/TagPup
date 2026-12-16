// TagPup's page: beside the open photo's heart (owner, 2026-12-16), Add to a collection -- as the phone's Photo screen
// offers it (mobile-collections.js), through the one question collections-calls.js asks (addAsked: the person's
// collections, those holding it marked, and New collection) -- and the photo's own menu (web/common/photo-menu.js:
// Download original, Copy link, at this PC its path and File Explorer). Add is shown for a photo of the library (one with
// an id); a click while an add is out sends nothing more. The menu is drawn for every photo opened, by its id when it has
// one, by its path (this PC's own browser alone, #4293) when not.
import { failureSaid } from './common/api.js';
import { addAsked, addedSaid } from './common/collections-calls.js';
import { baseName } from './common/paths.js';
import { closePhotoMenu, photoMenu } from './common/photo-menu.js';
import { changeCollections } from './collections-page.js';
import { isVideo } from './media.js';
import { state } from './state.js';
import { setStatus } from './status.js';

const byId = (id) => document.getElementById(id);

/** The open photo, as photo-menu.js reads a card. */
const cardOf = (record) => ({ id: record.id, path: record.path, name: baseName(record.path), mtime: record.mtime,
    media: isVideo(record) ? 'video' : 'photo' });

/** Draw the controls for `record`, the photo just opened (a folder's record or a library view's). */
export function paintOpenPhotoMenu(record) {
    const add = byId('btn-photo-collect');
    const slot = byId('photo-menu-slot');
    if (!add || !slot) return;
    add.hidden = !record || !Number.isInteger(record.id);
    closePhotoMenu();
    slot.replaceChildren(...(record ? [photoMenu(cardOf(record))] : []));
}

/** The open photo added to a collection picked or made, the server's count said; nothing when the photo changed meanwhile. */
function addOpenPhoto() {
    const id = state.favorites.photoId;
    if (state.collections.adding || !Number.isInteger(id)) return null;
    state.collections.adding = true;
    return addAsked({ photos: [id] }, { title: 'Add to a collection', photos: [id], send: changeCollections,
        stillHere: () => state.favorites.photoId === id })
        .then(done => done && setStatus('ready', addedSaid(done.added, done.name)),
            err => setStatus('error', failureSaid(err, 'Nothing was added: the server did not answer.'), { transient: false }))
        .finally(() => { state.collections.adding = false; });
}

export function wireOpenPhotoMenu() {
    const add = byId('btn-photo-collect');
    if (add) add.addEventListener('click', addOpenPhoto);
}
