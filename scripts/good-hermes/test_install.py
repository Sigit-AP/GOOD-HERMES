import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from package import split_for_release

SCRIPTS = Path(__file__).resolve().parent


class InstallTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows download and resume regression")
    def test_windows_online_download_resumes_and_rejects_corrupt_parts(self):
        with tempfile.TemporaryDirectory(prefix="good online ") as temp:
            root = Path(temp)
            architecture = {"AMD64": "x64", "ARM64": "arm64"}[
                os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ["PROCESSOR_ARCHITECTURE"]
            ]
            archive = root / f"good-hermes-win32-{architecture}.tar.gz"
            with tarfile.open(archive, "w:gz") as bundle:
                bundle.add(Path(os.environ["SystemRoot"]) / "System32/whoami.exe", arcname="bin/hermes.exe")
                bundle.addfile(tarfile.TarInfo("hermes-agent/hermes_cli/tui_dist/entry.js"))
            data = archive.read_bytes()
            Path(f"{archive}.sha256").write_text(hashlib.sha256(data).hexdigest(), encoding="ascii")
            split_for_release(archive, len(data) // 2)
            assets = [
                dict(name=file.name, size=file.stat().st_size, state="uploaded",
                     digest=f"sha256:{hashlib.sha256(file.read_bytes()).hexdigest()}")
                for file in root.glob(f"{archive.name}.*")
            ]
            (root / "release.json").write_text(json.dumps(dict(tag_name="good-hermes-v1.0.0", assets=assets)))
            driver = root / "online-driver.ps1"
            driver.write_text(r"""
$ErrorActionPreference = 'Stop'
function Invoke-RestMethod {
    Get-Content -Raw (Join-Path $PSScriptRoot 'release.json') | ConvertFrom-Json
}
function Get-Command {
    [pscustomobject]@{ Source = 'Invoke-TestCurl' }
}
function Invoke-TestCurl {
    $uri = $args[-1]
    if ($uri -notlike '*/download/good-hermes-v1.0.0/*') { throw 'Download URL did not use the resolved tag' }
    $name = $uri.Split('/')[-1]
    $dest = $args[[array]::IndexOf($args, '--output') + 1]
    $source = Join-Path $PSScriptRoot $name
    $marker = Join-Path $PSScriptRoot "$name.interrupted"
    if ($name -like '*.part001' -and !(Test-Path -LiteralPath $marker)) {
        $bytes = [IO.File]::ReadAllBytes($source)
        [IO.File]::WriteAllBytes($dest, $bytes[0..127])
        [IO.File]::WriteAllText($marker, 'interrupted')
        $global:LASTEXITCODE = 18
        return
    }
    if ($name -like '*.part001' -and $args -notcontains '--continue-at') {
        throw 'Incomplete part was not resumed'
    }
    if ($name -like '*.part002' -and !(Test-Path -LiteralPath $marker)) {
        $bytes = [IO.File]::ReadAllBytes($source)
        $bytes[0] = $bytes[0] -bxor 1
        [IO.File]::WriteAllBytes($dest, $bytes)
        [IO.File]::WriteAllText($marker, 'corrupt')
        $global:LASTEXITCODE = 0
        return
    }
    Copy-Item -LiteralPath $source -Destination $dest -Force
    $global:LASTEXITCODE = 0
}
& $env:GOOD_HERMES_INSTALLER_UNDER_TEST -NoPath
""", encoding="ascii")
            env = {**os.environ, "LOCALAPPDATA": temp, "GOOD_HERMES_INSTALLER_UNDER_TEST": str(SCRIPTS / "install.ps1")}
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(driver)],
                env=env, text=True, capture_output=True, timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout.count("Download verification failed"), 2, result.stdout)
            self.assertTrue((root / "GOOD-HERMES/bin/hermes.cmd").is_file())
            self.assertFalse((root / "GOOD-HERMES/bin/good-hermes.cmd").exists())
            self.assertIn("First run: hermes setup", result.stdout)
            self.assertNotIn("good-hermes setup", result.stdout)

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
                launcher = install_root / "bin/hermes.cmd"
                legacy_launcher = install_root / "bin/good-hermes.cmd"
                legacy_launcher.parent.mkdir(parents=True, exist_ok=True)
                legacy_launcher.write_text("@echo off\r\n", encoding="ascii")
            else:
                command = ["bash", str(SCRIPTS / "install.sh"), "--archive", str(archive)]
                install_root = root / "data/good-hermes"
                launcher = root / ".local/bin/hermes"
                legacy_launcher = root / ".local/bin/good-hermes"
                legacy_launcher.parent.mkdir(parents=True, exist_ok=True)
                legacy_launcher.write_text(
                    f"#!/usr/bin/env bash\nunset HERMES_TUI_DIR\nexec '{install_root}/releases/{'a' * 64}/bin/hermes' \"$@\"\n",
                    encoding="ascii",
                )
            first_run = subprocess.run(command, env=env, check=True, stdout=subprocess.PIPE, text=True, timeout=60)
            self.assertIn("First run: hermes setup", first_run.stdout)
            self.assertNotIn("good-hermes setup", first_run.stdout)
            self.assertTrue(launcher.is_file())
            self.assertFalse(legacy_launcher.exists())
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
