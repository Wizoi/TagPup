# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (insider) | low: a sharer could put a root folder in a collection and publish it with `days: null` and no passcode: every photo family may see, public until revoked, no size cap, no alert (`tagpup/services/share_links.py` `make` and `update`; `collections.py` `add`). user action: a sharer's session, 3 requests | fixed: a596d7858, a link someone other than the admin gives ends within 30 days, holds at most 500 photos and past 100 has a passcode (`link_tokens.may_give`, asked by every writer of a public token), and each link made is told to the owner's phone; `tests/test_a_link_someone_else_makes_is_capped_and_told.py` (I105) fails on the old code |
| B-2 | 2026-12-30 tagpup-security-reviewer (insider) | low: links a stolen sharer session made stay live after its sessions are ended; they stop only when the maker is disabled, loses the library or may-share, or the admin revokes (`accounts.py` the invite and Sign out everywhere). user action: a sharer's session taken, links made, sessions ended | decided: no automatic revoke (owner, 2026-12-30: sessions end routinely and it would end family links); the Admin person page's Sign out everywhere and new invite now name the person's links still open, each with Revoke there (9f116cb2b; `tests/test_the_admin_revokes_a_persons_links_in_a_browser.py`, I105) |
