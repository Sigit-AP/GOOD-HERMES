"""Language-agnostic Polyglot Runtime Registry for GOOD-HERMES."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


def _host_platform() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


@dataclass(frozen=True)
class RuntimeSpec:
    id: str
    language: str
    role: str
    binary: str
    version_args: tuple[str, ...]
    platforms: tuple[str, ...]
    project_path: str
    required_for: tuple[str, ...]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RuntimeSpec":
        return cls(
            id=str(data["id"]),
            language=str(data["language"]),
            role=str(data["role"]),
            binary=str(data["binary"]),
            version_args=tuple(str(a) for a in data.get("version_args", ("--version",))),
            platforms=tuple(str(p) for p in data.get("platforms", ())),
            project_path=str(data.get("project_path", "")),
            required_for=tuple(str(r) for r in data.get("required_for", ())),
        )


class PolyglotRuntimeRegistry:
    """Registry of first-class language toolchains & native workers in GOOD-HERMES."""

    def __init__(self) -> None:
        self._specs: dict[str, RuntimeSpec] = {}

    @classmethod
    def from_manifest(cls, repo_root: Path) -> "PolyglotRuntimeRegistry":
        manifest_path = repo_root / "protocol" / "device" / "polyglot_manifest.json"
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        reg = cls()
        for item in data.get("runtimes", []):
            reg.register(RuntimeSpec.from_dict(item))
        return reg

    def register(self, spec: RuntimeSpec) -> None:
        self._specs[spec.id] = spec

    def get(self, runtime_id: str) -> Optional[RuntimeSpec]:
        return self._specs.get(runtime_id)

    def all_specs(self) -> list[RuntimeSpec]:
        return list(self._specs.values())

    def list_languages(self) -> list[str]:
        seen: list[str] = []
        for spec in self._specs.values():
            if spec.language not in seen:
                seen.append(spec.language)
        return seen

    def probe_runtime(self, spec: RuntimeSpec, repo_root: Path) -> dict[str, Any]:
        host = _host_platform()
        applicable = (not spec.platforms) or (host in spec.platforms)
        binary_path = shutil.which(spec.binary)
        version = ""
        probe_ok = False
        if binary_path:
            try:
                proc = subprocess.run(
                    [binary_path, *spec.version_args],
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                    check=False,
                )
                probe_ok = proc.returncode == 0
                out = (proc.stdout or proc.stderr or "").strip()
                version = out.splitlines()[0].strip() if out else ""
            except Exception as exc:  # pragma: no cover - defensive
                probe_ok = False
                version = f"probe error: {exc}"
        project_exists = bool(spec.project_path and (repo_root / spec.project_path).exists())
        return {
            "id": spec.id,
            "language": spec.language,
            "role": spec.role,
            "binary": spec.binary,
            "binary_path": binary_path,
            "available": bool(binary_path and probe_ok),
            "applicable_on_host": applicable,
            "version": version,
            "project_path": spec.project_path,
            "project_exists": project_exists,
            "required_for": list(spec.required_for),
        }

    def probe_all(self, repo_root: Path) -> list[dict[str, Any]]:
        return [self.probe_runtime(spec, repo_root) for spec in self._specs.values()]
