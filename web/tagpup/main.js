// The TagPup page: its start-up, and the wiring of each feature's module to the page.
// Every request goes through api.js, which puts the library in front of it
// (web/common/api.js).
import { wireChrome } from './common/chrome.js';
import { onJobsHeard } from './common/job-line.js';
import { wireDialogKeys } from './common/dialog.js';
import { wireBatchStrip } from './common/batch-strip.js';
import { wireRootsBanner } from './common/roots-banner.js';
import { wireMe } from './common/me.js';
import { wireDetailsAsText } from './details-as-text.js';
import { loadRules } from './common/validate.js';
import { upper } from './hooks.js';
import {
    addPeopleGroup, addTagsGroup, btnAddPerson, btnAddTag, btnApplyAllSingleSugg, btnApplyTimeshift,
    btnBulkAddPeople, btnBulkAddTags, btnCarryForward, btnDeletePhoto, btnDeleteSelection, btnEditPeople, btnEditTags,
    btnFolderAutoApply, btnMirror, btnRotateLeft, btnRotateRight, btnSaveCaption, btnSaveTitle,
    selectAllBox, btnSuggestCancel, btnSuggestTags, btnSuggestTitleWand,
    bulkAddPeopleInput, bulkAddTagsInput, detailFileName,
    inputAddPerson, inputAddTag, inputDateTaken, inputPhotoTitle, mainImage, photoSearch, thumbnailsGrid
} from './elements.js';
import { fetchKnownTagsAndPeople } from './tags.js';
import { saveDetailEdits, wireUnsavedEdits } from './edits.js';
import { removePhotoTags } from './edits.js';
import { filterFileList, leaveForLibrary, openFolder, renderFileList, wireSidebarResizer } from './folder.js';
import { followChangesElsewhere } from './follow.js';
import { manageFolders } from './manage-folders.js';
import {
    indexEnded, leaveLibraryView, libraryChanged, openLibraryView, openViewFromAddress, photosDeleted, wireDateStrip,
    wireLibraryView
} from './library-view.js';
import { wireSelectionPanel } from './selection-panel.js';
import { wireDetailsPanel } from './details-panel.js';
import { wirePhotoPath } from './photo-path.js';
import { restoreViewAsLeft, wireViewLeft } from './view-left.js';
import { deleteSelection } from './bulk-edit.js';
import { checkFolderMembership, wireMembership } from './membership.js';
import { navigatorCountsChanged, navigatorFollows, wireNavigator } from './navigator.js';
import { filterFollows, wireFilterBar } from './filter-bar.js';
import { showSortOrder, wireSortMenu } from './sort-menu.js';
import { showMediaFilter, wireFilterMenu } from './filter-menu.js';
import { searchFollows, searchVocabularyChanged, wireSearch } from './search.js';
import { addedFromView, wireBanner } from './library-banner.js';
import { renderSyncInfo, wireSyncState } from './sync-state.js';
import { selectionWritten } from './tally.js';
import { libraryViewPainted, wireMoves } from './library-moves.js';
import {
    carryTagsForward, deleteActivePhoto, facesFollowReply, openLibraryPhoto, openPhotoInDefaultApp,
    renderPhotoFaces, renderPhotoFacesHere, renderTags, rotatePhoto,
    reloadChangedPhoto, saveSingleAddPerson, saveSingleAddTag, saveSingleCaption, saveSingleTitle, selectPhoto,
    updateCarryForwardState
} from './photo.js';
import {
    renderThumbnails, selectAllOrNone, wireGridContextMenu,
    wireThumbnailGrid, wireThumbnailSize
} from './grid.js';
import { recordUndo, undoLastOperation } from './undo.js';
import { stepPhoto, wireKeyboard } from './navigation.js';
import { enableSwipeNavigation } from './common/swipe.js';
import { wireFaceBoxes } from './face-boxes.js';
import { holdForWrite, resumeAfterWrite, wireMedia } from './media.js';
import { wirePencil } from './edit-toggles.js';
import { wireCaptionBox } from './caption-box.js';
import {
    bulkAddPeopleToSelection, bulkAddTagsToSelection, updateSelectedThumbnailsCount
} from './selection.js';
import {
    applyAllSingleSuggestions, applyFolderSuggestionsLevel, applySuggestedTagsDirect,
    applySuggestedTitle, checkSuggestionsStatus, forgetFolderSuggestions, indexesHeard, renderSuggestionsPanel,
    cancelSuggestions, startSuggestions, suggestFollows, updateFolderAutoApplyState, updateSuggestButtonState
} from './suggestions.js';
import {
    applyTimeShift, populateCameraModelsDropdown, updateCameraHighlights,
    wireRenameAndTimeShift
} from './rename.js';
import { wireSmartRenameOne } from './rename-one.js';
import { wireClipConvert } from './clip-convert.js';
import { wireActionsMenu } from './actions-menu.js';
import { leaveTodayFor, narrowToday, todayChanged, wireToday } from './today-page.js';
import { wireCrumb } from './today-crumb.js';
import { wireRecent } from './recent-page.js';
import { wireCollections } from './collections-page.js';
import { wireAlbums } from './albums-page.js';
import { wireFavorites } from './favorite.js';
import { wireGatheringDecide } from './gathering-decide.js';
import { pressGathering, showGathering, wireGatheringHead } from './gathering-head.js';
import { drawSelect, wireGatheringSelect } from './gathering-select.js';
import { wireGatheringAccounts } from './gathering-accounts.js';
import { wireGatheringName } from './gathering-name.js';
import { wireOpenPhotoMenu } from './open-photo-menu.js';
import { wireZoom } from './photo-zoom.js';
import { wireCollectionsPanel } from './collections-add.js';
import { wireGatherFolder } from './gather-folder.js';

