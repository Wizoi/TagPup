# Clip by path: play, Convert and Make smaller a clip of a folder no library holds, with no Add and no index
Status: partly built: cut 1 merged 2026-12-04 (0a471289, df5c0933, #3716) and cut 2 merged (5cd56a51, #3716 #3721 #3725); cut 3 (posters by path) is optional, not asked, not built
Live count: 1 clip seen (a 1.7 GB phone clip in no library, counted 2026-12-04 read-only over the five libraries); the user action is Organize on a phone-sync folder before it is indexed. Cut 1 is a fix of a `wrong` finding (#3698, reopened); cut 2 is a feature the owner asked for.
Domains: Media (the clip, the player, Convert), Integration (routes, the page); Files and Data review cut 2 (a journal entry with no row). Integration reviews the seams.

As first written: planned 2026-12-04 from the Media and Integration owners' sweeps. Nothing built. Reverses the owner's first answer on #3698
("say it needs indexing") on the owner's word the same day; the reversal is DECISIONS 2026-12-04, A CLIP IS PLAYED AND CONVERTED BY PATH.

| Mechanism | The ONE place it lives | Its owner | New or existing |
| Which clip a path names, and whether it can be served | `services/photos.video_at(path)`: `images.is_clip` by name, `recycle_bin.being_deleted` 409, `shares.reachable_stamp` 503/404 | Media | new, the one rule; the id route calls it too |
| Play a clip | `/api/video-file` takes exactly one of `id` or `path` (both prefixes already THIS_PC_ONLY; `path` already in `roots_ingress.KEYS`) | Integration | existing route, one more key |
| What a clip needs to play | `/api/clip/convert-plan` takes exactly one of `id` or `path` | Media | existing route, one more key |
| The page plays a clip with no id | `web/tagpup/media.js`, `web/common/file-addresses.js` `videoRoute(path)`; clips compared by `pathKey` / `samePath` | Integration | existing; the "not indexed" note (9858e3ce) and its test are removed |
| Convert and Make smaller by path | `/api/clip/convert` takes `{path, mode, stamp}`; `_ready` no longer refuses NO_ROW; `_converting` keyed by path | Media | existing, rekeyed |
| The change of a clip the library holds no row for | the journal, `photo_id` None, settled by path | Data (Files and Media review) | existing journal; first rows with no photo |
| Follow a converted clip to its new name | `_followed`: no source row = nothing to move; a target row with no source row is followed | Files | existing, two arms |
| Not while its folder is being indexed | `IndexQueue.covering` (refuse while a job on the clip's folder or above it, its bake included, waits or runs in this library's index queue; a job of a folder below does not refuse, #3739) | Integration | existing |

It is not limited to "the folder being organized": a path anywhere on this machine's reachable shares, because the one rule above asks
the share, not the page's state.

Steady-state writer: a clip added or changed afterwards that a library holds is kept by the indexer and `file_changes` as today; a clip
no library holds has no row to keep (cut 2 records its change in the journal by path), so no command is run.
One-offs: none.

## Cuts
1. **Play by path** (Media; Integration reviews). `video_at(path)`, `/api/video-file` and `/api/clip/convert-plan` by `id` or `path`
   (neither or both: 400), `media.js` plays a clip with no id, `videoRoute` by path, the NOT_INDEXED note and its test removed.
   Tags, title and Date Taken on such a clip stay refused, with the same sentence as today.
   Fails when: the clip's path is spelled another way (a `\\server\share` and a mapped drive: `pathKey`), a share that does not answer
   (503, not a hang), a clip being deleted (409), two clips selected in quick succession (the second wins; the first's stream is dropped).
2. **Convert and Make smaller by path** (Media + Files; Data reviews; one-way, so the owner's answer is the DECISIONS row, not a new
   question). The journal records the change with no row. Fails when: interrupted part-way (settled by path on start, as a row's is by
   id), two Converts of one path at once (`_converting`), the folder indexed meanwhile (refused while it waits or runs; a row that appears
   after is followed by `_followed`), the source gone, the target name held.
3. **Posters by path** (optional, not asked): only when cut 1's first look shows the player without a poster is wrong.

## Steady-state check (each cut)
After cut 1 an Organize of a phone-sync folder shows its clips with a player; after cut 2 a Convert there is in History with no photo.
Check the diff against the seven conditions (docs/OWNERS.md): one rule (`video_at`), no second reader of a clip's path.
