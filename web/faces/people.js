// Review People: the people list, and choosing a person.
import { api } from './common/api.js';
import { compareTagNames, personLabelOf, personTitleOf } from './common/vocabulary.js';
import { state } from './state.js';
import {
    btnRenamePerson, emptyState, faceMatchingContent, inputReassignName, listStats,
    matchingFacesGrid, matchingPersonCount, panelContent, photoList,
    photoSearch, tabLowConf, tabMatches, tabOutliers,
} from './elements.js';
import { BUCKET, isBucket } from './rules.js';
import { personKeyOf, updateURLParams } from './shared.js';
import { clearFaceDetails, updateMatchingSelectionUI } from './selection.js';
import { clearGridPlaceholders, showGridPlaceholders, tabNames, updateTabLabels } from './grid-parts.js';
import { renderPersonFaces, stopDrawingGrid } from './grid.js';
import { mostWaitingFirst, PEOPLE_LISTS, peopleIn, readPeopleList, readTabCounts } from './tabs.js';
import { decisionsLoaded, finishedOn, waitForDecisions } from './decide.js';

const matchingPersonName = document.getElementById('matching-person-name');
const peopleView = document.getElementById('people-view');
const peopleViewName = document.getElementById('people-view-name');
const peopleViewFace = document.getElementById('people-view-face');

/** The key of the person chosen now. */
function activeKey() {
    return state.activePersonName === null ? null : personKeyOf(state.activePersonName, state.activePersonId);
}

/** Is this row of the list the person chosen? By id when the choice has one, else by name. */
function isActivePerson(person) {
    if (state.activePersonName === null) return false;
    if (state.activePersonId !== null) return person.person_id === state.activePersonId;
    return person.name === state.activePersonName;
}

/** The id a name stands for when it is one row's alone, else null: a choice made by name (an address) finds its person. */
function onlyIdOf(name) {
    const rows = (state.allPeopleWithCounts || []).filter(each => each.name === name);
    return rows.length === 1 && rows[0].person_id !== undefined ? rows[0].person_id : null;
}

// Fetch people with face counts from backend
export function fetchPeopleWithCounts(isSilent = false, keepTab = false) {
    if (!isSilent) {
        listStats.textContent = 'Loading people...';
        photoList.innerHTML = '';
    }
    
    const mode = state.mode;

    showPeopleSort();
    const signal = state.sidebarAbortController.signal;
    // The faces are asked for only when the list is drawn by them, and a failed ask draws
    // placeholders: the names and counts are what the list is for.
    const faces = showingFaces()
        ? api.fetch('/api/people-faces', { signal })
            .then(res => (res.ok ? res.json() : {}))
            // An abort takes the people request with it (one signal), which is handled there.
            .catch(() => ({}))
        : Promise.resolve(null);

    // The list read by tabs.js, which counts its tab from it: one already on its way for the counts is taken, unless this
    // is a read after a write (silent). A list asked for since -- another mode, the list again -- is the one drawn.
    readPeopleList(mode, { fresh: isSilent })
        .then(data => faces.then(personFaces => {
            if (signal.aborted) return;
            state.allPeopleWithCounts = data;
            if (personFaces) state.personFaces = personFaces;
            renderPeopleList(keepTab);
            // The other tabs' counts, once the list asked for first has answered.
            readTabCounts();
        }))
        .catch(err => {
            if (signal.aborted || err.name === 'AbortError') return;
            console.error('Error fetching people with counts:', err);
            listStats.textContent = 'Error loading people';
        });
}

//: Remembered for each list, because it is a standing preference about how you read it
//: rather than a per-visit decision.
//: {mode: 'count' | 'name'}, as JSON: one key, so storage keys stay constants (a-written-photos-copies-have-one-writer).
const PEOPLE_SORTS_KEY = 'tagtuner.peopleSorts';
const peopleSort = document.getElementById('people-sort');
const PEOPLE_SORTS = ['count', 'name'];
const PEOPLE_VIEW_KEY = 'tagtuner.peopleView';

