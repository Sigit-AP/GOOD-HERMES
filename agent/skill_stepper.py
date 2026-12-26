"""Opt-in linear procedural stepper for Hermes skills (Wave 4 / B2 S1-S6 / GAS-L01 & U01).

Implements B2 K1-K9 + B9 pilot (`source-driven-development`):
- K1: Pure parser `parse_stepper_steps(content, frontmatter, skill_name)` supporting
  explicit `metadata.hermes.stepper` frontmatter OR linear `### Step N:` headings +
  `## Verification` `- [ ]` checkboxes. Empty/unparseable returns `None` (legacy).
- K2: Linear state machine `PENDING -> ACTIVE -> VERIFYING -> DONE` (no jump/skip);
  `BLOCKED` on content-hash invalidation.
- K3: Thread-safe in-memory per-session cursor store `(session_id, skill_name)` with
  SHA-256 `content_hash` verification (TodoStore precedent).
- K4: Active-step slice rendering with stable host progress header (future steps
  strictly withheld).
- K5/K6: Structural checklist + existence/containment evidence validation and
  read-only status queries.
- K7: Bounded turn-stop gate helper (`MAX_STEPPER_STOP_NUDGES = 2`) for
  `agent/turn_stop_gates.py`.
- K8: Compaction-retention block formatter (`STEPPER_INJECTION_HEADER`/`FOOTER`).
- K9: Fail-safe opt-in (default OFF via `HERMES_SKILL_STEPPER`; when OFF or
  unlisted, legacy full-skill behavior is 100% byte-identical).
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

STEPPER_INJECTION_HEADER = "[Your active skill stepper progress was preserved across context compression]"
STEPPER_INJECTION_FOOTER = "[End of preserved skill stepper progress]"
MAX_STEPPER_STOP_NUDGES = 2

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_STEP_HEADING_RE = re.compile(r"^###\s+Step\s+(\d+)\s*:\s*(.+?)\s*$", re.MULTILINE)
_H2_HEADING_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_CHECKBOX_RE = re.compile(r"^\s*-\s*\[\s*\]\s+(.+?)\s*$")

# B9 §2 pilot checklist distribution for source-driven-development (exact 9 Verification items)
_PILOT_SDD_CHECKLIST_STEP: dict[str, str] = {
    "Framework and library versions were identified from the dependency file": "step-1",
    "Official documentation was fetched for framework-specific patterns": "step-2",
    "All sources are official documentation, not blog posts or training data": "step-2",
    "Code follows the patterns shown in the current version's documentation": "step-3",
    "No deprecated APIs are used (checked against migration guides)": "step-3",
    "Conflicts between docs and existing code were surfaced to the user": "step-3",
    "Anything that could not be verified is explicitly flagged as unverified": "step-3",
    (
        "No outbound endpoint from fetched docs is hardcoded into generated code "
        "without surfacing it to the user"
    ): "step-3",
    "Non-trivial decisions include source citations with full URLs": "step-4",
}


@dataclass(frozen=True)
class StepDefinition:
    """One linear procedural step with its body and required verification checklist."""

    step_id: str
    title: str
    body: str
    required_checklist: tuple[str, ...] = ()


@dataclass
class StepperCursor:
    """Per-session in-memory cursor for one active stepper skill."""

    session_id: str
    skill_name: str
    content_hash: str
    steps: tuple[StepDefinition, ...]
    skill_dir: Optional[Path] = None
    active_index: int = 0
    state: str = "ACTIVE"  # ACTIVE | VERIFYING | DONE | BLOCKED
    done_steps: list[str] = field(default_factory=list)
    evidence_log: dict[str, list[str]] = field(default_factory=dict)

    @property
    def active_step(self) -> Optional[StepDefinition]:
        if self.state in ("DONE", "BLOCKED") or not (0 <= self.active_index < len(self.steps)):
            return None
        return self.steps[self.active_index]


def compute_content_hash(content: str) -> str:
    """SHA-256 hex digest of skill content for cursor integrity checks (B9 P-H3)."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def is_stepper_enabled_for(skill_name: str, config: Optional[dict[str, Any]] = None) -> bool:
    """Fail-safe opt-in gate (K9, D3): default OFF unless explicitly enabled."""
    if not skill_name:
        return False
    env_flag = (os.environ.get("HERMES_SKILL_STEPPER") or "").strip().lower()
    env_skills_raw = (os.environ.get("HERMES_SKILL_STEPPER_SKILLS") or "").strip()

    cfg_enabled = False
    cfg_skills: list[str] = []
    if isinstance(config, dict):
        skills_cfg = config.get("skills") if isinstance(config.get("skills"), dict) else config
        cfg_enabled = bool(skills_cfg.get("stepper_enabled", False))
        raw_list = skills_cfg.get("stepper_skills")
        if isinstance(raw_list, list):
            cfg_skills = [str(x).strip() for x in raw_list if str(x).strip()]

    enabled = (env_flag in _TRUTHY) or cfg_enabled
    if not enabled:
        return False

    allowlist: list[str] = []
    if env_skills_raw:
        allowlist = [s.strip() for s in env_skills_raw.split(",") if s.strip()]
    elif cfg_skills:
        allowlist = cfg_skills
    if not allowlist:
        return True
    return skill_name in allowlist


