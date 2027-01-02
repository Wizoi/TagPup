"""Which domain owner each test file belongs to, which scenario a scenario file runs, and each file's size. Read by
tools/run_tests.py (--owner, --scenarios, --size, the per-owner line), tests/test_the_test_map.py; written like tests/tiers.py, by hand, in the commit that adds a test file.

    OWNERS     the six domain owners (docs/OWNERS.md): their charters are .claude/agents/tagpup-owner-<data, people,
               files, media, views-ai, integration>.md; `apps` is Integration and apps.
    SCENARIOS  {id: (owner, one sentence)}: a flow a person lives through. The letter of an id is its owner's (D data,
               P people, F files, C media (clips), V views, I apps). A charter lists its ids; a scenario file names the ones it runs,
               one or more (its owner is the owner of its first; test_roots_scenarios is D7 and I6).
    FILES      {test file: (owner, kind, scenario ids)} for every tests/test_*.py (the module name) and every
               tests/frontend/*.test.mjs (the file name).
    SIZES      {test file: size} for every tests/test_*.py: the most its tests reach for, in SIZE_ORDER: pure
               (Python only), sqlite (a database), subprocess (a process, or a Flask app: its routes start
               ExifTool), browser (a real server under a real page). Derived from the names the file uses and
               kept by tests/test_every_test_file_has_its_size.py, which prints the _SIZES to paste; a page
               test (node) counts as browser.
    kind       scenario (runs a flow, names its ids), unit (one module's behaviour), migration (a schema step), guard (a
               rule about the source text), unmapped (legacy: no import or name placed it; apps owns it until it is
               placed; the count may only go down, tests/test_the_test_map.py).

A file got its owner from the module of tagpup/ (or the page module of web/) it imports most, through the Scope in the
owner charter that lists it; a file naming no scope module was placed by its name or by hand. A new test file is added
to _FILES below under its owner; the guard names a file that is not.
"""
OWNERS = ("data", "people", "files", "media", "views", "apps")
KINDS = ("scenario", "unit", "migration", "guard", "unmapped")
#: Finding numbers a test file once cited and may stop citing: only a number listed here may leave tests/findings_cited.txt's set.
RETIRED = frozenset({
    745,   # the supervisor's hung-path finding: the supervisor is deleted (DECISIONS 2026-10-11); its test went with it
    80,    # migration below the baseline deleted (migration 4's face counter); its test went with it (owner, 2026-10-15)
    81,    # migration below the baseline deleted (migration 4's photo id counter); its test went with it
    82,    # migration below the baseline deleted (migration 4's stored form of a never-indexed photo); its test went with it
    83,    # migration below the baseline deleted (migration 4 with foreign keys on); its test went with it
    96,    # migration below the baseline deleted (migration 7's saved suggestions under two folders); its test went with it
    753,   # migration below the baseline deleted (migration 24's word index being made, answered 503); its test went with it
    250,   # refresh_rows' planner reading a row never read: the planner is deleted (DECISIONS 2026-10-28); its test went with it
    2427,  # the JPEG segment census's count of a LONG Orientation: the census is retired (owner, 2026-12-07); its test went with it
    1490,  # ExifTool's batch read refused then read a photo at a time: ExifTool's read arm left the product (X2); its test went with it
    271,   # a journaled write's values and clears in one ExifTool command: ExifTool's write left the product (P1 cut 2b, X5)
    282,   # the DocumentID in the same ExifTool command as the fields: ExifTool's write left the product (P1 cut 2b, X5)
    1355,  # an ExifTool write retried with -m for a minor fault: ExifTool's write left the product (P1 cut 2b, X5)
    2009,  # a photo whose XMP ExifTool calls minor takes ExifTool's write (-m): ExifTool's write left the product (X5)
    2015,  # a failed ExifTool bake logged its error below its warning: the bake is the library's, no ExifTool (X5); the
           # session's logging is the tests' oracle's alone (tests/oracle.py)
    705,   # the delete question's estimate of a share's copy through this PC: every delete is a rename into TagPup's bin
           # now, no copy to pace (linux-install B2, DECISIONS 2026-12-30 "One path for all recycling")
})

