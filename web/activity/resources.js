// Resources: what TagPup used of this PC over the last days, every layer's records (GET /api/activity/resources,
// tagpup.services.resource_health.graphs): tiles -- the graphics card, with who has its turn and Unload models now
// (server.js), and the resources the reply marks as tiles -- as the server's newest look found them; every limit in
// force, what is used of it now and when it warns, with the path of the file that changes them; then, for the layer
// chosen, a line a writer for each figure and the events that warn, marked on the time axis and listed. What each is
// called, its unit and when it warns are the reply's: no copy here. Asked while its tab is shown, on the slow poll
// (main.js): the server down-samples a series (at most 2,000 points), the page draws what it is given. Inline SVG
// through common/dom.js, no chart library; colours are the theme's, by class (style.css).
import { api } from './common/api.js';
import { buildElement, buildSvg } from './common/dom.js';
import { answerOf } from './common/poll.js';
import { state } from './state.js';
import { clock } from './format.js';
import { badge, cell, fill, none, rowsTable } from './view.js';

/** How many days the section reads (the most the records are kept). */
const DAYS = 7;

/** The layers in the order the section shows them, the server's first (the reply's `layers` words them). */
const LAYERS = ['prod', 'test', 'dev'];

/** A layer's series beyond this many are one line of the legend (a week of test runs). */
const LEGEND_EACH = 4;

/** The marks listed under the graphs, newest first; the rest counted. */
const MARKS_LISTED = 20;

/** The drawing's size, in its own units: stretched to the width it is given (its lines keep their width). */
const WIDE = 600;
const HIGH = 120;

/** Read the records, and show them. */
export function loadResources() {
    return answerOf(api.site.json(`/api/activity/resources?days=${DAYS}`)).then(data => {
        if (!data || data.success === false) return data;
        state.resources = data;
        renderResources();
        return data;
    });
}

/** A layer chosen draws again from what was read. */
export function wireResources() {
    for (const button of document.querySelectorAll('#resources-layers button')) {
        button.addEventListener('click', () => {
            state.resourcesLayer = button.dataset.layer;
            renderResources();
        });
    }
}

/** The layer buttons (index.html's, kept as the graphs redraw, so a click keeps its focus): each layer in the reply's
 *  words, the one chosen pressed, how many writers it has; hidden while there is nothing to choose between. */
function sayLayers(data, hidden) {
    const group = document.getElementById('resources-layers');
    group.hidden = hidden;
    for (const button of group.querySelectorAll('button')) {
        const layer = button.dataset.layer;
        const count = data.series.filter(each => layer === 'all' || each.layer === layer).length;
        if (data.layers[layer]) button.textContent = data.layers[layer];
        button.setAttribute('aria-pressed', String(layer === state.resourcesLayer));
        button.title = `${count} ${count === 1 ? 'writer' : 'writers'}`;
    }
}

/** The largest of `values` rounded up to a figure a graph's top reads well at: 1, 2 or 5 times a power of ten. */
function top(values) {
    const most = Math.max(1, ...values);
    const power = 10 ** Math.floor(Math.log10(most));
    return [1, 2, 5, 10].map(step => step * power).find(step => step >= most);
}

/** Within a layer, its writers take turns at a dash (a hand-over's new server dashed beside the old one's line). */
function dashes(series) {
    const turn = {};
    return series.map(each => {
        turn[each.layer] = (turn[each.layer] || 0) + 1;
        return (turn[each.layer] - 1) % 3;
    });
}

/** The path of figure `at` of a series: a look that did not read it breaks the line. */
function pathOf(points, at, x, y) {
    let d = '';
    let open = false;
    for (const point of points) {
        const value = point[at];
        if (value === null || value === undefined) {
            open = false;
            continue;
        }
        d += `${open ? 'L' : 'M'}${x(point[0]).toFixed(1)} ${y(value).toFixed(1)}`;
        if (!open) d += 'h0.5';   // a point alone still shows
        open = true;
    }
    return d;
}

function markWords(mark) {
    return `${mark.at} ${mark.words}${mark.dismissed ? ' (dismissed)' : ''}: ${mark.said || mark.subject}`;
}

