// The Status page (at /activity/): start-up and wiring. Each section is a module beside this one (the folded ones fold.js's), its
// state in state.js; every request goes through api.js, in its form for what covers every
// library (api.site: web/common/api.js). Now is asked every few seconds while the page is
// in view, the jobs and the rest every half minute, and nothing while the page is hidden; a section
// a module has just changed is asked at once (askAgain, common/poll.js).
import { state } from './state.js';
import { wireChrome } from './common/chrome.js';
import { wireRootsBanner } from './common/roots-banner.js';
import { wireFolds } from './fold.js';
import { poller } from './common/poll.js';
import { loadNow } from './now.js';
import { loadJobs } from './jobs.js';
import { loadSync } from './sync.js';
import { loadSnapshots } from './snapshots.js';
import { loadServer } from './server.js';
import { loadResources, wireResources } from './resources.js';
import { loadTimeline, wireTimeline } from './timeline.js';
import { pollSaid } from './view.js';
import { followLog, loadLogFiles, readLog, wireLogs } from './logs.js';

document.addEventListener('DOMContentLoaded', () => {
    // `?every=<ms>`: how often Now is asked, for a test or a measurement; the rest follow it.
    const every = Number(new URLSearchParams(window.location.search).get('every'));
    if (every > 0) {
        state.every = every;
        state.slowEvery = every * 10;
    }

    // The header every desktop page wears, without a library pill: this page is every library's.
    wireChrome({ page: 'status' });
    // Each section's listeners, and the banner the other pages have (an update while the page is open).
    wireRootsBanner();
    wireFolds();
    wireTimeline();
    wireLogs();
    wireResources();

    // A poll a section, named for it, where it says it could not refresh it (pollSaid): Now, while the page is in view;
    // the logs followed, when asked; Resources while it is open; the rest now and then. None asks while the page is
    // hidden (common/poll.js).
    for (const [section, load, ms] of [['now', loadNow, state.every], ['logs', followLog, state.every],
        ['jobs', loadJobs, state.slowEvery], ['sync', loadSync, state.slowEvery], ['server', loadServer, state.slowEvery],
        ['resources', loadResources, state.slowEvery],
        ['timeline', loadTimeline, state.slowEvery], ['snapshots', loadSnapshots, state.slowEvery * 4]]) {
        poller(section, load, ms, pollSaid(section)).start();
    }
    loadLogFiles().then(() => readLog());
});
