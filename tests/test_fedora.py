"""Fedora DVD verification, resumable downloads and ISO staging."""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

STICK = Path(__file__).resolve().parents[1] / "stick"
ISO = b"fedora"
CURL = """#!/bin/sh
while [ $# -gt 1 ]; do [ "$1" = -o ] && out=$2; shift; done
echo "$1" >>"$HOME/urls"
[ -z "$OFFLINE" ] || exit 22
printf "${BROKEN:-packages}" >"$out"
"""
XORRISO = """#!/bin/sh
echo "$*" >>"$HOME/xorriso"
while [ $# -gt 1 ]; do
  case $1 in -extract) cp "$HOME/sources" "$3" ;; -outdev) echo iso >"$2"; [ -z "$FULL" ] || exit 1 ;; esac
  shift
done
"""


class FedoraTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.stick, self.cache = self.tmp / "stick", self.tmp / "stick/.cache"
        shutil.copytree(STICK, self.stick, ignore=shutil.ignore_patterns(".cache"))
        for name in ("bin", "docs", "README.md", "UPDATING.md"):
            (self.tmp / name).symlink_to(STICK.parent / name)
        (self.tmp / "VERSION").write_text(f"version=1.2.3\nstage=alpha\ncommit={'a' * 40}\n")
        build = self.stick / "build.sh"
        build.write_text(re.sub("(?m)^iso_sha256=.*", f"iso_sha256={hashlib.sha256(ISO).hexdigest()}", build.read_text()))
        # The ISO writer below creates a dummy file without a partition table.
        (self.stick / "efi.py").write_text("")
        self.cache.mkdir()
        (self.cache / "Fedora-Server-dvd-x86_64-45-1.4.iso").write_bytes(ISO)
        (self.tmp / "id.pub").write_text("ssh-ed25519 AAAA test\n")
        (self.tmp / "path").mkdir()
        for name, text in {"mcopy": "#!/bin/sh\n", "mtype": "#!/bin/sh\n", "curl": CURL, "xorriso": XORRISO, "sleep": "#!/bin/sh\n"}.items():
            (self.tmp / "path" / name).write_text(text)
            (self.tmp / "path" / name).chmod(0o755)
        self.file = self.cache / "Fedora-Server-dvd-x86_64-45-1.4.iso"

    def build(self, *args, **env):
        return subprocess.run([self.stick / "build.sh", *args], capture_output=True, text=True, env={
            "PATH": f"{self.tmp}/path:{os.environ['PATH']}", "HOME": str(self.tmp), "T3OS_USER": "tester",
            "T3OS_TIMEZONE": "UTC", "SSH_KEYS_FILE": str(self.tmp / "id.pub"), **env})

    def test_kickstart_and_boot_paths(self):
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        args = (self.tmp / "xorriso").read_text()
        for path in ("/ks.cfg", "/boot/grub2/grub.cfg", "/EFI/BOOT/grub.cfg", "/t3os"):
            self.assertIn(" " + path + " ", args)
        ks = (self.cache / "stage/ks.cfg").read_text()
        self.assertNotRegex(ks, r"@[A-Z_]+@")
        self.assertIn("user --name=tester --lock", ks)
        self.assertIn("rootpw --lock", ks)
        self.assertNotIn("t3os.erase", (self.cache / "stage/grub.cfg").read_text().split("menuentry")[1])

    def test_wrong_local_dvd_is_rejected(self):
        self.assertIn("checksum", self.build(BASE_ISO=str(self.tmp / "id.pub")).stderr)

    def serve(self, cuts, ranges=True):
        """A server that drops the first `cuts` connections in the middle. The real curl gets the DVD from it."""
        starts, body = [], ISO * 5000

        class Server(BaseHTTPRequestHandler):
            def do_GET(self):
                start = int(re.sub(r"\D", "", self.headers.get("Range", "0"))) if ranges else 0
                starts.append(start)
                if start >= len(body):
                    return self.send_error(416)
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", str(len(body) - start))
                if start:
                    self.send_header("Content-Range", f"bytes {start}-{len(body) - 1}/{len(body)}")
                self.end_headers()
                self.wfile.write(body[start:start + 10000] if len(starts) <= cuts else body[start:])

            def log_message(self, *_):
                pass

        with mock.patch("socket.getfqdn"):  # the name of 127.0.0.1 can take a Mac 35 s
            server = HTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        (self.tmp / "path/curl").write_text(
            f'#!/bin/bash\nexec {shutil.which("curl")} -q --noproxy "*" "${{@:1:$#-1}}" http://127.0.0.1:{server.server_port}/\n')
        digest = hashlib.sha256(body).hexdigest()
        build = self.stick / "build.sh"
        build.write_text(re.sub("(?m)^iso_sha256=.*", f"iso_sha256={digest}", build.read_text()))
        return starts, body, Path(f"{self.file}.{digest[:8]}.part")

    def test_a_dropped_connection_goes_on_where_it_stopped(self):
        starts, body, _ = self.serve(cuts=2)
        result = self.build("fetch")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.file.read_bytes(), body)
        self.assertEqual(starts, [0, 10000, 20000])
        self.assertEqual(list(self.cache.glob("*.part")), [])

    def test_a_server_that_cannot_go_on_starts_again(self):
        starts, body, _ = self.serve(cuts=1, ranges=False)
        result = self.build("fetch")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.file.read_bytes(), body)
        self.assertEqual(len(starts), 3)  # cut, refused by curl, from the start

    def test_a_complete_file_that_was_not_checked_yet(self):
        starts, body, part = self.serve(cuts=0)
        for content, good in ((body, True), (b"x" * len(body), False)):
            with self.subTest(good=good):
                self.file.unlink(missing_ok=True)
                part.write_bytes(content)
                result = self.build("fetch")
                self.assertEqual((result.returncode == 0, self.file.exists(), part.exists()), (good, good, False), result.stderr)
        self.assertEqual(starts, [len(body)] * 2)

    def test_wifi_password_uses_yaml_compatible_unicode(self):
        password = self.tmp / "password"
        # Netplan rejects surrogate pairs and folds a literal U+0085 into a space.
        for value, quoted in (("example🦊home", "example🦊home"), ("line\u0085break", r"line\u0085break")):
            with self.subTest(value=value):
                password.write_text(value + "\n")
                result = self.build(WIFI_SSID="Home", WIFI_PASS_FILE=str(password))
                self.assertEqual(result.returncode, 0, result.stderr)
                wifi = (self.cache / "stage/t3os/wifi.yaml").read_text()
                self.assertIn(f'password: "{quoted}"', wifi)

    def test_a_turkish_computer_can_build(self):
        # In this locale of glibc, [a-z] does not match an i. macOS does not have the files to make it.
        env = {"LC_ALL": "tr_TR.UTF-8", "LOCPATH": str(self.tmp)}
        try:
            subprocess.run(["localedef", "-i", "tr_TR", "-f", "UTF-8", str(self.tmp / "tr_TR.UTF-8")], capture_output=True)
        except FileNotFoundError:
            pass
        if subprocess.run(["bash", "-c", "[[ i =~ ^[a-z]$ ]]"], env={**os.environ, **env}, capture_output=True).returncode == 0:
            self.skipTest("no Turkish locale")
        result = self.build(**env, T3OS_USER="ali",
                            T3OS_HOSTNAME="izmir", T3OS_TIMEZONE="Europe/Istanbul", T3OS_NAME="İpek")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Europe/Istanbul", (self.cache / "stage/ks.cfg").read_text(encoding="utf-8"))
        result = subprocess.run(["bash", str(STICK / "secret.sh"), "wifi"], input="example\n", text=True, capture_output=True,
                                env={**os.environ, **env, "T3OS_HOME": str(self.tmp / "keys")})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.tmp / "keys/secrets/wifi").read_text(), "example")

    def test_settings_that_the_pc_would_refuse_stop_the_build(self):
        for password, good in (("1234567", False), ("12345678", True), ("éééé", True), ("a" * 63, True),
                               ("a" * 64, True), ("z" * 64, False), ("a" * 65, False)):
            with self.subTest(password=password):
                result = self.build(WIFI_SSID="Home", WIFI_PASS=password)
                self.assertEqual(result.returncode == 0, good, result.stderr)
                self.assertEqual("Wi-Fi password must have" in result.stderr, not good)
        # Ubuntu's installer has no old names. macOS still uses some.
        for zone, name in (("Asia/Calcutta", "Asia/Kolkata"), ("Europe/Amsterdam", "Europe/Amsterdam"), ("UTC", "Etc/UTC")):
            with self.subTest(zone=zone):
                self.assertEqual(self.build(T3OS_TIMEZONE=zone).returncode, 0)
                self.assertIn(f"\ntimezone {name} --utc\n", (self.cache / "stage/ks.cfg").read_text())
        for zone in ("Mars/Base", "europe/berlin", "Asia"):
            with self.subTest(zone=zone):
                self.assertIn("there is no time zone", self.build(T3OS_TIMEZONE=zone).stderr)

    def test_a_login_name_that_yaml_reads_as_another_type_stays_a_string(self):
        for user in ("tester", "null", "true", "no", "y"):
            with self.subTest(user=user):
                self.assertEqual(self.build(T3OS_USER=user).returncode, 0)
                text = (self.cache / "stage/ks.cfg").read_text()
                self.assertIn(f'\nuser --name={user} --lock\n', text)

    def test_a_full_name_with_an_emoji_stays_readable_for_the_installer(self):
        config = self.tmp / "build.env"
        # YAML rejects a literal U+0080 and folds a literal U+0085 into a space.
        for name, quoted in (("Ana 🎉", "Ana 🎉"), ("Ana\u0080\u0085B", r"Ana\u0080\u0085B")):
            config.write_text(f'T3OS_NAME="{name}"\n', encoding="utf-8")
            for env in ({"T3OS_NAME": name}, {"T3OS_CONFIG": str(config)}):
                with self.subTest(name=name, env=env):
                    result = self.build(PYTHONIOENCODING="latin-1", **env)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual((self.cache / "stage/t3os/realname").read_text(), name)

    def test_a_full_name_that_useradd_refuses_stops_the_build(self):
        for name, good in (("Sam :)", False), ("Sam\tB", False), ("Sam\r", False), ("Sam\nB", False),
                           ("Sam\x1b", False), ("Sam\x7f", False), ("O'Brien, Sam", True), ("José\u0080 🎉", True), ("", True)):
            with self.subTest(name=name):
                result = self.build(T3OS_NAME=name)
                self.assertEqual(result.returncode == 0, good, result.stderr)
                self.assertEqual("cannot have a colon or a control character" in result.stderr, not good)

    def test_names_survive_a_computer_without_utf8(self):
        config = self.tmp / "build.env"
        config.write_text('T3OS_NAME="Zoë 🎉"\nWIFI_SSID="Zoë\'s iPhone"\nWIFI_PASS="correct horse"\n', encoding="utf-8")
        # The second one stands in for a computer with a Latin-1 locale.
        for env in ({"PYTHONIOENCODING": "latin-1"}, {"LC_ALL": "C", "PYTHONCOERCECLOCALE": "0", "PYTHONUTF8": "0"}):
            with self.subTest(env=env):
                result = self.build(T3OS_CONFIG=str(config), **env)
                self.assertEqual(result.returncode, 0, result.stderr)
                for file, text in (("t3os/realname", "Zoë 🎉"), ("t3os/wifi.yaml", '"Zoë’s iPhone":')):
                    self.assertIn(text, (self.cache / "stage" / file).read_text(encoding="utf-8"))

    def test_says_which_ssh_keys_it_skips(self):
        keys = self.tmp / "keys"
        keys.write_text('# mine\n\nssh-ed25519 AAAA test\nfrom="10.0.0.0/8" ssh-ed25519 BBBB\n')
        for file, warns in ((keys, True), (self.tmp / "id.pub", False)):
            result = self.build(SSH_KEYS_FILE=str(file))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual("skipped 1 lines" in result.stderr, warns)

    def test_a_failed_build_leaves_no_iso(self):
        result = self.build(FULL="1")
        self.assertIn("could not write the ISO", result.stderr)
        self.assertEqual(list(self.cache.glob("t3os-*.iso*")), [])
        self.assertEqual(self.build().returncode, 0)
        self.assertEqual(len(list(self.cache.glob("t3os-*.iso"))), 1)


