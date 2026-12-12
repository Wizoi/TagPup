# Recent, designed

The owner, 2026-12-12, on the first Recent (docs/plans/recent-folders.md): it shows the right folders, but "looks so
stale and dry... just raw buttons that link into the browse library". Wanted: the new folders made to pop, as Home (On
This Day) does; per folder a Share, a Slideshow and the open in Browse; control of how many folders ("show last X");
a keyword tag cloud to filter; a header or collage for the newest few to make it engaging. Phones too, roles respected.

Two cuts, each a merge of its own under the branch budget: **cut A, the desktop page and what it reads**; cut B, the
phone (a Recent strip on the phone's Today, opening a Recent screen with the same reply).

## Cut A: what the page is

1. **The stage**: the newest folder (or the newest few, up to 3) as a full-bleed collage across the top, in Home's
   visual language (web/common/today.css, today-treatment.js, today-stage.js: the hero, its colours, the bottom band
   with words). Its name with the date in front left out (the rule Today's card titles use, services.today
   `_FOLDER_DATE`), its dates and count, and its three actions.
2. **The wall**: every other folder a card that pops: a large cover (its best photo: most faces, then the largest face,
   then stars, as Today picks) with a strip of a few more, the name without its date, a date chip ("3 days ago",
   "Nov 22"), the count; on hover or focus its actions: **Slideshow** (the folder's photos shown large, one after
   another, Today's print-shown-large / stage machinery where it fits), **Share** (Today's image export,
   web/common/today-export.js, of that folder's picks), **Open in Browse** (the grid of the folder, as now). The card
   itself still opens in Browse.
3. **How many**: a control "Last 12 / 24 / 48 / 96 folders" (remembered in this browser), and a "Show more" at the
   end that asks for the next page. The server takes `limit` (capped, refused above) and a cursor or offset.
4. **The cloud**: the people and tags of the photos of the folders shown, each with how many folders hold it
   (Today's cloud, web/tagpup/today-cloud.js and services.today `cloud`, is the model; reuse its scoring and
   drawing where it fits rather than copying it). Pressing an item narrows Recent to the folders holding a photo with
   it, the stage included; pressing it again shows them all. The server takes `among` as Today's story does.

## Where each side gets its data

- Folders, their order, counts and dates: `tagpup.store.library_view.recent_folders` (the walk down
  `idx_photos_taken`), extended with an offset and the `among` narrowing, never a scan of photos.
- Picks and the cover: the folder's photos as Today chooses its picks (services.today), not a second rule.
- The cloud: the photos of the folders shown, through the same tables Today's cloud reads.
- A viewer at the remote door: `withheld_where` on every read; the cloud names no hidden tag or person
  (tests/test_every_route_a_viewer_reaches_withholds_the_hidden_tag.py asks every new route).

## How it fails

- A slow read and a second press: only the last ask's reply, for the library still open, is drawn.
- A folder emptied or re-dated meanwhile: the next read shows it as it is; nothing is stored.
- An item that narrows to no folder says so in a sentence, the cloud kept.
- Reduced motion: no Ken Burns, no animated collage (Today's `calm` treatment).
- A library with no dated photo says so.
