# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-25 after-admin, address-wording | low: `tests/test_a_gathering_saved_and_finished_at_its_step_4.py` `test_one_write_refused_...` can fail under load: the first press starts the folder's index, and the second press is answered 409 "The folder is being indexed" when that index has not finished. Seen once in a `--fast` run (4 processes), passed on its re-run; the test does not wait for the index. user action: none, the refusal is the product's own answer | open |
