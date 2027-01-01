# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 tagpup-owner-integration on J1 | low: the judge moved to `tagpup/deploy/account.py` but `docs/SERVER_SECURITY.md` and the deploy row of `docs/ARCHITECTURE.md` still name `host.refusal`, so a reader checking the account boundary finds no `refusal` in host.py and does not learn there is a POSIX arm. live: 2 (the two lines, grepped at a1df8a999). | fixed: linux-install J1 fix round: both lines name tagpup.deploy.account.refusal, ARCHITECTURE's adding posix_refusal |
| B-2 | 2027-01-01 tagpup-security-reviewer on J1 | low: nothing fails if a caller stops giving the judge the folders to judge: `posix_facts` and `install.refusal` default to none, and `posix_refusal` on `owners=()` allows. user action: the owner mounts the app or home volume from a folder another uid owns. | fixed: linux-install J1 fix round: posix_refusal refuses facts with no folder judged, and install_app's early ask gives its folders; both new test cases fail on the old code (the judge's facts run on Windows; the file itself runs on Linux) |
| B-3 | 2027-01-01 tagpup-security-reviewer on J1 | low: `docs/SERVER_SECURITY.md` says the allow-list is `tagpup.deploy.host.refusal` and `docs/ARCHITECTURE.md` says start.py refuses by `host.refusal`; neither exists at a1df8a999 (the same two lines as the integration owner's row). live: 2. | fixed: linux-install J1 fix round, with the integration owner's row: the same two lines |
