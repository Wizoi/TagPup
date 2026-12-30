// Resources: what TagPup used of this PC over the last days, every layer's records (GET /api/activity/resources,
// tagpup.services.resource_health.graphs): tiles -- the graphics card, with who has its turn and Unload models now
// (server.js), and the resources the reply marks as tiles -- as the server's newest look found them; every limit in
// force, what is used of it now and when it warns, with the path of the file that changes them; then, for the layer
// chosen, a graph a figure -- a line a writer, numbers up its side, the red line of its ceiling and the yellow one where
// it warns, and in words the most of the week and how that stands -- with the events that warn as ticks under the time
// axis, and listed. What each is called, its unit, its ceiling, when it warns and how it stands are the reply's: no copy
// here. Between the limits and the graphs, Storage (storage.js): asked at the tab's first showing and at Look again, on
// its poll only while it has no whole answer. Asked while its tab is shown, on the slow poll
// (main.js): the server down-samples a series (at most 2,000 points), the page draws what it is given. Inline SVG
// through common/dom.js, no chart library; colours are the theme's, by class (style.css).
import { api } from './common/api.js';
import { buildElement, buildSvg } from './common/dom.js';
import { answerOf } from './common/poll.js';
import { state } from './state.js';
import { clock } from './format.js';
import { askStorage, wireStorage } from './storage.js';
import { badge, cell, fill, none, rowsTable } from './view.js';

/** How many days the section reads (the most the records are kept). */
const DAYS = 7;

/** The layers in the order the section shows them, the server's first (the reply's `layers` words them). */
const LAYERS = ['prod', 'test', 'dev'];

/** A layer's series beyond this many are one line of the legend (a week of test runs). */
const LEGEND_EACH = 4;

/** The marks listed under the graphs, newest first; the rest counted. */
const MARKS_LISTED = 20;

/** The drawing's size, in its own units: stretched to the width it is given (its lines keep their width). A unit of its
 *  height is a pixel (style.css, .rs-plot), so the labels beside it are placed in the same ones. */
const WIDE = 600;
const HIGH = 130;

/** What is left clear at the drawing's top and bottom, how far apart two labels of the axis are at least, the height of
 *  the events' strip, and how near its ends a tick comes (whole, at the week's first and last minute). */
const EDGE = 4;
const APART = 14;
const STRIP = 12;
const TICK_IN = 2;

/** How far past the highest thing shown the axis reaches. */
const ROOM = 1.1;

/** Read the records, and show them; Storage beside them, while it has no whole answer (its own request, which the
 *  server may hold up to 10 s while a walk is under way: the records' answer never waits on it). */
export function loadResources() {
    askStorage();
    return answerOf(api.site.json(`/api/activity/resources?days=${DAYS}`)).then(data => {
        if (!data || data.success === false) return data;
        state.resources = data;
        renderResources();
        return data;
    });
}

/** A layer chosen, or how far up the graphs reach, draws again from what was read. */
export function wireResources() {
    const choose = (group, chosen) => {
        for (const button of document.querySelectorAll(`#${group} button`)) {
            button.addEventListener('click', () => {
                chosen(button);
                renderResources();
            });
        }
    };
    choose('resources-layers', button => { state.resourcesLayer = button.dataset.layer; });
    choose('resources-reach', button => { state.resourcesReach = button.dataset.reach; });
    wireStorage();
}

