# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR4 | low: `web/activity/resources.js` said a `system_tcp_ephemeral` or `system_udp_ephemeral` limit "warns only", and nothing warns at one: `resource_watch.Watch` drops each limit that does not act (`one["acts"]`) before it writes a record, so only a Tcpip port exhaustion warns of the machine's ports. user action: opening Resources and reading the limits. | fixed: when each limit warns is the reply's (`resource_health.LIMITS`), these "Never by itself"; `tests/test_a_week_of_resource_records_on_the_status_page.py` fails on the old code (no such words in the reply) |
