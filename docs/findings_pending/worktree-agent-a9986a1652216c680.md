# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 owner, Task Manager | wrong: every TagPup process commits about 2.4 GB it never uses, which the owner sees in Task Manager's commit column and in the machine's commit charge: each running `python -m tagpup.mcp` 2,489 MB private (102 MB resident), the server's imports 2,472 MB, the CLI's 2,463 MB, counted 2026-12-20 on this PC (16 logical CPUs). Not a query: numpy's and faiss's bundled OpenBLAS each reserve a buffer per thread as they load (numpy 6 to 497 MB, faiss to 2,430 MB, scipy +500 MB); faiss reaches the MCP through tagpup/services/search.py, which imports tagpup/ml/vector_index.py. OPENBLAS_NUM_THREADS alone bounds both (1: numpy 15 MB, faiss 23 MB; 4: 112 and 504 MB); only the tests set it (tests/__init__.py), no entry point does. Fix: one owner sets it before numpy loads, first in each entry point (the MCP 1, the server and the CLI 4), the owner's own value kept. | open |