function graph({ figure, words: title }, at, series, dash, marks, x, words) {
    const highest = top(series.flatMap(each => each.points.map(point => point[at]).filter(value => value !== null)));
    const y = value => HIGH - 2 - (value / highest) * (HIGH - 6);
    const svg = buildSvg('svg', { viewBox: `0 0 ${WIDE} ${HIGH}`, preserveAspectRatio: 'none', role: 'img',
                                  'aria-label': `${title}, the last ${DAYS} days: at most ${highest}` }, [
        buildSvg('path', { class: 'rs-grid', d: `M0 ${y(highest)}H${WIDE}M0 ${y(highest / 2)}H${WIDE}M0 ${y(0)}H${WIDE}` }),
        ...marks.map(mark => buildSvg('line', {
            class: `rs-mark rs-mark-${mark.kind}${mark.dismissed ? ' rs-dismissed' : ''}`,
            x1: x(mark.t).toFixed(1), x2: x(mark.t).toFixed(1), y1: 0, y2: HIGH,
        }, [buildSvg('title', {}, [markWords(mark)])])),
        ...series.map((each, i) => buildSvg('path', {
            class: `rs-line rs-layer-${each.layer} rs-dash-${dash[i]}`, d: pathOf(each.points, at, x, y),
        })),
    ]);
    return buildElement('figure', { className: 'rs-graph', data: { figure } }, [
        buildElement('figcaption', {}, [buildElement('span', { text: title }),
                                        buildElement('span', { className: 'rs-top', text: `top ${highest.toLocaleString()}` })]),
        svg,
        buildElement('div', { className: 'rs-axis', attrs: { 'aria-hidden': 'true' } }, words.map(word => buildElement('span', { text: word }))),
    ]);
}

/** The legend: each writer, its swatch, what it is, its process and its first and last look; a layer of many in one line. */
function legend(series, dash, layers) {
    const items = [];
    for (const layer of LAYERS) {
        const mine = series.map((each, i) => [each, dash[i]]).filter(([each]) => each.layer === layer);
        if (!mine.length) continue;
        const swatch = (d) => buildSvg('svg', { class: 'rs-swatch', viewBox: '0 0 24 8', 'aria-hidden': 'true' }, [
            buildSvg('path', { class: `rs-line rs-layer-${layer} rs-dash-${d}`, d: 'M1 4H23' })]);
        if (mine.length > LEGEND_EACH) {
            items.push(buildElement('li', { data: { layer } }, [swatch(0), `${layers[layer]}: ${mine.length} writers, `
                + `${clock(Math.min(...mine.map(([each]) => each.first)))} to ${clock(Math.max(...mine.map(([each]) => each.last)))}`]));
            continue;
        }
        for (const [each, d] of mine) {
            const who = `${layers[layer]}: ${each.what || each.source}${each.what && each.source !== each.what ? ` (${each.source})` : ''}`;
            const process = each.pid === null || each.pid === undefined ? '' : `, process ${each.pid}`;
            const thinned = each.every > 1 ? `, the most of each ${each.every}` : '';
            items.push(buildElement('li', { data: { layer, pid: each.pid ?? '' } }, [swatch(d),
                `${who}${process}: ${clock(each.first)} to ${clock(each.last)}, ${each.samples.toLocaleString()} looks${thinned}`]));
        }
    }
    return buildElement('ul', { className: 'rs-legend' }, items);
}

function markList(marks, layers) {
    if (!marks.length) return none('Nothing was marked: no ceiling stopped anything, no port TagPup did not bind, and no Tcpip port exhaustion.');
    const newest = [...marks].reverse();
    return buildElement('ul', { className: 'rs-marks' }, [
        ...newest.slice(0, MARKS_LISTED).map(mark => buildElement('li', {
            className: `rs-marked rs-marked-${mark.kind}`, data: { kind: mark.kind, key: mark.key },
        }, [
            badge(mark.words, mark.dismissed ? 'quiet' : 'bad'),
            buildElement('span', { className: 'detail', text: `${mark.at}, ${layers[mark.layer] || mark.layer}` }),
            buildElement('span', { text: mark.said || mark.subject }),
            mark.dismissed ? buildElement('span', { className: 'detail', text: 'dismissed' }) : null,
        ])),
        newest.length > MARKS_LISTED ? buildElement('li', { className: 'detail', text: `and ${newest.length - MARKS_LISTED} older` }) : null,
    ]);
}

/** A number of a resource with its unit, or that no look read it (never 0). */
function amount(value, unit) {
    if (value === null || value === undefined) return 'not read';
    return `${Math.round(value).toLocaleString()}${unit ? ` ${unit}` : ''}`;
}

/** How much of `most` is used, as a bar; none for a resource not read. */
function meter(value, most, stands = '') {
    if (value === null || !most) return null;
    return buildElement('meter', { className: `meter${stands ? ' near' : ''}`,
                                   attrs: { min: 0, max: most, value: Math.min(value, most), 'aria-hidden': 'true' } });
}

const stood = limit => (limit.stands ? badge(limit.stands, 'bad') : null);

/** A tile a resource the reply marks as one: what is used of it now, and its ceiling. */
function tile(limit) {
    const { ceiling } = limit.layers.prod;
    return buildElement('div', { className: 'tile', data: { limit: limit.limit } }, [
        buildElement('span', { className: 'tile-name', text: limit.words }),
        buildElement('span', { className: 'tile-value' }, [amount(limit.now, limit.unit),
            buildElement('small', { text: ` ceiling ${amount(ceiling, limit.unit)}` })]),
        meter(limit.now, ceiling, limit.stands), stood(limit)]);
}

