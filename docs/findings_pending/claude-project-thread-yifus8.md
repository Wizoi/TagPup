# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-13 CI | wrong: a bulk edit of a source with excluded photos named one photo too many in its refusal once newest first became a view's order: an excluded photo past the window read for the limit was counted as selected ("52 are selected" for 51; tests/test_bulk_edits.py TheLimit, failing on GitHub since a500ca29). Two tests of the same file assumed oldest first (the pill's photo, the last photo's tags). | fixed: Bulk edits: a source's refusal counts an excluded photo past the window, and two tests follow newest first |
| B-2 | 2026-12-13 CI | low: tests/frontend/merge-budget.test.mjs timed out at 600 s on GitHub's runner: `git merge --continue` opened vi, no editor being set there (a session here sets GIT_EDITOR=true). user action: the nightly and every push run. | fixed: Guards: the merge budget's replays run git with the editor true, so merge --continue does not wait for vi on GitHub's runner |
| B-3 | 2026-12-13 CI | low: the processes' command lines were asked of PowerShell's Win32_Process, seconds a look and over 30 s on GitHub's loaded runner: test_tests_have_homes_of_their_own (EndingWhatATestStarted) never saw the process, and test_a_test_run_takes_its_turn_and_leaves_nothing deleted nothing (0, 2) and never saw the reaper. user action: the nightly and every push run; an install's check (python_command_lines) the same. | fixed: Processes: the command lines are read from each process, not asked of PowerShell's Win32_Process |
| B-4 | 2026-12-13 CI | low: test_a_face_gets_one_nearest_person_everywhere compared a large person's grid with the gallery bit for bit; a product of fewer rows is summed in another order by the BLAS (6e-08 apart on GitHub's runner). user action: the push run of c63fdf69. | fixed: Faces: a large person's grid is compared with the gallery's numbers to float32's last place, not bit for bit |