/** The choice of how far up every graph reaches (index.html's buttons, kept as the graphs redraw). */
function sayReach(hidden) {
    const group = document.getElementById('resources-reach');
    group.hidden = hidden;
    for (const button of group.querySelectorAll('button')) {
        button.setAttribute('aria-pressed', String(button.dataset.reach === state.resourcesReach));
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

/** The numbers of an axis from 0 to `highest`: steps of 1, 2 or 5 times a power of ten, no more than five of them; never
 *  a fraction of a count, and of the card's memory (`mb` a unit) no less than the one decimal it is said with. */
function ticksTo(highest, card) {
    const one = card ? 1024 : 1;
    const least = Math.max(highest / one / 5, card ? 0.1 : 1);
    const power = 10 ** Math.floor(Math.log10(least) + 1e-9);
    const step = [1, 2, 5, 10].map(times => times * power).find(each => each >= least - 1e-9) * one;
    return Array.from({ length: Math.floor(highest / step + 1e-9) + 1 }, (_, i) => i * step);
}

/** Labels ({y}) moved apart until none covers another, in their order down the axis. */
function apart(labels) {
    const placed = [...labels].sort((a, b) => a.y - b.y);
    placed.forEach((each, i) => { if (i) each.y = Math.max(each.y, placed[i - 1].y + APART); });
    placed.reduceRight((lowest, each) => {
        each.y = Math.min(each.y, lowest);
        return each.y - APART;
    }, HIGH - EDGE);
    return placed;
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

/** The lines of a graph's limit for the layers shown: its ceiling, and where it warns; a line a value, with the layers
 *  it is the value of. */
function linesOf(limit, layer) {
    const lines = [];
    for (const each of LAYERS.filter(one => limit?.layers[one] && (layer === 'all' || one === layer))) {
        const { ceiling, warns_at: warnsAt } = limit.layers[each];
        for (const [kind, words, value] of [['ceiling', 'ceiling', ceiling], ['warns', 'warns at', warnsAt]]) {
            if (value === null) continue;
            const same = lines.find(line => line.kind === kind && line.value === value);
            if (same) same.layers.push(each);
            else lines.push({ kind, words, value, layers: [each] });
        }
    }
    return lines;
}

/** The answer in words: the most of the days, of what, and how that stands; whose, where another layer shown has a
 *  ceiling of its own or read more. */
function mostSaid(peak, others, apiece, size, say, layers) {
    if (peak.most === null) return 'not read';
    const whose = apiece || others.some(each => each.most > peak.most) ? `${layers[peak.layer]}: most` : 'Most';
    if (peak.ceiling !== null) return `${whose} ${say(peak.most)} of ${say(peak.ceiling)}: ${peak.said}`;
    return size === null ? `${whose} ${say(peak.most)}, no ceiling` : `${whose} ${gb(peak.most)} of ${say(size)}`;
}

/** The events as ticks in a strip of their own under the time axis, each saying its words; a dismissed one shorter. */
function strip(marks, x) {
    return buildSvg('svg', { class: 'rs-strip', viewBox: `0 0 ${WIDE} ${STRIP}`, preserveAspectRatio: 'none', 'aria-hidden': 'true' },
        marks.map(mark => {
            const at = Math.min(WIDE - TICK_IN, Math.max(TICK_IN, x(mark.t))).toFixed(1);
            return buildSvg('line', { class: `rs-mark rs-mark-${mark.kind}${mark.dismissed ? ' rs-dismissed' : ''}`,
                                      x1: at, x2: at, y1: mark.dismissed ? STRIP / 2 : 0, y2: STRIP },
                            [buildSvg('title', {}, [markWords(mark)])]);
        }));
}

/** One figure's graph; with it, what every graph of this drawing shares (renderGraphs). */
function graph(figure, at, { series, dash, marks, x, words, layer, reach, limits: held, layers }) {
    const { words: title, unit, size } = figure;
    const card = figure.figure === 'card_mb';
    const say = value => (card ? `${gb(value)} GB` : amount(value, unit));
    const peak = figure.peaks[layer];
    const others = layer === 'all' ? Object.values(figure.peaks) : [];
    const lines = linesOf(held.find(each => each.limit === figure.limit), layer);
    const apiece = lines.filter(line => line.kind === 'ceiling').length > 1;
    const said = mostSaid(peak, others, apiece, size, say, layers);

    const read = [peak, ...others].map(each => each.most).filter(most => most !== null);
    const most = Math.max(...read, 0);
    const least = 1;   // an axis reaches 1 at least (a card's MB or a count): a figure read only as 0 still has a scale
    let highest = Math.max(most, least) * ROOM;
    if (reach === 'ceiling' || !read.length) {
        highest = size !== null && size >= most ? size : Math.max(most, least, ...lines.map(line => line.value)) * ROOM;
    }
    const y = value => HIGH - EDGE - (value / highest) * (HIGH - 2 * EDGE);
    const inView = lines.filter(line => line.value <= highest);
    const ticks = ticksTo(highest, card);
    const named = apart([...inView.map(line => ({ y: y(line.value), kind: line.kind, text: `${line.words} ${say(line.value)}` })),
                         ...(size !== null && size <= highest ? [{ y: y(size), kind: 'size', text: say(size) }] : [])]);
    const labels = [...named, ...ticks.map(tick => ({ y: y(tick), kind: 'tick', text: say(tick) }))
        .filter(tick => named.every(each => Math.abs(each.y - tick.y) >= APART))];

    return buildElement('figure', { className: 'rs-graph', data: { figure: figure.figure } }, [
        buildElement('figcaption', {}, [buildElement('span', { text: title }),
                                        buildElement('span', { className: `rs-said rs-said-${peak.stands || 'none'}`, text: said })]),
        apiece ? buildElement('ul', { className: 'rs-key' }, lines.map(line => buildElement('li', {}, [
            buildSvg('svg', { class: 'rs-swatch', viewBox: '0 0 24 8', 'aria-hidden': 'true' }, [
                buildSvg('path', { class: `rs-limit rs-limit-${line.kind}`, d: 'M1 4H23' })]),
            `${line.words} ${say(line.value)}: ${line.layers.map(each => layers[each]).join(', ')}`]))) : null,
        buildElement('div', { className: 'rs-plot' }, [
            buildElement('div', { className: 'rs-numbers', attrs: { 'aria-hidden': 'true' } }, labels.map(label =>
                buildElement('span', { className: `rs-label rs-label-${label.kind}`, style: `top: ${label.y.toFixed(1)}px`, text: label.text }))),
            buildSvg('svg', { class: 'rs-drawing', viewBox: `0 0 ${WIDE} ${HIGH}`, preserveAspectRatio: 'none', role: 'img',
                              'aria-label': `${title}, the last ${DAYS} days: ${said}` }, [
                buildSvg('path', { class: 'rs-grid', d: ticks.map(tick => `M0 ${y(tick).toFixed(1)}H${WIDE}`).join('') }),
                ...inView.map(line => buildSvg('path', { class: `rs-limit rs-limit-${line.kind}`, d: `M0 ${y(line.value).toFixed(1)}H${WIDE}` })),
                ...series.map((each, i) => buildSvg('path', {
                    class: `rs-line rs-layer-${each.layer} rs-dash-${dash[i]}`, d: pathOf(each.points, at, x, y),
                })),
            ]),
            buildElement('div', { className: 'rs-axis', attrs: { 'aria-hidden': 'true' } }, words.map(word => buildElement('span', { text: word }))),
            marks.length ? buildElement('span', { className: 'rs-events', text: 'events', attrs: { 'aria-hidden': 'true' } }) : null,
            marks.length ? strip(marks, x) : null,
        ]),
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

/** The card's memory, MiB, in GB: the tile's, and its graph's. */
const gb = mb => (mb / 1024).toFixed(1);

/** The card's memory as the server's newest look found it, and who has its turn as this answer was asked. */
function cardFacts({ used_mb: used, total_mb: total }, turn) {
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
    document.getElementById('resources-looked').textContent = data.looked_said;
    fill(document.getElementById('resources-card'), ...cardFacts(data.card, data.turn));
    fill(document.getElementById('resources-tiles'), ...data.ceilings.limits.filter(each => each.tile).map(tile));
    fill(document.getElementById('resources-limits'), ...limits(data));
    renderGraphs(data);
}

/** The graphs and the marks, for the layer and the reach chosen: drawn again only when they change. */
function renderGraphs(data) {
    const drawn = JSON.stringify([state.resourcesLayer, state.resourcesReach, { ...data, now: 0, turn: '' }]);   // the moment alone is no change
    if (drawn === state.resourcesDrawn) return;
    state.resourcesDrawn = drawn;
    const shown = (each) => state.resourcesLayer === 'all' || each.layer === state.resourcesLayer;
    const series = data.series.filter(shown);
    const marks = data.marks.filter(shown);
    const from = data.now - data.days * 86400;
    const x = t => ((t - from) / (data.days * 86400)) * WIDE;
    const parts = [];
    const nothing = !!data.failed || (!data.series.length && !data.marks.length);
    sayLayers(data, nothing);
    sayReach(nothing);
    if (data.failed) parts.push(buildElement('p', { className: 'error', text: data.failed }));
    if (data.cut) parts.push(buildElement('p', { className: 'error', text: 'The records reached the 64 MB the page reads: the oldest are left out.' }));
    if (!data.failed && !data.series.length && !data.marks.length) {
        parts.push(none(`No resource records in the last ${data.days} days. The server writes one a minute while it runs, and each `
            + `test run and sweep writes its own, in ${data.folder}.`));
    } else if (!data.failed) {
        const dash = dashes(series);
        const all = { series, dash, marks, x, words: axisWords(from, data.days), layer: state.resourcesLayer,
                      reach: state.resourcesReach, limits: data.ceilings.limits, layers: data.layers };
        parts.push(series.length ? legend(series, dash, data.layers)
            : none(`No ${data.layers[state.resourcesLayer]} records in the last ${data.days} days.`));
        if (series.length) {
            parts.push(buildElement('div', { className: 'rs-graphs' },
                data.figures.map((figure, i) => graph(figure, i + 1, all))));
        }
        parts.push(buildElement('h3', { text: 'Marked on the time line' }), markList(marks, data.layers));
    }
    fill(document.getElementById('resources-body'), ...parts);
}
