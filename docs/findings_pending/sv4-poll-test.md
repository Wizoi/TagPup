# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 sv4-poll-test (GitHub run 52839560706) | wrong: tests/test_the_admin_sees_the_storage_section_in_a_browser.py, test_a_look_again_with_no_answer_is_asked_again_by_the_poll timed out on the runner waiting for the "server did not answer" sentence (in the pool; alone it passed or failed by timing). The test dropped only the requests with a query (Look again), so the tab's answered poll cleared the sentence within one poll interval. A test only: the page behaves as designed. The old test failed 6 of 6 with a 100 ms poll and 2 of 6 begun under CPU load (the two that ran while the load did). Now every storage request is dropped while the server is meant to be silent, the poll's unanswered ask is waited for with the sentence still shown, and only then are requests answered. | fixed: 79d6ea776 |
| B-2 | 2026-12-30 sv4-poll-test (GitHub runs 52799006744, 52829665814, 52839560706) | low: Integration's; tests/test_the_server_switches_to_a_staged_release.py, test_main_returns_start_new_once_it_has_switched is flaky on GitHub's runner: in each of the three runs it failed in the pool with a KeyboardInterrupt while waitress was starting its threads (tagpup_web.main, web.serve, create_server, set_thread_count) and passed when run alone. No row tracked it. user action: none, a test only. | open |
