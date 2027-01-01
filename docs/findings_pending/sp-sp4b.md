# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-31 tagpup-worker on SP4b | low: tests/test_the_owners_phone_is_told_in_one_plain_sentence.py's ADaysSecondMarkIsLouder ended while its sender was still sending the alerts it queued; the one under way was posted through the next test's stand-in for ntfy, and AResourceWarningThatHappensAgainReachesThePhoneAgain's disk-low test read "Somebody downloaded 501 ..." as its first message. It passed on the trunk by the sender's timing alone; SP4b's Sender, which reads its budget at each alert, made it fail every run (3 of 3). user action: a run of the file, as every full run makes | fixed: this branch's commit "The louder mark's test waits for every alert it queued": the test waits for the seven alerts it queued and checks the hour's last download says the pause; the file passes 3 of 3 with SP4b |
