# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-29 | low: the plan's J1 (docs/plans/own-metadata-library.md, section 3's camera-and-lens row and the J1 paragraph) named XMP aux:Lens for the lens; ExifTool 13.59 answers XMP:LensModel and XMP:LensMake from CIPA's exifEX namespace alone and aux:Lens under XMP-aux:Lens, which no field reads (the J1 probe: an aux:Lens-only packet answers no XMP:LensModel). The reader (xmp_packet.READ) reads exifEX:LensModel/LensMake only; the plan is amended. live: 2804 JPEG rows hold XMP:LensModel (319 / 1,296 / 1,188 / 1), XMP:Lens 0 | decided: the reader reads exifEX, the plan amended in the branch |
