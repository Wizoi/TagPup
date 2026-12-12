"""Who is who: how alike two faces must be for the app to act on it.

The score is the cosine similarity of two face embeddings, each scaled to unit length:
1 is the same picture, and faces of one person mostly score above 0.85. Each decision
has one value, here; the screens, the services and clustering read it rather than
writing their own. There were several values for one decision -- a face was offered a
name from 0.5 in TagPup and from 0.70 in the Faces page (docs/findings.md, #69, #75).

Measured on 2026-09-24 against `ridge-track`, whose owner had marked 1,256 faces as
strangers and named 1,424 by hand, comparing each face with the closest single face of
someone named, never one in its own photo:

    cut    strangers reaching it   hand-named faces offered   right when offered
    0.50          68%                     99.8%                     98.2%
    0.70          4.9%                    96.6%                     99.1%
    0.80          0.4%                    81.9%                     99.3%
    0.85          0.1%                    63.8%                     99.2%

A wrong person is rarely the closest match at any cut; what a cut decides is how many
strangers reach someone, against how many of the owner's people are found.

A face is compared with a person's closest single face of the years around its photo
(`closest_in_era`), never with an average of them. Clustering averaged them (a mean),
The Faces page's person grid took their geometric median, and the suggester averaged every
face with no years at all (docs/findings.md, #71). Measured the same day on `ridge-track`,
against the same person's other photos:

    compared with       cut    own faces below   strangers at or above
    mean                0.70        9.7%                1.2%
    geometric median    0.70        9.9%                1.1%
    closest face        0.70        3.1%                2.7%
    closest face        0.80       18.1%                0.2%

The median gains nothing over the mean, and the closest face tells the owner's people
from strangers better than either. The same two values serve every decision: a name
is flagged as possibly wrong below the likeness a name is offered at (Cuts.offer_a_name) -- it would not even be offered -- and
clustering keeps a name it gave only while the face reaches the likeness it names unasked at (Cuts.name_without_asking), the
value it named at *(owner, 2026-09-24)*. The grid flagged below 0.85 of the median,
which is half of every correctly named face, and clustering unnamed below 0.80 of the
mean, a third of them.

A likeness is not enough on its own: a face 0.85 like one cousin and 0.84 like the other is either. The margin -- how
much more like the face its person is than the next person named -- told right from wrong far better on photo_index's
FaceNet vectors (docs/AI_PIPELINE.md, section 7, "Phase 0", held out by folder; #1532 for the curve's bias):

    precision by likeness     0.9837 at 0.70     0.9846 at 0.80
    precision by margin       0.9954 at 0.02     0.9983 at 0.04

So a name resting on likeness alone needs both: the likeness, and the margin over the second-best of everyone named
(`margins`). It gates the names given from now on and the names offered; it never takes away a name a face carries
or one given by hand (owner, 2026-10-17: applied to the names already given it would unname about 18,500 of
photo_index's 55,088).

Those readings were FaceNet's, the old face model's; its cuts went with it (2026-10-28, docs/OLD_MODEL_VESTIGES.md row
8). The rules they chose -- the closest face of the era, the likeness and the margin -- are AdaFace's too, at its own
values (ADAFACE_CUTS).
"""
import math
import threading
from dataclasses import dataclass

import numpy as np

from tagpup.core import validation

