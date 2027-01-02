"""TagPup's compose file, generated with the image's digest, and the owner's set-up beside it (docs/CONTAINER.md;
docs/plans/linux-install.md, "The container").

`python3 compose.py --image ghcr.io/<repo>@sha256:<digest>` prints the compose file, as JSON (which is YAML): the
image's workflow (.github/workflows/image.yml) runs it once the image is pushed, and publishes what it printed,
attested, beside this file, the two serve files and the two samples. Nothing in it can give the host a repository, a tools folder or a
variable: the image's entry takes the channel alone (deploy/container/bake.py). TagPup has a network namespace of its
own (DECISIONS 2027-01-01): one bridge network of the compose project, a fixed subnet and a fixed address for TagPup
and for each sidecar, tagpup.core.serving's, publishing no port. A userspace sidecar forwards a tailnet connection on
any port to its own loopback, which no door of TagPup's is on: serve sends the tailnet's 443 to the remote door by
TagPup's service name, and Funnel, a second sidecar under the opt-in profile `funnel`, sends the internet's to the
public door; neither reaches the local door, which listens on TagPup's own loopback alone.

The model files are a named volume of their own (`models`, docs/plans/model-files-read-only.md), which TagPup mounts
read-only at MODELS: a one-shot service, FILL, fills it at each `docker compose up` before TagPup starts (TagPup
`depends_on` its success), running the image's FILL_ENTRY (the baked release's tagpup.ml.models_folder) as FILL_UID,
neither root nor TagPup's, with the volume read-write and the admin's drop folder of the face models read-only (the
`face-models` folder beside this file, or the one TAGPUP_FACE_MODELS names), and nothing else: no app, home, photos or
secret, on a network of its own that reaches out. A Docker restart of TagPup alone runs no fill, and needs none: the
mount is read-only.

`python3 compose.py set-up ...` is the owner's, in the folder that holds the compose file: it writes `.env` (the
compose file's values) and the home's two files, `home/machine.json` and `home/machine_roots.json`, from the samples
beside this file. The Funnel profile and TAGPUP_PUBLIC_HOST are one switch here: `--public-name` writes both, its
absence neither (a profile without the name has no listener; a name without the profile makes the resource watch
alert the phone for good). The home is a volume, and the host reads its machine.json once, at its start: set-up prints
the steps that take what it wrote there (FIRST_START, OPEN, CLOSE), which docs/CONTAINER.md gives as they are. A set-up
on a running TagPup is taken by TAKE alone: `.env` is the services' definition (the channel TagPup's command, the photos
its mount), which a restart never reads again.

Set-up is the standard library alone: it runs on a NAS's own python3, with no checkout, so its constants are TagPup's
spelled here, tests/test_the_container_is_defined_safely.py holding each equal. The compose file is generated in a
checkout (the image's workflow, PYTHONPATH its root): the network and its three addresses are imported there, from
their one owner, never spelled here.
"""
import argparse
import json
import os
import re
import sys

