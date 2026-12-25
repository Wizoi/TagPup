/**
 * A phone opens the phone's page (web/tagpup/mobile.html), read before the first paint (owner, 2026-12-11: "the full view
 * should just not be shown to mobile").
 *
 * A classic script, in the head of TagPup's desktop page (`<script src="common/phone-early.js"></script>`, after the
 * theme's): a link to that page -- the bare address, a library's, a view's, On This Day's -- opened on a phone or a
 * tablet goes to the phone's page of the same library, at the same view where the address names one (?view=, the
 * VIEW_PARAMS of web/common/library.js; a disk folder's ?path= and a hash open the phone's Today). Both doors alike:
 * nothing here asks the server.
 *
 * A phone is a device whose main pointer is a finger and cannot hover; a laptop with a touch screen has a mouse and is
 * not one. The phone's page has a "Desktop view" link at the foot of its Library screen: it opens this page with
 * `?desktop=1`, which this script keeps as the browser's choice and takes off the address; the desktop page on a phone
 * then shows a small "Mobile view" link, which forgets it and opens the phone's page again. One cookie of this host,
 * as the theme's (web/common/theme-early.js): this PC's `localhost` and the phone's door each keep their own. This is
 * the one place its name is spelled: Admin's Settings (web/workbench/settings-here.js) shows and changes the choice
 * through `window.tagpupPhone`. The workbench loads it for that alone (`<html data-no-phone-page>`): it has no page of
 * the phone's, so a phone stays on it.
 */
(function () {
    var COOKIE = 'tagpup-view';
    var TEN_YEARS = 10 * 365 * 24 * 60 * 60;
    var READ = new RegExp('(?:^|;\\s*)' + COOKIE + '=([^;]*)');
    var CHOSEN = 'desktop';
    var PHONE = '(hover: none) and (pointer: coarse)';
    // web/common/library.js VIEW_PARAMS, which a module cannot hand a classic script
    // (tests/frontend/scenario-opening-the-phone-page.test.mjs holds the two alike).
    var VIEW_PARAMS = ['view', 'value', 'recursive', 'order', 'media', 'show', 'aside', 'folder'];

    function aPhone() {
        return typeof window.matchMedia === 'function' && window.matchMedia(PHONE).matches;
    }

    function desktopChosen() {
        var match = document.cookie.match(READ);
        return Boolean(match) && match[1] === CHOSEN;
    }

    function keep(chosen) {
        document.cookie = COOKIE + '=' + (chosen ? CHOSEN : '') + '; Path=/; Max-Age=' + (chosen ? TEN_YEARS : 0)
            + '; SameSite=Strict';
    }

    /** The phone's page of this page's library, at the view the address names. */
    function address() {
        var here = new URL(window.location.href);
        var there = new URL(here.pathname.replace(/[^/]*$/, 'mobile.html'), here);
        VIEW_PARAMS.forEach(function (name) {
            if (here.searchParams.has(name)) there.searchParams.set(name, here.searchParams.get(name));
        });
        return there.pathname + there.search;
    }

    /** The small "Mobile view" link of a phone that chose this page. */
    function offerThePhonesPage() {
        var link = document.createElement('a');
        link.id = 'phone-view-link';
        link.className = 'phone-view-link';
        link.href = address();
        link.textContent = 'Mobile view';
        link.addEventListener('click', function () { keep(false); });
        document.body.appendChild(link);
    }

    window.tagpupPhone = { address: address, VIEW_PARAMS: VIEW_PARAMS, aPhone: aPhone, desktopChosen: desktopChosen, keep: keep };
    if (document.documentElement.hasAttribute('data-no-phone-page')) return;

    var url = new URL(window.location.href);
    if (url.searchParams.has(CHOSEN)) {
        keep(true);
        url.searchParams.delete(CHOSEN);
        window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash);
    }
    if (!aPhone()) return;
    // A service's sign-in sends the browser back to the workbench (?page=workbench&connected=..., web/common/library.js):
    // it is opened as asked, with the callback's words.
    if (url.searchParams.get('page') === 'workbench') return;
    if (!desktopChosen()) {
        // Nothing of this page is shown while the phone's loads.
        document.documentElement.style.visibility = 'hidden';
        window.location.replace(address());
        return;
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', offerThePhonesPage);
    else offerThePhonesPage();
})();
