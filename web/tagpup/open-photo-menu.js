// TagPup's page: beside the open photo's heart (owner, 2026-12-16), Add to collections -- the one icon, Collections with a +
// (DECISIONS 2026-12-18), the panel's for a selection too, as the phone's Photo screen offers it (mobile-collections.js),
// through the one checklist collections-calls.js asks (collectionsAsked: the person's collections, those holding it
// ticked; a tick adds it, an untick takes it out) -- and the photo's own menu (web/common/photo-menu.js: Download
// original, Copy link, at this PC its path). Add is shown for a photo of the library (one with an id); a click while its
// checklist or writes are out sends nothing more. The menu is drawn for every photo opened, by its id when it has
// one, by its path (this PC's own browser alone, #4293) when not.
import { failureSaid } from './common/api.js';
import { checklistSaid, collectionsAsked } from './common/collections-calls.js';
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

/** The open photo put in the collections ticked and taken out of those unticked, the server's counts said (through
 * changeCollections, so the hearts are read again); nothing when the photo changed meanwhile. */
function addOpenPhoto() {
    const id = state.favorites.photoId;
    if (state.collections.adding || !Number.isInteger(id)) return null;
    state.collections.adding = true;
    return collectionsAsked([id], { title: 'Collections', send: changeCollections, stillHere: () => state.favorites.photoId === id })
        .then(done => done && setStatus('ready', checklistSaid(done)),
            err => setStatus('error', [err.done && err.done.length ? checklistSaid(err.done) : '',
                failureSaid(err, 'Not saved: the server did not answer.')].filter(Boolean).join(' '), { transient: false }))
        .finally(() => { state.collections.adding = false; });
}

export function wireOpenPhotoMenu() {
    const add = byId('btn-photo-collect');
    if (add) add.addEventListener('click', addOpenPhoto);
}
