"""Unified GOOD-HERMES Skydive Device Capabilities Package (100% 1:1 openSkydive bridge integration).

Registers a single-instance compatibility alias for ``openskydive_bridge`` (and every
submodule ``openskydive_bridge.*``) via ``sys.meta_path`` so ``openskydive_bridge.*`` and
``tools.computer_use.skydive.*`` always resolve to the exact same Python module objects
with zero dual-module state split. Also ensures Windows ``pywin32`` sub-directories
(``win32``, ``win32/lib``, ``pywin32_system32``) are discoverable inside nested virtualenvs.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import os
import sys
from pathlib import Path

if sys.platform == "win32":
    for _entry in list(sys.path):
        if not _entry:
            continue
        _base = Path(_entry)
        _sys32 = _base / "pywin32_system32"
        if _sys32.is_dir():
            for _sub in (_base / "win32", _base / "win32" / "lib", _base / "Pythonwin"):
                if _sub.is_dir() and str(_sub) not in sys.path:
                    sys.path.append(str(_sub))
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(str(_sys32))
                except OSError:
                    pass
            break


class _SkydiveAliasFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Map ``openskydive_bridge.<submod>`` to the exact ``tools.computer_use.skydive.<submod>`` module."""

    _PREFIX = "openskydive_bridge."
    _TARGET = "tools.computer_use.skydive."

    def find_spec(self, fullname: str, path=None, target=None):  # type: ignore[override]
        if not fullname.startswith(self._PREFIX):
            return None
        real_name = self._TARGET + fullname[len(self._PREFIX):]
        real_spec = importlib.util.find_spec(real_name)
        if real_spec is None:
            return None
        return importlib.util.spec_from_loader(
            fullname,
            self,
            is_package=real_spec.submodule_search_locations is not None,
        )

    def create_module(self, spec):  # type: ignore[override]
        real_name = self._TARGET + spec.name[len(self._PREFIX):]
        mod = importlib.import_module(real_name)
        sys.modules[spec.name] = mod
        return mod

    def exec_module(self, module) -> None:  # type: ignore[override]
        return None


# Ensure both `tools.computer_use.skydive` and `openskydive_bridge` (and all submodules)
# resolve to the exact same single-instance module objects.
sys.modules.setdefault("openskydive_bridge", sys.modules[__name__])
if not any(isinstance(f, _SkydiveAliasFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, _SkydiveAliasFinder())
