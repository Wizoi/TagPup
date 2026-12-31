# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-31 worker (DV8) | low: a number of bytes is said by four copies of one formatter, none in web/common: `bytes` in web/activity/format.js, `fileSizeSaid` in web/tagpup/format.js, `sizeSaid` in web/share/drop.js, and now `bytesSaid` in web/workbench/looked.js (Looked at's "What was sent" Data column), since a page imports no other page's module and web/common has none. live: 4 copies. The single place would be a web/common module the four import; the other three are not DV8's files, so it is left to the owner of web/common. | open |