// What a feature calls in a module above it (hooks.js).
Object.assign(upper, {
    addedFromView, applySuggestedTagsDirect, checkFolderMembership, checkSuggestionsStatus, drawSelect,
    facesFollowReply, filterFollows, forgetFolderSuggestions, holdForWrite, indexEnded, resumeAfterWrite,
    populateCameraModelsDropdown, recordUndo, removePhotoTags,
    renderFileList, renderPhotoFaces, renderPhotoFacesHere, renderSuggestionsPanel, renderSyncInfo, renderTags, renderThumbnails, searchFollows, searchVocabularyChanged,
    selectPhoto,
    leaveLibraryView, leaveTodayFor, libraryChanged, libraryViewPainted, manageFolders, narrowToday, navigatorCountsChanged, navigatorFollows,
    openLibraryPhoto, openLibraryView, pressGathering, restoreViewAsLeft,
    photosDeleted, selectionWritten, reloadChangedPhoto, showGathering, showMediaFilter, showSortOrder, suggestFollows, todayChanged,
    updateCameraHighlights, updateCarryForwardState, updateFolderAutoApplyState,
    updateSelectedThumbnailsCount, updateSuggestButtonState
});

document.addEventListener('DOMContentLoaded', () => {
    // What may be set, as the server says (web/common/validate.js): once.
    loadRules();
    // The header and its library pill (web/common/chrome.js). Another library is another page: with a folder open it
    // asks once and closes it, and unsaved edits are asked about here, with Save on offer (folder.js leaveForLibrary).
    wireChrome({ page: 'tagpup', beforeLeaving: leaveForLibrary });
    // What the library indexes, whoever started it, followed to each end from what the header's job line hears (suggestions.js).
    onJobsHeard(indexesHeard);

    // Whether the library holds the folder open, and asking before one it does not hold is added to it (membership.js).
    wireMembership();

    // Load Datalists on Startup
    fetchKnownTagsAndPeople();

    // Event Listeners setup
    btnSuggestTags.addEventListener('click', startSuggestions);
    btnSuggestCancel.addEventListener('click', cancelSuggestions);
    
    photoSearch.addEventListener('input', filterFileList);
    
    selectAllBox.addEventListener('click', selectAllOrNone);
    wireActionsMenu();
    wireSyncState();
    btnDeleteSelection.addEventListener('click', () => deleteSelection());
    btnBulkAddPeople.addEventListener('click', bulkAddPeopleToSelection);
    btnBulkAddTags.addEventListener('click', bulkAddTagsToSelection);
    bulkAddPeopleInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') bulkAddPeopleToSelection(); });
    bulkAddTagsInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') bulkAddTagsToSelection(); });
    btnFolderAutoApply.addEventListener('click', applyFolderSuggestionsLevel);
    
    btnRotateLeft.addEventListener('click', () => rotatePhoto('left'));
    btnRotateRight.addEventListener('click', () => rotatePhoto('right'));
    btnMirror.addEventListener('click', () => rotatePhoto('mirror'));
    btnDeletePhoto.addEventListener('click', deleteActivePhoto);
    
    btnSaveTitle.addEventListener('click', saveSingleTitle);
    btnSaveCaption.addEventListener('click', saveSingleCaption);
    btnAddPerson.addEventListener('click', saveSingleAddPerson);
    btnAddTag.addEventListener('click', saveSingleAddTag);
    inputPhotoTitle.addEventListener('keydown', (e) => { if (e.key === 'Enter') saveSingleTitle(); });
    // Enter in the Date Taken's field writes the date alone, as Enter in the title writes the title.
    inputDateTaken.addEventListener('keydown', (e) => { if (e.key === 'Enter') saveDetailEdits({ date: true }); });
    inputAddPerson.addEventListener('keydown', (e) => { if (e.key === 'Enter') saveSingleAddPerson(); });
    inputAddTag.addEventListener('keydown', (e) => { if (e.key === 'Enter') saveSingleAddTag(); });

    wireUnsavedEdits();

    btnSuggestTitleWand.addEventListener('click', applySuggestedTitle);
    btnApplyAllSingleSugg.addEventListener('click', applyAllSingleSuggestions);
    detailFileName.addEventListener('click', openPhotoInDefaultApp);
    wirePhotoPath();
    btnApplyTimeshift.addEventListener('click', applyTimeShift);
    
    wireThumbnailGrid();
    wireThumbnailSize();
    wireRenameAndTimeShift();
    wireSmartRenameOne();

    wireKeyboard();

    wireSidebarResizer();

    wireGridContextMenu();

    // Views of the library: the strip above the grid, and Back and Forward between views and folders.
    wireLibraryView();

    // Filter mode as this browser remembers it, and its chips above the grid: before the navigator, which draws its toggle.
    wireFilterBar();
    // The navigator beside the grid, the move between a folder and its view, and the banner for photos the library lacks.
    wireNavigator();
    wireSearch();
    wireSortMenu();
    wireFilterMenu();
    wireMoves();
    wireBanner();

    // The selection details: the Tagging section's button, and what this browser remembers of it.
    wireSelectionPanel();

    // In a narrow window the selection details are behind a button, over the grid when opened.
    wireDetailsPanel();

    // The photo panel's Back, to the grid of a library view as it was left.
    wireViewLeft();

    enableSwipeNavigation(mainImage, stepPhoto);

    if (btnCarryForward) btnCarryForward.addEventListener('click', carryTagsForward);

    wireZoom();
    wireFaceBoxes();
    // A video in the photo panel: stopped when the panel is hidden, its failure said (media.js).
    wireMedia();
    // Its Convert and Make smaller (MP4), beside its Delete (clip-convert.js).
    wireClipConvert();
    // The pencils that show the add boxes of the photo's people and keywords (edit-toggles.js).
    wirePencil(btnEditPeople, addPeopleGroup, inputAddPerson);
    wirePencil(btnEditTags, addTagsGroup, inputAddTag);
    wireCaptionBox();

    // On This Day's controls: its date, its width, Today, its cloud, the print shown large, hiding and the Hidden sheet
    // (today-page.js; Home, which the page opens on when its address names nothing else).
    wireToday();
    // Recent, the folders of the photos taken last (recent-page.js; the rail's entry under Home, `#recent`).
    wireRecent();
    // Collections, the person's own (collections-page.js, `#collections`), and adding to them from the panel (collections-add.js).
    wireCollections();
    wireCollectionsPanel();
    wireGatherFolder();
    // Albums, the published ones and one open (albums-page.js, `#albums`, `#album=<id>`).
    wireAlbums();
    wireFavorites();
    wireGatheringDecide();
    wireGatheringHead();
    wireGatheringSelect();
    // The Select step's gear: Your accounts, the admin's connected accounts (gathering-accounts.js).
    wireGatheringAccounts();
    wireGatheringName();
    wireOpenPhotoMenu();
    // "Back to On This Day" on what was opened from it; after the library view's and Today's own Back and Forward.
    wireCrumb();

    // Every dialog's Escape, Tab and focus given back (web/common/dialog.js).
    wireDialogKeys();

    // A tag edited on the Tags page, an undo made on the History page: read again when the page is looked at (follow.js).
    followChangesElsewhere();


    // A library whose root this computer does not place says so, at the top of the page.
    wireRootsBanner();
    // What the person may do here: the rest is not shown (web/common/me.js); a photo's details as words to whom may not change them.
    wireDetailsAsText();
    wireMe();

    // The strip of the batches of photo files; it asks once, so a reload shows one still going. Dismiss leaves the focus on the grid.
    wireBatchStrip({ restoreFocus: () => thumbnailsGrid && thumbnailsGrid.focus({ preventScroll: true }) });

    // The date strip on the grid's edge: a view's months by Date Taken, a jump to one (date-strip.js, library-view.js).
    wireDateStrip();

    // ---- Start ------------------------------------------------------------
    //
    // Last, deliberately. This opens the folder in the ?path= and picks up the indexes
    // already under way, which means it calls into most of the app: through the
    // listeners wired above and the calls up the page that main.js fills in (hooks.js).
    // Started before those lines, it would run without them.
    //
    // main.js declares no state of its own (tests/frontend/page-state.test.mjs), so
    // nothing here reaches a binding before its line has run; what is left of the rule
    // is this block's position, and tests/frontend/tag-vocabulary.test.mjs keeps it.
    const params = new URLSearchParams(window.location.search);
    const initialPath = params.get('path');
    // A `?view` in the address names the library view to open, and wins over a `?path`, a folder opened from the disk.
    if (!openViewFromAddress()) {
        navigatorFollows();   // no view: the navigator's tab is read
        if (initialPath) openFolder(initialPath);
    }
});
