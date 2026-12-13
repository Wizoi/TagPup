// TagPup's page: the open photo shown as large as the window allows (moved out of photo.js, which had grown past a
// thousand lines).
import { openImageZoom, wireImageZoom } from './common/image-zoom.js';
import { pressable } from './common/press.js';
import { state } from './state.js';
import { mainImage } from './elements.js';

// ---- Zoom ---------------------------------------------------------------
//
// Click the photo to see it as large as the window allows -- for reading the
// writing on a sign or a name tag -- and click again, or Escape, to put it back.
// The zoom is web/common/image-zoom.js, the one both pages use; what is TagPup's is
// which file it shows: the 800px preview the panel holds is the zoom's first frame,
// and the original (no size: the file as it is on disk) paints over it.
//
// Opening it is not leaving the photo: nothing in the panel changes, so it neither
// asks about unsaved edits nor makes any. While it is open the arrow keys do
// nothing, rather than change the photo underneath it.
export function openZoom() {
    if (!state.activePhotoPath || !mainImage.getAttribute('src')) return;
    const preview = mainImage.src;               // absolute, database prefix included
    const original = new URL(preview, window.location.href);
    original.searchParams.delete('size');      // no size: the file as it is on disk
    openImageZoom(original.href, { preview, opener: mainImage });
}

export function wireZoom() {
    wireImageZoom();
    mainImage.addEventListener('click', () => {
        if (mainImage.dataset.dragged === 'true') {
            delete mainImage.dataset.dragged;  // that was a swipe
            return;
        }
        openZoom();
    });
    pressable(mainImage);                      // Enter or Space on the focused picture opens it too
}
