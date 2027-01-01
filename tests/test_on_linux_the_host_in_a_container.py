"""The host in TagPup's container on a Linux server: what only Linux has of it (Integration, I90;
docs/plans/linux-install.md, L7; owner: "Id want an appcontainer").

What the owner lives through: the NAS restarts TagPup's container while an index runs. The container's stop is SIGINT
(the image's STOPSIGNAL), which the host hears as the Ctrl+C WinSW sends, even started with it ignored; stopped for the
owner, it stays up idle until the container is stopped, and then ends 0. It refuses, at its start, each in a sentence
naming its fix: machine.json's cu121 variant (no release holds a Linux lock of it), a volume its group or others may
write (chmod go-w), a volume on a network's or a program's (FUSE) filesystem, where SQLite's write-ahead log is not
safe, and the server's own network (`network_mode: host`), where every program of the server reaches the local door;
a fact it cannot read (the mount table, the interfaces) refuses. The lock's and the programs' names are Linux's. A
restart after a link was put in the app volume (L7b): a version holding a link, or one that is a link, is not its
release's unpack; and start.py runs the image's host, never a newer one a process running as the uid wrote into the
volume.

One read of each fact is real: a folder this test made 0777, the filesystem this test's home is on as the mount table
says, this process's own interfaces. The common side (the server's allow-list, the local door refusing the sidecar's
name, a version with a file changed or added refused at its start) is tests/test_the_host_keeps_the_server_running.py's,
the check on a release's zip tests/test_a_release_is_installed_whole.py's. Runs on GitHub's Linux job only; on Windows
it skips.
"""
import io
import os
import signal
import sys
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
import own_home  # noqa: E402
from free_port import free_port  # noqa: E402
from test_on_linux_the_service_account import OWN, TAGPUP, started, volume  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import deploy  # noqa: E402
from tagpup.core import mounts, processes  # noqa: E402
from tagpup.deploy import account, attestation, release  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402
from tagpup.deploy import install as installs  # noqa: E402

#: A host in a child started with SIGINT ignored (a shell's background job), stopped for the owner: it says it stays
#: stopped into SAID, is stopped by SIGINT, and writes ENDED.
STOPPED = """import signal, sys
sys.path.insert(0, {root!r})
signal.signal(signal.SIGINT, signal.SIG_IGN)
from tagpup.deploy import host


def said(line):
    with open({said!r}, "w", encoding="utf-8") as handle:
        handle.write(line)


host.hear_the_stop()
host.stay_stopped(container=True, say=said)
with open({ended!r}, "w", encoding="utf-8") as handle:
    handle.write("ended")
"""


