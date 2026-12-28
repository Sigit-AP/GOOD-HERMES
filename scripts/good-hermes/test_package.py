import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

from package import split_for_release

SCRIPTS = Path(__file__).resolve().parent


class ArchiveTests(unittest.TestCase):
    def test_parts_preserve_every_byte_in_order(self):
        with tempfile.TemporaryDirectory() as scratch:
            archive = Path(scratch) / "native.tar.gz"
            source = bytes(range(96))
            archive.write_bytes(source)
            split_for_release(archive, 31)
            self.assertFalse(archive.exists())
            self.assertEqual(Path(f"{archive}.parts").read_text().strip(), "4")
            rebuilt = b"".join(Path(f"{archive}.part{i:03}").read_bytes() for i in range(1, 5))
            self.assertEqual(rebuilt, source)

    def test_release_archive_contains_executable_and_digest(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            payload = root / "payload"
            command = payload / "bin/hermes"
            command.parent.mkdir(parents=True)
            command.write_bytes(b"#!/bin/sh\n")
            command.chmod(0o755)
            (payload / "manifest.json").write_text(
                '{"target":"linux-x64","runtime":{"commands":{"hermes":"bin/hermes"}}}'
            )
            (payload / "hermes-agent/hermes_cli/tui_dist").mkdir(parents=True)
            (payload / "hermes-agent/hermes_cli/tui_dist/entry.js").touch()
            archive = root / "good-hermes-linux-x64.tar.gz"
            subprocess.run([sys.executable, str(SCRIPTS / "package.py"), str(payload), "linux-x64", str(archive)], check=True)
            self.assertEqual(
                Path(f"{archive}.sha256").read_text().strip(),
                hashlib.sha256(archive.read_bytes()).hexdigest(),
            )
            with tarfile.open(archive) as bundle:
                if os.name != "nt":
                    self.assertEqual(bundle.getmember("bin/hermes").mode & 0o755, 0o755)
                self.assertIn("hermes-agent/hermes_cli/tui_dist/entry.js", bundle.getnames())


if __name__ == "__main__":
    unittest.main()