@dataclass(frozen=True)
class Cuts:
    """The likeness and the margin over the next person (`margins`) at which one face model's vectors offer a name and
    give one with no one looking. A likeness is the cosine of two vectors of one model, and two models' cosines are not on
    one scale (AdaFace's faces of one person sit far lower than FaceNet's), so each model has its own (CUTS, cuts_of):
    every decision below is a model's, asked of the cuts of the model whose vectors were compared. Callers ask these;
    the values are this module's alone (tests/test_face_values_have_one_owner.py)."""
    #: A face is offered a name -- a person looks, and accepts or not -- when it is at least this like one face named.
    offer_a_name: float
    #: A face is given a name with no one looking -- automatch, the faces New Person gathers, clustering naming a face
    #: whose photo's keywords name the person -- when it is at least this like one face named.
    name_without_asking: float
    #: ... and only when it is at least this much more like that person than the next person named.
    name_margin: float
    #: A face is offered a name only when it is at least this much more like that person than the next one.
    offer_margin: float
    #: Faces at least this alike are grouped together before anyone is named: cluster-faces' radius
    #: (tagpup.services.identities) and Identify's grouping of the nameless (tagpup.ml.grouping), as a distance there
    #: (group_distance).
    group_at: float
    #: Where the values come from.
    source: str

    def band(self, similarity, margin):
        """The band a face this alike a person, by this margin over the next person, is shown in: "likely" when it
        could be named unasked, "possible" when it would be offered, else None. The Faces page's candidates, suggestions and
        diagnostics had four sets of numbers for this (0.75/0.60, 0.85, 0.8/0.65, 0.8); the server now names the band
        and the page shows it *(owner, 2026-09-24)*."""
        if self.names_unasked(similarity, margin):
            return "likely"
        if self.is_offered(similarity, margin):
            return "possible"
        return None

    def is_offered(self, similarity, margin):
        """Is a face `similarity`-like the person, and `margin` more like them than the next person (`margins`), worth
        offering as its name?"""
        return similarity is not None and similarity >= self.offer_a_name and margin >= self.offer_margin

    def names_unasked(self, similarity, margin):
        """May a face `similarity`-like the person, and `margin` more like them than the next person (`margins`), be
        given their name with no one looking? A name the face carries is asked no margin -- the margin never takes a
        name away (owner, 2026-10-17) --: its caller passes math.inf."""
        return similarity is not None and similarity >= self.name_without_asking and margin >= self.name_margin

    def gathers_for_a_new_person(self, similarity, margin):
        """Is a nameless face `similarity`-like the face New Person was opened on, and `margin` more like it than like
        anyone named, gathered for the new person? As like as naming unasked asks, since they are named together; but
        gathering is an offer the owner looks over before naming, so the margin is the offer's (owner, 2026-10-17)."""
        return similarity is not None and similarity >= self.name_without_asking and margin >= self.offer_margin

    def names_from_the_tag(self, similarity, margin):
        """May a face be given the name of a person its photo's keywords name, with no one looking? The keyword says
        the person is in the photo, so the likeness need only be one a name is offered at (#902); it does not say which
        face is theirs, which is what the margin says, so that is the margin of naming unasked (owner, 2026-10-17)."""
        return similarity is not None and similarity >= self.offer_a_name and margin >= self.name_margin

    def might_name_unasked(self, similarities, slack):
        """Which of `similarities` (an array) names_unasked could accept, were each off by as much as `slack`: for a
        rough first look that must miss none it would name (tagpup.services.identify.UnnamedFaces)."""
        return similarities >= self.name_without_asking - slack

    @property
    def group_distance(self):
        """group_at as the distance between two unit vectors: what DBSCAN, which works in distances, is given."""
        return distance(self.group_at)

    def looks_wrong(self, similarity):
        """Is a name on a face only `similarity`-like its person worth a second look? Below the value it would be
        offered at, it would not even have been suggested."""
        return similarity is not None and similarity < self.offer_a_name


