# The server install: who may do what

How TagPup is installed and run on the home server, written as a security model: what the install protects, which
account does each step, the boundary each step relies on, and what is not covered. It describes the code on the trunk
as of 2026-12-30 (stage "The service installs itself", SI1-SI6), and of 2027-01-01 for a domain controller and a
container ([plans/linux-install.md](plans/linux-install.md)). The design and its reasoning are in
[plans/server-install-and-updates.md](plans/server-install-and-updates.md), "The service installs itself". The
commands, exactly as an administrator types them, are in [DEVELOPMENT.md](DEVELOPMENT.md), "The server's installer".
This file is the summary that a security review checks against.

**Status.** Built and tested on the desktop. The server move (U7) has not happened. Nothing here has run as a service
on the server yet. Step 6 of the runbook checks the parts that only the server can show (below, "Not yet proven").

## What is protected

| Asset | Where | Why it matters |
|---|---|---|
| The libraries (photo index, faces, tags), the accounts, the backups | `<home>` (for example `D:\TagPup`) | Photographs of real people, many of them minors; login records |
| The installed versions and their Python environments | `<home>\app` | The code that runs with the service's rights |
| The photos | each photo root on the server's own disk | The originals |
| The tools: Python, uv, gh, ffmpeg, the service wrapper, the host, the dropped release | `<tools>` (default `Program Files\TagPup`) | An administrator runs what is here |

## The accounts

| Account | What it is | What it does |
|---|---|---|
| An administrator, elevated | the owner at the server, once per install or repair | runs `Install-TagPup.ps1` |
| `NT SERVICE\TagPup` | a Windows virtual service account: no password, cannot sign in, nothing expires | runs the host and the server, and installs every version, the first one included |
| a group-managed service account (gMSA) | on a domain controller only, in its place: the domain keeps its password, it cannot sign in interactively | the same; below, "On a domain controller" |
| Administrators, SYSTEM | the machine's own | hold full rights on `<home>` and `<tools>`; never run TagPup |

The service never runs as LocalSystem, not even for a moment: it is created with its account already set. LocalService
and NetworkService are also refused. Both hold SeImpersonate, so they give no boundary from SYSTEM.

## The one rule

**No elevated run writes, removes or opens anything under `<home>` or `<app>`.** The service's account may modify
those folders. A process that an administrator runs, and that follows a path inside them, can be steered by a
junction that account planted there, so an elevated run would act as Administrator wherever the junction points.
Checking each path before using it loses the race. So the elevated installer does not go into those folders at all.
It works only in `<tools>` and its own staging folder. Everything under `<home>` and `<app>` is written by the
service's account alone, so a link it plants there can steer only itself.

The earlier design did the first install elevated. Its review found three ways the service's account could steer it,
two of them observed: a lock's files written into another folder, and a tree deleted as Administrator. This rule
removes that whole class of attack, and leaves one install path where there were two.

## The steps, and who does each

