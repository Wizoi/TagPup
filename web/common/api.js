/**
 * Every request a page makes, and every /api/ image it shows, carries the library.
 *
 * The first part of the page's URL names the library -- /ridge-track/ -- and the server
 * answers /ridge-track/api/tags from that library (tagpup/web/libraries.py). A request
 * without it goes nowhere: there is no startup library to fall back on (#100). The
 * pages used to get this by replacing `fetch` and HTMLImageElement's `src` setter with
 * versions that put the library in front of /api/ -- a copy in each page, reaching
 * every call silently, including ones that were not the page's. Now a page asks here:
 *
 *     api.json('/api/tags').then(tags => ...)           // the reply's JSON
 *     api.fetch('/api/photo/rotate', { method: ... })   // the Response, for its status
 *     img.src = api.image(`/api/face-crop?id=${id}`)
 *     api.url('/api/people')                            // /ridge-track/api/people
 *
 * What covers every library -- the Activity page's /api/activity/ -- is asked under no
 * library, whatever the page's URL names: `api.site.json('/api/activity/now')`,
 * `api.site.fetch(...)`, `api.site.url(...)`. A library other than the page's: `api.inLibrary(name).json('/api/x')`.
 *
 * The library is read from the page's URL at each call, and `fetch` is looked up at
 * each call, so the page tests' stub answers (tests/frontend/harness.mjs).
 *
 * While the server moves onto a new version (tagpup.web.lifecycle) it
 * answers a request 503 with X-TagPup-Updating, having done nothing with it, and then
 * answers nothing while it restarts. A request so turned away is sent again after the
 * Retry-After it was given, and again while nothing answers, for up to UPDATE_WAIT_MS:
 * the page waits out the update rather than showing it as an error. A request that finds
 * nothing answering (a TypeError, as a browser says it) with no update said is sent once
 * more after FIRST_FAILURE_RETRY_MS, if it only reads (GET, HEAD):
 * a launch replacing the server (tagpup/launcher.py) ends the old one and listens on its
 * ports within a second, and a page that sent nothing while the old one drained meets
 * that gap with its first request. A write is not sent again: a connection reset after
 * it was sent may have lost the answer of a write that was done, and doing it twice --
 * a bulk start, a tag write, a rename -- is worse than its error, which the page shows
 * as before (the banner then says the server was updated). An /api/ image has
 * no such retry: one that fails makes the page ask how the server is, and once it has
 * seen the server away and answering again, it asks for the image again
 * (imagesAfterAnUpdate).
 *
 * Every response names the version answering (X-TagPup-Version). A page left open while
 * its server was replaced by another version -- a launch or an install of a newer one --
 * would run its old code against the new server: the first response
 * naming a version other than the one before is announced as a `tagpup:updated` event,
 * which web/common/roots-banner.js shows as a banner asking to reload. Not reloaded for
 * the owner: a caption half typed would go with it.
 *
 * At the remote door (tagpup/web/auth.py) every write carries X-TagPup: 1, which a form of another site cannot send,
 * and a 401 (no session, or one ended: signed out in another tab, disabled) sends the page to /signin?next=<where it
 * was>, once. A 403 of a library's route is announced as `tagpup:refused` (detail: the URL): web/common/me.js asks again
 * what the person may do, their role having perhaps changed.
 */

/** How long a request waits out a server moving onto a new version. */
const UPDATE_WAIT_MS = 120000;

/** How long to wait before sending again when nothing answered. */
const RESTART_RETRY_MS = 1000;

/** How long to wait before the one more try of a request nothing answered, no update said. */
const FIRST_FAILURE_RETRY_MS = 1500;

/** First URL parts that are no library's name: the routes (tagpup.core.library.ROUTES; tests/test_library.py holds the two alike). */
const NOT_A_LIBRARY = ['activity', 'api', 'common', 'faces', 'gui', 'gui_tagpup', 'signin', 'welcome', 'add-phone', 'workbench', 'about', 'privacy', 'terms', 'help', 'account', 'passkeys', 's', 'robots.txt'];

/**
 * The library a page's URL path names, or '' for none: its first part that is neither
 * a route nor a file (/index.html). This splits a URL, not a tag.
 */
export function libraryIn(pathname) {
    for (const segment of String(pathname || '').split('/')) {
        if (segment && !NOT_A_LIBRARY.includes(segment) && !segment.includes('.')) return segment;
    }
    return '';
}

/**
 * Which page of its library a URL path is: what follows the library's part ('' for an app's own page, 'mobile.html',
 * 'workbench/'), or the whole path after / where it names no library.
 */
