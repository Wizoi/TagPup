# Recent folders

The owner, 2026-12-11: a tab for what is new, an icon under Home; then "We have date taken, let's use that vs date
added" and "Seeing recent folders is what I'm looking for." Research of how other photo apps show what is new (Google
Photos' Updates, Apple's Recent Days, Immich's Recently added, Lightroom's Previous Import) is in the project's design
doc; this is the cut that was asked for.

## What it is

**Recent** is the rail's entry under Home: TagPup's page at `#recent`, as Home is `#today`. It lists the 24 folders
holding the photos taken last, newest first, by Date Taken. Each folder is a card: its four newest photos, its name, the
span of its Date Taken (one day, or oldest to newest) and how many photos it holds directly. A card opens the folder's
photos in the Library grid (the folder alone, not its subfolders, which are folders of their own here); Back returns
to Recent.

## Where each side gets its data

- The order: `photos.taken` walked last first down `idx_photos_taken` (a covering-index SEARCH), each photo's folder by
  `photo_folder`'s key, until 24 folders are seen. No new column and no migration: the owner chose Date Taken over a
  date added (2026-12-11), so photos added today with old dates are not "recent".
- The counts and dates: one GROUP BY of those 24 folders through `idx_photo_folder_folder`.
- The four newest photos of each: one `ROW_NUMBER()` statement over the same folders; their thumbnails' URLs from
  `card_rows` as every card's are.
- A viewer at the remote door: `withheld_where` on all three, so a hidden photo is never shown or counted and a folder
  of hidden photos alone is not listed (`tests/test_every_route_a_viewer_reaches_withholds_the_hidden_tag.py`).

Measured on the live libraries, read-only, 2026-12-11: 7 to 61 ms (photo_index 20 ms).

## How it fails, and the answer

- A photo with no Date Taken is no folder's reason to be listed; it is counted with its folder.
- A library with no dated photo says so in a sentence.
- A read that fails (a root this machine does not place, 409) says the server's sentence.
- Two opens in a row, or a library switched while a read is out: only the last ask's reply, for the library still open,
  is drawn (`state.recent.asked`).
- An index that adds photos while Recent is open: the next open reads again; nothing is stored.

## Not in this cut

The phone: a row of recent folders on its Today screen is the next cut, if the owner wants it there.