#: The image's volumes' mount points: the installed folder and the home (the host's --installed and --home).
APP, HOME = "/var/lib/tagpup/app", "/var/lib/tagpup/home"
#: Where the photos folder is mounted: the sample machine_roots.json's one root.
PHOTOS = "/photos/Pictures"
#: tagpup.core.sealing.KEY_FILE: the key, a compose secret, so a mount of its own (sealing's `_mounted_alone`).
KEY_FILE = "/run/secrets/tagpup-key"
#: The compose file's `user:` by default: the NAS apps' convention. Never 0, nor group 0 (account.posix_refusal).
UID = GID = 568
#: tagpup.deploy.host.MODELS: the models volume's mount point; and where the fill finds the drop folder, read-only.
MODELS, DROP = "/var/lib/tagpup/models", "/var/lib/tagpup/face-models"
#: The uid and gid the fill runs as, the models volume's owner (the Dockerfile's chown of MODELS): never 0, never TagPup's
#: (set-up refuses a --uid equal to it), so the server's uid cannot write the volume.
FILL_UID = 569
#: The image's init and the fill's entry (deploy/container/bake.py writes it): the one-shot service's entrypoint.
INIT, FILL_ENTRY = "/opt/tagpup/init/tini", "/opt/tagpup/fill-models"
#: The one-shot service that fills the models volume, its network, and the drop folder set-up makes beside this file.
FILL, FILL_NETWORK, FACE_MODELS = "models", "models-out", "face-models"
#: The mode set-up gives the drop folder it makes: the fill copies nothing from one its group or others can write.
FACE_MODELS_MODE = 0o755
#: The sidecar's image, by digest (the stable tag of 2027-01-01, its digest read from the registry that day).
TAILSCALE = "tailscale/tailscale:v1.104.7@sha256:72c1e19e0aedca96b8533bbb0b4368564410ff20b17e53b804eb6c1f04a31be4"
#: The serve files beside this: the tailnet's (to the remote door) and Funnel's (to the public door).
SERVE, FUNNEL = "serve.json", "funnel.json"
MACHINE, ROOTS, ENV = "machine.json", "machine_roots.json", ".env"
#: The mode set-up gives the home's two files, whatever the caller's umask: a copy into a container is root's and keeps
#: the file's mode, and TagPup's uid reads them (and replaces machine_roots.json in its own folder).
HOME_FILE_MODE = 0o644
#: The profile the Funnel sidecar is under.
FUNNEL_PROFILE = "funnel"
#: The compose project's one network, and TagPup's service (the serve files' backend's name: http://tagpup:<port>).
NETWORK, TAGPUP = "tagpup", "tagpup"


def _copy(file):
    """The copy of the set-up folder's home/`file` into the home volume, by name: a copy of `home/.` would give the
    volume's own folder the set-up folder's owner and mode, which the host refuses (account.posix_refusal)."""
    return "docker compose cp home/%s tagpup:%s/%s" % (file, HOME, file)


#: The first start: the home's two files into the home volume before TagPup first starts (never mounted: TagPup writes
#: machine_roots.json, and a later set-up's copy of it is not taken).
FIRST_START = ("docker compose create", _copy(MACHINE), _copy(ROOTS), "docker compose up -d")
#: What takes a set-up on a running TagPup, once machine.json is copied: TagPup recreated, reading the new `.env` and the
#: new machine.json together (a restart keeps the container's old command, and the host stops idle on a channel changed
#: in machine.json alone; a plain `up` leaves a TagPup whose definition is unchanged running on the old machine.json),
#: then every other service whose definition changed, and the Funnel sidecar started once TagPup has a listener.
TAKE = ("docker compose up -d --force-recreate tagpup", "docker compose up -d")
#: The public door opened, or another set-up with it: the doors' machine.json into the volume, then TAKE.
OPEN = (_copy(MACHINE),) + TAKE
#: The public door shut, or another set-up without it: the Funnel sidecar removed first (a service under a profile no
#: longer active is no orphan, so `up` leaves it running), then the machine.json that names no public host, then TAKE.
CLOSE = ("docker compose --profile %s rm --stop --force tailscale-funnel" % FUNNEL_PROFILE, _copy(MACHINE)) + TAKE
HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE = re.compile(r"^[a-z0-9][a-z0-9._/-]*@sha256:[0-9a-f]{64}$")
NAME = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
TAILNET = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.ts\.net$")
REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$")
#: What every container of the file has: no root's powers, nothing written outside its volumes.
LOCKED = {"read_only": True, "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "tmpfs": ["/tmp"],
          "restart": "unless-stopped"}
#: The fill's: LOCKED's, but a one-shot is never started again by the runtime.
FILL_LOCKED = dict(LOCKED, restart="no")


def _read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as handle:
        return handle.read()


def _on(address):
    """A service's place on the network: its fixed address alone, the same at every recreate."""
    return {"networks": {NETWORK: {"ipv4_address": address}}}


