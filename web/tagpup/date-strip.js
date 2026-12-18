/**
 * The date strip (docs/plans/timeline-scrubber.md): a rail on the grid's edge holding a view's months, each as tall as its
 * photos, years labelled; a tap, a drag or a key jumps the grid to a month by Date Taken, a bubble naming the month under the
 * pointer. The desktop's library grid and the phone's Grid, in the two Date Taken orders, when the view holds two months
 * or more.
 *
 * Its months are the server's (GET /api/library/ids `months` and `undated`, kept in the view by library-source.js, a photo
 * dropped from the view taken off its month here: dropFromMonths): the runs of the view's own id list, in the list's order,
 * the undated after them. A month lands at the sum of the counts before it, into the
 * id list the page holds (vgrid.js scrollToIndex): no request of its own, no count of its own, no direction rule (newest
 * first, the server sends the newest run first). Pointer moves are drawn one jump an animation frame; the cards are asked
 * as any scroll asks them (library-source.js).
 *
 * One module for both pages, given a host:
 *   rail       the element it draws in
 *   scroller   the grid's scroller: the strip marks where the view is as it scrolls
 *   grid()     the grid (vgrid.js), or null
 *   lib()      the view shown (library-source.js newLibrary), or null: no strip
 *   label(m)   a month's words, "June 2019" for "2019-06" (library-source.js memberLabel)
 */
import { buildElement } from './common/dom.js';

/** A year's label is drawn only this far below the last one drawn, in pixels of the rail; a month's tick, this far. */
const LABEL_GAP_PX = 16;
const TICK_GAP_PX = 4;
/** The months a Page Up or Page Down moves by. */
const MONTHS_A_PAGE = 12;

/**
 * The places of a view's strip, in the list's order: `{ month, year, label, from, count }`, `from` the index of the month's first
 * photo in the view's ids; the undated last as "No date (N)", `month` null. None when the view is not ready or holds fewer than
 * two months (another order: the server sends none).
 */
export function stripEntries(lib, label) {
    if (!lib || lib.status !== 'ready' || lib.months.length < 2) return [];
    const entries = [];
    let from = 0;
    for (const { month, count } of lib.months) {
        entries.push({ month, year: month.slice(0, 4), label: label(month), from, count });
        from += count;
    }
    if (lib.undated > 0) {
        entries.push({ month: null, year: null, label: `No date (${lib.undated.toLocaleString()})`, from, count: lib.undated });
    }
    return entries;
}

/**
 * Take one off the month (or the undated) holding each photo of `gone` in the view's ids, before they leave the list
 * (library-source.js dropPhotos): the strip, like the list, is of the list as read, less what left it, until Refresh view.
 * A new array: the strip draws again.
 */
export function dropFromMonths(lib, gone) {
    const months = lib.months.map(month => ({ ...month }));
    let run = 0;
    let end = months.length ? lib.months[0].count : 0;
    lib.ids.forEach((id, index) => {
        while (run < months.length && index >= end) {
            run += 1;
            end += run < months.length ? lib.months[run].count : 0;
        }
        if (!gone.has(id)) return;
        if (run < months.length) months[run].count -= 1;
        else lib.undated = Math.max(0, lib.undated - 1);
    });
    lib.months = months.filter(month => month.count > 0);
}

/** The place of `entries` holding the photo at `index` of the view's ids. */
export function entryAt(entries, index) {
    let low = 0;
    let high = entries.length - 1;
    while (low < high) {
        const middle = (low + high + 1) >> 1;
        if (entries[middle].from <= index) low = middle;
        else high = middle - 1;
    }
    return low;
}

