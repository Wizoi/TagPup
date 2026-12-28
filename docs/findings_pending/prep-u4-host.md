# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-27 server-prep U4 | low: the host gives its server no PATH (the brief's allow-list: never PATH or PYTHON*), so a hosted server finds ffmpeg only in winget's folders under the service account's LOCALAPPDATA (config._winget_folders) and `gh` not at all: the update check (U5a, `release.attested_by`) then refuses every release with "gh is not installed", said on Admin. Needs a decision before U6: give the server the machine's PATH, or name gh's and ffmpeg's paths in machine.json. user action: the service runs the update check on the server (U5a under the host) | open |
| B-2 | 2026-12-27 server-prep U4 | low: the plan's WinSW v3 is a prerelease from 2023 (v3.0.0-alpha.11, pinned by its SHA-256 from the download of 2026-12-27; GitHub lists no digest for it), while WinSW's maintained line is v2.15.0 (released 2026-12-12). The XML written uses only elements both read (id, executable, arguments, workingdirectory, logpath, onfailure, resetfailure, stoptimeout, log roll-by-size, startmode, delayedAutoStart); which exe to pin is the owner's. user action: the owner installs the service on the server (U6) | open |
| B-3 | 2026-12-27 server-prep U4 | low: two writers of app\host: the host copies a version's host files in (HOST_CHANGED) without the install lock, `install_app.py --service` copies them under it; each file is replaced whole, so the worst case is a mix of two hosts' files, which the next --service run puts right. user action: running --service by hand while the service switches to a version that brings another host | decided: each file is replaced whole and an --service run puts a mix right; the host taking the install lock would wait out an install's whole run before it could start its server |