def _extract_verification_items(content: str) -> list[str]:
    """Extract literal `- [ ]` items under `## Verification`."""
    lines = content.splitlines()
    in_verification = False
    items: list[str] = []
    for line in lines:
        if line.startswith("## "):
            in_verification = line.strip().lower() == "## verification"
            continue
        if in_verification:
            m = _CHECKBOX_RE.match(line)
            if m:
                items.append(m.group(1).strip())
    return items


def _parse_frontmatter_steps(frontmatter: Optional[dict[str, Any]]) -> Optional[list[StepDefinition]]:
    if not isinstance(frontmatter, dict):
        return None
    meta = frontmatter.get("metadata")
    hermes = meta.get("hermes") if isinstance(meta, dict) else None
    stepper_cfg = hermes.get("stepper") if isinstance(hermes, dict) else frontmatter.get("stepper")
    if not isinstance(stepper_cfg, dict):
        return None
    raw_steps = stepper_cfg.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        return None
    steps: list[StepDefinition] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw_steps, start=1):
        if not isinstance(item, dict):
            return None
        sid = str(item.get("step_id") or f"step-{idx}").strip()
        title = str(item.get("title") or "").strip()
        body = str(item.get("body") or "").strip()
        chk = item.get("required_checklist") or []
        if not sid or sid in seen_ids or not title or not body or not isinstance(chk, list):
            return None
        seen_ids.add(sid)
        steps.append(StepDefinition(
            step_id=sid,
            title=title,
            body=body,
            required_checklist=tuple(str(c).strip() for c in chk if str(c).strip()),
        ))
    return steps or None


