"""I93: the owner installs TagPup on a NAS from the compose file and updates it later from TagPup's Update page
(docs/CONTAINER.md; docs/plans/linux-install.md, "The container"). What the image, its compose file and the sidecars'
serve files say is read as the runtime reads it: no door but the remote one is served to the tailnet and none but the
public one to the internet, the local door's port is no target, nothing is published on the LAN, TagPup runs locked
down as a uid of its own with the key a mount of its own, the image bakes what the host of a container reads, and the
workflow may write only on main. Set-up writes the Funnel profile and the public name together, or neither.

I138: the model files are a volume of their own, read-only to TagPup, which a one-shot models step fills at each
`docker compose up` before TagPup starts, as a uid that is neither root nor TagPup's, from the baked release's code, the
drop folder of the face models read-only and nothing else of TagPup's mounted; set-up keeps that folder out of the
photos folder TagPup writes (docs/plans/model-files-read-only.md).

The image itself is built and run only on GitHub and in the owner's harness (docs/CONTAINER.md, "Proof"): nothing here
starts a container."""
import contextlib
import importlib.util
import io
import ipaddress
import json
import os
import posixpath
import re
import sys
import tempfile
import unittest

from unittest import mock

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTAINER = os.path.join(ROOT, "deploy", "container")
sys.path[:0] = [ROOT, CONTAINER]

import tagpup_web  # noqa: E402
from tagpup import config, deploy  # noqa: E402
from tagpup.core import sealing, serving  # noqa: E402
from tagpup.deploy import attestation, host  # noqa: E402
from tagpup.ml import models_folder  # noqa: E402



