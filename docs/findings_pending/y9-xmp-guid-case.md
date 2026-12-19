# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 y9-xmp-guid-case worker (Y9, reading the 31 live files again) | low: kr_band's one row read empty (id 1561; raw_metadata {}, stamped) is refused by another arm than #5314's: "The packet's <?xpacket?> wrapper is not whole, or bytes lie outside it" (tagpup/files/xmp_packet.py, _Packet). Whether ExifTool reads it was not checked (the oracle is the tests'). Since Y9 every sync reads it again (one header read) and counts it `read_empty`. live: 1 (kr_band; 0 in the other five libraries, counted 2026-12-19). | open |
| B-2 | 2026-12-19 y9-xmp-guid-case worker (Y9) | low: decided in the branch: tagpup/files/xmp_packet.py's _Packet now takes a root of rdf:RDF with no <?xpacket?> wrapper in any packet, main or extended, where it took one only inside a whole wrapper; the second refusal behind #5314's case comparison (Google Photos' extended packet is a bare rdf:RDF, which ExifTool reads). Not limited to extensions: no live main packet of that shape is known, and limiting it would add a parameter for no instance. live: 31 (extended packets, photo_index, 2026-12-19). | open |
| B-3 | 2026-12-19 y9-xmp-guid-case worker (Y9) | low: decided in the branch: sync reads a row read empty again on every sync until its file reads (tagpup/services/sync.py look, store.photos.read_empty); one still refused costs one header read a sync, keeps its row and is counted `read_empty`, not `unreadable`, so a library is not put out of step by a refusal the index had settled (the meaning of "in step" unchanged). The index's rule "a file that cannot be read is not read again every run" (field_values.Fields.whole) still holds for the index. live: 1 still refused (kr_band), 31 read now (photo_index), counted 2026-12-19. | open |