export function pageIn(pathname) {
    const path = String(pathname || '/');
    const library = libraryIn(path);
    if (!library) return path.replace(/^\//, '');
    const at = path.indexOf('/' + library + '/');
    return at < 0 ? '' : path.slice(at + library.length + 2);
}

/** The library this page is open on, or '' at the site's root. */
function pageLibrary() {
    return libraryIn(location.pathname);
}

/** '/api/x' (or 'api/x') under the page's library; anything else as it is. */
function apiUrl(path) {
    const text = String(path);
    const route = text.startsWith('api/') ? '/' + text : text;
    if (!route.startsWith('/api/')) return text;
    const library = pageLibrary();
    return library ? '/' + library + route : route;
}

/**
 * What a page with no library may ask: which libraries there are, and to make one --
 * and what a new one may be called (/api/rules), and what the person may do (/api/me: New library is this PC's).
 */
function askableWithoutALibrary(route) {
    return /^\/api\/(?:databases|rules|server|me)(?:\/|\?|$)/.test(route);
}

/** Was `res` a refusal because the server is moving onto a new version? */
function refusedForAnUpdate(res) {
    return !!res && res.status === 503 && !!res.headers && typeof res.headers.get === 'function'
        && !!res.headers.get('X-TagPup-Updating');
}

/**
 * A library whose root this machine does not place is answered 409 with the sentence that says
 * so and X-TagPup-Roots-Problem (tagpup/web/roots_gate.py): announced on the document as a
 * `tagpup:roots-problem` event, which web/common/roots-banner.js shows as a banner. The reply
 * itself goes on to the caller as it is.
 */
function announceRootsProblem(res) {
    if (!res || res.status !== 409 || !res.headers || typeof res.headers.get !== 'function') return;
    if (!res.headers.get('X-TagPup-Roots-Problem') || typeof res.clone !== 'function') return;
    res.clone().json().then(body => {
        document.dispatchEvent(new CustomEvent('tagpup:roots-problem', { detail: { message: body && body.error } }));
    }).catch(() => {});
}

/** Set once a request's paths have been rewritten, so the page is told once per load. */
let rootsMovedAnnounced = false;

/**
 * A response whose request carried an old place's paths (the server rewrote them,
 * X-TagPup-Roots-Moved: the root's name) says the page is out of date: announced once as a
 * `tagpup:roots-moved` event, which web/common/roots-banner.js shows and answers by reloading.
 */
function announceRootsMoved(res) {
    if (rootsMovedAnnounced || !res || !res.headers || typeof res.headers.get !== 'function') return;
    const root = res.headers.get('X-TagPup-Roots-Moved');
    if (!root || typeof document === 'undefined') return;
    rootsMovedAnnounced = true;
    document.dispatchEvent(new CustomEvent('tagpup:roots-moved', { detail: { root } }));
}

/** The version the page's first response named, and whether another has been announced. */
let versionSeen = null;
let updateAnnounced = false;

/**
 * A response naming a version other than the one the page's first response named: the server
 * was replaced while the page was open. Announced once as a `tagpup:updated` event.
 */
function announceVersion(res) {
    if (updateAnnounced || !res || !res.headers || typeof res.headers.get !== 'function') return;
    const version = res.headers.get('X-TagPup-Version');
    if (!version) return;
    if (versionSeen === null) {
        versionSeen = version;
        return;
    }
    if (version === versionSeen || typeof document === 'undefined') return;
    updateAnnounced = true;
    document.dispatchEvent(new CustomEvent('tagpup:updated', { detail: { from: versionSeen, to: version } }));
}

function pause(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

/** Does a request with these fetch `options` only read: GET or HEAD? */
function onlyReads(options) {
    const method = String((options && options.method) || 'GET').toUpperCase();
    return method === 'GET' || method === 'HEAD';
}

/**
 * fetch(url, options), sent again while the server is moving onto a new version: after
 * a refusal saying so, and -- once one has said so -- while nothing answers.
 */
function fetchThroughAnUpdate(url, options, started = Date.now(), updating = false, retried = false) {
    const again = (ms) => pause(ms).then(() => fetchThroughAnUpdate(url, options, started, true, retried));
    return fetch(url, options).then(res => {
        announceVersion(res);
        announceRootsProblem(res);
        announceRootsMoved(res);
        if (refusedForAnUpdate(res) && Date.now() - started < UPDATE_WAIT_MS) {
            const seconds = Number(res.headers.get('Retry-After'));
            return again(Number.isFinite(seconds) && seconds >= 0 ? seconds * 1000 : RESTART_RETRY_MS);
        }
        return res;
    }, err => {
        if (updating && Date.now() - started < UPDATE_WAIT_MS) return again(RESTART_RETRY_MS);
        if (!updating && !retried && err && err.name === 'TypeError' && onlyReads(options)) {
            return pause(FIRST_FAILURE_RETRY_MS).then(() => fetchThroughAnUpdate(url, options, started, false, true));
        }
        throw err;
    });
}

/** Pages that are the sign-in's own: a 401 there is the page's to show, not a move to itself. */
const SIGN_IN_PAGES = ['/signin', '/welcome'];
let signInAsked = false;

/**
 * A 401 from the remote door: the page goes to sign in, keeping its address to come back to, once however many arrive.
 * True while it is going: the request's caller is then answered nothing at all (`leaving`), so no failure is painted on
 * a page about to be replaced (Today said "the server did not answer" for a moment before the sign-in page).
 */
function signInOn401(res) {
    if (!res || res.status !== 401 || typeof location === 'undefined') return false;
    if (SIGN_IN_PAGES.includes(location.pathname)) return false;
    if (!signInAsked) {
        signInAsked = true;
        location.assign('/signin?next=' + encodeURIComponent(location.pathname + location.search + location.hash));
    }
    return true;
}

/** What a request answered 401 gives its caller while the page goes to sign in: a promise that never settles. */
function leaving() {
    return new Promise(() => {});
}

/** `options` with X-TagPup: 1 among its headers, a plain object's or a Headers'. */
function fromThePage(options) {
    const headers = options && options.headers;
    if (headers && typeof headers.set === 'function') {
        headers.set('X-TagPup', '1');
        return options;
    }
    return { ...(options || {}), headers: { ...(headers || {}), 'X-TagPup': '1' } };
}

/** Requests that write (not GET or HEAD) in flight now; every change is announced on the document as `tagpup:writes` (web/common/batch-strip.js). */
let writesOut = 0;

function sendTracked(url, options) {
    if (onlyReads(options)) return fetchThroughAnUpdate(url, options).then(res => (signInOn401(res) ? leaving() : res));
    options = fromThePage(options);
    const count = (by) => {
        writesOut += by;
        if (typeof document !== 'undefined') document.dispatchEvent(new CustomEvent('tagpup:writes', { detail: { writes: writesOut } }));
    };
    count(1);
    return fetchThroughAnUpdate(url, options).finally(() => count(-1)).then(res => (signInOn401(res) ? leaving() : res));
}

/**
 * What a request of a library's route is answered with on a page naming none: a sentence the page shows as it is
 * (`said`), for it says what to do. The remote door's root names none until the person chooses one in the pill, and
 * Today asked there said "the server did not answer".
 */
export const NO_LIBRARY_OPEN = 'No library is open: choose one from the list at the top.';

/**
 * The server's Response to `path` under the page's library. With no library in the
 * URL only the picker's routes are asked: every other one needs a library, and a page
 * that asked anyway got a 404 for each and showed them as errors.
 */
function apiFetch(path, options) {
    const url = apiUrl(path);
    if (!pageLibrary() && url.startsWith('/api/') && !askableWithoutALibrary(url)) {
        const none = new Error(NO_LIBRARY_OPEN);
        none.said = true;
        return Promise.reject(none);
    }
    return sendTracked(url, options).then(res => (announceRefused(res, url), res));
}

/**
 * A report the page does not wait on (web/common/usage.js): `body` POSTed as JSON to `path` under the page's library,
 * with keepalive so it is sent as the page goes. Not a write: no `tagpup:writes`, no wait through an update, no move to
 * sign in at a 401. Resolves to the Response, or null when it could not be sent; never rejects.
 */
function apiReport(path, body) {
    if (!pageLibrary()) return Promise.resolve(null);
    const options = fromThePage({ method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body) });
    return fetch(apiUrl(path), options).then(res => (announceVersion(res), res), () => null);
}

/** A refusal of a library's route (403): announced, for what the page offers to be asked again (me.js). */
function announceRefused(res, url) {
    if (!res || res.status !== 403 || typeof document === 'undefined') return;
    document.dispatchEvent(new CustomEvent('tagpup:refused', { detail: { url } }));
}

/** The reply's JSON, whatever its status: callers read `success` and `error` from it. */
function apiJson(path, options) {
    return apiFetch(path, options).then(res => res.json());
}

/**
 * A reply's JSON when the server answered 2xx; else a rejection whose message is the server's own sentence (its `error`,
 * marked `said`, for the page to show as it is), or `fallback` when it gave none, and `extra` the refusal's whole body ({}
 * when it was no JSON), for what the server said beside it (`sign_in_again`, `still_approved`, `ended`).
 */
async function apiAnswered(res, fallback) {
    if (res.ok) return res.json();
    let body = null;
    try {
        body = await res.json();
    } catch (_) {
        body = null;
    }
    const failure = new Error((body && body.error) || fallback);
    failure.said = Boolean(body && body.error);
    failure.extra = body || {};
    throw failure;
}

/** '/api/x' under no library: what covers every library. Anything but an /api/ path is refused. */
function siteUrl(path) {
    const text = String(path);
    const route = text.startsWith('api/') ? '/' + text : text;
    if (!route.startsWith('/api/')) throw new Error(`${text} is not an /api/ path`);
    return route;
}

function siteFetch(path, options) {
    let url;
    try {
        url = siteUrl(path);
    } catch (err) {
        return Promise.reject(err);
    }
    return sendTracked(url, options);
}

/** The routes of another library than the page's (the admin's Libraries tab): '/api/x' as '/<library>/api/x'. */
function inLibrary(library) {
    const url = (path) => '/' + encodeURIComponent(library) + siteUrl(path);
    const send = (path, options) => {
        let to;
        try {
            to = url(path);
        } catch (err) {
            return Promise.reject(err);
        }
        return sendTracked(to, options).then(res => (announceRefused(res, to), res));
    };
    return Object.freeze({ url, fetch: send, json: (path, options) => send(path, options).then(res => res.json()) });
}

/** How often a page asks whether the server is back, after an /api/ image failed. */
const IMAGE_PROBE_MS = 2000;

/**
 * Images that failed while the server moved onto a new version, asked for again once it
 * answers. `watch(document)` listens for an /api/ image's error (once per document; the
 * module does it for the page's own); `every` is how often it asks, a test's shorter.
 */
export const imagesAfterAnUpdate = (() => {
    // Each image that failed, with the address it failed on: one given another address since (the phone's one picture,
    // swiped on to a missing file or a clip) is not asked again, nor given back the address it let go (#3155).
    const failed = new Map();
    const watched = new WeakSet();
    let probing = false;
    let every = IMAGE_PROBE_MS;

    function again(img, failedOn) {
        if (!img.isConnected || !failedOn || img.getAttribute('src') !== failedOn) return;
        const src = failedOn.replace(/[?&]_again=\d+$/, '');
        img.setAttribute('src', src + (src.includes('?') ? '&' : '?') + '_again=' + Date.now());
    }

    function probe() {
        if (probing) return;
        probing = true;
        const started = Date.now();
        let away = false;
        const step = () => fetch(apiUrl('/api/server')).then(
            res => {
                if (refusedForAnUpdate(res)) away = true;
                return !refusedForAnUpdate(res);
            },
            () => { away = true; return false; },
        ).then(back => {
            if (back || Date.now() - started > UPDATE_WAIT_MS) {
                probing = false;
                const images = [...failed];
                failed.clear();
                // Only after the server was away: an image that fails with the server
                // there is broken for its own reasons, and asking again changes nothing.
                if (back && away) images.forEach(([img, failedOn]) => again(img, failedOn));
                return;
            }
            setTimeout(step, every);
        });
        step();
    }

    function onError(event) {
        const target = event.target;
        if (!target || target.tagName !== 'IMG') return;
        if (!(target.getAttribute('src') || '').includes('/api/')) return;
        failed.set(target, target.getAttribute('src'));
        probe();
    }

    return Object.freeze({
        watch(doc, options = {}) {
            if (options.every) every = options.every;
            if (!doc || watched.has(doc)) return;
            watched.add(doc);
            doc.addEventListener('error', onError, true);   // an image's error does not bubble
        },
    });
})();

if (typeof document !== 'undefined') imagesAfterAnUpdate.watch(document);

/** What a failed request says: the server's own sentence (a rejection `answered` made from its `error`), else `fallback`. */
export const failureSaid = (err, fallback) => (err && err.said ? err.message : fallback);

export const api = Object.freeze({
    url: apiUrl,
    image: apiUrl,
    fetch: apiFetch,
    json: apiJson,
    answered: apiAnswered,
    report: apiReport,
    inLibrary,
    site: Object.freeze({
        url: siteUrl,
        fetch: siteFetch,
        json: (path, options) => siteFetch(path, options).then(res => res.json()),
    }),
});
