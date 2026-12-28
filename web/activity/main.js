// The Status page (at /activity/): start-up and wiring. Its five tabs are tabs.js's; each section is a module beside this
// one, its state in state.js; every request goes through api.js, in its form for what covers every library (api.site:
// web/common/api.js). A section is asked while its tab is shown and the page is looked at: what runs now and the log
// followed every few seconds, the home and the libraries' rows once a showing, the rest every half minute; a section a module has just changed is asked at once
// (askAgain, common/poll.js).
import { state } from './state.js';
import { wireChrome } from './common/chrome.js';
import { wireRootsBanner } from './common/roots-banner.js';
import { wireMe } from './common/me.js';
import { poller, SHOWN } from './common/poll.js';
import { loadNow, wireWaiting } from './now.js';
import { loadJobs } from './jobs.js';
import { loadHome } from './home.js';
import { loadUpdates } from './updates.js';
import { loadLibraries, loadSnapshots, loadSync } from './libraries.js';
import { loadServer } from './server.js';
import { loadResources, wireResources } from './resources.js';
import { loadRuns, wireRuns } from './runs.js';
import { heeding, pollSaid } from './view.js';
import { loadLogs, wireLogs } from './logs.js';
import { showTab, wireTabs } from './tabs.js';

document.addEventListener('DOMContentLoaded', () => {
    // `?every=<ms>`: how often Now is asked, for a test or a measurement; the rest follow it.
    const query = new URLSearchParams(window.location.search);
    const every = Number(query.get('every'));
    if (every > 0) {
        state.every = every;
        state.slowEvery = every * 10;
    }
    state.reviewAsked = query.get('review');   // libraries.js opens that library's row at its folders to review

    // The header every desktop page wears, without a library pill: this page is every library's.
    wireChrome({ page: 'status' });
    // Each section's listeners, and the banner the other pages have (an update while the page is open).
    wireWaiting();   // before who is signed in is asked, whose answer has the rail count what waits
    wireMe();
    wireRootsBanner();
    wireRuns();
    wireLogs();
    wireResources();
    document.getElementById('all-jobs').addEventListener('click', () => showTab('jobs'));

    // A poll a section, named for it, saying in its own head that it could not be read (pollSaid). What runs now is asked
    // from the start and on every tab; the rest by the tab shown (wireTabs).
    for (const [section, load, ms] of [['now', loadNow, state.every], ['logs', loadLogs, state.every],
        ['jobs', loadJobs, state.slowEvery], ['runs', loadRuns, state.slowEvery], ['sync', loadSync, state.slowEvery],
        ['server', loadServer, state.slowEvery], ['resources', loadResources, state.slowEvery],
        ['updates', loadUpdates, state.slowEvery],
        ['snapshots', loadSnapshots, state.slowEvery * 4], ['home', loadHome, SHOWN], ['libraries', loadLibraries, SHOWN]]) {
        const poll = poller(section, heeding(section, load), ms, pollSaid(section, ms));
        if (section === 'now') poll.start();
    }
    wireTabs();
});
