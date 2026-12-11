# Workbench, first slice "one header, one look": every page wears the Workbench look (graphite, one amber accent, IBM Plex, 2 px corners, dark by default with a Light switch), one shared header whose library pill is the switcher ("New library..." in it), and each page its own tab icon
Status: BUILT 2026-12-07: S1 (1913e599), S2 (29737b6d, 31990ba6, a2bb23e9), S3 (d975b667), S4 (14384309), S5 (3ad72840), S6 (cc529db4); merge cuts 1-5 are the workbench-cut-N plans

Design LOCKED by the owner (2026-12-06 night): Option 1 "Workbench" and the answers to its nine questions. This plan does
not reopen it; it says where each piece lives and in which merges it arrives. The mock-up and the inventory it was drawn
from are in [workbench-mockups/](workbench-mockups/) (`option-1.html`, open it in a browser; `inventory.md`, line numbers
of 2026-12-06's 4e2b8407). Queue order (owner, 2026-12-06): after the metadata work; this slice, then On This Day's
backend beside merge cuts 1-2, On This Day's pages and Home, then merge cuts 3-5.

Live count (2026-12-07, read-only; code on the trunk 39c88b9a, libraries through `tagpup.core.library.picker_names`, no
name printed):
- **6 libraries** in the picker of the owner's home; the longest name 14 characters, none with a space (the pill's width).
- **4 HTML pages**: `web/tagpup/index.html` (TagPup, 8090), `web/faces/index.html` (TagTuner, 8080),
  `web/activity/index.html` (Activity, `/activity/` on either port), `web/tagpup/mobile.html` (the phone).
