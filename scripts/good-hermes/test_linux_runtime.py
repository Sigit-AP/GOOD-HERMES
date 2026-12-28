"""Probe Linux startup with the exact Python archive pinned for the package."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.request import urlretrieve


def main(target: str, scratch: Path) -> None:
    repo = Path(__file__).resolve().parents[2]
    if target not in {"linux-x64", "linux-arm64"}:
        raise ValueError(f"Expected a glibc Linux target, got {target}")
    packages = json.loads((repo / "pm/lock.json").read_text(encoding="utf-8"))["packages"]
    artifact = packages["python"]["artifacts"][target]
    scratch.mkdir(parents=True, exist_ok=False)
    archive = scratch / "python.tar.gz"
    urlretrieve(artifact["url"], archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != artifact["sha256"]:
            raise ValueError("Pinned Python archive digest mismatch")
    subprocess.run(["tar", "-xzf", str(archive), "-C", str(scratch)], check=True)
    env = {name: value for name, value in os.environ.items()
           if name not in {"LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH"}}
    probe = """
import os
import hermes_bootstrap as bootstrap

if bootstrap._glibc_frees_environ():
    assert getattr(os.putenv, "_hermes_never_free_environ", False), "glibc guard was not installed"
print("Pinned Python loaded Hermes bootstrap with glibc compatibility")
"""
    subprocess.run([str(scratch / "python/bin/python3"), "-S", "-B", "-c", probe],
                   cwd=repo, check=True, env=env, timeout=45)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
