# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 written-plan review (held row N-8; door-hardening DN4) | low: Integration: `tagpup_web.py --listen lan` bound the local address, which asks for no sign-in, on every interface; a machine on the network naming this PC's host reached every route outside `security.THIS_PC_ONLY`. #2769 closed it decided, to be chosen with logins; logins shipped and the flag stayed. user action: the owner starts `tagpup_web.py --listen lan` (no launcher passes it). | fixed: "The server listens on this PC only; nothing widens it"; the choice and the flag are gone (tests/test_this_pc_acts_as_its_owner.py, both TheServerListensOnThisPcOnly tests fail on the old code) |