- **4 header implementations**: TagPup's `.app-header`, TagTuner's `.app-header` (other children, its own rules in
  `tuner/style.css`), Activity's `header.top`, the phone's `header.bar`. Choosing a library: **3 UIs** (TagPup's "Dog
  Park:" select + Change + `+`, TagTuner's "DB:" select + `+`, the phone's Libraries tab) plus TagPup's library-name pill;
  the gear's items written twice (both `index.html`).
- **Colours**: 301 literal colour values outside `theme.css` (`tagpup/style.css` 143, `tuner/style.css` 72, the 16
  `web/common/*.css` 48, `activity/style.css` 10, inline in the html 28) against 1,002 `var()` uses; the phone's
  `mobile.css` has 0 literals and 231 `var()` uses. Activity defines its own palette and does not import `theme.css`.
- **Type**: `font-family` 13 literal, 51 through a token; Outfit and Plus Jakarta Sans come from Google Fonts' CDN in 2
  pages (TagPup, TagTuner), so the desktop's type needs the internet.
- **Corners**: 171 literal `border-radius` (desktop, Activity), 33 through a token (the phone).
- **Icons**: 50 emoji characters used as icons in the pages' html and modules; a few inline SVGs (rotate, mirror). No page
  has a favicon; `web/common/icons/tagpup.ico` and `tagtuner.ico` (drawn by `tools/make_icons.py`) are the shortcuts'.
- **Undefined tokens**: `--bg-card` (7 uses) and `--text-color` (8 uses) on the desktop pages, defined by no stylesheet
  they load and with no fallback (a low finding recorded with this plan); 11 more uses of 5 undefined names carry a
  fallback (`--accent-color`, `--badge-error`, `--badge-warning`, `--danger-color`, `--bg-hover`).
- **Inline `style=`**: 28 in TagPup's `index.html`, 40 in TagTuner's, most of them in the two headers.

Domains: Integration and apps (the page shell, `web/common/`, the routes that serve page files, Activity), Views (the
phone's page, `web/tagpup/mobile*`), People (TagTuner's page modules, for its header's own controls); integration reviews
the seams. No stylesheet is named in any charter today: S1 adds `theme.css`, `fonts.css`, `chrome.*` and `icons.*` to
Integration's scope, and each page's stylesheet to its page's owner.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| Colour, type, corner and motion tokens, both themes | `web/common/theme.css`: `:root` is the dark set, `:root[data-theme="light"]` the light set; `color-scheme` set there per theme (selects inherit it) | Integration | existing, rewritten |
| The theme this browser chose | `web/common/theme-early.js`, a classic script first in each page's `<head>`: reads the cookie `tagpup-theme` and sets `<html data-theme>` before the first paint; `window.tagpupTheme.choose(name)` writes it. The cookie's name is spelled in this file alone | Integration | new |
| The Light switch | a "This browser" row at the top of the Settings dialog (`web/common/settings-dialog.js`; the Settings page from merge cut 3): applies at once, outside Save/Discard, never journaled | Integration | existing dialog |
| The desktop's type | `web/common/fonts/` (IBM Plex Sans 400 and 600, Plex Mono 400, woff2, with `OFL.txt`) and `web/common/fonts.css` (`@font-face`), linked by the desktop pages only; the phone keeps the system font | Integration | new |
| Serving fonts and icons | `tagpup/web/app.py` `_page_routes`: `/common/fonts/<name>.woff2` and `/common/icons/<name>.<ico or svg>`, names by `MODULE_NAME`; `activity_routes.py` the same under `/activity/common/`; both in the GUI and TagTuner specs | Integration | existing, extended |
| The header | `web/common/chrome.js` + `chrome.css`: `wireChrome({ page, beforeLeaving })` from each desktop `main.js` builds the mark, the page's name, the pill and the job line into `<header id="chrome">`; the page's own controls stay in the header's `.chrome-page` slot of its `index.html` | Integration | new; replaces 3 desktop header markups |
| Listing, choosing, remembering and making a library | `web/common/library.js` (`goToLibrary`, `rememberedAndListed`, `libraryOfThePage`, the new-library welcome) and `web/common/new-library.js` (the dialog); the pill is their one desktop UI | Integration | existing |
| The pill's list and its keys | `chrome.js` (the listbox of `library-picker.js`, #909, moves in; the file and the hidden native select are deleted) | Integration | moved |
| What leaving a page asks | the page's `beforeLeaving(go, stay)` given to `wireChrome`: TagPup's `pending.leaveThen` and, with a folder open, the one question that closes it | Views (TagPup page) | existing |
| Favicons | `tools/make_icons.py` draws TagPup's, TagTuner's and Status's `.ico` into `web/common/icons/`; each page links its own | Integration | existing tool, extended |
| Icons in the pages | `web/common/icons/icons.svg` (one sprite of `<symbol>`s, `currentColor`) used as `<svg><use href="common/icons/icons.svg#name">` in markup and by `icon(name)` in `web/common/icons.js` for built elements | Integration | new |
| The running job in the header | `chrome.js`'s job line, from `GET /api/activity/now` (what Activity's Now reads), a link to Status | Integration | new reader of an existing route |
| The phone's switcher | `web/tagpup/mobile-library.js` and the phone's bar in `mobile.html` | Views | existing |

**The theme is kept per browser, in a cookie, not in the library.** By the rules: a library's settings are the
library's data, journaled and undone from History; the theme is the screen's. Kept in the library it would flip when the
owner switches library, differ between six libraries, and land in History. It is not `localStorage` either, as the other
per-browser choices are: `localStorage` is per origin, so TagPup (8090) and TagTuner (8080) would disagree. A cookie
is per host and ignores the port, so TagPup, TagTuner and Status on `localhost` share one choice (the launcher opens
`http://localhost:<port>/`), and the phone, a host of its own through Tailscale Serve, keeps its own. `Path=/`,
`SameSite=Strict`, ten years. No cookie means dark: the default is the code path, not a fallback. It does not follow the
system (owner, question 1).

**Fonts are bundled, nothing from a CDN.** The Google Fonts links and preconnects go from both pages. The files come once
from IBM's Plex release (SIL Open Font License 1.1, the licence committed beside them), about 300 KB; served as every page
file is (`NO_CACHE`, one rule; it costs nothing on this PC). Three files, two weights: the tokens have two
(`--weight-regular` 400, `--weight-strong` 600); a 500 in a stylesheet becomes one of them. A font that does not load
falls back to Segoe UI through the stack.

**Tokens keep their names where one maps, so the phone's 231 uses change no line.** `--bg-primary`/`-secondary`/`-tertiary`
take the mock-up's background, panel and raised; `--border-color` its line (plus `--line-soft`); `--text-primary`/
`-secondary`/`-muted` its text, muted and faint; `--photo-canvas` its grid ground; `--accent` the amber fill, with
`--on-accent` dark (`#18181A`) on it and a new `--accent-text` for amber as text (it differs in the light set);
`--badge-matched`/`--badge-unmatched` become `--ok`/`--warn`; `--danger` stays. Gone: `--accent-glow`, `--card-shadow`,
the indigo. `--font-heading`/`--font-body` become `--font-sans` and `--font-mono`. The three corner tokens become one,
`--radius` (2 px), beside `--radius-pill` for a dot or a count. Every contrast note in `theme.css` is measured again for
both sets (phone-redesign.md's 4.5:1 rule).

## Cuts

Each about 1,200 added lines or fewer, one concern, the trunk whole after each; S1 and S2 are installed together (after
S1 alone the desktop is half graphite, half indigo). S1 first; S2 and S6 after S1, in either order; S3 after S2; S4 and
S5 after S3.

| Cut | What the owner sees afterwards | Pages | Added / deleted (estimate) |
|---|---|---|---|
| **S1 Tokens, the theme and the fonts** | The tokens rewritten (both sets), `theme-early.js` and the Light row in Settings, Plex bundled and served, the Google links gone, Activity onto `theme.css` (its palette deleted), the 15 undefined uses defined or replaced, the phone's manifest and `theme-color` onto the new ground. The phone turns graphite and amber here (it uses tokens alone) | desktop + phone | ~550 / ~150, plus the font files |
| **S2 The desktop stylesheets onto the tokens** | `tagpup/style.css`, `tuner/style.css`, `web/common/*.css`: every literal colour and corner a token, the gradients, glows, blur, card shadows and `scale(0.98)` deleted. Split 2a (TagPup) / 2b (TagTuner, common, Activity) if over budget | desktop | ~600 / ~750 |
| **S3 One header and the library pill** | `chrome.js` on TagPup, TagTuner and Status; the pill lists the libraries and "New library..."; the "Dog Park:"/"DB:" selects, Change, `+`, the library-name badge, `library-picker.js` and the hidden select deleted; one question with a folder open. Status has the header without a pill (it is every library's) | desktop | ~750 / ~650 |
| **S4 Favicons and the SVG icons** | A tab icon per page (TagPup's and TagTuner's `.ico` as they are, Status's drawn by `make_icons.py`), the icon route, `icons.svg` from the mock-up's 18 symbols plus what the emoji need; the 50 emoji and the inline SVGs replaced; the phone's maskable icon on the new ground | desktop + phone | ~450 / ~120 |
| **S5 The running job in the header** | The job line on every desktop page (polled while the tab is visible), linking to Status; TagPup's Organize index progress and TagTuner's header index progress deleted into it, Cancel queue kept on the line | desktop | ~400 / ~250 |
| **S6 The phone's bar** | The bar's title is the library pill; it opens the Libraries list, and the Libraries tab goes (Today takes the freed place later). Its Light row if the owner says so (question 1). No "New library" on the phone: making one needs a folder of the PC | phone | ~300 / ~150 |

**Each cut removes at least as many concepts as it adds.** S1 adds a cookie and a font route, removes the CDN dependency,
Activity's second palette, two tokens, two font tokens and two corner tokens. S2 adds a guard, removes 301 colour and 171
corner literals. S3 adds `chrome.js`, removes three header markups, two selects, Change, `+`, the badge, the listbox
module and the folder lock (`updateDogParkLock`). S4 adds a sprite and a route, removes emoji-as-icon and the inline SVGs
(two icon mechanisms become one). S5 adds the job line, removes two index progress UIs. S6 adds the bar's pill, removes a
tab.

**Frontend guard and scenario tests each cut adds or lifts** (each new file in `tests/owners.py`; apps scenarios take the
next ids):
- S1: scenario "A theme chosen on one page holds on every page of this browser": Light chosen in TagPup's Settings, then
  TagTuner on the other port and Status open light; a reload keeps it; another host (the phone) opens dark; no cookie or
  any other value opens dark. Guard "every token a page uses is defined" (every `var(--x)` without a fallback, defined by
  `theme.css` or the stylesheet itself; the undefined-token finding's test, which fails on the trunk). `test_dark_selects.py` lifted: the scheme
  is the theme's (folded into `test_the_pages_wear_one_theme.py`, as built). Guard: only `theme-early.js` spells `tagpup-theme`.
- S2: guard "no literal colour or corner outside theme.css" in the desktop stylesheets, a count that may only go down,
  0 at S2's end (an allowed list of scrims over a photo, each named).
- S3: scenario "Switching library from the header's pill": rapid clicks open one list and one read; two choices before
  the page leaves make one navigation; a choice with a folder open asks once and leaves without the folder; with unsaved
  edits `leaveThen` asks once (a click during the question does nothing); a list read that fails says so with Try again
  and goes nowhere; a reply older than the last ask is dropped; a page opened with no library shows "Choose a library"
  with the list open, and a remembered library no longer listed is forgotten; the list asked while the server is
  updating (503 `X-TagPup-Updating`) waits through `api.js` and then shows. "New library..." opens the existing dialog
  (`a-new-library-opens-manage-folders` lifted). `scenario-switching-library-mid-folder` (I1) lifted to the pill;
  `library-picker.test.mjs` deleted, its keyboard cases moved into the scenario; `page-shape`, `dom-contract`,
  `organize-step-keeps-clear-of-header` lifted for the header. `page-modules`, `page-state`, `tuner-starts-last` and
  `database-routing` hold `chrome.js` as they hold every module: one scope, its reads through `api.js`, its state its
  own, `wireChrome` called from each `main.js` before the page starts.
- S4: guard: no emoji as an icon in `web/` markup or modules (a count to 0); every `#name` used names a symbol in
  `icons.svg`; the icon and font routes answer and refuse a bad name (Python, `test_web_app.py` or the route spec).
- S5: scenario: a job that starts while a page is open shows on the line, its end clears it, a read that fails leaves the
  last line marked old rather than blank; a hidden tab asks nothing.
- S6: `scenario-opening-the-phone-page` (I14) and `scenario-moving-between-tabs-on-the-phone` lifted: the pill opens the
  list, Back goes up a screen, another library is another page.

**How it fails for the owner.**
- *The installed copy*: nothing changes until an install; the hand-over keeps the old server's work (I3). A page open
  across an install keeps its modules and its look until reloaded; no cut renames a route an older page reads
  (`/api/databases`, `/api/databases/create`, `/api/activity/now` unchanged), so an old page talks to the new server as
  before. A page loaded mid hand-over is the existing case (`api.js` waits out 503; `server-replaced` says reload).
- *Two apps on two ports*: one `chrome.js` on both; the pill switches library within the app it is on (TagTuner stays
  TagTuner, as today); the theme is shared because the cookie ignores the port.
- *Two tabs*: Light chosen in one; the other keeps its look until reloaded (nothing listens; the next load reads the
  cookie). Two tabs switching library: each is its own page, as today.
- *Interrupted*: a theme is one cookie write; a switch is a navigation guarded by `beforeLeaving`; a library made and the
  tab closed before the page arrives is made (the server's reply said so) and opens without the welcome, as today.
- *A read that fails*: the list says it could not list the libraries, with Try again, and goes nowhere; a font that does
  not load falls back to Segoe UI; an icon file missing shows an empty box (the guard keeps names and symbols together).
- *The phone through Tailscale*: dark until chosen on the phone, no web font (DECISIONS 2026-11-23 stands for it), no
  "New library". Its look changes at S1's install with no line of `mobile.css` changed: S1 is reviewed by Views too.
- *What the owner sees on a network share*: nothing in this slice reads a photo or a folder.

Steady-state writer: none. The slice writes no photo, row or setting of a library; the only thing written is the
browser's `tagpup-theme` cookie, by the switch.
One-offs: none. The font files are fetched once and committed (a worker that cannot fetch stops and says so; the main
session fetches them).

**DECISIONS rows, each written in the commit of the cut that makes it true:**
- S1: DARK BY DEFAULT, LIGHT AS AN OPTION (owner, 2026-12-06; reverses phone-redesign.md's 2026-11-23 "Stays out: dark
  only" and `theme.css`'s "Dark only"): one switch, kept per browser in a cookie, never in a library, not following the
  system.
- S1: IBM PLEX SANS AND MONO ON THE DESKTOP, BUNDLED (owner, 2026-12-06; reverses 2026-11-23's "the desktop pages keep
  Outfit and Plus Jakarta Sans"; its phone half, the system font, stands): served from `web/common/fonts`, nothing from
  Google; graphite with one amber accent and 2 px corners.
- S3: THE LIBRARY PILL IS THE SWITCHER (owner, 2026-12-06): "New library..." in it; the select, Change and `+` gone;
  choosing another library with a folder open asks once and closes the folder (Change's question, one step).
- Merge cut 2 (not this slice): SMART RENAME AND TIME SHIFT IN EVERY FOLDER VIEW (owner, 2026-12-06; reverses 2026-10-04
  #669/#675): Smart Rename disabled with more than one folder selected, Time shift across the selection.
- ARCHITECTURE.md, "Frontend": S1 rewrites the `theme.css` paragraph (two sets, the theme cookie, the fonts); S3 adds
  `chrome.js` and deletes the picker's line; S4 the icons.

## After the slice: merge cuts 1-5 (outline; each gets its own plan)

1. **The folder tree lists the disk**: Browse's Folders shows every folder under the roots with its mark (in the library,
   on disk only, indexing, new files, ignored), through `services.photos` and `shares.listing`; one head for any folder;
   the Library | Organize switch and Organize's path pane deleted. Beside On This Day's backend.
2. **Every verb on every folder**: Smart Rename (disabled with more than one folder), Time shift, Suggest, the Date Taken
   range and Name faces in every folder view; a verb that needs the index is disabled with its reason and "Add to
   library"; opening never adds. Reverses #669/#675. Beside On This Day's backend.
3. **Settings, History and Tags become pages; the rail replaces the gear**: the rail of destinations (Home joins it with
   On This Day's pages; no entry before its page exists), Status and Settings at its foot, the Light row on the Settings
   page; the gear deleted. After On This Day's pages.
4. **One bulk-edit path**: the library bulk-edit (always asks, the batch strip, undone from History); the per-file write
   queue goes.
5. **The inspector replaces the Date Taken dialog**, and native `confirm()` gives way to `dialog.js`.

## The first cut's brief (S1)

```
Task: cut S1 of docs/plans/workbench-first-slice.md, tokens + theme + fonts. Plan: docs/plans/workbench-first-slice.md
Domain: Integration and apps (load .claude/agents/tagpup-owner-integration.md); Views reviews the phone's look.
Yours: web/common/theme.css, theme-early.js, fonts.css, fonts/, settings-dialog.js/.css, dark-select.css, the four
  pages' <head>, web/activity/style.css, the manifest, tagpup/web/app.py + activity_routes.py (font route), the two specs.
Do: the token map of the plan (dark :root, light [data-theme]); the cookie read/write in theme-early.js alone; the
  "This browser" Light row; Plex 400/600 + Mono 400 with OFL.txt; delete the Google links and Activity's palette.
Sweep first: every var(--x) per page (the 15 undefined uses of the finding), every font-family, every color-scheme.
Fails: no cookie = dark; two ports share it; phone host its own; an old page open across the install keeps its look.
Tests: the theme scenario (I-next), the token guard (fails on the old code), test_dark_selects lifted; owners.py rows.
DECISIONS: dark default + light option; Plex fonts. ARCHITECTURE "Frontend" theme paragraph rewritten.
Not yours: literal colours in page stylesheets (S2), the header (S3). Report contrast ratios measured for both sets.
```

## Questions for the owner (batched)

1. **The phone (S6)**: its bar's title becomes the library pill, opening the list of libraries, and the Libraries tab
   goes. Does the phone get the Light switch now (a row on that list's screen, kept on the phone), or stay dark until it
   has a More screen?
2. **Counts in the pill**: the mock-up shows each library's photo count beside its name. Names only, as today, or counts
   (each time the list opens the server opens all six library files; a library being brought up to date shows none)?
3. **Status**: "Status" replaces "Activity" as the page's name wherever you read it (title, header, links), its address
   staying `/activity/`. Its tab icon is the dog tag with a pulse in place of the paw: in which colour (TagPup's is
   orange, TagTuner's teal; proposed: graphite with an amber pulse)?
4. **Font files in the repository**: IBM Plex Sans and Mono, three files of about 300 KB in all under the SIL Open Font
   License, committed with the licence text so the desktop needs no internet for its type. Agreed?

## As built: S1 (2026-12-07)

- The tokens as the map above says, in `theme.css`; two the map left open: `--surface-3` (the phone's fourth height)
  `#2C2C2C` dark, `#DDDDD9` light, and `--accent-hover` `#E0A11F` in both. `--text-display` (no use) deleted.
- **The old names stay one cut, as a block of aliases** at the end of `:root` (`--font-heading`, `--font-body`,
  `--radius-small`/`-card`/`-sheet`, `--badge-*`, `--accent-glow`, `--card-shadow: none`, and #3890's `--bg-card` and
  `--text-color`), each a `var()` of its new token: 116 uses in files S1 does not own (`tagpup/style.css` 47,
  `tuner/style.css` 40, the phone's `mobile.css` 18, three `web/common/*.css` 7, the two `index.html` 4). S2 moves the
  desktop's onto the new names and deletes the block; the phone's 18 (corners and badges) are Views', in S2 or S6. So the phone's corners are 2 px from S1 on.
- Scenario I17 is `tests/frontend/scenario-a-theme-chosen-holds-on-every-page.test.mjs` (pages on one jsdom CookieJar);
  the guard is `tests/test_the_pages_wear_one_theme.py`, into which `test_dark_selects.py` was folded (#782 cited there).
  The page harness runs `theme-early.js` before a page's modules, as the head does, and allows it as a page's one classic
  script.
- The fonts: `@ibm/plex-sans` 2.0.0 and `@ibm/plex-mono` 2.5.0 from the npm registry (IBM's packages of github.com/IBM/plex,
  each tarball checked against the registry's sha512), `fonts/complete/woff2`, 179 KB in all; the licence is the
  packages' `LICENSE.txt` as `OFL.txt`, kept with its CRLF (`.gitattributes`).

## Owner answers (2026-12-07)
- Phone: stays dark until it has a More screen; no Light switch on the phone in S1/S6.
- The pill's list shows library names only, no photo counts.
- "Status" replaces "Activity" as the page's name (the address stays `/activity/`); its tab icon is graphite with an amber pulse.
- Commit the IBM Plex font files (about 300 KB) with their licence text; the desktop needs no internet for fonts.

## As built: S3 (2026-12-07)
- `wireChrome({ page, beforeLeaving })` builds the mark, the page's name (an `h1`) and the pill in front of the page's `.chrome-page` slot; TagPup's `beforeLeaving` is `folder.js` `leaveForLibrary` (the folder's question, then `leaveThen`). The list is read once a page, when it first opens (or at start with no library in the address); one read at a time, so "a reply older than the last ask" has no instance and no branch.
- *New library...* goes through the same `beforeLeaving` before its dialog opens (TagPup's + was disabled with a folder open), and the library made is gone to with nothing more asked: asked after the library was made, a No left it made with its welcome mark set (#3948). The header is at least 44 px and sticky on every page, its position chrome.css's alone (#3947, #3949); `.app-content` fills the rest by flex rather than `calc(100vh - 70px)`.
- Scenario I18 is `tests/frontend/scenario-switching-library-from-the-pill.test.mjs`; `library-picker.test.mjs` deleted into it; the harness's `fromThePill` chooses from the pill.

## As built: S6 (2026-12-07)
- The phone's bar holds Back and the pill (`#bar-library`, built in `mobile.html`, drawn by `mobile-library.js` `drawPill`
  on every screen): the library's name, "Choose a library" on a page on none, its caret turned up (`aria-expanded`) while
  the list is shown. A tap is `openScreen('library')`, a step of history as the tab was: Back closes it, rapid taps make
  one step and one read (openScreen's own check); a tap with the list shown does nothing (no toggle, so a double tap
  cannot open and close it). The screens' titles in the bar (`data-title`: Photos, Photo, Libraries) went with it.
- The list reads through `listLibraries` (`library.js`), the desktop pill's read; its own copy of the reply's check went.
  It is still read each time it is shown, so a library made on the PC appears without a reload.
- The bar of tabs is three (Library, Photos, Filter) until On This Day's phone cut adds Today. A page reloaded on the
  list's step an older page's Libraries tab left opens the list, no branch: the screen stayed, only its tab went.

## As built: S5 (2026-12-07)

The job line is `web/common/job-line.js`, added last in `chrome.js`'s header: it reads `GET /api/activity/now` (Status's Now read, no new route) and says the page's own library's job first, another library's with "in <name>", "(+N more)" for the rest; it links to Status, and Cancel queue shows when this library has folders waiting. A failed read keeps the last words, greyed and "as of HH:MM:SS". Status feeds it from its own poll; a page on no library has no line. Organize's and TagTuner's index bars are gone into it; the pages' own queue followers stay (#3960). The poller moved to `web/common/poll.js`. Scenario I19.
