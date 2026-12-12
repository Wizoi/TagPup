/**
 * What family look at, counted by the page (docs/plans/usage-statistics-and-edit-audit.md; POST /api/usage,
 * tagpup/services/usage.py). The browser keeps thumbnails and photos, so the server cannot count views: the page does.
 *
 *     usage.watch(card, photoId)     a grid's card: seen once it is half on screen for SEEN_AFTER_MS, once a page load
 *     usage.unwatch(card)            a card let go (a card removed is let go by itself at the next send)
 *     usage.opened(photoId)          a photo shown large; usage.closed() when it is not: how long, paused while hidden
 *     usage.visit(place, device)     a sitting: 'folder:<id>', 'person:<id>', 'today' or 'search'
 *
 * Scrolling does no work per frame but the observer's callback: a timer started or cleared for a card. Batches go every
 * SEND_EVERY_MS, at SEND_AT items and as the page goes (pagehide, or hidden: a phone may end a hidden tab), through
 * api.report (keepalive, not a write the page waits on); a failure is dropped, never retried, never shown. Nothing is
 * sent at this PC's own door, nor before /api/me says who is signed in (web/common/me.js): the owner is not counted.
 */
import { api } from './api.js';
import { whoIsSignedIn } from './me.js';

export const SEEN_AFTER_MS = 1000;
export const SEND_EVERY_MS = 30000;
export const SEND_AT = 200;
/** The longest one view counts (the server caps it too). */
export const MOST_VIEW_MS = 5 * 60 * 1000;

/** A counter over `env`: { win, doc, Observer, send(body), signedIn(), now(), later(fn, ms), cancel(t), every(fn, ms) }. */
export function makeUsage(env) {
    const seen = new Set();          // the ids counted seen this page load
    const timers = new Map();        // card -> its pending SEEN_AFTER_MS timer
    const ids = new Map();           // card watched -> its photo id
    const out = { seen: [], opened: [], visits: [] };
    let observer = null;
    let view = null;                 // { id, ms, since }: the photo shown large, `since` null while hidden
    let sitting = null;              // { place, device, started, seen, opened, ms }

    const size = () => out.seen.length + out.opened.length + out.visits.length;

    function start() {
        if (observer !== null) return;
        // A page without IntersectionObserver (the tests' jsdom) counts what it opens and nothing it scrolls past.
        observer = env.Observer ? new env.Observer(noticed, { threshold: 0.5 }) : false;
        env.every(send, SEND_EVERY_MS);
        env.win.addEventListener('pagehide', going);
        env.doc.addEventListener('visibilitychange', () => {
            if (view) {
                if (env.doc.hidden && view.since !== null) { view.ms += env.now() - view.since; view.since = null; }
                else if (!env.doc.hidden && view.since === null) view.since = env.now();
            }
            if (env.doc.hidden) send();
        });
    }

    function noticed(entries) {
        for (const entry of entries) {
            const card = entry.target;
            if (entry.isIntersecting && entry.intersectionRatio >= 0.5) {
                const id = ids.get(card);
                if (id !== undefined && !seen.has(id) && !timers.has(card)) {
                    timers.set(card, env.later(() => { timers.delete(card); count(id); }, SEEN_AFTER_MS));
                }
            } else if (timers.has(card)) {
                env.cancel(timers.get(card));
                timers.delete(card);
            }
        }
    }

    function count(id) {
        if (seen.has(id)) return;
        seen.add(id);
        out.seen.push(id);
        if (sitting) sitting.seen += 1;
        if (size() >= SEND_AT) send();
    }

    function watch(card, photoId) {
        if (!card || !Number.isInteger(photoId)) return;
        start();
        if (!observer) return;
        ids.set(card, photoId);
        observer.observe(card);
    }

    function unwatch(card) {
        if (!ids.has(card)) return;
        if (timers.has(card)) { env.cancel(timers.get(card)); timers.delete(card); }
        ids.delete(card);
        if (observer) observer.unobserve(card);
    }

    function opened(photoId) {
        if (!Number.isInteger(photoId) || (view && view.id === photoId)) return;
        closed();
        start();
        view = { id: photoId, ms: 0, since: env.doc.hidden ? null : env.now() };
    }

    function closed() {
        if (!view) return;
        const ms = Math.min(MOST_VIEW_MS, view.ms + (view.since === null ? 0 : env.now() - view.since));
        out.opened.push([view.id, Math.round(ms)]);
        if (sitting) { sitting.opened += 1; sitting.ms += ms; }
        view = null;
        if (size() >= SEND_AT) send();
    }

    function endSitting() {
        if (!sitting) return;
        const at = env.now();
        out.visits.push([sitting.place, sitting.device, 0, Math.round(at - sitting.started), sitting.seen, sitting.opened,
            Math.round(sitting.ms)]);
        sitting = null;
    }

    function visit(place, device = 'desktop') {
        endSitting();
        start();
        sitting = { place: String(place), device, started: env.now(), seen: 0, opened: 0, ms: 0 };
    }

    function going() {
        closed();
        endSitting();
        send();
    }

    /** The batch sent, and forgotten whether it arrived or not; and the cards removed from the page let go. */
    function send() {
        for (const card of ids.keys()) if (!card.isConnected) unwatch(card);
        if (!size()) return;
        const body = { seen: out.seen.splice(0), opened: out.opened.splice(0), visits: out.visits.splice(0) };
        if (!env.signedIn()) return;          // this PC's own door, or not known yet: nothing leaves the page
        try {
            Promise.resolve(env.send(body)).catch(() => {});
        } catch { /* dropped */ }
    }

    return { watch, unwatch, opened, closed, visit, send };
}

/** The page's one counter, made at its first use. */
let made = null;
function counter() {
    if (!made) {
        made = makeUsage({
            win: window, doc: document, Observer: window.IntersectionObserver,
            send: (body) => api.report('/api/usage', body),
            signedIn: () => whoIsSignedIn() !== null,
            now: () => performance.now(),
            later: (fn, ms) => setTimeout(fn, ms), cancel: (t) => clearTimeout(t), every: (fn, ms) => setInterval(fn, ms),
        });
    }
    return made;
}

export const usage = Object.freeze({
    watch: (card, photoId) => counter().watch(card, photoId),
    unwatch: (card) => counter().unwatch(card),
    opened: (photoId) => counter().opened(photoId),
    closed: () => counter().closed(),
    visit: (place, device) => counter().visit(place, device),
});
