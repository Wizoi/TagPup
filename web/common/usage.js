/**
 * What family look at, counted by the page (docs/plans/usage-statistics-and-edit-audit.md; POST /api/usage,
 * tagpup/services/usage.py). The browser keeps thumbnails and photos, so the server cannot count views: the page does.
 *
 *     usage.watch(card, photoId)     a grid's card: seen once it is half on screen for SEEN_AFTER_MS, once a page load
 *     usage.unwatch(card)            a card let go (a card removed is let go by itself at the next send)
 *     usage.shown(photoId)           a photo put on show by the page itself (a stage's hero): seen, once a page load,
 *                                    never opened, and not while the tab is hidden
 *     usage.opened(photoId)          a photo the person opened large; usage.closed() when it is not: how long, paused
 *                                    while hidden
 *     usage.closed(photoId)          that photo's view closed, and no other's: the phone's story put away
 *
 * Opened is a deliberate act (the main session, 2026-12-12): the lightbox, the photo view, the phone's story, and a
 * slideshow the person started (one open a frame). A stage turning by itself only shows: Home left open is no opens.
 *
 * A photo shown while the tab is hidden (a slideshow or a stage turning in a tab behind another) is not opened: the last
 * one shown is opened when the tab is shown again, so frames no one saw count nothing.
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
    const out = { seen: [], opened: [] };
    let observer = null;
    let view = null;                 // { id, ms, since }: the photo shown large while the tab is shown
    let resume = null;               // { id, fresh }: the photo shown large while the tab is hidden, opened when it is
                                     // shown (`fresh`: never counted, an open; else its time goes on, not a second view)

    const size = () => out.seen.length + out.opened.length;

    function start() {
        if (observer !== null) return;
        // A page without IntersectionObserver (the tests' jsdom) counts what it opens and nothing it scrolls past.
        observer = env.Observer ? new env.Observer(noticed, { threshold: 0.5 }) : false;
        env.every(send, SEND_EVERY_MS);
        env.win.addEventListener('pagehide', going);
        // Hidden, the view open is closed into the batch and sent: a phone may end a hidden tab with no pagehide. Shown
        // again, it is opened again.
        env.doc.addEventListener('visibilitychange', () => {
            if (env.doc.hidden) {
                if (view) { resume = { id: view.id, fresh: false }; close(); }
                send();
            } else if (resume !== null) {
                const { id, fresh } = resume;
                resume = null;
                if (!view) view = { id, ms: 0, since: env.now(), resumed: !fresh };
            }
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
        if (size() >= SEND_AT) send();
    }

    function shown(photoId) {
        if (!Number.isInteger(photoId) || env.doc.hidden) return;
        start();
        count(photoId);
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
        close();
        start();
        if (env.doc.hidden) {
            resume = { id: photoId, fresh: !(resume && resume.id === photoId) || resume.fresh };
            return;
        }
        resume = null;
        view = { id: photoId, ms: 0, since: env.now() };
    }

    /** The view closed by the page: any (no id), or only `photoId`'s, open or waiting for the tab to be shown. */
    function closed(photoId) {
        const open = view ? view.id : resume ? resume.id : null;
        if (photoId !== undefined && photoId !== open) return;
        resume = null;
        close();
    }

    function close() {
        if (!view) return;
        const ms = Math.min(MOST_VIEW_MS, view.ms + env.now() - view.since);
        out.opened.push(view.resumed ? [view.id, Math.round(ms), 0] : [view.id, Math.round(ms)]);   // 0: time only
        view = null;
        if (size() >= SEND_AT) send();
    }

    function going() {
        close();
        send();
    }

    /** The batch sent, and forgotten whether it arrived or not; and the cards removed from the page let go. */
    function send() {
        for (const card of ids.keys()) if (!card.isConnected) unwatch(card);
        if (!size()) return;
        const body = { seen: out.seen.splice(0), opened: out.opened.splice(0) };
        if (!env.signedIn()) return;          // this PC's own door, or not known yet: nothing leaves the page
        try {
            Promise.resolve(env.send(body)).catch(() => {});
        } catch { /* dropped */ }
    }

    return { watch, unwatch, shown, opened, closed, send };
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
    shown: (photoId) => counter().shown(photoId),
    opened: (photoId) => counter().opened(photoId),
    closed: (photoId) => counter().closed(photoId),
});
