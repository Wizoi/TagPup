# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-31 worker (sp-sp2) | low: two comments still name Admin's four pages after Security became the fifth card: web/common/rail.js's doc comment and its Admin entry's title ("Status, People & access, Activity and Settings") and tagpup/web/activity_routes.py's docstring of GET /api/activity/overview ("the four cards' facts"). Neither file is SP2's. user action: the admin hovers the rail's Admin entry, which names four pages. | open |
| B-2 | 2026-12-31 worker (sp-sp2) | low: decided in SP2: Admin > Security says a value's length or limit by the reply's `said`, which security_values.answer builds from the DEFAULT; the page uses it for the value and the default alike, true while every value's `set_in` is "code" (so value == default). SP4a, which makes a value editable, must give the value its own words in the reply when it can differ from the default. live: 0 values whose set_in is not "code". | decided: live 0 (every set_in is code); SP4a gives an editable value its own words |
