# TagPup in a container

TagPup runs on a Linux server or a NAS appliance as one image and its compose file: TagPup's container on a network of
its own beside a Tailscale sidecar, nothing published on the LAN, TagPup's own user (never root) in a photos group you
make once.
The design and its reasons: [docs/plans/linux-install.md](plans/linux-install.md), "The container". Windows:
[docs/SERVER_SECURITY.md](SERVER_SECURITY.md).

## What the image is, and what updates it

The image is TagPup's tools folder: Python 3.11.9, uv, gh and ffmpeg, the Python environment of one release's lock, the
trust root releases are verified against offline, the file naming the repository releases come from, and that one
release, verified and baked in. All of it is root's and read-only. The first start of an empty app volume installs the
baked release; **every release after it arrives through TagPup's own Update page** (Admin > Update), which installs into
the app volume, rolls back and hands over as on Windows.

**Your NAS's own Update button changes the tools image only**, never TagPup's release: it pulls the image the compose file
names. You need a new image only when the Update page says **"pull the new image"**: a release whose lock (its Python
packages) differs from the image's, a new tools pin, a new host, or a rotation of the trust root. Then download the new
compose file (below) and start it; the release you run is kept, and no version older than the image's own is started.

At every start the host checks the version it starts: its zip verified offline, every file of its folder that zip's,
nothing added. That stops a file written into the app volume from running **across a restart** only: it does not stop
a process running now. The model files are not in the app volume: they are the `models` volume, which TagPup mounts
read-only, held to their pins by the compose file's one-shot models step at each `docker compose up` (below, "The model
files"); a file changed between that step's check and the server's read is not caught, as the volume is not the
server's to write.

## Before you start (once)

1. **A photos group** on the NAS, holding the users who may change the photos, and the photos folder in it, group
   writable. Note its group id (`getent group <name>`). TagPup runs as uid 568 and gid 568 (the NAS apps' convention)
   with that group added.
2. **The photos on the NAS's own disks.** Keep each photo root on a dataset of the NAS itself, not on a share another
   machine serves: a photo rewritten over a network filesystem can lose its group and mode, and TagPup refuses its own
   volumes on one.
3. **The key**, which seals the sign-in clients' secrets: 32 random bytes in a file outside the volumes, owned by
   TagPup's uid, mode 0400:
   ```
   sudo sh -c 'umask 077; head -c 32 /dev/urandom > tagpup.key; chown 568:568 tagpup.key; chmod 0400 tagpup.key'
   ```
   **Back the key up on its own, outside the home's backup.** Lose it and every connected account must connect again; a
   backup holding the key beside the home gives both to whoever has the backup.
4. **A tailnet auth key** for TagPup (Tailscale admin console > Keys: one-off, tagged), in a file root owns, mode 0400;
   with the public door, a second one for the Funnel sidecar. The key is read from the file: it is never a variable.
   ```
   sudo sh -c 'umask 077; cat > tailscale.authkey'   # paste the key, then Ctrl+D
   ```
5. **The tailnet's policy** (admin console > Access controls), before the first start. The sidecars run Tailscale in
   userspace networking, where a connection from the tailnet to the machine on any port reaches the sidecar's own
   loopback. TagPup is not there: it has a network of its own (below), its local door, which asks no sign-in, on its
   own loopback alone, and its remote door takes requests from its sidecar alone. The policy is the second layer: TagPup's
   machine is reached on tcp 443 alone, by the people who use TagPup, and the Funnel's machine by no one on the tailnet. Tag the
   auth keys `tag:tagpup` and `tag:tagpup-public`, and narrow the default rule that lets every device reach every port,
   never remove it: a policy denies what no rule grants, so the tailnet's other machines need a rule of their own. The
   first grant below keeps every member's machines reaching each other and covers neither tag (a tagged machine is no
   member's); the second is TagPup's (`group:tagpup-users` is a group of yours, under `groups`):
   ```
   "tagOwners": {"tag:tagpup": ["autogroup:admin"], "tag:tagpup-public": ["autogroup:admin"]},
   "grants": [{"src": ["autogroup:member"], "dst": ["autogroup:member"], "ip": ["*"]},
              {"src": ["group:tagpup-users"], "dst": ["tag:tagpup"], "ip": ["tcp:443"]}],
   "nodeAttrs": [{"target": ["tag:tagpup-public"], "attr": ["funnel"]}]
   ```
   No other rule may give either tag another port. The policy is the tailnet's, which TagPup cannot check; the network
   of TagPup's own is what keeps a tailnet device from the local door of a container. The Funnel also needs HTTPS
   certificates on (admin console > DNS).

## Download and verify the compose file

Each image's workflow run publishes a prerelease `image-<release>-r<run>` holding `compose.yaml` (the image by its
digest), `compose.py` (the set-up), the sidecars' `serve.json` and `funnel.json`, the two samples and their
attestation:

