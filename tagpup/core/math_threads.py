"""How many threads a process's math library (OpenBLAS) runs on: set once, by the entry point, before numpy loads.

numpy and faiss each bundle an OpenBLAS (scipy a third), and each reserves a buffer for every thread it may run on as it
loads, used or not: on a 16-thread machine `import numpy` committed 497 MB, faiss took the process to 2,430 MB and scipy
to 2,930 MB, which the owner sees in Task Manager's commit column and the machine's commit charge, though only about
100 MB of it is ever resident (2026-12-20). OpenBLAS reads OPENBLAS_NUM_THREADS once, as it loads, so the number is set
here, in the environment, before anything imports numpy: `use` is the first thing each entry point does
(tagpup_web.py, tagpup_cli.py, `python -m tagpup.mcp`), and a child started through tagpup.core.processes inherits the
environment, the index's CLI among them. Measured on that machine, the one variable bounds all three copies (1 thread:
numpy 15 MB, faiss 23 MB; 4: 112 and 504 MB); OMP_NUM_THREADS is left alone, since torch takes its own CPU thread count
from it (torch's 8 is unchanged by this one), and a FAISS search already runs on its caller's thread
(tagpup.ml.vector_index.SEARCH_THREADS).

A number the owner set in the environment is kept (setdefault). Once numpy is loaded the number no longer changes
anything: that each entry point calls `use` before its first import of numpy is held by
tests/test_each_program_commits_only_the_math_threads_it_uses.py, which asks each one's OpenBLAS pools, not its source.
"""
import os

#: The variable OpenBLAS reads its thread count from as it loads.
VARIABLE = "OPENBLAS_NUM_THREADS"

#: A process that only reads the library and multiplies nothing large: the MCP server. A search is the same on one
#: thread (tagpup.ml.vector_index), and its commit falls from 2,489 MB to about 100.
LOOKING = 1

#: A process that works the faces: the server and the CLI (an index, Identify, automatch, clustering). Their large
#: products are the face likeness (core.clustering) and grouping's blocks (ml.grouping). Timed on photo_index at its
#: shape (176,164 faces, 59,092 named, 512 wide), the median of two runs a count: 2,000 faces against the named ones
#: took 960 ms on 1 thread, 620 on 2, 400 on 4, 280 on 8, 360 on 16; grouping's whole pass of blocks 295 s, 193,
#: 125, 90, 95. A search through tagpup.services.search took 15 to 31 ms at every count. Four threads cost 1.4 times
#: eight's time for a quarter of the 2.4 GB sixteen commit (the pools: about 480 MB at 4, 1,120 at 8).
WORKING = 4


def use(threads):
    """Run this process's OpenBLAS on `threads` threads, unless the environment already names a number (the owner's,
    or a parent's this process inherited). Called first by each entry point, before anything loads numpy."""
    os.environ.setdefault(VARIABLE, str(int(threads)))