// By face is Review People's: Identify Faces' names are candidates, and its buckets have no face.
function showingFaces() {
    return state.peopleView === 'face' && state.mode === 'face-matching';
}

// The By name / By face choice is offered in Review People alone.
export function showPeopleViewChoice() {
    if (!peopleView) return;
    peopleView.classList.toggle('hidden', state.mode !== 'face-matching');
    const byFace = state.peopleView === 'face';
    peopleViewName.classList.toggle('active', !byFace);
    peopleViewFace.classList.toggle('active', byFace);
    peopleViewName.setAttribute('aria-pressed', String(!byFace));
    peopleViewFace.setAttribute('aria-pressed', String(byFace));
}

function choosePeopleView(view) {
    if (state.peopleView === view) return;
    state.peopleView = view;
    try {
        localStorage.setItem(PEOPLE_VIEW_KEY, view);
    } catch (e) { /* the preference just will not stick */ }
    showPeopleViewChoice();
    // The faces come with the list; keep the tab, as re-ordering does.
    fetchPeopleWithCounts(true, true);
}

// One person's row: a name and its count on one line, or a face with the name under it.
function personFaceCard(person, li) {
    const crop = document.createElement('div');
    crop.className = 'person-face-crop';
    // A person is asked for by the id of their node (two people called alike are two); a row with none is nobody's face.
    const faceId = person.person_id != null && state.personFaces[`id:${person.person_id}`];
    if (faceId) {
        const img = document.createElement('img');
        img.alt = '';
        // The list can hold hundreds of people: the browser fetches a crop as it scrolls near.
        img.setAttribute('loading', 'lazy');
        img.setAttribute('decoding', 'async');
        img.src = api.image(`/api/face-crop?id=${faceId}`);
        crop.appendChild(img);
    } else {
        const blank = document.createElement('span');
        blank.className = 'person-face-blank';
        blank.textContent = (person.name || '?').trim().charAt(0).toUpperCase();
        crop.appendChild(blank);
    }
    li.appendChild(crop);
    return crop;
}

/** The order of the mode's list: the one last chosen for it, else the list's first (tabs.js PEOPLE_LISTS). */
function currentPeopleSort(mode = state.mode) {
    try {
        const saved = (JSON.parse(localStorage.getItem(PEOPLE_SORTS_KEY)) || {})[mode];
        if (PEOPLE_SORTS.includes(saved)) return saved;
    } catch (e) { /* not remembered, then */ }
    return PEOPLE_LISTS[mode].firstOrder;
}

/** The order select set for the mode's list -- its order, and its count order's words -- and hidden where photos are listed. */
export function showPeopleSort() {
    if (!peopleSort) return;
    const list = PEOPLE_LISTS[state.mode];
    peopleSort.classList.toggle('hidden', !list);
    if (!list) return;
    const byCount = peopleSort.querySelector('option[value="count"]');
    [byCount.textContent, byCount.title] = list.countOrder;
    peopleSort.value = currentPeopleSort();
}

/**
 * The people list in the chosen order.
 *
 * The buckets stay pinned to the top whichever order is chosen: Unknown Faces,
 * Ungrouped and Excluded are not people, and sorting them into the alphabet
 * would bury them somewhere between two names.
 */
const PINNED_BUCKETS = [BUCKET.UNKNOWN, BUCKET.UNGROUPED, BUCKET.EXCLUDED];
function sortedPeople() {
    const people = (state.allPeopleWithCounts || []).slice();
    const rank = (p) => {
        const at = PINNED_BUCKETS.indexOf(p.name);
        return at === -1 ? PINNED_BUCKETS.length : at;
    };
    const byName = currentPeopleSort() === 'name';
    people.sort((a, b) => {
        const pinned = rank(a) - rank(b);
        if (pinned !== 0) return pinned;
        return byName ? compareTagNames(a.name, b.name) : mostWaitingFirst(a, b);
    });
    return people;
}