1. **The release is built on GitHub.** `main`'s newest commit, when a feature's last stage end starts the release workflow once the
   whole suite is green on the owner's PC, becomes a prerelease, not each push: a zip of the code,
   `release.json` (the commit, the schema version, each lock file's SHA-256), the installer, `SHA256SUMS`, and an
   attestation bundle for every asset (`actions/attest-build-provenance`, pinned by commit). The workflow starts with
   no permissions (`permissions: {}`) and grants `attestations: write` only to the job that attests. Only the owner
   promotes a release to latest, by hand on GitHub. A server on the `latest` channel takes nothing else.
2. **The administrator checks the installer** before running it: `gh attestation verify` against this repository's
   `release.yml` on `refs/heads/main`, with `--deny-self-hosted-runners`, and its hash against `SHA256SUMS`.
3. **The installer runs once, elevated** (`scripts/Install-TagPup.ps1`):
   - It refuses to run if the account, program or privileges of an existing service are not as it set them. It reads
     them first and writes nothing in that case.
   - It sets `<tools>` to administrators-only on every run: owner Administrators, inheritance off, everything beneath
     reset. The rights are set each time, never checked file by file. It refuses a `<tools>` under a folder that is a
     link, or under one that another account may write, delete or change the rights of.
   - It downloads gh, ffmpeg and uv, and refuses each unless its zip's SHA-256 matches the publisher's, pinned in the
     script. Python 3.11.9 is pinned the same way. Nothing is taken from where a program happens to be installed.
   - It downloads the release (or takes a given zip) and checks its hash and attestation before running any of it. A
     given file is read only as a copy inside an administrators-only folder. It puts the release in
     `<tools>\drop\<tag>` and removes every other drop.
   - It writes the service's files into `<tools>`: the wrapper (WinSW), its XML, and the bootstrap host. Users may read
     `<tools>`, so nothing secret is put there.
   - It makes `<home>` and `<home>\app` once, empty, with a protected list of rights: Administrators, SYSTEM, and
     `NT SERVICE\TagPup` Modify. On the folder itself, that account gets Modify without Delete, so it cannot remove or
     rename the folder. No other account has any right (the owner, 2026-12-30: "No other account"). The rights are
     given when each folder is made, never set afterwards. The installer refuses a home that already exists holding
     what it did not make, one that is a link or under a link, or one on a `subst`, mapped or non-NTFS drive. If the
     rights of a home it made were changed since, it refuses and gives the command that puts them back.
   - It registers the service through the service manager (`sc.exe`): account `NT SERVICE\TagPup`, the program's path
     quoted, start on demand. Next it sets the required privileges to `SeChangeNotifyPrivilege` alone. It reads back
     the account, the program and the privileges, and only then sets the service to start automatically (delayed).
     Restart on failure is set last. The wrapper itself is never run elevated.
   - It does not start the service, and it installs no version.
4. **The administrator copies the libraries in**, with `robocopy` and no `/SEC`, so each file takes the home's rights.
   `machine.json` goes last, because the host does not start a server while the home lacks it. The administrator also
   grants the service's account read on each photo root, or Modify on the roots TagPup writes to, one root at a time.
5. **The service starts and installs itself.** The bootstrap host, `<tools>\host\start.py`, first asks Windows about
   its own token, in-process and before it starts any child. It runs only as the service SID the XML names (an
   allow-list, `tagpup.deploy.account.refusal`); every other account is refused before anything under `<app>` is opened.
   It then reads `machine.json` and refuses one that names a repository other than the XML's. Only then does it
   install the drop as the service's account, by the same path that every later update takes
   (`tagpup.deploy.install`). That path verifies the release again (hash and attestation, with no GitHub token needed),
   checks the lock files' bytes against `release.json`, and builds the environment with
   `uv pip sync --require-hashes --no-build`: wheels only, each one checked against its hash, nothing compiled from
   source. A version's own `--check` must pass before it is used.
6. **Updates.** The running server checks GitHub every ten minutes. It verifies a newer release on its channel the
   same way, unpacks it beside the others, and switches over when idle. If the new version does not come up, the host
   rolls back to the previous one.

The server the host starts gets an allow-list of environment variables. Its PATH is the folders of `<tools>` and
System32, nothing else, so it cannot pick up a program from somewhere else.

## Who can reach the server

This stage did not change who can reach the server. That is the doors' design,
[plans/logins-roles-and-public-access.md](plans/logins-roles-and-public-access.md):
- the local door (8090) answers only the machine itself (127.0.0.1 and ::1);
- the remote door (8091) answers only a signed-in person;
- the public door (8092), for a proxy open to the internet, caps the admin at contributor, and the admin signs in
  there by passkey alone.

A connected account's tokens, an iCloud album link's token and the sign-in providers' client secrets are sealed by
`tagpup/core/sealing.py`, with AES-256-GCM under a key file on both: on a Windows server the key install_app.py makes
in `<Tools>\key`, a folder Install-TagPup.ps1 gives Administrators and SYSTEM full control and the account the
server runs as read alone (the service's; a -NoService rehearsal's, the account running it); off Windows a key file
the server may read and not write (below, "In a container").

What TagPup keeps of a deleted photo in a root's `.tagpup-deleted` folder (the TagPup bin, `tagpup/files/recycle_bin.py`,
which says on which platform a delete goes there) is, on Linux, a folder of TagPup's own user alone (0700). On Windows
that folder inherits the root's rights: on a share, people who can read the share can read what is kept there, as they
could before it was deleted.

## On a domain controller

