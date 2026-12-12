/**
 * A public link's page (/s/<token>; tagpup/web/share_routes.py, docs/plans/public-share-links.md, "The viewer"): the
 * band with the pup, the link's title, who shared it when the link says so, how many photos, and a grid of them; a tap
 * opens one full screen, which swipes, and Slideshow plays them in turn. A passcode link first asks its passcode; an
 * ended link says so. Phone first: three a row, the viewer edge to edge.
 *
 * It asks nothing outside its link's own path (`addressesOf`) and loads nothing outside /s/ and the door's /common/
 * theme, never api.js: there is no library here and nobody signed in. Every picture goes through one queue
 * (`pictureQueue`), at most AT_ONCE out and PER_SECOND begun in any second, under the server's 30 a second for one
 * address (share_links.PICTURE_RATE); one refused for that (429) or while its share sleeps (503) is asked again after
 * AGAIN_MS. Any answer can end the page: 410 (revoked or expired while it is open) shows the ended card, 401 (its
 * passcode's day is over) the passcode card, and a 404 drops that photo from the grid and the viewer.
 */
import { buildElement, replaceContent } from '../common/dom.js';
import { enableSwipeNavigation } from '../common/swipe.js';

export const AT_ONCE = 4;
export const PER_SECOND = 20;
export const AGAIN_MS = 1000;
export const SLIDE_MS = 4000;

/**
 * Every address the page asks, each under the link's own path; a picture's carries the link's `version` (its /data's,
 * set by Update link), so one a browser kept from before an Update is not shown for an item renumbered.
 */
export function addressesOf(pathname, version = '') {
    const base = pathname.replace(/\/+$/, '');
    const kept = version ? `?v=${encodeURIComponent(version)}` : '';
    return {
        data: `${base}/data`,
        passcode: `${base}/passcode`,
        grid: n => `${base}/t/${n}${kept}`,
        large: n => `${base}/i/${n}${kept}`,
    };
}

/**
 * The one way a picture is asked: `ask(url, first)` resolves to the answer that was not a "try again" (429, 503, no
 * connection), `first` putting it ahead of the grid's (the photo open in the viewer). `stop()` drops what waits.
 */
export function pictureQueue(fetcher, { now = () => Date.now(), later = setTimeout } = {}) {
    const waiting = [];
    const begun = [];
    let out = 0;
    let stopped = false;
    let timer = null;

    const again = (job) => later(() => {
        if (stopped) return;
        waiting.unshift(job);
        pump();
    }, AGAIN_MS);

    function pump() {
        while (!stopped && waiting.length && out < AT_ONCE) {
            const t = now();
            while (begun.length && begun[0] <= t - 1000) begun.shift();
            if (begun.length >= PER_SECOND) {
                if (timer === null) timer = later(() => { timer = null; pump(); }, begun[0] + 1000 - t);
                return;
            }
            const job = waiting.shift();
            begun.push(t);
            out += 1;
            fetcher(job.url).then((reply) => {
                out -= 1;
                if (reply.status === 429 || reply.status === 503) again(job);
                else job.resolve(reply);
                pump();
            }, () => {
                out -= 1;
                again(job);
            });
        }
    }

    return {
        ask(url, first = false) {
            return new Promise((resolve) => {
                if (first) waiting.unshift({ url, resolve });
                else waiting.push({ url, resolve });
                pump();
            });
        },
        stop() {
            stopped = true;
            waiting.length = 0;
        },
    };
}

/** "1 photo", "24 photos". */
export const counted = count => `${count.toLocaleString('en')} ${count === 1 ? 'photo' : 'photos'}`;

const ask = url => fetch(url, { credentials: 'same-origin', cache: 'default' });