// Render unique people with counts in the sidebar
function renderPeopleList(keepTab = false) {
    const savedScrollTop = photoList.scrollTop;
    photoList.innerHTML = '';
    const byFace = showingFaces();
    photoList.classList.toggle('by-face', byFace);
    
    if (state.allPeopleWithCounts.length === 0) {
        state.shownPeople = [];
        listStats.textContent = 'No people found';
        return;
    }

    // The people, less the buckets: the number the list's tab says (tabs.js peopleIn).
    listStats.textContent = `Found ${peopleIn(state.allPeopleWithCounts)} person(s)`;

    // Apply filter directly in case search has value
    const query = photoSearch.value.toLowerCase();

    // What the list shows, in the order it shows it: the person to move to when one is emptied is the
    // one beside them here.
    state.shownPeople = sortedPeople();
    state.shownPeople.forEach(person => {
        const li = document.createElement('li');
        li.className = byFace ? 'photo-item person-card' : 'photo-item person-row';
        li.personName = person.name;
        li.personId = person.person_id !== undefined ? person.person_id : null;
        const label = personLabelOf(person);
        li.personText = label;
        li.title = personTitleOf(person);
        
        if (isActivePerson(person)) {
            li.classList.add('active');
        }

        const match = label.toLowerCase().includes(query) || person.name.toLowerCase().includes(query);
        li.style.display = match ? '' : 'none';

        const crop = byFace ? personFaceCard(person, li) : null;

        const title = document.createElement('div');
        title.className = 'photo-title';
        title.textContent = label;

        const badge = document.createElement('span');
        badge.className = 'photo-badge';
        badge.style.color = 'var(--text-secondary)';
        badge.style.backgroundColor = 'var(--bg-tertiary)';
        badge.style.border = '1px solid var(--border-color)';
        if (state.mode === 'unmatched-faces') {
            // The catch-all buckets count faces, because a face is the unit of
            // work in them -- one photo of a start line holds thirty. Saying
            // "photos" there put a number in the sidebar that read as a
            // contradiction of the one in the panel beside it.
            const unit = person.unit === 'face' ? 'face' : 'photo';
            const n = person.count.toLocaleString();
            badge.textContent = `${n} ${unit}${person.count !== 1 ? 's' : ''}`;
            if (person.unit === 'face' && person.photos) {
                badge.title = `${n} faces across ${person.photos.toLocaleString()} photos`;
            }
        } else {
            badge.textContent = `${person.count} face${person.count !== 1 ? 's' : ''}`;
        }

        if (byFace) {
            // The count on the crop's corner, the name under it; "n faces" is too long for it.
            badge.textContent = person.count.toLocaleString();
            badge.title = `${person.count.toLocaleString()} face${person.count !== 1 ? 's' : ''}`;
            crop.appendChild(badge);
            li.appendChild(title);
        } else {
            li.appendChild(title);
            li.appendChild(badge);
        }

        li.addEventListener('click', () => selectPerson(person.name, li, false, false, li.personId));
        photoList.appendChild(li);
    });

    // Restore scroll position
    photoList.scrollTop = savedScrollTop;

    if (state.activePersonName) {
        // A choice made by name alone (an address) finds its row's id when the name is one person's.
        if (state.activePersonId === null) state.activePersonId = onlyIdOf(state.activePersonName);
        const exists = state.allPeopleWithCounts.some(p => isActivePerson(p));
        if (exists) {
            if (activeKey() === state.lastLoadedPersonName || activeKey() === state.loadingPersonName) {
                selectPerson(state.activePersonName, null, true, false, state.activePersonId);
            } else {
                selectPerson(state.activePersonName, null, false, keepTab, state.activePersonId);
            }
        } else {
            // A person finished one decision at a time leaves the list: the card offering the next stays (decide.js).
            const finished = finishedOn(activeKey());
            state.activePersonName = null;
            state.activePersonId = null;
            updateURLParams();
            // Nobody this list holds is chosen: no grid of theirs stays on screen, nor one on its way to it.
            if (state.detailsAbortController) state.detailsAbortController.abort();
            state.loadingPersonName = null;
            if (!finished) showNoPerson();
        }
    } else if (state.mode === 'unmatched-faces' && !state.firstPersonOffered) {
        // Suggestions opened with nobody chosen starts on the person at the top of its list, who needs attention most (once
        // a page: someone who leaves a person chose nobody). It opened on "No Person Selected".
        state.firstPersonOffered = true;
        const first = state.shownPeople.find(person => !isBucket(person.name));
        if (first) selectPerson(first.name, null, false, keepTab, first.person_id !== undefined ? first.person_id : null);
    }
}

