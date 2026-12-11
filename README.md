# 🐶 TagPup

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Platform Windows](https://img.shields.io/badge/platform-Windows-lightgrey.svg)](#preconditions)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**TagPup** is a unified, private desktop suite for offline photo tagging, sequential renaming, camera clock time-shifting, and local semantic search. Just like a loyal retriever puppy, TagPup sniffs out your photos' visual features and faces, fetches metadata, and tags your files to keep them organized.

Unlike cloud-dependent services, TagPup operates **100% locally** using PyTorch, CLIP, face recognition models, and its own JPEG, PNG, TIFF and clip readers and writers to manage your physical photo files securely on your hard drive.

---

## 🗺️ System Architecture

TagPup is structured around two equally important pillars:

```
┌──────────────────┐                            ┌──────────────────┐
│   TagPup GUI     │ (tagpup_web.py)            │   AI CLI Engine  │ (tagpup_cli.py)
│  (Local Web UI)  │                            │  (Advanced CLI)  │
└────────┬─────────┘                            └────────┬─────────┘
         │                                               │
         ├─ Folder Browser & Multiselect                 ├─ Semantic CLIP Embeddings
         ├─ Batch Keywords & People Tagging              ├─ Vector Search Index (FAISS)
         ├─ Sequential Renaming & Eviction               ├─ Face Clustering (DBSCAN)
         ├─ Camera Time-Shift Highlight                  ├─ Zero-Shot Year Consensus
         └─ Interactive Taxonomy Tree                    └─ Own Metadata Writes   
```

---

## 🖥️ 1. TagPup GUI (Visual Metadata Editor)

The **TagPup GUI** is a lightweight, responsive local web interface designed to manage folder visual hierarchies and edit photo file metadata directly.

### Key Visual Features
*   **Home: On This Day**: TagPup opens on this date in every past year, as a day, a week or a month, with who and what is on those photos; hide a photo, a person or a day, or share what it shows as one picture.
*   **Browse, Search & Filter**: Browse the library by folder, keyword, person or date, search it by words and tags, or combine rows with the Tree filter (any of, must, not); toggle thumbnail dimensions (Small, Medium, Large), and select photo ranges (Shift-Click support).
*   **Photo Details**: Title and caption, people and keywords, Date Taken, Rotate and Mirror, and the faces found on the photo, each a click to name.
*   **Smart Sequential Renaming**: Sequential renaming based on the library's rename format, `{grouping} - {index} - {caption}` unless changed in Settings; one folder at a time, or one photo by its grouping. Automatically evicts folder name conflicts to temporary filenames and stores the original filename in image metadata.
*   **Tag Taxonomy Tree Manager**: The library's Tags page (the rail's **Tags**), an interactive collapsible tree. Easily create sub-tags, toggle whether categories are autocomplete-hidden, mark folders as custom "People" roots, and safely check image usage before deleting tags. Supports dynamic renaming which cascades to descendant nodes and updates image tags on disk.
*   **Interactive Tag Resolution**: When adding a new tag or person, TagPup displays placement prompts. It prompts which root category the tag belongs to, prevents duplicates, and resolves ambiguous leaf names.
*   **Camera Time-Shifting**: Toggles a clock adjustment panel to offset capture timestamps recursively for specific camera models.
*   **On a Phone**: `/<library>/mobile.html` is TagPup on a phone: Today, Library, Photos and Filter. A phone opening any link to TagPup lands there; Desktop view, at the foot of Library, opens the full page.

*For details on the interface layout, shortcuts, and mechanics, refer to the [TagPup GUI Specification](docs/SPEC_TAGPUP_GUI.md).*

---

## ⚙️ 2. AI CLI Engine (Advanced Indexing & Semantic Search)

The **AI CLI Engine** is the underlying machine learning backend that indexes visual features, matches face coordinates, and computes predictions.