/** The card's memory as the server's newest look found it, and who has its turn as this answer was asked. */
function cardFacts({ used_mb: used, total_mb: total }, turn) {
    const gb = mb => (mb / 1024).toFixed(1);
    return [
        buildElement('span', { className: 'tile-value' }, used === null ? ['not read'] : [gb(used),
            buildElement('small', { text: total === null ? ' GB' : ` of ${gb(total)} GB` })]),
        meter(used, total), buildElement('span', { className: 'detail', id: 'card-turn', text: turn })];
}

/** A limit's ceiling: one number where every layer has the same, else each layer's. */
function ceilingOf(limit, layers) {
    const held = LAYERS.filter(layer => limit.layers[layer]).map(layer => ({ layer, ...limit.layers[layer] }));
    const said = ({ ceiling, from }) => buildElement('span', { className: from === 'file' ? 'rs-from-file' : '' },
        [amount(ceiling, limit.unit), from === 'file' ? ' from the file' : '']);
    const same = held.length === LAYERS.length && new Set(held.map(each => `${each.ceiling} ${each.from}`)).size === 1;
    return same ? [said(held[0])] : held.map(each => buildElement('div', {}, [`${layers[each.layer]}: `, said(each)]));
}

/** The limits in force: what is watched, what the server uses of it now, its ceiling and when it warns; and where the
 *  file that changes them is. */
function limits({ ceilings, layers }) {
    const rows = ceilings.limits.map(each => buildElement('tr', { data: { limit: each.limit } }, [
        cell('What is watched', `${each.words} `, buildElement('code', { className: 'detail', text: each.limit })),
        cell('Now', each.layers.prod ? amount(each.now, each.unit) : '-', ' ', stood(each)),
        cell('Ceiling', ...ceilingOf(each, layers)),
        cell('When it warns', each.warns),
    ]));
    return [
        buildElement('h3', { text: 'Limits in force' }),
        buildElement('p', { className: 'about' }, [
            'Change any of them by its name in ', buildElement('code', { className: 'path', text: ceilings.file }),
            ', as {"tcp_held": 3000, "seconds": {"test": 900}}: it holds from the next check, with no restart.']),
        ...ceilings.ignored.map(sentence => buildElement('p', { className: 'error', text: sentence })),
        rowsTable(['What is watched', 'Now', 'Ceiling', 'When it warns'], rows),
    ];
}

/** The axis's words: each day from the first to now. */
function axisWords(from, days) {
    const words = [];
    for (let day = 0; day < days; day += 1) {
        words.push(new Date((from + day * 86400) * 1000).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' }));
    }
    return [...words, 'now'];
}

/** Show what state.resources holds: the tiles and the limits, then the graphs of the layer chosen. */
export function renderResources() {
    const data = state.resources;
    if (!data) return;
    document.getElementById('resources-looked').textContent = data.looked === null
        ? "This PC's server has written no look at what it uses in these days."
        : `As this PC's server found them at ${clock(data.looked)}; it looks once a minute.`;
    fill(document.getElementById('resources-card'), ...cardFacts(data.card, data.turn));
    fill(document.getElementById('resources-tiles'), ...data.ceilings.limits.filter(each => each.tile).map(tile));
    fill(document.getElementById('resources-limits'), ...limits(data));
    renderGraphs(data);
}

/** The graphs and the marks, for the layer chosen: drawn again only when they change. */
function renderGraphs(data) {
    const drawn = JSON.stringify([state.resourcesLayer, { ...data, now: 0, turn: '' }]);   // the moment alone is no change
    if (drawn === state.resourcesDrawn) return;
    state.resourcesDrawn = drawn;
    const shown = (each) => state.resourcesLayer === 'all' || each.layer === state.resourcesLayer;
    const series = data.series.filter(shown);
    const marks = data.marks.filter(shown);
    const from = data.now - data.days * 86400;
    const x = t => ((t - from) / (data.days * 86400)) * WIDE;
    const parts = [];
    sayLayers(data, !!data.failed || (!data.series.length && !data.marks.length));
    if (data.failed) parts.push(buildElement('p', { className: 'error', text: data.failed }));
    if (data.cut) parts.push(buildElement('p', { className: 'error', text: 'The records reached the 64 MB the page reads: the oldest are left out.' }));
    if (!data.failed && !data.series.length && !data.marks.length) {
        parts.push(none(`No resource records in the last ${data.days} days. The server writes one a minute while it runs, and each `
            + `test run and sweep writes its own, in ${data.folder}.`));
    } else if (!data.failed) {
        const dash = dashes(series);
        const words = axisWords(from, data.days);
        parts.push(series.length ? legend(series, dash, data.layers)
            : none(`No ${data.layers[state.resourcesLayer]} records in the last ${data.days} days.`));
        if (series.length) {
            parts.push(buildElement('div', { className: 'rs-graphs' },
                data.figures.map((figure, i) => graph(figure, i + 1, series, dash, marks, x, words))));
        }
        parts.push(buildElement('h3', { text: 'Marked on the time line' }), markList(marks, data.layers));
    }
    fill(document.getElementById('resources-body'), ...parts);
}