/** The panel with nobody chosen: no grid, and the sentence saying to choose someone. */
export function showNoPerson() {
    faceMatchingContent.classList.add('hidden');
    panelContent.classList.add('hidden');
    emptyState.classList.remove('hidden');
}

// Select a person to display their face matches. `personId` is the id of their node when the list gave one; without it a name
// that is one row's alone finds it, and a name two people have is asked for by name (the union, a read).
export function selectPerson(name, element, skipFetch = false, keepTab = false, personId = undefined) {
    const items = photoList.getElementsByClassName('photo-item');
    Array.from(items).forEach(item => item.classList.remove('active'));

    const id = personId !== undefined ? personId : (element && element.personId !== undefined ? element.personId : onlyIdOf(name));
    let activeEl = element;
    if (!activeEl) {
        activeEl = Array.from(items).find(item => item.personName === name && (id === null || item.personId === id));
    }
    if (activeEl) {
        activeEl.classList.add('active');
        activeEl.scrollIntoView({ block: 'nearest' });
    }

    state.activePersonName = name;
    state.activePersonId = id === undefined ? null : id;
    updateURLParams();
    const key = personKeyOf(name, state.activePersonId);

    if (skipFetch) return;

    state.selectedFaceIds = [];
    state.activePersonFaces = [];
    
    const mode = state.mode;
    const tabMatches = document.getElementById('tab-matches');
    const tabOutliers = document.getElementById('tab-outliers');
    const tabLowConf = document.getElementById('tab-low-conf');
    const matchingTabs = document.getElementById('matching-tabs');
    const matchingStaticTitle = document.getElementById('matching-static-title');

    // Until the grid says whether it is ranked: a bucket has nobody to rank against, a person most often has.
    const names = tabNames(mode, !isBucket(name));
    if (!keepTab) {
        if (mode === 'unmatched-faces') {
            state.activeTab = 'high';
            if (tabMatches && tabOutliers && tabLowConf) {
                tabMatches.classList.add('active');
                tabMatches.textContent = names.matches;
                tabOutliers.classList.remove('active');
                tabOutliers.textContent = names.outliers;
                tabLowConf.classList.remove('active');
                tabLowConf.classList.add('hidden');
            }
            if (inputReassignName) {
                if (!isBucket(name)) {
                    inputReassignName.value = name;
                } else {
                    inputReassignName.value = '';
                }
            }
        } else {
            state.activeTab = 'matches';
            if (tabMatches && tabOutliers) {
                tabMatches.classList.add('active');
                tabMatches.textContent = names.matches;
                tabOutliers.classList.remove('active');
                tabOutliers.textContent = names.outliers;
            }
            if (tabLowConf) {
                tabLowConf.classList.add('hidden');
            }
            if (inputReassignName) {
                inputReassignName.value = '';
            }
        }
    } else {
        // Even if keeping the tab, make sure tab text/visibility is correct for the mode
        if (mode === 'unmatched-faces') {
            if (tabMatches && tabOutliers && tabLowConf) {
                tabMatches.textContent = names.matches;
                tabOutliers.textContent = names.outliers;
                tabLowConf.classList.add('hidden');
            }
        } else {
            if (tabMatches && tabOutliers) {
                tabMatches.textContent = names.matches;
                tabOutliers.textContent = names.outliers;
            }
            if (tabLowConf) {
                tabLowConf.classList.add('hidden');
            }
        }
    }
    
    if (isBucket(name)) {
        if (matchingTabs) matchingTabs.classList.remove('hidden');
        if (matchingStaticTitle) matchingStaticTitle.classList.add('hidden');
        if (btnRenamePerson) btnRenamePerson.classList.add('hidden');
    } else {
        if (matchingTabs) matchingTabs.classList.remove('hidden');
        if (matchingStaticTitle) matchingStaticTitle.classList.add('hidden');
        if (btnRenamePerson) btnRenamePerson.classList.remove('hidden');
    }

    // The selection bar is every view's, Unknown Faces included: the Unclustered section has no Assign Cluster, and
    // cannot have one, because its faces have nothing in common. It shows once a face is selected (selection.js).
    updateMatchingSelectionUI();
    clearFaceDetails();


    // Switch views
    emptyState.classList.add('hidden');
    panelContent.classList.add('hidden');
    faceMatchingContent.classList.remove('hidden');

    const row = (state.allPeopleWithCounts || []).find(each => isActivePerson(each));
    const label = row ? personLabelOf(row) : name;
    matchingPersonName.textContent = label;
    matchingPersonName.title = row ? personTitleOf(row) : name;
    // Suggestions' decisions wait for this grid (decide.js), shown in its place.
    waitForDecisions(key, name, state.activePersonId, label);
    matchingPersonCount.textContent = 'Loading faces...';
    
    // Cancel any pending face-crop image requests in the grid
    const activeImgs = matchingFacesGrid.querySelectorAll('img');
    activeImgs.forEach(img => {
        img.src = '';
    });
    // Placeholder cards where the grid is coming: a blank panel for the seconds a grid takes read as broken.
    stopDrawingGrid();
    showGridPlaceholders();
    state.renderedFaceOrder = [];
    // Suggestions belong to the grid they were drawn with. Kept across grids, a
    // badge no longer on any card still filled the name box and split assigns.
    state.suggestionByFaceId = new Map();
    state.renderedFacesById = new Map();
    state.removedFromGrid = new Map();
    state.nameFilledForFaceIds = null;

    // Abort any ongoing details fetches
    if (state.detailsAbortController) {
        state.detailsAbortController.abort();
        // A grid load cancelled here is no longer on its way, so the sidebar
        // must be free to ask for it again.
        state.loadingPersonName = null;
    }
    state.detailsAbortController = new AbortController();

    // The Excluded bucket is not a person and has its own listing.
    // The person is asked for by the id of their node when the list had one: two people called alike are two grids.
    const who = state.activePersonId !== null
        ? `person_id=${encodeURIComponent(state.activePersonId)}` : `name=${encodeURIComponent(name)}`;
    const apiPath = (name === BUCKET.EXCLUDED)
        ? '/api/faces/excluded'
        : (mode === 'unmatched-faces')
            ? `/api/unmatched-faces/person-matches?${who}`
            : `/api/person-faces?${who}&limit=-1`;

    // Only the Identify Faces grid does work worth reporting on.
    if (mode === 'unmatched-faces' && name !== BUCKET.EXCLUDED) {
        startGridBuildProgress(who);
    }

    state.loadingPersonName = key;
    // This load's own controller: another person chosen since replaced it, and their grid is not this one's to draw over.
    const load = state.detailsAbortController;
    const overtaken = () => load.signal.aborted || state.detailsAbortController !== load;
    api.fetch(apiPath, { signal: load.signal })
        .then(res => {
            if (!res.ok) throw new Error('Failed to load faces');
            return res.json();
        })
        .then(data => {
            if (overtaken()) {
                if (state.detailsAbortController === load) clearGridPlaceholders();
                return;
            }
            stopGridBuildProgress();
            if (state.loadingPersonName === key) state.loadingPersonName = null;
            state.activePersonFaces = data.faces;
            state.lastLoadedPersonName = key;
            // A capped list presented as a total makes the remainder look lost.
            state.activeFacesTotal = (data.unclustered_total !== undefined
                    && data.unclustered_total > (data.unclustered_shown || 0))
                ? data.unclustered_total
                : null;
            
            // Update tab counts
            updateTabLabels();
            
            renderPersonFaces(state.activePersonFaces);
            decisionsLoaded(key);
        })
        .catch(err => {
            // The progress of the load still current: a load replaced by the next one's leaves that one's poll running.
            if (state.detailsAbortController === load) stopGridBuildProgress();
            // Only if it is still this load: an aborted one was replaced by the next.
            if (state.loadingPersonName === key && err.name !== 'AbortError') state.loadingPersonName = null;
            // Given up with nothing in its place (the list read again), or failed: no placeholders left standing. A load
            // replaced by the next person's leaves theirs.
            if (state.detailsAbortController === load) clearGridPlaceholders();
            if (err.name === 'AbortError') return;
            if (state.detailsAbortController === load) decisionsLoaded(key, true);
            console.error('Error loading person faces:', err);
            matchingPersonCount.textContent = 'Error loading faces';
        });
}

