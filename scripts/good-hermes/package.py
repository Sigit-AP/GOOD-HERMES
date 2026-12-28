"""Archive the native GOOD-HERMES payload and write its SHA-256 sidecar."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile


RELEASE_PART_BYTES = 1536 * 1024 * 1024
MAX_PARTS = 64


def package(payload: Path, target: str, archive: Path, split_bytes: int = RELEASE_PART_BYTES) -> None:
    if not 0 < split_bytes <= RELEASE_PART_BYTES:
        raise ValueError("Invalid release part size")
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
    split_for_release(archive, split_bytes)


def split_for_release(archive: Path, part_bytes: int) -> None:
    size = archive.stat().st_size
    count = 0 if size <= part_bytes else (size + part_bytes - 1) // part_bytes
    if count > MAX_PARTS:
        raise ValueError("Native archive exceeds the number of supported release parts")
    if count:
        with archive.open("rb") as stream:
            for part in range(1, count + 1):
                remaining = min(part_bytes, size - (part - 1) * part_bytes)
                with Path(f"{archive}.part{part:03}").open("wb") as output:
                    while remaining:
                        data = stream.read(min(4 * 1024 * 1024, remaining))
                        if not data:
                            raise OSError("Unexpected end of native archive")
                        output.write(data)
                        remaining -= len(data)
        archive.unlink()
    Path(f"{archive}.parts").write_text(f"{count}\n", encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path)
    parser.add_argument("target")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    package(args.payload, args.target, args.archive)
