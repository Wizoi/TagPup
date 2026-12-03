# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-03 | low: `roots.Machine` is now built in three places: `tuner_routes._machine`, `tagpup_cli._machine` and `tagpup.web.libraries.create_library` (set-roots cut B, which needs the map to make a library with its root); cut C's move of the one constructor to `tagpup/runtime.py` (docs/plans/set-roots-for-a-library.md, design 7) takes all three. live: 3 constructors | open |
| B-2 | 2026-12-03 | low: a library made with its root (or any root set on a library with no indexed photo under it) gets the root's folder itself on library.ignored (`settings.excluded_under` lists the topmost folder holding photos and no indexed photo, here the root); the first Add of a folder under it takes the root off the list (`libraries._take_off_ignored`), and every other folder under the root holding photos is then neither added nor ignored, offered by Folders to review: the 2026-09-26 rule ("any folders not added assume excluded") holds only until the first Add. Asserted as it is in tests/test_making_a_library_with_a_root.py; whether the Add should ignore the root's other folders instead is the Data owner's call. user action: make a library with a root over two folders of photos and add one of them | open |
