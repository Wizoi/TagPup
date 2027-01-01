"""A photo library: its database file, and the names of the things that belong to it.

A library was a bare path string, and every part of the program spelled what goes with
it for itself. Four copies of the key the servers file per-library state under; eight
of "<db>_taxonomy.json"; and the backup folder, found two folders above whichever
module was asking. When the database module moved into tagpup/store/, that folder
moved with it, into the code. Library names all of these once.

Names only: no connection is opened here. It takes the path as given, so every
file name it derives is spelled exactly as before.
"""
import os


class Library:
    def __init__(self, db_path):
        if not db_path:
            raise ValueError("a library needs its database file")
        self.path = db_path

    def __repr__(self):
        return "Library(%r)" % self.path

    def __eq__(self, other):
        return isinstance(other, Library) and self.key == other.key

    def __hash__(self):
        return hash(self.key)

    @property
    def name(self):
        """What the address bar and the library picker call it: photo_index."""
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def folder(self):
        return os.path.dirname(os.path.abspath(self.path))

    @property
    def key(self):
        """One spelling per library, for filing in-memory state under.

        The same file reached as `data/photo_index.db` and as `C:\\...\\DATA\\photo_index.db`
        has one key.
        """
        return os.path.abspath(self.path).replace("\\", "/").lower()  # not a path: the library, as a registry key

    @property
    def file_key(self):
        """The library as the home's files name it (file_key)."""
        return file_key(os.path.basename(self.path))

    @property
    def face_trace_file(self):
        """Where clustering records how it named each face, for this library alone."""
        return self._beside("_face_resolution_trace.json")

    @property
    def backups(self):
        """Where copies go before a bulk write: beside the library, never in the code (backups_folder)."""
        return backups_folder(self.folder)

    @property
    def thumbs(self):
        """Where the library's thumbnail cache is kept: cache/<name>/thumbs beside the library, in
        the folder the library is in (cache_folder). Derived and never backed up; every entry can be made again."""
        return os.path.join(cache_folder(self.folder), self.name, "thumbs")

    @property
    def playable(self):
        """Where the library's playable copies of its HEVC clips are kept (tagpup.files.thumbs, the cache's second root;
        docs/plans/hevc-playable-copy.md): cache/<name>/playable beside the library, this PC's, under no root, never
        indexed, synced or journaled. Derived; every copy can be made again from its clip."""
        return os.path.join(cache_folder(self.folder), self.name, "playable")

    @property
    def snapshots(self):
        """Where the library's snapshots are kept, a folder for each kind: backups/<name>/
        daily, weekly and monthly (tagpup.store.snapshots)."""
        return os.path.join(self.backups, self.name)

    @property
    def audit(self):
        """Where the library's write audit is kept: audit/ beside the library (data/audit for every library the program
        finds), its files named for the library (tagpup.store.write_audit; audit_folder)."""
        return audit_folder(self.folder)

    @property
    def locks(self):
        """Where indexers of the libraries in this folder take their per-photo write locks.

        It was data/locks under the working directory. The indexer a server starts runs
        in the code's folder, so one started by hand from anywhere else locked in another
        folder, and the two could write the same photo at once.
        """
        return os.path.join(self.folder, "locks")

    def _beside(self, suffix):
        return os.path.splitext(self.path)[0] + suffix


def backups_folder(data_folder):
    """The backups of the libraries of the data folder `data_folder`: each library's snapshots in a folder of its name,
    and the copies a bulk write or a repair made before it wrote (Library.backups, .snapshots)."""
    return os.path.join(data_folder, "backups")


def cache_folder(data_folder):
    """The derived files of the libraries of `data_folder`, a folder of each library's name: its thumbnails and its
    clips' playable copies (Library.thumbs, .playable)."""
    return os.path.join(data_folder, "cache")


def audit_folder(data_folder):
    """The write audit of the libraries of `data_folder`, its files named for their library (Library.audit)."""
    return os.path.join(data_folder, "audit")


# The library picker. Both servers and the runner each listed the libraries in the data
# folder, and chose and created them, with their own copy of these rules -- five copies
# among them of a list of names to hide, which went with the tests' files (#14).

#: What a test library's file name starts with. A server started on one shows and
#: creates only test libraries, under their names without it.
TEST_PREFIX = "test_"

def for_mode(file_name, test_mode):
    """`file_name`, a library's file name, as test mode names it or not: with
    TEST_PREFIX, or without. The runner, the TagPup server and the CLI each added and
    took off the prefix by hand (docs/findings.md, #74)."""
    plain = file_name[len(TEST_PREFIX):] if file_name.startswith(TEST_PREFIX) else file_name
    return TEST_PREFIX + plain if test_mode else plain


def file_key(file_name):
    """A library as the home's files name it -- the usage file, the collections file, a person's grant: its file name,
    case-folded (photo_index.db)."""
    return file_name.casefold()


