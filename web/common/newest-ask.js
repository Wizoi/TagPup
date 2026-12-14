/**
 * A page that reads a list or a view asks it as the newest ask: `slot` is its state ({ open, asked }); a reply is drawn,
 * or a failure said, only while this is still the newest ask, the page still open and the library the same (a slower
 * reply for an earlier ask, a page left, a library switched, draws nothing).
 */
import { libraryIn } from './api.js';

/** `reading` (a promise) as the newest ask of `slot`: `draw(reply, asked)` or `fail(err)` while it still is. */
export function askNewest(slot, reading, draw, fail) {
    const asked = ++slot.asked;
    const library = libraryIn(window.location.pathname);
    const current = () => slot.open && asked === slot.asked && library === libraryIn(window.location.pathname);
    return reading.then(reply => (current() ? draw(reply, asked) : null), err => {
        if (current()) fail(err);
    });
}
