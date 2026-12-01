# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-30 | low: J3c cut 1: the library's bake write lays any region field a structure names in MWG's namespace (xmp_packet._struct), where ExifTool's write refused one MWG does not define ("is not a field of", test_a_file_holds_what_exiftool_kept's `Bogus`) and the write failed with no byte written. The one maker of regions, bake.values through bake.region_text, names only Type, Name, Area and AppliedToDimensions; no page or job hands the writer another. live: 0 | decided: live 0, no writer makes one; the ExifTool-era test is rewritten for the library in cut 1's test pass |
