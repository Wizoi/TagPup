# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-30 | wrong: the own-metadata plan's J3b IFD0-packet row ("written in both in one rewrite") and segment_edits' docstring ("the caller writes the file whole, as ExifTool does, updating both packets") assume ExifTool's write updates the XMP packet in IFD0 (0x02BC). Probed on corpus copies (ifd0_xmp, ifd0_xmp_padded_after; ExifTool 13.59, 2026-11-30): ExifTool writes the APP1 packet alone and leaves the IFD0 packet byte for byte, and its read answers the IFD0 copy of a property read at priority 0 (exif:DateTimeOriginal, tiff:Orientation, xmp:CreateDate), so ExifTool's own date or turn write of such a photo reads back unchanged in XMP. live: 39 / 0 / 0 / 0 JPEGs. J3b-2 cut 2 (not built yet) is to write both packets, which no ExifTool behaviour backs: the owner's or main session's call that the library goes beyond ExifTool here. | open |
| B-2 | 2026-11-30 | low: after the library's split of an XMP packet over its segment (J3b-2 cut 1, xmp_packet.split), a later write that shrinks the main packet keeps the extension byte for byte (J3b's rule) where ExifTool's rewrite merges it back into one packet (probed: big_xmp grown then shrunk returns to one segment); the oracle reads the same values, xmpNote:HasExtendedXMP stays. A later write changing a property the split moved into the extension stays ExifTool's (J3b's _extension_kept). user action: a keyword added to a photo whose packet nearly fills its segment, then the keyword's undo when the bake's description was not the one moved. | open |
