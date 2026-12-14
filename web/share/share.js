/**
 * A public link's page (/s/<token>; tagpup/web/share_routes.py, docs/plans/public-share-links.md, "The viewer"), laid
 * out as good public albums are (Google Photos, iCloud, Immich): a slim strip with the TagPup mark, the link's title
 * large, one line of how many photos and who shared them, Slideshow beside it, then a justified grid filling the width,
 * each photo at its own shape (`justify`); a link of one to three photos shows them large and centred (`few`). A tap
 * opens a viewer on black: the photo fitted, "3 / 24", arrows and keys, a swipe on a phone, its neighbours fetched
 * ahead, and Slideshow fading from one to the next every SLIDE_MS. A passcode link first asks its passcode, an ended
 * link says so: either is one card on the page and nothing else.
 *
 * An album's link (docs/plans/albums.md, cut 4; its /data's `album`): its header photo above the title, cropped at the
 * album's height in its style, its description under it, Slideshow and Download (one ZIP of its pictures) when the album
 * offers them, and no "Shared by": an album's link names nobody. A passcode album's card shows its cover behind the
 * pup, a few pixels the server made (/door), stretched: nothing in it is recognisable before the passcode.
 *
 * A photo's shape is its grid picture's, learnt as the picture arrives (the library's stored size is the file's pixels
 * before its Orientation turns them, wrong for a photo taken on its side). Rows are laid from the top only as far as
 * every shape in them is known, so a picture arriving never moves a row above it; the rest wait at the rows' height.
 *
 * It asks nothing outside its link's own path (`addressesOf`) and loads nothing outside /s/ and the door's /common/
 * theme, never api.js: there is no library here and nobody signed in. Every picture goes through one queue
 * (`pictureQueue`), at most AT_ONCE out and PER_SECOND begun in any second, under the server's 30 a second for one
 * address (share_links.PICTURE_RATE); one refused for that (429) or while its share sleeps (503) is asked again after
 * AGAIN_MS. Any answer can end the page: 410 (revoked or expired while it is open) shows the ended card, 401 (its
 * passcode's day is over) the passcode card, and a 404 drops that photo from the grid and the viewer. Text it is given
 * goes in as text (textContent), never as markup.
 */
import { buildElement, replaceContent } from '../common/dom.js';
import { enableSwipeNavigation } from '../common/swipe.js';

export const AT_ONCE = 4;
export const PER_SECOND = 20;
export const AGAIN_MS = 1000;
export const SLIDE_MS = 4000;
/** How long a slide fades out before the next fades in (share.css's transition). */
export const FADE_MS = 400;
/** A link of FEW photos or fewer shows them large, no taller than FEW_HEIGHT of the window. */
export const FEW = 3;
export const FEW_HEIGHT = 0.7;
/** The shape a photo of a few is laid out at before its picture arrives. */
export const GUESS = 1.5;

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
        download: `${base}/download`,
        door: `${base}/door`,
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

/**
 * The rows of a justified grid `width` wide: `ratios` each photo's width over its height, null for one not yet known.
 * {rows: [{from, to, height}], rest}: each row (photos from..to-1) fills the width exactly, `gap` between, no taller
 * than `height`; the photos from `rest` on -- the last row, short, and every one from the first not known -- are not
 * laid yet, and the page shows them at `height` as they come.
 */
export function justify(ratios, width, height, gap) {
    const rows = [];
    let from = 0;
    let sum = 0;
    for (let i = 0; i < ratios.length && ratios[i] != null; i++) {
        sum += ratios[i];
        const gaps = gap * (i - from);
        if (sum * height + gaps >= width) {
            rows.push({ from, to: i + 1, height: (width - gaps) / sum });
            from = i + 1;
            sum = 0;
        }
    }
    return { rows, rest: from };
}

/**
 * A few photos, large: the rows of `justify` at `most` tall, the last no taller than `most`, than the rows above it, or
 * than fits the width; the page centres each row. A shape not yet known is GUESS.
 */
export function few(ratios, width, most, gap) {
    const known = ratios.map(r => r ?? GUESS);
    const { rows, rest } = justify(known, width, most, gap);
    if (rest < known.length) {
        const sum = known.slice(rest).reduce((a, b) => a + b, 0);
        const fits = (width - gap * (known.length - rest - 1)) / sum;
        rows.push({ from: rest, to: known.length, height: Math.min(most, fits, ...rows.map(row => row.height)) });
    }
    return rows;
}

const ask = url => fetch(url, { credentials: 'same-origin', cache: 'default' });
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