/** The strip in `host.rail`: `follow()` after the view changed (opened, read again, photos dropped, another view, none). */
export function createDateStrip(host) {
    const { rail, scroller } = host;
    const win = rail.ownerDocument.defaultView;
    const marks = buildElement('div', { className: 'date-strip-marks' });
    const here = buildElement('div', { className: 'date-strip-here' });
    const bubble = buildElement('div', { className: 'date-strip-bubble hidden' });
    const track = buildElement('div', { className: 'date-strip-track', attrs: { 'aria-hidden': 'true' } }, [marks, here, bubble]);
    rail.replaceChildren(track);
    Object.entries({ role: 'slider', tabindex: '0', 'aria-label': 'Jump to a date', 'aria-orientation': 'vertical' })
        .forEach(([name, value]) => rail.setAttribute(name, value));
    // What is drawn, and of which list: `months` the array it was drawn from (library-source.js makes a new one when it changes).
    // `landed`: the place last jumped to and the scroll offset the jump left; while the view is there the mark names that month
    // (the first cards in view lie under the page's floating header, and are the month before).
    const drawn = { entries: [], months: null, undated: 0, total: 0, height: -1, at: -1, landed: null, pending: null, frame: 0,
        watching: 0, dragging: false };

    function paint() {
        const height = marks.getBoundingClientRect().height;
        drawn.height = height;
        const items = [];
        let label = -Infinity;
        let tick = -Infinity;
        drawn.entries.forEach((entry, at) => {
            const share = entry.from / drawn.total;
            const px = share * height;
            const top = `${(share * 100).toFixed(3)}%`;
            const newYear = entry.month !== null && (at === 0 || drawn.entries[at - 1].year !== entry.year);
            if (newYear && px - label >= LABEL_GAP_PX) {
                items.push(buildElement('span', { className: 'date-strip-year', text: entry.year, style: `top: ${top}` }));
                label = px;
            } else if (entry.month === null) {
                items.push(buildElement('span', { className: 'date-strip-undated', style: `top: ${top}` }));
            } else if (px - tick >= TICK_GAP_PX) {
                items.push(buildElement('span', { className: 'date-strip-tick', style: `top: ${top}` }));
                tick = px;
            }
        });
        marks.replaceChildren(...items);
    }

    /** Mark where the view is: the place holding the first photo in view. */
    function markHere() {
        const grid = host.grid();
        if (!drawn.entries.length || !grid) return;
        const landed = drawn.landed && drawn.landed.top === scroller.scrollTop ? drawn.landed.at : -1;
        const index = landed >= 0 ? drawn.entries[landed].from : Math.min(grid.extent().viewFrom, drawn.total - 1);
        const at = landed >= 0 ? landed : entryAt(drawn.entries, index);
        here.style.top = `${((index / drawn.total) * 100).toFixed(3)}%`;
        if (at === drawn.at) return;
        drawn.at = at;
        rail.setAttribute('aria-valuenow', String(at));
        rail.setAttribute('aria-valuetext', drawn.entries[at].label);
    }

    function follow() {
        const lib = host.lib();
        const entries = stripEntries(lib, host.label);
        if (entries.length && lib.months === drawn.months && lib.undated === drawn.undated) {
            if (marks.getBoundingClientRect().height !== drawn.height) paint();
            markHere();
            return;
        }
        drawn.entries = entries;
        drawn.months = entries.length ? lib.months : null;
        drawn.undated = entries.length ? lib.undated : 0;
        drawn.total = entries.length ? entries[entries.length - 1].from + entries[entries.length - 1].count : 0;
        drawn.pending = null;   // a jump asked of the view before: not this one's
        drawn.landed = null;
        drawn.at = -1;
        rail.classList.toggle('hidden', !entries.length);
        if (!entries.length) {
            marks.replaceChildren();
            hideBubble();
            return;
        }
        rail.setAttribute('aria-valuemin', '0');
        rail.setAttribute('aria-valuemax', String(entries.length - 1));
        paint();
        markHere();
    }

    /** Jump the grid to the place `at`, now. */
    function land(at) {
        const grid = host.grid();
        if (!grid || !drawn.entries[at]) return;
        grid.scrollToIndex(drawn.entries[at].from, 'start');
        drawn.landed = { at, top: scroller.scrollTop };
        markHere();
    }

    function hideBubble() {
        bubble.classList.add('hidden');
    }

    /** The place under the pointer at `y`: named in the bubble, and jumped to (one jump an animation frame) when `jump`. */
    function pointAt(y, jump) {
        const box = marks.getBoundingClientRect();
        const share = box.height > 0 ? Math.min(1, Math.max(0, (y - box.top) / box.height)) : 0;
        const at = entryAt(drawn.entries, Math.min(drawn.total - 1, Math.floor(share * drawn.total)));
        bubble.textContent = drawn.entries[at].label;
        bubble.style.top = `${(share * 100).toFixed(3)}%`;
        bubble.classList.remove('hidden');
        if (!jump) return;
        drawn.pending = at;
        if (drawn.frame) return;
        drawn.frame = win.requestAnimationFrame(() => {
            drawn.frame = 0;
            const pending = drawn.pending;
            drawn.pending = null;
            if (pending !== null) land(pending);
        });
    }

    function stopDragging() {
        drawn.dragging = false;
        rail.classList.remove('dragging');
        hideBubble();
    }

    rail.addEventListener('pointerdown', (event) => {
        if (!drawn.entries.length || event.button > 0) return;
        event.preventDefault();
        drawn.dragging = true;
        rail.classList.add('dragging');
        if (rail.setPointerCapture && event.pointerId !== undefined) rail.setPointerCapture(event.pointerId);
        pointAt(event.clientY, true);
    });
    rail.addEventListener('pointermove', (event) => {
        if (drawn.entries.length) pointAt(event.clientY, drawn.dragging);
    });
    rail.addEventListener('pointerup', stopDragging);
    rail.addEventListener('pointercancel', stopDragging);
    rail.addEventListener('lostpointercapture', stopDragging);
    rail.addEventListener('pointerleave', () => {
        if (!drawn.dragging) hideBubble();
    });
    rail.addEventListener('keydown', (event) => {
        if (!drawn.entries.length) return;
        const last = drawn.entries.length - 1;
        const from = Math.max(0, drawn.at);
        const to = { ArrowDown: from + 1, ArrowRight: from + 1, ArrowUp: from - 1, ArrowLeft: from - 1, PageDown: from + MONTHS_A_PAGE,
            PageUp: from - MONTHS_A_PAGE, Home: 0, End: last }[event.key];
        if (to === undefined) return;
        event.preventDefault();
        land(Math.min(last, Math.max(0, to)));
    });
    scroller.addEventListener('scroll', () => {
        if (drawn.watching || !drawn.entries.length) return;
        drawn.watching = win.requestAnimationFrame(() => {
            drawn.watching = 0;
            markHere();
        });
    }, { passive: true });
    if (typeof win.ResizeObserver === 'function') new win.ResizeObserver(() => follow()).observe(rail);

    return { follow };
}