#: AdaFace's (SCRFD and AdaFace's vectors). Read off the phase 3 gate (docs/AI_PIPELINE.md, merge 3 slice C,
#: 2026-10-20): ridge-track and harbour_parkrun pooled, the open set (a face alone in its folder counted, every name it is
#: given wrong), at the precision the owner chose, 0.99 (2026-10-20): a margin of 0.205 and a likeness of 0.520 to name
#: unasked (FaceNet's on the same reading: 0.140 and 0.795). The two a name is offered at are the same reading at
#: precision 0.98 (owner, 2026-10-20: where FaceNet's 0.70 sits, an offer the owner looks over): a likeness of 0.310
#: and a margin of 0.090.
#: The grouping radius, 0.80: a read-only measurement (2026-10-20) on ridge-track and harbour_parkrun, 2,849 named faces
#: holding both vectors, pooled: AdaFace at 0.80 groups as impurely as FaceNet at 0.885 (33 wrong pairs, 1 to 2 impure
#: clusters; pair precision 99.68% against 99.48%, purity 0.9988 against 0.9976) and groups 1,646 named faces against
#: FaceNet's 1,243. AdaFace's curve is flat from 0.65 to 0.82. A thin sample, and the chaining over a whole library is
#: not yet seen: a read-only cluster-faces rehearsal on AdaFace's vectors is to follow.
ADAFACE_CUTS = Cuts(offer_a_name=0.310, name_without_asking=0.520, name_margin=0.205, offer_margin=0.090, group_at=0.80,
                    source="the phase 3 gate, open set, pooled (2026-10-20): naming at precision 0.99, offering at 0.98;"
                           " grouping at FaceNet's impurity on 2,849 named faces (2026-10-20)")

#: Each face model's cuts, by its key: every model a library can be put on (tagpup.core.validation.FACE_MODELS) has
#: its own.
CUTS = {validation.SCRFD_ADAFACE: ADAFACE_CUTS}


def cuts_of(model):
    """The cuts the vectors of face model `model` (its key: tagpup.store.faces.model_key) are read by."""
    return CUTS[model]


def distance(similarity):
    """The distance between two unit vectors whose cosine similarity is `similarity`:
    what the clustering code, which works in distances, compares against."""
    return math.sqrt(2.0 - 2.0 * similarity)



def margins(table):
    """How much more like each face each person of `table` (a row a face, a column a person: a likeness, NaN or -inf
    where there is none) is than the most alike of the others: for the face's best person, the margin over the
    second-best; for anyone else, how far behind the best (negative, or 0 in a tie). NaN where there is no likeness; a
    person with nobody else to be behind has an infinite margin. The one place a margin is worked out: every gate's
    margin comes from here (tests/test_face_values_have_one_owner.py)."""
    table = np.asarray(table, dtype=np.float64)
    flat = table.ndim == 1
    values = np.atleast_2d(table)
    present = np.isfinite(values)
    values = np.where(present, values, -np.inf)
    found = np.full(values.shape, np.nan)
    if not values.shape[1]:
        return found[0] if flat else found
    first = np.argmax(values, axis=1)
    best = values[np.arange(len(values)), first]
    second = (np.partition(values, values.shape[1] - 2, axis=1)[:, values.shape[1] - 2] if values.shape[1] > 1
              else np.full(len(values), -np.inf))
    others = np.where(np.arange(values.shape[1])[None, :] == first[:, None], second[:, None], best[:, None])
    with np.errstate(invalid="ignore"):
        found = np.where(present, values - others, np.nan)
    return found[0] if flat else found


def ranked(row, limit=None):
    """[(column, likeness, margin)] of the people of `row` (one face's row of a table `margins` reads) that have a
    likeness, the most alike first -- the first of a tie by column -- and at most `limit` of them."""
    row = np.asarray(row, dtype=np.float64)
    margin = margins(row)
    order = [int(column) for column in np.argsort(-np.where(np.isfinite(row), row, -np.inf), kind="stable")
             if np.isfinite(row[column])]
    return [(column, float(row[column]), float(margin[column])) for column in order[:limit]]


def best_of(table):
    """(the column, likeness and margin of each face's best person) of `table`, as arrays a row a face: the column -1
    and NaNs for a face with no likeness. For a block of faces at once, as `ranked` is for one."""
    table = np.atleast_2d(np.asarray(table, dtype=np.float64))
    if not table.shape[1]:
        return np.full(len(table), -1), np.full(len(table), np.nan), np.full(len(table), np.nan)
    present = np.isfinite(table)
    columns = np.argmax(np.where(present, table, -np.inf), axis=1)
    rows = np.arange(len(table))
    found = present[rows, columns]
    return (np.where(found, columns, -1), np.where(found, table[rows, columns], np.nan),
            np.where(found, margins(table)[rows, columns], np.nan))