SCENARIOS = {
    "D1": ("data", "A library one migration behind, or newer than the code, is served or refused at start without losing a row."),
    "D2": ("data", "A change is one journaled step and Undo puts every row of it back."),
    "D3": ("data", "A crash between writing and done, or a restart part-way through a write, is finished at the next start."),
    "D4": ("data", "A snapshot restore puts the library back as it was, a monthly from before the library had roots included, under a running index; one below the baseline is refused."),
    "D5": ("data", "Every writer rebuilds the derived rows in its own transaction."),
    "D6": ("data", "A library's settings are its own: stamped, changed, undone, and read by the next run."),
    "D7": ("data", "The folders a library holds (roots) are stored, verified and followed through the same flows with and without them."),
    "D9": ("data", "A run nests under the run of its library that queued it and says how far it got, at most every 10 s, skipped while the library is written, never a path; one gone or another process's is left alone."),
    "D10": ("data", "A folder removed from either app takes its rows and faces and leaves its files; it is refused while it, a folder above it or a folder below it waits or is indexed in that library, never in another library holding it."),
    "D8": ("data", "A library kept at the baseline meets an additive and a destructive step: interrupted, two openers, a failing check, a backup, an older app, undoable; one below the baseline is refused untouched; the owner's library at 32 meets the real 33, at 33 the real 34, at 34 the real 35, at 35 the real 36, at 36 the real 37, and at 37 the real 38."),
    "D11": ("data", "The write audit's files read back whole after a kill cut a record short, a byte gone bad (that record passed over and said, the next ones read) and a newer format refused; a review's record read back beside the writes', what is owed a review by time and path, never by change id, and a record of a kind a newer TagPup wrote read and left out, never raised; two processes keep one library's at once, none interleaved; an audit folder that cannot be written raises nothing; the library's cap, lowered by a journaled change and undone, removes the oldest files at the next new file, never the one being written; years of saves hold only each path's stamps since its newest trusted record."),
    "D12": ("data", "Undoing a change on the library's History page: twenty lines at a time and Show more on a long journal, rehearsed then confirmed, two presses ask one undo, a group's writes newest first, stopped part-way it says what the server put back and the list shows what is left; leaving drops a rehearsal and waits for an undo being made; the page left (TagPup, the Faces page, either port) reads again on return (a tab, Back from the browser's cache) only after an undo of its library that changed something, and once beside a tag edit made since; on TagPup, Ctrl+Z and the header's Undo take back the last Ctrl+D copy or Apply All (each attempt of a Retry, newest first) by the same route, one ask to apply each that the server rehearses, a refusal or the server's error said with nothing written and Undo offered again, stopped at an earlier attempt saying what it put back, two presses one undo, Ctrl+Z while the copy's write is out waiting for it, an answer that never came said and the folder read again, another folder opened between still the same change, and a write to files only offering no Undo, saying why."),
    "D13": ("data", "Signing in: any case of the login, one sentence and one hash for every failure, five guesses a login from one address and twenty an address before a lock, two at once one guess; a session as long as the role allows, sliding, seen at most once a minute, never stretched by a clock gone back; a grant taken away gone at the next look; an older hash rehashed; an accounts file away or unreadable never open."),
    "D14": ("data", "Inviting a person: the first admin made once; a family member added, invited, signs in on their phone and is disabled, gone at the next look; an invite works once, for seven days, only the newest, two presses one password; an identity add-on finds only an account the admin made."),
    "D15": ("data", "The admin publishes a collection as an album and family see it on shelves, by day: a viewer without "
            "the hidden tag; a draft the owner's alone and 404 to family; another library's or person's album 404 as "
            "none; two publishes one album; the collection deleted takes the album while its page is open; a folder "
            "item live; a cover deleted falls back to the first; a role taken away refuses at the next request."),
    "D16": ("data", "An event gathering's file: made whole by its first write, in a folder the library picker "
            "never offers; a look before then answers nothing gathered yet, one at a file unreadable or newer is "
            "refused; a first write cut off leaves no schema and no row; two makers at once make it once and both land; "
            "an older file brought up keeping its rows."),
    "D17": ("data", "The admin asks who came in by which door: every sign-in, failure and lock holds the door the server "
            "knows it came by, whatever the request says, and an accounts file from before is brought up once with "
            "everyone still signed in, its old events with no door. An admin signs a tablet left elsewhere out, two "
            "admins press the same row and one ends it, and one removes a person's passkey but never their last way in."),
    "D18": ("data", "The admin lets someone asking to join in, invites a person whose link is shown once, and opens a "
            "person's page: signs a lost device out, removes a passkey, turns them off and on; what another admin did "
            "first is said and drawn; signing out the browser they ask from takes them to sign-in; every place says 'address', "
            "an event from before too; on a phone too."),
    "D19": ("data", "The admin finds who shares what: every public and drop link, shared collection and album, never a "
            "private one; a link stopped leaves its collection, one its maker stopped first is said; a refused sign-in "
            "is read at the door it came by, which says since when events hold one; on a phone too."),
    "D20": ("data", "The admin changes a library's settings: each says default, or set and its default; a value typed "
            "and one put back to default are named in the save bar, asked of at a tab, and saved alone; its folders are "
            "shown, changed by their dialogs with what was typed kept, never sent by Save; another library chosen gets "
            "none of it."),
    "D21": ("data", "The admin finds a setting by a word, whichever of Settings' tabs holds it, what is not saved kept: a "
            "value fixed on this PC says where it is set; recording goes off and what was recorded is cleared, asked "
            "first; the look changes; on a phone too."),
    "D22": ("data", "An update while working, then a rollback with the library open, and the update again: the older "
            "version opens a library the newer one only added to and writes it, what was added NULL in its rows and "
            "filled by the named writer once the newer is back, nothing lost; a step that destroys refuses the older "
            "version in its sentence; an undo across a step it does not know is refused."),
    "D23": ("data", "A hand-over while the new server migrates a step that only adds: the old server, which found the "
            "library current, is not refused by its recheck, and both write without losing a row."),
    "D25": ("data", "A hundred addresses guess one person's password: the person still signs in from where they signed "
            "in before, each guessing address is locked out of that login alone and a phone moving inside its /64 is "
            "one address, the guesses from new addresses held to a budget an hour; a lock is kept across a restart "
            "and a server started afresh and ends on time; a flood from many addresses holds its door's ceiling a "
            "minute, new addresses refused before any hash and the owner's phone told, while link passcodes and a "
            "signed-in confirm are neither counted nor refused; a session held guesses its person's password five "
            "times a login whatever the address, the fifth ending it and holding the login's checks while signed in."),
    "D26": ("data", "Twenty throwaway Google accounts ask to join: a relative's invite still works, a week later the "
            "relative can ask, and a turned-away account cannot ask again within the week; at most two requests an "
            "address a day and ten an hour are taken, counted from the accounts file's events; the admin turns away "
            "every request the page listed at once, and one that came after stays."),
    "D27": ("data", "A new invite starts a person's ways in afresh: an email they set themselves is no Google way in "
            "until the admin sets it, through Sign out everywhere and a password change too; the invite removes it and "
            "every Google account bound to them, keeping an email the admin set, and their own invite then works; "
            "Admin, People and My account say so, and the admin makes it a Google way in only when asked by name; one "
            "with no password asks the admin to change their email; an invite accepted with Google by one with no "
            "library yet binds them, so the sign-in page lets them in once given one; the admin's own invite at the "
            "public address binds nothing, is kept, and its tries are counted against the address."),
    "D28": ("data", "A viewer's session starts two hundred passkeys and confirms, and a crowd at the public address "
            "starts sign-ins past its share: the admin's passkey still begins and signs in at the private address, a "
            "welcome link still begins, the viewer's newest goes through, and each person holds only a few."),
    "D29": ("data", "A contributor sends the group token the admin's page used: History shows the contributor's change as "
            "a line of its own under the contributor's name, the admin's under the admin's, and each line's Undo undoes "
            "its own maker's writes alone."),
    "D30": ("data", "A contributor's session strips people and tags from many photos in a few bulk edits and takes the "
            "names off faces, and the admin edits one of them afterwards: one call undoes the contributor's changes "
            "since then, newest first, the files and faces read back as before, the admin's edit stays and the change "
            "under it is named as refused; stopped part way, the same call again undoes nothing twice."),
    "D31": ("data", "A contributor's bulk edit of 600 photos tells the owner's phone once that day, counting photos and "
            "not changes, and nothing is refused; the admin's own bulk edit of 600 and this PC's tell nothing."),
    "D32": ("data", "Two libraries hold one folder, one a root inside the other's, on a Linux server, and the owner deletes "
            "a photo in each: a whole sync of either afterwards finds nothing new and no photo moved into a kept "
            "folder, the outer library counts and expires only its own top's kept folder, and the doctor names by id a "
            "row an older TagPup made in one."),
    "P1": ("people", "A person is the id of a tag-tree node: two processes naming, renaming or merging at once leave one answer."),
    "P2": ("people", "Names, tags and faces stay in step across photo files, jobs and the CLI's journaled apply."),
    "P3": ("people", "Identify faces: a cluster is named, ignored or split, and the page shows what the server says."),
    "P4": ("people", "Name faces from tags runs as a resumable job: a restart in the middle settles, a second click does not repeat."),
    "P5": ("people", "A tree edit (new, rename, merge, move) keeps every photo, face and filing in step."),
    "P6": ("people", "Two cousins called alike under two groups are named by id; a typed bare name that fits both is refused, naming both paths."),
    "P7": ("people", "Identify Faces: ignore, assign, restore and undo, against the real server."),
    "P10": ("people", "A library on its face model: a new photo is indexed and Suggested by it, the face under the floor not made, and Name faces from tags reads its vectors by its own cuts."),
    "P11": ("people", "The same face gets the same nearest person in Suggest, Identify, the strip, the boxes and Name faces from tags, a person who changed over the years by the faces of the face's own years, an undated face by every year."),
    "P12": ("people", "A face in the background of its picture (under 2% of the shorter side the photo's row stores) is hidden by the strip and offered or named by none of Organize, Suggest, Name faces from tags and cluster-faces; on a photo of no stored size it is in the background nowhere."),
    "P14": ("people", "Editing the tags on their page (the workbench's #tags): reached by the rail on either app's port, Name "
            "faces from tags pressed twice starts one job, an edit under way goes on while another view is shown and leaving "
            "asks, and TagPup and the Faces page read their tag lists again when looked at again (a tab shown, a window beside it focused), never with no edit made, nor in a browser keeping no cookies."),
    "P15": ("people", "The Faces page in four tabs (Suggestions, Unknown faces, People, Folders): each opened from a fresh load, a saved "
            "?mode= link or the keyboard, clicked in a row while grids load (the last tab's grid alone is drawn, none stays under "
            "another tab), and Unknown faces opened while its grid is still being built: the server builds it ahead of the click, "
            "a click while it builds gets that build, a face named meanwhile is not on it, and it is drawn a screenful at a time."),
    "P13": ("people", "A clip's people are the people its frames show: seen in one frame or four, offered once by the one matrix, Apply All writes the tag and the clip's photo_people row follows, nothing of a face is stored, frames unreadable is tags only, a cancel keeps nothing."),
    "V19": ("people", "Somebody tags the open photo while its faces are shown: the strip keeps its cards, never 'Loading', until the new answer replaces them in one step, and is read again only when the save's reply lists a face of it (named by the one-face rule, unnamed by a person taken off, named again), never for a reply that lists none; a face named by its card, its person then taken off by the pill; two quick saves, another photo chosen meanwhile, back to the grid and the same photo again, an undo of the open photo, a failed read, the focus on a card, a save during a naming or during the first read."),
    "F1": ("files", "A photo write is journaled, one at a time, read back; a click three times writes once."),
    "F2": ("files", "The indexer writes nothing into a photo that does not decode; nothing is written into a folder the library does not hold."),
    "F3": ("files", "A bulk edit over many photos: dry run first, a crash or a share that stops answering part-way, then resume."),
    "F4": ("files", "A folder renamed or a photo moved is followed by sync and the watcher; sync never writes a file, and removes only a row it looked for and did not find, its root confirmed there."),
    "F5": ("files", "Two libraries holding one folder stay each their own."),
    "F6": ("files", "A row never claims more than was read: an index or a partial write stamps only what described the file."),
    "F7": ("files", "A share asleep is not missing."),
    "F8": ("files", "Just look edits a file only, and delete, rename and the recycle bin keep their rules."),
    "F9": ("files", "A run holds one map of the roots; a root moved meanwhile stops a write with a sentence."),
    "F10": ("files", "One photo whatever its path's spelling."),
    "F11": ("files", "Add a folder: it is queued, indexed by the CLI with progress, its photos' bakes read from their files under the library's keys, followed from every entry point, when it recorded a photo, by a matching of the faces it made that writes nothing, and a second run reads nothing."),
    "F12": ("files", "A photo's or a clip's fields read and written as the oracle reads them: every corpus item read, each operation written, read back, written again and undone, and a file cut short, not a photo, held open, read-only or on a share that does not answer."),
    "F13": ("files", "Every photo file a write marks done or undone leaves one audit record: a patch's header before and after, a rewrite's picture checksum from the picture check, the stamps the write's reply carries; a kill between the file and its row leaves none, and the next start's settle records it, its bytes not seen; a write that fails leaves none; a full disk writes the photo and says the record was not kept; a long save keeps its records a chunk at a time."),
    "F14": ("files", "Once a day each file a write changed since its last review is read through: a picture damaged after its write at a 64-byte stride found damaged once, said with its path and counted by the doctor until a later write's review finds it whole; one reviewed whole not read again until a newer write; a run stopped or killed part way keeps what it reviewed; a share slow to wake is waited for once and every file reviewed; a share asleep or a file busy or renamed is not reached and stays owed; two runs at once, the second refused by the job's claim; an update stops it at its next file; each library reviews its own; a big first day stops at its hour; a file another program changed, its picture as long or not, is changed and decoded, never damaged on its CRC, and tagged by a patch after is decoded, never held to the CRC from before; a clip read through, its boxes walked."),
    "F15": ("files", "A library read before reads were by grouped names alone, and one read since, read alike: an old row (each field grouped and again bare, as the rows read before 2026-11-29 held them) and a new read of the same photo and clip give the page and the gear search the same date, title, captions, tags, DocumentID, camera and lens, and so does a library of both (an index stopped part way); a clip's title and camera in QuickTime alone and a photo's camera in XMP alone are read by name; Smart Rename and the caption check read a clip's QuickTime title by field; a bulk tag, a save and its undo on an old row leave every reader as a fresh read."),
    "F16": ("files", "Somebody writes a photo's caption beside its title: a photo holding one opens its box and shows it, "
            "and is no edit (stored with CRLF too); edited and saved it names the caption the page read, and an undo from "
            "History shows it back, in a folder or a library view; a titled photo's box opens by its pencil, Enter is a new "
            "line, the pencil does not close over text typed however fast it is pressed, Ctrl+S writes it; an untitled "
            "photo's caption waits for a title the same save may give, and a title (the panel's or a card's) is not cleared "
            "under a caption, in the server's words, the two cleared together going; a caption or a title typed while a save "
            "that renames the photo is out is kept; moving off asks; a save refused as changed on disk keeps the text; a "
            "clip's box is inert; a refresh bringing a caption opens the box without taking the title being typed."),
    "F17": ("files", "The owner imports a gathering's approved photos and videos into the event folder: each lands with "
            "its approved tags, the photo's caption (one with no title, or a video's, said and kept) and the name it was "
            "sent under, its provenance written and its held file gone; the same file arriving twice at once is held "
            "once and is one candidate; a share that stops answering part way leaves the rest approved and nothing half "
            "written; an import cut off at any step (before the placed record, after the rename and an index making "
            "the row, before its fields) carries on at its recorded name without a second copy; two imports at once "
            "make one file, one row and one provenance; one set aside while it is copied leaves no copy; a placed file "
            "gone is placed again at its name; a share that misses one look is never taken as gone, the candidate "
            "approved and said; an index beginning to cover the folder part way leaves the rest approved and nothing "
            "written; a name holding ? | : or a device's name is made one Windows takes, the name as sent kept; a file "
            "sent again after its import is not held again; a folder renamed away is refused in one sentence; a name "
            "taken gets a suffix."),
    "F19": ("files", "Guests and the owner's accounts send an event's photos in: one photo sent at full size and "
            "compressed, in either order, is stacked, the larger first, each copy waiting for review with its own; two "
            "frames of a burst stay two, stacked; the same file sent twice is one candidate, its senders listed once a "
            "person; a pick of a photo the library has is never imported again and its sender credited on the photo "
            "once, with the library's DocumentID; a clip or a file cut short is not decoded again; an item picked again "
            "later is not fetched; two arrivals settled in either order make one stack; a library unreadable stops the "
            "check."),
    "F20": ("files", "The owner makes a folder for the library (an event gathering's Create folder): one level, beside "
            "the folders it holds; asked twice it makes one, the second told it is there and which; a name Windows would "
            "change, none, or a place the library holds nothing under is refused, nothing made; a parent gone and a "
            "share that does not answer each say which, never taken as the other."),
    "F21": ("files", "The folders to review are the ones the newest whole sync that saw every folder listed: the count "
            "every page shows and the list are one answer with nothing walked, after a restart and a sync of the CLI's; "
            "an Include, an Ignore, its undo and a change of the roots count at the next ask; no other reader of the "
            "sync's record says a path."),
    "F22": ("files", "The owner deletes photos quickly in the grid on a Linux server: each is renamed, never copied, into "
            "TagPup's bin at the top of its root, under the UTC day, its rows gone, two of one name both kept; one larger "
            "than the library's share of its disk, one that would pass it, and one under no root are asked 'delete for "
            "good?', nothing touched; killed after the rename, the next settle forgets it and keeps it once; past its "
            "days a day folder is removed at a delete and by the daily job, by its name and its own time, a link planted "
            "in the bin never followed and a root that does not answer skipped; a kept folder not TagPup's own (0700, "
            "its user) refuses the delete."),
    "F23": ("files", "What the bin keeps, and a NAS appliance's own folders (@eaDir, #recycle, .zfs), are never walked, "
            "listed in the Folders tab, taken by the watcher for a photo or served; a root at or under a kept folder is "
            "refused."),
    "F24": ("files", "A move to a name no file may hold never lands on a file, on Linux as on Windows: of two "
            "renames to one name the first wins and the second is refused, its photo put back; a volume that will not "
            "link is refused in a sentence, nothing copied; a Smart Rename killed between a move's link and its unlink "
            "is finished by the next start, one name left and no temporary one for the index to take for a photo."),
    "F25": ("files", "A root across two filesystems on a Linux server (a NAS dataset a year): the watcher's catch-up sync "
            "runs as the server starts, before a year's dataset is mounted; a mount a sync confirmed before is "
            "remembered, and no row under one named by no line of the mount table now, showing nothing of its own (the "
            "folder it is mounted on) or not answering is removed: the sync names it, is not in step and is tried again "
            "in an hour, as a share is; a dry run remembers nothing, and a mounts file that cannot be read removes "
            "nothing and says so; a mounted dataset and a bind of another folder of the root's disk are synced as ever. "
            "A root's very first whole sync, with the 2025 dataset not mounted, removes no row, records the mounts it "
            "sees (none, for a root with no mount), says so and is tried again in an hour; the next removes what is "
            "really gone, one undoable change; a sync whose record is not written holds again; a library added later at "
            "a root of its own is first in its turn, one at a recorded root is not; on Windows no root waits and the "
            "mounts file is never written."),
    "F26": ("files", "An index of a large folder on a Linux server while the watcher runs: reading its photos notifies "
            "nothing and no sync follows; a folder past the user's inotify watches or instances is not watched, said "
            "once in a sentence naming the limit and not asked again, the watches it took let go of; a folder made past "
            "the limit under a watched one lets go of the watch and syncs its library whole once; the kernel's queue "
            "overflowing syncs the library whole; a photo the bin lets go of, and its day folder, are no sync."),
    "F27": ("files", "On a Linux server every module of the product imports, no Windows call made until a function "
            "asks it; a photo on a group-writable folder rewritten by a save keeps its group and its mode (setuid and "
            "setgid left out), TagPup's user its owner, so the owner's file-share user reads and writes it as before; a "
            "photo whose look fails before the move is not written."),
    "F28": ("files", "After a large cleanup the owner sees on the Settings page what TagPup's bin keeps (each file's path below its day, the day it was deleted, the day it goes, its size; no picture) and empties one file, then all, each after its confirm naming the count and the size, then changes the days to 14; a second admin tab empties it at the same time: each file removed once, the second Empty held to the listing it was shown and refused, nothing removed that was not listed (a delete kept since stays); an Empty killed part-way leaves each file kept or gone, and the next listing says which; a root that does not answer is said, its files neither listed nor taken as gone; a `..` or a link in the bin is never removed through; what it removed is a run of its own in the job runs."),
    "F29": ("files", "On a Linux server the owner adds a folder on an NFS or SMB mount (or a FUSE one) as a root, or "
            "one through a link that leads there: it is refused in a sentence naming the filesystem's kind, for the "
            "Roots dialog, a new library made with its root and every folder route, nothing written; a root placed "
            "while on this machine's disk and now on a network mount is not walked, not even listed: the sync says "
            "so, removes none of its rows, is not in step and is tried again in an hour. On Windows, with no mount "
            "table, nothing changes."),
    "C1": ("media", "A clip in a folder is indexed as a row of kind video, dated by its XMP dates first, then its QuickTime ones, its vector made of its frames after the photos; the owed scan never queues it again, the folder view lists it beside its photos, and the photos beside it are indexed as before; sync follows a clip moved or renamed and reads again one whose copy went on; a clip cut short is a row never decoded, tried again by every index; an index stopped part-way makes the rest next time; two libraries holding one folder of clips keep their own rows."),
    "C2": ("media", "A clip's tags and title are written in place into its XMP, never by ExifTool's rewrite: a selection of photos and clips tagged writes both, a clip the patch cannot place is refused before anything is written, a cleared title frees its QuickTime title and its undo gives it back, a tag save undone from History puts its XMP back; a clip's Windows Tags moved into its XMP free its Windows Xtra in the same patch, a second move and a clip with no Windows Tags write nothing, and its undo gives the Xtra back; the one-time move over a library (a dry run reads and writes nothing, nor settles a change left half done; --apply refused while the app runs, --limit, Ctrl+C and a re-run continuing, a clip open in a player refused while the others go, a share away left for the next run, a tag not in the tree left as it is, the tags a clip holds kept); a write cut short is settled by its bytes at the next start (written again, cut back, recorded, or a conflict), two writes of one clip run one after the other, and the player streams it at its new size; a turn naming a clip, or a time shift over its folder, leaves its file as it was with a sentence, the photos beside it written."),
    "C3": ("media", "A clip of a folder the library holds is Smart Renamed with the photos (a day's selection, its button, a Save after its title), the name it had kept first in its XMP, undone from History; a clip the patch cannot place keeps its name with a sentence while the photos beside it are renamed, a rename stopped part-way and run again renames with the names kept, a second library finds it by the name it kept, and a clip of a folder the library does not hold keeps its name."),
    "C4": ("media", "A clip is deleted as a photo is, renamed into TagPup's bin whole, its vector, frames and poster with it, its stream refused while it is deleted; one larger than the bin's cap (deleted.cap_percent) is deleted for good only once the owner confirmed the warning naming it; one held open, or not looked at, is left with its row and a sentence."),
    "C5": ("media", "A clip's Date Taken is written into its XMP dates (xmp:CreateDate only where it holds one), every QuickTime header's creation time (movie, each track, each media; at its own width, local time written as UTC) set with it in the one patch, each box given back by the undo, and no header written without its XMP date; a date no header holds (before 1904, after early 2040, not to the second) refused with a sentence, nothing written; its row and the library's order following; undone from History, the old xmp:CreateDate given back; refused outside the library while the held clip is dated; a date save cut short settled by its bytes at the next start; a clip whose file holds no date dated by the date in its file name (never its folder's, never a photo's), a real date or a date saved winning, and a clip with no date at all keeping no year (the owner dates it by hand); the one-off that wrote the name's date into the clips' XMP is deleted (change 8261, undone from History as a save is); the one-off writing each clip's Date Taken into its headers (a zero header, or one the owner's list names, the 8 to 10 hours it keeps left out; a dry run, --limit, Ctrl+C and a re-run continuing, refused while an app runs, a clip dated since its listing or holding the date already not counted written, a gone file and a share away said, a date no header holds refused and counted, one change undone from History)."),
    "C6": ("media", "A tag-tree rename, merge or retire of a tag a clip holds rewrites the clip's XMP with the photos, its row following, and the tree moves once every file is rewritten."),
    "C7": ("media", "A clip of an old format (.wmv, .mpg, .avi; an .mp4 of MPEG-4 Part 2 under its own name) is converted to H.264 and AAC in an MP4 as one change of History that is never undone: its row followed to the MP4, its title, tags and the name it had carried into the copy (its Windows Tags the tag tree holds among its tags, the copy holding no Xtra and read back before a renamed original goes; a Windows tag it cannot carry refuses it, named), its Date Taken kept in the copy's XMP and every QuickTime header, ffmpeg carrying none (a camera's .mov; an iPhone's dated with its zone, the zone in the XMP alone; an .mp4 or a .wmv dated in its XMP, its headers zero after ffmpeg; a .wmv's creation time never made one), the original deleted for good last (never binned); a conversion cut short at any step is settled at the next start, its copy on its disk before it was recorded (a power cut finds it whole); ffmpeg failing, or a copy its disk will not take, leaves the original and no temp; an original that cannot be deleted is kept, the copy in place, for the next settle; a second conversion of one clip is refused before ffmpeg runs; a clip another program writes while Convert reads it is refused CHANGED, nothing planned; the panel's Convert and Make smaller (MP4) by id answer at once with a ticket the Activity strip lists and Cancel stops, a second click and a stale stamp are refused, a shrink no smaller is withdrawn, a button that is not the clip's plan is refused."),
    "C8": ("media", "A video played in the browser: a range answered with its bytes and capped, one that cannot be answered refused with the size, sought back and forth quickly, closed half way without holding the file, renamed while it plays ending every stream short, a share that stops answering ending the stream within its wait and the next ask answered 503 at once, an id a video in one library and a photo in another; the cards and the record say which are videos; a clip the browser cannot play (an older format, a picture it does not decode) says what it needs to play, ffprobe bounded on a share gone silent."),
    "C9": ("media", "A clip in the grid shows its poster frame, its middle frame, kept as a photo's thumbnail is: made once (two cards at once one ffmpeg run, a folder scrolled fast at most three at once), found again by its stamp, made again once renamed or changed, its last poster shown once its file is gone; a clip cut short or a machine with no ffmpeg answered the placeholder and nothing kept, a share asleep one bounded look and no ffmpeg; `thumbs warm` making the posters ahead."),
    "C10": ("media", "A clip's fields are read by the library from its boxes as ExifTool reads them: the shapes live clips hold (a packet with no wrapper, two item lists, headers of zeros, Apple's eng-US keys beside a udta copy) and a title in udta's (c)nam, a clip cut short or holding a box that does not fit read up to it with a sentence, a share that stops answering deciding nothing, a clip over 4 GB read by its headers alone; the camera's make, model and EXIF of each census class and each camera box (CNTH, Canon's uuid, MVTG); nothing written."),
    "C11": ("media", "A folder of clips indexed and a clip's save read take every field the clip reader reads from its boxes, ExifTool reading no clip: a file whose first bytes tell a clip and whose name tells none (a HEIC saved as .jpg) is refused alone, an older format refused with one sentence; each class of the libraries' clips indexed as ExifTool's read recorded it, a save's read sending ExifTool nothing; a share that stops answering mid-index leaves that clip and every later one unread after one wait; a clip the reader cannot read whole, or whose XMP is in RDF's old form, fails alone, saying why, the clips beside it read."),
    "C12": ("media", "The owner reviews the videos a gathering's senders sent: a phone's HEVC .MOV and an .MP4 show a "
            "poster and play as they are, the first ask answered at once; a camera's .MOV no browser plays is "
            "converted into the holding area, never the event folder, and the import copies the original, what was "
            "made of it removed with it; a clip cut short is said once and not read again at every ask; two asks at "
            "once make one conversion; a clip let go while it converts has its ffmpeg stopped and nothing made of it "
            "left."),
    "C13": ("media", "An HEVC clip this browser does not decode is played from its copy, made once on the owner's "
            "click, kept through a save, removed with its row: two clicks or two pages make one copy; two libraries "
            "holding the folder make a copy each and neither 404s; a tag saved, or a delete, while it is made stops "
            "the making first (never refused as held open), and a clip another program writes meanwhile has its copy "
            "dropped and said; an update's drain stops it, said and made again; a share that stops answering or a "
            "full disk is a 503 with nothing half written kept, and a crash's temp is swept; a path is refused and a "
            "clip that plays as it is is said; nothing is written into a photo folder."),
    "V1": ("views", "A view lists each photo once, in the owner's order, with its count; a clip by its XMP date first, then its QuickTime one, a date of zeros no date; under the Photos / Videos filter its photos or its clips alone, the source's whole count beside."),
    "V2": ("views", "A typed search ANDs its words and ranks nothing."),
    "V3": ("views", "Suggest, and the analyse-only run, from start to end: a folder's photos and its clips, a clip offered tags alone (its frames read when it has no vector, why it could not be said on its entry and tried again), Apply All patching a held clip's XMP in place and Undo taking it off, a clip only looked at kept nowhere and left unwritten beside the photos written; a face named after the folder was analysed offered at the next start on the photos already analysed that show the person, a photo analysed since not analysed again, a face named while a run goes offered by the next run."),
    "V4": ("views", "One process at a time has a model on the graphics card; the waiter is told who holds it."),
    "V5": ("views", "The navigator's counts are the photos under a node, each once."),
    "V6": ("views", "The server goes idle: models, vectors and caches are let go, and the next ask loads them again."),
    "V7": ("views", "Select all minus the excluded: the tally, the folders and a bulk edit read the same photos under the caps, and under the Photos / Videos filter the same clips."),
    "V8": ("views", "A write elsewhere makes the open view and the cached scan read again."),
    "V9": ("views", "Vectors and suggestions follow their photo through rename, settle, rotate, delete and undo."),
    "V11": ("views", "A library made on the new face model is refused the old one, nothing written, nor in a dry run."),
    "V12": ("views", "A library switches to SigLIP 2 SO400M once the new model's vectors are made for its photos, refused with the counts before, and its undo held to the same share; each library then searches by its own model's vectors, a run on the model it began with."),
    "V13": ("views", "The new photo model's vectors are made for a library beside its own (embed-photos): a dry run that writes nothing, a run stopped and run again that makes only the rest, a batch one write, a photo removed meanwhile given no row back, a photo edited meanwhile stamped as it was opened, a file that does not decode tried again, a drive not connected stopping the run with a sentence, two libraries holding one folder each by its own run, the turn on the card taken before the list is read, a running server giving its kept turn to the run and its next Suggest on the switched model; then the switch from the command line (set-photo-model), refused before, passes as one change of the journal, and its undo puts the old model back."),
    "V14": ("views", "After the switch, the old photo model's vectors and Suggest's words under it are retired (retire-photo-vectors): a dry run that writes nothing, the own key's vectors and words kept byte for byte, one change a key whose undo is refused and the undo of the switch refused with the switch's sentence, a run stopped (or an app started) and run again as the same change, a switch back beside the run ending it, a photo removed meanwhile, and a library whose own model does not hold its photos refused."),
    "V17": ("views", "The owner measures Suggest's neighbour cut for clips on a copy of a library, nothing written to it and no model loaded: a clip matched on its best of five frames against its frame 0 alone, the share of the neighbour slots clips take and the tags offered at each cut, held out by photo and by folder, ids and counts only."),
    "V20": ("views", "Somebody takes tags off the open photo by its pills: each x is one write of the photo in the queue, asking nothing, one at a time in the order clicked; the pill stays until its write answers, then goes; a removal and a save around it keep both; a failed write keeps its pill, says why without the next write saying over it, and offers Retry while the next removal still goes; another photo opens once the photo's write answers, showing its own tags; Ctrl+D copies what the photo before holds; the photo's Delete waits for its removal; a pill taken off by the keyboard leaves the focus on the next pill or the add box."),
    "V27": ("views", "Somebody moves on from a photo while its save is still out: the move waits, and a wait longer than a moment says so over the photo, never flashing for a save answered at once and never taking the focus; presses made meanwhile move once, the last asked; the note clears itself when the save is written and the move goes once; a save that failed with its text still in the panel asks as before and does not move; Escape or Stay here lets the waiting move go."),
    "V18": ("views", "Somebody works the main page by the keyboard alone: Tab reaches every control the mouse does, in reading order, nothing unseen (a closed dialog), the file list one stop, an opened dialog holds the focus and gives it back."),
    "V21": ("views", "Somebody presses Refresh on an open folder: it is synced first and its list read again once, the status line saying what was found and whether the full check that removes a gone file started, ran already, or could not; three presses during a slow answer send one, another folder opened meanwhile drops the answer, a sync that fails or is refused still reads the list and says so, and unsaved edits are asked about before anything is sent."),
    "V22": ("views", "Somebody edits a folder's selection in Organize -- Add tag, a pill's Apply or Remove, a suggestion chip -- as a library view's: asked every time by name and count, Cancel sending nothing; one request of the paths as the folder lists them, the folder read again after; while one is out the controls say the busy sentence and a click asks nothing; a click while the question is open asks nothing more, two clicks on one pill make one request; a photo changed meanwhile is among its errors; a folder the library does not hold says files only in the question and the end sentence; more than 5,000 refused with the sentence; an answer that never comes says the edit may still be written."),
    "V23": ("views", "On the phone page somebody walks Folders, Keywords, People or Dates down one level at a time and Back up one at a time, to the list of libraries at the top and never off the page; Show these photos and a search of words open the grid on that view (a folder with its subfolders); a section that could not be read says so with Try again, a slow reply never draws over a newer one, two quick taps open one level, an empty search does nothing, and an address naming a view opens its photos; the TagPup page's Name step address, for a folder too, says it is named there."),
    "V24": ("views", "On the phone page somebody opens a view of tens of thousands of photos and scrolls through its thumbnails: only the window in view has its cards asked, the next as it is scrolled to; the order or Photos/Clips chosen reads the view again from the top and a reply for the order left is dropped; a clip shows its play mark and a stale photo its badge; a tap opens the photo, two quick taps one step, and Back is the grid where it was left with nothing asked again; ids or cards that could not be read say so with a Try again that works, and an empty view says why."),
    "V25": ("views", "On the phone page somebody taps a thumbnail and looks at the photo large, swiping left and right through the view: rapid swipes go as many photos on in one step of history, the first and last go no further, a photo whose card is still being read waits for it and a reply for one swiped past is dropped, a tap zooms the file whole, and Back after the swipes is the grid with the card swiped to in view; a missing file, a picture or card that could not be read and a clip that will not play each say so and the swipe goes on; under the picture its facts (Date Taken, a title clamped to three lines with more, the people and keywords as chips, Edit) and, pulled up, the rest: a photo with no date or no keywords, 40 keywords, a clip and a record that could not be read each say what they hold, a swipe is refused while the sheet is up, rapid swipes read the facts one at a time, and a phone on its side keeps the picture's height."),
    "V26": ("views", "On the phone page somebody opens a photo's Edit sheet and adds and takes off people and keywords, "
            "each one path's change with no stamp; rapid x taps each have their own Undo and an Undo in time sends "
            "nothing; a swipe, Back or the page going sends a removal still waiting, even one "
            "behind a Save still out; the title and Date Taken save with the stamp read, a Save refused while the "
            "folder indexes is read again and sent once more (not one with a Date Taken), the photo left meanwhile or "
            "not, a file changed on the PC is "
            "never written over and the text typed is kept, a dropped connection says so, a title or date left by "
            "Back is put back when the sheet opens again, and Close with text typed asks."),
    "V28": ("views", "Somebody marks rows of the navigator's tabs in Filter mode, any of, must or not: the marks are one "
            "search the server reads as said (two people ANDed, one NOT another, a tab's any of ANDed with a year, a folder "
            "with its subfolders, nothing found), the address read back (Back, a bookmark, one naming a tag deleted since) "
            "gives the same marks, and a search made elsewhere (words, an Any-of list, Within's union of two tabs) marks no row."),
    "V29": ("views", "Somebody turns Filter mode on and clicks rows: off it is Browse, on is remembered; rapid clicks on one "
            "row cycle its mark in one place of the history and the last leaves it once; Ctrl-click sets any of; Back and a "
            "bookmark give the marks and chips, a tag deleted since struck through; a filter finding nothing keeps its chips; "
            "Clear all, the search box's Clear or the toggle clicked twice before Back arrives goes back once; a list past "
            "the server's cap is refused with a sentence; unsaved edits in the open photo ask before any mark."),
    "V33": ("views", "Somebody tags the photos of a folder just added while the index writes its own fields into their files: a save refused as changed on disk is read again and sent once more naming what the page read, the server writing it when the file's tags and caption are as that, the status line saying so; tags changed by someone else meanwhile, or the bake writing again before the second send, are refused again: the refusal as before, nothing merged and no third send; a photo the page no longer lists, or read again gone or unreadable, is not sent again; the next photo or folder opened meanwhile waits for it; from the refusal until the second send is answered it waits in the page, the write line saying so and closing the tab asking, refused again it waits for Retry until written or dismissed; a caption that renames the file follows the rename; two refusals in a row each go once more; a library view's photo, a grid card's title, Carry forward, a suggestion taken and the Edit Date Taken dialog's (its base naming the date the page read; another program's date refused, #3425) the same."),
    "V34": ("views", "Somebody edits a folder's selection and moves on while it is written: another folder asks nothing and the edit's end leaves it as it is; another page asks Stay (first) or Leave, a second way out while it is asked waits its turn, and Stay says how the edit ended."),
    "V30": ("views", "On the phone page somebody moves between its screens by the bar of tabs at the foot: a page on a "
            "library opens on Today, one on none shows the list with no bar; signed in at either remote door, "
            "My account is the last tab, two quick taps open /account once and one Back returns to the screen it was "
            "tapped on, at this PC's own door or before /api/me says who is signed in there is none, and no Review "
            "(a step left naming it after an update opens Today); each tab is one step of history however "
            "fast it is pressed and none for the tab shown, Back walks back through the tabs to the page's first step, "
            "Library from a level of Browse opens its top, Photos the view the Grid showed last or the whole library, the "
            "Photo screen has no bar, Filter opens its sheet over the Grid (Back closes it, a second Back leaves the Grid), "
            "and a phone turned keeps the bar and the screen; Light ticked in Settings' This browser row on the same "
            "host, the phone page opened next wears the light set on Today, its menu sheet, Library, the Grid, a photo "
            "and the slideshow, words on a scrim legible in both, and a browser that chose nothing is dark (#5596)."),
    "V31": ("views", "On the phone page somebody filters the library from the Filter sheet over the Grid: two people and a "
            "keyword marked any of and a keyword tapped round to not are one search, its chips above the grid; rapid taps "
            "on one row cycle it in one place of history and a reply for a mark left is dropped; Filter over a group's, a "
            "keyword's or a person's photos opens over the same view, its rows marked any of, nothing read again, the first "
            "mark making it a search in the same place; Back closes the sheet "
            "keeping the filter, a second Back leaves the Grid and Forward gives the marks back; a chip taken off after "
            "the sheet closed stays off through Forward and Back; a reload on the sheet's step and Back keeps its marks; a "
            "row tapped as Show closes the sheet keeps its mark; a filter finding nothing "
            "says so with Remove and Clear all, 0 photos and Show not pressable, and Videos over marks that find only photos "
            "says the kind finds none and offers Both; an address naming a deleted keyword gives "
            "a struck chip; another library is another page with no chip of the first; a section that could not be read "
            "says so with Try again; a filter at the server's cap refuses one more with its sentence and reads nothing; no "
            "cover is asked under the sheet; six chips at 320 px are one row scrolled sideways."),
    "V32": ("views", "Somebody adds a folder from Organize, or from Manage folders in either app, and works on it at once: "
            "the page follows the library's queue whoever queued it from what the header's job line reads of what runs "
            "(its reads the only reads while the index runs; at its end the index's status asked once), a Suggest run "
            "meanwhile carrying the index's progress; it "
            "follows on in a view of the library and back in the folder, where the list kept from before the index is not "
            "shown; when the index ends the Library pane's folders, the open folder and the open view are read again and "
            "the status line keeps the index's closing sentence; rapid folder switches send one ask at a time and read "
            "again only a folder the index holds, a scan out at the end reads again as it lands, a reply for the library "
            "left is dropped, the open folder second in line is read again at its own end only, an index that starts and "
            "ends between two reads is seen to end by its run, a cancelled index reads nothing again, and what runs refused "
            "mid-index says nothing wrong and the end is seen at the next answer; the Faces page reads its list again and keeps "
            "the closing sentence with its Re-examine. The Folders tab names the folder at once, under the folder above it, marked queued "
            "with 0, then indexing with its count filling while the tab is on screen, then its count alone on the same "
            "row; a cancel takes it off, another library's queue never shows, and the filter and a click find it as any "
            "folder."),
    "V36": ("views", "On the phone page somebody writes a photo's caption from the Edit sheet: a captioned photo opens "
            "the box under the Caption toggle, a caption stored with CRLF no edit (Close asks nothing, Save sends "
            "nothing); a caption typed is sent with the caption read as its base, a title saved alone leaves the caption "
            "as the file holds it; a caption changed on the PC is refused twice, the text kept, its box open; Back keeps "
            "a caption typed as a draft that Edit puts back with its box open, the toggle tapped twice does not close it "
            "over the text, Close asks; a clip has no toggle; a caption with no title and a title cleared under a "
            "caption show the server's sentences, nothing checked before sending; emptying both is saved; text typed "
            "while a Save is out is kept."),
    "V37": ("views", "The owner opens On This Day's window of a date in every past year and its grid: Feb 28 of a year with no "
            "29th shows a leap year's 29th, the week of Dec 30 runs into the next January, a pile of scans dated to a 1st "
            "leaves the day and the week and stays in the month, a window in a search or a union is read as the grid reads "
            "it, an empty one is empty, and the count is the list."),
    "V38": ("views", "The owner opens Today on the device's date: one card a past year, newest first, a burst one pick, the "
            "photo with most faces first and the hero (never a clip), five picks and how many more, the year's most common "
            "title; the same date twice the same; a sparse library widens to the week, the month, the nearest day, a library "
            "of this year alone its busiest days in turn, each saying why; two libraries each their own; a date or scope "
            "that is none refused; TagPup opens on it as Home when its address names nothing else, a reload stays, a deep "
            "link opens its own page, a slow first reply leaves the page usable, Back from a grid opened from it returns."),
    "V39": ("views", "The owner looks at Today's cloud: each person and keyword counts what its grid opens (the window and "
            "the item), what is particular to the day leads and the counts toggle puts the most photos first, an item on "
            "one photo shows nothing, a group of people and a hidden tag stay out, 30 on the desktop and 15 on the phone, "
            "a tag new since the last ask is weighed against the library as it is now; two libraries each their own."),
    "V40": ("views", "Somebody opens a branch of the Folders tab: each folder on disk under it, or the library's roots, listed "
            "once with its mark -- held, new files, on disk only (a folder of folders too, its count 0), ignored, queued then "
            "indexing then held as the queue moves, a folder spelled in another case held --, nothing added by looking; a "
            "share that does not answer refuses the branch with its sentence, a folder that stops answering is marked so "
            "and the share is waited for once; Windows refusing it 403, a folder gone 400; another library's rows and "
            "queue are not this one's marks; a folder of 1,200 folders is one listing each and one read of the library."),
    "V41": ("views", "Somebody goes down the Folders tab of a library with roots: it starts from the roots, a branch opens "
            "from the disk with each folder's mark and count, the library's tree merged under the same rows (one row for "
            "two spellings, a year holding held folders counted, a folder outside the roots still a top); a library with "
            "no roots keeps its tree; opening a branch three times while it is read is one read; a share that does not "
            "answer keeps what was drawn and says so, opened again it asks again; the queue moving reads the open branches "
            "again; 2,000 folders drawn through the cap; a folder on disk only opens from the disk, the year its view; "
            "All photos above the tree opens the whole library, highlighted while open, and Back returns."),
    "V43": ("views", "A viewer signed in away from this PC is not shown a photo carrying the library's hidden tag or a tag "
            "under it: not in the grid, a count, the navigator, a search, a tally or On This Day, and its file, thumbnail "
            "and face answer 404 as an unknown id; a contributor and this PC see it; the owner changing the tag, or tagging "
            "a photo, while the viewer's page is open holds from their next request; a library with no such tag reads as "
            "before."),
    "V85": ("views", "In a library with a hidden tag, a photo's file is changed by another program while its row does "
            "not say so yet: a viewer's grid, photo panel and bytes follow the row, the panel reading no file, until the "
            "next sync -- which withholds all three of a photo tagged hidden, and shows a tag, caption or name taken off "
            "as gone."),
    "V86": ("views", "The admin's first `docker compose up` on a NAS with no face files fills the models folder from the "
            "Hub at the pinned commit and starts TagPup with the faces said missing; the three files dropped and `up` "
            "run again copies them, each detector's SHA-256 said; every `up` after holds the folder offline and asks "
            "the Hub nothing, and the hub reads it offline as it reads its own cache; a fill cut part-way, a planted "
            ".bin, link or folder, a file that is not its pin, a download that never ends, a drop its group could "
            "write, one that cannot be listed and two fills at once each end as planned."),
    "V42": ("views", "The owner shares a day of Today as one picture: a photo, a year or the window, square, phone or wide, "
            "the year and how long ago alone unless the date, the caption or names are ticked for that share, the file "
            "named with neither name nor caption, a clip its poster, tilted as the wall (none under Calm), nothing written "
            "on the server; a picture that cannot be read or opened makes no file; rapid changes paint the last, rapid "
            "presses share once, a share sheet closed is not a failure, the print shown large stays under it; the phone shares the "
            "story's year and Back closes the sheet."),
    "V44": ("views", "The owner opens Recent after a day out: the newest folders on the stage and the rest a wall of cards "
            "that open their folder in Browse, Back returning; Last 12 is remembered and Show more asks the next page; a "
            "cloud item narrows the folders, pressed again shows all, a narrowing to nothing says so; Slideshow shows a "
            "folder's photos large and Escape closes it, a folder of clips alone offers none; a slow read answered after a "
            "second ask is not drawn, a read that fails says so."),
    "V45": ("views", "A person keeps collections: the rail's Collections lists their own in this library, one opened shows "
            "its folders (one gone marked, with Remove) and its photos, with Slideshow and Remove; a slow reply for a "
            "collection left is not drawn; this PC with no admin says the server's sentence; another library's page asks "
            "its own; the panel says which hold the selection beside one icon (the open photo's too) asking it as one "
            "checklist: part-ticked where a collection holds some, left alone unless changed, Favorites a row, an untick "
            "takes them all out (30 selected, 12 in Favorites: all 12 out), a write refused part way says those done, "
            "rapid clicks ask once; "
            "a folder's Actions menu adds the folder to one picked or made, the server's count said, rapid clicks one write; "
            "the owner shares one with family, Can view or Can add, one write a change, and Shared with me lists those "
            "others share, opened with Remove only on what the person added and Added by under it, desktop and phone."),
    "V46": ("views", "A person hearts a photo into their Favorites on the phone, with Undo, and opens Favorites from Library; a person keeps collections on the phone: the Collections tab lists their own, a tile opens one to its "
            "folders (one gone marked) and photos with Slideshow, Back returns, a folder opens live in the Grid; a reply "
            "landing after another tab or Back is not drawn; a photo's Add to... adds it once however fast the taps, to "
            "one picked or a new one, the server's count said."),
    "V47": ("views", "After a day out the owner taps Recent, the phone's tab beside Today: the newest folder large with its "
            "title, dates and count, the cloud's chips in a row and a card a folder; rapid presses are one step and one "
            "read, Back is Today; a card opens the folder's own photos in the Grid and Back is Recent drawn at once; a chip "
            "narrows the folders and Show more asks the next of them; Slideshow and Share as the desktop offers them; a read "
            "that fails says so with Try again; a slow reply after a newer ask is not drawn; another library is another page."),
    "V48": ("views", "The family look at the albums: the rail's Albums shows the band named for the library, the newest "
            "album large, the owner's drafts and the shelves; a title with markup is text, a cover gone the server's "
            "fallback; a viewer sees no edit controls; another library is another page; an album opens to its header "
            "in its style, its people and its photos by day, with Slideshow, and Download sends one original at a time."),
    "V49": ("views", "The owner publishes a collection as an album: Publish as album makes the draft and opens the "
            "editor, the title checked as typed, a cover changed from the album's photos, the style switched and the "
            "preview following; rapid clicks on Publish are one request at a time, only what changed is sent, and the "
            "album opens; a viewer at an editor's address sees the album as family do."),
    "V50": ("views", "Picked for you: the album's photos best first for its cover and header in one answer (faces the "
            "detector is sure of, sharp, bright, near the prompt; a header wide), with a reason, the editor drawn first; "
            "on a share that is away, in a library with no vectors, with the model still loading or the card held by an "
            "index it still answers at once, the prompt made afterwards; a hidden photo never suggested; Publish writes "
            "the top pick once, null meaning pick for me; Pick again from two tabs is one answer."),
    "V51": ("views", "The family look at the albums on the phone: Albums is the first tab, the band named for the library, "
            "the newest album large, the person's own drafts and the shelves of covers scrolling sideways, the person's "
            "picture at the top opening My account; rapid taps on a tile open one album, one step and one read, its "
            "header in its style, its buttons, people and photos by day in three columns, a photo the slideshow, "
            "Download the ZIP; a viewer sees no drafts; a reply after another tab is not drawn; another library is "
            "another page."),
    "V52": ("views", "The owner gathers a wedding and the guests' shots from outside its window are offered as folders: "
            "an afternoon from three guests is one new folder said in the gathering's zone, five photos from one "
            "person nothing (one person by drop and by Google is one), an afternoon inside a folder's days that "
            "folder's, of an event's shape, of two the one taken nearest; a "
            "year-long backfill of 60,000 is one cluster per event-like day in one pass; undated or settled ones "
            "never; another library's gathering refused."),
    "V53": ("views", "The owner approves an event's gathering in its own grid on the TagPup page: its address opens it "
            "with each card's mark, who sent it on hover, the folder's own photos In folder, the Show and Set aside chips, "
            "Date Taken alone and nothing of the library asked of a candidate; rapid clicks on a mark sent one at a time, "
            "the last press winning; a duplicate said Already in the library and kept anyway; a card saved in another "
            "tab said Imported; a selection kept while a fetch adds more; a bulk Reject longer than the window; the "
            "arrows stepping over the candidates; a candidate opened large in the library's zoom, never a tab, a "
            "video's clip playing over its poster and stopped by an arrow or Escape, K deciding nothing under it, F still "
            "hearting the open photo under its own zoom; a refusal said with the cards as the server holds them; a finished "
            "gathering's cards without pictures, read-only; a decision pressed before leaving goes to its own gathering."),
    "V55": ("views", "The owner starts a gathering and the page draws the server's own replies, made by the real routes: "
            "a gathering created, a second Create of a folder with one not finished answered with its id, a Create "
            "refused; a planned folder's first Save finding a folder at its name, and that folder chosen as the "
            "gathering's; OneDrive added by the gathering's dates and by a chosen folder; a Google session made, and "
            "refused for a connection to sign in again; a drop link made."),
    "V56": ("views", "A guest drops photos and videos into an event's gathering from a phone: the drop link's page asks the "
            "passcode (a wrong one said), then the name; files picked at once are sent in parts, at most three open, "
            "each with its bar; a begin told to wait (429) asks again, a part whose answer a dropped connection lost "
            "goes on from the server's offset, an upload removed after an idle quarter hour is begun again, a pass "
            "a day old asks the passcode again; a file refused is said by name with the server's sentence; a link "
            "closed mid-upload stops it, said; an unknown or closed link's page is the plain 404."),
    "V58": ("views", "The owner jumps a view to a month by the date strip on the grid's edge: each month's count is its run "
            "of the view's own id list, in the list's order either way, the undated after them; equal dates across a "
            "month's edge; the Videos filter and a viewer's withheld photos counted out; a cut list's months sum to the "
            "ids sent; no strip in another order; a photo dated afterwards is in the next read."),
    "V59": ("views", "The owner reopens a gathering whose folder the library holds, in TagPup's own grid (kind gathering): "
            "the folder's photos marked in_folder, an imported candidate once as its library photo, the new candidates "
            "by their ids negated, no id twice, one total order across equal times either way; Show and Set aside narrow "
            "it on the server; finished while open it answers what it held; another library's gathering, a union or a "
            "search holding one refused; no gather file yet is an empty view."),
    "V60": ("views", "The owner saves and ends a gathering from its head on the TagPup page: its counts and dates as the "
            "server holds them; Save pressed fast makes one import; Cancel asks with the dialog's words and sends one "
            "cancel, one ended in another tab said so; Change dates sends the dates typed in the zone typed and says how "
            "many fall outside, nothing deleted; Finish with kept ones unsaved asks to save them first or let them go; a "
            "library switched mid-gathering is another page: nothing of A reaches B, and B's head is B's own."),
    "V61": ("views", "The owner selects a gathering's sources on its Select step on the TagPup page: a gathering with none opens "
            "on Select, the cards with their services' logos and the summary (the OneDrive cards: V68); Google's picker in one named window, its poller never sending again, a window closed "
            "with nothing picked stopping it; a source fetched read every 4 s, on after Google's poller stops; the step "
            "staying on Select as the first candidates land; a connection to sign in again said, the accounts read once; "
            "the drop link made here for the days chosen shown with Copy link and Show QR (its note with no public name), "
            "none of it once the link is made again elsewhere, Close link asked then sent; step 2 shown done once a source "
            "brought photos in, never for a drop link's uploads; a library switched "
            "mid-gathering is another page: nothing of A's sources, presses or link reaches B."),
    "V62": ("views", "The owner works through a gathering's near matches in the compare overlay with rapid key presses, "
            "the last press winning and none lost, a pair's other frame decided elsewhere meanwhile shown as the "
            "server holds it, then switches library mid-overlay and nothing of A lands on B; and gives a candidate "
            "a title and caption from its card's pencil, Close letting an unsaved edit go."),
    "V63": ("views", "The owner names a new gathering's folder on its Name step on the TagPup page: a new folder made by its "
            "first Save, a folder the library has with its days from its photos, or a backfill; Next pressed fast makes "
            "one gathering, opened in the step's place; a folder with a gathering not finished opens that one, a folder "
            "standing at the new one's name is offered; the library's folders unread said, a path typed still taken; a "
            "reply after the step was left draws nothing, and a library switched mid-step is another page; a backfill "
            "saved into its suggested folders, two Saves into one new folder sending one and the folder taken "
            "elsewhere offered to save into; Choose the folder after a Save found it gone."),
    "V64": ("views", "The owner follows Gather photos for this folder and the rail's Gather on the TagPup page: the folder's "
            "Name step a step of history, its gathering not finished opened in its place, else the folder chosen with its "
            "days (more than 3 said to check), its gatherings unreadable said; the rail's Gather the Name step with the gatherings not finished, a "
            "backfill too; a library switched on the folder's step takes none of it, another library holding the folder "
            "answers its own; the workbench's old Gather addresses go to the same place, a gathering oldest first as every "
            "way in opens it; a contributor told Gather is the admin's; the rail follows the view opened in the page, its "
            "Gather on an open gathering opening the Name step; a Ctrl-click on a listed gathering is the browser's."),
    "V65": ("views", "The owner works on the gathering page's layout on the TagPup page: the Name step with no navigator, one "
            "heading and no select-all box, an index ending while it is open asking nothing of it; To anchored to From "
            "on the Name step and in Change dates; a gathering opened while a source fetches shows one strip above the "
            "photos with the Showing menu, the count of what it shows and the set aside named, and the fetch's line on "
            "every step; rapid choices, the last winning; a reload keeping the choice; a folder's view after it with the "
            "navigator back and no strip; a gathering with no Selection details panel, nothing counted for it, and "
            "a folder's view after it, quickly or not, with the panel back counting its selection; the select-all "
            "box always labelled, Select all or N selected, in a folder's view and in a gathering."),
    "V66": ("views", "The owner presses the size toggle L, M, S and L again in a library view: the cards take each size's height, rapid presses ending at the last."),
    "V67": ("views", "The owner gathers from two Google accounts on a gathering's Select step on the TagPup page: a card "
            "each naming its account, no account select; picking in B's card runs B's source alone, its line on B's "
            "card, A's result kept; A's picker still open when B is pressed stays in its own window; rapid presses on "
            "both cards start each once; one account's refused ask said on its own card, naming it and the press that "
            "picks again, until that card is pressed; an account removed meanwhile keeps its result with no verb; "
            "Connect another Google account opens Settings in a window of its own, an admin's alone, the new card shown "
            "on focus with no reload."),
    "V68": ("views", "The owner brings in a gathering's OneDrive photos on its Select step on the TagPup page: a card "
            "per Microsoft connection naming its account and folder, one verb Bring in new photos, no count or chooser; "
            "presses sent fast or while its photos come in start nothing new; a connection waiting for its folder "
            "chooses it once (Use Camera Roll, or Choose another folder and Use this folder), a second choice refused "
            "and said; the same account connected again for another folder is a second card; a past folder source "
            "(gathering 4's) shown under the card with no verb; back from a sign-in, its sentence said on Select once "
            "and taken out of the address."),
    "V69": ("views", "The owner opens the TagPup page's menus in a narrow window: a gathering's Showing menu by the grid's "
            "left edge and its head's menu by the right edge open whole, in the window and the grid's column, clear of "
            "the details panel, under their buttons; the window narrowed or the grid scrolled while one is open, it "
            "follows; the two opened and closed fast, the open one beside its own button; a library view's Sort by and "
            "Actions open as they did."),
    "V70": ("views", "The owner reads where a gathering's candidate came from on its card in the TagPup grid: its source's "
            "logo (Google Photos, OneDrive, the guest link) in a corner of its own and an (i) opening its details in the "
            "page (who sent it, from where, taken, size, decision), whole on screen by the window's edge and at a phone's "
            "width; presses fast on several cards' (i) leave one open, the same (i), a press outside or Escape closes it, "
            "never opening or deciding the candidate; K, X and U while it is open decide nothing and close it; Enter on "
            "another card opens it over them and puts them away, so one Escape closes it; a card drawn again keeps it, the "
            "view left takes it away."),
    "V73": ("views", "The owner approves a gathering in TagPup's grid in a real browser, on the desktop and on a phone that "
            "chose the desktop page: no two marks of one card lie one over the other at each card size (S, M, L), each "
            "within its picture (the select box, Near match, the source's logo and its (i), the decision, a clip's play "
            "mark, the pencil; the folder's own clip changed on disk: In folder, its heart, \"changed on disk\"); the play "
            "mark and Near match show; the (i) of the card by the right edge opens its details whole on "
            "screen, two (i) pressed in quick succession leave the last one's open, Escape or a press outside puts them away."),
    "V71": ("views", "The owner finishes a gathering at its step 4 on the TagPup page: the strip reads Name, Select, "
            "Approve, Finish and the head's menu has no Finish; step 4 says what was saved, the kept ones not saved, the "
            "undecided let go and the open guest link's uploads, as the server counts them, its grid the Saved; Save 2 and "
            "finish pressed fast sends one finish and shows it done; a Save cut short leaves it open, the count read "
            "again, why said, the button still there; nothing kept is a plain Finish; a finished gathering is read-only."),
    "V72": ("views", "The owner chooses a new gathering's kind on its Name step on the TagPup page: three cards in a row in "
            "the owner's words, each with its icon, one radio group, A new folder chosen as the dropdown's first choice was; "
            "a card pressed, reached by the arrow keys round the ends, or Space or Enter on it shows its fields alone; "
            "presses fast leave the last; a name typed stays while another card is chosen and Next sends the chosen card's; "
            "stacked at phone width; each open gathering's kind as its icon, named, on the open list and in its header, "
            "read from the reply as it is now; a library switched on the step is another page with its own step."),
    "V74": ("views", "The owner chooses a new gathering's kind in a real browser, on the desktop and on the phone's Desktop "
            "view: three cards each with its icon drawn, side by side on the desktop and stacked on the phone, the step "
            "and its fields within the screen; taps between the cards fast leave the last chosen, and Next goes on with it."),
    "V75": ("views", "A folder's photo never analysed says, in its AI Suggestions box, where Photo Analysis is started, "
            "with a button that sends the same start; before the run is known, while one goes and for a photo with "
            "suggestions the box says nothing of it."),
    "V76": ("views", "The card's use is read from nvidia-smi beside this process's turn: its memory used and total and "
            "the processes on it, this process's reserved memory only when torch is already loaded; nvidia-smi "
            "missing, failing, hung past its deadline or saying [N/A] gives no figure and says why, never a zero."),
    "V77": ("views", "The open photo's header is one row: Back, the heart, Add to collections and the menu a tight group of one height and equal gaps at the left, the title beside it, Delete the rightmost control; a hidden control leaves no gap. The open photo fits the window at 390 (Desktop view on a phone), 700, 1000 and 1440, over the sidebar under 1,100 px, its menu and first fields whole and reachable, beside the sidebar again when widened; Selection Details opened and closed twice fast ends closed with the focus on Details."),
    "V78": ("views", "A tile pressed while its folder's thumbnails still load from a slow share opens its photo at once: the "
            "grid (desktop and phone) fetches four pictures at a time and lets them go under the open photo, so the page's "
            "own requests always have a connection; Back and another tile, and rapid presses, open as fast (#5637)."),
    "V79": ("views", "A family member texts an iCloud shared album's link and the admin adds it to a gathering on its "
            "Select step, on the desktop and on a phone: the field hides the link as a password, a word pasted by mistake "
            "is refused in the dialog with the field kept, the album's card is named as Apple names it; Fetch says what came "
            "in, an album its owner turned off and one answering empty each said; a candidate's details name who sent it, the "
            "album and the admin who added it; the link in no request address and never shown again."),
    "V80": ("views", "The admin goes through Status's tabs, on the desktop and on a phone: by a click and by the arrow keys, "
            "each asking only for what it shows; reloaded on one it is still there, and Back leaves the page; an old bookmark "
            "opens the tab that holds its section now, an unknown one Now; flipped between Jobs and Resources while an update "
            "is installed, the tab says since when it was not read, keeps its last answer and reads again."),
    "V81": ("views", "The admin reads the doors and the version on Now, opens a library's row and syncs it, asked first; "
            "opens another's while it runs and presses the first again, which sends nothing; the sync over, the row says "
            "how many folders wait. Needs attention's Review folders leads to them in that row: one included, one ignored, "
            "each sent once, and one made since listed after a Sync now. On a phone a row is a block."),
    "V82": ("views", "The admin watches Resources, on the desktop and on a phone, while an index has the graphics card and a "
            "suggestion holds the models: the card's tile says whose turn it is, connections stand near their ceiling, a "
            "figure not read says so; Unload models now is refused with who uses them, then lets them go once it ends; on "
            "Logs each log says how many errors it holds, and one followed while it is rolled over says so."),
    "V83": ("views", "The admin opens the Faces page on a phone: the library picker, each task tab with its count, and the "
            "Show Matched switch overlap none another and each lies inside the window, the page "
            "does not scroll sideways and the panes fill the rest of the window; at 1440x900 the header stays one row."),
    "V84": ("views", "A contributor's session starts Suggest on every folder the library holds, one after another, and "
            "nine bulk edits: their second Suggest and their second batch, running or waiting, are refused with one sentence "
            "naming no folder, library or person; three people under way leave the admin's slot, the admin's phone at the "
            "public address counting as one of them; the owner's Suggest still starts, and the owner's bulk edit waits behind "
            "one of theirs, never nine."),
    "I1": ("apps", "Switching library in the middle of a folder shows no card of the first."),
    "I2": ("apps", "A write through a server update is waited out and not repeated."),
    "I3": ("apps", "An update by a launch and by an install hands one server over to the next without killing its work."),
    "I4": ("apps", "A library one migration behind is served at start, and a request for one being migrated gets 503 at once."),
    "I5": ("apps", "A page loaded against the real server, not a fake one."),
    "I6": ("apps", "The same flows with and without roots, end to end."),
    "I7": ("apps", "The CLI, the MCP server and the server act on one library at once."),
    "I57": ("apps", "The owner looks at Task Manager with the server, an index and Claude's MCP running: each commits "
            "only the math threads it uses, the MCP one and the server and the CLI four, set before numpy loads as "
            "the installed copy starts them; a number the owner set is kept, and the index the server starts is "
            "given the server's."),
    "I8": ("apps", "A page save from a stale record is refused, not overwritten."),
    "I9": ("apps", "A page's saved scan of an older shape is read again, not trusted; a write's reply reaches every scan "
                   "this browser keeps of its photos (a subfolder's, a parent's), and one that cannot be written back is forgotten."),
    "I10": ("apps", "A background run that failed overnight says, from its row, what happened and what to do next; TagPup's own work in the way never asks."),
    "I11": ("apps", "On a machine without ffmpeg (or with one that does not run) the server and the CLI's index runs start nothing and say what to install; an install says so and leaves the old server running."),
    "I12": ("apps", "Refresh on a folder syncs it through the library's walk, and a file it finds gone starts the whole sync once, which removes it or follows its move; pressed again while that walks, a share that does not answer, another process's run and a server with no runner each sync or start nothing more and say why in Run now's words."),
    "I13": ("apps", "In Organize somebody selects photos and clips of a folder and clicks Delete: the library view's delete, by path, asked once by the server's count; the folder is read again, the deleted leave the list and the selection and the open photo among them closes onto the next; one a share or an error left stays, a clip stopped for it plays again only if it stayed, another folder or view opened meanwhile is untouched, one delete at a time on the page, and in Just look the button is inert with its sentence."),
    "I14": ("apps", "On a phone the owner opens TagPup's phone page: an address naming no library opens the one this browser opened last while the server lists it, else the list; Back goes up a screen; another library is the phone's page on it; a server updated meanwhile says so in the banner; a list that could not be read says so with Try again; a slow first reply never draws over a newer one; a link to the desktop page opened on a phone, at either door, opens the phone's page at the link's view, and Desktop view is kept until Mobile view forgets it."),
    "I15": ("apps", "Somebody tags photos, saves one photo's title and tags, or shifts photos' Date Taken by some minutes, "
            "and the page sends it to the one entry point of a write of photo files: one envelope whatever the op, a "
            "shift journaled as a time shift; an update stopping the batches begins nothing; two "
            "writes at once both land, one after the other; a photo on a share that does not answer is its error at "
            "once and the others are written (one that stops answering part-way ends the change there, what landed listed); a stale record, or an id now naming another file, is refused 409 and nothing is written; a photo "
            "of a folder the library does not hold is named by its path alone."),
    "I16": ("apps", "The test runner answers an ExifTool command it has seen for the same bytes, arguments and ExifTool from "
            "what it kept, starting no process, with the same answer and bytes as ExifTool's; a changed ExifTool, config "
            "or scratch in the way is a miss; two processes at once, an entry cut off by a kill, the cache deleted "
            "mid-run each end with one whole entry; a file's dates are never kept; the kept answers stay within a cap; "
            "TagPup itself never replays."),
    "I17": ("apps", "Light chosen in one page's Settings holds on every page of this browser: The Faces page on the other port, "
            "the Activity page and the page loaded again open light, a tab already open keeps its look until loaded "
            "again, the phone's host keeps its own; no cookie or any other value is dark, the system never asked."),
    "I18": ("apps", "Switching library from the header's pill: rapid clicks open one list and one read, a read that fails "
            "says so with Try again, the list waits out an update, two choices before the page leaves make one "
            "navigation, a folder open is asked about once and does not go with the switch; Status has no pill."),
    "I19": ("apps", "The running job in the header: a job that starts while a page is open shows on the line and its end "
            "clears it, the page's own library first and another's by its name, a read that fails leaves the last line "
            "marked old, a hidden tab asks nothing, Cancel queue forgets what waits; Status names each library."),
    "I20": ("apps", "Opening a library's workbench page (/<library>/workbench/) on either app's port: the header names "
            "the library of the address and every request goes under it, the hash chooses the view and Back changes it, "
            "a hash or a library naming nothing says so, an address naming no library goes to the page that chooses "
            "one, the page's files are never kept so a reload after an update is the new version's, whose banner says "
            "so; no library may be called workbench."),
    "I21": ("apps", "Moving between pages by the rail: TagPup, the Faces page and Status show the pages there are, the one shown "
            "current, each app where the server says; a move to another page asks what the pill asks, No stays, rapid clicks "
            "and a click while it asks make one navigation to the last; Home (On This Day) is the first entry, opens over "
            "TagPup's page by its address, and is TagPup's from the Faces page and Status; the phone has no rail."),
    "I22": ("apps", "Changing a library's settings on its Settings page: every group of the library on either port, "
            "a locked group opened by ticking each consequence, rapid saves post once, a read that fails says so with "
            "Try again and a late reply is dropped; leaving with a change not saved (another library, the rail, Back) "
            "asks Save, Discard or Stay, a save in flight is waited for; a library just made opens on it, Manage "
            "folders over it once."),
    "I23": ("apps", "The page asks the owner something in TagPup's own dialog, never the browser's: a question with "
            "choices, a sentence, a name typed; Enter takes the primary, Escape cancels, the focus goes back to what "
            "opened it, rapid clicks ask once, a second question cancels the first, the page left sends nothing."),
    "I24": ("apps", "Agents start the test suite in several worktrees at once, on a machine short of commit: one run at a "
            "time, the next waiting and saying for whom; at most four files at once, fewer as the free commit shrinks, "
            "none below its floor; a test hung is ended at its timeout; the run killed mid-file leaves nothing running; "
            "a test process that loads the search code holds megabytes, not gigabytes; the run writes down what it "
            "used, two lanes at once each file its own, a file that leaves a server listening a leak naming it, its "
            "process and its port, a clean file's reaper none, and a look that fails or a card with no nvidia-smi said, "
            "never a zero, the files running on."),
    "I25": ("apps", "Family reach TagPup through a proxy at the remote door: a stranger is sent to sign in (a forged "
            "identity header changes nothing), a viewer sees the grid, Today and a photo by its id of the library they are "
            "granted and no other, nothing this PC's alone and no file by its path, whatever the role; disabled, or "
            "signed out in another tab, the next request is 401; a server update keeps them signed in; the accounts "
            "file gone is 503, never open; a proxy pointed at the owner's own door is refused, and that door is as it was; "
            "their pages show only what their role may do and ask nothing the door refuses, nothing editable while the "
            "role is not known, and learn of a changed role at the next refusal."),
    "I30": ("apps", "Family browse away from this PC and what they look at is recorded: two people at once fold into "
            "their own rows, a photo of the hidden tag never counted for a viewer, nothing with recording off or at "
            "this PC's own door, a full queue dropping and counting, the first write of a day folding detail older "
            "than 90 days into months and forgetting a photo the library no longer has; the page counts a card seen "
            "after a second in view, never a fly-by, and sends one batch as it goes."),
    "I31": ("apps", "The admin sees what family look at on the Usage view: Popular's counts, areas of interest, quiet "
            "areas and photos ranked, People with their days, counts and edits (a disabled or deleted person marked by "
            "login), one person's folders and recently opened; recording off stops new rows, clearing one person removes "
            "only theirs; a viewer or contributor is refused; no usage file is a sentence, an unreadable library says so; "
            "the page draws only the last ask's reply."),
    "I26": ("apps", "Managing who may sign in, on Admin's People: the admin account made on this PC once, never at the "
            "remote door; family added with a role per library and a one-time link that works once; two admins adding "
            "one login make one; the last admin is not disabled; a role changed or taken away, everyone signed out; a "
            "library renamed leaves a grant naming none, shown so; an accounts file unreadable is 503, never nobody."),
    "I27": ("apps", "A relative invited by link taps Use a passkey on their phone and is signed in with no password, then "
            "signs in on that phone with Face ID in a fresh browser after a restart; a person adds, lists and removes "
            "their own passkeys; a disabled person's, a ceremony answered twice, another origin's or relying party's, an "
            "expired one, another person's and a clone's all fail with one sentence; two tabs at once both work; an "
            "accounts file of version 1 is upgraded as the remote door starts, its people, passwords and sessions kept."),
    "I28": ("apps", "A family member manages their own account from My account, reached by the rail's Account or the "
            "phone's account button (no name in the rail to spill): their name changed asking nothing more; a new email "
            "asks their password and is refused when it is someone else's; a new password asks the current one, guessed "
            "only as often as a sign-in, and signs out their other devices while this one stays; Sign out everywhere "
            "else; nobody's account but their own, and only from TagPup's own pages."),
    "I29": ("apps", "The owner pastes the Google client's id and secret on this PC and sets a relative's email; the relative "
            "taps Continue with Google and is signed in, sent back where they were; the wrong Google account asks for an "
            "invite and they try again; an unverified email, another audience, an expired or forged token, a wrong nonce, "
            "a state used twice or from another browser, the admin at the public door and a disabled person all fail with "
            "one sentence; a double tap, a restart in between and Google not answering are each handled; the secret is in "
            "no reply or log."),
    "I33": ("apps", "A person keeps collections of photos and folders in a library: two tabs or rapid clicks adding "
            "one photo keep one item; a photo deleted drops out; a folder is live and, renamed outside the app, "
            "shows missing with Remove; another library holds its own; another person's id is 404 as none; a "
            "viewer makes one and is not shown a hidden-tag photo in it; this PC keeps them as the admin's; each "
            "person hearts photos into their own Favorites, listed first, made by the first heart and again after a "
            "rename; the owner shares one with family, Can view or Can add: a member adds and takes out only what "
            "they added, the owner alone renames, deletes and picks members, a viewer member never sees a hidden-tag "
            "photo or folder a contributor added."),
    "I34": ("apps", "The admin makes a public link of a collection at this PC and a stranger opens it at the public door "
            "on a phone: the pictures frozen when it was made, at most 2,048 px and nothing of their files; a guessed "
            "token 404 and thirty refuse the address; no other photo, item or link reached; a photo hidden, deleted or "
            "taken out after sharing 404; revoked, expired or its collection deleted 410, a copied image address too; "
            "noindex and no referrer on every answer; the token in no log line nor the file; a second view reads no "
            "photo file; a share asleep asked again; nobody but the admin makes one."),
    "I35": ("apps", "A stranger on a phone opens a public link's page at the public door: the band, the title, who "
            "shared it when the link says so, the count and the grid, its pictures asked under the address's limit and "
            "asked again when refused; the page's data holds no key the options did not allow; its preview card is the "
            "pup; it loads nothing outside /s/ and the common theme; an ended link's page says it ended; a passcode "
            "link's data and pictures 401 until its passcode, five wrong locking it for everyone (the sixth refused "
            "even when right), twenty from one address refusing it, the pass good for its own link, two in one browser."),
    "I36": ("apps", "The admin shares a collection: Make link gives the public door's address, never this PC's, and a "
            "stranger opens it; the collection opened says how many photos Update link would add, the hidden ones not "
            "among them; photos dropped into a shared folder wait for Update link, which keeps the address, and the "
            "stranger then sees them; two Update presses at once are one after the other; a link revoked from the list "
            "or whose collection was deleted while its sheet is open is told ended; a viewer is told to ask the admin; "
            "Admin's Sharing revokes a link and shows the ended on asking."),
    "I38": ("apps", "The owner sets the Google and Microsoft clients on this PC and connects their own two Google "
            "accounts and a relative's OneDrive, picked at the service; signing one in again as another account is "
            "refused and keeps it; a token revoked at the service makes it 'needs sign in'; removing one revokes it at "
            "Google and drops its token; a replayed callback stores nothing; the public door answers none of it; no "
            "reply carries a token, a code or a secret."),
    "I39": ("apps", "The owner gathers an event's photos from connected accounts: a Picker session stopped half way and "
            "fetched again takes nothing in twice; a token expiring mid-fetch is refreshed; two sources sending one photo "
            "make a duplicate; a source removed while fetched stops after its item; approve, then import, lands the "
            "photo in the event folder with its sender; each write's reply held for the Gather page's test; the owner "
            "chooses a OneDrive folder (root, subfolder and parent, past 200 children, not connected, sign in again, "
            "Microsoft away) and it fetches only what is directly in it, on an event's gathering only near its dates "
            "(a stop part way going on with nothing twice), on a backfill's all; by default a OneDrive source is the Camera "
            "Roll and its folders by the window, a stop going on in the folder it stopped in."),
    "I40": ("apps", "A gathering's fetch meets a service that fails and each source stops alone, said: a download cut "
            "off part way stops its source for Fetch again while the next is fetched; a photo whose Date Taken is no "
            "date is dated by the service; the library away while a cut-off fetch is checked is said and the sources "
            "go on; a source removed while its service is away is not written over; an error no one foresaw stops "
            "its own source alone."),
    "I41": ("apps", "The owner makes a drop link for an event's gathering; guests at the public door give their names "
            "and send photos and a video in chunks, one cut off and resumed from where it stopped, two at once; a "
            "link closed mid-upload keeps none of it, but a file its guest was told was sent reaches the review; a "
            "Finish while one is taken in closes the link, says how many and ends on the next press, a guest "
            "sending every few seconds never holding it off; a file named .jpg that is no photo is refused; a passcode "
            "guessed too often locks the guesser; the admin's routes are not served at the public door."),
    "I42": ("apps", "The owner gathers one event from every source and files the keepers: a guest's photo, PNG and video "
            "sent at the public door, one cut off and resumed, are tagged, approved or turned down and imported into "
            "the event folder with the name each was sent under and the guest credited, then Finish closes the link and "
            "lets the rest go; a photo and a smaller copy from Google and the same photo from a relative's OneDrive "
            "stack with the larger kept and filed once, both senders credited, and a copy of a library photo is "
            "credited on it; a relative's OneDrive folder into a backfill is offered a folder per afternoon, the "
            "files' own dates winning over the service's, and one afternoon filed into the folder of its day; the event folder renamed outside "
            "the app refuses the import in a sentence until it is back."),
    "I43": ("apps", "The owner cancels a gathering: a backfill holding a kept, a pending, a turned-down and a duplicate "
            "photo lets go of every file, kept ones too, closes its guest link and keeps what was decided as the record; "
            "a new gathering brings the same items again; cancelled while its fetch runs, the end is written first, "
            "nothing taken in after it and the files let go once the fetch stops; two presses end it once and let "
            "nothing go twice; Cancel then Finish and Finish then Cancel are told how it ended; a kept photo whose "
            "import copied its file stays with it, said; an update cut off after the end lets go on the next end asked "
            "or the next start; a guest's chunk as the link closes is refused and none of it kept."),
    "I47": ("apps", "The owner names a gathering's folder at its start as a new one: nothing is made until the first "
            "Save, a second gathering naming it is refused, one standing there is offered; Cancel before a Save leaves "
            "nothing; the first Save makes it, adds it and files into it, and an update cutting a Save off mid-way, "
            "replayed once, or two Saves at once still make one folder; one made there by someone else is said, never "
            "filed into, until chosen; the share away at Save is said, nothing made."),
    "I48": ("apps", "The owner runs a done source again: after keeping, turning down and saving some of its photos "
            "and widening the dates, their own press on the done OneDrive source brings only the photos not "
            "gathered already, every earlier candidate's decision, date and status as it was; the page's asking or a "
            "read never runs a done source again; narrowed and run again nothing is deleted; two presses while it "
            "runs are one run; cut off part way, the next press goes on; Google's again is a new Picker session."),
    "I49": ("apps", "The owner gathers an event while an open backfill holds the same Google picks and OneDrive photos: the "
            "event's Google card names the backfill holding the picks it skipped and how many, never 'sent before'; "
            "OneDrive's source brings only the photos not held and says who holds the rest; a page listed "
            "again after a stop counts its skipped items once; the backfill finished, the cards say it ended and the "
            "owner's own press brings in only what it held, every earlier decision as it was."),
    "I58": ("apps", "Two admins, the owner at this PC and a second at the private door: the second lists none of the "
            "owner's connected accounts, and signing one in again, removing it, its OneDrive folders looked at or "
            "chosen, a Picker session added or asked for and Fetch each answer as for one not there, no service and "
            "no fetch asked; the owner's gathering opened by the second shows its sources as another admin's, never "
            "the account's name, and the owner still lists and fetches; an admin lowered or turned off loses their "
            "connections, revoked at Google once and the token dropped even when Google does not answer, the owner's "
            "untouched; a lowering refused removes nothing."),
    "I59": ("apps", "The owner at this PC opens a gathering in a real browser, on the desktop and on the phone: the gear "
            "beside its source cards opens Your accounts whole on screen with their Google and OneDrive accounts, each "
            "row and its buttons within it, and Escape puts it away; a second admin at the private door opening the "
            "same gathering sees each source on the owner's connections as a card of its own, its result and no verb, "
            "named by who connected it and never the account, and their own gear lists none of the owner's accounts."),
    "I60": ("apps", "The admin at the desk, signed in at the private address, makes a link for a phone on My account: the "
            "phone opens it at the public address, makes a passkey there and lands on the photos a contributor, and "
            "days later signs in there with it, capped; the admin's password, other passkeys and session stay. The "
            "link taken at the private address makes nothing; a second link ends the first, a second tab is told it "
            "no longer works, it expires at 10 minutes (mid-ceremony too) and ends with the admin lowered, disabled, "
            "invited again or signed out everywhere; a capped admin, a contributor and an old sign-in make none; "
            "its token is no invite; a public door's passkey is capped wherever presented and counts for no last "
            "admin."),
    "I61": ("apps", "The owner at the private address, an hour after signing in, adds a passkey: asked to confirm it's "
            "them in place, their password confirms the session and the passkey follows, asked again 10 minutes on; "
            "the confirm opens a phone link, an email and the Google client, whose own refusals still answer; a "
            "passkey of theirs confirms once, a sign-in's ceremony never confirms nor a confirm's signs in; five wrong "
            "passwords end that session and lock the login; a capped session is never offered the box; a confirm "
            "moves no 90-day end and counts for no other session; the Google-only person is offered no way; an "
            "accounts file of version 5 is brought to 6 as the remote door starts. On the page, the box 'Confirm it's "
            "you' opens in place (Add a passkey, Add a phone, the Users page's email): a wrong password is said in it "
            "and it stays, the one that ends the session goes to sign in, Google alone is offered Sign out, a plain "
            "refusal opens none, two presses give one box, a refused prompt after it says to press again."),
    "I108": ("apps", "The admin opens Resources while a gathering's drop uploads and a snapshot writes, and presses Look "
             "again from two tabs: a row for every folder TagPup fills on its own, its size, files, oldest item and its "
             "disk's free space, the holding row naming each gathering a held file waits for (a file two relatives sent "
             "to two gatherings under each, a held file no gathering wants said so); a folder of thousands cut at the "
             "bound, 'at least'; a folder that cannot be read says so, never 0; a file or folder gone mid-walk passed "
             "over; Downloads under OneDrive never walked; the answer kept, Look again walking now, two at once walking "
             "once; nothing written by looking."),
    "I63": ("apps", "The admin opens Status while an update is handing over, one library is held by another process and one "
            "library's share is asleep: both replies come at once, say which version runs, which is installed and what the "
            "update waits for, the doors with who is signed in at each, and a row for every library, the held one's "
            "saying so and the share's root not answering; a record of a server that is gone is no listening door, the "
            "accounts file unread is said and never 0, and nothing is written by looking. A contributor and a viewer are "
            "refused, and at the public door neither is there. An install's hand-over keeps how long it took, past the "
            "next start."),
    "I64": ("apps", "A share sleeps overnight: in the morning the admin has one item for it, not one a library or a run, "
            "and the same one until each run that met it is made good. A failed run, the share, a person asking to join "
            "and an installed version are four; a dismissed warning stays gone and leaves the four, and each settled "
            "leaves the others. An unread accounts file, a held library or unread records are said beside the count; "
            "every action is a page or a route there is; the overview's cards fail one at a time and write nothing."),
    "I65": ("apps", "The admin opens the workbench on Admin's overview: what needs attention, counted on every page's rail, "
            "and a card a page; goes into each page and tab and Back, a card a step and a tab none; every old bookmark "
            "opens the tab its view became, its query kept, and a library just made Manage folders. A setting not saved "
            "is asked of at a tab, and Stay puts the address back; another library chosen is the same place there. A "
            "count that could not be read is the last one marked, never 0. A contributor and a viewer see no Admin and are "
            "told it is not open to their role, nothing of it asked."),
    "I66": ("apps", "The owner looks for who changed something without knowing the library: every library's changes are one "
            "list, newest first, each naming its library, a write in chunks one line at its last chunk; narrowed by who, what "
            "and when, and undone in its own library. One library being synced answers; one held or gone is named, and the "
            "rest are listed. What people looked at is counted by days, someone's day in two libraries once, a folder of one "
            "name in each its own line, a photo no longer held not at all; a look writes nothing."),
    "I67": ("apps", "The admin, on one library, sees a wrong caption written in another and undoes it from its line: the other "
            "library's photo is put back and its open pages told, the page's own library untouched, also when both hold a "
            "change of one number; refused, the line says why. Another library chosen keeps the filter; what people looked "
            "at is two lists over every library, and one library's whole when it is chosen, at a phone's width too. A "
            "contributor still sees and undoes only their own."),
    "I68": ("apps", "The owner taps Admin on the phone's My account at the private door and lands on the overview, then connects "
            "a photos account from Settings and lands where they began; a connection begun before the update comes back to "
            "the address it left, which Admin's table sends on; the card is shown to no contributor, viewer or public-door "
            "admin, and the return address stays one of the server's own."),
    "I69": ("apps", "A family member left their account open on a borrowed tablet: on their own phone at the public address, "
            "My account lists where they are signed in, this device first, and one press signs the tablet out while the "
            "rest stay; an admin does the same at the private one. Two presses are one request, one gone already is said "
            "so, a list that cannot be read stops nothing else on the page, and nobody's device but their own is listed "
            "or ended, whoever the request names; no reply holds an address."),
    "I106": ("apps", "A relative's phone, signed in an hour ago, is in someone else's hands: from My account they press "
             "Sign out on the relative's laptop, then Sign out everywhere else, again and again; each asks Confirm it's "
             "you over the page and the laptop stays signed in, until the relative's password confirms and it is "
             "signed out once. The device in use and one gone already ask nothing, nor does anything in the 10 "
             "minutes after signing in; the admin at the public address is told to sign in again there or use the "
             "private one, no box. At "
             "the private address, an hour after signing in, the admin's own page in Admin, People asks the same box "
             "before Sign out ends their tablet, and before New invite link resets a relative's ways in; another "
             "person's sessions end with nothing asked."),
    "I70": ("apps", "A package is added to the runtime list or the locks are made again: GitHub's runs install the "
            "CPU lock and the test lock over it, a server the CUDA lock, and they are one list: each name pinned within "
            "its bounds, nothing a list does not reach, the same pins and hashes but torch's build; every module tagpup/ "
            "imports is on the runtime list and nothing only the tests, tools or scripts import is."),
    "I71": ("apps", "A feature's last stage end starts the release of main's tip and GitHub makes a prerelease of that commit: its programs and locks "
            "and nothing else (no tests, no data, no file left untracked), a manifest and sums that agree with the files, "
            "refused when the zip lacks a program, the same bytes built twice; only a run of main in this repository "
            "releases, and nothing but the owner's click marks a release latest."),
    "I72": ("apps", "A server installs a release: the zip whose hash, attestation (this repository's release workflow on "
            "main), members and inside manifest all hold, and whose schema opens every library, is unpacked whole under "
            "its name, anything else refused before unzipping; a crash or a full disk mid-unpack or mid-build leaves no "
            "version and no ready environment, removed at the next run; two at once take turns; a second version with "
            "the same lock uses the first's environment."),
    "I73": ("apps", "The server is installed from a release, with no checkout: the zip's own version, its environment built "
            "from its own lock once per lock and its --check passed before current.txt names it, against a data folder, "
            "no launcher written; a fourth release removes the oldest version and the environment no kept version "
            "uses; an install cut short after the unzip leaves the version before; a full disk, a home that is no data "
            "folder, GitHub not answering or another install install nothing and say why; it runs on a bare Python."),
    "I74": ("apps", "A newer release is published while the owner works: within ten minutes the server downloads, "
            "verifies and unpacks it, builds its environment and runs its check, and it waits staged, nothing switched; a "
            "download cut half way, a restart mid-download or a wrong hash leaves nothing and is tried again, said after "
            "three in a row; no network changes nothing; two more releases while one is staged take the newest, never "
            "the one between; a release no newer than the running one is never taken; a library below the newest "
            "release's baseline takes the newest release it opens first, on the latest channel too, however many "
            "prereleases came since; two checks at once are one; held, it asks nothing; a release whose check fails here "
            "is not staged and the one staged before stays; a drain mid-check stages nothing unchecked, and neither it, "
            "a hold nor an install under way sets the failures in a row back; a staged release withdrawn, or one a "
            "library restored since cannot open, is no longer staged; only a release updates itself."),
    "I78": ("apps", "A newer release waits staged while the owner runs a bulk edit: the server switches to it only once "
            "nothing runs, saying meanwhile what it waits for, and the host starts it at once, the version before kept "
            "to roll back to; the machine restarting after any step of an update starts the old version or the new, "
            "never half of one, and loses no staged one; a release that migrates is taken when idle like any other; two "
            "switches at once are one; a hold pressed while it drains, an install by hand since and a library the "
            "release cannot open switch nothing and work goes on; the check's own run never holds its switch off."),
    "I101": ("apps", "A relative opens a photo, its thumbnail or a page of the library while the share the photo is "
             "on is away or drops mid-read, or the admin away from home opens Activity with a library that cannot be "
             "read: they are told one fixed sentence with a short reference, never the share's address, the home's "
             "folders or the photo's path, and the server's log holds the detail under that reference; at this PC the "
             "owner is told the detail as before."),
    "I102": ("apps", "A flood of refused requests at the public address while nobody watches leaves its count, a line "
             "a minute in a log of the process's own: by the address asked at, the status and the rule that refused "
             "it, never the path asked, the ten addresses that asked most and the rest as others, errors in the same "
             "line; the server's own log is left as it was, two processes write a file each, and a file untouched for "
             "a year is removed."),
    "I97": ("apps", "A security fix is staged while something pokes the public address every few seconds and a "
            "relative looks at photos: a visitor no session names a person holds back no update, a guest's drop "
            "upload mid-chunk is not waited for and the switch's end cuts it, and the relative holds it back, across "
            "a restart, at most a day from the first time it was held back (a day the admin held updates is not "
            "counted), after which it switches anyway, waiting for what they have in flight."),
    "I100": ("apps", "A relative opens a page at the private or public address, through the real server: its module "
             "scripts (as many as the desktop page imports), a grid's screen of covers and its JSON asked all at once, "
             "the same while strangers hold the address, and a folder's grid over a browser's six connections, are "
             "every one answered. An invited relative's sixteen requests slow inside the app at the "
             "public address, while the owner works at this PC and strangers hold its sign-in page: this PC's pages "
             "answer every request, the relative's are worked on a handful at a time and the rest wait their turn, a "
             "second relative there gets the address's remainder and one at the private address that address's own "
             "share; only past the wait is a request told the server is busy (never as an "
             "update), and a photo sent, dropped half read or failing frees its place at once. While the requests "
             "waiting their turn at the public address and remote browsers' idle connections fill every connection "
             "the remote doors' server holds, this PC's page answers at once; an interrupt (Ctrl+C, the update's "
             "switch) or one door's loop failing stops every door, no port left held."),
    "I99": ("apps", "A flood at the public address; the owner runs the CLI's close at this PC: the next public request "
            "is answered one short sentence as plain text before any accounts read, a relative signed in through it "
            "is signed out at the private address too, the private address and this PC keep working, a second server "
            "and a restart find it closed; the admin at the private address closes it and confirms before opening it; "
            "reopening, asked first, brings back no session; a close cut after its switch file is finished once by "
            "the next start, and a switch file that cannot be looked at is closed."),
    "I115": ("apps", "The PC changes Windows sessions and the public address stops answering: the owner's phone hears "
             "of it once, after the third look, and again only after it has answered; an address that answers, one "
             "the owner closed, and an install with none are never told."),
    "I98": ("apps", "Thirty requests to join arrive in an hour, then a sign-in is locked: the owner's phone hears of the "
            "requests a few times, the last saying that kind is paused, and still hears of the lock; an ntfy server "
            "that does not answer delays nothing that tells, a full queue dropping and counting; the server and topic "
            "are set at this PC alone, by the CLI asking the running server, and appear in no answer and no log line; "
            "a disk running low reaches the phone once, with its free GB alone."),
    "I79": ("apps", "The admin opens Status on a server the host started and sees what its update check last found, the "
            "release staged and what it waits for; presses Check now several times and one check runs; holds updates "
            "while a release waits for the switch and it stays staged, the check asking nothing until updates go on; a "
            "state missing or half written is no check yet; the owner's installed copy and a checkout say their updates "
            "are installed by hand, with no button; a viewer, a contributor, another address and the public door are "
            "refused."),
    "I75": ("apps", "Only a server the host started checks for updates: the owner's installed copy, a checkout and a test "
            "never register the job; it runs while the home's first library is behind or unreadable, recorded in no "
            "library, one at a time, and a drain waits for it only once it asks it to stop."),
    "I76": ("apps", "The server's machine restarts mid-update and the host starts what current.txt names, with only the "
            "variables it allows; a new version that ends three times at start is rolled back to the one before, the "
            "reason kept for Admin, only when that version's own check says it opens every library, else the host "
            "stops saying why; the host ended and started again watches the server it started, and stopped, ends it."),
    "I77": ("apps", "The owner sets up the service of a release install, in the tools folder alone: the host's files and "
            "the start.py the service runs, WinSW's exe taken only with its pinned SHA-256, its XML naming the host on "
            "the base Python, run in the tools folder, restart on failure and logs rolled by size; the installed folder "
            "and the home only named, neither made when absent; a dry run writes nothing, the owner's own installed "
            "TagPup is refused, nothing is installed or downloaded by a test, and nothing a release ships tells an "
            "administrator to run WinSW's install."),
    "I80": ("apps", "The owner runs the installer a release carries on the server, once: dry, it prints each step and "
            "runs nothing, a relative path read from where PowerShell stands; it downloads uv and checks its zip on "
            "every run, a uv.exe planted in its tools folder replaced and never run; it verifies the release (its hash, "
            "its attestation, the version GitHub named) before running any of it, a changed zip, a refused attestation "
            "or a changed uv zip running none of it; it drops the release in the tools folder, whole, and hands over to "
            "its own install_app.py for the service's files, installing no version and no service; run again it "
            "repairs from the newest release, the same drop kept; two runs at once drop one release, whole."),
    "I81": ("apps", "An update arrives overnight on the server with nobody at the keyboard: the server the host starts "
            "runs gh, uv and ffmpeg from the tools folder the installer set administrators-only and unpacked their "
            "pinned zips into, and none from the PATH the host was started with; run again, the installer sets the "
            "folder again and changes nothing, a right someone added there taken away, a file put beside a program "
            "gone; an ffmpeg, a gh or a DLL in a folder another account may write is neither copied nor run; a "
            "download that fails or differs stops it before anything runs, saying what it put; a tools folder it "
            "did not make, or under a folder another account may change, a junction or a subst drive, is refused "
            "before anything runs; a program gone from its folder is said, never looked for on the host's PATH, and a "
            "record an earlier install left in the installed folder is never read."),
    "I82": ("apps", "An update arrives while the owner works, and later the host rolls back to the version before it: the "
            "update and a release installed by hand take one path, room asked first, the release checked and "
            "unpacked, its environment built from wheels alone and only from the lock its checked release.json names, "
            "its --check passed, then the versions but the newest three and the environments no kept version uses "
            "removed, never the version current.txt names, the one the host would roll back to or rolled back to; "
            "two at once wait for each other only at the unpack and the removal, never for the other's build; one "
            "stopped after the unpack leaves current.txt as it was and the next finishes it."),
    "I83": ("apps", "A release is published and the server's update check finds it, the service's account never signed "
            "in to gh: it is verified against the attestation's bundle the release workflow published beside it, with "
            "no token; a release published without one is refused and said, nothing of it downloaded nor verified "
            "another way, and the next release with its bundle is staged; a bundle replaced by a file larger than any, "
            "downloaded or given by hand, is refused before gh reads it; the release workflow publishes no bundle the "
            "real gh does not verify, and the real gh refuses the published bundle asked for another repository or "
            "another repository's workflow; the installer given a zip without its bundle stops before anything is put "
            "in its tools folder, and one downloaded without it runs none of it."),
    "I84": ("apps", "The server reboots and the service starts before anyone signs in: the start.py in the tools folder "
            "runs only as the service's own account, or, in a -NoService install, in the owner's window not elevated; "
            "registered as LocalSystem, LocalService or NetworkService by mistake, or run by an elevated administrator, "
            "it is refused before anything in the installed folder is opened, no program started; allowed, it runs the "
            "newer of its own host and the one a version brought; the server's TEMP, TMP and gh's config are the "
            "installed folder's."),
    "I85": ("apps", "The installer has dropped the release it verified in the tools folder and the new server starts "
            "for the first time: the service installs it with its own account, by that release's own install_app.py, "
            "isolated, on the tools folder's Python, never as a local build, and starts it; run again with a newer zip "
            "while the server was stopped, the newer is installed and the version before kept to roll back to; the "
            "service stopped mid-install ends the install's tree, current.txt untouched, and the next start installs "
            "it; a drop with a changed byte, no attestation's bundle, or another release's zip under its tag installs "
            "nothing, the reason kept for Admin; an install that fails with no version stops the host with its last "
            "line, with one it is said and that version started; a drop planted under the app folder or the home, or "
            "named by a variable, is never taken; a machine.json of another repository than the service's stops the "
            "host before anything runs; a version whose folder is gone or whose --check fails is installed again from "
            "the drop; a drop no newer than the version rolled back from, or than the one running, is left."),
    "I86": ("apps", "The administrator repairs the server by hand, running a drop's install_app.py --release elevated, "
            "or the service is registered as LocalSystem by mistake: the install is refused before anything under the "
            "home or the app folder is opened; the service's own account and a window not elevated install."),
    "I87": ("apps", "The owner runs the installer on the new server, and later again to repair it while the service "
            "runs: it writes, removes and opens nothing under the home or the app folder, absent or a junction to "
            "another folder (its listing, stamps and files untouched; a service install refuses the junction); -To "
            "for a service install, a -Repo carrying a "
            "flag or a -Channel that is none stop it before anything is downloaded; whatever answers on the port (a "
            "redirect, a page, 10 MB, terminal escapes, silence) decides nothing and none of it is printed; a drop a "
            "run left half made is made anew and every other drop removed; a -NoService rehearsal's mark and host "
            "command are removed by a service install."),
    "I91": ("apps", "The owner starts TagPup in a container the first time, reads the one line the start printed its "
            "setup code in, and pastes it with the admin's login and password at the private address's sign-in "
            "page: the admin is made once, then signs in; until then the door answers the claim and the sign-in page "
            "alone, the public door and a server outside a container never take one, two claims at once make one "
            "admin, ten wrong codes end it until a restart, and no file of the home holds the code or its hash."),
    "I88": ("apps", "The owner runs the installer on the new server, its data drive's D:\\TagPup not there yet: it makes "
            "the home and its app folder once, empty, granting Administrators, SYSTEM and NT SERVICE\\TagPup alone, the "
            "account unable to remove or rename either, and registers the service as that account on demand, its "
            "program quoted, SeChangeNotifyPrivilege alone read back before it is set automatic; run again, both are "
            "read and left, a right Explorer's Continue gave since said, a junction the service put in the home "
            "untouched; a home or app folder that is a junction or under one, or a home holding what the installer "
            "did not make, is refused, nothing granted; a run ended between registering and the privilege is "
            "completed; a service changed to LocalSystem stops the run."),
    "I89": ("apps", "The owner starts TagPup's container on a Linux server from a compose file edited by hand, its "
            "user made root and a capability added: the host and an install refuse before anything in the installed "
            "folder is opened or a program started, one sentence naming the uid it was started as and each fix "
            "(`user:`, `no-new-privileges`, `cap_drop`); a set-uid start, a group 0, no seccomp filter, or an app or "
            "home volume another uid owns is refused alike, and a fact that cannot be read (/proc not mounted) refuses; "
            "started as the compose file gives it, TagPup's own user in the photos group, it runs."),
    "I92": ("apps", "The owner connects two Google accounts and sets the sign-in clients on a Linux server, the key a "
            "compose secret: every token and client secret is kept sealed by the key, one copied onto another "
            "connection or client opens nothing there, and a providers file of plain secrets from an older TagPup is "
            "read as it is, never written on its own, and sealed at its next save; a key not there or not to be trusted (a link or folder, not 32 bytes, "
            "readable by others, writable by TagPup or TagPup as root, lying on its folder's device) refuses the "
            "connection before it begins with the sentence naming the fix, marks no token and stores nothing plain."),
    "I93": ("apps", "The owner installs TagPup on a NAS from the compose file and updates it later from TagPup's Update "
            "page: the image and the sidecars are pinned by digest and every tool by its SHA-256, the image bakes the "
            "trust root, the repository's file and the environment the host reads, its entry takes the channel alone; "
            "TagPup runs as 568:568 with the photos group, read-only, no capabilities, no new privileges, publishing no "
            "port, in a network of its own at a fixed address beside each sidecar's, the key a secret of its own at "
            "sealing's path; serve sends the tailnet to the remote door alone and Funnel, under its profile, the "
            "internet to the public door alone, neither to the local door; set-up writes the Funnel profile and the "
            "public name together or neither, refuses root, and a set-up on a running TagPup is taken by recreating "
            "it; the image's workflow writes only in its one job on main."),
    "I96": ("apps", "TagPup is updated on the owner's Windows PC, whose connected accounts an older TagPup "
            "sealed by DPAPI and whose providers file keeps its secrets plain: each account says to sign in "
            "again, once, and its token is then sealed by the key file; the providers file is read as it is, "
            "never rewritten on its own, and sealed at its next save; the desktop's key is made once though "
            "two ask at once, one finding it short as the other writes it waiting for it, an elevated TagPup's "
            "key is its own still, and a key cut short, given to Users, or a folder refuses the connection "
            "before it begins with the sentence naming the fix; a -NoService rehearsal's key is read by the "
            "account running it, and a server whose host names no key is refused, never given the desktop's."),
    "I94": ("apps", "A Convert is running on a Linux server when the owner updates TagPup: the hand-over ends the old "
            "server with its group, its indexer and ffmpeg included, one deaf to SIGTERM killed after TERM_WAIT, "
            "within the deadline; an ffmpeg stopped ends with what it started, never with its group, the server's; a "
            "server killed outright takes its conversion's ffmpeg with it; a process list that cannot be read is "
            "never 'nothing runs'."),
    "I90": ("apps", "The owner's NAS restarts TagPup's container while an index runs: the container's stop (SIGINT) is "
            "heard as WinSW's Ctrl+C, even started with it ignored; start.py runs the image's host, never one a version "
            "brings into the app volume. A restart after a file in the app volume changed: at every start, and before "
            "a rollback, the version is checked against the release zip its install kept beside it (gh offline, the "
            "image's trust root and signer) or the image's own drop, the bytecode a Python the host did not start "
            "wrote (the CLI by docker exec) removed first, said, and one with a file changed, added or "
            "linked, older than the image's release, or whose lock is not the image's (\"needs a newer image\", at "
            "install too) is refused in a sentence and the version before it started, itself checked, or with none "
            "the host stops, never retrying; the image's release is installed from its drop though the host rolled "
            "back from it (nothing older starts), and a drop that fails over a version older than it stops the host, "
            "said; stopped for the owner, the host stays up idle, its reason said, "
            "until the container stops, and ends 0. Its server is given an allow-list alone (PATH the tools folders "
            "and /usr/bin:/bin, HOME and the caches in the installed volume, LANG, TZ; no LD_*, no PYTHON* but "
            "PYTHONDONTWRITEBYTECODE and PYTHONNOUSERSITE), and the "
            "local door refuses the sidecar's name; refused at start, each in a sentence naming its fix: "
            "TAGPUP_ALLOWED_HOSTS, the cu121 variant, a volume its group or others may write, a volume on a network "
            "or FUSE filesystem, the server's own network (`network_mode: host`), and a fact not read."),
    "I95": ("apps", "A server is installed, on Windows or Linux, or the installer is run again on one that holds an "
            "older ffmpeg: the installer, its tests' harness, tests.yml and release.yml take the one BtbN month-end "
            "build locks/ffmpeg.json pins, from the release mirroring it, refused unless its SHA-256 is the pin's, "
            "never gyan.dev's nor Chocolatey's, and the pin is renewed by its date; the pinned build lists h264_nvenc, "
            "libx264 and cuda, ffprobe reads a clip, and a read within the product's whitelists takes the six "
            "demuxers and the file protocol and refuses a reader left out."),
    "I107": ("apps", "The admin opens Status > Libraries in a home of two libraries while an index writes one and another "
             "program holds the other whole: each row gives its file's size with its -wal, and its photos' size as "
             "indexed beside the count; the one held says it cannot be read just now and still gives its file's size, "
             "its photos' size not read, never 0; a photo added and Try again gives the new total, read once a change, "
             "not once a look; a library no process has open has no -wal, which is 0; the row written, opened, says how "
             "much of its size is its write-ahead log, which a checkpoint does not shrink; below the rows, the "
             "libraries, their photos and the snapshots together, the snapshots not read yet until they answer."),
    "I62": ("apps", "A family member texts an iCloud shared album's link; the admin pastes it into a gathering, presses "
            "Fetch, and a week later presses again after more were added: only the new ones come in, each sent by "
            "the contributor Apple names, only those of the event's dates or of no date. The link is taken in its one "
            "shape and kept sealed, never in the gather file's text, a reply, a log line or a remote id; it goes only "
            "to Apple's hosts. An album turned off, Apple away, an address run out, a run cut part way, an answer of 0 "
            "items after a full one, an album past 5,000 items and a file past its stated size are each said, and "
            "what came in stays."),
    "I50": ("apps", "The owner's gather file of version 4 (a Microsoft and a Google connection, OneDrive sources by date "
            "on four gatherings and a chosen folder's on the fourth) is brought to version 5 by its first look: each "
            "connection scans its Camera Roll, the folder source a past result, every candidate, decision and source as "
            "it was; the card's one press, Bring in new photos, brings in only the photos not gathered, every decision "
            "kept; pressed again while it runs it starts nothing new; the page's asking never adds or runs a source."),
    "I37": ("apps", "A stranger opens an album's link: published unlisted or with a passcode it has one live link; a "
            "photo hidden after publishing drops at once, a folder's new photo appears, an item past the end is 404; its "
            "page is the album's words and item numbers, never a person, a name, a path or an id; unpublished or back to "
            "family it answers 410; a passcode album asks one, its door's cover a few pixels, a new passcode the same "
            "address; Download is one ZIP of stripped pictures named by number, one at a time from one address."),
    "I51": ("apps", "The owner ends a gathering at its step 4 with its one button: Save 2 and finish with every write "
            "landing; one write refused, so it stays open with the count right and the next press finishes; a Save the "
            "share does not answer finishes nothing; two presses at once save once and finish once; the server stopping "
            "between the Save and the end leaves it open, never finished half; the guest link open, closed and said; "
            "nothing kept, a plain Finish; a finished gathering read-only."),
    "I53": ("apps", "A tree's use of the machine is looked at through the tools Windows has, no psutil: its TCP sockets "
            "in every state and its UDP endpoints, a TIME_WAIT no process holds counted for the tree whose port it is "
            "on, its children started here (gone once ended), its handles, threads and private bytes, the machine's "
            "totals and the Tcpip port events since a bookmark; on a busy box a tool missing, failing or hung past "
            "its deadline (ended with its tree) is said and never read as zero; a tree past a ceiling of its layer, "
            "or half way to one, is named with its value, and the machine's totals are warned of, never stopped. "
            "A Claude session dies leaving a shell loop polling under the checkout, and the launcher leaves a "
            "repo-run server: the sweep records the loop a shell and the server other, kept as the registry's; a "
            "parent id since reused is no parent, a worktree list that fails is said, a process table unread is "
            "never an empty list; the watcher samples the server and leaves nothing running. "
            "A tree of TagPup's own past a ceiling (this PC's ceilings.json lowering one) is stopped with a `kill` "
            "naming the limit, value and ceiling: a test file eating ports fails, named, and a file that left a "
            "process running fails; a server's index child is asked to stop as its Cancel asks and ended 60 s on, an "
            "ffmpeg at once, a pid since reused never; the server itself and a CLI run by hand are recorded, never "
            "stopped; the sweep ends an orphan shell older than its hour, never a "
            "repo-run server whose launcher is gone."),
    "I55": ("apps", "The owner reads TagPup's use of this PC on the Status page, its warnings on Admin's overview: after the "
            "phone says \"no longer connected\", Resources graphs a week of every layer's records -- the server's "
            "down-sampled on the server, a peak kept, a failed look a gap, a hand-over's two servers two lines -- with "
            "the Tcpip mark beside TagPup's flat socket line, the limits in force and the file that changes them; "
            "Needs attention says each warning, one for "
            "each kind, layer and subject, a kill repeating every minute one with its count rising; Dismiss, clicked "
            "twice or in two tabs, is one dismissal and stays gone across a reload until it happens again; near a "
            "ceiling resolves when the newest look no longer shows it; a record cut short is passed over and records "
            "that cannot be read are said, never \"no warnings\"."),
    "I54": ("apps", "The machine's resource records: a hand-over's two servers on one port, or a server and a test run, "
            "each write a file of their own at once, every line whole; a line cut short by a kill is passed over; a "
            "file at its cap takes one capped record, then events and kills only; a week is kept by the file's date "
            "and nothing else in the folder touched; read back newest first and bounded; a test's home writes its "
            "own folder, never the owner's."),
    "I56": ("apps", "The server watches its own tree: its start, a child started and ended, a port a child listens on "
            "that the server did not bind, the card's turn taken and given, each written once; a pid of its tree on "
            "the card that never took a turn said once; a Tcpip port-exhaustion event told once with TagPup's share "
            "of the system's sockets that minute; a look past its interval skips the next and says so, a card "
            "without nvidia-smi said, never a zero; a TagPup process it did not start recorded related, by a word, "
            "never its folder; an update's drain is not held by it, one end the last record, and a resume starts "
            "it again."),
    "I52": ("apps", "The owner finishes a gathering at its step 4 in a real browser, on the desktop and on the phone: the "
            "strip shows 4 Finish current, laid out whole within the head (two rows of two on the phone), \"Save 2 and "
            "finish\" names the kept ones, Back to Approve shows step 3; pressed it ends, said with no error; two quick "
            "presses send one finish and save each once; a Save cut short says what waits and why, and the next press "
            "finishes."),
    "I44": ("apps", "The owner changes a gathering's dates: changed while a OneDrive folder is fetched, the running fetch "
            "keeps the dates and zone it began with and the next Look in reads the new ones; narrowed, the photos "
            "gathered already sit outside the dates, none deleted, a kept one still kept, and widened back they are "
            "inside again, no candidate rewritten; a decide or an import at the same moment lands beside it; a zone "
            "change moves a photo across the day's edge; two tabs, the last written wins and each reply says the "
            "dates it wrote; a finished gathering is refused with a sentence."),
    "I45": ("apps", "Each source of a gathering is fetched only when its own Fetch is pressed: Look in on one source "
            "while another runs begins and restarts no other, two presses while it waits are one run; Pick from Google "
            "pressed again while the first picks arrive starts the source over, never refused, the first run writing "
            "nothing over the new session, and the source says one state at a time (#5063); a press while an update "
            "drains the job is refused, and the press it forgot shows the source's own state after; a source TagPup "
            "closed under says it stopped."),
    "I32": ("apps", "The owner changes a photo at this PC, which acts as the home's admin: History and the photo's "
            "last change name the admin, and so does recording turned off there, while /api/me still says this PC "
            "and what this PC looks at is never recorded; the family at the remote door and a stranger there or at "
            "the public door, whatever headers they forge, are as they were; a disabled admin is not acted as; no "
            "accounts file, or one that cannot be read, leaves this PC working unnamed, never a 503; the local door "
            "asked from another machine is never the admin."),
    "I113": ("apps", "The owner, on Status at the private address from a phone, closes the public address during a "
             "flood, the button pressed twice and asked once, and later opens it, confirming it is them; the line "
             "says Closed or Open and whether phone alerts are set."),
    "I110": ("apps", "The admin, on the PC and on a phone at the private door, opens Status > Resources to see why the "
             "disk is filling: below the limits a row for every folder TagPup fills on its own, its size, files, oldest "
             "item and its disk's free space, a folder not made yet and one that cannot be read said so, never 0, a long "
             "name wrapping; the holding row opens to each gathering a held file waits for, one whose library is gone "
             "with no link, and a gathering's link opens it in its library; Look again double-clicked asks once, the "
             "tab's poll never asks again, a page newer than its server says to reload; on the phone each row a block."),
    "I109": ("apps", "A nightly snapshot fills a disk TagPup uses while nobody looks: the next morning the admin sees "
             "one warning in Needs attention and on the rail's count, however many of the watch's minute looks showed "
             "it; it resolves by itself at the first look after space is freed, a dismissal holds until a new spell, "
             "two disks low are two warnings, a disk that could not be read is said and neither warns nor resolves, "
             "and the home and Downloads on one disk are one look."),
    "I112": ("apps", "A drop link shared with a team: ten guests send large clips at once, each told at once that their "
             "clip was received while the fetch job takes them in one after another on its own thread, never a "
             "guest's request's, and each clip is one candidate credited to its own guest."),
    "I114": ("apps", "The owner goes through every page at this PC, at a desk and at a phone's width, each answered with "
             "the browser's rules the remote doors send (its own pages' code only, never in a frame, no address sent "
             "on, a file read only as the type it was sent as) and the version answering: each page and each of "
             "Status's tabs opens and works as before, nothing refused by the policy."),
    "I111": ("apps", "A viewer's script at the private or public address asks every photo at a size of its own while "
             "the owner opens photos at this PC: a copy is made only at the sizes the pages ask, any other refused "
             "before anything is decoded; the copies and the clips' looks a person has made at once are a few at "
             "each address and fewer of one person's, the rest waiting their turn and told busy past the wait (never "
             "as an update), the other address and this PC opening theirs meanwhile, and a share gone mid-decode "
             "frees its turn. A public link's pictures wait their turn too: the links together never an address's "
             "last one, one many ask at once made once, and a ZIP holding every picture."),
    "I103": ("apps", "Someone signed in as a relative a minute ago, by her password, adds a passkey at once: they are "
             "asked to confirm it's her first, however fresh the sign-in, and removing one of hers asks the same; once "
             "added, the owner's phone is told, Admin's events list it, My account shows it to her for 7 days, at a "
             "desk's width and a phone's, and Sign out everywhere else and a new password name it again, since neither "
             "ends it. The welcome's passkey and a phone link's are told the same way; an answer posted twice adds one "
             "passkey, told once."),
    "I104": ("apps", "A script signed in as a relative lists the library's ids and fetches every original: every answer "
             "is sent, nothing refused, the owner's phone hears of it once that day (again the next day), and Usage "
             "holds only what the page counted as looked at; the admin and this PC are not counted, and a public "
             "link is counted by its link, through the public door. An album's ZIP, or a link's, is each photo it "
             "holds taken whole, as it begins, even when cut half way. "
             "Every answer also adds to the home's total of the day, which the admin reads at the top of Looked at "
             "(today and the last 30 days): recording off still adds, clearing a person leaves it, a clip's later "
             "parts and a ZIP add their bytes alone, a version 1 usage file keeps its rows, a day past 90 is deleted."),
    "I105": ("apps", "A sharer's session puts a root folder in a collection and makes its link with no end: refused, "
             "and with 30 days but no passcode; with 30 days and a passcode it is made and the owner's phone says a "
             "link was made public, while the admin's links have no cap; the admin signs that person out everywhere, "
             "is told the link stays open, and revokes it on their page, at a desk's width and a phone's. With ten "
             "live links that person is refused an eleventh, two at once among them, until one ends or is revoked."),
    "I130": ("apps", "The admin at this PC and at the private address opens Admin > Security's read and finds every "
             "security value in its group with its default, read from its constant at each ask and kept by no "
             "browser; the public address's capped admin, a viewer, a visitor and another address at this PC's door "
             "read nothing; a constant renamed or removed fails the catalogue, which types no number of its own."),
    "I131": ("apps", "The admin at this PC, and at the private address on a desktop and a phone, opens Admin > "
             "Security from the overview's fifth card and reads every group, each value in the reply's words with "
             "its default and where it is set, the sign-in events' and the looked-at days there and no longer in "
             "Settings, This PC; a read that fails says so with Try again, an update handing over is waited "
             "through, and the public address's capped admin is offered none of it."),
    "I132": ("apps", "What asks the admin to confirm says the length the code keeps, and a link's lifetime not offered "
             "names each that is; a sharer asking past her longest link is told it, and once it is changed her next "
             "ask is refused in the new value's words and her Share sheet's reply, as the admin's, offers the "
             "lifetimes of now; a drop link's closing date past its longest is told that longest."),
    "I133": ("apps", "A visitor not signed in reads the sign-in pages at the private and the public address, is told a "
             "wrong password until the login locks, an invite unknown or past its end, a phone link unknown, and a "
             "public link's and a drop link's passcode guessed until locked out: each says what to do, never how long "
             "or how many tries; the admin makes an invite and reads when it ends from its reply, and the Share sheet "
             "offers the lifetimes the server takes with its default chosen, at a desk's width and a phone's."),
    "I134": ("apps", "The admin at this PC shortens a session and the next request, a new session and a kept cookie "
             "read it; at the private address they are asked to confirm, then it is taken; each value's max + 1 and "
             "min - 1, the public address's capped admin and a proxy on this PC change nothing; a hand-edited file is "
             "ignored entry by entry and one turned unreadable keeps what was read and tells once; a lowered length "
             "ends an open session at its next request and shortens an invite, a phone link keeps its end; changes "
             "past the alerts' budget each tell the phone."),
    "I135": ("apps", "The admin at this PC lowers a sharer's longest link: her Share sheet offers no more and its default "
             "follows, her next longer link is refused in the new value's words, and the one she made before keeps its "
             "end; a lowered public link default is what a link with no lifetime chosen is given, one not offered "
             "refused; a drop link past a lowered longest is refused and the one made before keeps its date; a lowered "
             "mark of full-size photos or of a contributor's day tells the phone sooner; a lowered hour's budget pauses "
             "an alert sooner while a change still tells, and a budget of none is refused."),
    "I136": ("apps", "The admin at this PC types a session's length into Admin > Security and saves it, pressed twice "
             "through a server handing over to a new version: one change, the row says what the server wrote and that "
             "the phone was not told, a reload shows it kept; one past its bounds is refused in the server's words with "
             "the typed value kept, Back to default puts the code's back, a hand-edited file's ignored entries are said "
             "at the top, through a proxy every row is Locked, and at the private address the admin confirms it's them "
             "first, on a desktop and a phone."),
    "I137": ("apps", "The owner's phone on the tailnet opens TagPup in a container through its Tailscale sidecar while "
             "another container, or a process on the machine Docker runs on, connects to TagPup's address directly: "
             "the remote and public doors listen on TagPup's own address alone and this PC's door on its loopback, each "
             "door takes its own sidecar alone and refuses any other peer in a sentence before its forged "
             "X-Forwarded-For is read, a container set on a machine without that address starts nothing, and outside a "
             "container every door is on loopback as before."),
    "I138": ("apps", "The admin's first `docker compose up` on a NAS with no face files: the models step fills the "
             "models volume before TagPup starts, as a uid neither root nor TagPup's, from the image's baked code with "
             "the drop folder read-only and nothing else of TagPup's mounted; TagPup reads the volume read-only and "
             "offline, starts with the faces said missing, and a Docker restart of it runs no fill; set-up makes the "
             "drop folder and refuses one in, holding or equal to the photos folder TagPup writes."),
}

