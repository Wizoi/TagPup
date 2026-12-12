// The Faces page: start-up and wiring. Each feature is a module beside this one,
// its state in state.js; every request goes through api.js, which puts the library
// in front of it (web/common/api.js).
import { wireBatchStrip } from './common/batch-strip.js';
import { wireRootsBanner } from './common/roots-banner.js';
import { wireMe } from './common/me.js';
import { wireChrome } from './common/chrome.js';
import { onJobsHeard } from './common/job-line.js';
import { wireDialogKeys } from './common/dialog.js';
import { loadRules } from './common/validate.js';
import { state } from './state.js';
import { showMatchedToggle } from './elements.js';
import { MODES, readTabCounts } from './tabs.js';
import { upper } from './hooks.js';
import { fetchKnownPeople } from './shared.js';
import { wireSelection } from './selection.js';
import { wireNewPerson } from './new-person.js';
import { wireAssign } from './assign.js';
import { wireGrid } from './grid.js';
import { fetchPeopleWithCounts, selectPerson, wirePeople } from './people.js';
import { selectPhoto, wireFacesStrip } from './faces-strip.js';
import {
    fetchPhotos, refreshSidebarQuietly, updateMatchedToggleVisibility, wireSidebar,
} from './sidebar.js';
import { indexesHeard } from './indexing.js';
import { wireReview } from './review.js';
import { reexamineFromAddress } from './reexamine.js';
import { followChangesElsewhere } from './follow.js';
import { wireZoom } from './zoom.js';

document.addEventListener('DOMContentLoaded', () => {
    // What may be set, as the server says (web/common/validate.js): once.
    loadRules();
    // What the features call above themselves (hooks.js).
    Object.assign(upper, { selectPhoto, fetchPeopleWithCounts, selectPerson, refreshSidebarQuietly });

    // The header and its library pill (web/common/chrome.js): another library is another page.
    wireChrome({ page: 'faces' });
    // An index, whoever started it, followed to each end from what the header's job line hears (indexing.js).
    onJobsHeard(indexesHeard);

    // Load initial data
    const urlParams = new URLSearchParams(window.location.search);
    const urlMode = urlParams.get('mode');
    if (MODES.includes(urlMode)) state.mode = urlMode;

    const urlPhoto = urlParams.get('photo');
    if (urlPhoto) {
        state.activePhotoPath = urlPhoto;
    }

    const urlPerson = urlParams.get('person');
    if (urlPerson) {
        state.activePersonName = urlPerson;
        // The person's id too, when the address has it: two people called alike are two addresses.
        const urlPersonId = urlParams.get('person_id');
        if (urlPersonId && /^[0-9]+$/.test(urlPersonId)) state.activePersonId = Number(urlPersonId);
    }

    const urlShowMatched = urlParams.get('show_matched');
    if (urlShowMatched === 'true' && showMatchedToggle) {
        showMatchedToggle.checked = true;
    }
    updateMatchedToggleVisibility();

    // Each feature's listeners, in the order the page first added them.
    wireSidebar();
    wireFacesStrip();
    // The shared dialogs' Escape, Tab and focus given back (web/common/dialog.js); the page's own keep theirs.
    wireDialogKeys();
    wireAssign();
    wireNewPerson();
    wireSelection();
    wireZoom();
    wireGrid();
    wirePeople();
    // A tag edited on the Tags page, an undo made on the History page: read again when the page is looked at (follow.js).
    followChangesElsewhere();
    // How many folders under the library's roots wait to be included or ignored.
    wireReview();
    // A library whose root this computer does not place says so, at the top of the page.
    wireRootsBanner();
    wireMe();   // what the person may do here: the rest is not shown

    // The strip of the batches of photo files (a rename of a person or a tag rewrites photos); it asks once, so a reload shows one going.
    wireBatchStrip();

    // ---- Start ------------------------------------------------------------
    // Last, deliberately: these read the library and pick up an index already running, which calls into
    // most of the page, through the listeners wired above and the calls up the page (hooks.js).
    // tests/frontend/faces-starts-last.test.mjs keeps it so.
    fetchPhotos();
    // The other tabs' counts: the people lists the open view does not read itself (tabs.js).
    readTabCounts();
    fetchKnownPeople();
    // Opened onto Re-examine of a folder (TagPup's link in an index's closing sentence): it asks, as the button does.
    reexamineFromAddress();
});
