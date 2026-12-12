// The mode, the sidebar's lists and the photo list (Folder Matches).
import { icon, withIcon } from './common/icons.js';
import { api } from './common/api.js';
import { dialogOpen } from './common/dialog.js';
import { followChangedElsewhere } from './common/changed-elsewhere.js';
import { baseName, samePath } from './common/paths.js';
import { state } from './state.js';
import {
    emptyState, faceMatchingContent, listStats, panelContent, photoList,
    photoSearch, showMatchedToggle,
} from './elements.js';
import { BUCKET, UNKNOWN_YEAR } from './rules.js';
import { fetchKnownPeople, paintFolderCount, paintPhotoCount, showGroup, updateURLParams } from './shared.js';
import {
    fetchPeopleWithCounts, selectPerson, showNoPerson, showPeopleSort, showPeopleViewChoice,
} from './people.js';
import { countPhotos, tabOf, wireTabs } from './tabs.js';
import { selectPhoto } from './faces-strip.js';
import { REEXAMINE_TITLE, reexamineFolder } from './reexamine.js';

const btnRefreshList = document.getElementById('btn-refresh-list');
const sidebar = document.querySelector('.sidebar');
const sidebarResizer = document.getElementById('sidebar-resizer');
const showMatchedContainer = document.getElementById('show-matched-container');

/**
 * A year's or a folder's header: a button holding its chevron and title (`parts`), so Tab
 * reaches it and Enter or Space opens it; the header's own click opens it too, from its
 * padding. Re-examine is a sibling of the button, never inside it.
 */
function groupHeader(className, parts) {
    const header = document.createElement('div');
    header.className = className;
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'tree-toggle';
    parts.forEach(part => toggle.appendChild(part));
    header.appendChild(toggle);
    return header;
}

export function updateMatchedToggleVisibility() {
    const mode = state.mode;
    if (mode === 'folder-match') {
        if (showMatchedContainer) showMatchedContainer.classList.remove('hidden');
    } else {
        if (showMatchedContainer) showMatchedContainer.classList.add('hidden');
    }
}

// Fetch photos list from API
/**
 * Bring the sidebar's counts up to date without touching the panel.
 *
 * fetchPhotos also aborts the panel's request, which is right when the user picks
 * something new and wrong after an exclude, a restore or a finished index: those
 * came back while a grid was loading, cancelled it, and left the panel on
 * "Loading faces..." for good. In the face modes only the counts need refreshing.
 */
/**
 * The tags are edited on the Tags page (web/workbench/tags.js), another page: this one learns of an edit when it is
 * looked at again after one (web/common/changed-elsewhere.js) -- a tab switched back to, a window uncovered or given
 * the focus -- reading again what
 * an edit of the tags changes: the people a typed name is, and in a mode listing people the list of them, quietly.
 * Never the photos listed, the open photo or its faces: a name half typed into a face card stays as typed. Shown with
 * no edit made meanwhile, it reads nothing.
 */
export function followTagEdits() {
    followChangedElsewhere('tags', () => {
        fetchKnownPeople();
        if (listsPeople()) fetchPeopleWithCounts(true, true);
    });
}

/** Whether the mode's list is of people (Face Matching, Unmatched Faces), not of photos. */
function listsPeople() {
    const mode = state.mode;
    return mode === 'face-matching' || mode === 'unmatched-faces';
}

export function refreshSidebarQuietly() {
    if (listsPeople()) {
        fetchPeopleWithCounts(true, true);
        return;
    }
    fetchPhotos();
}