```
gh release download image-<release>-r<run> --repo <owner>/<repo> --dir tagpup && cd tagpup
gh attestation verify compose.yaml --bundle attestation.jsonl --repo <owner>/<repo> --signer-workflow <owner>/<repo>/.github/workflows/image.yml --source-ref refs/heads/main --deny-self-hosted-runners
gh attestation verify oci://ghcr.io/<owner>/<repo>@<digest> --repo <owner>/<repo> --signer-workflow <owner>/<repo>/.github/workflows/image.yml --source-ref refs/heads/main --deny-self-hosted-runners
```

Each `verify` ends `✓ Verification succeeded!`; the digest is the one after `@` in `compose.yaml`'s TagPup image. Check
`compose.py`, `serve.json`, `funnel.json`, `machine.json` and `machine_roots.json` the same way (`gh attestation verify <file> --bundle ...`).

## Set up

In that folder, with the NAS's own python3 (the standard library alone):

```
python3 compose.py set-up --repo <owner>/<repo> --name <name> --tailnet <tailnet>.ts.net --photos /mnt/<pool>/Pictures --photos-gid <the group's id> --key-file $PWD/tagpup.key --authkey-file $PWD/tailscale.authkey
```

It says `Wrote <folder>/.env, <folder>/home/machine.json, <folder>/home/machine_roots.json, <folder>/face-models.`
(the last only the first time: the empty drop folder of the face models, below) and the steps that take them into the
container (below), or `Nothing was written:` and why (uid or gid 0, a name that is no tailnet machine's, a folder
of set-up's in `--photos`). `<name>` is TagPup's machine on the tailnet: a name no
machine of your tailnet holds (admin console > Machines). Tailscale gives a name already held a suffix (`<name>-1`),
and TagPup's door refuses every request by that other name. `home/machine.json` names the repository, the channel, the
`cpu` variant and the private address; `home/machine_roots.json` maps the photos at `/photos/Pictures`. More photo roots
are more mounts: a `compose.override.yaml` of your own adding each under `/photos/`, and its root in
`machine_roots.json`. No root you add may be, be in or hold this folder or the face-models folder, which TagPup could
then write (set-up checks `--photos` alone), and the face-models folder and its files are never owned by `--uid` (the
models step reads who else may write them, not who owns them). Another uid than 568 (`--uid`, `--gid`) needs the two volumes given to it once, before the first
start, or TagPup refuses them.

Set-up run again on a running TagPup (another channel, photos folder, group or key) prints the steps that take it, the
ones below under "The public door": each recreates TagPup, which reads the new `.env` and `machine.json` together, then
runs `docker compose up -d` for every other service whose definition changed. A `docker compose restart` alone keeps the
container's old definition: with another channel it stops, saying machine.json and the service disagree on the channel.

## Its network

`compose.yaml` puts TagPup and its sidecars on one bridge network of the compose project (`tagpup_tagpup`), the subnet
10.213.47.0/24, each at a fixed address (TagPup's is the one its remote and public doors listen on, and each door takes
its requests from its own sidecar's address alone), the same at every recreate. No service shares another's network, and
none publishes a port. The sidecars send the tailnet's 443 to `http://tagpup:8091` (the remote door) and the internet's
to `http://tagpup:8092` (the public door), by TagPup's name on that network. If one of the NAS's own networks already
holds that subnet, the first `docker compose up` stops with Docker's own error, `failed to create network
tagpup_tagpup: Error response from daemon: invalid pool request: Pool overlaps with other one on this address space`,
and starts nothing. The subnet is TagPup's, fixed (no value of yours can move a door's address): open an issue naming
the network that holds it.

## First start

```
docker compose create
docker compose cp home/machine.json tagpup:/var/lib/tagpup/home/machine.json
docker compose cp home/machine_roots.json tagpup:/var/lib/tagpup/home/machine_roots.json
docker compose up -d
docker compose logs tagpup | grep 'setup code'
```

Before you claim anything, read the name the tailnet gave the sidecar:

```
docker compose exec tailscale tailscale --socket=/tmp/tailscaled.sock status --self=true --peers=false
```

Its second column is `<name>`. If it is not, the name was held: `docker compose down`, remove that machine in the admin
console, `docker volume rm tagpup_tailscale-state`, make a new auth key, set up with a free name and start again.

The home's two files are copied into the home volume, never mounted: TagPup writes `machine_roots.json`, so a later
set-up's copy of it is not taken. Each is copied by name: a copy of the folder (`home/.`) gives the volume's own folder
the set-up folder's owner and mode, and TagPup then refuses its home. The first start's last line
is the setup code: open `https://<name>.<tailnet>.ts.net` and claim the first admin with it. The container
publishes no port on the LAN; on the tailnet, serve answers 443 alone, at the remote door, and the policy of step 5 is
the second layer.

## The public door (Funnel)

The public door is opened and shut by set-up, which writes the Funnel profile and the public name together, and the
steps it prints, which take its machine.json into the home volume: TagPup reads it once, at its start, so each
recreates TagPup. Opening, TagPup is recreated before the Funnel sidecar starts, so the Funnel has a listener:

```
python3 compose.py set-up ... --public-name <public name> --funnel-authkey-file $PWD/tailscale-funnel.authkey
docker compose cp home/machine.json tagpup:/var/lib/tagpup/home/machine.json
docker compose up -d --force-recreate tagpup
docker compose up -d
```

**A Funnel name appears in the public certificate logs at once**, so scanners find the door within minutes, before you
share it with anyone. The fast close is Admin > Status, or the CLI in the container, as the image's user (never
`-u root`: bytecode root writes cannot be removed by TagPup, and its start then stops, naming the command that removes
it):

```
docker exec -it -e TAGPUP_HOME=/var/lib/tagpup/home -e TAGPUP_SERVERS=/var/lib/tagpup/app/servers tagpup sh -c 'cd /var/lib/tagpup/app/versions/$(cat /var/lib/tagpup/app/current.txt) && exec /opt/tagpup/env/bin/python tagpup_cli.py public-address close'
```

The switch it sets is in the home volume and survives a recreate. Closing stops neither the Funnel sidecar nor its
name. Removing the door is set-up without `--public-name` and the steps it prints: the Funnel sidecar removed first (a
service whose profile is no longer active is left running by `up`), then TagPup recreated on a machine.json that names
no public host:

```
python3 compose.py set-up ...
docker compose --profile funnel rm --stop --force tailscale-funnel
docker compose cp home/machine.json tagpup:/var/lib/tagpup/home/machine.json
docker compose up -d --force-recreate tagpup
docker compose up -d
```

The Funnel's machine stays in the tailnet, offline, until you remove it in the admin console (Machines).

## The model files

The model files are the `models` volume (`tagpup_models`), which TagPup mounts read-only at `/var/lib/tagpup/models`:
the server reads them offline and never writes them. The compose file's one-shot `models` step fills it before TagPup
starts, at each `docker compose up`, as a uid of its own (569, never TagPup's: set-up refuses `--uid 569`), with the
volume and the drop folder and nothing else of TagPup's. It removes what no pin names, hashes every file against its
pin (about 4.9 GB read, offline, at each `up`), downloads a missing file of the photo model at its pinned commit, and
copies the face models' files from the drop folder. What it did:

```
docker compose logs models
```

- **The first `up`** waits on the photo model's download, about 4.6 GB, before TagPup starts. With no route to the
  Hub, the step says the photo model missing and TagPup starts: tags work, Suggest says the model missing, and the next
  `up` with a route downloads it.
- **The face models** are not downloaded: drop their three files in the `face-models/` folder set-up made beside the
  compose file (or the folder `--face-models` named, never in the photos folder: set-up refuses one in it, holding it or
  equal to it), then `docker compose up -d`. Until then the faces say which files are missing and how each is made. The
  step copies nothing from a folder or a file its group or others can write: the folder 0755, each file 0644, both
  owned by you (`chmod 0755 face-models && chmod 0644 face-models/*`). Each detector copied is said with its SHA-256.
- **A file that is not its pin** is said, and the step ends non-zero: `docker compose up -d` says the models step did
  not complete successfully, and TagPup is not started (the step stops none already running). `docker compose logs
  models` says which file. One in the volume (changed, or a download that is not the pinned bytes) is removed, and the
  next `up` downloads or copies it again. A recogniser in the drop folder that is not the pinned bytes (a cut download,
  another AdaFace variant), or that the step cannot read (mode 0600), is left there and stops every `up`: replace or
  remove it, the file 0644, then `docker compose up -d`.
- **A detector you no longer want** stays in the volume after it leaves the drop folder. Forget every model file, then
  fill the volume again from the drop folder and the Hub:
  ```
  docker compose down && docker volume rm tagpup_models && docker compose up -d
  ```
- **A folder of your own in place of the volume** (a bind mount in the compose file) is an empty folder made for it,
  never a disk's root: a new filesystem's root holds `lost+found`, and the step refuses a folder holding anything no
  fill has held ("it is not a models folder, and nothing in it was removed"), so TagPup is not started. Make a
  subfolder owned by the step's uid, 0755 (`sudo mkdir /mnt/disk/tagpup-models && sudo chown 569:569
  /mnt/disk/tagpup-models && sudo chmod 0755 /mnt/disk/tagpup-models`), and bind that.
- A `docker compose restart tagpup`, or the NAS restarting the container after a reboot, runs no fill: the volume is as
  the last `up` left it, read-only to TagPup. An update from the Update page reads the same volume.

## When a start refuses

The host says why in one sentence in `docker compose logs tagpup` and stays up, idle, rather than start again and again.
"needs a newer image": pull the new image (above). A version refused at its check is left: the version before it
starts. If no version before it is kept, or that one is not started either (refused, or it does not open every library
after an update that did not come up), nothing is started, and the sentence ends with the way out for the reason the
last one was not started. Where the update itself was refused, its own reason gives the way out instead when it needs a
newer image or a file could not be read, and, with the version before older than the image's release, when a file of it
differs:

| The reason | The way out |
|---|---|
| a file of the version differs (changed, added, missing or a link) | remove the app volume (below): the next `up` installs the image's release, the home untouched |
| the version is older than the release the image holds | take an image of a release newer than the one that did not start; an empty app volume may install that one again |
| "needs a newer image" | pull the new image |
| a file could not be read, or bytecode another user wrote could not be removed (the sentence has its command) | put that right, then `docker compose restart tagpup` |
| the version before does not open every library | take an image of a release newer than the one that did not start |

```
docker compose down && docker volume rm tagpup_app && docker compose up -d
```

An image is taken as above: download its compose file, then `docker compose up -d`. Pulling the same image again
changes nothing: only an empty app volume, or an image of a newer release, is installed from. A library a newer release
has migrated is refused by the image's older release, and the log says so: take an image of a newer release. With
another uid than 568, give the new app volume to it before TagPup starts, as at the first start.

## Proof (the owner's harness, Docker Engine in WSL2)

WSL2 proves the steps, not the boundary: any Windows user is root there. In WSL2's Ubuntu, with Docker Engine, volumes
under `~/tagpup-proof`, a copied folder of a few photos and one clip as the photo root, and a tailnet auth key of its
own, in the folder set-up wrote, the first start's four lines, then the checks:

```
docker compose create
docker compose cp home/machine.json tagpup:/var/lib/tagpup/home/machine.json
docker compose cp home/machine_roots.json tagpup:/var/lib/tagpup/home/machine_roots.json
docker compose up -d          # pulls by digest; first start installs the baked release
docker compose ps; docker inspect --format '{{.Config.User}} {{.HostConfig.ReadonlyRootfs}}' tagpup
docker compose logs tagpup | grep -c 'setup code'   # 1
docker exec tagpup stat -c '%u %a %n' /var/lib/tagpup/home /var/lib/tagpup/home/machine.json
docker exec tagpup /opt/tagpup/env/bin/python -c "import urllib.request,json;print(json.load(urllib.request.urlopen('http://127.0.0.1:8090/api/server'))['version'])"
curl -s -o /dev/null -w '%{http_code}\n' https://<name>.<tailnet>.ts.net/api/server   # 503 before the first admin; 401 (no session) after the claim
docker compose logs tagpup | grep 'the admin was made'   # after the claim, from a second device: its own 100.x address
docker exec tagpup sh -c 'kill -9 $(/opt/tagpup/env/bin/python -c "import json;print(json.load(open(\"/var/lib/tagpup/app/host/server.json\"))[\"pid\"])")'; sleep 20; docker compose ps
gh attestation verify oci://ghcr.io/<owner>/<repo>@<digest> --repo <owner>/<repo> --signer-workflow <owner>/<repo>/.github/workflows/image.yml --source-ref refs/heads/main --deny-self-hosted-runners
```

Each gives: the container `running`; `568:568 true`; `1`; `568 700 /var/lib/tagpup/home` and `0 644
/var/lib/tagpup/home/machine.json`; the baked release's name; `503`, then `401`; the claiming device's tailnet address,
never `an address the proxy did not give`; the container `running` again with a new server; `✓ Verification
succeeded!`. Report each command's last lines.

**A `502` from the `curl` to `https://<name>...` is this digest's serve refusing a named backend**: every remote request
would be one. The image is not published then: the serve files are changed to target TagPup's fixed address instead
of its name (the decision's fallback), and the harness is run again.

Three more steps before the image is published. The tailnet's default policy (every device to every port) is kept for
them, so what they show is TagPup's own network, not the policy. **The local door out of the tailnet's reach** (B-7),
on the NAS the first line, which prints the sidecar's tailnet address, then the second from another device of the tailnet:

```
docker compose exec tailscale tailscale --socket=/tmp/tailscaled.sock ip -4
for port in 8090 8091 8092; do curl -s -m 10 -o /dev/null -w "$port %{http_code}\n" -H "Host: 127.0.0.1:$port" http://<that 100.x address>:$port/api/server; done
```

Each port gives `000`: nothing answers on the sidecar's loopback, the local door least of all. **The client's address
through Funnel**, with the public door open: from a phone off the tailnet (mobile data), sign in at
`https://<public name>.<tailnet>.ts.net` with a wrong password, wait a minute, then

```
docker exec tagpup sh -c 'tail -n 1 /var/lib/tagpup/home/data/logs/refusals-*.log'
```

names the phone's public address, never 10.213.47.30. **A subnet another network holds**:

```
docker compose down && docker network create --subnet 10.213.47.0/24 tagpup-proof-collide
docker compose up -d          # Docker's "Pool overlaps with other one on this address space"; nothing started
docker network rm tagpup-proof-collide && docker compose up -d
```

**The model files**, with `face-models/` empty at the first start: after the first start's `up`, then each step below,
`docker compose logs models`:

```
docker compose logs models                       # after the first up: ended 0; the three face files said missing
docker compose up -d && docker compose logs models   # a second fill, which held the folder offline
docker compose restart tagpup && docker compose logs models   # no new fill; TagPup running
docker exec tagpup sh -c 'touch /var/lib/tagpup/models/x'    # Read-only file system
cp <the three face files> face-models/ && chmod 0644 face-models/* && docker compose up -d && docker compose logs models
```

Each gives: the photo model filled (or said missing, with no route to the Hub) and the three face files said missing,
the step ended 0; a second fill saying the photo model held, so compose runs the exited step again at every `up` (if
it does not, every `up` does not re-hash the folder, and this page and docs/plans/model-files-read-only.md are changed
before the image is published); no fill after the restart's; `Read-only file system`; each detector's SHA-256 and the
recogniser held, then Suggest and an index of a folder find the faces models.

On the Linux server itself, only it can show: that its app runtime honours the compose file's user, read-only root,
dropped capabilities, init and stop grace period; that the sidecar's HTTPS certificate is issued; that the real
client address reaches TagPup through serve and through Funnel on its network too; that the photo roots' mounts keep
their modified times; and that a photo rewritten on a dataset with NFSv4 ACLs keeps its group and mode.
