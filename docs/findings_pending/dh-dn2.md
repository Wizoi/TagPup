# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (a reported automated bot attack) | low: `renaming.RESERVED_NAMES` (`tagpup/core/renaming.py`) lacked the superscript COM and LPT forms Windows also keeps for devices, so `safe_file_name` left such a name as it was. user action: a file or folder name sent with such a name | fixed: "A device's name with a superscript digit is refused like the others"; the scenarios of a gathered file and of a folder made (tests/test_gathered_files_imported_into_the_event_folder.py, tests/test_a_folder_made_for_the_library.py) hold the names |
| B-2 | 2026-12-30 tagpup-reviewer on DN2 | low: `renaming.RESERVED_NAMES` (`tagpup/core/renaming.py`) left out the console's two names `CONIN$` and `CONOUT$`, so `safe_file_name` kept such a name as sent. user action: a guest sends a file named `CONOUT$.jpg` to a gathering, or a gathering is named with a new folder `CONIN$` | fixed: CONIN$ and CONOUT$ added; both scenarios fail on the old code |
| B-3 | 2026-12-30 tagpup-owner-files on DN2 | low: `renaming.RESERVED_NAMES` (`tagpup/core/renaming.py`) left out `COM0` and `LPT0`, which Microsoft's naming rules list. user action: a guest sends a file named `COM0.jpg` to an event gathering, or a folder is made named `LPT0` | fixed: COM0 and LPT0 added; both scenarios fail on the old code |
| B-4 | 2026-12-30 tagpup-owner-files on DN2 | low: `tests/test_renaming.py` `ANameSentFromOutsideThatWindowsKeepsForADevice` tested `safe_file_name` itself where the take-in and folder scenarios already exist. user action: a file or folder name sent with such a name | fixed: the test class is deleted, its names are in the two existing scenarios |
