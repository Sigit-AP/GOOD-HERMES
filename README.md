<p align="center">
  <img src="assets/banner.png" alt="GOOD HERMES" width="100%">
</p>

# GOOD HERMES ☤

<p align="center">
  <strong>Disciplined, Verified, Self-Improving AI Engineering Agent</strong><br>
  <em>Hermes Agent upgraded with 1:1 positive + negative software engineering intelligence from Agent Skills</em>
</p>

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Language-English-1f6feb?style=for-the-badge" alt="English"></a>
  <a href="README.id.md"><img src="https://img.shields.io/badge/Bahasa-Indonesia-e11d48?style=for-the-badge" alt="Bahasa Indonesia"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-16a34a?style=for-the-badge" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/CI%20%26%20Discovery%20Guards-11%2F11%20Passing-059669?style=for-the-badge" alt="11/11 Guards Passing">
</p>

---

## Why Re-Engineer Hermes into GOOD HERMES?

> **What happens when a capable autonomous AI agent can run tools anywhere—yet still skips engineering discipline, misroutes skills, repeats unvalidated web fetches, risks corrupting protected code, and lacks deterministic gates to prove its work actually holds up?**

That single question captures the **five core failure modes** that motivated building **GOOD HERMES** on top of [Nous Research's Hermes Agent](https://github.com/NousResearch/hermes-agent):

1. **Skipped procedures & hidden shortcuts** — Capable agents still cut corners under pressure unless procedures, stop-gates, and anti-rationalization red flags are enforced.
2. **Weak skill discovery & broken references** — Compact prompt indexes often misrank the right workflow skill or point to stale paths without automated verification.
3. **Unsafe or redundant runtime hooks** — Fetching docs without HTTP `304`/SSRF checks wastes tokens and opens security risks, while naive disk-mutating ignore hooks break Hermes's stale-write refusal.
4. **Missing deterministic verification gates** — Without isolated execution harnesses, pluggable semantic judges, and blocking linters, "done" becomes an unverified claim instead of measured evidence.
5. **Positive-only guidance without negative insights** — An engineering agent needs more than "how to build"; it must also know *anti-patterns, failure modes, when to refuse, when to stay quiet, and which past experiments failed*.

**GOOD HERMES** solves all five by integrating **100% of the positive engineering workflows and negative engineering insights** from the `agent-skills` framework into Hermes's native architecture—without breaking Hermes's core strengths (multi-platform gateway, prompt-cache sharing, stale-write safety, native `/review` & `/plan`, and hash-verified `pm` runtime).

---

## Before vs After — Engineering Assessment (`1:1` Integration)

Every figure below comes directly from fresh local verification runs (`0` invented benchmarks).

| Engineering Dimension | Before (Base Hermes) | After (**GOOD HERMES**) | Measurable Impact |
|---|---|---|---|
| **SDLC Workflow Skills** | General skills without full structured SDLC pack | **`26 / 26`** engineering skills (`10,134` audited lines, `0` lost procedures) | Full lifecycle: discovery → spec → TDD → security → ship |
| **Specialist Reviewer Personas** | `0` call-time isolated personas | **`5 / 5`** personas (`code-reviewer`, `security`, `a11y`, `webperf`, `test-engineer`) | Injected via child `context` (preserves prompt-cache sharing) |
| **Checklists & Skill Scripts** | Unlinked / no flattened hash-locked pack | **`8 / 8`** shared checklists + **`3 / 3`** scripts (`audit-a11y.sh`, `quality-gate.mjs`, `idea-refine.sh`) | **`0`** broken reference links (`25/25` skills verified) |
| **Embedded Command Modes** | Partial/inconsistent wrappers | **`10 / 10`** command modes (`/planning`, `/spec`, `/build`, `/ship`, `/review`, `/code-simplify`, `/test`, `/a11y`, `/webperf`, `/constraints`) | Native `/review` & `/plan` preserved intact |
| **Negative Insights & Anti-Patterns** | Scattered cautions | **`82`** negative-insight sections (`+6` over upstream's `76`), **`250+`** CI-locked Red Flag bullets, **`58`** negative trigger prompts, **`8`** stays-quiet cases, `skill-impact.md` rejected ledger | Agent knows what to avoid, when to push back, and when to stay silent |
| **Skill Routing & Retrieval** | Description rank-1 **`69 / 112` (62%)**, **`50`** diagnostics | Description rank-1 **`87 / 112` (78%)**, **`22`** diagnostics, **`0`** negative rank-1 leaks; runtime `route-intent` **`112 / 112` (100%)** | **`+18` rank-1 wins**, **`-56%` diagnostics**, **`100%`** runtime routing |
| **Runtime Safety Hooks** | No native citation cache or in-memory code guard | Opt-in `hooks.agent_skills` in `config.yaml`: **`sdd-cache`** (HTTP `304`/ETag, `13`-case SSRF guard, zero-redirect, untrimmed `replace_result`) + **`simplify-ignore`** (in-memory, `0` disk mutations, pre-write deletion block) | **`178`** hook tests passing; zero disk corruption risk |
| **Procedural Stepper** | Text-only step guidance | Opt-in linear stepper (`agent/skill_stepper.py`, `tools/skill_stepper_tool.py`) with registry discovery (`277/39`), compaction folding & session carry, bounded stop-nudge (`max 2`) | Default **`OFF`** (byte-identical legacy behavior when disabled) |
| **Automated Quality & Eval Gates** | Shadow linters & partial script coverage | **`11 / 11`** blocking CI & discovery guards (`RC=0`), `9` shadow linter families promoted to blocking, **`413/413`** JS + **`46/46`** hook parity tests, isolated `--native-executor` (refuses `--yolo` & `*` wildcards) + pluggable `--judge-cmd` | Offline rehearsal **`42/42`** behavioral cases & **`161/161`** expectations passing |

### Honest Scope & Verification Transparency

GOOD HERMES follows a strict **evidence-before-claims** engineering standard:
- **Local Engineering Parity (Code, Skills, Negative Insights, Hooks, Stepper, Evals Engine, CI Guards):** **100% Verified (`87 / 95` active GAS items closed locally, `O = 0`, `P = 0`; `11 / 11` guards `RC = 0`)**.
- **External / Live Operational Checks (`8` items remaining by design):** Live paid LLM execution of the 42 behavioral cases & 161 semantic judge items, 6 plugin `type: llm` graders, live Telegram bot token menu check, POSIX `jq` shell branch test, live `~/.hermes` user-profile check, and live GitHub Actions / branch rulesets. All local harnesses and operator runbooks are ready to execute once credentials/infrastructure are supplied.

---

## Core Architecture — Balanced Integration (`Hermes + Agent Skills`)

Rather than copying an external framework blindly, GOOD HERMES resolves **10 architectural conflicts** so Hermes and Agent Skills reinforce each other:

1. **TDD Merge (`test-driven-development`)** — Preserves Hermes's Iron Law at the top and integrates Prove-It bug reproduction, Test Pyramid, Beyonce Rule, and `/test` entry below.
2. **Hybrid Indexing (`≤60`-char Index + `route-intent`)** — Keeps system prompts lean while achieving **`112/112` (100%)** runtime routing accuracy and **`87/112` (78%)** description rank-1 retrieval.
3. **Flattened References + CI Hash Lock** — Adapts shared checklists into Hermes's non-recursive 4-subdir loader with automated link & hash integrity checks.
4. **Call-Time Personas in Child `context`** — Delegates to specialist reviewers without mutating child system prompts, keeping sibling prompt-cache sharing intact.
5. **Core `/review` & `/plan` Protected** — Enhances Hermes's native review engine with 5-axis verification gates while exposing the framework workflow cleanly via `/planning`.
6. **In-Memory `simplify-ignore`** — Masks protected code blocks in memory during `read_file` and blocks accidental placeholder deletion before `write_file`/`patch`—leaving files on disk untouched so stale-write refusal stays 100% intact.
7. **Structured `sdd-cache` Delivery** — Uses an untrimmed `replace_result` channel (`dispatch_count == 0`) for verified `304 Not Modified` cache hits instead of truncating output through stderr errors.
8. **Opt-In Declarative Hooks (`hooks.agent_skills`)** — Zero-code activation in `config.yaml`, safe under hot-reload and `HERMES_SAFE_MODE=1`.
9. **Opt-In Linear Procedural Stepper** — Tracks step state `(task_id, skill_name, content_hash)` across conversation compaction and session rotation, blocking automatically on hash drift.
10. **Hermes Multi-Platform Core Unchanged** — Full TUI, Telegram/Discord/Slack/WhatsApp/Signal gateway, built-in cron scheduler, subagents, persistent memory, and 6 terminal backends (Local, Docker, SSH, Modal, Daytona, Vercel Sandbox).

---

## Pre-Release Installation Audit (Windows, Linux & VPS)

Before publishing this repository, all installation and packaging files (`setup-hermes.ps1`, `setup-hermes.sh`, `scripts/install.ps1`, `scripts/install.sh`, `activate`, `activate.ps1`, `pm/lock.json`, `pyproject.toml`, `Dockerfile`, `docker-compose.yml`) were reviewed for cross-platform errors:

- **Syntax & Lockfile Integrity:** All **6** shell/PowerShell setup & activation scripts parsed with **`0` syntax errors** (`bash -n` and PowerShell AST parser). `pm/lock.json` provides SHA-256-verified `uv`, `python`, `node`, `pnpm`, `ripgrep`, `ffmpeg`, and `git` across `win32-x64`, `win32-arm64`, `linux-x64`, `linux-arm64`, `linux-x64-musl`, `linux-arm64-musl`, `darwin-x64`, and `darwin-arm64`.
- **Key Pitfalls Identified & Resolved in the Install Paths Below:**
  1. **Fork Repo URL (`HERMES_REPO_URL`):** `scripts/install.sh` and `scripts/install.ps1` default to upstream `NousResearch/hermes-agent` unless `HERMES_REPO_URL` is set—using `git clone https://github.com/Sigit-AP/GOOD-HERMES.git` + `setup-hermes.*` (or passing `HERMES_REPO_URL` + `main` channel) guarantees you install **GOOD HERMES**, not upstream.
  2. **Headless VPS Weight:** On a VPS without a desktop/GUI, skip heavy browser & desktop drivers (`--non-interactive --skip-browser --skip-computer-use` or `--runtime-only`) or use Docker Compose (which ships a patched SQLite `3.53.4` fixing Debian Trixie's WAL-reset bug).
  3. **Windows Notes:** If PowerShell blocks local scripts, allow them for your user (`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`). If Windows Defender flags the bundled Rust `uv.exe`, whitelist `%LOCALAPPDATA%\hermes\bin`.

*(Honesty note: Linux and VPS paths were verified via static script/lockfile/Dockerfile audit on Windows rather than executed on a remote Linux server.)*

---

## Installation Guide

### 1. Windows (Native PowerShell — Recommended)

**Prerequisites:** [Git for Windows](https://git-scm.com/download/win) and PowerShell 5.1+. Python, `uv`, and dependencies are staged automatically with SHA-256 verification.

```powershell
# 1. Clone GOOD HERMES
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# 2. If local scripts are blocked by PowerShell policy (one-time)
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 3. Install pinned runtime, tools, and dependencies
.\setup-hermes.ps1

# 4. Activate the environment in your current shell
.\activate.ps1

# 5. Configure your LLM provider & API key, then launch
hermes setup
hermes
```

> **Alternative Windows Bootstrap (via `scripts/install.ps1`):**
> ```powershell
> $env:HERMES_REPO_URL = "https://github.com/Sigit-AP/GOOD-HERMES.git"
> $env:HERMES_INSTALL_CHANNEL = "main"
> irm https://raw.githubusercontent.com/Sigit-AP/GOOD-HERMES/main/scripts/install.ps1 | iex
> ```

---

### 2. Linux (Ubuntu, Debian, Fedora, Arch, WSL2)

**Prerequisites:** `git`, `curl`, `tar`, `bash`, and `ca-certificates`.

```bash
# Ubuntu / Debian prerequisites (skip if already installed)
sudo apt-get update && sudo apt-get install -y git curl tar ca-certificates

# 1. Clone GOOD HERMES
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# 2. Install pinned runtime, tools, launchers (~/.local/bin), and bundled skills
bash ./setup-hermes.sh

# 3. Activate the environment (or reload your shell: source ~/.bashrc)
source ./activate

# 4. Configure your LLM provider & launch
hermes setup
hermes
```

---

### 3. VPS / Headless Linux Server

#### Option A — Direct Lightweight VPS Install (No Desktop / No Chromium Overhead)

```bash
sudo apt-get update && sudo apt-get install -y git curl tar ca-certificates

# Direct bootstrap targeting GOOD HERMES (skips Chromium & computer-use driver)
HERMES_REPO_URL="https://github.com/Sigit-AP/GOOD-HERMES.git" \
HERMES_INSTALL_CHANNEL="main" \
curl -fsSL https://raw.githubusercontent.com/Sigit-AP/GOOD-HERMES/main/scripts/install.sh | \
  bash -s -- --channel main --non-interactive --skip-browser --skip-computer-use --install-gateway-service

source ~/.bashrc
hermes setup
hermes doctor
```

*Or from a manual clone (minimal runtime-only footprint):*
```bash
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES
bash ./setup-hermes.sh --runtime-only
source ./activate
hermes setup
```

#### Option B — Docker Compose on VPS (Isolated & Production-Ready)

```bash
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# Build and start gateway + localhost-only dashboard (maps host UID/GID cleanly)
HERMES_UID=$(id -u) HERMES_GID=$(id -g) docker compose up -d --build
```

> **VPS Security Note:** The dashboard binds strictly to `127.0.0.1:9119`. Access it safely from your laptop using an SSH tunnel—never expose it unauthenticated on `0.0.0.0`:
> ```bash
> ssh -L 9119:localhost:9119 your-user@your-vps-ip
> ```

---

## Quick Start & Enabling GOOD HERMES Features

### Essential CLI Commands

```bash
hermes              # Start interactive AI engineering session
hermes setup        # Configure LLM provider, API keys, and integrations
hermes model        # Switch LLM provider or model anytime (zero lock-in)
hermes skills list  # Inspect all loaded skills (including 26 agent-skills)
hermes hooks list   # Inspect active hooks
hermes gateway      # Run Telegram / Discord / Slack / WhatsApp / Signal gateway
hermes doctor       # Run full environment diagnostics
```

### Opt-In Native Hooks (`~/.hermes/config.yaml`)

Both safety hooks are **opt-in (OFF by default)** and require zero custom code to enable:

```yaml
hooks:
  agent_skills:
    # HTTP 304/ETag + SSRF-safe documentation citation cache for web_extract
    sdd_cache: true
    # Optional custom cache path (defaults to <HERMES_HOME>/sdd-cache)
    sdd_cache_dir: "~/.hermes/sdd-cache"
    # In-memory block protection for /* simplify-ignore-start */ regions (0 disk mutation)
    simplify_ignore: true
```

See [hooks/agent-skills/SDD-CACHE.md](hooks/agent-skills/SDD-CACHE.md) and [hooks/agent-skills/SIMPLIFY-IGNORE.md](hooks/agent-skills/SIMPLIFY-IGNORE.md) for full contracts.

### Running Deterministic Quality & Parity Guards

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

## Documentation Map

- **Indonesian README:** [README.id.md](README.id.md)
- **Agent Skills Guides:** [docs/agent-skills/getting-started.md](docs/agent-skills/getting-started.md) · [docs/agent-skills/adoption-guide.md](docs/agent-skills/adoption-guide.md) · [docs/agent-skills/agents.md](docs/agent-skills/agents.md) · [docs/agent-skills/skill-anatomy.md](docs/agent-skills/skill-anatomy.md)
- **Behavioral Evals & Semantic Judge:** [evals/agent-skills/README.md](evals/agent-skills/README.md) · [evals/agent-skills/skill-impact.md](evals/agent-skills/skill-impact.md)
- **Native Hooks:** [hooks/agent-skills/SDD-CACHE.md](hooks/agent-skills/SDD-CACHE.md) · [hooks/agent-skills/SIMPLIFY-IGNORE.md](hooks/agent-skills/SIMPLIFY-IGNORE.md)
- **Contributing & Security:** [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md)

---

## Credits & License

Built on top of **[Hermes Agent](https://github.com/NousResearch/hermes-agent)** by **Nous Research** and enhanced with `1:1` positive & negative software engineering practices from **Agent Skills**. Released under the **MIT License** — see [LICENSE](LICENSE).
