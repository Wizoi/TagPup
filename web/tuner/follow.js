// TagTuner's page: what it reads again when it is looked at after a change made on another page of this browser
// (web/common/changed-elsewhere.js). A tag edited on the Tags page: its people (sidebar.js followTagEdits). An undo made
// on the History page may have put back names and tags: when the page is looked at again after one (Back, its tab, its
// window given the focus), its people and the list beside the photo are read again.
import { followChangedElsewhere } from './common/changed-elsewhere.js';
import { fetchKnownPeople } from './shared.js';
import { followTagEdits, refreshSidebarQuietly } from './sidebar.js';

export function followChangesElsewhere() {
    followTagEdits();
    followChangedElsewhere('undone', () => {
        fetchKnownPeople();
        refreshSidebarQuietly();
    });
}
