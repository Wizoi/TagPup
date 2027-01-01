# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install S1 build | low: a setup-code claim whose code ends between its check and its write (past its hour in that moment, or the tenth wrong code from someone else landing in it) is refused inside the write that made the accounts file's tables, so a home is left with an accounts file and nobody in it; the next start then prints no code (NO_CODE_ACCOUNTS: mint_setup_code asks is_there, as the plan says) and the first admin can only be made on the PC itself (docker exec). Not built around: the window is the claim's password hashing; a fix would be mint_setup_code asking has_people instead of is_there, which changes the plan's "no accounts file" rule, so it is the main session's to choose. user action: a claim sent in the last second of the code's hour | open |
| B-2 | 2027-01-01 linux-install S1 build | low: decided in the build: the brief's item 2 names an address-keyed limit that counts an IPv6 client by its /64; the plan ("The setup code") limits the code's attempts globally, not by address (behind the sidecar the address may be missing or shared), so no address-keyed count was added for the code; the sign-in limits' address_key already counts IPv6 by /64, and the claim's address is kept in the admin's added event and its log line. No wrong code writes an event: no accounts file exists to hold one, each is a log line with no code in it. live: 0 (no container has started) | decided: built as the plan says (li-s1) |