def container_module(name):
    """deploy/container/<name>.py, which is no package's (it runs on its own: on a NAS, in the image's build)."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(CONTAINER, name + ".py"))
    module = sys.modules[name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compose = container_module("compose")
DIGEST = "ghcr.io/example-owner/tagpup@sha256:" + "0" * 64
PINNED = re.compile(r"@sha256:[0-9a-f]{64}$")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


def the_compose():
    """The compose file as the workflow prints it, parsed as compose parses YAML."""
    return yaml.safe_load(json.dumps(compose.compose(DIGEST), indent=2))


def targets(serve):
    """Every Proxy target of a serve file, as (scheme, host, port)."""
    found = []
    for site in serve.get("Web", {}).values():
        for handler in site["Handlers"].values():
            match = re.fullmatch(r"(https?)://([^:/]+):(\d+)/?", handler["Proxy"])
            found.append((match.group(1), match.group(2), int(match.group(3))) if match else handler["Proxy"])
    return found


class TheComposeFile(unittest.TestCase):
    def setUp(self):
        self.file = the_compose()
        self.services = self.file["services"]

    def test_the_doors_ports_and_the_key_are_tagpups_own(self):
        self.assertEqual(tagpup_web.PORT, container_module("bake").local_port(ROOT))
        self.assertEqual(sealing.KEY_FILE, compose.KEY_FILE)
        self.assertTrue(sealing.KEY_FILE.startswith("/run/secrets/"))

    def test_nothing_is_published_privileged_or_given_the_docker_socket(self):
        for name, service in self.services.items():
            self.assertNotIn("ports", service, name)
            self.assertNotIn("expose", service, name)
            self.assertFalse(service.get("privileged"), name)
            self.assertNotIn("network_mode", service, "%s: no namespace shared, the host's nor a sidecar's" % name)
            self.assertNotIn("cap_add", service, name)
            self.assertNotIn("devices", service, name)
            self.assertNotIn("docker.sock", json.dumps(service), name)
            self.assertRegex(service["image"], PINNED, name)
            self.assertEqual((True, ["ALL"], ["/tmp"], "no" if name == compose.FILL else "unless-stopped"),
                             (service["read_only"], service["cap_drop"], service["tmpfs"], service["restart"]),
                             "%s: a one-shot alone is never started again" % name)
            self.assertEqual(["no-new-privileges:true"], service["security_opt"],
                             "%s: the runtime's default seccomp profile kept (account.posix_refusal)" % name)

    def test_tagpup_and_each_sidecar_have_a_fixed_address_of_their_own_on_one_network_that_reaches_out(self):
        """B-7: a userspace sidecar forwards a tailnet connection on any port to its own loopback, where the local door
        asks no sign-in; in a namespace of its own TagPup's loopback is no sidecar's. The addresses are serving's, which
        the remote and public doors listen on and take their peer from (L9d), and an update's recreate keeps them."""
        self.assertEqual({compose.NETWORK, compose.FILL_NETWORK}, set(self.file["networks"]), "the fill's is I138's")
        name, network = compose.NETWORK, self.file["networks"][compose.NETWORK]
        self.assertFalse(network.get("internal"), "the updater, phone alerts and the sidecars reach out")
        self.assertEqual("bridge", network["driver"])
        self.assertEqual([{"subnet": serving.CONTAINER_NETWORK}], network["ipam"]["config"])
        placed = {service: each["networks"] for service, each in self.services.items() if service != compose.FILL}
        self.assertEqual({"tagpup": {name: {"ipv4_address": serving.CONTAINER_ADDRESS}},
                          "tailscale": {name: {"ipv4_address": serving.TAILNET_SIDECAR}},
                          "tailscale-funnel": {name: {"ipv4_address": serving.FUNNEL_SIDECAR}}}, placed)
        subnet = ipaddress.ip_network(serving.CONTAINER_NETWORK)
        addresses = [serving.CONTAINER_ADDRESS, serving.TAILNET_SIDECAR, serving.FUNNEL_SIDECAR]
        self.assertEqual(3, len(set(addresses)))
        for address in addresses:
            self.assertIn(ipaddress.ip_address(address), subnet)
            self.assertNotIn(address, read("deploy", "container", "compose.py"), "never spelled again: serving's")
        self.assertTrue(subnet.is_private)
        updated = yaml.safe_load(json.dumps(compose.compose(DIGEST.replace("0" * 64, "f" * 64))))
        self.assertEqual((self.file["networks"], placed),
                         (updated["networks"], {s: each["networks"] for s, each in updated["services"].items()
                                                if s != compose.FILL}))
        workflow = yaml.safe_load(read(".github", "workflows", "image.yml"))["jobs"]["image"]["steps"]
        [generate] = [step for step in workflow if "compose.py --image" in step.get("run", "")]
        self.assertEqual("${{ github.workspace }}", generate["env"]["PYTHONPATH"], "serving imported from the checkout")

    def test_tagpup_runs_as_its_own_uid_with_the_key_mounted_alone(self):
        tagpup = self.services["tagpup"]
        self.assertEqual(DIGEST, tagpup["image"])
        self.assertEqual("${TAGPUP_UID:-568}:${TAGPUP_GID:-568}", tagpup["user"])
        self.assertEqual(["${TAGPUP_PHOTOS_GID:?the photos group's id (docs/CONTAINER.md)}"], tagpup["group_add"])
        self.assertNotIn("environment", tagpup, "the host alone sets %s; the home's machine.json the doors"
                         % serving.CONTAINER)
        self.assertNotIn("env_file", tagpup)
        self.assertNotIn("entrypoint", tagpup, "the image's entry takes the channel alone")
        self.assertEqual(["${TAGPUP_CHANNEL:-latest}"], tagpup["command"])
        [secret] = tagpup["secrets"]
        self.assertEqual(sealing.KEY_FILE, "/run/secrets/" + secret["target"])
        self.assertIn("file", self.file["secrets"][secret["source"]], "a file of its own, so a mount of its own")
        self.assertEqual(["app:" + compose.APP, "home:" + compose.HOME, "models:%s:ro" % compose.MODELS],
                         tagpup["volumes"][:3])
        self.assertEqual([("bind", compose.PHOTOS, False)],
                         [(v["type"], v["target"], v["bind"]["create_host_path"]) for v in tagpup["volumes"][3:]])
        self.assertEqual({}, self.file["volumes"]["app"], "named volumes: never a share or a folder of the host")
        self.assertEqual("2m", tagpup["stop_grace_period"])
        self.assertGreater(120, serving.STOP_WAIT, "the host's stop ends within the grace period")

    def test_the_sidecars_are_userspace_keyed_from_a_file_with_no_ssh_and_no_routes(self):
        for name in ("tailscale", "tailscale-funnel"):
            sidecar = self.services[name]
            env = sidecar["environment"]
            [secret] = sidecar["secrets"]
            self.assertEqual("file:/run/secrets/" + secret, env["TS_AUTHKEY"], name)
            self.assertEqual(("true", "true", "false"), (env["TS_USERSPACE"], env["TS_AUTH_ONCE"], env["TS_ACCEPT_DNS"]))
            self.assertFalse({"TS_ROUTES", "TS_DEST_IP", "TS_EXTRA_ARGS", "TS_TAILSCALED_EXTRA_ARGS"} & set(env), name)
            self.assertFalse({"TS_LOCAL_ADDR_PORT", "TS_SOCKS5_SERVER", "TS_OUTBOUND_HTTP_PROXY_LISTEN"} & set(env),
                             "%s: no listener of its own on the network but serve's" % name)
            self.assertNotIn("--ssh", json.dumps(sidecar), name)
            [config_] = sidecar["configs"]
            self.assertEqual(env["TS_SERVE_CONFIG"], config_["target"], name)
        funnel, first = self.services["tailscale-funnel"], self.services["tailscale"]
        self.assertNotIn("profiles", first)
        self.assertTrue(first["environment"]["TS_HOSTNAME"].startswith("${TAGPUP_NAME:?"),
                        "no default name: a name the tailnet holds is given a suffix the door refuses")
        self.assertEqual(["funnel"], funnel["profiles"])
        self.assertNotEqual(first["volumes"], funnel["volumes"], "its own state")
        self.assertNotEqual(first["secrets"], funnel["secrets"], "its own key")

    def test_the_serve_files_are_files_a_read_only_sidecar_is_given_and_the_workflow_publishes(self):
        """An inline `content` config is copied into the container before its start, which its read-only root refuses:
        the sidecars' serve files are files beside the compose file, each published with it."""
        publish = [step["run"] for step in yaml.safe_load(read(".github", "workflows", "image.yml"))["jobs"]["image"]["steps"]
                   if "compose.py --image" in step.get("run", "")][0]
        for name in ("tailscale", "tailscale-funnel"):
            self.assertTrue(self.services[name]["read_only"], name)
            source = self.services[name]["configs"][0]["source"]
            self.assertEqual({"file"}, set(self.file["configs"][source]), "%s: a file, never inline content" % name)
            [folder, file] = self.file["configs"][source]["file"].split("/")
            self.assertEqual(".", folder, "beside the compose file")
            self.assertIn("deploy/container/%s " % file, publish.replace("\\\n", " ") + " ")

    def test_serve_reaches_the_remote_door_alone_and_funnel_the_public_door_alone(self):
        configs = self.file["configs"]
        served = {name: json.loads(read("deploy", "container", configs[self.services[name]["configs"][0]["source"]]
                                        ["file"].split("/")[-1]))
                  for name in ("tailscale", "tailscale-funnel")}
        self.assertEqual({"serve.json", "funnel.json"}, {configs[self.services[name]["configs"][0]["source"]]["file"][2:]
                                                         for name in served})
        self.assertIn("tagpup", self.services, "the backend's name is TagPup's service")
        self.assertEqual([("http", "tagpup", tagpup_web.REMOTE_PORT)], targets(served["tailscale"]))
        self.assertEqual([("http", "tagpup", tagpup_web.PUBLIC_PORT)], targets(served["tailscale-funnel"]))
        self.assertNotIn("AllowFunnel", served["tailscale"])
        self.assertEqual({"${TS_CERT_DOMAIN}:443": True}, served["tailscale-funnel"]["AllowFunnel"])
        for serve in served.values():
            self.assertEqual({"443": {"HTTPS": True}}, serve["TCP"], "TLS at 443 alone: no raw TCP forward")
            self.assertNotIn(tagpup_web.PORT, [port for _s, _h, port in targets(serve)])
            self.assertNotIn("localhost", json.dumps(serve))
            self.assertNotIn("127.", json.dumps(serve), "a sidecar's loopback is its own, never TagPup's")
        self.assertNotIn("$$", json.dumps(served), "a config's file is never interpolated: containerboot's variable as written")

    def test_an_image_not_named_by_its_digest_is_refused(self):
        for image in ("ghcr.io/example-owner/tagpup:latest", "ghcr.io/example-owner/tagpup@sha256:abc"):
            with self.assertRaises(ValueError):
                compose.compose(image)


