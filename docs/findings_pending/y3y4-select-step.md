# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 gather Y4 (worker) | low: the strip's Approve (btn-gather-step-approve, gathering-select.js drawSelect) was already pressable on every open gathering before Y4, so Y4 changed only step 2's done mark and left Approve's `disabled` as it was (pressable unless naming); disabling it until a Google Photos or OneDrive source brought photos in would leave a gathering fed only by a drop link, or by photos added from the library, with no strip Approve while "Next: approve N" still works. Also, as for step 1, the current step's accent outranks the done green (style.css .gather-step[aria-current]), so step 2 shows its check in the accent colour while the owner is on Select and green once they leave it. user action: open a gathering whose OneDrive source brought photos in, on Select. Decided by the worker as the brief's "Approve as before"; the main session confirms or asks the owner. | decided: Approve unchanged; current step's colour as step 1's |
