// Status's trail and its five tabs, each kept in the hash (web/common/page-tabs.js), and what each asks: a section's
// poll runs only while its tab is shown, a tab come back to asks at once, and what runs now is asked on every tab, for
// the header's line of jobs and the log shown (its run's state) read it. A bookmark of a section the page had before
// it had tabs opens the tab that holds it now.
import { hashTabs, pageTrail } from './common/page-tabs.js';
import { pollers } from './common/poll.js';
import { adminAddress, pageAddress } from './common/rail.js';
import { state } from './state.js';

/** The tabs, and the polls (main.js, by name) each asks beside `now`. */
const TABS = [
    { id: 'now', text: 'Now', asks: ['jobs', 'server', 'home'] },   // the jobs' answer says what finished last
    { id: 'jobs', text: 'Jobs', asks: ['jobs', 'runs'] },
    { id: 'libraries', text: 'Libraries', asks: ['libraries', 'sync', 'snapshots', 'jobs'] },   // Sync now, what needs you
    { id: 'resources', text: 'Resources', asks: ['resources', 'server'] },
    { id: 'logs', text: 'Logs', asks: ['logs'] },
];

/** The hashes of the page's sections before its tabs. */
const MOVED = { needs: 'now', server: 'now', sync: 'libraries', snapshots: 'libraries', timeline: 'jobs' };

let row = null;

/** Ask what tab `id` shows, at once, and nothing of the others'. */
function askFor(id) {
    if (id === 'logs') state.logs.listed = false;   // the list is read once a visit: it may have grown since the last
    const { asks } = TABS.find(tab => tab.id === id);
    for (const name of new Set(TABS.flatMap(tab => tab.asks))) {
        const poll = pollers.find(each => each.name === name);
        if (!asks.includes(name)) {
            poll.stop();
            continue;
        }
        // Shared with the tab left, or its answer from before still on its way: asked once more after it.
        const under = !poll.stopped || poll.busy();
        if (poll.stopped) poll.start();
        if (under) poll.soon();
    }
}

/** Draw the trail and the tabs, and show the one the address names; the sections' polls are made before (main.js). */
export function wireTabs() {
    document.getElementById('trail').replaceWith(pageTrail([{ text: 'Admin', href: pageAddress('workbench', adminAddress()) }, { text: 'Status' }]));
    const tabs = TABS.map(({ id, text }) => ({ id, text, panel: document.getElementById(`pane-${id}`) }));
    row = hashTabs({ label: 'Status', tabs, moved: MOVED, onShow: askFor });
    document.getElementById('tabs').replaceWith(row.element);
}

/** Show the tab `id`, the keyboard's focus on it: what asked for it (Logs for this run) is on a tab now hidden. */
export function showTab(id) {
    row.show(id, { focus: true });
}
