# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install L7 | low: the host tells `network_mode: host` by the names of the interfaces its network namespace holds (`account.HOST_INTERFACES`: docker, br-, veth, podman, cni), the one fact a container can read of it; a server whose own namespace holds none of them (a runtime run with no bridge, or rootless Podman, whose networks are not interfaces of the server's namespace) would pass. user action: the owner edits the compose file to `network_mode: host` on a server running no other container, with Podman rootless or a runtime with no default bridge. The compose file TagPup gives (L9) names the sidecar's network, and the local door still answers loopback alone there. | open |
| B-2 | 2027-01-01 linux-install L7 | low: `tagpup/config.py:167` still spells a program's file itself (`name + (".exe" if os.name == "nt" else "")`), the one spelling of it outside `deploy.program_file` in the product; L7's files are only deploy's, and config may not import deploy (tests/test_layers.py), so the rule has two writers until its owner says which. live: 1 spelling (grep of tagpup/ 2027-01-01). | open |