class TheModelsMount(unittest.TestCase):
    """I138: TagPup reads its models from a volume it cannot write; the models step alone writes it, before TagPup."""

    def setUp(self):
        self.file = the_compose()
        self.services = self.file["services"]
        self.fill = self.services[compose.FILL]
        self.final = read("deploy", "container", "Dockerfile").split("\nFROM ")[-1]

    def test_tagpup_reads_the_models_volume_and_the_fill_alone_writes_it_with_nothing_else_of_tagpups(self):
        self.assertEqual(host.MODELS, compose.MODELS, "one mount point, spelled again for set-up's standard library")
        self.assertIn("models:%s:ro" % compose.MODELS, self.services["tagpup"]["volumes"])
        self.assertEqual({}, self.file["volumes"]["models"], "a named volume: never a share or a folder of the host")
        self.assertEqual(["models:" + compose.MODELS,
                          {"type": "bind", "source": "${TAGPUP_FACE_MODELS:-./face-models}", "target": compose.DROP,
                           "read_only": True, "bind": {"create_host_path": False}}], self.fill["volumes"],
                         "the volume read-write and the drop read-only: no app, home, photos")
        for field in ("secrets", "group_add", "environment", "env_file", "configs", "ports", "container_name"):
            self.assertNotIn(field, self.fill, "no key, no photos group, no variable of the host's")
        for name, service in self.services.items():
            mounts = [v for v in service.get("volumes", []) if isinstance(v, str)]
            if "models:" + compose.MODELS in mounts:
                self.assertFalse([m for m in mounts if m.startswith("app:")],
                                 "%s: what writes the models runs no version of the app volume" % name)
        self.assertEqual({compose.FILL: {"condition": "service_completed_successfully"}},
                         self.services["tagpup"]["depends_on"], "a fill that fails starts no TagPup")
        self.assertEqual(["tagpup"], [name for name, s in self.services.items() if "depends_on" in s])
        self.assertEqual((compose.FILL_LOCKED, "no"), (dict(compose.LOCKED, restart="no"), self.fill["restart"]))
        self.assertEqual("%d:%d" % (compose.FILL_UID, compose.FILL_UID), self.fill["user"])
        self.assertNotIn(compose.FILL_UID, (0, compose.UID), "neither root nor the uid the server runs as")
        self.assertEqual(self.services["tagpup"]["image"], self.fill["image"], "the image's own baked code")

    def test_the_fill_has_a_network_of_its_own_that_reaches_out_and_holds_no_address_of_tagpups(self):
        network = self.file["networks"][compose.FILL_NETWORK]
        self.assertEqual({"driver": "bridge"}, network, "no subnet of serving's, not internal: the Hub is reached")
        self.assertEqual({compose.FILL_NETWORK: {}}, self.fill["networks"], "no fixed address")
        self.assertEqual([compose.FILL], [name for name, s in self.services.items() if compose.FILL_NETWORK in s["networks"]])
        self.assertNotIn(compose.NETWORK, self.fill["networks"])
        self.assertNotIn(serving.CONTAINER_NETWORK.rsplit(".", 1)[0], json.dumps(self.fill))

    def test_the_fill_runs_the_baked_releases_models_step_isolated_under_the_images_init(self):
        bake = container_module("bake")
        self.assertEqual([compose.INIT, "--", compose.FILL_ENTRY], self.fill["entrypoint"])
        self.assertNotIn("command", self.fill, "compose gives an overridden entrypoint no image command")
        self.assertIn('ENTRYPOINT ["%s", "--", ' % compose.INIT, self.final)
        self.assertTrue(compose.FILL_ENTRY.startswith(bake.ROOT + "/"), "root's and read-only, as the image's entry")
        self.assertIn("_write(compose.FILL_ENTRY, fill_entry(attestation.IMAGE.python, code), 0o755)",
                      read("deploy", "container", "bake.py"))
        code = "/opt/tagpup/tools/drop/20270101-000000-0123456789ab/code"
        text = bake.fill_entry(attestation.IMAGE.python, code)
        self.assertTrue(text.startswith("#!/bin/sh\n"))
        [line] = [line for line in text.splitlines() if line.startswith("exec ")]
        argv = __import__("shlex").split(line)
        self.assertEqual(["exec", attestation.IMAGE.python, "-I", "-c", bake.FILL_ASK, code, host.MODELS, compose.DROP],
                         argv, "isolated, the drop's code, the mount and the drop; no argument of the caller's")
        self.assertNotIn(compose.APP, text, "never a version of the app volume, which TagPup's uid writes")
        asked = []
        with mock.patch.object(sys, "argv", ["-c"] + argv[5:]), mock.patch.object(sys, "path", list(sys.path)), \
                mock.patch.object(models_folder, "fill", lambda folder, drop: asked.append((folder, drop)) or 0), \
                self.assertRaises(SystemExit) as ended:
            exec(compile(bake.FILL_ASK, "-c", "exec"), {"__name__": "__main__"})
            self.fail("the ask ends by sys.exit")
        self.assertEqual((0, [(host.MODELS, compose.DROP)]), (ended.exception.code, asked))

    def test_the_image_makes_the_mount_point_the_fills_and_empty_and_gives_a_cli_the_servers_variables(self):
        self.assertIn("chown %d:%d %s && chmod 0755 %s" % (compose.FILL_UID, compose.FILL_UID, compose.MODELS,
                                                            compose.MODELS), self.final)
        env = re.search(r"\nENV ((?:[^\n]*\\\n)*[^\n]*)\n", self.final).group(1)
        self.assertNotIn(compose.MODELS + "/", self.final.replace(env, ""),
                         "nothing below it: the fill refuses a folder holding entries no fill held")
        image = dict(re.findall(r"(\w+)=(\S+)", env))
        given = host.environment("/a", "/h", deploy.Machine("o/r", "latest", "cpu", "", {}), "/t", {}, container=True)
        for name in ("HF_HOME", "TORCH_HOME", "HF_HUB_OFFLINE"):
            self.assertEqual(given[name], image[name], "%s: a CLI by `docker exec` reads what the servers read" % name)
        self.assertEqual({name: posixpath.join(host.MODELS, below) for name, below in models_folder.HOMES.items()},
                         {name: given[name] for name in models_folder.HOMES}, "the folders the fill fills")
        self.assertEqual("1", given["HF_HUB_OFFLINE"], "huggingface_hub offline writes nothing on the mount")


