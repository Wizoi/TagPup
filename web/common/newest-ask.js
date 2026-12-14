/**
 * A page that reads a list or a view asks it as the newest ask: `slot` is its state ({ asked }, and on the desktop `open`);
 * a reply is drawn, or a failure said, only while this is still the newest ask, the page (`still`) still where it was
 * asked and the library the same (a slower reply for an earlier ask, a page left, a library switched, draws nothing).
 * `still` is the page's own: the desktop's, its slot still open; the phone's, the screen and its place unchanged
 * (mobile-screens.js stillShown).
 */
import { libraryIn } from './api.js';

/** Is the reply to `slot`'s newest ask, made now, still wanted later: no ask since, `still()`, the library the same. */
export function stillNewest(slot, still = () => slot.open) {
    const asked = slot.asked;
    const library = libraryIn(window.location.pathname);
    return () => asked === slot.asked && still() && library === libraryIn(window.location.pathname);
}

/** `reading` (a promise) as the newest ask of `slot`: `draw(reply, asked)` or `fail(err)` while it still is. */
export function askNewest(slot, reading, draw, fail, still = () => slot.open) {
    const asked = ++slot.asked;
    const wanted = stillNewest(slot, still);
    return reading.then(reply => (wanted() ? draw(reply, asked) : null), err => {
        if (wanted()) fail(err);
    });
}
