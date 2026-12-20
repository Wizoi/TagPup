// Resources: what TagPup used of this PC over the last days, every layer's records (GET /api/activity/resources,
// tagpup.services.resource_health.graphs): a line a writer for each figure -- TCP held, TIME_WAIT, UDP, the ports
// listened on, children, handles, the card's memory -- with the events that warn marked on the time axis (a ceiling's
// kill, a port the server did not bind, a Tcpip port exhaustion), a filter by layer, and the limits in force with the
// path of the file that changes them. Folded until opened, and asked only while open, on the slow poll (main.js): the
// server down-samples a series (at most 2,000 points), the page draws what it is given. Inline SVG through
// common/dom.js, no chart library; colours are the theme's, by class (style.css).
import { api } from './common/api.js';
import { buildElement, buildSvg } from './common/dom.js';
import { answerOf, askAgain } from './common/poll.js';
import { state } from './state.js';
import { clock } from './format.js';
import { foldLine, unfolded } from './fold.js';
import { badge, fill, none } from './view.js';

/** How many days the section reads (the most the records are kept). */
const DAYS = 7;

/** Each figure of a point (the reply's `figures`, in its order) as the section titles its graph. */
const TITLES = {
    tcp: 'TCP sockets held (every state but TIME_WAIT)',
    time_wait: 'TIME_WAIT on its ports',
    udp: 'UDP endpoints',
    listening: 'Ports listened on',
    children: 'Child processes',
    handles: 'Handles (its busiest process)',
    card_mb: 'Graphics card memory in use (MiB, the whole card)',
};

/** What a mark is, in words: the kinds the reply marks (resource_health.WARNED's events). */
const MARKED = {
    exhaustion: 'Windows ran out of ports',
    kill: 'Stopped at a ceiling',
    port: 'A port it did not bind',
    leak: 'A test left a process',
    child: 'A child not started by TagPup',
};

/** The layers in the order the section shows them, the server's first (the reply's `layers` words them). */
const LAYERS = ['prod', 'test', 'dev'];

/** A layer's series beyond this many are one line of the legend (a week of test runs). */
const LEGEND_EACH = 4;

/** The marks listed under the graphs, newest first; the rest counted. */
const MARKS_LISTED = 20;

/** The drawing's size, in its own units: stretched to the width it is given (its lines keep their width). */
const WIDE = 600;
const HIGH = 120;

/** Read the records, while the section is open. */
export function loadResources() {
    if (!unfolded('resources')) return Promise.resolve(null);
    return answerOf(api.site.json(`/api/activity/resources?days=${DAYS}`)).then(data => {
        if (!data || data.success === false) return data;
        state.resources = data;
        renderResources();
        return data;
    });
}

/** Opening the section asks at once -- not when it opens with the page, which its poll's first ask answers; a layer
 *  chosen draws again from what was read. */
export function wireResources() {
    const fold = document.querySelector('details.fold[data-fold="resources"]');
    let shut = !fold.open;
    fold.addEventListener('toggle', () => {
        if (fold.open && shut) askAgain('resources');
        shut = !fold.open;
    });
    for (const button of document.querySelectorAll('#resources-layers button')) {
        button.addEventListener('click', () => {
            state.resourcesLayer = button.dataset.layer;
            renderResources();
        });
    }
    foldLine('resources', `Opened, it graphs the last ${DAYS} days of what TagPup used of this PC.`);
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
    return `${mark.at} ${MARKED[mark.kind] || mark.kind}${mark.dismissed ? ' (dismissed)' : ''}: ${mark.said || mark.subject}`;
}

