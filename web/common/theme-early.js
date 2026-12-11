/**
 * The theme this browser chose (docs/plans/workbench-first-slice.md), read before the first paint.
 *
 * A classic script, the first in each page's <head> (`<script src="common/theme-early.js"></script>`), so <html> wears
 * the light set (web/common/theme.css) before anything is drawn, with no flash of the dark one. It is the one place the
 * cookie's name is spelled: the Settings dialog's "This browser" row writes it through `window.tagpupTheme.choose`.
 *
 * A cookie, not localStorage: localStorage is per origin, and the pages on the local door (8090) and on the remote door (8091)
 * would each keep their own; a cookie is per host and ignores the port, so every page on this PC's `localhost`
 * shares one choice, and the phone, a host of its own through Tailscale Serve, keeps its own. No cookie, or any value
 * but "light", is dark: the default is the code path, and the system's preference is not followed (owner, 2026-12-06).
 * Never the library's: it is the screen's, not journaled, the same in every library. A page already open keeps its
 * look until it is loaded again (nothing listens); a page open across an install loaded this file then and keeps it.
 */
(function () {
    var COOKIE = 'tagpup-theme';
    var TEN_YEARS = 10 * 365 * 24 * 60 * 60;
    var READ = new RegExp('(?:^|;\\s*)' + COOKIE + '=([^;]*)');

    function chosen() {
        var match = document.cookie.match(READ);
        return match && match[1] === 'light' ? 'light' : 'dark';
    }

    function wear(name) {
        if (name === 'light') document.documentElement.setAttribute('data-theme', 'light');
        else document.documentElement.removeAttribute('data-theme');
    }

    wear(chosen());

    window.tagpupTheme = {
        /** "light" or "dark": what this page wears (another tab's later choice shows at this page's next load). */
        current: function () {
            return document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
        },
        /** Wear `name` now and keep it for every page of this host: one cookie write, nothing else. */
        choose: function (name) {
            var theme = name === 'light' ? 'light' : 'dark';
            document.cookie = COOKIE + '=' + theme + '; Path=/; Max-Age=' + TEN_YEARS + '; SameSite=Strict';
            wear(theme);
            return theme;
        },
    };
})();
