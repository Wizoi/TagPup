// Scheduled jobs: each recurring job, why it is scheduled, and for each library its last
// run -- when, how long, how it ended, what it changed, why it failed -- and when it is due;
// Run now, asked first; its last runs unfolded; a failed last run flagged until a later one
// is done (/api/activity/jobs, POST /api/activity/jobs/run). Needs you is drawn from the same answer (needs.js), its
// Run it now this one's: the confirmation and the answer shown where the button was clicked (`where`: jobs or needs).
import { api } from './common/api.js';
import { buildElement } from './common/dom.js';
import { state } from './state.js';
import { ago, counts, duration } from './format.js';
import { badge, fill, none, outcomeKind } from './view.js';
import { runLinks } from './logs.js';
import { renderNeeds } from './needs.js';
import { foldLine } from './fold.js';
import { answerOf, askAgain } from './common/poll.js';
import { renderNow } from './now.js';

/** Read each job's runs, and show them; Now too: it says a library whose jobs could not be read, and what finished in
 *  it last (both of this answer). */
export function loadJobs() {
    return answerOf(api.site.json('/api/activity/jobs')).then(data => {
        if (!data || data.success === false) return data;
        state.jobs = data;
        renderJobs();
        renderNow();
        return data;
    });
}

function jobKey(job, library) {
    return `${job}|${library}`;
}

/**
 * Run now, once confirmed: the server answers once the run has started or been refused.
 * Once per click: while its POST is on its way, another for the same job and library sends
 * nothing, and the first answer is what is shown. The jobs and Now are read again by their
 * polls (askAgain): at once, or once the read in flight is answered, never a second beside it.
 */
export function runNow(job, library, where = 'jobs') {
    const key = jobKey(job, library);
    if (state.asking[key]) return Promise.resolve(null);
    state.asking[key] = true;
    state.confirming = null;
    state.ranNow = { job, library, where, text: 'Starting...', ok: true };
    renderJobs();
    const done = () => { delete state.asking[key]; };
    return api.site.json('/api/activity/jobs/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ job, library }),
    }).then(answer => {
        let text;
        if (answer && answer.started) text = `Started (run ${answer.run_id}).`;
        else if (answer && answer.started === null) text = `Asked: ${answer.why}.`;
        else text = (answer && (answer.error || answer.why)) || 'Could not start it.';
        done();
        state.ranNow = { job, library, where, text, ok: !!(answer && answer.success) };
        renderJobs();
        return askAgain('jobs', 'now').then(() => answer);
    }).catch(err => {
        done();
        state.ranNow = { job, library, where, text: `Could not start it: ${err.message || err}`, ok: false };
        renderJobs();
        return null;
    });
}

/** Whether `said` (state.confirming or state.ranNow) is of this job and library, where its button is. */
function here(said, job, library, where) {
    return !!said && said.job === job && said.library === library && said.where === where;
}

function runNowControls(job, library, where = 'jobs') {
    if (here(state.confirming, job.name, library, where)) {
        const yes = buildElement('button', { className: 'btn btn-danger confirm-run', text: 'Run',
                                             attrs: { type: 'button' } });
        const no = buildElement('button', { className: 'btn cancel-run', text: 'Cancel', attrs: { type: 'button' } });
        yes.addEventListener('click', () => runNow(job.name, library, where));
        no.addEventListener('click', () => {
            state.confirming = null;
            renderJobs();
        });
        return buildElement('span', { className: 'confirm' }, [
            buildElement('span', { text: `Run ${job.name} for ${library} now?` }), yes, no]);
    }
    const button = buildElement('button', {
        className: 'btn run-now', text: where === 'needs' ? 'Run it now' : 'Run now',
        attrs: { type: 'button', disabled: !state.jobs.runs_jobs || job.running || !!state.asking[jobKey(job.name, library)] },
        title: state.jobs.runs_jobs ? `Run ${job.name} for ${library} now, whether or not it is due`
            : 'This server runs no recurring jobs (one a test started, or TAGPUP_NO_JOBS is set)',
        data: { job: job.name, library },
    });
    button.addEventListener('click', () => {
        // A click that reaches a disabled button (one dispatched to it) asks nothing either.
        if (button.disabled || state.asking[jobKey(job.name, library)]) return;
        state.confirming = { job: job.name, library, where };
        renderJobs();
    });
    return button;
}

/** Run it now in Needs you, for the job `name` of `library`, and what it answered there. */
function controlsFor(name, library) {
    const listed = (state.jobs.libraries || []).find(each => each.name === library);
    const job = ((listed && listed.jobs) || []).find(each => each.name === name) || { name, running: false };
    const ran = here(state.ranNow, name, library, 'needs') ? state.ranNow : null;
    return [runNowControls(job, library, 'needs'),
            ran ? buildElement('span', { className: ran.ok ? 'said' : 'said bad', text: ran.text }) : null];
}