function graph(name, at, series, dash, marks, x, words) {
    const highest = top(series.flatMap(each => each.points.map(point => point[at]).filter(value => value !== null)));
    const y = value => HIGH - 2 - (value / highest) * (HIGH - 6);
    const svg = buildSvg('svg', { viewBox: `0 0 ${WIDE} ${HIGH}`, preserveAspectRatio: 'none', role: 'img',
                                  'aria-label': `${TITLES[name] || name}, the last ${DAYS} days: at most ${highest}` }, [
        buildSvg('path', { class: 'rs-grid', d: `M0 ${y(highest)}H${WIDE}M0 ${y(highest / 2)}H${WIDE}M0 ${y(0)}H${WIDE}` }),
        ...marks.map(mark => buildSvg('line', {
            class: `rs-mark rs-mark-${mark.kind}${mark.dismissed ? ' rs-dismissed' : ''}`,
            x1: x(mark.t).toFixed(1), x2: x(mark.t).toFixed(1), y1: 0, y2: HIGH,
        }, [buildSvg('title', {}, [markWords(mark)])])),
        ...series.map((each, i) => buildSvg('path', {
            class: `rs-line rs-layer-${each.layer} rs-dash-${dash[i]}`, d: pathOf(each.points, at, x, y),
        })),
    ]);
    return buildElement('figure', { className: 'rs-graph', data: { figure: name } }, [
        buildElement('figcaption', {}, [buildElement('span', { text: TITLES[name] || name }),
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
            badge(MARKED[mark.kind] || mark.kind, mark.dismissed ? 'quiet' : 'bad'),
            buildElement('span', { className: 'detail', text: `${mark.at}, ${layers[mark.layer] || mark.layer}` }),
            buildElement('span', { text: mark.said || mark.subject }),
            mark.dismissed ? buildElement('span', { className: 'detail', text: 'dismissed' }) : null,
        ])),
        newest.length > MARKS_LISTED ? buildElement('li', { className: 'detail', text: `and ${newest.length - MARKS_LISTED} older` }) : null,
    ]);
}

/** The limits in force, each layer's, the default or this PC's file's, and where that file is. */
function limits(ceilings, layers) {
    const order = LAYERS;
    const rows = ceilings.limits.map(each => buildElement('tr', { data: { limit: each.limit } }, [
        buildElement('td', {}, [buildElement('code', { text: each.limit }),
                                each.acts ? null : buildElement('span', { className: 'detail', text: ' warns only' })]),
        ...order.map(layer => {
            const held = each.layers[layer];
            if (!held) return buildElement('td', { className: 'detail', text: '-' });
            return buildElement('td', { className: held.from === 'file' ? 'rs-from-file' : '' }, [
                held.ceiling.toLocaleString(), held.from === 'file' ? buildElement('span', { className: 'detail', text: ' from the file' }) : null]);
        }),
    ]));
    return buildElement('div', { className: 'rs-limits' }, [
        buildElement('h3', { text: 'Limits in force' }),
        buildElement('p', { className: 'about' }, [
            'Change any of them by its name in ', buildElement('code', { className: 'path', text: ceilings.file }),
            ', as {"tcp_held": 3000, "seconds": {"test": 900}}: it holds from the next check, with no restart.']),
        ...ceilings.ignored.map(sentence => buildElement('p', { className: 'error', text: sentence })),
        buildElement('div', { className: 'table-wrap' }, [buildElement('table', {}, [
            buildElement('thead', {}, [buildElement('tr', {}, [buildElement('th', { text: 'Limit' }),
                                                               ...order.map(layer => buildElement('th', { text: layers[layer] }))])]),
            buildElement('tbody', {}, rows),
        ])]),
    ]);
}

/** The axis's words: each day from the first to now. */
function axisWords(from, days) {
    const words = [];
    for (let day = 0; day < days; day += 1) {
        words.push(new Date((from + day * 86400) * 1000).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' }));
    }
    return [...words, 'now'];
}

/** Show what state.resources holds, for the layer chosen. */
export function renderResources() {
    const data = state.resources;
    if (!data) return;
    const drawn = JSON.stringify([state.resourcesLayer, { ...data, now: 0 }]);   // the moment alone is no change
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
                data.figures.map((name, i) => graph(name, i + 1, series, dash, marks, x, words))));
        }
        parts.push(buildElement('h3', { text: 'Marked on the time line' }), markList(marks, data.layers));
    }
    parts.push(limits(data.ceilings, data.layers));
    fill(document.getElementById('resources-body'), ...parts);
    const unseen = data.marks.filter(mark => !mark.dismissed).length;
    foldLine('resources', data.failed ? data.failed
        : `${data.series.length} ${data.series.length === 1 ? 'writer' : 'writers'} over ${data.days} days; `
          + `${data.marks.length} marked${unseen ? `, ${unseen} not dismissed` : ''}.`);
}
