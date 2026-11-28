# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-28 | low: #3514 (a clip left by its layout told from one held open by the write's error sentence in bake_after_index._give_clips) is not made typed in K1, whose --apply line now reads those counts: Result.errors holds strings (core/result.py `fail`), so a typed reason needs a Refused subclass in in_place and in field_values, a new details key in file_changes beside WRITER_REFUSED, and the reader in _give_clips, about 14 lines over four files (the brief's bound was 10). The counts are a line's, never a write's: a reworded sentence counts the clip failed, the clip itself written nothing either way. user action: a clip held open, or refused at its patch, during --clips --apply | open |
| B-2 | 2026-11-28 | low: --clips' dry run tells a clip whose file holds an id its row lacks by xmp_packet.read of its packet (field_values.clip_planned), while its --apply keeps that id by ExifTool's read before the write (_mint_kept): two readers of one id, which could disagree on a packet one reads and the other does not (Premiere's attribute form, a Pixel ilst XMP_). A dry-run count only; the write's own read decides. live: 0 (photo_index, kr-track and mu_dance, every id-less clip read 2026-11-28: none holds an id in its file) | decided: live 0; the dry run's count, never a write's |