#: scenario id -> its scenario files; a file listed under more than one runs more than one scenario (the first is its owner's).
_SCENARIO_FILES = {
    "D1": "test_a_library_from_a_newer_tagpup test_newer_library_guard_in_a_long_lived_process",
    "D2": (
        "test_journal test_maintenance test_undo_after_every_later_kind test_a_chunked_tag_write_is_one_line_of_history "
        "test_setting_a_root test_a_contributor_undoes_only_their_own test_queued_work_names_who_asked "
        "test_the_admin_audits_who_changed_what"
    ),
    # test_a_photo_written_by_its_own_editors runs F1 too (the own writer's saves); its crash settles are D3's.
    "D3": (
        "test_journal test_a_crash_part_way_is_settled_at_the_next_start test_a_photo_written_by_its_own_editors "
        "test_a_patch_that_grows_a_file_is_settled_by_its_bytes test_a_long_change_cut_off_is_settled_in_chunks"
    ),
    "D4": "test_snapshots",
    "D5": "test_derived_follow_writes test_photo_people_follow_their_sources test_a_tag_typed_into_a_bulk_edit_is_in_the_tree",
    "D6": "test_a_librarys_settings_are_its_own test_hiding_from_today",
    "D8": "test_migrations",
    # test_an_index_is_one_run_under_its_sync is Data's file (D9, the row); its index-queue scenarios (F11) are reviewed by
    # the Files owner with the integration owner.
    "D9": "test_runs_nest_and_say_how_far_they_got test_an_index_is_one_run_under_its_sync",
    "D10": "test_removing_a_folder_from_either_app",
    "D11": "test_a_write_audit_kept_and_read_back",
    "D13": "test_signing_in",
    "D14": "test_inviting_a_person",
    "D15": "test_family_see_a_published_album",
    "D16": "test_an_event_gathering_is_kept_in_its_own_file",
    "D17": "test_a_way_in_says_the_door_it_came_by test_an_admin_ends_a_session_and_removes_a_passkey",
    "D18": "test_the_admin_manages_a_person_in_a_browser scenario-managing-who-signs-in",
    "D19": "test_the_admin_sees_who_shares_what_in_a_browser",
    "D20": "test_changing_a_librarys_settings_in_a_browser scenario-changing-a-librarys-settings",
    "D21": "test_finding_a_setting_in_a_browser scenario-finding-a-setting",
    "D22": "test_an_older_tagpup_opens_a_library_a_newer_one_only_added_to",
    "D23": "test_an_older_tagpup_opens_a_library_a_newer_one_only_added_to",
    "D25": "test_sign_in_holds_under_a_flood",
    "D26": "test_requests_to_join_expire_and_are_counted test_the_admin_turns_away_every_waiting_request_in_a_browser",
    "D27": "test_a_new_invite_starts_a_persons_ways_in_afresh test_an_email_a_person_sets_waits_for_the_admin_in_a_browser",
    "D28": "test_the_admin_signs_in_while_others_start_passkeys",
    "D29": "test_history_keeps_each_makers_changes_apart scenario-undoing-a-change-on-the-history-page",
    "D30": "test_undoing_one_persons_changes_since_a_time",
    "D31": "test_a_day_of_changes_far_above_normal_is_told",
    "D32": "test_a_kept_folder_is_never_a_row",
    "D12": "scenario-undoing-a-change-on-the-history-page scenario-undoing-the-last-copy-or-apply-all",
    "D7": (
        "test_library_roots test_making_a_library_with_a_root test_roots_at_scale test_roots_ingress test_roots_location test_roots_scenarios "
        "test_roots_store test_setting_a_root test_an_add_keeps_the_roots_other_folders_ignored"
    ),
    "F1": (
        "test_a_file_holds_what_exiftool_kept test_a_jpegs_bake_is_the_librarys_write test_a_jpeg_written_with_no_exiftool "
        "test_a_keyword_save_beside_an_ifd0_out_of_order "
        "test_a_photo_patched_in_place "
        "test_a_rename_stopped_part_way test_smart_rename_of_a_selection test_smart_rename_one_photo smart-rename-one-photo "
        "test_file_changes_one_at_a_time test_file_journal test_rotate_crash_settles_with_the_boxes test_rotate_is_journaled test_rotate_keeps_the_photo "
        "test_tag_a_photo_read_it_back_and_undo test_time_shift scenario-shifting-a-folders-date-taken test_xmp_packet_edits_what_it_owns "
        "test_iptc_block_edits_what_it_owns test_exif_block_edits_what_it_owns test_segment_edits_choose_what_to_write "
        "test_a_photo_written_by_its_own_editors test_a_library_checked_on_copies_against_exiftool "
        "test_a_photos_title_and_caption test_tag_writes_keep_the_index_true test_a_tag_added_touches_its_file_no_more_than_it_must"
    ),
    "F2": "test_no_writes_to_damaged_photos test_rows_only_in_folders_added test_an_index_reads_the_next_photos_ahead",
    "F3": (
        "test_batches test_bulk_edits test_a_bulk_edit_of_real_files test_a_bulk_edit_whose_share_stops_answering "
        "test_a_folders_selection_in_the_bulk_edit "
        "test_bulk_writes_start_from_the_file test_a_bake_is_planned_from_the_library "
        "test_an_index_reads_a_bake "
        "test_the_index_writes_the_bake test_a_caption_repeating_the_title_is_cleared "
        "test_a_long_change_cut_off_is_settled_in_chunks "
        "test_a_new_clip_is_given_an_identity"
    ),
    "F4": "test_folder_watcher test_one_walk_of_a_library_at_a_time test_sync",
    "F5": "test_scenario_two_libraries_share_a_folder",
    "F6": "test_index_progress_end_to_end test_partial_writes_leave_rows_unread",
    "F7": "test_a_share_asleep test_a_share_that_drops_mid_walk test_a_share_that_wakes",
    "F8": (
        "test_bulk_delete test_delete_a_photo test_just_look_bin_and_long_names test_just_look_delete_and_rename_rules "
        "test_just_look_edits test_a_delete_cut_short test_a_bulk_delete_stopped_part_way"
    ),
    "F9": "test_roots_old_place test_roots_pinned_runs test_a_root_moved_during_a_long_undo_or_settle",
    "F10": "test_one_photo_whatever_its_spelling",
    "F11": (
        "test_an_index_is_one_run_under_its_sync test_index_progress_end_to_end test_new_faces_are_matched_after_an_index test_an_index_reads_the_next_photos_ahead "
        "test_an_index_reads_a_bake test_a_machine_without_a_card test_new_photos_are_indexed_first "
        "test_new_folders_are_indexed_before_a_recheck test_a_file_of_no_format_the_library_reads_is_listed_and_refused"
    ),
    "F12": ("test_a_photos_fields_read_and_written test_a_png_or_tiff_read_by_the_library test_a_png_written_by_the_library "
            "test_a_tiff_written_by_the_library"),
    "F13": "test_every_file_write_leaves_its_audit_record",
    "F14": "test_a_daily_review_of_what_writes_changed",
    "F15": "test_a_library_read_by_grouped_names",
    "F16": "scenario-writing-a-caption-beside-the-title",
    "F17": "test_gathered_files_imported_into_the_event_folder",
    "F19": "test_gathered_duplicates_are_stacked_and_credited",
    "F20": "test_a_folder_made_for_the_library",
    "F21": "test_the_folders_to_review_have_one_source",
    "F22": "test_a_deleted_photo_is_kept_for_its_days test_on_linux_the_kept_folder_is_ours test_a_delete_in_a_browser",
    "F23": "test_a_kept_folder_is_never_a_row",
    "F24": "test_a_rename_stopped_part_way test_on_linux_a_move_never_lands_on_a_file",
    "F25": "test_a_mount_under_a_root_not_confirmed test_on_linux_a_mount_not_there",
    "F26": "test_on_linux_the_watcher",
    "F27": "test_on_linux_every_module_imports test_on_linux_a_photo_rewritten_keeps_its_mode",
    "F28": ("test_the_owner_empties_the_bin test_the_owner_empties_the_bin_in_a_browser "
            "scenario-changing-a-librarys-settings"),
    "F29": "test_adding_a_root_on_a_network_mount",
    "C1": "test_a_clip_is_indexed_as_a_video",
    "C2": (
        "test_a_clip_patched_in_place test_an_adobe_clip_packet_edited_and_read_back "
        "test_a_clip_tagged_through_the_journal test_a_clip_titled_in_quicktime test_a_clip_tag_undone "
        "test_a_clip_patch_cut_short test_a_clip_is_not_turned"
    ),
    "C3": "test_a_clip_renamed",
    "C4": "test_a_clip_deleted test_a_delete_when_the_recycle_bin_is_full",
    "C5": "test_a_clip_dated_through_the_journal test_a_clip_dated_by_its_name",
    "C6": "test_a_tag_tree_edit_of_a_tag_a_clip_holds",
    "C7": "test_a_clip_converted clip-convert",
    "C8": "test_playing_a_video test_what_a_clip_needs_to_play",
    "C9": "test_a_clip_shows_its_poster",
    "C10": "test_a_clips_fields_read_from_its_boxes",
    "C11": "test_an_index_reads_a_clips_fields_from_its_boxes",
    "C12": "test_a_held_clip_shown_and_played_in_review",
    "C13": "test_an_hevc_clip_played_from_its_copy test_an_hevc_clip_plays_from_its_copy_in_a_browser clip-convert",
    "I1": "scenario-switching-library-mid-folder",
    "I2": "scenario-write-through-a-server-update test_server_drain",
    "I3": "test_install_app test_install_hands_over test_launcher_hands_over",
    "I4": "test_server_migrates_at_start",
    "I5": "test_pages_against_the_real_server",
    "I6": "test_roots_scenarios test_setting_a_root_from_either_page test_adding_a_folder_says_its_root",
    "I7": "test_mcp_server test_one_library_three_programs",
    "I57": "test_each_program_commits_only_the_math_threads_it_uses",
    "I70": "test_github_tests_what_a_server_installs",
    "I71": "test_a_release_is_built_from_a_commit",
    "I72": "test_a_release_is_installed_whole",
    "I73": "test_a_server_is_installed_from_a_release",
    "I82": "test_a_server_is_installed_from_a_release test_the_server_stages_a_newer_release",
    "I83": "test_the_server_stages_a_newer_release test_a_release_is_installed_whole "
           "test_the_server_installer_runs_once_from_a_verified_release test_a_release_is_built_from_a_commit",
    "I74": "test_the_server_stages_a_newer_release",
    "I75": "test_the_server_stages_a_newer_release",
    "I76": "test_the_host_keeps_the_server_running",
    "I77": "test_the_service_is_set_up_for_winsw",
    "I78": "test_the_server_switches_to_a_staged_release",
    "I97": "test_a_person_holds_back_an_update_at_most_a_day",
    "I100": "test_a_flood_at_the_public_address_leaves_this_pc_its_threads",
    "I101": "test_a_failure_tells_a_remote_person_nothing_of_the_house",
    "I102": "test_a_flood_of_refusals_leaves_its_count",
    "I98": "test_the_owners_phone_is_told_in_one_plain_sentence",
    "I99": "test_the_owner_closes_the_public_address",
    "I79": "test_the_admin_holds_or_checks_for_updates test_admin_updates_in_a_browser status-updates",
    "I80": "test_the_server_installer_runs_once_from_a_verified_release",
    "I86": "test_a_server_is_installed_from_a_release",
    "I87": "test_the_server_installer_repairs_trusting_only_its_tools_folder test_the_server_installer_runs_once_from_a_verified_release",
    "I88": "test_the_server_installer_makes_the_home_and_registers_the_service",
    "I89": "test_on_linux_the_service_account",
    "I91": "test_the_first_admin_by_a_setup_code test_the_first_admin_by_a_setup_code_in_a_browser",
    "I92": "test_on_linux_a_sealed_value",
    "I93": "test_the_container_is_defined_safely",
    "I96": "test_the_key_file_on_windows",
    "I94": "test_on_linux_a_process_tree_ends",
    "I90": "test_on_linux_the_host_in_a_container test_the_host_keeps_the_server_running "
           "test_a_release_is_installed_whole",
    "I95": "test_github_tests_what_a_server_installs test_on_linux_the_pinned_ffmpeg",
    "I107": "test_each_library_says_what_it_takes_on_disk test_the_libraries_sizes_in_a_browser",
    "I81": "test_the_host_keeps_the_server_running test_the_service_is_set_up_for_winsw "
           "test_the_server_installer_repairs_trusting_only_its_tools_folder",
    "I84": "test_the_host_keeps_the_server_running test_the_service_is_set_up_for_winsw",
    "I85": "test_the_host_keeps_the_server_running",
    "I8": "test_stale_record_precondition test_what_the_server_keeps_follows_a_rename",
    "I9": "scenario-a-scan-kept-by-an-older-page scenario-a-write-reaches-every-scan-kept",
    "I10": "test_a_failed_run_says_what_to_do",
    "I11": "test_ffmpeg_is_a_prerequisite",
    "I12": "test_a_folders_refresh_syncs_it",
    "I13": "scenario-deleting-the-selected-photos-of-a-folder",
    "I14": "scenario-opening-the-phone-page",
    "I15": "test_a_write_through_the_one_entry_point",
    "I16": "test_exiftool_answers_kept_for_tests",
    "I17": "scenario-a-theme-chosen-holds-on-every-page",
    "I18": "scenario-switching-library-from-the-pill",
    "I19": "scenario-the-running-job-in-the-header",
    "I20": "test_workbench_routes scenario-opening-the-workbench-page",
    "I21": "scenario-using-the-rail",
    "I22": "scenario-changing-a-librarys-settings scenario-making-a-library",
    "I23": "scenario-answering-the-pages-own-question",
    "I24": "test_a_test_run_takes_its_turn_and_leaves_nothing test_a_test_run_writes_down_what_it_used test_a_test_leaves_nothing_in_the_users_temp_folder",
    "I25": "test_the_remote_door remote-door-pages scenario-a-role-sees-only-what-it-may-do "
           "test_the_admin_at_the_private_door_opens_status_in_a_browser",
    "I26": "test_managing_who_signs_in test_the_admin_makes_an_admin_in_a_browser scenario-managing-who-signs-in",
    "I30": "test_recording_what_family_look_at usage-recording",
    "I31": "test_the_admin_sees_what_family_look_at scenario-the-admin-sees-what-family-looked-at",
    "I27": "test_signing_in_with_a_passkey",
    "I28": "test_managing_your_own_account scenario-my-account",
    "I29": "test_signing_in_with_google test_the_google_button_carries_its_mark_in_a_browser",
    "I32": "test_this_pc_acts_as_its_owner",
    "I33": "test_a_person_keeps_collections",
    "I34": "test_a_stranger_opens_a_public_link",
    "I35": ("test_a_stranger_views_a_shared_collection test_a_stranger_sees_the_shared_page_in_a_browser "
            "scenario-opening-a-public-link"),
    "I36": "test_the_admin_shares_a_collection test_the_admin_sees_the_share_sheet_in_a_browser scenario-sharing-a-collection",
    "I37": "test_a_stranger_opens_an_albums_link",
    "I38": "test_connecting_accounts scenario-connecting-accounts",
    "I44": "test_the_owner_changes_a_gatherings_dates",
    "I45": "test_each_gathering_source_fetched_on_its_own_press",
    "I39": "test_a_gathering_fetched_reviewed_and_imported",
    "I40": "test_a_gathering_fetch_stops_and_says_why",
    "I62": "test_a_gathering_fetches_a_shared_album_by_its_link",
    "I63": "test_the_admin_reads_what_the_home_is_now test_install_hands_over",
    "I108": "test_the_admin_sees_what_tagpup_keeps_on_disk",
    "I64": "test_the_admin_sees_everything_that_waits_once",
    "I65": ("test_the_admin_goes_through_admin_in_a_browser resource-warnings scenario-using-the-rail "
            "scenario-opening-the-workbench-page"),
    "I66": "test_the_admin_sees_every_librarys_changes_and_looking",
    "I67": ("test_the_admin_undoes_a_change_of_another_library_in_a_browser scenario-the-admin-sees-what-family-looked-at "
            "scenario-undoing-a-change-on-the-history-page"),
    "I68": ("test_the_admin_at_the_private_door_opens_status_in_a_browser test_connecting_accounts "
            "scenario-connecting-accounts scenario-making-a-library scenario-my-account"),
    "I69": ("test_a_lost_device_is_signed_out_from_my_account_in_a_browser test_managing_your_own_account "
            "scenario-my-account"),
    "I106": ("test_another_device_is_signed_out_once_it_is_confirmed "
             "test_a_lost_device_is_signed_out_from_my_account_in_a_browser "
             "test_the_admin_s_own_device_and_an_invite_wait_on_the_box_in_a_browser test_a_way_in_confirmed_in_place"),
    "I41": "test_a_guest_drops_files_into_a_gathering",
    "I42": "test_an_event_gathered_from_every_source",
    "I43": "test_the_owner_cancels_a_gathering test_a_guest_drops_files_into_a_gathering",
    "I47": "test_a_gathering_named_with_a_new_folder",
    "I51": "test_a_gathering_saved_and_finished_at_its_step_4",
    "I52": "test_finishing_a_gathering_in_a_browser",
    "I53": ("test_what_a_tree_uses_is_looked_at test_a_dead_sessions_orphans_are_swept "
            "test_a_tree_past_its_ceiling_is_stopped"),
    "I54": "test_resource_records_are_kept_and_read_back",
    "I55": ("test_resource_warnings_reach_the_owner test_a_resource_warning_reaches_the_owner_in_a_browser "
            "resource-warnings test_a_week_of_resource_records_on_the_status_page resources-tab "
            "test_the_resources_tab_in_a_browser"),
    "I56": "test_the_server_watches_its_own_tree",
    "I109": "test_a_disk_running_low_warns_the_admin",
    "I110": "test_the_admin_sees_the_storage_section_in_a_browser",
    "I112": "test_ten_guests_send_large_clips_at_once_and_the_door_keeps_its_threads",
    "I115": "test_the_owner_hears_the_public_address_went_dark",
    "I114": "test_the_owner_goes_through_every_page_at_this_pc_in_a_browser",
    "I113": "test_the_owner_closes_the_public_address_in_a_browser",
    "I111": "test_a_viewers_script_leaves_this_pc_its_photos",
    "I103": "test_a_new_passkey_is_confirmed_and_announced test_a_new_passkey_is_shown_on_my_account_in_a_browser",
    "I104": ("test_a_script_that_takes_every_original_is_told_once test_recording_what_family_look_at "
             "test_the_admin_sees_what_was_sent_in_a_browser test_the_admin_reads_which_link_passed_a_mark_in_a_browser "
             "scenario-the-admin-sees-what-family-looked-at"),
    "I105": "test_a_link_someone_else_makes_is_capped_and_told test_the_admin_revokes_a_persons_links_in_a_browser "
            "test_a_sharer_is_offered_only_what_a_link_allows_in_a_browser",
    "I130": "test_the_admin_reads_every_security_value",
    "I131": "test_the_admin_reads_the_security_page_in_a_browser",
    "I132": "test_a_security_sentence_says_the_value_it_states",
    "I133": ("test_a_visitor_is_told_no_length_or_limit test_the_admin_s_own_device_and_an_invite_wait_on_the_box_in_a_browser "
             "test_the_admin_sees_the_share_sheet_in_a_browser"),
    "I134": "test_the_admin_changes_a_security_value",
    "I135": "test_the_admin_tightens_a_link_or_an_alarm",
    "I136": "scenario-the-admin-tightens-a-security-value test_the_admin_reads_the_security_page_in_a_browser",
    "I137": "test_the_remote_door test_local_server_socket",
    "I138": "test_the_container_is_defined_safely",
    "I48": "test_the_owner_runs_a_done_source_again",
    "I49": "test_a_fetch_names_who_holds_what_it_skipped scenario-a-fetch-names-who-holds-what-it-skipped",
    "I50": "test_a_onedrive_source_is_an_account_and_a_folder",
    "I58": "test_a_connection_is_its_admins_own",
    "I59": "test_the_admin_s_accounts_in_a_browser",
    "I60": ("test_the_admin_adds_a_phone_for_the_public_address "
            "test_the_admin_adds_a_phone_for_the_public_address_in_a_browser"),
    "I61": ("test_a_way_in_confirmed_in_place scenario-confirming-it-is-you "
            "test_the_admin_adds_a_phone_for_the_public_address_in_a_browser test_the_admin_s_accounts_in_a_browser"),
    "P1": "test_people_by_id_at_once",
    "P2": (
        "test_a_cropped_picture_gets_new_faces test_bulk_faces_and_tags test_cluster_faces_on_a_crowded_library test_clustering_meets_naming "
        "test_face_people_follow_file_changes "
        "test_faces_and_tags_in_step test_faces_from_tags_in_a_folder test_person_filing_table "
        "test_tags_from_faces_in_a_folder"
    ),
    "P3": "test_reexamine_folder",
    "P4": "test_a_person_count_reads_only_their_photos test_name_faces_routes test_naming_faces_job",
    "P5": "test_tag_tree_edits_are_batches test_taxonomy_lifecycle test_a_merge_keeps_who_today_hides",
    "P6": "test_two_cousins_called_alike",
    "P7": "test_identify_ignore_assign_restore_undo",
    "P10": "test_a_library_indexes_and_suggests_with_its_face_model",
    "P11": "test_a_face_gets_one_nearest_person_everywhere",
    "P12": "test_a_face_in_the_background_is_one_answer",
    "P13": "test_a_clips_people_are_the_people_its_frames_show",
    "P14": "scenario-editing-the-tags-on-their-page",
    "V19": "scenario-tagging-keeps-the-faces-in-place",
    "P15": "scenario-the-faces-page-in-four-tabs scenario-unknown-faces-a-screenful-at-a-time test_unknown_faces_built_ahead",
    "V1": "test_library_views_scenarios test_a_view_of_photos_or_videos_alone scenario-a-view-of-photos-or-videos-alone "
          "test_photos_with_no_tag",
    "V2": "test_library_search",
    # test_a_clip_is_matched_on_its_best_frame: Suggest's neighbours, a clip among them at its best frame (M2).
    "V3": "test_analyse_only_looks_are_kept test_analyse_only_suggest test_suggest_then_apply_all "
          "test_a_clip_is_matched_on_its_best_frame test_suggest_offers_a_person_named_since",
    "V4": "test_one_gpu_at_a_time test_one_gpu_jobs",
    "V5": "test_selection_scenarios test_photos_with_no_tag",
    "V6": "test_models_released_when_idle",
    "V7": "test_selection_scenarios test_bulk_edits test_a_view_of_photos_or_videos_alone scenario-a-view-of-photos-or-videos-alone",
    "V8": "test_library_views_scenarios",
    "V9": "test_suggest_then_apply_all",
    "V11": "test_switching_a_librarys_face_model",
    "V12": "test_switching_a_librarys_photo_model",
    "V13": "test_making_a_new_photo_models_vectors",
    "V14": "test_retiring_the_old_photo_models_vectors",
    "V17": "test_measuring_the_neighbour_cut_for_clips",
    "V18": "scenario-tabbing-through-the-main-page",
    "V20": "scenario-taking-tags-off-the-open-photo",
    "V21": "scenario-refreshing-a-folder",
    "V22": "scenario-editing-a-folders-selection",
    "V23": "scenario-browsing-on-the-phone",
    "V24": "scenario-looking-through-photos-on-the-phone",
    "V25": "scenario-looking-at-a-photo-on-the-phone",
    "V26": "scenario-editing-a-photo-on-the-phone",
    "V27": "scenario-moving-on-while-a-photo-saves scenario-dating-a-photo-in-its-details",
    "V28": "test_filtering_the_library_by_rows scenario-filtering-the-library-by-rows",
    "V29": "scenario-filtering-the-library-in-filter-mode",
    "V30": "scenario-moving-between-tabs-on-the-phone test_the_phone_s_bar_in_a_browser",
    "V31": "scenario-filtering-on-the-phone",
    "V32": "scenario-working-on-a-new-folder test_queued_folders_in_the_folders_tab "
           "scenario-queued-folders-in-the-folders-tab scenario-what-a-folder-offers scenario-suggesting-in-a-folders-view",
    "V33": "scenario-saving-while-the-index-writes scenario-dating-a-photo-in-its-details",
    "V34": "scenario-editing-a-folders-selection",
    "V36": "scenario-writing-a-caption-on-the-phone",
    "V37": "test_today_across_the_years",
    "V38": "test_today_across_the_years test_opening_today scenario-opening-today scenario-today-on-the-phone scenario-hiding-from-today",
    "V39": "test_the_today_cloud_opens_its_grid scenario-hiding-from-today",
    "V40": "test_the_folders_tab_lists_the_disk",
    "V41": "scenario-opening-folders-on-disk-in-the-folders-tab",
    "V42": "scenario-sharing-a-day",
    "V43": "test_a_viewer_is_not_shown_the_hidden_tag",
    "V85": "test_a_viewer_is_not_shown_the_hidden_tag",
    "V86": "test_the_models_folder_is_filled_to_its_pins",
    "V44": "scenario-recent",
    "V45": "scenario-keeping-collections scenario-hearting-favorites scenario-sharing-a-collection-with-family",
    "V46": "scenario-keeping-collections-on-the-phone",
    "V47": "scenario-recent-on-the-phone",
    "V48": "scenario-looking-at-albums",
    "V49": "scenario-publishing-an-album",
    "V50": "test_an_albums_cover_is_picked_for_the_owner scenario-picking-an-albums-cover",
    "V51": "scenario-looking-at-albums-on-the-phone",
    "V52": "test_a_backfills_events_are_offered_folders",
    "V53": "scenario-approving-a-gathering-in-its-grid",
    "V55": "test_the_gathering_start_replies",
    "V56": "scenario-a-guest-drops-files test_a_guest_opens_the_drop_page",
    "V58": "test_library_views_scenarios scenario-jumping-by-date scenario-looking-through-photos-on-the-phone",
    "V59": "test_reopening_a_gathering_whose_folder_is_live",
    "V66": "library-view",
    "V60": "scenario-saving-and-ending-a-gathering-from-its-head",
    "V61": "scenario-selecting-sources-for-a-gathering",
    "V62": "scenario-comparing-and-describing-a-gatherings-candidates",
    "V63": "scenario-naming-a-gathering-and-saving-a-backfill",
    "V64": "scenario-gathering-from-a-folder-and-the-rail test_the_gather_review_replies",
    "V65": "scenario-the-gathering-pages-layout",
    "V67": "scenario-picking-from-two-google-accounts",
    "V68": "scenario-a-onedrive-source-is-an-account-and-a-folder",
    "V69": "scenario-a-menu-stays-on-screen",
    "V70": "scenario-a-candidates-source-and-details",
    "V73": "test_a_gathering_s_cards_in_a_browser",
    "V71": "scenario-finishing-a-gathering-at-its-step-4",
    "V72": "scenario-choosing-a-new-gatherings-kind",
    "V74": "test_choosing_a_gathering_s_kind_in_a_browser",
    "V75": "test_a_photo_never_analysed_says_where_to_start_in_a_browser photo-suggestions-panel",
    "V76": "test_what_a_tree_uses_is_looked_at",
    "V77": "test_the_photo_header_is_one_aligned_row_in_a_browser",
    "V78": "test_a_photo_opens_while_its_folder_s_thumbnails_load_in_a_browser",
    "V79": "test_an_icloud_album_s_card_in_a_browser",
    "V80": "test_going_through_status_s_tabs_in_a_browser",
    "V81": "test_the_admin_syncs_a_library_from_its_row_in_a_browser",
    "V82": "test_the_admin_watches_the_card_and_follows_a_log_in_a_browser",
    "V83": "test_the_faces_header_fits_a_phone_in_a_browser",
    "V84": "test_a_contributor_runs_one_suggest_and_one_bulk_edit_at_a_time",
}

