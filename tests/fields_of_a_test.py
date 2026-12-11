"""ExifTool's read of photos in the shape the index records them (index_shaped), as every read of the index was
before the library read its own (J2b, P1; ExifTool's read arm gone at X2 of docs/plans/metadata-step-x.md): the oracle
the own reader is held to.
"""
from tagpup.core import fields, paths
from tagpup.files import field_values, metadata
from tests import oracle


def index_shaped(exiftool_path, photo_paths):
    """{paths.key(path): {"raw_metadata": ExifTool's row as Fields.whole records it (metadata.structured), "baked": the
    bake's fields it holds}} of each of `photo_paths`, read by ExifTool asked the index's fields and the bake's under
    `-struct` in a session that knows TagPup's namespace: as the index read a photo before the library read its own."""
    with oracle.ExifToolSession(executable=exiftool_path, config_file=oracle.config_path()) as et:
        rows = et.get_tags(list(photo_paths), tags=list(fields.METADATA_FIELDS) + list(field_values.BAKE_FIELDS),
                           params=["-struct"])
    found = {}
    for row in rows:
        baked = {key: row.pop(key) for key in field_values.BAKE_FIELDS if key in row}
        found[paths.key(row["SourceFile"])] = {"raw_metadata": metadata.structured(row), "baked": baked}
    return found