// Render face match items in grid
const gridBuildProgress = document.getElementById('grid-build-progress');
const gridBuildBar = document.getElementById('grid-build-bar');
const gridBuildText = document.getElementById('grid-build-text');

/**
 * Show how far along the server is with a grid we are waiting for.
 *
 * The response is one request that takes most of a minute on a large library, so
 * there is nothing to stream and nothing to page. The request doing the work
 * publishes its progress instead, and this polls for it on the side while the fetch
 * is still in flight -- the server is threaded, and the status route touches no
 * database, so asking costs nothing.
 *
 * A cached grid comes back at once and never reports progress, which is why the bar
 * only appears after a moment rather than flashing on every person you click.
 */
function startGridBuildProgress(who) {
    stopGridBuildProgress();
    if (!gridBuildProgress) return;

    let shown = false;
    const poll = () => {
        api.fetch(`/api/unmatched-faces/build-status?${who}`)
            .then(res => (res.ok ? res.json() : null))
            .then(status => {
                if (!status || !status.active || state.gridBuildTimer === null) return;
                if (!shown) {
                    shown = true;
                    gridBuildProgress.classList.remove('hidden');
                    matchingPersonCount.textContent = 'Building this grid...';
                }
                gridBuildBar.style.width = `${status.percent || 0}%`;
                // The step and the time so far, from when the build began: one the server started before the click
                // (tagpup.jobs.identify.BuildAhead) says how long it has run, not how long this page has waited.
                gridBuildText.textContent = `${status.message || 'Working'} — step ${status.step} of ${status.steps}, `
                    + `${timeSoFar(status.seconds)} so far — ${status.percent || 0}%`;
            })
            .catch(() => {});
    };

    // Not immediately: a cached grid answers before the first poll would, and a bar
    // that appears and vanishes reads as a glitch.
    state.gridBuildTimer = window.setInterval(poll, 700);
}