#: owner -> kind -> the unit, migration and guard files, a .mjs without its ".test.mjs".
_FILES = {
    "data": {
        "unit": (
            "tag-rules "
            "test_old_backups_go_by_count_and_age test_bulk_scripts_back_up "
            "test_compact_gives_back_free_space test_derived_batches test_derived_tables test_doctor "
            "test_every_face_has_a_photo_row test_face_save_retries_a_lock "
            "test_faces_detected_record "
            "test_folder_membership test_journal_undo_refusals "
            "test_mcp_photo_against_file test_path_locker "
            "test_roots_sample test_roots_unplaced test_search_words "
            "test_services_refuse_what_the_rules_refuse "
            "test_sync_records test_the_tree_is_the_librarys test_validation test_view_indexes"
        ),
        "migration": "test_a_library_that_cannot_be_migrated_is_still_served test_schema",
        "guard": (
            "test_db_access test_derived_writers test_every_change_kind_has_an_undo_check test_journal_keys_and_cascades "
            "test_photo_rows test_sandbox_roots"
        ),
    },
    "people": {
        "unit": (
            "face-strip grid-build-progress identify-faces identify-faces-cluster-buttons identify-faces-counts "
            "identify-faces-in-place-removal library-sort-and-organize-header organize-faces person-directory "
            "person-faces person-filing-table person-names person-tag-form "
            "selection-suggests-who-the-faces-look-like show-matched-toggle tag-editor-in-place tag-order tag-vocabulary tagpup-people-by-id "
            "tagpup-people-lists-by-id tags-shown-alphabetical "
            "test_answers_carry_their_person test_automatch_references test_automatch_writes_once test_cluster_candidates "
            "test_clustering_evidence test_every_tag_has_an_id "
            "test_excluded_faces_stay_unnamed test_face_click_reads_named_faces_once test_face_clustering_rules "
            "test_face_exclusion test_face_roots_are_the_trees "
            "test_faces_from_tags test_folder_scope_roots test_group_tag_is_not_a_person "
            "test_clustering_keeps_a_name_the_tags_confirm "
            "test_identify_cache_keeps_others_writes test_identify_cache_sees_every_change test_identify_queries "
            "test_index_resolves_people test_journal_through_the_services "
            "test_new_person_reads_the_pool_once test_organize_faces test_people_by_id_tree "
            "test_people_representative_faces "
            "test_person_face_samples test_person_ids "
            "test_person_rename_reaches_the_files "
            "test_reindex_keeps_face_decisions test_server_lists_are_alphabetical test_service_faces test_service_tags "
            "test_shared_taxonomy_routes test_store_taxonomy_add_path test_tag_order "
            "test_tag_sort_key_edges test_a_tag_merged_through_its_route test_tags_are_checked_where_they_are_set test_tags_from_faces "
            "test_taxonomy_edits_report_what_they_wrote "
            "test_trace_file_per_library test_faces_page_photo_copy_upright test_faces_page_reads "
            "test_faces_page_server_api test_vocabulary faces-assign-label-tells-the-truth "
            "faces-face-zoom faces-hidden-people-exist faces-lists-alphabetical faces-new-person-group "
            "faces-people-by-face faces-people-by-id faces-reexamine-folder faces-refresh-keeps-the-grid-loading "
            "faces-select-all-is-linear faces-starts-last faces-suggestions-belong-to-their-grid "
            "faces-undo-puts-faces-back faces-a-selection-says-what-naming-writes faces-a-folder-reads-at-a-glance faces-a-grid-on-its-way "
            "faces-one-decision-at-a-time"
        ),
        "guard": (
            "common-modules test_face_values_have_one_owner test_face_writes_go_through_the_assignment "
            "test_no_person_row_without_an_id test_person_ids_single_owner test_write_routes_are_classified"
        ),
    },
    "files": {
        "unit": (
            "bulk-edit just-look-edits path-helpers photo-write-queue picture-check-says-so rename-failed retried-save "
            "rotate-refreshes-thumbnails smart-rename-count "
            "test_a_bake_is_used_only_whole test_a_face_box_turned_upright_and_back "
            "test_a_photo_is_known_by_its_picture "
            "test_a_row_describes_its_file_one_way "
            "test_batches_go_through_the_model "
            "test_dates test_derived_file_changes "
            "test_exiftool_encoding test_the_oracles_exiftool_answers_or_is_ended "
            "test_index_adds_the_folder_it_is_given "
            "test_index_startup_reads test_jobs_indexing "
            "test_keyword_fields test_lock_owners "
            "test_metadata_extraction test_one_answer_to_the_librarys_folders "
            "test_paths "
            "test_paths_roots test_photo_identity test_photo_meta "
            "test_relink_checks_the_destination test_remove_folder_lists_the_library "
            "test_renaming "
            "test_service_indexing test_service_page_images "
            "test_service_smart_rename "
            "test_settling_carries_vectors "
            "test_thumbnails "
            "test_what_counts_as_a_photo "
            "unsaved-edits write-queue-status"
        ),
        "guard": ("test_photo_looks_have_one_owner test_the_block_editors_have_one_caller the-write-line-has-one-writer "
                  "test_the_pages_ask_copies_at_the_servers_sizes"),
    },
    "media": {
        "unit": (
            "test_container_layout test_frames_of_a_video test_the_clip_layouts_hold_no_value_of_a_clip "
            "video-viewer"
        ),
    },
    "views": {
        "unit": (
            "test_tagpups_models_are_where_their_libraries_keep_them "
            "details-panel face-marks-on-cards folder-view-clips grid-keys grid-window library-header-strip-toolbar library-moves library-photo-back organize-step-keeps-clear-of-header "
            "library-selection library-selection-jumps library-tally library-view looking-suggestions navigator "
            "navigator-multi photo-camera photo-details-layout photo-place photo-last-changed photo-position photo-suggestions-panel search-page selection "
            "selection-follows-the-photo selection-panel selection-suggestions stale-cards suggest-cancel suggest-stale-press suggestions-follow-a-saved-photo "
            "today-look-is-the-same-each-time "
            "tagging-by-keyboard tagging-flow carry-tags-forward-clips faces-from-the-keyboard "
            "test_a_search_keeps_no_thread_buffers "
            "test_camera_words test_caption_order test_chip_keys_follow_the_server test_view_rules_follow_the_server "
            "test_clip_sees_photos_upright test_embeddings_follow_their_photo "
            "test_every_library_keeps_its_saved_suggestions "
            "test_index_reload_reuses_its_connection test_jobs_suggestions "
            "test_library_covers test_library_union_and_order test_library_view test_library_view_plans "
            "test_recent_folders "
            "test_models_in_use_survive_an_unload "
            "test_one_value_for_a_suggested_tag "
            "test_person_tag_edges test_photo_index_keeps_only_vectors test_pipeline_measurements "
            "test_selection test_selection_tally "
            "test_suggest_index_stays_current test_suggest_reads_people_once test_suggest_respects_face_decisions "
            "test_suggest_status_poll_is_a_snapshot test_suggest_status_replies test_suggester_scoring "
            "test_suggestions_keep_hierarchy test_tag_usage_from_photo_tags "
            "test_scrfd_adaface_faces "
            "test_the_runtime_keeps_models_by_settings test_the_runtime_reaches_suggest test_thumbs_cli test_vector_index "
            "test_thumbnail_routes test_zero_shot_skips_people vgrid"
        ),
        "guard": "a-written-photos-copies-have-one-writer test_every_route_a_viewer_reaches_withholds_the_hidden_tag "
                 "test_gpu_single_owner test_no_test_loads_a_model the-index-queue-has-one-follower write-replies",
    },
    "apps": {
        "unit": (
            "activity-page add-folder-dialog banner-cost batch-strip cache-version database-routing "
            "delete-key delete-while-folder-changes dialog-frames dialogs-keep-the-keys dom-output video-keys folder-keeps-history-position "
            "folder-manager folder-opening image-zoom images-after-an-update library-memory qr-code "
            "open-photo page-state progress-polling roots-dialog server-replaced server-update "
            "stale-record test_a_request_is_decoded_once "
            "test_activity_page_replies test_activity_routes test_add_findings test_retro_metrics test_stale_findings test_an_empty_folder_is_scanned_again test_background_tasks "
            "test_background_work_is_waited_for test_batch_strip_replies test_browser_opens_once test_config test_page_record_fields "
            "test_database_context_isolation test_folder_scan_follows_the_library test_gzip_json "
            "test_heavy_imports_stay_lazy test_history_routes test_indexing_names_a_real_control "
            "test_inspect_reads_only_the_photos_asked_about test_inspect_uses_the_stores_mtime_rule "
            "test_library "
            "test_library_registry_race test_local_server_socket test_log_runs test_logs "
            "test_mcp_config_resolves "
            "test_code_tool test_coverage_map test_patch_tool test_photo_open test_recurring_jobs test_result "
            "test_every_route_answers_this_pc_or_says_why test_roots_ingress_keys_cover_the_routes test_roots_map "
            "test_a_photo_made_once_is_copied_for_each_test test_run_tests_keeps_failures test_server_startup test_serving_photos test_suggest_thread_keeps_its_library test_tagpup_routes "
            "test_web_app validation"
        ),
        "guard": (
            "context-budget dom-contract icons merge-budget no-git-stash no-heredoc-escapes no-open-loops no-native-dialogs page-modules page-shape plan-first pre-push read-budget session-sweep "
            "test_config_single_owner test_database_axis_guard test_every_test_file_has_its_size "
            "test_fixtures_make_photo_rows_like_the_indexer test_layers test_lint test_no_test_waits_a_fixed_time "
            "test_no_colour_or_corner_outside_the_theme "
            "test_page_module_names test_processes_single_owner test_rules_have_one_owner test_sandbox_has_all_the_code "
            "test_a_route_tells_a_failure_through_responses "
            "test_every_route_that_serves_bytes_is_counted_or_says_why "
            "test_spec_accuracy test_sync_entry_points "
            "test_tests_have_homes_of_their_own test_the_repository_names_no_real_machine "
            "test_every_file_a_page_links_is_served test_every_rail_destination_is_served test_the_pages_wear_one_theme test_the_test_map "
            "test_verify_workflow_is_sandboxed"
        ),
    },
}

