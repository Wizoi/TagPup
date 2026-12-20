# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 review of #5383 | wrong: the page rule judged only a merge made on the branch `main`, but the tagpup-stage workflow merges on a branch of its own (claude/merge-1218) and pushes to origin main, so the rule never fired on it. user action: a stage merge of a web/ change with no browser test. | fixed: the rule skips only a merged ref already contained in main or origin/main (a trunk merged into a working branch), every other merge is judged; the test fails on the old hook (merge on a branch not named main was accepted) |
| B-2 | 2026-12-19 review of #5383 | low: the test "only a merge into main is judged" carried no page on its merged branch, so it passed with the exemption removed. user action: none (test only). | fixed: a web-only branch merged on a branch not named main is refused, main carrying a web change merged into a working branch is accepted |