/** Seconds said as a person reads them: "40 s", "2 min 05 s". */
export function timeSoFar(seconds) {
    const whole = Math.max(0, Math.floor(seconds || 0));
    if (whole < 60) return `${whole} s`;
    return `${Math.floor(whole / 60)} min ${String(whole % 60).padStart(2, '0')} s`;
}

function stopGridBuildProgress() {
    if (state.gridBuildTimer !== null) {
        window.clearInterval(state.gridBuildTimer);
        state.gridBuildTimer = null;
    }
    if (gridBuildProgress) gridBuildProgress.classList.add('hidden');
    if (gridBuildBar) gridBuildBar.style.width = '0%';
}

// Its listeners, which main.js adds once the page has loaded.
export function wirePeople() {
    if (peopleView) {
        try {
            if (localStorage.getItem(PEOPLE_VIEW_KEY) === 'face') state.peopleView = 'face';
        } catch (e) { /* by name, then */ }
        peopleViewName.addEventListener('click', () => choosePeopleView('name'));
        peopleViewFace.addEventListener('click', () => choosePeopleView('face'));
        showPeopleViewChoice();
    }
    if (peopleSort) {
        showPeopleSort();
        peopleSort.addEventListener('change', () => {
            try {
                const sorts = JSON.parse(localStorage.getItem(PEOPLE_SORTS_KEY)) || {};
                localStorage.setItem(PEOPLE_SORTS_KEY, JSON.stringify({ ...sorts, [state.mode]: peopleSort.value }));
            } catch (e) { /* the preference just will not stick */ }
            // Keep the tab, so re-ordering the list does not throw away the view.
            renderPeopleList(true);
        });
    }
}
