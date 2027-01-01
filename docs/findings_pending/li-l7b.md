# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install L7b | low: on Windows the service account has Modify on the installed folder's `versions\` (scripts/Install-TagPup.ps1:24, :525), the same exposure the container's app volume has, which L7b checks at every start in a container only: the owner decided "Container now, Windows later (Recommended)" (2027-01-01), so the host on Windows starts a version's files as they are, with no check of them against the release they came from. user action: code written under `versions\<version>\` by a process running as the service account (a defect in a served route that writes a file) persists across a restart, and the next start runs it. Each installed version now keeps its release zip and attestation bundle beside it on Windows too (`install.install`), so the Windows unit can ask the same check (tagpup/deploy/attestation.py `refusal`) with a trust root an administrator writes. Open for a Windows unit of its own. | open |