export function fetchPhotos() {
    const mode = state.mode;
    updateEmptyState();
    showPeopleViewChoice();
    showPeopleSort();

    // Abort any ongoing sidebar fetches
    if (state.sidebarAbortController) {
        state.sidebarAbortController.abort();
    }
    state.sidebarAbortController = new AbortController();

    // Abort any ongoing details fetches
    if (state.detailsAbortController) {
        state.detailsAbortController.abort();
        // A grid load cancelled here is no longer on its way, so the sidebar
        // must be free to ask for it again.
        state.loadingPersonName = null;
    }

    if (mode === 'face-matching' || mode === 'unmatched-faces') {
        fetchPeopleWithCounts();
        return;
    }

    // Hide face matching panel if returning to standard modes
    faceMatchingContent.classList.add('hidden');
    if (!state.activePhotoPath) {
        emptyState.classList.remove('hidden');
        panelContent.classList.add('hidden');
    } else {
        emptyState.classList.add('hidden');
        panelContent.classList.remove('hidden');
    }

    listStats.textContent = 'Loading photos...';
    photoList.innerHTML = '';
    
    const showMatched = showMatchedToggle && showMatchedToggle.checked;
    api.fetch(`/api/photos?mode=${mode}&show_matched=${showMatched}`, { signal: state.sidebarAbortController.signal })
        .then(res => {
            if (!res.ok) throw new Error('Network response was not ok');
            return res.json();
        })
        .then(data => {
            state.allPhotos = data;
            countPhotos(data);
            renderPhotoList();
        })
        .catch(err => {
            if (err.name === 'AbortError') return;
            console.error('Error fetching photos:', err);
            listStats.textContent = 'Error loading photos';
        });
}