def in_home(data_folder, key):
    """The Library whose file key (file_key) is `key` among the files of the home's data folder, or None: gone."""
    for name in os.listdir(data_folder):   # unbounded: the home's own folder, not a photo
        if file_key(name) == key:
            return Library(os.path.join(data_folder, name))
    return None


def libraries_in(data_folder, test_mode):
    """Every library of the data folder `data_folder` in its mode, as a picker offers them (picker_names): the test
    libraries in test mode, else the rest; a name with no file (the picker's FIRST_LIBRARY of a folder holding none) is
    none. What lists a home's libraries as Library objects (tagpup.runtime.home_libraries, which the server's start
    takes, and tagpup.services.photos.keeping_of). A reader of names alone, or one that must tell a folder that cannot be
    listed from one holding none, lists the folder and asks picker_names itself (tagpup.deploy.release, tagpup.mcp.server,
    tagpup.launcher, tagpup.services.accounts, tagpup.web.libraries)."""
    files = os.listdir(data_folder) if os.path.isdir(data_folder) else []   # unbounded: the home's own folder
    found = (for_mode(name + ".db", test_mode) for name in picker_names(files, test_mode))
    return [Library(os.path.join(data_folder, file_name)) for file_name in found if file_name in files]


def is_test_library(db_path):
    """Is the library at `db_path` (or of that file name) a test library?"""
    return os.path.basename(db_path).startswith(TEST_PREFIX)


#: The one library a picker offers when the data folder holds none.
FIRST_LIBRARY = "photo_index"


def picker_names(file_names, test_mode):
    """The library names a picker offers, from the file names in a data folder, sorted.

    A server started on a test library offers only the test libraries, by their names
    without the prefix; any other offers only the rest.

    Every .db file is offered. A list of names was hidden (NOT_LIBRARIES): files the
    test suite left in the checkout's data folder, and a tag-embedding cache nothing
    has made since the cache moved into the library. The tests keep their libraries in
    homes of their own now (docs/findings.md, #14).
    """
    names = []
    for file_name in file_names:
        if not file_name.endswith(".db"):
            continue
        if test_mode:
            if not file_name.startswith(TEST_PREFIX):
                continue
            name = os.path.splitext(file_name[len(TEST_PREFIX):])[0]
        else:
            if file_name.startswith(TEST_PREFIX):
                continue
            name = os.path.splitext(file_name)[0]
        if name not in names:
            names.append(name)
    return sorted(names) or [FIRST_LIBRARY]


def picker_name(file_name):
    """The name a picker shows for a library file: photo_index.db -> photo_index."""
    name = os.path.splitext(file_name)[0]
    return name[len(TEST_PREFIX):] if name.startswith(TEST_PREFIX) else name


def file_name_for(name):
    """The file a library name from a page names: "Harbour" -> "Harbour.db". A test
    prefix is the server's to add, never the page's, and is taken off."""
    if not name.endswith(".db"):
        name = name + ".db"
    if name.startswith(TEST_PREFIX):
        name = name[len(TEST_PREFIX):]
    return name


#: The Activity page's route: its name is the tag root's, and means nothing of it.
ACTIVITY_PAGE = "activity"

#: The workbench page's route, under a library's address: /<library>/workbench/ holds the library's Settings, History
#: and Tags (tagpup.web.workbench_routes).
WORKBENCH_PAGE = "workbench"

#: The Faces page's route, under a library's address: /<library>/faces/ names and matches the library's faces
#: (tagpup.web.faces_page_routes).
FACES_PAGE = "faces"

#: The first part of a URL the servers route themselves. A library is reached at
#: /<its name>/, so one called any of these could be created and never opened: its URL
#: reaches the route (docs/findings.md, #73). Whatever the case, as file names are.
#: `common` is where a page opened without a library finds the shared modules
#: (/common/api.js); `activity` is the Activity page, which covers every library
#: (tagpup.web.activity_routes); `workbench` is a library's Settings, History and Tags, at /<library>/workbench/,
#: and a library called so would be read at /workbench/ as that page, as one called `faces` would be at /faces/; gui and gui_tagpup were the pages' folders before
#: web/, kept so that no library takes a name an old bookmark or link still reaches for. The
#: "library name" kind of tagpup.core.validation refuses them. `about`, `privacy` and `terms` are what a remote door shows anyone,
#: `account` the signed-in person's own account (tagpup.web.app.SIGNIN_PAGES); `s` a public link, `robots.txt` the public
#: door's (tagpup.web.share_routes).
ROUTES = frozenset({ACTIVITY_PAGE, WORKBENCH_PAGE, FACES_PAGE, "api", "common", "gui", "gui_tagpup", "signin", "welcome",
                    "add-phone", "about", "privacy", "terms", "help", "account", "passkeys", "s", "robots.txt"})