def _build():
    files = {}

    def put(names, owner, kind, ids=()):
        for name in names.split():
            name = name if name.startswith("test_") else name + ".test.mjs"
            # A second scenario of one file: the owner stays its first scenario's. The name's own, never carried onto
            # the names after it in the string.
            first, before = (files[name][0], files[name][2]) if name in files and kind == "scenario" else (owner, ())
            files[name] = (first, kind, before + ids)
    for owner, kinds in _FILES.items():
        for kind, names in kinds.items():
            put(names, owner, kind)
    for sid, names in _SCENARIO_FILES.items():
        put(names, SCENARIOS[sid][0], "scenario", (sid,))
    return files


FILES = _build()

#: The sizes, smallest first: `tools/run_tests.py --size sqlite` runs pure and sqlite.
SIZE_ORDER = ("pure", "sqlite", "subprocess", "browser")
#: size -> the test files of it (tests/test_every_test_file_has_its_size.py prints these lines to paste).
_SIZES = {
    "pure": (
        "test_on_linux_a_mount_not_there test_the_container_is_defined_safely test_the_models_folder_is_filled_to_its_pins "
        "test_a_bake_is_used_only_whole test_a_face_box_turned_upright_and_back test_a_route_tells_a_failure_through_responses "
        "test_a_patch_that_grows_a_file_is_settled_by_its_bytes test_a_photo_is_known_by_its_picture "
        "test_a_search_keeps_no_thread_buffers test_background_work_is_waited_for test_browser_opens_once "
        "test_clip_sees_photos_upright test_cluster_candidates test_code_tool "
        "test_the_pages_ask_copies_at_the_servers_sizes "
        "test_config_single_owner test_container_layout test_derived_writers "
        "test_every_change_kind_has_an_undo_check test_every_test_file_has_its_size "
        "test_exif_block_edits_what_it_owns test_face_values_have_one_owner "
        "test_face_writes_go_through_the_assignment test_gpu_single_owner test_indexing_names_a_real_control "
        "test_iptc_block_edits_what_it_owns test_keyword_fields test_layers test_library_registry_race "
        "test_local_server_socket test_models_in_use_survive_an_unload test_no_colour_or_corner_outside_the_theme "
        "test_no_test_loads_a_model test_no_test_waits_a_fixed_time test_one_value_for_a_suggested_tag "
        "test_on_linux_a_move_never_lands_on_a_file test_on_linux_a_photo_rewritten_keeps_its_mode "
        "test_on_linux_every_module_imports test_on_linux_the_kept_folder_is_ours test_on_linux_the_watcher "
        "test_page_module_names test_page_record_fields test_patch_tool test_path_locker "
        "test_person_ids_single_owner test_person_tag_edges test_photo_identity test_photo_looks_have_one_owner "
        "test_photo_meta test_result test_roots_map test_scrfd_adaface_faces "
        "test_segment_edits_choose_what_to_write test_stale_findings test_suggest_status_poll_is_a_snapshot "
        "test_tag_order test_tag_sort_key_edges test_tagpups_models_are_where_their_libraries_keep_them "
        "test_the_block_editors_have_one_caller "
        "test_the_clip_layouts_hold_no_value_of_a_clip test_trace_file_per_library "
        "test_vector_index test_view_rules_follow_the_server test_vocabulary test_what_counts_as_a_photo "
        "test_xmp_packet_edits_what_it_owns test_zero_shot_skips_people "
    ),
    "sqlite": (
        "test_a_mount_under_a_root_not_confirmed test_adding_a_root_on_a_network_mount "
        "test_an_older_tagpup_opens_a_library_a_newer_one_only_added_to "
        "test_inviting_a_person test_signing_in test_an_event_gathering_is_kept_in_its_own_file "
        "test_a_backfills_events_are_offered_folders test_a_folder_made_for_the_library "
        "test_a_clip_is_matched_on_its_best_frame "
        "test_a_file_of_no_format_the_library_reads_is_listed_and_refused test_a_machine_without_a_card "
        "test_a_person_count_reads_only_their_photos test_a_share_that_drops_mid_walk test_a_share_that_wakes "
        "test_an_add_keeps_the_roots_other_folders_ignored test_automatch_references test_automatch_writes_once "
        "test_background_tasks test_old_backups_go_by_count_and_age test_bulk_scripts_back_up test_camera_words "
        "test_chip_keys_follow_the_server test_cluster_faces_on_a_crowded_library test_clustering_evidence "
        "test_clustering_keeps_a_name_the_tags_confirm test_clustering_meets_naming "
        "test_compact_gives_back_free_space test_dates test_db_access test_derived_batches "
        "test_derived_follow_writes test_derived_tables test_doctor test_embeddings_follow_their_photo "
        "test_every_face_has_a_photo_row test_every_tag_has_an_id test_face_clustering_rules "
        "test_face_roots_are_the_trees test_face_save_retries_a_lock test_faces_detected_record "
        "test_faces_from_tags test_fixtures_make_photo_rows_like_the_indexer test_folder_scope_roots "
        "test_group_tag_is_not_a_person test_identify_cache_sees_every_change "
        "test_index_adds_the_folder_it_is_given test_index_reload_reuses_its_connection "
        "test_index_resolves_people test_inspect_reads_only_the_photos_asked_about "
        "test_inspect_uses_the_stores_mtime_rule test_jobs_indexing test_jobs_suggestions test_journal "
        "test_journal_keys_and_cascades test_journal_through_the_services test_library test_library_roots "
        "test_library_view test_library_view_plans test_lock_owners test_maintenance "
        "test_making_a_new_photo_models_vectors test_mcp_photo_against_file "
        "test_measuring_the_neighbour_cut_for_clips test_metadata_extraction test_naming_faces_job "
        "test_one_walk_of_a_library_at_a_time test_paths test_people_by_id_tree test_person_ids "
        "test_photo_index_keeps_only_vectors test_photo_people_follow_their_sources test_photo_rows "
        "test_relink_checks_the_destination test_retiring_the_old_photo_models_vectors test_roots_at_scale "
        "test_roots_sample test_roots_unplaced test_rules_have_one_owner test_runs_nest_and_say_how_far_they_got "
        "test_sandbox_roots test_scenario_two_libraries_share_a_folder test_schema test_search_words "
        "test_server_lists_are_alphabetical test_service_faces test_service_page_images test_service_smart_rename "
        "test_service_tags test_setting_a_root test_snapshots test_store_taxonomy_add_path "
        "test_suggest_index_stays_current test_suggest_offers_a_person_named_since test_suggest_reads_people_once "
        "test_suggest_respects_face_decisions test_suggest_status_replies test_suggester_scoring test_suggestions_keep_hierarchy "
        "test_switching_a_librarys_face_model test_sync_records test_the_runtime_keeps_models_by_settings "
        "test_the_tree_is_the_librarys test_thumbnails test_thumbs_cli test_today_across_the_years "
        "test_view_indexes "
    ),
    "subprocess": (
        "test_on_linux_a_sealed_value test_on_linux_the_service_account test_the_key_file_on_windows "
        "test_on_linux_a_process_tree_ends test_on_linux_the_host_in_a_container "
        "test_on_linux_the_pinned_ffmpeg "
        "test_a_visitor_is_told_no_length_or_limit "
        "test_a_disk_running_low_warns_the_admin test_a_flood_at_the_public_address_leaves_this_pc_its_threads "
        "test_ten_guests_send_large_clips_at_once_and_the_door_keeps_its_threads "
        "test_a_new_invite_starts_a_persons_ways_in_afresh test_requests_to_join_expire_and_are_counted "
        "test_a_release_is_built_from_a_commit test_a_release_is_installed_whole "
        "test_a_server_is_installed_from_a_release test_config "
        "test_the_server_stages_a_newer_release test_the_admin_holds_or_checks_for_updates "
        "test_admin_updates_in_a_browser test_the_host_keeps_the_server_running "
        "test_the_server_switches_to_a_staged_release test_a_person_holds_back_an_update_at_most_a_day "
        "test_a_flood_of_refusals_leaves_its_count "
        "test_the_owners_phone_is_told_in_one_plain_sentence test_the_admin_reads_every_security_value "
        "test_the_admin_changes_a_security_value test_the_admin_tightens_a_link_or_an_alarm "
        "test_a_security_sentence_says_the_value_it_states test_the_owner_closes_the_public_address test_the_owner_closes_the_public_address_in_a_browser "
        "test_the_owner_hears_the_public_address_went_dark "
        "test_a_script_that_takes_every_original_is_told_once test_every_route_that_serves_bytes_is_counted_or_says_why "
        "test_github_tests_what_a_server_installs "
        "test_the_service_is_set_up_for_winsw test_the_server_installer_runs_once_from_a_verified_release "
        "test_the_server_installer_repairs_trusting_only_its_tools_folder "
        "test_the_server_installer_makes_the_home_and_registers_the_service "
        "test_what_a_tree_uses_is_looked_at test_resource_records_are_kept_and_read_back "
        "test_a_test_run_writes_down_what_it_used test_a_test_leaves_nothing_in_the_users_temp_folder "
        "test_a_dead_sessions_orphans_are_swept test_the_server_watches_its_own_tree "
        "test_a_tree_past_its_ceiling_is_stopped "
        "test_resource_warnings_reach_the_owner test_a_resource_warning_reaches_the_owner_in_a_browser "
        "test_a_week_of_resource_records_on_the_status_page test_the_resources_tab_in_a_browser "
        "test_the_admin_sees_the_storage_section_in_a_browser test_a_delete_in_a_browser "
        "test_the_owner_goes_through_every_page_at_this_pc_in_a_browser "
        "test_the_owner_empties_the_bin test_the_owner_empties_the_bin_in_a_browser "
        "test_the_owner_changes_a_gatherings_dates "
        "test_reopening_a_gathering_whose_folder_is_live "
        "test_a_held_clip_shown_and_played_in_review test_an_hevc_clip_played_from_its_copy "
        "test_an_hevc_clip_plays_from_its_copy_in_a_browser "
        "test_each_program_commits_only_the_math_threads_it_uses "
        "test_each_library_says_what_it_takes_on_disk test_the_libraries_sizes_in_a_browser "
        "test_recording_what_family_look_at test_the_admin_sees_what_family_look_at "
        "test_a_contributor_undoes_only_their_own test_queued_work_names_who_asked test_the_admin_audits_who_changed_what "
        "test_a_contributor_runs_one_suggest_and_one_bulk_edit_at_a_time "
        "test_history_keeps_each_makers_changes_apart test_undoing_one_persons_changes_since_a_time "
        "test_a_day_of_changes_far_above_normal_is_told "
        "test_this_pc_acts_as_its_owner test_a_person_keeps_collections test_family_see_a_published_album "
        "test_an_albums_cover_is_picked_for_the_owner "
        "test_a_stranger_opens_a_public_link test_a_stranger_opens_an_albums_link "
        "test_a_stranger_views_a_shared_collection test_a_stranger_sees_the_shared_page_in_a_browser test_the_admin_shares_a_collection test_the_admin_sees_the_share_sheet_in_a_browser "
        "test_a_gathering_s_cards_in_a_browser test_an_icloud_album_s_card_in_a_browser "
        "test_going_through_status_s_tabs_in_a_browser "
        "test_the_admin_syncs_a_library_from_its_row_in_a_browser "
        "test_the_admin_undoes_a_change_of_another_library_in_a_browser test_the_admin_sees_what_was_sent_in_a_browser "
        "test_the_admin_reads_which_link_passed_a_mark_in_a_browser "
        "test_the_admin_watches_the_card_and_follows_a_log_in_a_browser "
        "test_the_faces_header_fits_a_phone_in_a_browser "
        "test_finishing_a_gathering_in_a_browser test_the_admin_s_accounts_in_a_browser "
        "test_the_admin_manages_a_person_in_a_browser test_the_admin_turns_away_every_waiting_request_in_a_browser "
        "test_a_lost_device_is_signed_out_from_my_account_in_a_browser "
        "test_an_email_a_person_sets_waits_for_the_admin_in_a_browser "
        "test_the_admin_sees_who_shares_what_in_a_browser "
        "test_the_admin_makes_an_admin_in_a_browser test_the_admin_goes_through_admin_in_a_browser test_the_admin_at_the_private_door_opens_status_in_a_browser "
        "test_the_admin_reads_the_security_page_in_a_browser "
        "test_the_admin_adds_a_phone_for_the_public_address "
        "test_the_admin_adds_a_phone_for_the_public_address_in_a_browser test_a_way_in_confirmed_in_place "
        "test_another_device_is_signed_out_once_it_is_confirmed "
        "test_a_new_passkey_is_confirmed_and_announced test_a_new_passkey_is_shown_on_my_account_in_a_browser "
        "test_a_link_someone_else_makes_is_capped_and_told test_the_admin_revokes_a_persons_links_in_a_browser "
        "test_the_admin_s_own_device_and_an_invite_wait_on_the_box_in_a_browser "
        "test_a_sharer_is_offered_only_what_a_link_allows_in_a_browser "
        "test_a_way_in_says_the_door_it_came_by test_an_admin_ends_a_session_and_removes_a_passkey "
        "test_a_photo_opens_while_its_folder_s_thumbnails_load_in_a_browser "
        "test_the_photo_header_is_one_aligned_row_in_a_browser test_choosing_a_gathering_s_kind_in_a_browser test_a_photo_never_analysed_says_where_to_start_in_a_browser "
        "test_the_phone_s_bar_in_a_browser "
        "test_a_test_run_takes_its_turn_and_leaves_nothing test_a_test_leaves_nothing_in_the_users_temp_folder test_the_repository_names_no_real_machine "
        "test_a_bake_is_planned_from_the_library test_a_bulk_delete_stopped_part_way "
        "test_a_bulk_edit_of_real_files test_a_bulk_edit_whose_share_stops_answering "
        "test_a_caption_repeating_the_title_is_cleared test_a_chunked_tag_write_is_one_line_of_history "
        "test_a_clip_converted test_a_clip_dated_by_its_name test_a_clip_dated_through_the_journal "
        "test_a_clip_deleted test_a_clip_is_indexed_as_a_video test_a_clip_is_not_turned "
        "test_a_clip_patch_cut_short test_a_clip_patched_in_place test_a_clip_renamed "
        "test_a_clip_shows_its_poster test_a_clip_tag_undone test_a_clip_tagged_through_the_journal "
        "test_a_clip_titled_in_quicktime test_a_clips_fields_read_from_its_boxes "
        "test_a_clips_people_are_the_people_its_frames_show test_a_crash_part_way_is_settled_at_the_next_start "
        "test_a_cropped_picture_gets_new_faces test_a_daily_review_of_what_writes_changed test_a_delete_cut_short "
        "test_a_deleted_photo_is_kept_for_its_days test_a_kept_folder_is_never_a_row "
        "test_a_delete_when_the_recycle_bin_is_full test_a_face_gets_one_nearest_person_everywhere "
        "test_a_face_in_the_background_is_one_answer test_a_failed_run_says_what_to_do "
        "test_a_file_holds_what_exiftool_kept test_a_folders_refresh_syncs_it "
        "test_a_folders_selection_in_the_bulk_edit test_a_jpeg_written_with_no_exiftool "
        "test_a_jpegs_bake_is_the_librarys_write test_a_keyword_save_beside_an_ifd0_out_of_order "
        "test_a_library_checked_on_copies_against_exiftool test_a_library_from_a_newer_tagpup "
        "test_a_library_indexes_and_suggests_with_its_face_model test_a_library_read_by_grouped_names "
        "test_a_library_that_cannot_be_migrated_is_still_served test_a_librarys_settings_are_its_own "
        "test_changing_a_librarys_settings_in_a_browser test_finding_a_setting_in_a_browser "
        "test_a_long_change_cut_off_is_settled_in_chunks test_a_merge_keeps_who_today_hides "
        "test_a_new_clip_is_given_an_identity test_a_photo_made_once_is_copied_for_each_test "
        "test_a_photo_patched_in_place test_a_photo_written_by_its_own_editors "
        "test_a_photos_fields_read_and_written test_a_photos_title_and_caption "
        "test_a_png_or_tiff_read_by_the_library test_a_png_written_by_the_library test_a_rename_stopped_part_way "
        "test_a_request_is_decoded_once test_a_root_moved_during_a_long_undo_or_settle "
        "test_a_row_describes_its_file_one_way test_a_share_asleep "
        "test_a_tag_added_touches_its_file_no_more_than_it_must test_a_tag_tree_edit_of_a_tag_a_clip_holds "
        "test_a_tiff_written_by_the_library test_a_view_of_photos_or_videos_alone "
        "test_a_write_audit_kept_and_read_back test_a_write_through_the_one_entry_point "
        "test_activity_page_replies test_activity_routes test_add_findings test_adding_a_folder_says_its_root "
        "test_an_adobe_clip_packet_edited_and_read_back test_an_empty_folder_is_scanned_again "
        "test_an_index_is_one_run_under_its_sync test_an_index_reads_a_bake "
        "test_an_index_reads_a_clips_fields_from_its_boxes test_an_index_reads_the_next_photos_ahead "
        "test_analyse_only_looks_are_kept test_analyse_only_suggest test_answers_carry_their_person "
        "test_batch_strip_replies test_batches test_batches_go_through_the_model test_bulk_delete test_bulk_edits "
        "test_bulk_faces_and_tags test_bulk_writes_start_from_the_file test_caption_order test_coverage_map test_the_test_map "
        "test_database_axis_guard test_database_context_isolation test_delete_a_photo test_derived_file_changes "
        "test_every_file_a_page_links_is_served test_every_file_write_leaves_its_audit_record "
        "test_every_library_keeps_its_saved_suggestions test_every_rail_destination_is_served "
        "test_every_route_answers_this_pc_or_says_why test_excluded_faces_stay_unnamed "
        "test_exiftool_answers_kept_for_tests test_exiftool_encoding test_face_click_reads_named_faces_once "
        "test_face_exclusion test_face_people_follow_file_changes test_faces_and_tags_in_step "
        "test_faces_from_tags_in_a_folder test_ffmpeg_is_a_prerequisite test_file_changes_one_at_a_time "
        "test_file_journal test_filtering_the_library_by_rows test_folder_membership "
        "test_folder_scan_follows_the_library test_folder_watcher test_frames_of_a_video test_gzip_json "
        "test_heavy_imports_stay_lazy test_hiding_from_today test_history_routes "
        "test_identify_cache_keeps_others_writes test_identify_ignore_assign_restore_undo test_identify_queries test_unknown_faces_built_ahead "
        "test_index_progress_end_to_end test_index_startup_reads test_install_app test_install_hands_over "
        "test_journal_undo_refusals test_just_look_bin_and_long_names test_just_look_delete_and_rename_rules "
        "test_just_look_edits test_launcher_hands_over test_library_covers test_library_search test_recent_folders "
        "test_library_union_and_order test_library_views_scenarios test_lint test_log_runs test_logs "
        "test_making_a_library_with_a_root test_mcp_config_resolves test_mcp_server test_migrations "
        "test_models_released_when_idle test_name_faces_routes test_new_faces_are_matched_after_an_index "
        "test_new_folders_are_indexed_before_a_recheck test_new_person_reads_the_pool_once "
        "test_new_photos_are_indexed_first test_newer_library_guard_in_a_long_lived_process "
        "test_no_person_row_without_an_id test_no_writes_to_damaged_photos "
        "test_one_answer_to_the_librarys_folders test_one_gpu_at_a_time test_one_gpu_jobs "
        "test_one_library_three_programs test_one_photo_whatever_its_spelling test_opening_today "
        "test_organize_faces test_partial_writes_leave_rows_unread test_paths_roots test_people_by_id_at_once "
        "test_people_representative_faces test_person_face_samples test_person_filing_table "
        "test_person_rename_reaches_the_files test_photo_open "
        "test_photos_with_no_tag test_pipeline_measurements test_playing_a_video test_processes_single_owner "
        "test_queued_folders_in_the_folders_tab test_recurring_jobs test_reexamine_folder "
        "test_reindex_keeps_face_decisions test_remove_folder_lists_the_library "
        "test_removing_a_folder_from_either_app test_renaming test_retro_metrics test_roots_ingress "
        "test_roots_ingress_keys_cover_the_routes test_roots_location test_roots_old_place test_roots_pinned_runs "
        "test_roots_scenarios test_roots_store test_rotate_crash_settles_with_the_boxes test_rotate_is_journaled "
        "test_rotate_keeps_the_photo test_rows_only_in_folders_added test_run_tests_keeps_failures "
        "test_sandbox_has_all_the_code test_selection test_selection_scenarios test_selection_tally "
        "test_server_drain test_server_migrates_at_start test_server_startup test_service_indexing "
        "test_services_refuse_what_the_rules_refuse test_serving_photos test_setting_a_root_from_either_page "
        "test_settling_carries_vectors test_shared_taxonomy_routes test_smart_rename_of_a_selection "
        "test_smart_rename_one_photo test_spec_accuracy test_stale_record_precondition "
        "test_suggest_then_apply_all test_suggest_thread_keeps_its_library test_switching_a_librarys_photo_model "
        "test_sync test_sync_entry_points test_a_tag_typed_into_a_bulk_edit_is_in_the_tree test_tag_a_photo_read_it_back_and_undo "
        "test_gathered_files_imported_into_the_event_folder test_gathered_duplicates_are_stacked_and_credited "
        "test_tag_tree_edits_are_batches "
        "test_tag_usage_from_photo_tags test_a_tag_merged_through_its_route test_tag_writes_keep_the_index_true test_tagpup_routes "
        "test_tags_are_checked_where_they_are_set test_tags_from_faces test_tags_from_faces_in_a_folder "
        "test_taxonomy_edits_report_what_they_wrote test_taxonomy_lifecycle test_tests_have_homes_of_their_own "
        "test_the_folders_tab_lists_the_disk test_the_folders_to_review_have_one_source test_the_index_writes_the_bake "
        "test_the_oracles_exiftool_answers_or_is_ended test_the_pages_wear_one_theme "
        "test_the_runtime_reaches_suggest test_the_today_cloud_opens_its_grid test_thumbnail_routes "
        "test_time_shift test_faces_page_photo_copy_upright test_faces_page_reads test_faces_page_server_api "
        "test_each_gathering_source_fetched_on_its_own_press test_the_owner_runs_a_done_source_again "
        "test_a_fetch_names_who_holds_what_it_skipped test_a_onedrive_source_is_an_account_and_a_folder "
        "test_a_connection_is_its_admins_own "
        "test_two_cousins_called_alike test_undo_after_every_later_kind test_validation "
        "test_verify_workflow_is_sandboxed test_web_app test_what_a_clip_needs_to_play "
        "test_the_admin_sees_what_tagpup_keeps_on_disk "
        "test_the_admin_signs_in_while_others_start_passkeys "
        "test_sign_in_holds_under_a_flood "
        "test_a_failure_tells_a_remote_person_nothing_of_the_house "
        "test_the_first_admin_by_a_setup_code test_the_first_admin_by_a_setup_code_in_a_browser "
        "test_a_viewers_script_leaves_this_pc_its_photos "
        "test_managing_who_signs_in test_the_admin_sees_every_librarys_changes_and_looking test_managing_your_own_account test_signing_in_with_a_passkey test_signing_in_with_google test_the_google_button_carries_its_mark_in_a_browser test_connecting_accounts test_a_gathering_fetched_reviewed_and_imported test_a_gathering_saved_and_finished_at_its_step_4 test_a_gathering_fetch_stops_and_says_why test_a_gathering_fetches_a_shared_album_by_its_link test_a_guest_drops_files_into_a_gathering test_an_event_gathered_from_every_source test_the_owner_cancels_a_gathering test_a_gathering_named_with_a_new_folder test_a_guest_opens_the_drop_page test_the_gather_review_replies test_the_gathering_start_replies test_the_remote_door test_the_admin_reads_what_the_home_is_now test_the_admin_sees_everything_that_waits_once test_a_viewer_is_not_shown_the_hidden_tag test_every_route_a_viewer_reaches_withholds_the_hidden_tag test_what_the_server_keeps_follows_a_rename test_workbench_routes test_write_routes_are_classified "
    ),
    "browser": (
        "test_pages_against_the_real_server "
    ),
}
SIZES = {name: size for size, names in _SIZES.items() for name in names.split()}


def files_of(owner, kind=None):
    """The Python test modules (test_x) of an owner, or of one kind of it, sorted."""
    return sorted(n for n, (o, k, _ids) in FILES.items() if o == owner and n.startswith("test_") and kind in (None, k))


def page_files_of(owner):
    """The .test.mjs files of an owner, sorted."""
    return sorted(n for n, (o, _k, _ids) in FILES.items() if o == owner and n.endswith(".test.mjs"))


def size_of(name):
    """A test file's size (a module test_x, or a page test x.test.mjs: browser); a file not in SIZES is browser
    until the guard gives it its line."""
    return SIZES.get(name, "browser")


def within(name, size):
    """Is the file `name` of `size` or smaller?"""
    return SIZE_ORDER.index(size_of(name)) <= SIZE_ORDER.index(size)
