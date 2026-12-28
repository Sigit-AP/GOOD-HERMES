"""Archive the native GOOD-HERMES payload and write its SHA-256 sidecar."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile


def package(payload: Path, target: str, archive: Path) -> None:
    manifest = json.loads((payload / "manifest.json").read_text(encoding="utf-8"))
    command = "bin/hermes.exe" if target.startswith("win32-") else "bin/hermes"
    if manifest["target"] != target or manifest["runtime"]["commands"].get("hermes") != command:
        raise ValueError("Payload manifest does not match the requested target")
    if not (payload / command).is_file() or not (payload / "hermes-agent/hermes_cli/tui_dist/entry.js").is_file():
        raise ValueError("Payload must contain Hermes CLI and the built TUI")
    if archive.resolve().is_relative_to(payload.resolve()):
        raise ValueError("Archive must be outside the payload")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "w:gz", compresslevel=3) as bundle:
        for path in sorted(payload.iterdir()):
            bundle.add(path, arcname=path.name)
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    Path(f"{archive}.sha256").write_text(f"{digest}\n", encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path)
    parser.add_argument("target")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    package(args.payload, args.target, args.archive)