class EfiTests(unittest.TestCase):
    @unittest.skipUnless(all(shutil.which(x) for x in ("mformat", "mmd", "mcopy", "mtype")), "needs mtools")
    def test_remastered_usb_uses_our_menu(self):
        import struct
        import sys
        import uuid

        with tempfile.TemporaryDirectory() as tmp:
            image, menu = Path(tmp, "test.iso"), Path(tmp, "menu.cfg")
            menu.write_text("menuentry 'test' {}\n")
            # A small FAT image after an ISO partition. The EFI partition may move
            # when the size of the t3os files changes.
            header = bytearray(4096)
            header[512:520] = b"EFI PART"
            struct.pack_into("<QII", header, 512 + 72, 2, 2, 128)
            header[1152:1168] = uuid.UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b").bytes_le
            struct.pack_into("<Q", header, 1152 + 32, 8)
            image.write_bytes(header + bytes(1440 * 1024))
            device = f"{image}@@4096"
            subprocess.run(["mformat", "-i", device, "-f", "1440", "::"], check=True)
            subprocess.run(["mmd", "-i", device, "::/EFI", "::/EFI/BOOT"], check=True)
            subprocess.run([sys.executable, STICK / "efi.py", image, menu], check=True)
            self.assertEqual(image.read_bytes()[:4096], header)
            for name in ("BOOT.conf", "grub.cfg"):
                self.assertEqual(subprocess.check_output(["mtype", "-i", device, f"::/EFI/BOOT/{name}"]), menu.read_bytes())