/** The page, once it is in a document. */
function start() {
    const $ = id => document.getElementById(id);
    let addresses = addressesOf(location.pathname);
    const queue = pictureQueue(ask);
    const gone = new Set();
    let count = 0;
    let open = 0;          // the item the viewer shows, or 0
    let large = null;      // its object URL
    let playing = null;    // the slideshow's timer

    const show = (which) => {
        for (const id of ['share-album', 'share-passcode', 'share-ended']) $(id).hidden = id !== which;
    };

    function ended(title, said) {
        queue.stop();
        closeViewer();
        $('share-ended-title').textContent = title;
        $('share-ended-said').textContent = said;
        show('share-ended');
    }

    function askPasscode() {
        closeViewer();
        show('share-passcode');
        $('share-passcode-input').focus();
    }

    /** What every answer may say of the whole link; true when the page went on to say it. */
    function settled(reply) {
        if (reply.status === 410) ended('This link has ended', 'Ask the person who shared it for a new link.');
        else if (reply.status === 401) askPasscode();
        else return false;
        return true;
    }

    /** Item `n`'s picture as an object URL (`first`: the viewer's, else the grid's), or null: a 404 drops the item. */
    async function picture(n, first) {
        const reply = await queue.ask(first ? addresses.large(n) : addresses.grid(n), first);
        if (settled(reply)) return null;
        if (reply.status === 404) drop(n);
        if (!reply.ok) return null;
        return URL.createObjectURL(await reply.blob());
    }

    function drop(n) {
        gone.add(n);
        document.querySelector(`.share-cell[data-n="${n}"]`)?.remove();
        if (open === n) step(1);
    }

    function cell(n) {
        const img = buildElement('img', { attrs: { alt: '' } });
        const button = buildElement('button', { className: 'share-cell', attrs: { type: 'button', 'aria-label': `Photo ${n}` }, data: { n } }, [img]);
        button.addEventListener('click', () => openViewer(n));
        img.addEventListener('load', () => button.style.setProperty('--ratio', String(img.naturalWidth / img.naturalHeight)));
        return button;
    }

    const seen = new IntersectionObserver((entries) => {
        for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            seen.unobserve(entry.target);
            const n = Number(entry.target.dataset.n);
            picture(n, false).then((url) => {
                if (url) entry.target.querySelector('img').src = url;
            });
        }
    }, { rootMargin: '600px 0px' });

    async function album() {
        let reply;
        try {
            reply = await ask(addresses.data);
        } catch (err) {
            ended('This link cannot be reached', 'Check the connection, then open the link again.');
            return;
        }
        if (settled(reply)) return;
        if (!reply.ok) {
            ended('This link cannot be opened just now', 'Try again in a moment.');
            return;
        }
        const told = await reply.json();
        addresses = addressesOf(location.pathname, told.version);
        count = told.count;
        if (told.title) {
            $('share-title').textContent = told.title;
            document.title = told.title;
        }
        $('share-by').textContent = told.shared_by ? `Shared by ${told.shared_by}` : 'Shared from TagPup';
        $('share-count').textContent = counted(count);
        const cells = Array.from({ length: count }, (_, i) => cell(i + 1));
        replaceContent($('share-grid'), ...cells);
        for (const each of cells) seen.observe(each);
        show('share-album');
    }

    async function showLarge(n) {
        open = n;
        $('share-where').textContent = `${n} of ${count}`;
        const url = await picture(n, true);
        if (open !== n || url === null) {
            if (url) URL.revokeObjectURL(url);
            return;
        }
        if (large) URL.revokeObjectURL(large);
        large = url;
        $('share-large').src = url;
        if (playing !== null) {
            clearTimeout(playing);
            playing = setTimeout(() => step(1, true), SLIDE_MS);
        }
    }

    function step(by, wrap = false) {
        let n = open;
        for (let tries = 0; tries < count; tries++) {
            n += by;
            if (n < 1 || n > count) {
                if (!wrap) return;
                n = n < 1 ? count : 1;
            }
            if (!gone.has(n)) {
                showLarge(n);
                return;
            }
        }
        closeViewer();
    }

    function openViewer(n, play = false) {
        $('share-viewer').hidden = false;
        document.body.classList.add('share-viewing');
        setPlaying(play);
        showLarge(n);
        $('share-close').focus();
    }

    function closeViewer() {
        setPlaying(false);
        open = 0;
        $('share-viewer').hidden = true;
        document.body.classList.remove('share-viewing');
        $('share-large').removeAttribute('src');
        if (large) URL.revokeObjectURL(large);
        large = null;
    }

    function setPlaying(on) {
        if (playing !== null) clearTimeout(playing);
        playing = on ? setTimeout(() => step(1, true), SLIDE_MS) : null;
        $('share-show').setAttribute('aria-pressed', String(on));
        $('share-show').textContent = on ? 'Pause' : 'Play';
    }

    $('share-play').addEventListener('click', () => {
        const first = Array.from({ length: count }, (_, i) => i + 1).find(n => !gone.has(n));
        if (first) openViewer(first, true);
    });
    $('share-close').addEventListener('click', closeViewer);
    $('share-before').addEventListener('click', () => step(-1));
    $('share-next').addEventListener('click', () => step(1));
    $('share-show').addEventListener('click', () => setPlaying(playing === null));
    enableSwipeNavigation($('share-large'), by => step(by));
    document.addEventListener('keydown', (event) => {
        if ($('share-viewer').hidden) return;
        if (event.key === 'Escape') closeViewer();
        else if (event.key === 'ArrowRight') step(1);
        else if (event.key === 'ArrowLeft') step(-1);
    });

    $('share-passcode-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        const said = $('share-passcode-said');
        const button = event.target.querySelector('button');
        button.disabled = true;
        said.textContent = '';
        try {
            const reply = await fetch(addresses.passcode, {
                method: 'POST', credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json', 'X-TagPup': '1' },
                body: JSON.stringify({ passcode: $('share-passcode-input').value }),
            });
            if (reply.status === 410) {
                settled(reply);
            } else if (reply.ok) {
                $('share-passcode-input').value = '';
                await album();
            } else {
                said.textContent = (await reply.text()) || 'That did not work. Try again in a moment.';
            }
        } catch (err) {
            said.textContent = 'This link cannot be reached. Check the connection and try again.';
        } finally {
            button.disabled = false;
        }
    });

    album();
}

if (typeof document !== 'undefined' && document.body?.classList.contains('share')) start();