def best(row, columns, among=None, skip=()):
    """(person, likeness, margin over the next of them, `margins`) of the highest of `row` -- one face's row of
    FaceRows.likeness, read by the `columns` ({person: column}, FaceRows.columns) it came with -- of `among` (everyone in
    it, without) but those in `skip`; the first of a tie in `among`'s order, or the columns'; (None, None, None) with
    nobody to compare. The columns travel with the row, so a person added since cannot shift what it is read as."""
    if among is None:   # everyone: the skipped masked, not a list of everyone made a face (the last pass asks 96,000)
        names, values = list(columns), _without(row, columns, skip)
    else:
        names = [name for name in among if name in columns and name not in skip]
        values = np.asarray(row)[[columns[name] for name in names]] if names else np.asarray(row)[:0]
    column, likeness, margin = (float(each[0]) for each in best_of(values))
    if column < 0:
        return (None, None, None)
    return (names[int(column)], likeness, margin)


def margin_of(row, columns, name, skip=()):
    """The margin (`margins`) of `name` over everyone else of `row` (as `best` reads it) but those in `skip`: NaN when
    `name` has no likeness in it."""
    if name not in columns:
        return float("nan")
    return float(margins(_without(row, columns, skip, keep=name))[columns[name]])


def _without(row, columns, skip, keep=None):
    """`row` with the people of `skip` but `keep` left out (NaN, which `margins` reads as no likeness)."""
    values = np.array(row, dtype=np.float64)
    for name in skip:
        if name != keep and name in columns:
            values[columns[name]] = np.nan
    return values


def _window(age):
    """Years either side of a photo that a person's faces are drawn from, by how old the
    person was then -- years since their first photo: faces change fastest in the young."""
    return 1 if age <= 4 else 2 if age <= 12 else 3 if age <= 16 else 4 if age <= 20 else 5


def in_era(years, usable, year):
    """Of a person's faces `usable` (a mask), taken in `years` (NaN undated), those a face taken in `year` is compared
    with: the window for the person's age then (`_window`, from their first usable face), widened a year at a time to five
    until it holds five faces, else every usable one; every usable one for an undated face (`year` None or NaN) or a
    person with no dated face. The owner kept the age-based window (2026-10-22: on photo_index the era helps from about
    three years out, docs/AI_PIPELINE.md phase 4a)."""
    if year is None or year != year:
        return usable
    dated = usable & ~np.isnan(years)
    if not dated.any():
        return usable
    width = _window(year - np.nanmin(np.where(usable, years, np.nan)))
    while True:
        chosen = dated & (np.abs(years - year) <= width)
        if chosen.sum() >= 5 or width >= 5:
            break
        width += 1
    return chosen if chosen.sum() >= 5 else usable