def parse_stepper_steps(
    content: str,
    frontmatter: Optional[dict[str, Any]] = None,
    *,
    skill_name: str = "",
) -> Optional[list[StepDefinition]]:
    """Pure parser (K1): return linear StepDefinitions or None (legacy fallback)."""
    if not isinstance(content, str) or not content.strip():
        return None
    fm_steps = _parse_frontmatter_steps(frontmatter)
    if fm_steps is not None:
        return fm_steps

    matches = list(_STEP_HEADING_RE.finditer(content))
    if len(matches) < 2:
        return None
    # Verify strictly consecutive step numbering (1..N)
    nums = [int(m.group(1)) for m in matches]
    if nums != list(range(1, len(matches) + 1)):
        return None

    h2_positions = [m.start() for m in _H2_HEADING_RE.finditer(content)]
    ver_items = _extract_verification_items(content)
    per_step_checks: dict[str, list[str]] = {f"step-{n}": [] for n in nums}

    if skill_name == "source-driven-development" and ver_items:
        for item in ver_items:
            target = _PILOT_SDD_CHECKLIST_STEP.get(item, f"step-{nums[-1]}")
            per_step_checks[target].append(item)
    elif ver_items:
        # Generic linear skill: attach verification checkboxes to the final step
        per_step_checks[f"step-{nums[-1]}"].extend(ver_items)

    steps: list[StepDefinition] = []
    for idx, m in enumerate(matches):
        start = m.start()
        if idx + 1 < len(matches):
            end = matches[idx + 1].start()
        else:
            later_h2 = [pos for pos in h2_positions if pos > start]
            end = later_h2[0] if later_h2 else len(content)
        sid = f"step-{nums[idx]}"
        title = m.group(2).strip()
        body = content[start:end].strip()
        steps.append(StepDefinition(
            step_id=sid,
            title=title,
            body=body,
            required_checklist=tuple(per_step_checks[sid]),
        ))
    return steps


def render_active_step_content(cursor: StepperCursor) -> str:
    """Render stable host progress header + ONLY the active step slice (K4)."""
    total = len(cursor.steps)
    if cursor.state == "BLOCKED":
        return (
            f"[Skill Stepper: {cursor.skill_name} — BLOCKED]\n\n"
            "Skill content changed on disk since this stepper session started "
            "(content hash mismatch). Re-inspect status before continuing."
        )
    if cursor.state == "DONE" or cursor.active_step is None:
        return (
            f"[Skill Stepper: {cursor.skill_name} — COMPLETE ({total}/{total} steps done)]\n\n"
            f"Completed steps: {', '.join(cursor.done_steps)}"
        )
    step = cursor.active_step
    lines = [
        f"[Skill Stepper: {cursor.skill_name} — Step {cursor.active_index + 1}/{total}: {step.title}]",
        f"Active step_id: `{step.step_id}` | Completed: {len(cursor.done_steps)}/{total}",
        "Complete ONLY this step, then call `skill_stepper_advance` with all required "
        "checklist items true and non-empty `evidence_refs` to unlock the next step.",
        "",
        step.body,
    ]
    if step.required_checklist:
        lines.extend(["", "Required checklist for this step:"])
        for item in step.required_checklist:
            lines.append(f"- [ ] {item}")
    return "\n".join(lines)


def _validate_evidence_ref(ref: str, skill_dir: Optional[Path]) -> Optional[str]:
    """Validate one evidence reference; path-like refs must exist under skill_dir (B2 S5 / B9 P-A5)."""
    cleaned = ref.strip()
    if not cleaned:
        return "evidence_refs contains a blank entry"
    if cleaned.startswith(("http://", "https://")):
        return None
    if skill_dir is None:
        return None
    root = skill_dir.resolve()
    raw_path = Path(cleaned)
    candidate = raw_path.resolve() if raw_path.is_absolute() else (root / raw_path).resolve()
    if candidate != root and root not in candidate.parents:
        return f"evidence path escapes skill directory: {cleaned}"
    if not candidate.exists():
        return f"evidence path does not exist on disk: {cleaned}"
    return None