@unittest.skipUnless(sys.platform.startswith("linux"), "a Linux server's locks, signals, mounts and interfaces")
class TheHostInAContainer(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="container_")
        self.addCleanup(own_home.end_processes, self.home.root)

    def test_a_lock_and_a_program_are_named_as_linux_names_them_and_cu121_is_refused_in_a_sentence(self):
        self.assertEqual(("linux-cpu.txt", ("linux-cpu.txt",)), (deploy.lock_name("cpu"), deploy.lock_names()))
        self.assertEqual("uv", deploy.program_file("uv"))
        with self.assertRaisesRegex(deploy.MachineError, r'holds no cu121 lock for Linux: .*\("variant": "cpu"\)'):
            deploy.lock_name("cu121")
        with self.assertRaisesRegex(release.ReleaseRefused, "no cu121 lock for Linux"):   # before the zip is read
            installs.install(os.path.join(self.home.root, "app"), self.home.root,
                             os.path.join(self.home.root, "none.zip"), "cu121",
                             facts=started(owners=(volume(os.path.join(self.home.root, "app")),
                                                   volume(self.home.root))))

    def test_a_host_given_the_cu121_variant_stops_and_stays_up_until_the_container_stops(self):
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            handle.write('{"repo": "example/tagpup", "channel": "prerelease", "variant": "cu121", "doors": {}}')
        said = []

        def stopped(_seconds):
            raise KeyboardInterrupt   # the container's stop, heard in the idle
        host = hosts.Host(os.path.join(self.home.root, "app"), self.home.root, free_port(), sleep=stopped,
                          say=said.append, container=True)
        self.assertEqual(0, host.run())
        self.assertTrue(any(line.startswith("Stopped: ") and "no cu121 lock for Linux" in line for line in said), said)
        self.assertIn("stays stopped until its container is stopped", said[-1])

    def test_a_volume_its_group_or_others_may_write_is_refused_naming_chmod(self):
        shared = os.path.join(self.home.root, "shared")
        os.makedirs(shared)
        os.chmod(shared, 0o777)
        facts = account.posix_facts((shared,))
        self.assertEqual(0o777, facts.owners[0].mode)
        why = account.posix_refusal(facts)
        self.assertIn("%s may be written by its group or by others (mode 0777)" % shared, why)
        self.assertIn("(chmod go-w %s)" % shared, why)
        self.assertIn("(mode 0775)", account.posix_refusal(started(owners=(account.Folder("/app", TAGPUP, 0o775,
                                                                                           "ext4"),))))

    def test_a_volume_on_a_network_or_a_fuse_filesystem_is_refused_for_the_write_ahead_log(self):
        # A kind no list names is refused too: an NTFS or exFAT disk's FUSE driver, a Docker Desktop or VM folder.
        for kind in ("nfs4", "cifs", "fuse.sshfs", "fuse", "9p", "fuseblk", "virtiofs", "ceph", "vboxsf"):
            with self.subTest(kind):
                why = account.posix_refusal(started(owners=(account.Folder("/data", TAGPUP, 0o755, kind),)))
                self.assertIn("/data is on a %s filesystem, not a disk of the server's own (" % kind, why)
                self.assertIn("where SQLite's write-ahead log is not known to be safe: its volume is a named volume on "
                              "the server's own disk", why)
        for kind in ("ext4", "xfs", "zfs", "overlay", "btrfs"):
            self.assertIsNone(account.posix_refusal(started(owners=(account.Folder("/data", TAGPUP, 0o755, kind),))))

    def test_the_filesystem_is_the_mount_tables_and_one_not_read_refuses(self):
        facts = account.posix_facts((self.home.root,))
        self.assertEqual(mounts.on(os.path.realpath(self.home.root), mounts.read()).kind, facts.owners[0].kind)
        with mock.patch.object(mounts, "MOUNT_TABLE", self.home.root):   # a folder: its read fails
            unread = account.posix_facts((self.home.root,))
            why = account.posix_refusal(unread)   # the sentence names the table as it is when the judge is asked
        self.assertIsNone(unread.owners[0].kind)
        self.assertIn("the filesystem %s is on (%s) could not be read" % (self.home.root, self.home.root), why)

    def test_a_second_volume_under_the_home_is_judged_as_the_home_is(self):
        """The libraries are in <home>/data: a share of the NAS mounted there is refused, as the home on it would be."""
        data = os.path.join(self.home.root, "data")
        os.makedirs(data, exist_ok=True)
        os.chmod(data, 0o777)
        real = os.path.realpath(self.home.root)
        table = os.path.join(self.home.root, "mountinfo")
        with open(table, "w", encoding="utf-8") as handle:
            handle.write("22 1 8:1 / / rw - ext4 /dev/sda1 rw\n"
                         "40 22 8:2 / %s rw - ext4 /dev/sdb1 rw\n"
                         "41 40 0:50 /photos %s/data rw - cifs //nas/photos rw\n" % (real, real))
        with mock.patch.object(mounts, "MOUNT_TABLE", table):
            facts = account.posix_facts((self.home.root,))
        self.assertEqual(["ext4", "cifs"], [folder.kind for folder in facts.owners])
        why = account.posix_refusal(facts)
        self.assertIn("%s/data is on a cifs filesystem" % real, why)
        self.assertIn("%s/data may be written by its group or by others (mode 0777)" % real, why)

    def test_the_servers_own_network_is_refused_and_interfaces_not_read_refuse(self):
        self.assertIn("lo", account.posix_facts().interfaces, "this process's own namespace, read")
        for interfaces in (("lo", "eth0", "docker0"), ("lo", "enp3s0", "veth1a2b3c"), ("lo", "br-0a1b2c3d4e5f"),
                           ("lo", "podman0"), ("lo", "cni-podman0")):
            with self.subTest(interfaces):
                why = account.posix_refusal(started(interfaces=interfaces))
                self.assertIn("it shares the server's own network (%s)" % interfaces[-1], why)
                self.assertIn("never `network_mode: host`", why)
        # A server with no runtime's bridge (rootless Podman, Docker with no bridge, LXC's, libvirt's): its card.
        for interfaces, cards in ((("lo", "enp3s0"), ("enp3s0",)), (("lo", "eth0", "virbr0"), ("eth0",))):
            with self.subTest(interfaces):
                why = account.posix_refusal(started(interfaces=interfaces, cards=cards))
                self.assertIn("it shares the server's own network (%s)" % cards[0], why)
        self.assertIsNone(account.posix_refusal(started(interfaces=("lo", "eth0", "tailscale0"))), "the sidecar's")
        self.assertIn("its network interfaces (/proc/self/net/dev) could not be read",
                      account.posix_refusal(started(interfaces=None)))
        self.assertIn("which of its network interfaces is a network card (/sys/class/net) could not be read",
                      account.posix_refusal(started(cards=None)))
        with mock.patch.object(account, "NET_DEV", os.path.join(self.home.root, "no-net", "dev")):
            self.assertIsNone(account.posix_facts().interfaces)
            self.assertIsNone(account.posix_facts().cards)

    def test_a_network_card_is_the_one_with_a_device_and_an_interface_sysfs_does_not_show_refuses(self):
        net = os.path.join(self.home.root, "net")
        dev = os.path.join(self.home.root, "dev")
        with open(dev, "w", encoding="ascii") as handle:
            handle.write("Inter-|   Receive\n face |bytes\n    lo: 0 0\n  eth0: 0 0\nenp3s0: 0 0\n")
        for name in ("lo", "eth0", "enp3s0"):
            os.makedirs(os.path.join(net, name))
        os.symlink(os.path.join(self.home.root, "pci"), os.path.join(net, "enp3s0", "device"))   # as sysfs links it
        with mock.patch.object(account, "NET_DEV", dev), mock.patch.object(account, "SYS_NET", net):
            self.assertEqual(("enp3s0",), account.posix_facts().cards)
            os.rmdir(os.path.join(net, "eth0"))
            self.assertIsNone(account.posix_facts().cards, "sysfs of another namespace")

    def test_the_containers_stop_is_heard_by_a_host_started_with_sigint_ignored_and_it_ends_0(self):
        said, ended = os.path.join(self.home.root, "said.txt"), os.path.join(self.home.root, "ended.txt")
        script = os.path.join(self.home.root, "stopped.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(STOPPED.format(root=ROOT, said=said, ended=ended))
        child = processes.start([sys.executable, script], own_group=True)
        self.addCleanup(lambda: child.poll() is not None or processes.kill_tree(child.pid))
        wait_until(lambda: os.path.isfile(said), what="the host said it stays stopped")
        self.assertIsNone(child.poll(), "it stays up, idle")
        os.kill(child.pid, signal.SIGINT)
        self.assertEqual(0, wait_until(lambda: child.poll() is not None and (child.returncode,), what="it ended")[0])
        self.assertTrue(os.path.isfile(ended), "the stop heard as KeyboardInterrupt, and the idle left")

    def test_a_version_holding_a_link_or_that_is_a_link_is_not_its_release(self):
        """A process running as the uid links a version's file (or the version) to one it writes: refused at the next
        start, the link never followed."""
        name = "20270101-101000-bbbbbbbbbbbb"
        versions = os.path.join(self.home.root, "app", deploy.VERSIONS)
        code = os.path.join(versions, name)
        os.makedirs(os.path.join(code, "tagpup"))
        for inside, text in ((attestation.VERSION_FILE, name + "\n"), ("tagpup_web.py", "print('serving')\n"),
                             ("tagpup/__init__.py", "")):
            with open(os.path.join(code, inside), "w", encoding="utf-8") as handle:
                handle.write(text)
        zip_path = os.path.join(self.home.root, deploy.ZIP % name)
        with zipfile.ZipFile(zip_path, "w") as archive:
            for inside in (attestation.VERSION_FILE, "tagpup_web.py", "tagpup/__init__.py"):
                archive.write(os.path.join(code, inside), inside)
        self.assertIsNone(attestation.unlike(code, zip_path, name))
        planted = os.path.join(self.home.root, "planted.py")
        os.replace(os.path.join(code, "tagpup_web.py"), planted)   # its bytes the release's: only the link differs
        os.symlink(planted, os.path.join(code, "tagpup_web.py"))
        self.assertEqual("tagpup_web.py is a link", attestation.unlike(code, zip_path, name))
        os.remove(os.path.join(code, "tagpup_web.py"))
        os.replace(planted, os.path.join(code, "tagpup_web.py"))
        os.symlink(os.path.join(self.home.root, "elsewhere"), os.path.join(code, "tagpup", "extra"))
        self.assertEqual("tagpup/extra is a link", attestation.unlike(code, zip_path, name))
        os.remove(os.path.join(code, "tagpup", "extra"))
        os.replace(code, code + ".real")
        os.symlink(code + ".real", code)
        self.assertEqual("its folder is a link", attestation.unlike(code, zip_path, name))

    def test_start_py_runs_the_images_host_never_a_newer_one_in_the_app_volume(self):
        """The app volume is written by the uid the server runs as: a host a process running as it put there, naming a
        newer version than the image's, is never run."""
        self.assertTrue(hosts.IN_A_CONTAINER, "off Windows the host is a container's")
        app, here = os.path.join(self.home.root, "app"), os.path.join(self.home.root, "tools", hosts.HOST)
        newer = "29991231-000000-ffffffffffff"
        for folder, name in ((here, OWN), (os.path.join(app, hosts.HOST), newer)):
            os.makedirs(os.path.join(folder, name))
            with open(os.path.join(folder, hosts.CODE), "w", encoding="utf-8") as handle:
                handle.write(name)
        arguments = ["--installed", app, "--home", self.home.root, "--port", "8091", "--tools", os.path.dirname(here)]
        with redirect_stdout(io.StringIO()):
            code = hosts.bootstrap(here, arguments, facts=started(owners=(volume(app), volume(self.home.root))))
        self.assertEqual(os.path.join(here, OWN), code, "the image's own host")


if __name__ == "__main__":
    unittest.main()