// Render photo list in sidebar grouped by year and folder, sorted descending
function renderPhotoList() {
    photoList.innerHTML = '';
    
    if (state.allPhotos.length === 0) {
        listStats.textContent = 'No photos found';
        return;
    }

    listStats.textContent = `Found ${state.allPhotos.length} photo(s)`;

    // Group photos by year, then by folder path
    const yearGroups = {};
    state.allPhotos.forEach(photo => {
        const year = photo.year || UNKNOWN_YEAR;
        const folder = photo.folder || 'Root';
        
        if (!yearGroups[year]) {
            yearGroups[year] = {
                name: year,
                folders: {},
                maxMtime: 0
            };
        }
        if (!yearGroups[year].folders[folder]) {
            yearGroups[year].folders[folder] = {
                name: folder,
                photos: [],
                maxMtime: 0
            };
        }
        yearGroups[year].folders[folder].photos.push(photo);
        if (photo.mtime > yearGroups[year].folders[folder].maxMtime) {
            yearGroups[year].folders[folder].maxMtime = photo.mtime;
        }
        if (photo.mtime > yearGroups[year].maxMtime) {
            yearGroups[year].maxMtime = photo.mtime;
        }
    });

    // Sort years descending
    const sortedYears = Object.values(yearGroups).sort((a, b) => {
        if (a.name === UNKNOWN_YEAR) return 1;
        if (b.name === UNKNOWN_YEAR) return -1;
        return b.name - a.name;
    });

    sortedYears.forEach((yearGroup, yearIdx) => {
        // Create Year Container
        const yearLi = document.createElement('li');
        yearLi.className = 'year-group';
        
        // Year Header
        const yearChevron = document.createElement('span');
        yearChevron.className = 'chevron-icon';
        const yearTitle = document.createElement('span');
        yearTitle.className = 'year-title';
        withIcon(yearTitle, 'calendar', yearGroup.name);
        const yearHeader = groupHeader('year-header', [yearChevron, yearTitle]);
        yearLi.appendChild(yearHeader);

        // Year Content (Folders list); the first year opens of itself
        const yearContent = document.createElement('ul');
        yearContent.className = 'year-content';
        yearContent.style.listStyle = 'none';
        showGroup(yearHeader, yearContent, yearIdx === 0);

        // Toggle logic for Year
        yearHeader.addEventListener('click', () => {
            showGroup(yearHeader, yearContent, yearContent.style.display === 'none');
        });
        
        // Sort folders in this year descending
        const sortedFolders = Object.values(yearGroup.folders).sort((a, b) => b.maxMtime - a.maxMtime);
        
        sortedFolders.forEach((folderGroup, folderIdx) => {
            // Create Folder Container
            const folderLi = document.createElement('li');
            folderLi.className = 'folder-group';
            
            // Folder Header
            const folderChevron = document.createElement('span');
            folderChevron.className = 'chevron-icon';

            const folderIcon = document.createElement('span');
            folderIcon.className = 'folder-icon';
            folderIcon.append(icon('folder'));

            const folderTitle = document.createElement('span');
            folderTitle.className = 'folder-title';
            folderTitle.textContent = baseName(folderGroup.name) || folderGroup.name;
            folderTitle.title = folderGroup.name;

            const totalUnmatched = folderGroup.photos.reduce((sum, p) => sum + p.unmatched_count, 0);
            const folderCount = document.createElement('span');
            folderCount.className = 'folder-count';
            folderGroup.countEl = folderCount;
            paintFolderCount(folderGroup);
            const folderHeader = groupHeader('folder-header', [folderChevron, folderIcon, folderTitle, folderCount]);

            // Re-examine writes: it shows on the row's hover or focus (style.css), so the folder's name is not cut short.
            if (totalUnmatched > 0) {
                const btnFolderAutomatch = document.createElement('button');
                btnFolderAutomatch.className = 'btn-folder-automatch';
                withIcon(btnFolderAutomatch, 'suggest', 'Re-examine');
                btnFolderAutomatch.title = REEXAMINE_TITLE;
                btnFolderAutomatch.addEventListener('click', (e) => {
                    e.stopPropagation();
                    reexamineFolder(folderGroup, btnFolderAutomatch);
                });
                folderHeader.appendChild(btnFolderAutomatch);
                folderGroup.btnEl = btnFolderAutomatch;
            }
            
            folderLi.appendChild(folderHeader);
            
            // Folder Content (Photos list), closed until opened
            const folderContent = document.createElement('ul');
            folderContent.className = 'folder-content';
            folderContent.style.listStyle = 'none';
            showGroup(folderHeader, folderContent, false);

            // Toggle logic for Folder
            folderHeader.addEventListener('click', () => {
                showGroup(folderHeader, folderContent, folderContent.style.display === 'none');
            });
            
            // Render photos inside folder
            folderGroup.photos.sort((a, b) => a.filename.localeCompare(b.filename, undefined, { numeric: true, sensitivity: 'base' }));
            
            folderGroup.photos.forEach(photo => {
                const li = document.createElement('li');
                li.className = 'photo-item folder-photo-item';
                if (photo.unmatched_count === 0) li.classList.add('all-matched');
                li.photo = photo;
                // Re-examine updates the photos it named faces in, and their group's count.
                photo.folderGroup = folderGroup;
                
                if (samePath(photo.path, state.activePhotoPath)) {
                    li.classList.add('active');
                    // Ensure parent folders / years are expanded if photo is active
                    showGroup(yearHeader, yearContent, true);
                    showGroup(folderHeader, folderContent, true);
                }

                // One line: the file's name, and its faces left to name over its faces.
                const title = document.createElement('span');
                title.className = 'photo-title';
                title.textContent = photo.filename;
                title.title = photo.filename;

                const figure = document.createElement('span');
                figure.className = 'photo-figure';
                photo.figureEl = figure;
                paintPhotoCount(photo);

                photo.liEl = li;

                li.appendChild(title);
                li.appendChild(figure);

                li.addEventListener('click', () => selectPhoto(photo.path, li));
                folderContent.appendChild(li);
            });
            
            folderLi.appendChild(folderContent);
            yearContent.appendChild(folderLi);
        });
        
        yearLi.appendChild(yearContent);
        photoList.appendChild(yearLi);
    });

    if (state.activePhotoPath) {
        const exists = state.allPhotos.some(p => samePath(p.path, state.activePhotoPath));
        if (exists) {
            selectPhoto(state.activePhotoPath);
        } else {
            state.activePhotoPath = null;
            updateURLParams();
        }
    }
}