def _sidecar(hostname, state, secret, config, address):
    """A Tailscale sidecar, `hostname` its machine name (TS_HOSTNAME), at `address` on the network: userspace (no
    NET_ADMIN, no tun), no --ssh, no routes, no SOCKS5 or HTTP proxy, no local listener, DNS left alone, its auth key a
    path to a secret file (never the key in a variable), logged in once, its serve config a file of the compose file's
    folder, bind-mounted read-only (an inline `content` config is copied into the container before its start, which a
    read-only root refuses)."""
    return dict(LOCKED, **_on(address), image=TAILSCALE,
                environment={"TS_HOSTNAME": hostname, "TS_AUTHKEY": "file:/run/secrets/" + secret,
                             "TS_AUTH_ONCE": "true",
                             "TS_USERSPACE": "true", "TS_ACCEPT_DNS": "false", "TS_STATE_DIR": "/var/lib/tailscale",
                             "TS_SERVE_CONFIG": "/config/serve.json"},
                secrets=[secret], configs=[{"source": config, "target": "/config/serve.json"}],
                volumes=["%s:/var/lib/tailscale" % state])


def compose(image):
    """The compose file of the image `image` (by digest), as a dict."""
    if not IMAGE.match(image):
        raise ValueError("the image is named by its digest: <registry>/<name>@sha256:<64 hex>, not %s" % image)
    from tagpup.core import serving   # a checkout's (the module's doc): set-up never needs it
    tagpup = dict(LOCKED, **_on(serving.CONTAINER_ADDRESS), image=image, container_name=TAGPUP,
                  user="${TAGPUP_UID:-%d}:${TAGPUP_GID:-%d}" % (UID, GID),
                  group_add=["${TAGPUP_PHOTOS_GID:?the photos group's id (docs/CONTAINER.md)}"],
                  command=["${TAGPUP_CHANNEL:-latest}"], stop_grace_period="2m",
                  depends_on={FILL: {"condition": "service_completed_successfully"}},
                  volumes=["app:" + APP, "home:" + HOME, "models:%s:ro" % MODELS,
                           {"type": "bind", "source": "${TAGPUP_PHOTOS:?the photos folder (docs/CONTAINER.md)}",
                            "target": PHOTOS, "bind": {"create_host_path": False}}],
                  secrets=[{"source": "tagpup-key", "target": os.path.basename(KEY_FILE)}])
    funnel = dict(_sidecar("${TAGPUP_PUBLIC_NAME:-tagpup-public}", "tailscale-funnel-state",
                           "tailscale-funnel-authkey", "funnel", serving.FUNNEL_SIDECAR),
                  profiles=[FUNNEL_PROFILE])
    fill = dict(FILL_LOCKED, image=image, user="%d:%d" % (FILL_UID, FILL_UID), entrypoint=[INIT, "--", FILL_ENTRY],
                networks={FILL_NETWORK: {}},
                volumes=["models:" + MODELS,
                         {"type": "bind", "source": "${TAGPUP_FACE_MODELS:-./%s}" % FACE_MODELS, "target": DROP,
                          "read_only": True, "bind": {"create_host_path": False}}])
    return {
        "name": "tagpup",
        "services": {
            "tailscale": _sidecar("${TAGPUP_NAME:?TagPup's machine name, set-up's --name (docs/CONTAINER.md)}",
                                  "tailscale-state", "tailscale-authkey", "serve", serving.TAILNET_SIDECAR),
            "tailscale-funnel": funnel,
            TAGPUP: tagpup,
            FILL: fill,
        },
        # Not internal: the updater, phone alerts and the sidecars reach out. A subnet one of the host's own networks
        # holds fails the first `up` with Docker's own error (docs/CONTAINER.md).
        # The fill's own: no fixed address, no other service, nothing published; it reaches the Hub alone.
        "networks": {NETWORK: {"driver": "bridge", "ipam": {"config": [{"subnet": serving.CONTAINER_NETWORK}]}},
                     FILL_NETWORK: {"driver": "bridge"}},
        "volumes": {name: {} for name in ("app", "home", "models", "tailscale-state", "tailscale-funnel-state")},
        "secrets": {"tagpup-key": {"file": "${TAGPUP_KEY_FILE:?the key's file (docs/CONTAINER.md)}"},
                    "tailscale-authkey": {"file": "${TAILSCALE_AUTHKEY_FILE:?the tailnet auth key's file}"},
                    "tailscale-funnel-authkey": {"file": "${TAILSCALE_FUNNEL_AUTHKEY_FILE:-./no-funnel-authkey}"}},
        # Files beside the compose file, published and attested with it: compose interpolates neither, so
        # containerboot's ${TS_CERT_DOMAIN} reaches it as written.
        "configs": {name: {"file": "./" + file} for name, file in (("serve", SERVE), ("funnel", FUNNEL))},
    }