class TheSetUp(unittest.TestCase):
    """The Funnel profile and TAGPUP_PUBLIC_HOST are one switch: both written, or neither."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="tagpup_set_up_")
        self.addCleanup(__import__("shutil").rmtree, self.folder, True)

    def set_up(self, **extra):
        values = dict(repo="example-owner/TagPup", name="tagpup", tailnet="example-tailnet.ts.net",
                      photos="/mnt/tank/Pictures", photos_gid=3000, key_file="/srv/tagpup.key",
                      authkey_file="/srv/tailscale.authkey")
        values.update(extra)
        return compose.set_up(self.folder, **values)

    def env(self):
        with open(os.path.join(self.folder, compose.ENV), encoding="utf-8") as handle:
            return dict(line.rstrip("\n").split("=", 1) for line in handle)

    def test_the_tailnet_door_alone_names_no_public_host_and_no_profile(self):
        self.set_up()
        machine = deploy.machine(os.path.join(self.folder, "home"))
        self.assertEqual(("example-owner/TagPup", "latest", "cpu"), (machine.repo, machine.channel, machine.variant))
        self.assertEqual({"TAGPUP_REMOTE_HOSTS": "tagpup.example-tailnet.ts.net"}, machine.doors)
        self.assertEqual("''", self.env()["COMPOSE_PROFILES"])
        self.assertNotIn("TAGPUP_PUBLIC_NAME", self.env())
        with open(os.path.join(self.folder, "home", compose.ROOTS), encoding="utf-8") as handle:
            self.assertEqual({"version": 1, "roots": {"pictures": [compose.PHOTOS]}}, json.load(handle))
        self.assertEqual(deploy.MACHINE_ROOTS_FILE, compose.ROOTS)
        self.assertEqual(config.MACHINE_ROOTS_FILE, compose.ROOTS)

    def test_the_public_name_writes_the_profile_and_the_public_host_together(self):
        self.set_up()
        self.set_up(public_name="tagpup-public", funnel_authkey_file="/srv/funnel.authkey")
        machine = deploy.machine(os.path.join(self.folder, "home"))
        self.assertEqual({"TAGPUP_REMOTE_HOSTS": "tagpup.example-tailnet.ts.net,tagpup-public.example-tailnet.ts.net",
                          "TAGPUP_PUBLIC_HOST": "tagpup-public.example-tailnet.ts.net"}, machine.doors)
        env = self.env()
        self.assertEqual(("'funnel'", "'tagpup-public'"), (env["COMPOSE_PROFILES"], env["TAGPUP_PUBLIC_NAME"]))
        self.set_up()   # set-up without it shuts both
        self.assertNotIn("TAGPUP_PUBLIC_HOST", deploy.machine(os.path.join(self.folder, "home")).doors)
        self.assertEqual("''", self.env()["COMPOSE_PROFILES"])

    def test_root_group_zero_or_a_public_name_without_its_key_writes_nothing(self):
        for extra in ({"uid": 0}, {"gid": 0}, {"photos_gid": 0}, {"public_name": "tagpup-public"},
                      {"public_name": "tagpup"}, {"name": "Not A Name"}, {"photos": "/mnt/it's"}):
            with self.assertRaises(ValueError, msg=extra):
                self.set_up(**extra)
        self.assertEqual([], os.listdir(self.folder))

    def test_the_face_models_folder_is_made_beside_it_and_never_where_tagpup_writes(self):
        """I138: the drop folder the fill copies the detectors from is kept out of TagPup's reach: not the photos
        folder, in it or holding it, nor this folder in it; TagPup never runs as the fill's uid."""
        written = self.set_up()
        drop = os.path.join(self.folder, compose.FACE_MODELS)
        self.assertIn(drop, written)
        self.assertEqual([], os.listdir(drop))
        self.assertNotIn("TAGPUP_FACE_MODELS", self.env(), "the compose file's default: ./face-models")
        if os.name != "nt":
            self.assertEqual(compose.FACE_MODELS_MODE, os.stat(drop).st_mode & 0o777)
        self.assertEqual(0o755, compose.FACE_MODELS_MODE, "writable by no group or other: the fill refuses one that is")
        self.assertNotIn(drop, self.set_up(), "made once; the admin's files in it stay")
        elsewhere = tempfile.mkdtemp(dir=self.folder)
        self.set_up(face_models=elsewhere)
        self.assertEqual("'%s'" % os.path.realpath(elsewhere), self.env()["TAGPUP_FACE_MODELS"])
        photos = os.path.join(self.folder, "photos")
        for extra in ({"photos": self.folder}, {"photos": os.path.dirname(self.folder)},
                      {"photos": photos, "face_models": photos}, {"photos": photos, "face_models": os.path.join(photos, "f")},
                      {"photos": os.path.join(elsewhere, "Pictures"), "face_models": elsewhere},
                      {"uid": compose.FILL_UID}):
            before = sorted(os.listdir(self.folder))
            with self.assertRaises(ValueError, msg=extra):
                self.set_up(**extra)
            self.assertEqual(before, sorted(os.listdir(self.folder)), extra)

    @unittest.skipIf(os.name == "nt", "a file's mode bits are POSIX's")
    def test_the_home_files_are_readable_by_tagpup_whatever_the_umask(self):
        """A copy into a container is root's and keeps the mode: under the umask 077 the runbook's key step sets, a
        0600 machine.json would be unreadable by TagPup's uid."""
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        self.set_up()
        for name in (compose.MACHINE, compose.ROOTS):
            self.assertEqual(0o644, os.stat(os.path.join(self.folder, "home", name)).st_mode & 0o777, name)

    def test_the_samples_are_what_a_container_takes(self):
        sample = json.loads(read("deploy", "container", "machine.json"))
        self.assertEqual("cpu", sample["variant"])
        self.assertIn(sample["variant"], deploy.LINUX_VARIANTS)
        home = tempfile.mkdtemp(dir=self.folder)
        with open(os.path.join(home, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump(sample, handle)
        self.assertEqual({}, deploy.machine(home).doors)


class TheRunbook(unittest.TestCase):
    """The owner follows docs/CONTAINER.md on a NAS: the first start, then the public door opened and shut on a running
    TagPup. The steps are set-up's, printed where it writes, and the runbook's are those."""

    def setUp(self):
        self.runbook = read("docs", "CONTAINER.md")

    def section(self, heading):
        return self.runbook.split("\n## " + heading + "\n", 1)[1].split("\n## ", 1)[0]

    def test_each_copy_into_the_home_names_a_file_never_the_folder(self):
        copies = re.findall(r"docker compose cp (\S+) tagpup:(\S+)", self.runbook)
        self.assertEqual({compose.MACHINE, compose.ROOTS}, {posixpath.basename(source) for source, _to in copies})
        for source, to in copies:
            self.assertEqual(posixpath.join(compose.HOME, posixpath.basename(source)), to, "by name, into the home")
            self.assertEqual("home", posixpath.dirname(source))

    def test_each_secret_file_is_made_readable_by_no_one_else_from_its_first_byte(self):
        """The key and the auth keys are written under `umask 077`: a file made under the usual umask is readable by
        every user of the NAS until a later chmod runs."""
        made = re.findall(r"^.*> \S*(?:\.key|\.authkey)\b.*$", self.section("Before you start (once)"), re.M)
        self.assertEqual(2, len(made), made)
        for line in made:
            self.assertIn("umask 077;", line.split(">", 1)[0], line)

    def test_the_network_it_names_is_the_compose_files_and_a_subnet_held_fails_the_first_up(self):
        """The owner checks the subnet against the NAS's own networks, and the harness shows B-7's request refused, by
        what the runbook says: serving's subnet, serving's addresses and no other, Docker's own error for a collision."""
        network = self.section("Its network")
        self.assertIn(serving.CONTAINER_NETWORK, network)
        self.assertIn("tagpup_%s" % compose.NETWORK, network)
        self.assertIn("Pool overlaps with other one on this address space", network)
        prefix = serving.CONTAINER_NETWORK.rsplit(".", 1)[0] + "."
        named = set(re.findall(re.escape(prefix) + r"\d+(?:/\d+)?", self.runbook))
        self.assertLessEqual(named, {serving.CONTAINER_NETWORK, serving.CONTAINER_ADDRESS, serving.TAILNET_SIDECAR,
                                     serving.FUNNEL_SIDECAR})
        proof = self.section("Proof (the owner's harness, Docker Engine in WSL2)")
        self.assertIn('-H "Host: 127.0.0.1:$port"', proof, "B-7's request, at the local door's port among them")
        self.assertIn(str(tagpup_web.PORT), proof.split("for port in ", 1)[1].split(";", 1)[0])

    def test_the_first_start_copies_both_files_before_tagpup_starts(self):
        """The runbook's first start and the owner's harness alike: on empty volumes a TagPup started before the copies
        finds no machine.json and stays idle."""
        for section in ("First start", "Proof (the owner's harness, Docker Engine in WSL2)"):
            self.assertIn("\n".join(compose.FIRST_START), self.section(section), section)
        self.assertLess(compose.FIRST_START.index(compose._copy(compose.ROOTS)),
                        compose.FIRST_START.index("docker compose up -d"))

    def test_the_public_door_opened_and_shut_reaches_the_running_tagpup(self):
        """The host reads machine.json once, at its start: each switch copies it, then recreates TagPup. Opening starts
        the Funnel after TagPup listens; shutting removes the Funnel first, which `up` would leave running."""
        door = self.section("The public door (Funnel)")
        copy = compose._copy(compose.MACHINE)
        self.assertIn("\n".join(compose.OPEN), door)
        self.assertIn("\n".join(compose.CLOSE), door)
        self.assertEqual([copy] + list(compose.TAKE), list(compose.OPEN))
        self.assertEqual(["rm --stop --force tailscale-funnel", copy] + list(compose.TAKE),
                         [compose.CLOSE[0].split("%s " % compose.FUNNEL_PROFILE, 1)[1]] + list(compose.CLOSE[1:]))
        self.assertNotIn("--remove-orphans", self.runbook, "a service under an inactive profile is no orphan")

    PUBLIC = ["--public-name", "tagpup-door", "--funnel-authkey-file", "/srv/funnel.authkey"]

    def printed(self, folder, *extra):
        """What set-up printed, into `folder`, given the runbook's values and `extra`."""
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(0, compose.main(
                ["set-up", "--to", folder, "--repo", "example-owner/TagPup", "--name", "tagpup-nas", "--tailnet",
                 "example-tailnet.ts.net", "--photos", "/mnt/tank/Pictures", "--photos-gid", "3000", "--key-file",
                 "/srv/tagpup.key", "--authkey-file", "/srv/tailscale.authkey"] + list(extra)))
        return printed.getvalue()

    def test_set_up_prints_the_steps_of_the_switch_it_wrote(self):
        folder = tempfile.mkdtemp(prefix="tagpup_set_up_")
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        for extra, steps in (([], compose.CLOSE), (self.PUBLIC, compose.OPEN)):
            printed = self.printed(folder, *extra)
            self.assertIn(" && ".join(compose.FIRST_START), printed)
            self.assertIn(" && ".join(steps), printed)

    def test_a_channel_changed_on_a_running_tagpup_is_taken_by_the_steps_printed(self):
        """The owner re-runs set-up with `--channel prerelease` on a TagPup running `latest` and follows the steps it
        prints. The channel is the service's command (.env), as the photos folder is its mount and the group its
        group_add: a restart keeps the container's old definition, and the host, given a machine.json naming another
        channel than its command, fetches nothing and stays idle. So the steps recreate TagPup after the copy (the new
        definition and the new machine.json read together), and end in `up -d` (a sidecar whose definition changed)."""
        folder = tempfile.mkdtemp(prefix="tagpup_set_up_")
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        self.printed(folder)
        for extra in ([], self.PUBLIC):
            printed = self.printed(folder, "--channel", "prerelease", *extra)
            self.assertEqual("prerelease", deploy.machine(os.path.join(folder, "home")).channel)
            steps = printed.split("A TagPup already running takes it with: ", 1)[1].splitlines()[0].split(" && ")
            self.assertNotIn("docker compose restart tagpup", steps, "a restart keeps the old command")
            self.assertLess(steps.index(compose._copy(compose.MACHINE)),
                            steps.index("docker compose up -d --force-recreate tagpup"), extra)
            self.assertEqual("docker compose up -d", steps[-1], extra)


class TheImage(unittest.TestCase):
    def setUp(self):
        self.dockerfile = read("deploy", "container", "Dockerfile")
        self.bake = read("deploy", "container", "bake.py")

    def test_every_base_is_pinned_by_digest_and_every_download_by_its_sha256(self):
        # `FROM scratch` pulls nothing: the stage `release`, whose ADD the named context replaces (release.yml's smoke)
        bases = [base for base in re.findall(r"^FROM (\S+)", self.dockerfile, re.M) if base != "scratch"]
        self.assertEqual(2, len(bases))
        for base in bases:
            self.assertRegex(base, PINNED)
        downloads = re.findall(r'curl -fsSLo \S+ "?(https://[^\s"]+)', self.dockerfile)
        self.assertEqual(4, len(downloads), "uv, gh, tini and ffmpeg")
        self.assertEqual(len(downloads), len(re.findall(r"\| sha256sum -c -", self.dockerfile)),
                         "every tool's download is held to a SHA-256; the release's, by bake.py's release.take")
        self.assertIn("p['linux64-gpl']", self.dockerfile)
        self.assertIn("COPY locks/ffmpeg.json", self.dockerfile)
        self.assertNotRegex(self.dockerfile, r"ffmpeg-n\d|autobuild-", "the pin is locks/ffmpeg.json's alone")
        self.assertIn("uv python install 3.11.9", self.dockerfile)
        self.assertIn("release.take(", self.bake)
        self.assertIn("verify=release.attested_by(repo)", self.bake)

    def test_it_runs_as_a_uid_of_its_own_under_an_init_read_only_and_writes_no_bytecode(self):
        final = self.dockerfile.split("\nFROM ")[-1]
        self.assertRegex(final, r"\nUSER 568:568\n")
        self.assertEqual((compose.UID, compose.GID), (568, 568))
        self.assertIn("\nSTOPSIGNAL SIGINT\n", final)
        self.assertIn('ENTRYPOINT ["/opt/tagpup/init/tini", "--", "/opt/tagpup/entry"]', final)
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", final)
        self.assertEqual("1", host.environment("/a", "/h", deploy.Machine("o/r", "latest", "cpu", "", {}), "/t", {},
                                               container=True)["PYTHONDONTWRITEBYTECODE"], "spelled as the host's")
        self.assertIn("chmod -R a-w /opt/tagpup", self.dockerfile)
        self.assertIn("COPY --from=fetch /opt/tagpup /opt/tagpup", final)
        for mount in (compose.APP, compose.HOME):
            self.assertIn(mount, final)
        self.assertIn("chmod 0700 %s %s" % (compose.APP, compose.HOME), final)

    def test_the_bake_writes_what_the_host_of_a_container_reads(self):
        bake = container_module("bake")
        for path in attestation.IMAGE:
            self.assertTrue(path.startswith(bake.ROOT + "/"), path)
        self.assertEqual(posixpath.join(bake.TOOLS, host.UV_PYTHON), "/opt/tagpup/tools/python")
        folders = []
        for _name, folder in host.PROGRAMS:
            if posixpath.join(bake.TOOLS, folder).rstrip("/") not in folders:
                folders.append(posixpath.join(bake.TOOLS, folder).rstrip("/"))
        self.assertIn("\nENV PATH=%s " % ":".join(folders + list(host.POSIX_PATH)), self.dockerfile.split("\nFROM ")[-1],
                      "the final stage's, as host.environment spells it: a CLI by `docker exec` finds ffmpeg")
        self.assertEqual({"": "/opt/tagpup/tools", "gh": "/opt/tagpup/tools/gh", "ffmpeg": "/opt/tagpup/tools/ffmpeg"},
                         {folder: "/".join(filter(None, (bake.TOOLS, folder))) for _n, folder in host.PROGRAMS})
        entry = bake.entry("/opt/tagpup/tools/python/cpython/bin/python3", "example-owner/TagPup", tagpup_web.PORT)
        self.assertIn(" -E -s /opt/tagpup/tools/host/start.py --installed /var/lib/tagpup/app --home "
                      "/var/lib/tagpup/home --port %d --tools /opt/tagpup/tools --repo example-owner/TagPup "
                      '--channel "$1"\n' % tagpup_web.PORT, entry)
        self.assertEqual("exec", entry.splitlines()[-1].split()[0])


class TheWorkflow(unittest.TestCase):
    def test_it_writes_only_in_its_one_job_on_main_with_actions_by_their_commit(self):
        workflow = yaml.safe_load(read(".github", "workflows", "image.yml"))
        self.assertEqual({}, workflow["permissions"])
        [(name, job)] = workflow["jobs"].items()
        self.assertEqual("github.ref == 'refs/heads/main'", job["if"])
        self.assertEqual({"contents": "write", "packages": "write", "id-token": "write", "attestations": "write"},
                         job["permissions"])
        for step in job["steps"]:
            if "uses" in step:
                self.assertRegex(step["uses"], r"@[0-9a-f]{40}$")
            self.assertNotIn("${{", step.get("run", ""), "values reach a step through env:")
        runs = "\n".join(step.get("run", "") for step in job["steps"])
        self.assertIn("docker build -f deploy/container/Dockerfile", runs)
        self.assertIn("compose.py --image \"$IMAGE@$DIGEST\"", runs)
        self.assertIn("--prerelease --latest=false", runs)
        self.assertIn("push-to-registry", json.dumps(job["steps"]))
        self.assertFalse(deploy.VERSION_NAME.match("image-20270101-000000-0123456789ab-r1"), "no server takes it")


if __name__ == "__main__":
    unittest.main()