class FacesByPerson:
    """The faces of a matrix kept one row a face -- the named or decided faces of tagpup.services.identify -- grouped by
    their person, so that a face's likeness to each person is to their closest face of the years around its own
    (`table`, `in_era`), in a table `margins` reads: the one gallery of who a face looks like (#1737).
    `people` is each row's person: a person's id, or any number that tells them apart; `years` each row's photo's year
    (core.dates.era_year, NaN undated), or None for no years at all. `keys` are the people of the table's columns, in
    order of their id; `first` the row of each one's first face."""

    def __init__(self, people, years=None):
        people = np.asarray(people)
        self.order = np.argsort(people, kind="stable")
        ordered = people[self.order]
        self.starts = np.flatnonzero(np.r_[True, ordered[1:] != ordered[:-1]]) if len(ordered) else np.zeros(0, np.intp)
        self.ends = np.r_[self.starts[1:], len(ordered)].astype(np.intp)
        self.keys = ordered[self.starts].tolist()
        self.first = self.order[self.starts].tolist()
        self.in_order = bool(np.array_equal(self.order, np.arange(len(self.order))))
        #: The rows' years in `grouped`'s order, or None.
        self.years = None if years is None else np.asarray(years, dtype=np.float64)[self.order]
        self._eras = {}   # year -> the addend of `_era`, made when a face of that year is first asked

    def _era(self, year):
        """For a face of `year` none of whose comparisons is left out: 0 on each face (in `grouped`'s order) `in_era`
        chooses, -inf on the rest. Worked out once a year and kept: a person and a year choose the same faces for every
        face asked (#1530)."""
        found = self._eras.get(year)
        if found is None:
            chosen = [in_era(self.years[start:end], np.ones(end - start, dtype=bool), year)
                      for start, end in zip(self.starts.tolist(), self.ends.tolist())]
            found = self._eras[year] = np.where(np.concatenate(chosen), 0, -np.inf).astype(np.float32)
        return found

    def _picked(self, values, column, year):
        """The faces of the person of `column` that a face of `year` is compared with, given its likeness to each of them
        (`values`, -inf where the caller left one out: its own face, photo or folder): `in_era` of those left in."""
        start, end = self.starts[column], self.ends[column]
        usable = np.isfinite(values)
        return usable if self.years is None else in_era(self.years[start:end], usable, year)

    def grouped(self, matrix):
        """`matrix`'s rows (or a vector's entries) in the order `table` reads them as `grouped`: a matrix many blocks of
        faces are compared with is put in order once, not each product (a product of 512 faces with 55,000 named ones
        took 0.18 s to reorder, against 0.01 s to reduce, measured 2026-10-17). Rows already in that order are the
        matrix itself, not a copy."""
        return matrix if self.in_order else matrix[self.order]

    def table(self, similarities, grouped=False, years=None, only=None):
        """Each face's likeness to each person, from `similarities` (a row a face, a column a face of the matrix; in
        `grouped`'s order when `grouped`; -inf on a face the caller leaves out): a person's is their closest face of those
        `in_era` chooses for the face's year (`years`, one a row, NaN or None undated; None for every row undated: all
        years); -inf where none is. A row that leaves out one of a person's faces has that person's window worked out
        from the faces left in, as the faces of its own photo were left out of the window before (#1737).

        `only` (column indexes): the table of those people alone, `similarities` (grouped) holding their faces only, one
        person after another in `only`'s order (`segments`): the same values as those columns of the whole table."""
        similarities = np.atleast_2d(similarities)
        if not len(self.keys) or (only is not None and not len(only)):
            return np.zeros((len(similarities), 0), dtype=similarities.dtype)
        values = similarities if grouped or only is not None else similarities[:, self.order]
        if only is None:
            columns, starts, positions = range(len(self.keys)), self.starts, None
        else:
            columns, positions = list(only), self.segments(only)
            starts = np.r_[0, np.cumsum(self.ends[columns] - self.starts[columns])[:-1]].astype(np.intp)
        if years is None or self.years is None:
            return np.maximum.reduceat(values, starts, axis=1)
        years = np.array([np.nan if year is None else year for year in years], dtype=np.float64).reshape(-1)
        found = np.empty((len(values), len(columns)), dtype=values.dtype)
        undated = np.isnan(years)
        if undated.any():
            found[undated] = np.maximum.reduceat(values[undated], starts, axis=1)
        for year in np.unique(years[~undated]).tolist():
            rows = np.flatnonzero(years == year)
            part = values[rows]
            era = self._era(int(year))
            found[rows] = np.maximum.reduceat(part + (era if positions is None else era[positions]), starts, axis=1)
            left_out = np.logical_or.reduceat(np.isneginf(part), starts, axis=1)
            for row, local in zip(*np.nonzero(left_out)):
                column = columns[local]
                segment = part[row, starts[local]:starts[local] + self.ends[column] - self.starts[column]]
                picked = self._picked(segment, column, int(year))
                found[rows[row], local] = segment[picked].max() if picked.any() else -np.inf
        return found

    def segments(self, only):
        """The positions, in `grouped`'s order, of the faces of the people of columns `only`, one person after another."""
        return np.concatenate([np.arange(self.starts[c], self.ends[c]) for c in only]) if len(only) else np.zeros(0, np.intp)