/** The page, once it is in a document. */
function start() {
    const $ = id => document.getElementById(id);
    let addresses = addressesOf(location.pathname);
    const queue = pictureQueue(ask);
    let items = [];             // the photos still shown, in order: {n, ratio, cell}
    let large = false;          // a link of a few: its grid shows the viewer's pictures
    let open = 0;               // the photo the viewer shows, or 0
    const larges = new Map();   // n -> the viewer's picture of it (a promise of an object URL), near the open one
    let playing = null;         // the slideshow's timer
    let drawing = 0;            // the frame the grid is laid out in next
    let returnTo = null;        // what had the focus before the viewer opened

    const show = (which) => {
        for (const id of ['share-album', 'share-passcode', 'share-ended']) $(id).hidden = id !== which;
        document.body.dataset.state = which === 'share-album' ? 'album' : 'card';
    };

    function ended(title, said) {
        queue.stop();
        closeViewer();
        $('share-ended-title').textContent = title;
        $('share-ended-said').textContent = said;
        show('share-ended');
    }

    /** The passcode card; `hasDoor` (an album's 401 says so: X-Share-Door), its cover's few pixels behind it. */
    function askPasscode(hasDoor) {
        closeViewer();
        const door = $('share-door');
        if (hasDoor && !door.getAttribute('src')) {
            door.addEventListener('load', () => { door.hidden = false; }, { once: true });
            door.src = addresses.door;
        }
        show('share-passcode');
        $('share-passcode-input').focus();
    }

    /** What every answer may say of the whole link; true when the page went on to say it. */
    function settled(reply) {
        if (reply.status === 410) ended('This link has ended', 'Ask the person who shared it for a new link.');
        else if (reply.status === 401) askPasscode(reply.headers?.get('X-Share-Door') === '1');
        else return false;
        return true;
    }

    /** Photo `n`'s picture as an object URL (`big`: the viewer's, else the grid's), or null: a 404 drops the photo, a
     *  409 (an album's photos changed since its /data: item `n` may be another photo now) reads the album again. */
    async function picture(n, big, first = false) {
        const reply = await queue.ask(big ? addresses.large(n) : addresses.grid(n), first);
        if (settled(reply)) return null;
        if (reply.status === 404) drop(n);
        if (reply.status === 409) readAgain();
        if (!reply.ok) return null;
        return URL.createObjectURL(await reply.blob());
    }

    function drop(n) {
        const at = items.findIndex(item => item.n === n);
        if (at < 0) return;
        seen.unobserve(items[at].cell);
        items.splice(at, 1);
        relayout();
        if (open !== n) return;
        if (items.length) showLarge(items[Math.min(at, items.length - 1)].n);
        else closeViewer();
    }

    function sized(element, width, height) {
        element.style.width = `${width.toFixed(2)}px`;
        element.style.height = `${height.toFixed(2)}px`;
        return element;
    }

    /** The grid as `items` and the window's width have it now; its row height and gap are share.css's (--row, --gap). */
    function layout() {
        drawing = 0;
        const grid = $('share-grid');
        grid.classList.toggle('share-few', large);
        const width = grid.clientWidth;
        const style = getComputedStyle(grid);
        const height = parseFloat(style.getPropertyValue('--row'));
        const gap = parseFloat(style.getPropertyValue('--gap'));
        const ratios = items.map(item => item.ratio);
        let rows;
        let rest = items.length;
        if (large) rows = few(ratios, width, window.innerHeight * FEW_HEIGHT, gap);
        else ({ rows, rest } = justify(ratios, width, height, gap));
        const lines = rows.map(row => buildElement('div', { className: 'share-row' }, items.slice(row.from, row.to)
            .map(item => sized(item.cell, (item.ratio ?? GUESS) * row.height, row.height))));
        if (rest < items.length) {
            lines.push(buildElement('div', { className: 'share-row share-rest' }, items.slice(rest)
                .map(item => sized(item.cell, (item.ratio ?? 1) * height, height))));
        }
        replaceContent(grid, ...lines);
    }

    const relayout = () => {
        if (!drawing) drawing = requestAnimationFrame(layout);
    };

    function cell(item) {
        const img = buildElement('img', { attrs: { alt: '' } });
        const button = buildElement('button', { className: 'share-cell', attrs: { type: 'button', 'aria-label': `Photo ${item.n}` }, data: { n: item.n } }, [img]);
        button.addEventListener('click', () => openViewer(item.n));
        img.addEventListener('load', () => {
            const ratio = img.naturalWidth / img.naturalHeight;
            if (ratio > 0 && ratio !== item.ratio) {
                item.ratio = ratio;
                relayout();
            }
        });
        return button;
    }

    const seen = new IntersectionObserver((entries) => {
        for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            seen.unobserve(entry.target);
            const n = Number(entry.target.dataset.n);
            picture(n, large).then((url) => {
                if (url) entry.target.querySelector('img').src = url;
            });
        }
    }, { rootMargin: '600px 0px' });

    let reading = null;   // the album read again after a 409, once however many pictures said so

    function readAgain() {
        if (reading) return;
        closeViewer();
        reading = album().finally(() => { reading = null; });
    }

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
        if (told.title) {
            $('share-title').textContent = told.title;
            document.title = told.title;
        }
        $('share-by').textContent = told.shared_by ? `Shared by ${told.shared_by}` : 'Shared from TagPup';
        $('share-count').textContent = counted(told.count);
        drawAlbum(told.album);
        seen.disconnect();
        large = told.count <= FEW;
        items = Array.from({ length: told.count }, (_, i) => ({ n: i + 1, ratio: null }));
        for (const item of items) item.cell = cell(item);
        show('share-album');
        layout();
        for (const item of items) seen.observe(item.cell);
    }

    /** An album link's header, description, Slideshow and Download (`album`, its /data's), or none of them. */
    function drawAlbum(album) {
        const header = $('share-header');
        header.hidden = !album?.header;
        $('share-description').hidden = !album?.description;
        $('share-description').textContent = album?.description || '';
        $('share-play').hidden = Boolean(album) && !album.slideshow;
        $('share-download').hidden = !album?.download;
        if (album?.download) $('share-download').href = addresses.download;
        if (!album?.header) return;
        header.className = `share-header share-${album.header_style}`;
        const img = $('share-header-img');
        img.style.objectPosition = `50% ${album.header_y}%`;
        picture(album.header, true, true).then((url) => { if (url) img.src = url; });
    }

    /** The viewer's picture of photo `n`, asked once while it is near the open one. */
    function largeOf(n, first) {
        if (!larges.has(n)) larges.set(n, picture(n, true, first));
        return larges.get(n);
    }

    function forget(n) {
        larges.get(n)?.then(url => url && URL.revokeObjectURL(url));
        larges.delete(n);
    }

    /** The photo `by` from `n` among those shown, around the ends when `wrap`; 0 for none. */
    function beside(n, by, wrap) {
        const at = items.findIndex(item => item.n === n);
        let to = at + by;
        if (to < 0 || to >= items.length) {
            if (!wrap || items.length < 2) return 0;
            to = (to + items.length) % items.length;
        }
        return items[to].n;
    }

    async function showLarge(n) {
        open = n;
        const at = items.findIndex(item => item.n === n);
        $('share-where').textContent = `${at + 1} / ${items.length}`;
        $('share-before').hidden = playing === null && at === 0;
        $('share-next').hidden = playing === null && at === items.length - 1;
        const near = new Set([n, beside(n, 1, true), beside(n, -1, true)]);
        for (const kept of [...larges.keys()]) if (!near.has(kept)) forget(kept);
        const url = await largeOf(n, true);
        if (open !== n || url === null) return;
        const img = $('share-large');
        if (img.getAttribute('src') !== url) {
            img.classList.add('share-dim');
            if (playing !== null && img.getAttribute('src')) await pause(FADE_MS);
            if (open !== n) return;
            img.src = url;
            await img.decode?.().catch(() => {});
            if (open !== n) return;
            img.classList.remove('share-dim');
        }
        for (const other of near) if (other) largeOf(other, false);
        if (playing !== null) {
            clearTimeout(playing);
            playing = setTimeout(() => step(1, true), SLIDE_MS);
        }
    }

    function step(by, wrap = false) {
        const to = beside(open, by, wrap);
        if (to) showLarge(to);
    }

    function openViewer(n, play = false) {
        returnTo = document.activeElement;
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
        for (const n of [...larges.keys()]) forget(n);
        if (returnTo?.isConnected) returnTo.focus();
        returnTo = null;
    }

    function setPlaying(on) {
        if (playing !== null) clearTimeout(playing);
        playing = on ? setTimeout(() => step(1, true), SLIDE_MS) : null;
        $('share-show').setAttribute('aria-pressed', String(on));
        $('share-show').textContent = on ? 'Pause' : 'Play';
        $('share-viewer').classList.toggle('share-playing', on);
        if (open) {
            const at = items.findIndex(item => item.n === open);
            $('share-before').hidden = !on && at === 0;
            $('share-next').hidden = !on && at === items.length - 1;
        }
    }

    $('share-play').addEventListener('click', () => {
        if (items.length) openViewer(items[0].n, true);
    });
    $('share-close').addEventListener('click', closeViewer);
    $('share-before').addEventListener('click', () => step(-1, playing !== null));
    $('share-next').addEventListener('click', () => step(1, playing !== null));
    $('share-show').addEventListener('click', () => setPlaying(playing === null));
    enableSwipeNavigation($('share-stage'), by => step(by, playing !== null));
    document.addEventListener('keydown', (event) => {
        if ($('share-viewer').hidden) return;
        if (event.key === 'Escape') closeViewer();
        else if (event.key === 'ArrowRight') step(1, playing !== null);
        else if (event.key === 'ArrowLeft') step(-1, playing !== null);
        else return;
        event.preventDefault();
    });
    window.addEventListener('resize', relayout);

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
