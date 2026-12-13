/**
 * The tab's title of a page shown over the grid -- Home, Recent, Collections: "TagPup - Home". Every tab of TagPup's page
 * read "TagPup GUI - Folder Tagging & Metadata Editor", so four tabs open on it could not be told apart. The grid's own
 * title (a folder's or a view's, library-view.js) is kept while one is shown, and put back when it closes.
 */
import { state } from './state.js';

/** Name the tab for the page `name` shown over the grid. */
export function titleOver(name) {
    if (state.titleUnder === null) state.titleUnder = document.title;
    document.title = `TagPup - ${name}`;
}

/** The grid's title again, the page over it closed. */
export function titleBack() {
    if (state.titleUnder === null) return;
    document.title = state.titleUnder;
    state.titleUnder = null;
}