class FaceRows(tuple):
    """(ids, people, matrix) of the faces kept one row a face (tagpup.services.identify.named_faces, decided_faces), as
    their callers unpack them, holding their grouping by person (`by_person`): made once for the matrix, the first time it
    is asked, and kept with it for as long as the matrix is kept (tagpup.jobs.identify's cache) -- the strip asked it once a
    face, and each regrouped 55,000 named faces (about 0.34 s against 0.22 s for 40 faces). The rows are put in the order
    of their people's ids when made, so the grouping's matrix is the matrix itself: one copy of it is kept, not two (about
    110 MB on photo_index). Every caller reads a row's face and person from these same lists.

    `key` is the face model the vectors were read under (tagpup.store.faces.model_key): kept between requests, the rows
    may be one model's while the library has been switched to the other since, so a reader compares them only with
    vectors of the same key (`under`), by that key's cuts. `years` (each row's photo's core.dates.era_year, None
    undated) and `photos` (each row's photo id) travel with the rows: a face is compared with a person's faces of the
    years around its own and never with a face of its own photo (`likeness`)."""

    def __new__(cls, ids, people, matrix, key, years=None, photos=None):
        years = None if years is None else [np.nan if year is None else year for year in years]
        if matrix is not None and len(people) > 1:
            order = np.argsort(np.asarray([person.id for person in people]), kind="stable")
            if not np.array_equal(order, np.arange(len(order))):
                ids, people, matrix = [ids[n] for n in order], [people[n] for n in order], matrix[order]
                years = None if years is None else [years[n] for n in order]
                photos = None if photos is None else [photos[n] for n in order]
        rows = super().__new__(cls, (ids, people, matrix))
        rows.key = key
        rows.years = None if years is None else np.asarray(years, dtype=np.float64)
        rows.photos = None if photos is None else list(photos)
        rows._grouping = rows._positions = rows._columns = None
        rows._making = threading.Lock()
        return rows

    @classmethod
    def of(cls, rows):
        """`rows` as FaceRows: themselves, or a plain (ids, people, matrix, key[, years, photos]) made into them."""
        return rows if isinstance(rows, cls) else cls(*rows)

    @classmethod
    def made(cls, rows, key):
        """FaceRows of `rows` (face id, person, vector -- bytes as the library stores it, or an array --, photo id, era
        year), under the face model `key`, each vector made unit: the one way every gallery of who a face looks like is
        built. A zero vector has no direction to compare and is left out (none in the three libraries, 2026-10-22)."""
        ids, people, vectors, photos, years = [], [], [], [], []
        for face_id, person, vector, photo, year in rows:
            vector = (np.frombuffer(vector, dtype=np.float32) if isinstance(vector, bytes)
                      else np.asarray(vector, dtype=np.float32).reshape(-1))
            norm = float(np.linalg.norm(vector))
            if norm:
                ids.append(face_id)
                people.append(person)
                vectors.append(vector / norm)
                photos.append(photo)
                years.append(year)
        return cls(ids, people, np.stack(vectors) if vectors else None, key, years, photos)

    def under(self, key):
        """These rows, when their vectors are face model `key`'s; else none (no rows, of `key`): one model's vectors are
        never compared with the other's. Rows of another key are of a switch committed between two reads of one decision
        (the next read of the named faces is the new model's: their cache's fingerprint holds the model)."""
        return self if self.key == key else FaceRows([], [], None, key)

    def likeness(self, vectors, years=None, photos=None, skip=None, only=None):
        """Each of `vectors`' (a row a face, unit, the rows' model's) likeness to each person of the rows (a column each,
        in `by_person`'s keys): to the person's closest face of the years around the face's own (`years`, one a row, None
        undated; FacesByPerson.table), never a face of the face's own photo (`photos`, a photo id a row, or None) nor the
        face itself (`skip`, a face id a row, or None). The one gallery of who a face looks like: the strip, the boxes,
        Identify, automatch, Name faces from tags, Suggest and clustering ask it (#1737).

        `only` (columns of `by_person`'s keys): those people's columns alone, compared with their faces alone -- a
        person's Identify grid ranks thousands of faces against one person, and the product with every named face was
        most of its first open (6 s of 12 for a person with 27,802 candidates, 2026-12-12)."""
        grouping, grouped = self.by_person
        if grouped is None:   # nobody named: a row a face, no column
            return np.zeros((len(np.atleast_2d(vectors)), 0 if only is None else len(only)), dtype=np.float32)
        if only is not None and len(set(only)) != len(only):
            raise ValueError("a person's column is asked once")   # one position, one column: the masks would miss a copy
        positions = None if only is None else grouping.segments(only)
        similarities = np.atleast_2d(vectors) @ (grouped if positions is None else grouped[positions]).T
        local = None
        if positions is not None:
            local = np.full(len(grouped), -1, dtype=np.intp)
            local[positions] = np.arange(len(positions))
        where = self._where()
        for marks, asked in ((where[0], photos), (where[1], skip)):
            for row, key in enumerate(() if asked is None else asked):
                found = marks.get(key, [])
                if local is not None:
                    found = [n for n in local[found].tolist() if n >= 0] if len(found) else []
                similarities[row, found] = -np.inf
        return grouping.table(similarities, grouped=True, years=years, only=only)

    def likeness_of(self, person, vectors, years=None, photos=None):
        """`person`'s column of `likeness` (a key of `columns`), worked out against their faces alone: a page of one
        person's faces, or a name clustering gave asked again, compares a face with one person, not with everyone named.
        -inf where they have no face to compare (or none at all)."""
        vectors = np.atleast_2d(vectors)
        found = np.full(len(vectors), -np.inf, dtype=np.float32)
        column = self.columns.get(person)
        if column is None:
            return found
        grouping, grouped = self.by_person
        start, end = int(grouping.starts[column]), int(grouping.ends[column])
        similarities = vectors @ grouped[start:end].T
        own = self._where()[0]
        for row in range(len(vectors)):
            segment = similarities[row]
            for position in own.get(None if photos is None else photos[row], ()):
                if start <= position < end:
                    segment[position - start] = -np.inf
            year = None if years is None else years[row]
            picked = grouping._picked(segment, column, None if year is None or year != year else int(year))
            if picked.any():
                found[row] = segment[picked].max()
        return found

    @property
    def columns(self):
        """{person's id: their column of `likeness`}: what `best` and `margin_of` read a row by."""
        if self._columns is None:
            self._columns = {key: column for column, key in enumerate(self.by_person[0].keys)}
        return self._columns

    def _where(self):
        """({photo id: the positions of its faces in `by_person`'s order}, {face id: its position}), made when first
        asked: a face's own photo is left out by its few positions, not a comparison along every row."""
        if self._positions is None:
            photos, faces = {}, {}
            grouped_photos = self._grouped()[3]
            for position, face in enumerate(self.ids_grouped.tolist()):
                faces.setdefault(face, []).append(position)
                if grouped_photos is not None:
                    photos.setdefault(grouped_photos[position], []).append(position)
            self._positions = (photos, faces)
        return self._positions

    @property
    def by_person(self):
        """(FacesByPerson of the rows' people -- a person's id each --, the matrix in its `grouped` order, or None)."""
        return self._grouped()[:2]

    @property
    def ids_grouped(self):
        """The rows' face ids in `by_person`'s order, an array: to leave one face out of a product with the grouped matrix."""
        return self._grouped()[2]

    def _grouped(self):
        if self._grouping is None:
            with self._making:
                if self._grouping is None:
                    ids, people, matrix = self
                    grouping = FacesByPerson([person.id for person in people], self.years)
                    self._grouping = (grouping, grouping.grouped(matrix) if matrix is not None else None,
                                      grouping.grouped(np.asarray(ids)),
                                      None if self.photos is None else grouping.grouped(np.asarray(self.photos)).tolist())
        return self._grouping