// Filter photo list based on search bar input
function filterPhotos() {
    const query = photoSearch.value.toLowerCase();
    const mode = state.mode;

    if (mode === 'face-matching' || mode === 'unmatched-faces') {
        const items = Array.from(photoList.children);
        items.forEach(item => {
            if (item.personName) {
                // By the name and by the label shown (`Sam · Pets`).
                const match = item.personName.toLowerCase().includes(query)
                    || String(item.personText || '').toLowerCase().includes(query);
                item.style.display = match ? '' : 'none';
            }
        });
        return;
    }

    const yearGroups = Array.from(photoList.querySelectorAll('.year-group'));
    
    yearGroups.forEach(yearGroup => {
        const folderGroups = Array.from(yearGroup.querySelectorAll('.folder-group'));
        let yearHasVisiblePhotos = false;

        folderGroups.forEach(folderGroup => {
            const photos = Array.from(folderGroup.querySelectorAll('.photo-item'));
            let folderHasVisiblePhotos = false;

            photos.forEach(photoItem => {
                const photo = photoItem.photo;
                if (photo) {
                    const match = photo.filename.toLowerCase().includes(query) || 
                                  photo.path.toLowerCase().includes(query);
                    photoItem.style.display = match ? 'block' : 'none';
                    if (match) {
                        folderHasVisiblePhotos = true;
                    }
                }
            });

            // Display or hide folder group
            folderGroup.style.display = folderHasVisiblePhotos ? 'block' : 'none';
            
            // If query is not empty, automatically expand folder content to show matching photos
            if (query.length > 0 && folderHasVisiblePhotos) {
                showGroup(folderGroup.querySelector('.folder-header'), folderGroup.querySelector('.folder-content'), true);
            }

            if (folderHasVisiblePhotos) {
                yearHasVisiblePhotos = true;
            }
        });

        // Display or hide year group
        yearGroup.style.display = yearHasVisiblePhotos ? 'block' : 'none';

        // If query is not empty, automatically expand year content to show matching folders
        if (query.length > 0 && yearHasVisiblePhotos) {
            showGroup(yearGroup.querySelector('.year-header'), yearGroup.querySelector('.year-content'), true);
        }
    });
}

// Update empty state icon/text depending on mode
function updateEmptyState() {
    if (!emptyState) return;
    const picture = emptyState.querySelector('.empty-state-icon');
    const title = emptyState.querySelector('h2');
    const text = emptyState.querySelector('p');
    if (state.mode === 'face-matching' || state.mode === 'unmatched-faces') {
        if (picture) picture.replaceChildren(icon('person'));
        if (title) title.textContent = 'No Person Selected';
        if (text) text.textContent = 'Select a person from the left sidebar to view and manage potential unmatched face matches.';
    } else {
        if (picture) picture.replaceChildren(icon('photo'));
        if (title) title.textContent = 'No Photo Selected';
        if (text) text.textContent = 'Select a photo from the left sidebar to view details and begin tuning face tags.';
    }
}

/**
 * A tab chosen (tabs.js): its mode, and its person -- the Unknown Faces bucket for Unknown faces. Leaving that bucket leaves
 * nobody chosen; a person chosen elsewhere is kept, as the mode's list finds them or lets them go. The last view's grid is
 * taken down at once and every request of it cancelled (fetchPhotos), so tabs clicked in a row show the last one's.
 */
function openTab(tab) {
    if (tabOf(state.mode, state.activePersonName) === tab.key) return;
    if (state.mode !== tab.mode) {
        // A grid loaded in the other mode is not this one's, though it is the same person's.
        state.lastLoadedPersonName = null;
    }
    state.mode = tab.mode;
    if (tab.person) {
        state.activePersonName = tab.person;
        state.activePersonId = null;
    } else if (state.activePersonName === BUCKET.UNKNOWN) {
        state.activePersonName = null;
        state.activePersonId = null;
    }
    updateMatchedToggleVisibility();
    updateURLParams();
    if (listsPeople()) showNoPerson();
    fetchPhotos();
    // Its grid asked for beside the list, not after it: the list finds it on its way (people.js).
    if (tab.person) selectPerson(tab.person, null, false, false, null);
}

