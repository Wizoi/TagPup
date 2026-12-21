# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 photo header alignment | low: the desktop page narrower than about 1000 px (its Desktop view on a phone, desktop=1, or a narrow window) runs the photo panel past the window's right edge: at 390 px #panel-content is 48 px wide at x=390, at 700 px the header's menu button and the details' fields are cut off. Present before the header change (before/photo-page-phone.png). user action: open Desktop view on a phone, or narrow the window to half a laptop screen. | open |
| B-2 | 2026-12-20 photo header alignment, main session's look at the 700 px shot | low: the header's small buttons were given one height, 28 px, but "Back to the view" could still wrap to two lines and spill out of it at a narrow width. user action: open a photo in a window about 700 px wide. | fixed: the header's small buttons keep their label on one line; the browser test asserts no label spills (failing on the commit before it) |