def singled_out(votes):
    """The one person (or face) `votes` ({who: how many votes}) gives more than any other, or None. A tie at the top is no
    evidence of who is who: the first of a tie by id order was written as a name, a coin toss (owner, 2026-10-15; #1374,
    #1454). Clustering's keyword vote asks it, and its process of elimination, whose candidates have a vote
    each: one face and one person left is the pairing, two of either are a tie."""
    ranked = sorted(votes.values(), reverse=True)
    if not ranked or (len(ranked) > 1 and ranked[0] == ranked[1]):
        return None
    return max(votes, key=votes.get)


def across_frames(offers):
    """{person: (best likeness, in how many pictures)} of the people `offers` ([{person: likeness}], one a picture: a
    clip's frames, or a photo's one picture) offer: every person offered in any picture, at the best likeness, with the
    number of pictures that offered them, first offered first. No second threshold: a person offered from one frame
    stands, at the cut each frame was offered at (owner, 2026-11-13, "PEOPLE ON CLIPS ARE TRANSIENT")."""
    found = {}
    for offered in offers:
        for person, likeness in offered.items():
            best, seen = found.get(person, (likeness, 0))
            found[person] = (max(best, likeness), seen + 1)
    return found


# ---- Faces in the background ---------------------------------------------------------

#: The share of the picture's shorter side under which an unnamed face is background, not shown on TagPup's photo (owner,
#: 2026-11-02, from the counts in ridge-track: 13% of its faces, 39 of its 2,574 named). Relative, since the photos are exports of
#: every size: the 40 px floor of a new face (images.NEW_FACE_FLOOR) keeps what cannot be recognised out of the library, this
#: keeps the people behind the subject off the page.
BACKGROUND_SHARE = 0.02


