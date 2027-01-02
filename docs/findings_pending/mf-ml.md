# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 model-files-read-only ML worker | low: the newest torch uv resolves for the Linux locks is 2.16.0 (with torchvision 0.29.2), and it has no `torch.jit.load`: `tagpup/ml/scrfd_adaface.py` loads the face detector's two TorchScript files with it, so under 2.16.0 the face models fail to load (the proof's run raised `AttributeError: module 'torch.jit' has no attribute 'load'`). 2.15.0 still exports it (deprecated, a FutureWarning each load). The Linux locks are held at torch 2.15.0 and torchvision 0.29.2 (`tools/lock_packages.py` `APART_ON_LINUX`, said in its comment and docs/DEVELOPMENT.md). A torch past 2.15 needs the detector made in another form (torch.export), a change to every library's detector files. user action: a relock of the Linux locks past 2.15 | decided: held at 2.15.0, the newest torch whose proof passes (vectors, boxes and landmarks against 2.5.1's); the detector's form is a question for when a torch past 2.15 is wanted |
