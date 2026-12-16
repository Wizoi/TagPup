/**
 * A photo's own small menu (owner, 2026-12-16: "get to the original photo from a collection"): a button holding the icon
 * `more` that opens a short list under it. Shared by the collections' photo tiles (web/tagpup/collections-page.js) and
 * the slideshow (web/common/slideshow.js), on both pages. What it offers, for a library card (`{id, name, path, mtime,
 * media}`, GET /api/library/cards):
 *
 *   * Download original: the file as stored (GET /api/photo-file with no size, which sends the file itself), saved
 *     under its own name. A clip has none: /api/video-file answers a range at a time, never the whole file.
 *   * Copy link to the image: the same address, whole, for a site that takes a link (it opens for whoever is signed in).
 *   * Copy file path and Show in File Explorer: at this PC's own door only (me.js `this-pc`; the route is this PC's,
 *     tagpup.web.security THIS_PC_ONLY): another browser has no use for this PC's path.
 *   * `more`: what the opener adds ({words, glyph: () => its icon, act(card)}; the desktop's "Show in its folder").
 *
 * One menu is open at a time; Escape, a click anywhere else, or an item's work closes it. A copy says so in the item
 * itself for a moment; a browser that will not let the page copy is shown the text to select instead.
 */
import { api } from './api.js';
import { buildElement } from './dom.js';
import { icon } from './icons.js';
import { photoFileUrl } from './file-addresses.js';
import { can } from './me.js';

/** How long a copied item says so before the menu closes. */
export const COPIED_MS = 1200;

/** The menu open now: { wrap, close }, or null. */
let open = null;

/** Close the menu that is open, if any. */
export function closePhotoMenu() {
    if (open) open.close();
}

/** The whole address of `card`'s file as stored: what Download saves and Copy link copies. */
export function originalUrl(card) {
    return new URL(photoFileUrl(card), window.location.href).href;
}

/** Put `text` on the clipboard: true when it went. The older way first where the page is not a secure one. */
function copied(text) {
    const old = () => {
        const box = buildElement('textarea', { attrs: { readonly: true, 'aria-hidden': 'true' }, style: 'position:fixed;top:-1000px;opacity:0' });
        box.value = text;
        document.body.append(box);
        box.select();
        let went = false;
        try { went = document.execCommand('copy'); } catch (e) { went = false; }
        box.remove();
        return went;
    };
    const clipboard = window.navigator.clipboard;
    if (!clipboard || !window.isSecureContext) return Promise.resolve(old());
    return clipboard.writeText(text).then(() => true, () => old());
}

/** An item of the list: a button, or with `href` a link (Download). */
function item({ words, glyph, act, href, download }) {
    const made = buildElement(href ? 'a' : 'button', { className: 'photo-menu-item', attrs: {
        role: 'menuitem', type: href ? null : 'button', href, download } }, [glyph, buildElement('span', { text: words })]);
    made.addEventListener('click', (event) => {
        event.stopPropagation();
        if (act) return act(made, event);
        // A link (Download) taken out of the page while its click is dispatched is not followed: closed just after.
        const was = open;
        return setTimeout(() => { if (was && open === was) was.close(); }, 0);
    });
    return made;
}

/** Say `text` in place of the item's words, then close; `shown` (a path the browser would not copy) stays to select. */
function said(made, text, shown = '') {
    made.querySelector('span').textContent = text;
    if (shown) {
        const box = buildElement('input', { className: 'photo-menu-shown', attrs: { readonly: true, 'aria-label': 'Select and copy' } });
        box.value = shown;
        made.after(box);
        box.select();
        return;
    }
    const was = open;
    setTimeout(() => { if (was && open === was) was.close(); }, COPIED_MS);
}

const copyItem = (words, glyph, text, done) => item({ words, glyph, act: (made) => copied(text)
    .then(went => (went ? said(made, done) : said(made, 'Select it and copy:', text))) });

/** The items for `card`, with the opener's `more` after them. */
function itemsFor(card, more) {
    const isClip = card.media === 'video';
    const atThisPc = can('this-pc');
    return [
        isClip ? null : item({ words: 'Download original', glyph: icon('download'), href: photoFileUrl(card), download: card.name || true }),
        isClip ? null : copyItem('Copy link to the image', icon('link'), originalUrl(card), 'Link copied'),
        atThisPc && card.path ? copyItem('Copy file path', icon('copy'), card.path, 'Path copied') : null,
        atThisPc && card.path ? item({ words: 'Show in File Explorer', glyph: icon('folder'), act: () => {
            closePhotoMenu();
            api.fetch('/api/photo/open-explorer', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path: card.path }) }).catch(err => console.error('Show in File Explorer failed', err));
        } }) : null,
        ...more.map(extra => item({ words: extra.words, glyph: extra.glyph(), act: () => { closePhotoMenu(); extra.act(card); } })),
    ].filter(Boolean);
}

/**
 * The menu button of `card`, in a wrapper the list opens in. `more` adds the opener's items; `opened()` is told when it
 * opens (the slideshow pauses, so the photo does not change under it).
 */
export function photoMenu(card, { more = [], opened = () => {} } = {}) {
    const button = buildElement('button', { className: 'photo-menu-button', title: 'Original, link and file path',
        attrs: { type: 'button', 'aria-haspopup': 'menu', 'aria-expanded': 'false', 'aria-label': 'Photo options' } }, [icon('more')]);
    const wrap = buildElement('span', { className: 'photo-menu' }, [button]);
    const onOutside = (event) => { if (!wrap.contains(event.target)) close(); };
    const onKey = (event) => {
        if (event.key !== 'Escape') return;
        event.preventDefault();
        event.stopPropagation();
        close();
        button.focus();
    };
    function close() {
        if (!open || open.wrap !== wrap) return;
        open = null;
        wrap.querySelector('.photo-menu-list')?.remove();
        button.setAttribute('aria-expanded', 'false');
        document.removeEventListener('mousedown', onOutside, true);
        wrap.removeEventListener('keydown', onKey);
    }
    button.addEventListener('click', (event) => {
        event.stopPropagation();
        if (open && open.wrap === wrap) return close();
        closePhotoMenu();
        const list = buildElement('div', { className: 'photo-menu-list', attrs: { role: 'menu' } }, itemsFor(card, more));
        wrap.append(list);
        open = { wrap, close };
        button.setAttribute('aria-expanded', 'true');
        document.addEventListener('mousedown', onOutside, true);
        wrap.addEventListener('keydown', onKey);
        opened();
        const first = list.querySelector('.photo-menu-item');
        if (first) first.focus();
    });
    return wrap;
}
