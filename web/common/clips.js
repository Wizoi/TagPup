/**
 * A clip played in a page's `<video>`, let go of. Stopped is no src at all: paused, its src removed and load() asked, so
 * the browser lets go of the stream and the server of the file (it reads a clip a range at a time, and a range being read
 * as the file is written makes Windows refuse the write). Every player of the pages stops through it: TagPup's panel
 * (media.js), the phone's Photo screen (mobile-photo.js) and the library's zoom (image-zoom.js), each a browser's own
 * player with its controls.
 */
export function letGoOfClip(video) {
    video.pause();
    video.removeAttribute('src');
    video.load();
}