// Its listeners, which main.js adds once the page has loaded.
export function wireSidebar() {
    // The tabs in the header choose the view.
    wireTabs(openTab);

    if (showMatchedToggle) {
        showMatchedToggle.addEventListener('change', () => {
            updateURLParams();
            fetchPhotos();
        });
    }

    photoSearch.addEventListener('input', filterPhotos);
    if (btnRefreshList) {
        btnRefreshList.addEventListener('click', fetchPhotos);
    }

    // Sidebar Resizing Logic
    if (sidebar && sidebarResizer) {
        let isResizing = false;
        
        sidebarResizer.addEventListener('mousedown', (e) => {
            isResizing = true;
            sidebarResizer.classList.add('resizing');
            document.body.style.cursor = 'col-resize';
            document.body.style.userSelect = 'none';
            e.preventDefault();
        });

        document.addEventListener('mousemove', (e) => {
            if (!isResizing) return;
            
            const sidebarRect = sidebar.getBoundingClientRect();
            let newWidth = e.clientX - sidebarRect.left;
            
            if (newWidth < 200) newWidth = 200;
            if (newWidth > 600) newWidth = 600;
            
            sidebar.style.width = `${newWidth}px`;
        });

        document.addEventListener('mouseup', () => {
            if (isResizing) {
                isResizing = false;
                sidebarResizer.classList.remove('resizing');
                document.body.style.cursor = '';
                document.body.style.userSelect = '';
            }
        });
    }

    // Keyboard navigation (Up/Down arrow keys) through visible sidebar entries
    document.addEventListener('keydown', (e) => {
        // Not the page's while a dialog is open over it (web/common/dialog.js).
        if (dialogOpen()) return;
        // Only trigger arrow navigation if we are not focused on input fields
        if (document.activeElement.tagName === 'INPUT' || document.activeElement.tagName === 'TEXTAREA' || document.activeElement.tagName === 'SELECT') {
            return;
        }

        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            const mode = state.mode;
            // Find all photo/person items in the sidebar
            const items = Array.from(photoList.getElementsByClassName('photo-item'));
            // Filter to only those that are currently visible
            const visibleItems = items.filter(item => {
                if (window.getComputedStyle(item).display === 'none') {
                    return false;
                }
                // Check parent folders/years
                let parent = item.parentElement;
                while (parent && parent !== photoList) {
                    if (window.getComputedStyle(parent).display === 'none') {
                        return false;
                    }
                    parent = parent.parentElement;
                }
                return true;
            });

            if (visibleItems.length === 0) return;

            // Find current active index
            const activeIndex = visibleItems.findIndex(item => item.classList.contains('active'));
            
            let nextIndex = -1;
            if (e.key === 'ArrowDown') {
                if (activeIndex === -1) {
                    nextIndex = 0;
                } else if (activeIndex < visibleItems.length - 1) {
                    nextIndex = activeIndex + 1;
                }
            } else if (e.key === 'ArrowUp') {
                if (activeIndex === -1) {
                    nextIndex = visibleItems.length - 1;
                } else if (activeIndex > 0) {
                    nextIndex = activeIndex - 1;
                }
            }

            if (nextIndex !== -1) {
                e.preventDefault(); // Prevent page scrolling
                const nextItem = visibleItems[nextIndex];
                if (nextItem) {
                    if (mode === 'folder-match' && nextItem.photo) {
                        selectPhoto(nextItem.photo.path, nextItem);
                    } else if ((mode === 'face-matching' || mode === 'unmatched-faces') && nextItem.personName) {
                        selectPerson(nextItem.personName, nextItem);
                    }
                    nextItem.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
                }
            }
        }
    });
}
