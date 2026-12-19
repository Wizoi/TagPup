// TagPup's page: how a view's order is said -- Sort by's fields, an order's field and direction, an order's name -- for
// the desktop's Sort by (sort-menu.js) and the phone's Grid order (mobile-grid.js). The orders themselves are the
// address's and the server's (library-source.js LIBRARY_ORDERS, DEFAULT_ORDER).
import { DEFAULT_ORDER, LIBRARY_ORDERS } from './library-source.js';

/**
 * The fields a view is sorted by, as Sort by's menu names them and in its order (sort-menu.js); `ways`, how a field's two
 * directions are said when "ascending" and "descending" say less; `first: 'desc'`, chosen it starts descending (owner,
 * 2026-12-12). The order `caption` (view_rules.json) is by the title: the photo's caption is another value (fields.caption_of).
 */
export const SORT_FIELDS = [
    { field: 'taken', label: 'Date Taken', first: 'desc' }, { field: 'caption', label: 'Title' }, { field: 'name', label: 'File name' },
    { field: 'size', label: 'File size', ways: ['smallest first', 'largest first'], first: 'desc' },
];

/** { field, descending } of an order (one that is none is the default). */
export function orderParts(order) {
    const known = LIBRARY_ORDERS.includes(order) ? order : DEFAULT_ORDER;
    return { field: known.replace(/-desc$/, ''), descending: known.endsWith('-desc') };
}

/** The order of a field, either way. */
export function orderOf(field, descending) {
    return `${field}${descending ? '-desc' : ''}`;
}

/** How a field's direction is said: "ascending", or the field's own words ("largest first"). */
export function directionLabel(field, descending) {
    const named = SORT_FIELDS.find(each => each.field === field);
    return ((named && named.ways) || ['ascending', 'descending'])[descending ? 1 : 0];
}

/** What an order is called: "Date Taken, ascending", "File size, largest first". */
export function orderLabel(order) {
    const { field, descending } = orderParts(order);
    const named = SORT_FIELDS.find(each => each.field === field);
    return `${named ? named.label : field}, ${directionLabel(field, descending)}`;
}
