import hashlib
import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from package import split_for_release

SCRIPTS = Path(__file__).resolve().parent


class InstallTests(unittest.TestCase):
    def test_install_reinstall_and_reject_bad_digest(self):
        with tempfile.TemporaryDirectory(prefix="good hermes ") as temp:
            root = Path(temp)
            archive = root / "sample.tar.gz"
            sidecar = Path(f"{archive}.sha256")

            def write_archive(marker):
                with tarfile.open(archive, "w:gz") as bundle:
                    if os.name == "nt":
                        bundle.add(Path(os.environ["SystemRoot"]) / "System32/whoami.exe",
                                   arcname="bin/hermes.exe")
                    else:
                        script = b'#!/bin/sh\nprintf "%s\\n" "$HERMES_HOME" "$1"\n'
                        entry = tarfile.TarInfo("bin/hermes")
                        entry.size, entry.mode = len(script), 0o755
                        bundle.addfile(entry, io.BytesIO(script))
                    bundle.addfile(tarfile.TarInfo("hermes-agent/hermes_cli/tui_dist/entry.js"))
                    bundle.addfile(tarfile.TarInfo(marker))
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                sidecar.write_text(digest, encoding="ascii")
                return digest

            first_digest = write_archive("build-one")
            env = {**os.environ, "HOME": temp, "XDG_DATA_HOME": str(root / "data"), "LOCALAPPDATA": temp}
            if os.name == "nt":
                command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(SCRIPTS / "install.ps1"), "-NoPath", "-Archive", str(archive)]
                install_root = root / "GOOD-HERMES"
                launcher = install_root / "bin/good-hermes.cmd"
            else:
                command = ["bash", str(SCRIPTS / "install.sh"), "--archive", str(archive)]
                install_root = root / "data/good-hermes"
                launcher = root / ".local/bin/good-hermes"
            subprocess.run(command, env=env, check=True, stdout=subprocess.PIPE, timeout=60)
            before = launcher.read_bytes()
            profile = install_root / "profiles/default"
            profile.mkdir(parents=True)
            (profile / "marker").touch()
            subprocess.run(command, env=env, check=True, stdout=subprocess.PIPE, timeout=60)
            self.assertEqual(launcher.read_bytes(), before)
            self.assertTrue((profile / "marker").is_file())

            upgrade_digest = write_archive("build-two")
            split_for_release(archive, archive.stat().st_size // 3)
            self.assertFalse(archive.exists())
            self.assertNotEqual(first_digest, upgrade_digest)
            subprocess.run(command, env=env, check=True, stdout=subprocess.PIPE, timeout=60)
            before = launcher.read_bytes()
            self.assertIn(upgrade_digest.encode(), before)
            self.assertTrue((profile / "marker").is_file())
            if os.name == "nt":
                subprocess.run([str(launcher)], env=env, check=True, stdout=subprocess.PIPE, timeout=15)
            else:
                output = subprocess.check_output([str(launcher), "hello world"], env=env, text=True, timeout=15)
                self.assertEqual(output.splitlines(), [str(profile), "hello world"])

            sidecar.write_text("0" * 64, encoding="ascii")
            rejected = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("SHA-256 mismatch", rejected.stderr)
            self.assertEqual(launcher.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