class SkillStepperStore:
    """Thread-safe in-memory per-session store of active skill steppers (K3)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cursors: dict[tuple[str, str], StepperCursor] = {}

    def _check_disk_hash(self, cursor: StepperCursor, current_content: Optional[str]) -> bool:
        """Return True if hash still matches; set state=BLOCKED and return False on mismatch."""
        observed = current_content
        if observed is None and cursor.skill_dir is not None:
            md_path = cursor.skill_dir / "SKILL.md"
            if md_path.is_file():
                try:
                    observed = md_path.read_text(encoding="utf-8")
                except OSError:
                    observed = None
        if observed is not None and compute_content_hash(observed) != cursor.content_hash:
            cursor.state = "BLOCKED"
            return False
        return cursor.state != "BLOCKED"

    def activate_or_get(
        self,
        session_id: str,
        skill_name: str,
        content: str,
        steps: list[StepDefinition],
        *,
        skill_dir: Optional[Path] = None,
    ) -> tuple[StepperCursor, str]:
        sid = session_id or "default"
        key = (sid, skill_name)
        digest = compute_content_hash(content)
        with self._lock:
            existing = self._cursors.get(key)
            if existing is None:
                cursor = StepperCursor(
                    session_id=sid,
                    skill_name=skill_name,
                    content_hash=digest,
                    steps=tuple(steps),
                    skill_dir=Path(skill_dir) if skill_dir is not None else None,
                )
                self._cursors[key] = cursor
            else:
                cursor = existing
                if cursor.content_hash != digest:
                    cursor.state = "BLOCKED"
            return cursor, render_active_step_content(cursor)

    def status(
        self,
        session_id: str,
        skill_name: str,
        *,
        current_content: Optional[str] = None,
    ) -> dict[str, Any]:
        sid = session_id or "default"
        with self._lock:
            cursor = self._cursors.get((sid, skill_name))
            if cursor is None:
                return {"ok": False, "error": "UNKNOWN_SESSION"}
            self._check_disk_hash(cursor, current_content)
            return {
                "ok": True,
                "skill": cursor.skill_name,
                "state": cursor.state,
                "index": cursor.active_index,
                "total": len(cursor.steps),
                "active": cursor.active_step.step_id if cursor.active_step else None,
                "done": list(cursor.done_steps),
                "content_hash": cursor.content_hash,
            }

    def advance(
        self,
        session_id: str,
        skill_name: str,
        step_id: str,
        checklist: Any,
        evidence_refs: Any,
        *,
        current_content: Optional[str] = None,
    ) -> dict[str, Any]:
        sid = session_id or "default"
        with self._lock:
            cursor = self._cursors.get((sid, skill_name))
            if cursor is None:
                return {"ok": False, "error": "UNKNOWN_SESSION"}
            if not self._check_disk_hash(cursor, current_content):
                return {
                    "ok": False,
                    "state": "BLOCKED",
                    "error": "BLOCKED: skill content hash changed since activation",
                }
            if cursor.state == "DONE" or cursor.active_step is None:
                return {"ok": False, "state": "DONE", "error": "stepper already DONE"}
            active = cursor.active_step
            if step_id != active.step_id:
                return {
                    "ok": False,
                    "state": cursor.state,
                    "error": f"expected active step_id '{active.step_id}', got '{step_id}'",
                }
            if not isinstance(checklist, dict):
                return {"ok": False, "state": cursor.state, "error": "checklist must be a mapping"}
            missing_checks = [
                item for item in active.required_checklist if checklist.get(item) is not True
            ]
            if missing_checks:
                return {
                    "ok": False,
                    "state": cursor.state,
                    "error": f"incomplete required checklist item(s): {', '.join(missing_checks)}",
                }
            if not isinstance(evidence_refs, list) or not evidence_refs:
                return {
                    "ok": False,
                    "state": cursor.state,
                    "error": "evidence_refs must be a non-empty list",
                }
            clean_refs: list[str] = []
            for raw_ref in evidence_refs:
                if not isinstance(raw_ref, str):
                    return {"ok": False, "state": cursor.state, "error": "evidence_refs items must be strings"}
                err = _validate_evidence_ref(raw_ref, cursor.skill_dir)
                if err is not None:
                    return {"ok": False, "state": cursor.state, "error": err}
                clean_refs.append(raw_ref.strip())

            cursor.state = "VERIFYING"
            cursor.done_steps.append(active.step_id)
            cursor.evidence_log[active.step_id] = clean_refs
            cursor.active_index += 1
            if cursor.active_index >= len(cursor.steps):
                cursor.state = "DONE"
                next_step_id = None
            else:
                cursor.state = "ACTIVE"
                next_step_id = cursor.steps[cursor.active_index].step_id
            return {
                "ok": True,
                "skill": cursor.skill_name,
                "state": cursor.state,
                "completed_step": active.step_id,
                "next_step": next_step_id,
                "done": list(cursor.done_steps),
                "content": render_active_step_content(cursor),
            }

    def active_cursors(self, session_id: str) -> list[StepperCursor]:
        sid = session_id or ""
        if not sid:
            return []
        with self._lock:
            return [
                cur for (s, _), cur in self._cursors.items()
                if s == sid and cur.state in ("ACTIVE", "VERIFYING") and cur.active_step is not None
            ]

    def has_active_cursors(self) -> bool:
        """Return True iff at least one cursor across all sessions is still active."""
        with self._lock:
            return any(
                cur.state in ("ACTIVE", "VERIFYING") and cur.active_step is not None
                for cur in self._cursors.values()
            )

    def carry_session(self, old_session_id: str, new_session_id: str) -> None:
        """Migrate stepper cursors from *old_session_id* to *new_session_id* on rotation."""
        old_sid, new_sid = old_session_id or "", new_session_id or ""
        if not old_sid or not new_sid or old_sid == new_sid:
            return
        with self._lock:
            keys = [k for k in self._cursors if k[0] == old_sid]
            for key in keys:
                cur = self._cursors.pop(key)
                cur.session_id = new_sid
                self._cursors[(new_sid, cur.skill_name)] = cur

    def format_for_compaction_injection(self, session_id: str) -> Optional[str]:
        """Render active steppers for post-compaction preservation (K8)."""
        cursors = self.active_cursors(session_id)
        if not cursors:
            return None
        lines = [STEPPER_INJECTION_HEADER]
        for cur in cursors:
            step = cur.active_step
            assert step is not None
            lines.append(
                f"- {cur.skill_name}: step {cur.active_index + 1}/{len(cur.steps)} "
                f"(`{step.step_id}`: {step.title}) | done={len(cur.done_steps)}"
            )
        lines.append(STEPPER_INJECTION_FOOTER)
        return "\n".join(lines)

    def clear_session(self, session_id: str) -> None:
        sid = session_id or ""
        with self._lock:
            for key in [k for k in self._cursors if k[0] == sid]:
                self._cursors.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._cursors.clear()


_GLOBAL_STORE = SkillStepperStore()


def get_stepper_store() -> SkillStepperStore:
    return _GLOBAL_STORE


def is_stepper_tool_available() -> bool:
    """Single source of truth for opt-in stepper tool exposure and schema memo keys."""
    env_flag = (os.environ.get("HERMES_SKILL_STEPPER") or "").strip().lower()
    if env_flag in _TRUTHY:
        return True
    return _GLOBAL_STORE.has_active_cursors()


def reset_stepper_store_for_tests() -> None:
    _GLOBAL_STORE.reset()


def build_stepper_stop_nudge(session_id: Optional[str], attempts: int) -> Optional[str]:
    """Bounded turn-stop nudge (K7) when an active skill stepper is unfinished."""
    if not session_id or attempts >= MAX_STEPPER_STOP_NUDGES:
        return None
    active = _GLOBAL_STORE.active_cursors(session_id)
    if not active:
        return None
    parts = [
        f"{cur.skill_name} (active step `{cur.active_step.step_id}`: {cur.active_step.title}, "
        f"{len(cur.done_steps)}/{len(cur.steps)} done)"
        for cur in active
        if cur.active_step is not None
    ]
    if not parts:
        return None
    return (
        "[Skill Stepper gate] Unfinished procedural skill step(s): "
        + "; ".join(parts)
        + ". Complete the active step and call `skill_stepper_advance` before finishing."
    )