### Key Scenarios & Capabilities
*   **Incremental Indexing**: Generates visual embeddings using the photo model named in the library's settings (**SigLIP 2** SO400M, 1152-dimensional, every library's), and finds and recognises faces with **SCRFD + AdaFace**. Incremental indexes scan quickly by skipping files with matching sizes and timestamps.
*   **Semantic natural language search**: Cosine similarity queries against the FAISS vector database index, allowing you to find files by writing natural text prompts (in the TagPup page's search).
*   **Automated Tag Suggestion**: Infers keywords using visual similarity, decay-weighted capture timestamps, path hints, and event-level consensus.
*   **Face Profile Self-Tuning**: `cluster-faces`, run by hand, clusters face vectors using **DBSCAN** and labels identity centroids by analyzing photo metadata. Each index matches the new faces it found with the named ones, and Suggest recognizes known faces in untagged images to boost tagging predictions.

*For CLI commands references, algorithmic rules, and parameters, refer to the [CLI Specification](docs/SPEC_TAGPUP_CLI.md).*

---

## 🚀 Getting Started

> [!TIP]
> For a conceptual, step-by-step walkthrough of how TagPup works—from importing photos to auto-matching faces and using AI suggestions—check out the [Getting Started Tutorial](docs/TUTORIAL.md).

### 📋 Preconditions
- **OS:** Windows 10 or 11
- **Python:** Python 3.10+ added to your system PATH
- **ExifTool:** Installed on your computer (expected path: `%USERPROFILE%\AppData\Local\Programs\ExifTool\exiftool.exe`, else the one on PATH), for the tests alone: they check the library's own reads and writes against it; no library names one.

### 🔧 Installation & Setup

1. **Clone or download** this repository.
2. **Run the setup script** to initialize the virtual environment (`.venv`), install PyTorch (with GPU/CUDA acceleration if supported), SigLIP 2 (open_clip), FAISS, and the face models (SCRFD, AdaFace).

   **Using PowerShell:**
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup.ps1
   ```

   **Using Command Prompt:**
   ```cmd
   setup.bat
   ```

3. **Launch the Application**:
   You can start each interface directly using a single command:

   *   **Start Folder Tagging (TagPup GUI)**:
       ```cmd
       .venv\Scripts\python tagpup_web.py --open tagpup
       ```
   *   **Start Face Matching (TagTuner)**:
       ```cmd
       .venv\Scripts\python tagpup_web.py --open tuner
       ```

---

## 📚 Project Documentation Directory

For guides, tutorials, specifications, and schemas:
*   📖 [Getting Started Tutorial](docs/TUTORIAL.md): High-level concept tutorial on building your photo taxonomy and utilizing confidence-based AI suggestions.
*   💡 [Usage & CLI Examples](docs/EXAMPLE.md): Practical commands cheat sheet, setup instructions, indexing, clustering, and searching walkthroughs.
*   🖥️ [TagPup GUI Specification](docs/SPEC_TAGPUP_GUI.md): Detailed design guidelines, folder browser actions, tag taxonomy tree manager, and metadata resolution prompts.
*   🎯 [TagTuner UI Specification](docs/SPEC_TAGTUNER.md): Face tuning grid mechanics, autocompletes, DBSCAN identity matching, and profile workflows.
*   🐶 [AI CLI Engine Specification](docs/SPEC_TAGPUP_CLI.md): Machine learning architecture, CLIP embeddings, consensus scoring formulas, and CLI parameters.
*   🗄️ [Database Specification](docs/DATABASE.md): SQLite schema table structures and visual Entity-Relationship/Data-Flow diagrams.
*   🛠️ [Development Notes](docs/DEVELOPMENT.md): running the suites, how the jsdom harness works, and the traps that have cost real time.
*   🏗️ [Architecture](docs/ARCHITECTURE.md): the map: the layers, what each package owns, the data model, the processes, and where to look for each concern.

---

## ⚙️ Settings

Each library holds its own settings: the photo model its vectors are made with, the face model, the write audit's cap, its folders (roots and ignored folders), Suggest's candidate words and the rename format. Change them on the library's Settings page (the rail's **Settings**, on TagPup or TagTuner); the ones whose change has consequences (the photo model, the face model) are locked behind a **Change...** that lists each consequence to acknowledge. Every change is recorded in the library's history and can be undone (`tagpup_cli.py --db <library> history`, `undo`).

A new library starts with the defaults. The libraries are in `data/` in the TagPup home: the folder the code is in, unless the `TAGPUP_HOME` environment variable names another.

TagPup reads no `config.ini`; one left in the home can be deleted (TagPup never touches it).

---

## 📝 License
This project is licensed under the MIT License. ExifTool is owned by Phil Harvey and licensed under its own terms.
