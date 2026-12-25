/**
 * Where a photo's file and a clip's file are asked for: the one spelling of /api/photo-file and /api/video-file, both
 * pages' (the desktop's picture, grid and player; the phone's Photo screen). Each carries the row's modified time
 * (`mtime`, which a folder's record and a library card both carry), so a file turned or rewritten on the PC is a new
 * address, and the browser's kept copy of the old one is not shown.
 */
import { api } from './api.js';

/**
 * The photo's file at `size` pixels on its long side (none: the file whole), for an img's src: turned upright, unless
 * `stored` asks for the pixels as stored, which the Faces page draws its face boxes over. Named by its id
 * when the index recorded it (a library card, a Today pick, the phone's), by its path only for a photo no library row
 * names (a folder's photo, Just look), which the server answers to this PC's own browser alone (#4293). Of `library`'s,
 * when the photo is not of the page's (Admin's Looked at).
 */
export function photoFileUrl(photo, size = 0, { stored = false, library = '' } = {}) {
    const named = Number.isInteger(photo.id) ? `id=${photo.id}` : `path=${encodeURIComponent(photo.path)}`;
    const url = library ? api.inLibrary(library).url : api.image;
    return url(`/api/photo-file?${named}${size ? `&size=${size}` : ''}`
        + (stored ? '&stored=1' : '')
        + `&v=${encodeURIComponent(photo.mtime || 0)}`);
}

/**
 * How a request about a clip names it, `{ id }` or `{ path }`: by its id when the index recorded it, by its path when no
 * library holds it (a folder's clip organized before it is indexed; DECISIONS 2026-12-04, A CLIP IS PLAYED AND CONVERTED
 * BY PATH). The one rule of a route's query (clipQuery) and of Convert's body (clip-convert.js).
 */
export function clipNamed(photo) {
    return photo.id !== undefined ? { id: photo.id } : { path: photo.path };
}

function clipQuery(photo) {
    const [[key, value]] = Object.entries(clipNamed(photo));
    return `${key}=${encodeURIComponent(value)}`;
}

/** The route a clip is played from, by its id or its path (not prefixed with the library: api.url and api.fetch put it there). */
export function videoRoute(photo) {
    return `/api/video-file?${clipQuery(photo)}&v=${encodeURIComponent(photo.mtime || 0)}`;
}

/** The route a library's clip `id` is played from as its playable copy (/api/video-file's `copy=playable`), stamped `v`. */
export function copyRoute(id, v) {
    return `${videoRoute({ id, mtime: v })}&copy=playable`;
}

/** The route that says what a clip needs before this browser plays it (/api/clip/convert-plan), naming it as videoRoute does. */
export function clipPlanRoute(photo) {
    return `/api/clip/convert-plan?${clipQuery(photo)}`;
}