def _value(name, value):
    value = str(value)
    if "'" in value or "\n" in value:
        raise ValueError("%s holds a quote or a line break: %r" % (name, value))
    return "%s='%s'\n" % (name, value)


def _within(inner, outer):
    """Is the folder `inner` the folder `outer` or under it (both where they really are)?"""
    inner, outer = (os.path.normcase(os.path.realpath(each)) for each in (inner, outer))
    return inner == outer or inner.startswith(outer.rstrip(os.sep) + os.sep)


def set_up(folder, repo, name, tailnet, photos, photos_gid, key_file, authkey_file, channel="latest",
           public_name=None, funnel_authkey_file=None, uid=UID, gid=GID, face_models=None):
    """Write `folder`'s ENV and its home/ MACHINE and ROOTS (the module's doc), and make the drop folder of the face
    models (`face_models`, else FACE_MODELS in `folder`) when it is not there: the paths written. ValueError, nothing
    written, for a value TagPup's start would refuse, or a drop folder TagPup's uid could write."""
    if not REPO.match(repo or ""):
        raise ValueError("--repo is <owner>/<name>")
    for label, each in (("--name", name),) + ((("--public-name", public_name),) if public_name else ()):
        if not NAME.match(each or ""):
            raise ValueError("%s is a machine name of the tailnet: lower-case letters, digits and hyphens" % label)
    if not TAILNET.match(tailnet or ""):
        raise ValueError("--tailnet is the tailnet's DNS name, ending .ts.net")
    if 0 in (uid, gid, photos_gid):
        raise ValueError("TagPup never runs as root nor in group 0: give another --uid, --gid or --photos-gid")
    if uid == FILL_UID:
        raise ValueError("--uid %d is the models step's, which TagPup's uid must not be: give another" % FILL_UID)
    drop = face_models or os.path.join(folder, FACE_MODELS)
    if _within(folder, photos):
        raise ValueError("this folder is in --photos, which TagPup writes: its .env and serve files, and the face "
                         "models' folder, go in a folder outside it")
    if _within(drop, photos) or _within(photos, drop):
        raise ValueError("--face-models is --photos, in it or holding it, which TagPup writes: give a folder apart")
    if public_name and not funnel_authkey_file:
        raise ValueError("--public-name needs --funnel-authkey-file: the Funnel sidecar logs in on a key of its own")
    if public_name == name:
        raise ValueError("--public-name is a second machine of the tailnet: not --name's")
    machine = json.loads(_read(MACHINE))
    machine.update(repo=repo, channel=channel)
    private = "%s.%s" % (name, tailnet)
    doors = {"TAGPUP_REMOTE_HOSTS": private}
    values = {"COMPOSE_PROFILES": "", "TAGPUP_NAME": name, "TAGPUP_CHANNEL": channel, "TAGPUP_UID": uid,
              "TAGPUP_GID": gid, "TAGPUP_PHOTOS_GID": photos_gid, "TAGPUP_PHOTOS": photos,
              "TAGPUP_KEY_FILE": key_file, "TAILSCALE_AUTHKEY_FILE": authkey_file}
    if face_models:
        values["TAGPUP_FACE_MODELS"] = os.path.realpath(face_models)
    if public_name:   # the one switch: the profile and the public door's name, together
        public = "%s.%s" % (public_name, tailnet)
        doors = {"TAGPUP_REMOTE_HOSTS": "%s,%s" % (private, public), "TAGPUP_PUBLIC_HOST": public}
        values.update(COMPOSE_PROFILES=FUNNEL_PROFILE, TAGPUP_PUBLIC_NAME=public_name,
                      TAILSCALE_FUNNEL_AUTHKEY_FILE=funnel_authkey_file)
    machine["doors"] = doors
    texts = {os.path.join(folder, ENV): "".join(_value(key, value) for key, value in values.items()),
             os.path.join(folder, "home", MACHINE): json.dumps(machine, indent=2) + "\n",
             os.path.join(folder, "home", ROOTS): _read(ROOTS)}
    made = []
    if not os.path.isdir(drop):   # its mode exact, whatever the umask; a folder already there is the admin's
        os.makedirs(drop)
        os.chmod(drop, FACE_MODELS_MODE)
        made.append(drop)
    for path, text in texts.items():   # each beside its place first, then the moves: all three, or none changed
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".writing", "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        if os.path.basename(os.path.dirname(path)) == "home":
            os.chmod(path + ".writing", HOME_FILE_MODE)
    for path in texts:
        os.replace(path + ".writing", path)
    return sorted(texts) + made


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", help="the image by digest: print its compose file")
    commands = parser.add_subparsers(dest="command")
    setup = commands.add_parser("set-up", help="write .env and the home's machine.json and machine_roots.json")
    setup.add_argument("--to", default=".", help="the folder holding the compose file (default: this one)")
    setup.add_argument("--repo", required=True, help="the GitHub repository releases come from, <owner>/<name>")
    setup.add_argument("--channel", default="latest", choices=("latest", "prerelease"))
    setup.add_argument("--name", required=True,
                       help="TagPup's machine name on the tailnet, one no machine of it holds (docs/CONTAINER.md)")
    setup.add_argument("--tailnet", required=True, help="the tailnet's DNS name, <name>.ts.net")
    setup.add_argument("--public-name", help="the Funnel's machine name: opens the public door (docs/CONTAINER.md)")
    setup.add_argument("--photos", required=True, help="the photos folder on this machine, mounted at " + PHOTOS)
    setup.add_argument("--photos-gid", type=int, required=True, help="the photos group's id")
    setup.add_argument("--key-file", required=True, help="the key: 32 bytes, owned by --uid, mode 0400")
    setup.add_argument("--authkey-file", required=True, help="the tailnet's auth key for TagPup, root's, mode 0400")
    setup.add_argument("--funnel-authkey-file", help="the Funnel sidecar's auth key, root's, mode 0400")
    setup.add_argument("--face-models", help="the drop folder of the face models' files (default: %s in this folder); "
                                             "never in --photos" % FACE_MODELS)
    setup.add_argument("--uid", type=int, default=UID)
    setup.add_argument("--gid", type=int, default=GID)
    args = parser.parse_args(argv)
    try:
        if args.command == "set-up":
            written = set_up(args.to, args.repo, args.name, args.tailnet, args.photos, args.photos_gid, args.key_file,
                             args.authkey_file, args.channel, args.public_name, args.funnel_authkey_file, args.uid,
                             args.gid, args.face_models)
            print("Wrote %s." % ", ".join(written))
            print("The first start, in this folder: %s" % " && ".join(FIRST_START))
            print("A TagPup already running takes it with: %s"
                  % " && ".join(OPEN if args.public_name else CLOSE))
            return 0
        if not args.image:
            parser.error("give --image, or set-up")
        print(json.dumps(compose(args.image), indent=2))
        return 0
    except ValueError as e:
        print("Nothing was written: %s." % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