def is_background(box, size):
    """Whether a face in `box` ([x1, y1, x2, y2]) is under BACKGROUND_SHARE of its picture's shorter side, `size` the
    photo's (width, height) as its row stores them (photos.width, height, migration 39: the frame the boxes are in).

    The one rule of the face in the background (#2738, #2761): the photo's strip and boxes, Organize's suggestions,
    Suggest, cluster-faces and Name faces from tags each ask it with the stored size, never a look at the file, so they
    give one answer for one face. A size not read -- NULL: a header that could not be read, a clip, a row an undo put back
    from before migration 39, a photo the library has no row for -- puts no face in the background (DECISIONS
    2026-11-12, "A FACE ON A PICTURE OF NO STORED SIZE IS NOT IN THE BACKGROUND"). A box is four numbers, as detection
    records it: none of the 199,648 stored in the three libraries is not (counted 2026-11-12)."""
    if not size or not all(size):
        return False
    return min(box[2] - box[0], box[3] - box[1]) < BACKGROUND_SHARE * min(size)


# ---- One face in two detections ------------------------------------------------------

#: Two boxes are one face at this overlap or more (docs/AI_PIPELINE.md, phase 3's carrying rule: a face kept or lost
#: between two detections).
SAME_FACE = 0.5


def iou(a, b):
    """The overlap of two boxes (x1, y1, x2, y2): their intersection over their union, 0 for none."""
    across = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    down = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    shared = across * down
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared
    return shared / union if union > 0 else 0.0


def pairs(boxes, others, at=SAME_FACE, first=()):
    """{index in boxes: index in others}: each box paired once with the other it overlaps most, the largest overlaps
    first, at `at` (SAME_FACE) or more; of equal overlaps the lower indexes first, so a tie is settled the same way
    every run. The boxes at the indexes in `first` are paired before the rest (a named face before an
    unnamed duplicate of it, owner 2026-10-18)."""
    first = set(first)
    candidates = sorted(((overlap, i, j) for i, a in enumerate(boxes) for j, b in enumerate(others)
                         for overlap in (iou(a, b),) if overlap >= at),
                        key=lambda each: (each[1] not in first, -each[0], each[1], each[2]))
    paired, taken = {}, set()
    for _overlap, i, j in candidates:
        if i not in paired and j not in taken:
            paired[i] = j
            taken.add(j)
    return paired


# ---- Everyone's faces ----------------------------------------------------------------

def unit(embedding):
    """`embedding` as a flat float32 vector of length one (itself when it is all zeros): what a face is compared by."""
    vector = np.asarray(embedding, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm else vector
