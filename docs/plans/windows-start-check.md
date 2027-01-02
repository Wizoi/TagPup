# The Windows host checks a version against its release at start, and the installer owns what the service runs (#6848); a container's roll-back says its way out (#6963)
Status: planned 2027-01-02; six units in one chain, one stage (tagpup-stage); no route, no reply shape, no schema, no
migration, nothing written to a library. Security work: it changes what the elevated installer writes and what the
service's host runs. Reviewed twice as written (integration, security; Views/AI on WM): every row folded below.
Live count: code counts on trunk 39eb13b1a (2027-01-02), read by this plan's orchestrator. No Windows service is
installed on this PC (`sc query TagPup`: no such service, 2027-01-02) and the server move (U7) has not happened; no
live Linux container. Every row is a user action in the server-install and linux-install scenarios. The Windows locks
(`locks/cpu.txt`, `locks/cu121.txt`) changed once since 2026-10-01 (9b601944c): an update that waits for the installer
is seldom.
- #6848: on Windows the service's account has Modify on `<home>\app` (`scripts/Install-TagPup.ps1` Set-Home), so a file
  written there by a process running as that account persists across a restart and the next start runs it: a version's
  files (`versions\<version>\`), a newer version's host (`<app>\host\<name>`, which bootstrap runs, host.py:333-337),
  the Python environments (`<app>\envs`, built by the updater as that account), uv's cache (`<app>\cache\uv`) and the
  model cache (the account's profile: Windows sets no HF_HOME or TORCH_HOME). `Host._refused` returns None off a
  container; `attestation.refusal` is asked only there. A server learns no tools folder today: only the host has
  `--tools`.
- #6963: in a container, `Host._roll_back` stops with `... Install a version that starts.` when the version before is
  refused or does not open the libraries (host.py:595-607): no server runs to install from, and the sentence names no
  way out that works.
Domains: Integration and apps (deploy: the host, the installer, attestation, install, the updater; docs/CONTAINER.md,
docs/SERVER_SECURITY.md); Views, search and AI for WM alone (the models folder the servers read).

Decision for WA, WH, WB, WE, WM: owner, 2027-01-02, answering the six questions of #6848 (relayed by the main session):
1. the trust root: "Installer writes it (Recommended)" -- Install-TagPup.ps1 as administrator writes trusted_root.jsonl
   and signer.json into a <Tools>\trust folder the service account can only read, refreshed each installer run;
2. on a failed check at start: "Fall back, as container (Recommended)" -- start the kept version before it; none kept:
   stay stopped, say why and the fix in the service log;
3. no trust folder yet: "Start, say once (Recommended)" -- start as today and say once that the check waits for
   Install-TagPup.ps1 run again as administrator;
4. environments and models: "Installer owns them (Recommended)" -- the installer, run as administrator, builds the
   Python environments and the models under <Tools>, read-only to the service account; an update whose lock differs
   waits for the installer, as a container's "needs a newer image";
5. a changed file found after the 10-minute keep: "Newest good older (Recommended)" -- fall back to the newest older
   installed version that passes the check and opens every library, on both platforms;
6. a floor: "Never below installer's (Recommended)" -- never start a version older than the installer's dropped
   release.
The go: "Let's close those remaining items" (2027-01-02). Earlier: "Container now, Windows later (Recommended)"
(2027-01-01).

Decision for RB: owner, 2027-01-02: "Let's close those remaining items" (#6963 among them).

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| whether a version's files are its release's, and the kind of a failure: differs (a refusal), could not read (a failed try), no ready environment (a refusal, WE) | `tagpup/deploy/attestation.py` `refusal`, its answer a `str` subclass carrying the kind | Integration | existing; a kind added; asked on Windows too |
| where the trust root and the signer file are | `attestation.Image` in a container; on Windows `<Tools>\trust` (one constant in `tagpup/deploy/__init__.py`, spelled by the installer's hand-over, a test holding them equal) | Integration | new folder, existing names |
| where a server finds the tools folder | one variable `host.environment` gives on Windows (a constant in `tagpup/deploy/__init__.py`, as KEY_VARIABLE) | Integration | new (WA) |
| this process's environments folder, and whether it builds there | one function in `tagpup/deploy/__init__.py`: `<Tools>\envs` and no build under the Windows host, `<installed>\envs` and a build for a desktop install | Integration | new (WE) |
| the installed versions, listed | one listing in `tagpup/deploy/__init__.py` (VERSION_NAME, no `.partial`), used by the host (which cannot import `install`) and `install.versions` | Integration | existing two rules made one (WH) |
| who writes `<Tools>\trust`, `<Tools>\envs`, `<Tools>\models` | the installer's hand-over, `scripts/install_app.py --service` (elevated, writes in `<Tools>` alone and reads nothing under the home or `<app>`), every run | Integration (Views/AI for the models fill it runs) | existing step, three more writes |
| the variant the service runs | the installer's `-Variant` (default cu121), given to the host as `--variant`; the host stops when machine.json's differs, as for `--repo`/`--channel` (host.py:774-781) | Integration | new (WE) |
| when the host asks the check, and what it falls back to | `Host._refused` and `Host._roll_back` (tagpup/deploy/host.py), at every start | Integration | existing, no longer container-only |
| the lowest version a host starts | the image's release in a container; the installer's drop on Windows (`Host._drop`) | Integration | existing in a container, new on Windows |
| what a stopped host names as the way out | one function of the platform and the kind of failure in host.py (the container's file-differs one is `FROM_THE_IMAGE`) | Integration | existing constant, split by kind (RB) |
| whether a release's lock can run here | `attestation.needs_a_newer_image` in a container; on Windows whether `<Tools>\envs` holds its lock's ready environment, asked by the updater before it downloads and by install | Integration | existing in a container, new on Windows (WE) |
| whether this server reads an installer-filled models folder | one predicate beside `serving.in_a_container` (true in a container, and on Windows from the tools variable), read by `clip.py` and `scrfd_adaface.py`; the words by platform in `models_folder` | Views/AI | the container's flag generalised (WM) |

## The units

One chain: WA -> RB -> WH -> WB -> WE -> WM (host.py is in every unit but WA's first item; install.py and
install_app.py along the chain). Each one concern, at most three items, under the budget.

- **WA** (#6848; tagpup-worker; Integration; security reviewer): the check's kinds, the trust folder and install's use.
  1. `attestation`: `refusal` answers a `str` subclass carrying its kind (so a container's host, unchanged, still reads
     a sentence): "differs" (a file not the release's, an extra file, a link) or "could not read or remove" (a
     `__pycache__` held open, gh past its time, an unreadable file: :109, :168-176, :213). Both walks refuse a junction
     as a link (`install.is_link`'s rule, install.py:132; not `_linked`'s S_ISLNK, :153-155; `os.walk` follows a
     junction on 3.11.9, :164, :193) and delete nothing beyond one. `Image` split so Windows has the trust files alone
     (no `baked[0]` of None, :232-235). Windows words, not `docker exec` (:172-175).
  2. `install_app.py --service` writes `<Tools>\trust\trusted_root.jsonl` (`gh attestation trusted-root` by
     `<Tools>\gh\gh.exe` by its full path, with an empty config folder of its own under `<Tools>\trust`, as
     deploy/container/bake.py does) and `signer.json` (bake.py's shape: -Repo and `<repo>/.github/workflows/release.yml`)
     on every run: each through a temporary file made INSIDE `<Tools>\trust` and renamed (not the staging folder: a
     move keeps its rights; not Put-Folder: its two renames leave a moment with no folder); a failed `trusted-root`
     leaves the old files and stops the install, said. Inherits `<Tools>`' rights.
  3. `host.environment` gives the servers the tools variable on Windows; `install.install` there verifies a release
     offline against `<Tools>\trust` before current.txt is written (today only a container does, install.py:285-294),
     signer and repository only from signer.json; no trust folder: online as today (the owner's answer 3).
- **RB** (#6963; tagpup-worker-small; Integration; after WA): the roll-back's stop, in a container, names the way out for
  the kind of reason the version before was not started (host.py:595-602), from WA's kind, no second classifier: a file
  differs -> `FROM_THE_IMAGE`; below the image's release -> said so (`FROM_THE_IMAGE` would reinstall the one that did
  not start); a lock not the image's and a bytecode PermissionError -> their own remedy, as their refusals say; a
  failed `--check` (the libraries not open) -> an image of a release as new as the one that did not start
  (docs/CONTAINER.md:224-238). One function of the platform and the kind, used by both stops (none before, and the
  roll-back's). Off a container the words are as now. Lifts `tests/test_the_host_keeps_the_server_running.py` (:515,
  :986, :1013) and `tests/test_on_linux_the_host_in_a_container.py` where it reads the words; docs/CONTAINER.md.
- **WH** (#6848; tagpup-worker; Integration; security reviewer; after RB): the Windows host asks the check; both
  platforms fall back to the newest good older.
  1. On Windows `Host._refused` asks `attestation.refusal` with `<Tools>\trust`, the floor the installer's drop
     (`Host._drop`: never a version older than its tag, the owner's answer 6), the drop's own tag held to
     `<Tools>\drop\<tag>`'s zip with no gh, as the image's own is; a version name held to VERSION_NAME. The servers get
     PYTHONDONTWRITEBYTECODE (as a container's). The check's gh is `<Tools>\gh\gh.exe` with an empty config folder
     under `<Tools>\trust`, not `<app>\config\gh` (host.py:252-253). No `<Tools>\trust`: start as today, said once per
     host run ("... waits for Install-TagPup.ps1 run again as administrator"); "absent" is FileNotFoundError on the
     folder alone, any other error or a file missing refuses.
  2. A refusal ("differs") at any start, and an update that did not come up START_TRIES times, fall back, on both
     platforms, to `previous` when it passes, else the newest older installed version (one listing, the table's) at or
     above the floor that passes the check and its `--check` (the owner's answer 5): the `previous` cleared after
     STEADY (host.py:842-844) no longer leaves a restart days later with nothing. A "differs" fallback moves the
     refused folder aside and sets no update gate (`rolled_back.from` is for a release that did not come up). A failed
     try ("could not read") counts no try, as a taken port does not (host.py:834): the ordinary wait, said each time
     with its remedy, never a fallback. None passes: the host stops, said with RB's words (Windows': Install-TagPup.ps1
     run again as administrator).
  3. The floor's drop is taken despite the gate on both platforms (host.py:683's arm): a refused current version whose
     tag is the drop's is a repair (`_mends`, host.py:656-668, gate :687), its folder moved aside first, so
     Install-TagPup.ps1 run again (Windows) or a new image (a container) IS the way out the sentence names, even when
     the newest release is the refused one.
- **WB** (#6848; tagpup-worker-small; Integration; security reviewer; after WH): nothing the service's account writes is
  run before it is checked.
  1. bootstrap runs `<app>\host\<name>` when code.txt names a newer version (host.py:333-337; `_took_host` :611-622), a
     folder the service's account writes. On Windows the tools folder's host runs it only when its files are, byte for
     byte, the HOST_FILES members of that version's kept zip verified offline against `<Tools>\trust` by
     `<Tools>\gh\gh.exe` by full path (never `deploy.program("gh")`: bootstrap runs before the host's PATH), the file
     list read from the zip, never by running or importing the candidate (`host_files`, host.py:371-383); any other file
     (a `__pycache__`, a junction) refuses it; else it runs its own, said. Guards: a planted newer host is not run, with
     a matching `.pyc` too; a `gh.exe` earlier on PATH is never started; `<app>\host\<name>` as a junction is refused.
  2. The folder picker's child (`tagpup/web/desktop.py:35`, `python -c` with the home as its working folder, first on
     `sys.path`) runs with `-I`. Guard: no product child is started with `-c` or `-m` without `-I`.
- **WE** (#6848; tagpup-worker; Integration; security reviewer; after WB): the installer builds the environments.
  1. Install-TagPup.ps1 takes `-Variant` (default cu121) and `install_app.py --service` builds the environment of the
     drop's lock of it into `<Tools>\envs\<lock's SHA-256>` (`environments.environment`: the same build, hashes and
     READY mark; `UV_NO_CONFIG=1` beside its `UV_CACHE_DIR` in `<Tools>`, Install-TagPup.ps1:1108-1111; its bytecode
     compiled, as bake.py:129-130 does), reading nothing under the home or `<app>` (install_app.py:724 holds, its test
     kept). It keeps the environments of the last KEEP drops it built, by a record of its own in `<Tools>\envs`, and
     removes the rest (every runnable version's lock was a drop's: an update whose lock differs waits for one). The
     host is given `--variant` and stops when machine.json's differs, said.
  2. Under the Windows host, `deploy`'s one function gives `<Tools>\envs` and no build: install builds none and refuses
     a release whose lock has no ready environment; `prune` removes no environment (`remove_unused` on `<Tools>\envs`
     would raise PermissionError at byte_lock.py:42, in the second hold); `room` measures `<app>` for the code alone;
     no `UV_CACHE_DIR` and no install_app.py:673 line. The updater says so before it downloads (as a container's "needs
     a newer image", NU), in Admin's Update card: "TagPup <v> needs Install-TagPup.ps1 run again as administrator: its
     Python packages changed". A desktop install (`install_app.py --release --to`, no host) builds its own as now.
  3. `_refused` adds the kind "no ready environment" (a refusal: the fallback, else the stop naming the installer); the
     environment arm of `_mends` (host.py:664-670) goes under the Windows host (an install there builds nothing).
     docs/SERVER_SECURITY.md and the runbook: what the installer owns, and the update that waits for it.
- **WM** (#6848; tagpup-worker; Integration and Views/AI; security reviewer; after WE): the installer fills the models.
  1. Install-TagPup.ps1 takes `-Faces <folder>` and refuses one that is a link, is under the home, `<app>` or a profile,
     or whose folder, parents (`Get-AboveProblem`) or files grant write to anyone outside `$Trusted`; copies it first
     into the run's own folder, as -Release is; says each file's SHA-256, a detector that would change said as changed
     with both. `install_app.py --service` runs `tagpup.ml.models_folder` on `<Tools>\models` with that copy as its
     drop: its modes as they are (the read-only attribute on Windows, which works); only the group/other-writable drop
     check (models_folder.py:114, :343, :358, always true on NTFS) is POSIX alone; the fill refuses a junction as WA
     does (`_remove` :157, `sweep` :237, :242) and removes the link itself. The fill's exit 1 (a file not its pin)
     stops the hand-over before the service starts, said; exit 0 with files missing starts it.
  2. On Windows `host.environment` gives HF_HOME and TORCH_HOME under `<Tools>\models` (MODEL_HOMES) and
     HF_HUB_OFFLINE, as a container's.
  3. The table's predicate, read by `clip.py:175` and `scrfd_adaface.py:317`, and the words of `models_folder`
     (DROP, STEP, LOG and the sentences at :231, :288, :291, :368) one function of the platform in place of the
     `container` boolean: a missing model on Windows said with Install-TagPup.ps1 run again (with -Faces), never
     open_clip's offline error (clip.py:183). Lifts `tests/test_switching_a_librarys_photo_model.py:455` and
     `tests/test_scrfd_adaface_faces.py:161`. One real load of CLIP and the detector from a read-only folder by hand,
     said in the report (Windows' lock may pin another huggingface_hub than the image's).

## How it fails

- **Interrupted part-way.** The installer stopped between two trust files, mid-build of an environment, mid-fill of the
  models: the next run writes both files again, the build without its READY mark is no environment (built again), the
  fill's PART is removed; the host never reads half a file (each renamed into place). A host stopped during the check
  or a fallback starts from the top next time.
- **A read that fails.** gh missing or past its time, a bundle or zip unreadable, a `__pycache__` held open: a failed
  try (the ordinary wait, no try counted), never a refusal, a fallback or an acceptance; a file that differs: a
  refusal, the fallback.
- **The trust root older than a release's signing.** A release signed under a root the folder lacks is refused at
  install (WA's offline check), so an update never switches to a version the next start refuses; the way out is the
  same: Install-TagPup.ps1 run again refreshes the folder.
- **Two at once.** The installer writing `<Tools>` while the service starts or updates: the host and install read whole
  files only; an update whose environment the installer is building waits (no READY mark yet).
- **The way out taken.** Update C refused days later: the host falls back to O, no gate on C; the owner runs the
  installer, whose drop is C again: it is taken as a repair (WH.3), C's refused folder moved aside.
- **A junction or link** in a version, `<app>\host`, the models folder or `-Faces`: refused, nothing beyond it deleted,
  read or run.
- **What the owner sees.** The service log (WinSW's) says each refusal, failed try and fallback in one line with the
  fix; Admin's Update card shows a roll-back (`rolled_back`) and an update waiting for the installer; the installer's
  output says the variant, each environment built or kept and each model file's state.
- **The real data's shape.** A version installed by the updater has its zip and bundle in `releases\<version>\`; the
  drop's has the drop's. A version with neither is refused ("no zip of its release is kept"). No Windows service is
  installed anywhere yet: no `<app>\envs` to move, no migration.
- **What it does not stop.** A process running as the service's account while the server runs; a file changed between
  the check and the server reading it; a process that outlives its server and rewrites after the check; machine.json's
  doors are the service's to write (host.py:268); a CLI run on the server machine reads the profile's model cache, not
  `<Tools>\models`; the service's account's own registry environment (HKCU\Environment: COR_PROFILER_* into WinSW.exe,
  PATH, SYSTEMROOT, which `environment` reads, host.py:258), if the service manager gives it to a service: to be seen on
  the service test machine first, then `Register-TheService` writes the service key's own Environment and the host
  takes System32 from the API. docs/SERVER_SECURITY.md ("Not covered") says each.

## The owner's scenario

An update lands on the Windows server while the owner works; days later the server restarts (a reboot, a crash) and a
file in the installed version was changed by a process running as the service's account: the host refuses that
version and starts the newest older one that passes, never below the installer's drop, said in the service log. An
update whose Python packages changed waits, said in Admin, until the owner runs Install-TagPup.ps1 again as
administrator, which builds its environment and refreshes the trust folder and the models. In the container: an update
whose version does not start, the version before refused too, read in `docker compose logs tagpup` with the way out.

Contract rows (docs/domains/integration-contracts.md): installer -> host, `<Tools>\trust` (WA), `<Tools>\envs` and
`--variant` (WE), written elevated, read by the service, beside row 123; `install_app.py --service` ->
`tagpup/ml/models_folder.py` on Windows (WM), beside row 125.
