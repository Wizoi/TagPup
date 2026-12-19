/**
 * A gathering's near-match stacks as both pages draw them, the one rule (docs/plans/gather-redesign.md, V3): the workbench's
 * Gather view (gather.js) draws each stack together, TagPup's compare overlay (gather-compare.js) shows each as a pair. A
 * candidate's `stack` is its stack's larger original's id (the original's is its own: services/gather_duplicates), null
 * when it is in none.
 */

const pixelsOf = each => (each.width || 0) * (each.height || 0);

/**
 * The candidates in the order given, as groups `{ stack, members }`: each near-match stack together at its first member's
 * place, its larger original (the stack's own id) first, then the rest by pixels and bytes; a candidate in no stack its own
 * group. `idOf` reads a candidate's id in the gather file: its `id` (the queue's), or its `candidate` (a card of TagPup's
 * grid, whose `id` is that negated).
 */
export function stacked(candidates, idOf = each => each.id) {
    const groups = new Map();
    for (const each of candidates) {
        const key = each.stack === null || each.stack === undefined ? `one-${idOf(each)}` : `stack-${each.stack}`;
        if (!groups.has(key)) groups.set(key, { stack: each.stack ?? null, members: [] });
        groups.get(key).members.push(each);
    }
    for (const group of groups.values()) {
        group.members.sort((a, b) => (idOf(b) === group.stack) - (idOf(a) === group.stack) || pixelsOf(b) - pixelsOf(a)
            || (b.size || 0) - (a.size || 0) || idOf(a) - idOf(b));
    }
    return [...groups.values()];
}
