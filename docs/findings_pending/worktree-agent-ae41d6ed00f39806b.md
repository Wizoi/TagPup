# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-29 | low: the plan's J1 (docs/plans/own-metadata-library.md, section 3's camera-and-lens row and the J1 paragraph) named XMP aux:Lens for the lens; ExifTool 13.59 answers XMP:LensModel and XMP:LensMake from CIPA's exifEX namespace alone and aux:Lens under XMP-aux:Lens, which no field reads (the J1 probe: an aux:Lens-only packet answers no XMP:LensModel). The reader (xmp_packet.READ) reads exifEX:LensModel/LensMake only; the plan is amended. live: 2804 JPEG rows hold XMP:LensModel (319 / 1,296 / 1,188 / 1), XMP:Lens 0 | decided: the reader reads exifEX, the plan amended in the branch |
| B-2 | 2026-11-29 | low: three defensive arms of the J1 reader had no live instance and are refused at the source instead (a read-only census of every live JPEG header and the rows' raw_metadata, 2026-11-29): IPTC with no 1:90 holding a byte cp1252 leaves undefined (0 datasets in the four libraries; was read as its Latin-1 character, now a Refusal); a GPS position other than three RATIONALs or SRATIONALs (positions are type 5 count 3 in 3,146 entries and type 10 count 3 in 2, none else: the whole-number arm and the padding of fewer than three parts gone, SRATIONAL kept); a Rating of any whole type and count (every live Rating entry is one SHORT, 56,123 entries, and no row's EXIF:Rating is two numbers or not a whole number: it is now read as Orientation is, exif_block._decoded's "short", and `_numbers` with its table of six types is gone). live: 0 | decided: no live instance, refused with a sentence |
