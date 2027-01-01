# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install W1 build | low: the installer now starts the service it registered (W1 item 3), but not on a run that made the home just now: that home holds no machine.json, and the host stops at once without one (`host.run` -> `_stop`, exit 0), so a start would read RUNNING and then die in WinSW's log. Such a run says so instead: copy machine.json into the home, then `sc.exe start TagPup` or run the installer again. A service the administrator set to on demand or disabled is never started. user action: a first run on a fresh server (the owner's scenario). | decided: start only what this run left automatic over a home that was there before it (scripts/Install-TagPup.ps1 `Start-TheService`; tests/test_the_server_installer_makes_the_home_and_registers_the_service.py) |
