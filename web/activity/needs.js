// Needs you: each failure that asks the owner to act, as the server words it (/api/activity/jobs, `needs_you`: groups
// of a kind, {kind, means, items}). A block an item: what happened, what it means (its kind's), what to do and how often;
// Run it now only where the server says the job has it (`run_now`), asked first as Scheduled jobs asks (jobs.js gives
// the control). Drawn again only when what it shows changes: a poll that reads the same leaves the page alone.
// The last group, `resources`, is this PC's resource warnings (tagpup.services.resource_health): a layer in place of a
// library, and Dismiss (POST /api/activity/resources/dismiss) in place of Run it now; one click a warning, and the jobs
// asked again, so a second tab's Dismiss of it is only the server's no-op.
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { askAgain } from './common/poll.js';
import { state } from './state.js';
import { badge, fill, none } from './view.js';

/** The group of the resource warnings (tagpup.services.activity.RESOURCES). */
const RESOURCES = 'resources';

/** "once, at <last>" or "3 times since <since>, the last at <last>". */
function howOften(item) {
    return item.count > 1 ? `${item.count} times since ${item.since}, the last at ${item.last}` : `once, at ${item.last}`;
}

function fact(label, ...value) {
    return [buildElement('dt', { text: label }), buildElement('dd', {}, value)];
}

function block(group, item, controls) {
    return buildElement('article', { className: `card need need-${group.kind}`,
                                     data: { kind: group.kind, library: item.library, job: item.job } }, [
        buildElement('h3', {}, [
            buildElement('span', { text: `${item.library}: ${item.job}` }),
            badge(group.kind, 'bad'),
        ]),
        buildElement('dl', { className: 'need-facts' }, [
            ...fact('What happened', buildElement('span', { text: item.sentence })),
            ...fact('What it means', buildElement('span', { text: group.means })),
            ...fact('What to do', buildElement('span', { text: item.next_step }),
                    ...(item.run_now ? controls(item.job, item.library) : [])),
            ...fact('How often', buildElement('span', { text: howOften(item) })),
        ]),
    ]);
}

/** Dismiss the resource warning `key`: once a click, its button disabled until the jobs are read again. */
function dismiss(key) {
    if (state.dismissing[key]) return Promise.resolve(null);
    state.dismissing[key] = true;
    state.dismissFailed = null;
    renderNeeds(state.jobs, state.needsControls);
    return api.site.json('/api/activity/resources/dismiss', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key }),
    }).then(answer => {
        if (!answer || answer.success === false) state.dismissFailed = { key, text: (answer && answer.error) || 'Could not dismiss it.' };
    }, err => {
        state.dismissFailed = { key, text: `Could not dismiss it: ${err.message || err}` };
    }).then(() => askAgain('jobs')).then(() => {
        delete state.dismissing[key];
        renderNeeds(state.jobs, state.needsControls);
    });
}

function warningBlock(group, item) {
    const button = buildElement('button', { className: 'btn btn-secondary btn-sm', text: 'Dismiss',
                                            attrs: { type: 'button', disabled: !!state.dismissing[item.key] } });
    button.addEventListener('click', () => dismiss(item.key));
    const failed = state.dismissFailed && state.dismissFailed.key === item.key ? state.dismissFailed.text : '';
    return buildElement('article', { className: `card need need-${RESOURCES}`, data: { kind: RESOURCES, key: item.key } }, [
        buildElement('h3', {}, [
            buildElement('span', { text: `${item.layer_said}: ${item.subject}` }),
            badge(item.kind, 'bad'),
        ]),
        buildElement('dl', { className: 'need-facts' }, [
            ...fact('What happened', buildElement('span', { text: item.sentence })),
            ...fact('What it means', buildElement('span', { text: group.means })),
            ...fact('What to do', buildElement('span', { text: item.next_step }), button,
                    ...(failed ? [buildElement('span', { text: failed })] : [])),
            ...fact('How often', buildElement('span', { text: howOften(item) })),
        ]),
    ]);
}

function unreadBlock(group) {
    return buildElement('article', { className: `card need need-${RESOURCES}`, data: { kind: RESOURCES } }, [
        buildElement('h3', {}, [buildElement('span', { text: 'Resource warnings' }), badge('unread', 'bad')]),
        buildElement('p', { text: group.failed }),
    ]);
}

function blocksOf(group, controls) {
    if (group.kind !== RESOURCES) return (group.items || []).map(item => block(group, item, controls));
    return [...(group.failed ? [unreadBlock(group)] : []), ...(group.items || []).map(item => warningBlock(group, item))];
}

/** Show the Needs you of `data` (the jobs' answer); `controls(job, library)` gives Run it now and what it answered. */
export function renderNeeds(data, controls) {
    state.needsControls = controls;
    const groups = (data && data.needs_you) || [];
    const drawn = JSON.stringify([groups, state.confirming, state.ranNow, state.asking, state.dismissing, state.dismissFailed]);
    if (drawn === state.needsDrawn) return;
    state.needsDrawn = drawn;
    const blocks = groups.flatMap(group => blocksOf(group, controls));
    fill(document.getElementById('needs-body'), ...(blocks.length ? blocks : [none('Nothing needs you.')]));
}
