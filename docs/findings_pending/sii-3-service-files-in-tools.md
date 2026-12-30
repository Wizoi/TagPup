# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-29 SI3 worker (sii-3-service-files-in-tools) | low: tests/test_photo_looks_have_one_owner.py fails on the trunk (origin/main 6fe4bcacf, SI2's 16e872e7d): `tagpup/deploy/release.py:286 os.path.getsize` (the attestation bundle's size cap) is a look outside tagpup.files.shares with no `# unbounded:` reason on its line. Not a photo path: the line needs its reason, or the look moves. Not fixed here (release.py is not this unit's file). live: 1 (the line) | open |
| B-2 | 2026-12-29 SI3 worker (sii-3-service-files-in-tools) | low: `install_app.py --service` takes `--repo` as optional and `--channel` as defaulting to `latest`, because Install-TagPup.ps1:636 (not this unit's file) does not pass them yet; an XML written by today's ps1 carries `--channel latest` and no `--repo`. The ps1 passes `--repo $Repo` (and `-Channel`, P-I17) at SI5, which then makes `--repo` required. user action: an install run before SI5 | open |
| B-3 | 2026-12-29 SI3 worker (sii-3-service-files-in-tools) | low: texts this unit made false that are not its files: docs/DEVELOPMENT.md:114 (`app\host\tools.json`), :148 (`<home>\app\service\TagPup.xml`, `Start TagPup host.cmd`), :152 (`app\service\TagPup.exe install`, WinSW run elevated), and scripts/Install-TagPup.ps1:38-40 (`--service` writes "the host's record of <Tools>", `put_tools`; "install_app.py says how" to install the service). The service's files are now in `<Tools>\service` and `<Tools>\host`, and nothing tells an administrator to run WinSW. The runbook is SI5's. user action: the owner following the desktop rehearsal | open |