function runRow(run, library, job) {
    return buildElement('tr', { className: `run outcome-${run.outcome}` }, [
        buildElement('td', { text: run.started, title: ago(run.started) }),
        buildElement('td', { text: duration(run.seconds) }),
        buildElement('td', {}, [badge(run.outcome, outcomeKind(run.outcome))]),
        buildElement('td', { text: counts(run.changed) }),
        buildElement('td', { className: 'error', text: run.error || '' }),
        buildElement('td', {}, runLinks(run.run, run.logs, { title: `${job}, ${library}`, outcome: run.outcome })),
    ]);
}

function jobRow(job, library) {
    const last = job.runs && job.runs[0];
    const key = jobKey(job.name, library);
    const unfolded = !!state.unfolded[key];
    const fold = buildElement('button', {
        className: 'link fold', text: unfolded ? 'Hide runs' : `Runs (${(job.runs || []).length})`,
        attrs: { type: 'button', 'aria-expanded': unfolded ? 'true' : 'false', disabled: !(job.runs || []).length },
    });
    fold.addEventListener('click', () => {
        state.unfolded[key] = !unfolded;
        renderJobs();
    });
    const ran = here(state.ranNow, job.name, library, 'jobs') ? state.ranNow : null;
    const rows = [buildElement('tr', { className: job.failing ? 'job failing' : 'job', data: { job: job.name, library } }, [
        buildElement('td', { className: 'library', text: library }),
        buildElement('td', {}, [
            last ? badge(last.outcome, outcomeKind(last.outcome)) : badge('never run', 'quiet'),
            job.failing ? badge('failed last time', 'bad') : null,
        ]),
        buildElement('td', { text: last ? ago(last.started) : '', title: last ? last.started : '' }),
        buildElement('td', { text: last ? duration(last.seconds) : '' }),
        buildElement('td', { text: last ? counts(last.changed) : '' }),
        buildElement('td', { className: 'error', text: last && last.error ? last.error : '' }),
        buildElement('td', { text: job.running ? 'running now' : ago(job.next_due), title: job.next_due || '' }),
        buildElement('td', { className: 'actions' }, [
            runNowControls(job, library),
            ran ? buildElement('span', { className: ran.ok ? 'said' : 'said bad', text: ran.text }) : null,
            fold,
            ...(last ? runLinks(last.run, last.logs, { title: `${job.name}, ${library}`, outcome: last.outcome }) : []),
        ]),
    ])];
    if (unfolded) {
        rows.push(buildElement('tr', { className: 'runs' }, [buildElement('td', { attrs: { colspan: 8 } }, [
            buildElement('table', { className: 'runs-table' }, [buildElement('tbody', {},
                (job.runs || []).map(run => runRow(run, library, job.name)))]),
        ])]));
    }
    return rows;
}

/** Show what state.jobs holds: a table for each job, a row for each library. */
export function renderJobs() {
    const data = state.jobs;
    if (!data) return;
    const byJob = new Map();
    for (const library of data.libraries || []) {
        for (const job of library.jobs || []) {
            if (!byJob.has(job.name)) byJob.set(job.name, { job, rows: [] });
            byJob.get(job.name).rows.push(...jobRow(job, library.name));
        }
    }
    const blocks = [];
    if (!data.runs_jobs) {
        blocks.push(none('This server runs no recurring jobs (one a test started, or TAGPUP_NO_JOBS is set). What is shown is what ran.'));
    }
    for (const [name, { job, rows }] of byJob) {
        blocks.push(buildElement('div', { className: 'card job-card', data: { job: name } }, [
            buildElement('h3', {}, [
                buildElement('span', { text: name }),
                badge(job.reason, 'quiet'),
                buildElement('small', { text: job.period }),
            ]),
            buildElement('p', { className: 'about', text: job.about || '' }),
            buildElement('div', { className: 'table-wrap' }, [buildElement('table', { className: 'jobs-table' }, [
                buildElement('thead', {}, [buildElement('tr', {}, ['Library', 'Last run', 'When', 'Took', 'Changed',
                                                                    'Error', 'Next', ''].map(text => buildElement('th', { text })))]),
                buildElement('tbody', {}, rows),
            ])]),
        ]));
    }
    fill(document.getElementById('jobs-body'), ...(blocks.length ? blocks : [none('No recurring jobs.')]));
    foldLine('jobs', foldedJobs(data));
    renderNeeds(data, controlsFor);
}

/** Scheduled jobs folded: the next run due, and how many failed last time. */
function foldedJobs(data) {
    const jobs = (data.libraries || []).flatMap(library => library.jobs || []);
    if (!jobs.length) return 'No recurring jobs.';
    const running = jobs.filter(job => job.running).length;
    const due = jobs.filter(job => !job.running && job.next_due).map(job => job.next_due).sort()[0];
    const failing = jobs.filter(job => job.failing).length;
    return [running ? `${running} running` : null,
            due ? `next due ${ago(due)} (${due})` : 'none due',
            failing ? `${failing} failed last time` : 'none failing'].filter(Boolean).join('; ');
}
