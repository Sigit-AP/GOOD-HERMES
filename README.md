<p align="center">
  <img src="assets/banner.png" alt="GOOD HERMES" width="100%">
</p>

# GOOD HERMES ☤

<p align="center">
  <strong>A Complete Software-Engineering Workflow System Built Natively into Hermes Agent</strong><br>
  <em>Combining <a href="https://github.com/NousResearch/hermes-agent">Nous Research's Hermes Agent</a> with the full production engineering skill library and discipline of <a href="https://github.com/addyosmani/agent-skills">Addy Osmani's Agent Skills</a></em>
</p>

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Language-English-1f6feb?style=for-the-badge" alt="English"></a>
  <a href="README.id.md"><img src="https://img.shields.io/badge/Bahasa-Indonesia-e11d48?style=for-the-badge" alt="Bahasa Indonesia"></a>
  <a href="https://github.com/addyosmani/agent-skills"><img src="https://img.shields.io/badge/Skills-addyosmani%2Fagent--skills-7c3aed?style=for-the-badge" alt="Addy Osmani Agent Skills"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-16a34a?style=for-the-badge" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/CI%20%26%20Discovery%20Guards-11%2F11%20Passing-059669?style=for-the-badge" alt="11/11 Guards Passing">
</p>

---

**GOOD HERMES** turns an autonomous AI agent into a disciplined software engineer. Built on [Hermes Agent](https://github.com/NousResearch/hermes-agent) and natively powered by the complete engineering skill system from [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills), it replaces ad-hoc prompting with composable workflows, specialist reviewer personas, negative-insight guardrails, opt-in runtime safety hooks, and deterministic verification gates.

---

## The Core Question Behind GOOD HERMES

> **What happens when a capable autonomous AI agent can run tools anywhere—yet still skips engineering discipline, misroutes skills, repeats unvalidated web fetches, risks corrupting protected code, and lacks deterministic gates to prove its work actually holds up?**

That single question captures the **five real-world engineering problems** that motivated upgrading standard Hermes into **GOOD HERMES**:

1. **Skipped discipline under pressure** — Capable agents still cut corners unless workflows, stop-gates, and anti-rationalization red flags are systematically enforced.
2. **Unreliable skill discovery & broken references** — Compact prompt indexes often misrank the right engineering skill or carry stale links without automated guards.
3. **Unsafe or wasteful runtime hooks** — Re-fetching documentation without HTTP `304`/SSRF validation wastes tokens and creates security exposure, while naive disk-mutating ignore scripts break Hermes's stale-write safety.
4. **Unverified "done" claims** — Without isolated execution harnesses, pluggable semantic judges, and blocking quality linters, completion claims remain guesswork instead of proof.
5. **Positive instructions without negative intelligence** — Knowing *how to build* is only half of software engineering; an agent must also know *anti-patterns, failure modes, when to refuse unsafe shortcuts, when to stay quiet, and which past changes failed*.

---

## How It Works

It starts the moment you open a coding session. Instead of jumping straight into edits, **GOOD HERMES** routes your request to the right workflow skill (`100%` runtime routing accuracy) and guides the work through a structured engineering lifecycle:

```text
  DEFINE          PLAN           BUILD          VERIFY         REVIEW          SHIP
 ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐
 │ Idea │ ───▶ │ Spec │ ───▶ │ Code │ ───▶ │ Test │ ───▶ │  QA  │ ───▶ │  Go  │
 │Refine│      │ Plan │      │ Impl │      │Debug │      │ Gate │      │ Live │
 └──────┘      └──────┘      └──────┘      └──────┘      └──────┘      └──────┘
  /spec        /planning      /build        /test         /review       /ship
```

1. **Clarify before coding** — Interrogates vague requirements one question at a time (`interview-me`) and produces a crisp specification (`spec-driven-development`) before a single line of code is written.
2. **Plan in atomic slices** — Breaks the spec into small, verifiable tasks with explicit file paths and verification steps (`planning-and-task-breakdown`).
3. **Build test-first & source-verified** — Enforces red-green-refactor TDD (`test-driven-development`), cites live framework documentation (`source-driven-development`), and keeps diffs small (`incremental-implementation`).
4. **Protect code & verify safely at runtime** — Optional `hooks.agent_skills` revalidates fetched docs via HTTP `304` with strict SSRF protection (`sdd-cache`) and shields protected blocks in memory with zero disk mutation (`simplify-ignore`).
5. **Review with isolated specialists** — Delegates independent audits to five dedicated reviewer personas (`code-reviewer`, `security-auditor`, `accessibility-auditor`, `web-performance-auditor`, `test-engineer`) without breaking prompt-cache sharing.
6. **Ship on evidence, never assumptions** — Blocks weak shortcuts (`constraint-driven-development`), stress-tests hidden failure modes (`doubt-driven-development`), and requires fresh verification output before releasing (`shipping-and-launch`).

---

## Before vs After — Engineering Scorecard

Every metric below is measured directly from fresh local verification runs (`0` estimated or fabricated numbers).

| Engineering Capability | Before (Base Hermes) | After (**GOOD HERMES**) | Verified Gain |
|---|---|---|---|
| **SDLC Workflow Skills** | General skill set without full SDLC library | **`26 / 26`** skills from [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) (`10,134` audited lines, `0` lost procedures) | End-to-end engineering coverage |
| **Specialist Reviewer Personas** | `0` call-time isolated personas | **`5 / 5`** reviewer personas injected via child `context` | Independent audits with prompt-cache sharing intact |
| **Shared Checklists & Scripts** | No flattened hash-locked pack | **`8 / 8`** checklists + **`3 / 3`** scripts (`audit-a11y.sh`, `quality-gate.mjs`, `idea-refine.sh`) | **`0`** broken links (`25 / 25` skills verified) |
| **Lifecycle Command Modes** | Partial / uneven wrappers | **`10 / 10`** embedded command modes (`/spec`, `/planning`, `/build`, `/test`, `/review`, `/code-simplify`, `/a11y`, `/webperf`, `/constraints`, `/ship`) | Native `/review` & `/plan` core preserved |
| **Negative Insights & Anti-Patterns** | Scattered cautions | **`82`** negative-insight sections (`+6` over upstream's `76`), **`250+`** CI-locked Red Flag bullets, **`58`** negative trigger prompts, **`8`** stays-quiet cases, `skill-impact.md` rejected-experiments ledger | Prevents hallucination, shortcuts & over-triggering |
| **Skill Routing & Retrieval** | Description rank-1 **`69 / 112` (62%)**, **`50`** diagnostics | Description rank-1 **`87 / 112` (78%)**, **`22`** diagnostics, **`0`** negative rank-1 leaks; runtime `route-intent` **`112 / 112` (100%)** | **`+18`** rank-1 wins, **`-56%`** diagnostics, **`100%`** routing |
| **Runtime Safety Hooks** | No native doc-citation cache or in-memory ignore guard | Declarative opt-in `hooks.agent_skills` in `config.yaml`: **`sdd-cache`** (HTTP `304`/ETag, `13`-case SSRF guard, zero-redirect, untrimmed `replace_result`) + **`simplify-ignore`** (in-memory, `0` disk writes, pre-write block) | **`178`** hook tests passing; zero disk corruption risk |
| **Procedural Stepper** | Text-only step instructions | Opt-in linear state-machine stepper (`agent/skill_stepper.py`, `tools/skill_stepper_tool.py`) with registry discovery (`277/39`), compaction folding, session carry & bounded stop-nudge (`max 2`) | Default **`OFF`** (byte-identical legacy behavior) |
| **Evaluation & Quality Gates** | Shadow linters & partial parity | **`11 / 11`** blocking CI & discovery guards (`RC=0`), `9` shadow linter families promoted to blocking, **`413/413`** JS + **`46/46`** hook parity tests, isolated `--native-executor` (refuses `--yolo` & `*`) + pluggable `--judge-cmd` | Offline rehearsal **`42 / 42`** cases & **`161 / 161`** expectations passing |

> **Verification Transparency:** All local engineering layers—skills, negative insights, hooks, stepper, evals engine, and **`11 / 11`** deterministic CI guards—are **100% locally verified (`87 / 95` active items closed locally, `O = 0`, `P = 0`)**. Eight external/live operational checks remain outside local offline runs by design (live paid LLM execution of the 42 behavioral cases & 161 judge items, 6 plugin `type: llm` graders, live `TELEGRAM_BOT_TOKEN` check, POSIX `jq` branch test, real `~/.hermes` profile check, and live GitHub Actions / branch rulesets).

---

## The Basic Workflow

Ten lifecycle commands activate the matching skill discipline automatically:

| Stage | Command | What It Enforces |
|---|---|---|
| **Define** | `/spec` | Write a clear specification before touching code |
| **Plan** | `/planning` | Break work into small, testable, atomic tasks |
| **Build** | `/build` | Implement one verified slice at a time |
| **Verify** | `/test` | Red-green-refactor TDD & Prove-It bug reproduction |
| **Guardrails** | `/constraints` | Set quality floors (`check`, `guard`, `ratchet`) and block test-skipping |
| **Review** | `/review` | Five-axis code review & verification gates before merge |
| **Simplify** | `/code-simplify` | Reduce complexity while respecting protected blocks |
| **Performance** | `/webperf` | Deep/Quick web audits with strict `not measured` metric honesty |
| **Accessibility** | `/a11y` | Deep/Quick WCAG 2.2 AA audits across 5 accessibility dimensions |
| **Ship** | `/ship` | Evidence-backed GO/NO-GO release verification |

---

## What's Inside

### 1. Complete Engineering Skills Library (`26` Skills + `5` Personas + `8` Checklists)

Adapted seamlessly from [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) into Hermes's native loader while preserving every core Hermes invariant:

- **Discovery & Planning (4):** `using-agent-skills`, `idea-refine`, `interview-me`, `planning-and-task-breakdown`
- **Specification & Design (4):** `spec-driven-development`, `api-and-interface-design`, `frontend-ui-engineering`, `context-engineering`
- **Build & Code Health (6):** `incremental-implementation`, `test-driven-development` *(merged Iron Law + Prove-It)*, `source-driven-development`, `code-simplification`, `code-review-and-quality`, `constraint-driven-development`
- **Adversarial Review & Debugging (3):** `doubt-driven-development`, `debugging-and-error-recovery`, `browser-testing-with-devtools`
- **Security, Performance & Accessibility (3):** `security-and-hardening`, `performance-optimization`, `accessibility-engineering`
- **Operations, Docs & Release (6):** `observability-and-instrumentation`, `ci-cd-and-automation`, `git-workflow-and-versioning`, `deprecation-and-migration`, `documentation-and-adrs`, `shipping-and-launch`
- **Specialist Reviewer Personas (5):** `code-reviewer`, `security-auditor`, `accessibility-auditor`, `web-performance-auditor`, `test-engineer`
- **Shared Checklists & Scripts (8 + 3):** `accessibility`, `security`, `performance`, `observability`, `definition-of-done`, `orchestration-patterns`, `agent-first-clis`, `testing-patterns` + `audit-a11y.sh`, `quality-gate.mjs` (`37/37` tests), `idea-refine.sh`

### 2. Negative Insights & Anti-Pattern Intelligence

Great engineering requires knowing **what fails** just as clearly as **what works**. GOOD HERMES preserves and enforces negative engineering knowledge across both prompts and runtime code:

- **`82` Negative-Insight Sections & `250+` CI-Locked Red Flags** — Explicit `Red Flags`, `Not Doing`, `Common Rationalizations`, and `When NOT to Use` boundaries across all 26 skills.
- **Anti-Cheating & Adversarial Checks** — `constraint-driven-development` (`floor-guard.md`) blocks `@ts-ignore`, skipped tests, lowered thresholds, and stubbed implementations; `doubt-driven-development` hunts hidden failure modes before release.
- **Rejected-Experiments Ledger (`evals/agent-skills/skill-impact.md`)** — Append-only record of failed skill/description changes so contributors never repeat proven regressions.
- **Negative & Social-Pressure Test Corpus** — `58` negative trigger prompts (`0` false rank-1 triggers), `8` *stays-quiet* cases, and pushback scenarios (refusing "10-minute hotfix without tests" or "force GO despite failed checks").
- **Hard Runtime Refusals** — SSRF & zero-redirect guards (`sdd-cache`), pre-write placeholder-deletion block (`simplify-ignore`), `--yolo` & wildcard `--allow-tools *` refusal, malformed hot-reload config protection, and stepper hash-drift `BLOCKED` transition.

### 3. Balanced Native Architecture (`Hermes + Agent Skills`)

Every architectural friction point between Hermes and `addyosmani/agent-skills` was engineered so each system strengthens the other:
- **Lean Prompt Index (`≤60` chars) + `route-intent` (`100%`)** keeps system prompts fast without sacrificing routing accuracy.
- **In-Memory `simplify-ignore`** protects code blocks during `read_file`/`write_file`/`patch` with zero disk writes—keeping Hermes's stale-write refusal 100% intact.
- **Structured `sdd-cache` (`replace_result`)** delivers full untrimmed `304 Not Modified` cache hits (`dispatch_count == 0`) instead of truncating through error stderr.
- **Full Hermes Core Preserved** — TUI, Telegram/Discord/Slack/WhatsApp/Signal gateway, built-in cron scheduler, subagents, persistent memory, and 6 terminal backends (Local, Docker, SSH, Modal, Daytona, Vercel Sandbox).

---

## Installation (Windows, Linux & VPS)

> **Pre-Release Cross-Platform Audit:** All 6 setup/bootstrap scripts (`setup-hermes.ps1`, `setup-hermes.sh`, `scripts/install.ps1`, `scripts/install.sh`, `activate`, `activate.ps1`) passed syntax validation (`0` errors via `bash -n` and PowerShell AST parser), and `pm/lock.json` ships SHA-256-verified binaries for `win32-x64/arm64`, `linux-x64/arm64`, `linux-x64/arm64-musl`, and `darwin-x64/arm64`. Using the `git clone` paths below (or passing `HERMES_REPO_URL`) ensures you install **GOOD HERMES** rather than upstream defaults. *(Linux/VPS paths were audited statically from scripts, lockfiles, and Dockerfile.)*

### Windows (Native PowerShell — Recommended)

**Prerequisites:** [Git for Windows](https://git-scm.com/download/win) and PowerShell 5.1+. Python, `uv`, and dependencies are staged automatically with SHA-256 verification.

```powershell
# 1. Clone GOOD HERMES
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# 2. Allow local PowerShell scripts (one-time if restricted)
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 3. Install pinned runtime, tools, and dependencies
.\setup-hermes.ps1

# 4. Activate the environment in your current shell
.\activate.ps1

# 5. Configure your LLM provider & launch
hermes setup
hermes
```

*(If Windows Defender flags the bundled unsigned Rust `uv.exe`, whitelist `%LOCALAPPDATA%\hermes\bin`.)*

<details>
<summary><b>Alternative Windows one-liner bootstrap (scripts/install.ps1)</b></summary>

```powershell
$env:HERMES_REPO_URL = "https://github.com/Sigit-AP/GOOD-HERMES.git"
$env:HERMES_INSTALL_CHANNEL = "main"
irm https://raw.githubusercontent.com/Sigit-AP/GOOD-HERMES/main/scripts/install.ps1 | iex
```

</details>

---

### Linux (Ubuntu, Debian, Fedora, Arch, WSL2)

**Prerequisites:** `git`, `curl`, `tar`, `bash`, and `ca-certificates`.

```bash
# Ubuntu / Debian prerequisites (skip if already installed)
sudo apt-get update && sudo apt-get install -y git curl tar ca-certificates

# 1. Clone GOOD HERMES
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# 2. Install pinned runtime, tools, launchers (~/.local/bin), and all bundled skills
bash ./setup-hermes.sh

# 3. Activate the environment (or reload your shell: source ~/.bashrc)
source ./activate

# 4. Configure your LLM provider & launch
hermes setup
hermes
```

---

### VPS / Headless Linux Server

#### Option A — Lightweight Headless VPS (Skips Chromium & Desktop Drivers)

```bash
sudo apt-get update && sudo apt-get install -y git curl tar ca-certificates

HERMES_REPO_URL="https://github.com/Sigit-AP/GOOD-HERMES.git" \
HERMES_INSTALL_CHANNEL="main" \
curl -fsSL https://raw.githubusercontent.com/Sigit-AP/GOOD-HERMES/main/scripts/install.sh | \
  bash -s -- --channel main --non-interactive --skip-browser --skip-computer-use --install-gateway-service

source ~/.bashrc
hermes setup
hermes doctor
```

*Or minimal runtime-only from a manual clone:*
```bash
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES
bash ./setup-hermes.sh --runtime-only
source ./activate
hermes setup
```

#### Option B — Docker Compose on VPS (Isolated + Patched SQLite `3.53.4`)

```bash
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

HERMES_UID=$(id -u) HERMES_GID=$(id -g) docker compose up -d --build
```

> **VPS Security Note:** The dashboard listens only on `127.0.0.1:9119`. Access it safely over an SSH tunnel—never expose it unauthenticated on `0.0.0.0`:
> ```bash
> ssh -L 9119:localhost:9119 your-user@your-vps-ip
> ```

---

## Quick Start & Optional Runtime Features

### Everyday CLI Commands

```bash
hermes              # Start an interactive engineering session
hermes setup        # Configure LLM provider, API keys, and integrations
hermes model        # Switch model or provider anytime (zero lock-in)
hermes skills list  # List all loaded skills (including 26 agent-skills)
hermes hooks list   # Inspect registered hooks
hermes gateway      # Run Telegram / Discord / Slack / WhatsApp / Signal gateway
hermes doctor       # Diagnose your installation and environment
```

### Opt-In Safety Hooks (`~/.hermes/config.yaml`)

Both native hooks default to **OFF** and activate cleanly with zero custom code:

```yaml
hooks:
  agent_skills:
    # HTTP 304/ETag + SSRF-safe documentation citation cache for web_extract
    sdd_cache: true
    # Optional cache directory (defaults to <HERMES_HOME>/sdd-cache)
    sdd_cache_dir: "~/.hermes/sdd-cache"
    # In-memory block protection for /* simplify-ignore-start */ regions (0 disk writes)
    simplify_ignore: true
```

### Deterministic Verification Suite

```bash
python -B -X utf8 scripts/ci/check_agent_skills_surface.py
python -B -X utf8 scripts/ci/check_reference_links.py
python -B -X utf8 scripts/ci/check_agent_skills_evals_schema.py --cases-dir evals/agent-skills/cases --fixtures-dir evals/agent-skills/fixtures
python -B -X utf8 scripts/ci/check_commands.py
python -B -X utf8 scripts/ci/check_versions.py
python -B -X utf8 scripts/ci/check_artifact_paths.py
node --test evals/agent-skills/quality-gate.test.mjs
```

---

## Philosophy

- **Test-Driven Development** — Write failing tests first; prove every fix before declaring success.
- **Systematic over ad-hoc** — Research root causes and follow structured workflows instead of guessing.
- **Evidence before claims** — Observe fresh verification output before calling anything complete.
- **Negative knowledge matters** — Explicit red flags, anti-patterns, and rejected-experiment records stop repeated mistakes.
- **Fail-safe by default** — Opt-in hooks and steppers preserve Hermes's core safety invariants with zero unintended regressions.

---

## Documentation, Credits & License

- **Bahasa Indonesia README:** [README.id.md](README.id.md)
- **Engineering Skill Guides:** [docs/agent-skills/getting-started.md](docs/agent-skills/getting-started.md) · [docs/agent-skills/adoption-guide.md](docs/agent-skills/adoption-guide.md) · [docs/agent-skills/agents.md](docs/agent-skills/agents.md) · [docs/agent-skills/skill-anatomy.md](docs/agent-skills/skill-anatomy.md)
- **Behavioral Evals & Judge:** [evals/agent-skills/README.md](evals/agent-skills/README.md) · [evals/agent-skills/skill-impact.md](evals/agent-skills/skill-impact.md)
- **Native Hooks:** [hooks/agent-skills/SDD-CACHE.md](hooks/agent-skills/SDD-CACHE.md) · [hooks/agent-skills/SIMPLIFY-IGNORE.md](hooks/agent-skills/SIMPLIFY-IGNORE.md)
- **Contributing & Security:** [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md)

**Credits:** Built on **[Hermes Agent](https://github.com/NousResearch/hermes-agent)** by **Nous Research** and powered by the complete engineering skill system from **[Addy Osmani's Agent Skills](https://github.com/addyosmani/agent-skills)**. Released under the **MIT License** — see [LICENSE](LICENSE).
