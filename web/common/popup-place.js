// Any page: a popup -- a menu, a panel, a tooltip -- placed beside what opened it and whole on screen: the one place the popups
// listed below are placed (#5308: the gathering's Showing menu and its head's menu were cut off by the grid's scroller and lay under the
// details panel). The menus of a view's header and strip (radio-menu.js, actions-menu.js, gathering-head.js), the grid's
// right-click menu, a face's panel and a person's faces all come here (a popup placed by CSS, as the photo menu's, does not). A popup
// whose opener has scrolled out of its room stays at the room's edge, whole.
//
// The popup's CSS makes it `position: fixed`, so no scroller around it cuts it off; this gives it its left and top. It lies
// in its room: the window, narrowed to the box of the nearest element around it marked `data-popup-room` (the grid's column:
// a menu there never reaches over the navigator or the details panel, whatever their order on the page). It hangs below
// what opened it, above when there is no room below, else inside the room over it, no taller than the room; it lines up
// with its opener's left edge (`align: 'start'`) or right edge ('end'), the other one when that does not fit, else as near
// as the room allows. While it shows it is placed again when the window changes size or anything under it scrolls; it
// shows until it is out of the page or hidden (the `hidden` class or attribute).

const POPUP_GAP = 6;     // between the popup and an element that opened it; none from a point (a right-click)
const POPUP_MARGIN = 8;  // between the popup and its room's edge

/** popup -> { anchor, align }, the popups shown, placed again as the page moves under them. */
const popupsShown = new Map();
let popupsFollowed = false;

const popupShowing = (popup) => popup.isConnected && !popup.hidden && !popup.classList.contains('hidden');

/** The box of what opened the popup: an element's, or a point's ({ x, y }); null for an element no longer in the page. */
function anchorBoxOf(anchor) {
    if (anchor instanceof Element) return anchor.isConnected ? anchor.getBoundingClientRect() : null;
    return { left: anchor.x, right: anchor.x, top: anchor.y, bottom: anchor.y };
}

function popupRoomOf(popup) {
    const room = { left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight };
    const holder = popup.parentElement && popup.parentElement.closest('[data-popup-room]');
    if (!holder) return room;
    const box = holder.getBoundingClientRect();
    return { left: Math.max(room.left, box.left), top: Math.max(room.top, box.top),
             right: Math.min(room.right, box.right), bottom: Math.min(room.bottom, box.bottom) };
}

function placePopupNow(popup, { anchor, align }) {
    const near = anchorBoxOf(anchor);
    if (!near) return;
    // Measured where nothing narrows it, at its own height.
    popup.style.maxHeight = '';
    popup.style.left = '0px';
    popup.style.top = '0px';
    const size = popup.getBoundingClientRect();
    const room = popupRoomOf(popup);
    const [low, high] = [room.left + POPUP_MARGIN, room.right - POPUP_MARGIN];
    const lined = { start: near.left, end: near.right - size.width };
    const tried = align === 'end' ? [lined.end, lined.start] : [lined.start, lined.end];
    const left = tried.find(x => x >= low && x + size.width <= high) ?? Math.max(low, Math.min(tried[0], high - size.width));
    const gap = anchor instanceof Element ? POPUP_GAP : 0;
    const [ceiling, floor] = [room.top + POPUP_MARGIN, room.bottom - POPUP_MARGIN];
    const below = near.bottom + gap;
    const above = near.top - gap - size.height;
    let top = below;
    if (below + size.height > floor) top = above >= ceiling ? above : floor - size.height;
    top = Math.max(ceiling, Math.min(top, floor - size.height));   // its opener scrolled out of the room: the popup stays in it
    if (size.height > floor - ceiling) popup.style.maxHeight = `${Math.max(0, floor - ceiling)}px`;
    popup.style.left = `${left}px`;
    popup.style.top = `${top}px`;
}

function forgetThoseHidden() {
    for (const popup of popupsShown.keys()) if (!popupShowing(popup)) popupsShown.delete(popup);
}

/** The page moved under the popups shown (`event`: the window resized, or something scrolled): each placed again. */
function followThePage(event) {
    forgetThoseHidden();
    for (const [popup, how] of popupsShown) {
        if (!(event && event.type === 'scroll' && popup.contains(event.target))) placePopupNow(popup, how);   // its own list scrolled
    }
}

/**
 * Place `popup`, just shown, beside `anchor` -- the element that opened it, or a point { x, y } -- whole in its room, and keep
 * it there while it shows. `align`: 'start' lines it up with the anchor's left edge, 'end' with its right edge.
 */
export function placeBeside(popup, anchor, { align = 'start' } = {}) {
    const how = { anchor, align };
    forgetThoseHidden();
    popupsShown.set(popup, how);
    if (!popupsFollowed) {
        popupsFollowed = true;
        window.addEventListener('resize', followThePage);
        document.addEventListener('scroll', followThePage, true);
    }
    placePopupNow(popup, how);
}