Windows Server 2016 and later, a domain controller included. There a virtual account such as `NT SERVICE\TagPup`
reaches the network as the controller's own computer account, and the machine's Administrators group is the
domain's. So on a domain controller the service runs as a group-managed service account (gMSA) the owner makes once,
and the public door is never opened: only the tailnet door (the owner, linux-install Q2 and Q14).

Making the gMSA, once, in an elevated PowerShell on the domain controller (the ActiveDirectory module):

```
# Only when the domain has no KDS root key: Get-KdsRootKey says none. A domain that has one keeps it (a second would be
# the one new gMSAs use, and the module cannot remove a root key).
Get-KdsRootKey
# A domain of one domain controller has no replication to wait for: the root key is dated 10 hours back so it is
# usable at once. With more than one, use -EffectiveImmediately and wait 10 hours instead.
Add-KdsRootKey -EffectiveTime ((Get-Date).AddHours(-10))
New-ADServiceAccount -Name tagpup-svc -DNSHostName <this controller's DNS name> -PrincipalsAllowedToRetrieveManagedPassword '<this controller's name>$'
```

Then `Install-TagPup.ps1 -ServiceAccount tagpup-svc`. The installer reads the domain role from the registry
(ProductOptions' ProductType `LanmanNT`) and, before it writes anything:
- refuses `-NoService` and a run naming no `-ServiceAccount` there, and `-ServiceAccount` on a machine that is not a
  domain controller;
- asks the domain about the account, and refuses one that is not a gMSA, has a service principal name, may delegate
  (unconstrained, constrained, or to it by resource), is a member of any group, has a primary group other than Domain
  Computers, has its password readable by any account but this computer's, or that this computer may not use. Each
  reason comes with the `Set-ADServiceAccount`, `Add-ADGroupMember` or `Remove-ADGroupMember` command that puts it
  right;
- refuses a release too old to name the gMSA in the XML, before it is dropped: give a newer one (`-Channel
  prerelease` while none is GitHub's latest);
- refuses a run naming another account than the service was registered with.

The gMSA's name and SID then take the virtual account's place: in the home's and the app's rights, in the XML
(`install_app.py --account`, `--account-sid`) and in the service (`sc.exe create obj=`, no password: the domain keeps
it). The installer cannot grant one right: **'Log on as a service'**. On a domain controller the Default Domain
Controllers Policy sets it. Every run says the step: Group Policy Management, Computer Configuration > Policies >
Windows Settings > Security Settings > Local Policies > User Rights Assignment > Log on as a service. The policy's
list replaces the controller's own, it is not added to it. When the policy already defines the right, add the gMSA to
it. When it does not, first read who holds the right on the controller (`secedit /export /areas USER_RIGHTS /cfg
<a file>`, its `SeServiceLogonRight` line), and define it with each of them kept, `NT SERVICE\ALL SERVICES` among them,
and the gMSA added: a service whose account is left out no longer starts. Then `gpupdate /force`. A service that does
not start says it again.

At every start the host asks Windows about its own token (`tagpup.deploy.account.refusal`). On a domain controller
it runs only as the SID the XML names, exactly. It refuses that account in Domain Admins, Enterprise Admins, Schema
Admins, Domain Controllers, Read-only Domain Controllers, Key Admins, Enterprise Key Admins, Group Policy Creator
Owners, Cert Publishers, Administrators, Account Operators, Server Operators, Print Operators, Backup Operators,
Hyper-V Administrators or DnsAdmins, and holding any privilege but `SeChangeNotifyPrivilege`, each with the command
that removes it. Another account (an administrator's window) is told only that it is not the XML's; an install there
is told that the service's gMSA installs a release. It never runs there in a `-NoService` window. A `machine.json`
giving `TAGPUP_PUBLIC_HOST` stops the host before anything is started (`tagpup.deploy.machine`), and the server never
binds the public door's port there, whatever names the variables give (`tagpup_web.py`).

## In a container

On a Linux server TagPup runs in a container. The runbook, the compose file's settings and the set-up steps are to be
in `docs/CONTAINER.md`, which its own unit (linux-install L9) writes; it is not in the tree yet. What the code holds:
- The host runs as TagPup's own user, never root (`tagpup.deploy.account.posix_refusal`). It refuses uid, gid or any
  group 0, a capability, a missing seccomp filter or no-new-privileges flag, an app or home volume it does not own or
  that its group or others may write, one on a network or FUSE filesystem, and the server's own network namespace.
- The app volume is writable by that user, so at every start the host checks the installed release against the zip
  its install kept, verified offline against the image's trust root. The image's release is the floor: no version
  older than it starts. This stops persistence across a restart, not a flaw in the running server.
- The local door answers the container's own loopback alone. The sidecar reaches TagPup by the remote door, so a
  `machine.json` giving `TAGPUP_ALLOWED_HOSTS` stops the host.
- Sealed values use the key file: 32 bytes, a file of its own (a compose secret), read-only to TagPup, with no group or
  other bits. It needs a backup of its own, outside the home's. If it is lost, every connected account must connect
  again.

## Not covered, or not yet proven

- **The service's account can change everything it serves.** A flaw in the server lets an attacker read or change the
  libraries, the accounts and the installed versions. The boundary keeps such a flaw from reaching Administrator or
  SYSTEM, not from reaching the data.
- **The per-root photo grants are made by hand** (runbook step 2). A root granted Modify that only needs read gives
  the server more than it needs.
- **Explorer's "Continue"** on `D:\TagPup` adds the owner's own account to the folder for good. Every installer run
  after that reports it, with the command that takes the right away.
- **Not yet proven on the server** (runbook step 6): that Python, uv and ffmpeg (with NVENC) run under the one
  privilege `SeChangeNotifyPrivilege`. If one needs another privilege, it is not given without a new decision.
- **Not yet proven on a domain controller**: nothing of it has run against a domain. The tests stand in for the
  domain role, for the domain's answers about the gMSA (`Get-ServiceAccountFacts`, whose `Get-ADServiceAccount`,
  `Get-ADComputer` and `Test-ADServiceAccount` calls and property names have never run) and for the service manager.
  The first install on the controller checks, in order:
  - the installer's account line names the gMSA as `DOMAIN\name$` and its SID, so the domain's reads worked;
  - `sc.exe qc TagPup` names the account spelled as that line does (the installer compares the two, and a difference
    stops every repair run), and `sc.exe qmanagedaccount TagPup` says the account is managed. If not, the service may
    fail with error 1069 at once or at the password's first change, 30 days on: `sc.exe managedaccount TagPup true`;
  - the service starts, and its host's token holds no group the judge refuses and no privilege but
    `SeChangeNotifyPrivilege` (the tests' gMSA token, four groups and one privilege, is written by hand, not captured);
  - the token's DnsAdmins, when the gMSA is put in it, is named as such (`LookupAccountSidW`; a name not read is not
    refused).
  The judge on a controller refuses a list of groups, where the installer refuses any group; an allow-list of the
  groups a service's token holds waits on that captured token.
- **The desktop rehearsal** (`-NoService`) registers nothing and grants nothing but the key's read, to the account
  running it. The host runs as the owner in a window
  that is not elevated. It is a test of the steps, not of the boundary.

## Where each rule is kept

| Rule | Owner | Test |
|---|---|---|
| The installer writes nothing under `<home>` or `<app>` | `scripts/Install-TagPup.ps1` | `tests/test_the_server_installer_repairs_trusting_only_its_tools_folder.py` (I87) |
| The home's and the app's rights; the service's account and privileges | `scripts/Install-TagPup.ps1` | `tests/test_the_server_installer_makes_the_home_and_registers_the_service.py` (I88) |
| The host runs only as the service's account (on a domain controller, the gMSA the XML names) | `tagpup/deploy/account.py` `refusal` | `tests/test_the_host_keeps_the_server_running.py` (I84) |
| A domain controller's gMSA, and its refusals | `scripts/Install-TagPup.ps1` | `tests/test_the_server_installer_makes_the_home_and_registers_the_service.py` (I88) |
| Only the tailnet door on a domain controller | `tagpup/deploy/__init__.py` `machine`; `tagpup_web.py` binds no public port there | `tests/test_the_host_keeps_the_server_running.py` (I84), `tests/test_the_remote_door.py` |
| A release is verified (hash, attestation, lock bytes, wheels only) | `tagpup/deploy/release.py`, `environments.py`, `install.py` | `tests/test_a_release_is_installed_whole.py` |
| The release workflow's permissions and attestation | `.github/workflows/release.yml` | `tests/test_a_release_is_built_from_a_commit.py` |
