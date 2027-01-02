# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install L8w | low: four sentences outside L8w's files still say Windows seals by DPAPI, now that the key file seals on both (owner, Q4): docs/ARCHITECTURE.md, the connected accounts paragraph ("Windows DPAPI until L8w; the sign-in providers' secrets too, off Windows"); docs/SERVER_SECURITY.md, the sealing paragraph ("on Windows with DPAPI, for the account the server runs as") and the open question "DPAPI under a virtual account"; tests/test_connecting_accounts.py's module doc ("Tokens are sealed by the real DPAPI"). live: 4 sentences, counted by grep on the branch. Not edited: not this unit's files; SERVER_SECURITY.md is W2's, for the closing run. | open |
