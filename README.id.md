<p align="center">
  <img src="assets/banner.png" alt="GOOD HERMES" width="100%">
</p>

# GOOD HERMES ☤

<p align="center">
  <strong>Sistem Alur Kerja Rekayasa Perangkat Lunak Lengkap yang Terintegrasi Natif di Hermes Agent</strong><br>
  <em>Memadukan <a href="https://github.com/NousResearch/hermes-agent">Hermes Agent dari Nous Research</a> dengan pustaka skill dan disiplin rekayasa produksi dari <a href="https://github.com/addyosmani/agent-skills">Agent Skills milik Addy Osmani</a></em>
</p>

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Language-English-1f6feb?style=for-the-badge" alt="English"></a>
  <a href="README.id.md"><img src="https://img.shields.io/badge/Bahasa-Indonesia-e11d48?style=for-the-badge" alt="Bahasa Indonesia"></a>
  <a href="https://github.com/addyosmani/agent-skills"><img src="https://img.shields.io/badge/Skills-addyosmani%2Fagent--skills-7c3aed?style=for-the-badge" alt="Addy Osmani Agent Skills"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/Lisensi-MIT-16a34a?style=for-the-badge" alt="Lisensi: MIT"></a>
  <img src="https://img.shields.io/badge/Guard%20CI%20%26%20Discovery-11%2F11%20Lulus-059669?style=for-the-badge" alt="11/11 Guard Lulus">
</p>

---

**GOOD HERMES** mengubah AI agent otonom menjadi software engineer yang disiplin dan terukur. Dibangun di atas [Hermes Agent](https://github.com/NousResearch/hermes-agent) dan diperkuat secara natif oleh sistem skill rekayasa lengkap dari [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills), GOOD HERMES menggantikan kebiasaan *prompting* serampangan dengan alur kerja terstruktur, persona reviewer spesialis, guardrail wawasan negatif, hook keamanan runtime opt-in, serta gerbang verifikasi deterministik.

---

## Pertanyaan Mendasar di Balik GOOD HERMES

> **Apa jadinya jika sebuah AI agent otonom mampu menjalankan berbagai tool di mana saja, tetapi masih bisa melewatkan disiplin rekayasa, salah memilih skill, mengulang pengambilan dokumen tanpa validasi, berisiko merusak kode yang dilindungi, dan belum memiliki gerbang verifikasi deterministik untuk membuktikan hasilnya benar-benar aman?**

Satu pertanyaan tersebut merangkum **lima masalah nyata rekayasa perangkat lunak** yang melatarbelakangi penyempurnaan Hermes standar menjadi **GOOD HERMES**:

1. **Disiplin mudah terlewat di bawah tekanan** — Agent yang cerdas sekalipun tetap rawan memotong langkah jika alur kerja, stop-gate, dan daftar *red flags* anti-rasionalisasi tidak ditegakkan secara sistematis.
2. **Pemilihan skill kurang stabil & tautan referensi rawan rusak** — Indeks prompt yang ringkas sering salah meranking skill yang tepat atau menyimpan tautan usang tanpa penjaga otomatis.
3. **Hook runtime belum aman atau boros** — Mengambil dokumen web berulang tanpa validasi HTTP `304`/SSRF memboroskan token sekaligus membuka celah keamanan, sedangkan skrip proteksi yang mengubah file langsung di disk merusak pengaman *stale-write refusal* milik Hermes.
4. **Klaim "selesai" tanpa bukti terukur** — Tanpa harness eksekusi terisolasi, *semantic judge* yang dapat dicolokkan (*pluggable*), dan linter pemblokir, status selesai hanya bergantung pada asumsi.
5. **Ilmu positif tanpa wawasan negatif** — Mengetahui *cara membangun* barulah separuh dari rekayasa perangkat lunak; agent juga wajib memahami *anti-pattern, pola kegagalan, kapan harus menolak jalan pintas berbahaya, kapan harus diam, dan eksperimen mana yang pernah gagal*.

---

## Cara Kerjanya

Begitu Anda membuka sesi coding, **GOOD HERMES** tidak langsung menulis kode secara terburu-buru. Ia merutekan permintaan Anda ke skill yang tepat (akurasi routing runtime `100%`) dan mengawal pekerjaan melewati siklus rekayasa terstruktur:

```text
  DEFINE          PLAN           BUILD          VERIFY         REVIEW          SHIP
 ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐
 │ Idea │ ───▶ │ Spec │ ───▶ │ Code │ ───▶ │ Test │ ───▶ │  QA  │ ───▶ │  Go  │
 │Refine│      │ Plan │      │ Impl │      │Debug │      │ Gate │      │ Live │
 └──────┘      └──────┘      └──────┘      └──────┘      └──────┘      └──────┘
  /spec        /planning      /build        /test         /review       /ship
```

1. **Perjelas sebelum menulis kode** — Menggali kebutuhan yang masih samar satu pertanyaan demi satu pertanyaan (`interview-me`) lalu menyusun spesifikasi yang tajam (`spec-driven-development`) sebelum baris kode pertama ditulis.
2. **Rencanakan dalam potongan kecil (atomik)** — Memecah spesifikasi menjadi tugas-tugas kecil yang mudah diuji beserta lokasi file dan kriteria verifikasi yang jelas (`planning-and-task-breakdown`).
3. **Bangun dengan tes lebih dulu & rujukan resmi** — Menegakkan siklus *red-green-refactor* TDD (`test-driven-development`), merujuk dokumentasi framework terbaru (`source-driven-development`), dan menjaga perubahan tetap fokus (`incremental-implementation`).
4. **Lindungi kode & validasi aman di runtime** — Fitur opt-in `hooks.agent_skills` memvalidasi ulang dokumen via HTTP `304` dengan proteksi SSRF ketat (`sdd-cache`) serta menjaga blok kode terlindungi di memori tanpa pernah mengubah file di disk (`simplify-ignore`).
5. **Tinjau dengan spesialis terisolasi** — Mendelegasikan audit independen ke lima persona reviewer (`code-reviewer`, `security-auditor`, `accessibility-auditor`, `web-performance-auditor`, `test-engineer`) tanpa memecah *prompt-cache sharing*.
6. **Rilis berdasarkan bukti, bukan asumsi** — Memblokir jalan pintas berbahaya (`constraint-driven-development`), menguji celah kegagalan tersembunyi secara adversarial (`doubt-driven-development`), dan mewajibkan bukti verifikasi segar sebelum rilis (`shipping-and-launch`).

---

## Penilaian Sebelum vs Sesudah — Skor Rekayasa Terukur

Seluruh angka berikut diambil langsung dari pengujian lokal segar (bukan estimasi atau angka rekaan).

| Kapabilitas Rekayasa | Sebelum (Hermes Dasar) | Sesudah (**GOOD HERMES**) | Peningkatan Terverifikasi |
|---|---|---|---|
| **Pustaka Skill SDLC** | Kumpulan skill umum tanpa paket SDLC menyeluruh | **`26 / 26`** skill dari [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) (`10.134` baris teraudit, `0` prosedur hilang) | Cakupan penuh siklus hidup perangkat lunak |
| **Persona Reviewer Spesialis** | `0` persona terisolasi saat delegasi | **`5 / 5`** persona reviewer disuntikkan lewat `context` subagent | Audit independen sambil menjaga *prompt-cache* |
| **Checklist & Skrip Bersama** | Belum diratakan & belum dikunci hash | **`8 / 8`** checklist + **`3 / 3`** skrip (`audit-a11y.sh`, `quality-gate.mjs`, `idea-refine.sh`) | **`0`** tautan rusak (`25 / 25` skill terverifikasi) |
| **Mode Perintah Siklus Hidup** | Wrapper perintah parsial / belum seragam | **`10 / 10`** mode perintah tertanam (`/spec`, `/planning`, `/build`, `/test`, `/review`, `/code-simplify`, `/a11y`, `/webperf`, `/constraints`, `/ship`) | Perintah inti `/review` & `/plan` tetap utuh |
| **Wawasan Negatif & Anti-Pattern** | Peringatan tersebar & tidak terkunci | **`82`** seksi wawasan negatif (`+6` lebih kaya dari `76` di sumber), **`250+`** bullet *Red Flags* terkunci CI, **`58`** prompt negatif, **`8`** kasus *stays-quiet*, ledger eksperimen gagal `skill-impact.md` | Mencegah halusinasi, jalan pintas & salah picu |
| **Akurasi Routing & Pencarian Skill** | Deskripsi rank-1 **`69 / 112` (62%)**, **`50`** diagnostik | Deskripsi rank-1 **`87 / 112` (78%)**, **`22`** diagnostik, **`0`** kebocoran negatif; runtime `route-intent` **`112 / 112` (100%)** | **`+18`** kenaikan rank-1, **`-56%`** diagnostik, **`100%`** routing |
| **Hook Keamanan Runtime** | Belum ada cache sitasi natif / proteksi memori | Opt-in deklaratif `hooks.agent_skills` di `config.yaml`: **`sdd-cache`** (HTTP `304`/ETag, guard SSRF `13` kasus, nol redirect, `replace_result` penuh) + **`simplify-ignore`** (*in-memory*, `0` mutasi disk, blokir pra-tulis) | **`178`** tes hook lulus; nol risiko file rusak di disk |
| **Procedural Stepper** | Panduan langkah hanya berupa teks | Stepper *state-machine* linier opt-in (`agent/skill_stepper.py`, `tools/skill_stepper_tool.py`) dengan discovery registry (`277/39`), compaction, rotasi sesi & stop-nudge berbatas (`maks 2`) | Default **`OFF`** (perilaku lama identik byte-per-byte) |
| **Gerbang Evaluasi & Kualitas** | Linter masih shadow & cakupan parsial | **`11 / 11`** guard CI & discovery pemblokir (`RC=0`), `9` famili shadow linter menjadi blocking, **`413/413`** tes JS + **`46/46`** tes hook, `--native-executor` terisolasi (menolak `--yolo` & `*`) + `--judge-cmd` pluggable | Gladi offline **`42 / 42`** kasus & **`161 / 161`** ekspektasi lulus |

> **Transparansi Verifikasi:** Seluruh lapisan rekayasa lokal—skill, wawasan negatif, hook, stepper, mesin evaluasi, dan **`11 / 11`** guard CI deterministik—**100% terverifikasi lokal (`87 / 95` item aktif lokal tertutup, `O = 0`, `P = 0`)**. Delapan pemeriksaan operasional eksternal/live tetap berada di luar pengujian offline sesuai desain (eksekusi model LLM berbayar atas 42 kasus perilaku & 161 penilaian semantik, 6 plugin grader `type: llm`, cek token `TELEGRAM_BOT_TOKEN` aktif, tes cabang shell `jq` di Linux, cek profil hidup `~/.hermes`, serta run GitHub Actions & ruleset cabang live).

---

## Alur Kerja Dasar

Sepuluh perintah siklus hidup mengaktifkan disiplin skill yang sesuai secara otomatis:

| Tahap | Perintah | Disiplin yang Ditegakkan |
|---|---|---|
| **Definisi** | `/spec` | Tulis spesifikasi yang jelas sebelum menyentuh kode |
| **Perencanaan** | `/planning` | Pecah pekerjaan menjadi tugas atomik kecil yang dapat diuji |
| **Pembangunan** | `/build` | Implementasikan satu potongan terverifikasi setiap kali |
| **Verifikasi** | `/test` | TDD *red-green-refactor* & reproduksi bug pola *Prove-It* |
| **Batas Mutu** | `/constraints` | Tetapkan standar kualitas (`check`, `guard`, `ratchet`) & cegah skip tes |
| **Tinjauan** | `/review` | Review kode 5-sumbu & gerbang verifikasi sebelum merge |
| **Penyederhanaan** | `/code-simplify` | Sederhanakan kode sambil melindungi blok bertanda khusus |
| **Performa** | `/webperf` | Audit web *Deep/Quick* dengan kejujuran metrik (`not measured`) |
| **Aksesibilitas** | `/a11y` | Audit WCAG 2.2 AA *Deep/Quick* di 5 dimensi aksesibilitas |
| **Rilis** | `/ship` | Keputusan GO/NO-GO berbasis bukti verifikasi nyata |

---

## Apa Saja yang Ada di Dalamnya

### 1. Pustaka Skill Rekayasa Lengkap (`26` Skill + `5` Persona + `8` Checklist)

Diintegrasikan secara mulus dari [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) ke loader natif Hermes sambil menjaga seluruh invarian inti Hermes:

- **Discovery & Perencanaan (4):** `using-agent-skills`, `idea-refine`, `interview-me`, `planning-and-task-breakdown`
- **Spesifikasi & Desain (4):** `spec-driven-development`, `api-and-interface-design`, `frontend-ui-engineering`, `context-engineering`
- **Implementasi & Kesehatan Kode (6):** `incremental-implementation`, `test-driven-development` *(gabungan Iron Law + Prove-It)*, `source-driven-development`, `code-simplification`, `code-review-and-quality`, `constraint-driven-development`
- **Audit Adversarial & Debugging (3):** `doubt-driven-development`, `debugging-and-error-recovery`, `browser-testing-with-devtools`
- **Keamanan, Performa & Aksesibilitas (3):** `security-and-hardening`, `performance-optimization`, `accessibility-engineering`
- **Operasional, Dokumentasi & Rilis (6):** `observability-and-instrumentation`, `ci-cd-and-automation`, `git-workflow-and-versioning`, `deprecation-and-migration`, `documentation-and-adrs`, `shipping-and-launch`
- **Persona Reviewer Spesialis (5):** `code-reviewer`, `security-auditor`, `accessibility-auditor`, `web-performance-auditor`, `test-engineer`
- **Checklist Bersama & Skrip (8 + 3):** `accessibility`, `security`, `performance`, `observability`, `definition-of-done`, `orchestration-patterns`, `agent-first-clis`, `testing-patterns` + `audit-a11y.sh`, `quality-gate.mjs` (`37/37` tes), `idea-refine.sh`

### 2. Wawasan Negatif & Kecerdasan Anti-Pattern

Rekayasa yang matang menuntut pemahaman atas **apa yang menyebabkan kegagalan** sama kuatnya dengan **apa yang benar**. GOOD HERMES menyimpan dan menegakkan pengetahuan negatif di lapisan prompt maupun kode runtime:

- **`82` Seksi Wawasan Negatif & `250+` Red Flags Terkunci CI** — Batasan eksplisit `Red Flags`, `Not Doing`, `Common Rationalizations`, dan `When NOT to Use` di seluruh 26 skill.
- **Anti-Curang & Audit Adversarial** — `constraint-driven-development` (`floor-guard.md`) memblokir `@ts-ignore`, tes yang dilewati, penurunan ambang batas, dan implementasi palsu; `doubt-driven-development` memburu celah kegagalan tersembunyi sebelum rilis.
- **Ledger Eksperimen Gagal (`evals/agent-skills/skill-impact.md`)** — Catatan *append-only* atas perubahan skill/deskripsi yang terbukti mundur agar kontributor tidak mengulangi kegagalan yang sama.
- **Korpus Uji Negatif & Tekanan Sosial** — `58` prompt negatif (`0` salah picu rank-1), `8` kasus *stays-quiet*, dan skenario tekanan sosial (menolak perintah "hotfix 10 menit tanpa tes" atau "paksa rilis GO meski tes gagal").
- **Penolakan Keras di Runtime** — Proteksi SSRF & nol redirect (`sdd-cache`), pemblokiran pra-tulis jika placeholder dihapus (`simplify-ignore`), penolakan `--yolo` & wildcard `--allow-tools *`, perlindungan *hot-reload* terhadap konfigurasi rusak, serta transisi `BLOCKED` otomatis saat hash file berubah di stepper.

### 3. Arsitektur Natif yang Seimbang (`Hermes + Agent Skills`)

Setiap titik gesekan antara Hermes dan [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) diselesaikan agar kedua sistem saling memperkuat:
- **Indeks Prompt Ringkas (`≤60` karakter) + `route-intent` (`100%`)** menjaga prompt tetap hemat token tanpa mengorbankan ketepatan pemilihan skill.
- **`simplify-ignore` di Memori** melindungi blok kode saat `read_file`/`write_file`/`patch` tanpa menyentuh disk, menjaga *stale-write refusal* Hermes tetap 100% utuh.
- **`sdd-cache` Terstruktur (`replace_result`)** mengirim hasil cache `304 Not Modified` secara penuh (`dispatch_count == 0`) tanpa terpotong batas pesan error stderr.
- **Seluruh Kekuatan Inti Hermes Tetap Utuh** — TUI penuh, gateway Telegram/Discord/Slack/WhatsApp/Signal, penjadwal cron bawaan, subagent paralel, memori lintas sesi, dan 6 backend terminal (Local, Docker, SSH, Modal, Daytona, Vercel Sandbox).

---

## Panduan Instalasi (Windows, Linux & VPS)

> **Audit Lintas Platform Pra-Rilis:** Seluruh 6 skrip setup & aktivasi (`setup-hermes.ps1`, `setup-hermes.sh`, `scripts/install.ps1`, `scripts/install.sh`, `activate`, `activate.ps1`) lulus pemeriksaan sintaks (`0` error melalui `bash -n` dan PowerShell AST parser), serta `pm/lock.json` menyediakan biner terverifikasi SHA-256 untuk `win32-x64/arm64`, `linux-x64/arm64`, `linux-x64/arm64-musl`, dan `darwin-x64/arm64`. Menggunakan jalur `git clone` di bawah (atau menyetel `HERMES_REPO_URL`) memastikan Anda memasang **GOOD HERMES**, bukan default repo hulu. *(Jalur Linux/VPS diaudit secara statis melalui skrip, lockfile, dan Dockerfile.)*

### Windows (PowerShell Natif — Disarankan)

**Prasyarat:** [Git for Windows](https://git-scm.com/download/win) dan PowerShell 5.1+. Python, `uv`, serta seluruh dependensi disiapkan otomatis dengan verifikasi SHA-256.

```powershell
# 1. Clone repositori GOOD HERMES
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# 2. Izinkan skrip PowerShell lokal (cukup sekali jika dibatasi)
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 3. Pasang runtime, tool, dan dependensi terverifikasi hash
.\setup-hermes.ps1

# 4. Aktifkan lingkungan di sesi shell saat ini
.\activate.ps1

# 5. Konfigurasi provider LLM & mulai jalankan
hermes setup
hermes
```

*(Jika Windows Defender menandai biner Rust `uv.exe` sebagai false positive, masukkan `%LOCALAPPDATA%\hermes\bin` ke daftar pengecualian.)*

<details>
<summary><b>Alternatif bootstrap satu baris Windows (scripts/install.ps1)</b></summary>

```powershell
$env:HERMES_REPO_URL = "https://github.com/Sigit-AP/GOOD-HERMES.git"
$env:HERMES_INSTALL_CHANNEL = "main"
irm https://raw.githubusercontent.com/Sigit-AP/GOOD-HERMES/main/scripts/install.ps1 | iex
```

</details>

---

### Linux (Ubuntu, Debian, Fedora, Arch, WSL2)

**Prasyarat:** `git`, `curl`, `tar`, `bash`, dan `ca-certificates`.

```bash
# Prasyarat Ubuntu / Debian (lewati jika sudah terpasang)
sudo apt-get update && sudo apt-get install -y git curl tar ca-certificates

# 1. Clone repositori GOOD HERMES
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# 2. Pasang runtime, tool, launcher (~/.local/bin), dan seluruh skill bawaan
bash ./setup-hermes.sh

# 3. Aktifkan lingkungan (atau muat ulang shell: source ~/.bashrc)
source ./activate

# 4. Konfigurasi provider LLM & mulai jalankan
hermes setup
hermes
```

---

### VPS / Server Linux Headless

#### Opsi A — Instalasi Ringan Khusus VPS (Lewati Chromium & Driver Desktop)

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

*Atau instalasi runtime minimal dari clone manual:*
```bash
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES
bash ./setup-hermes.sh --runtime-only
source ./activate
hermes setup
```

#### Opsi B — Docker Compose di VPS (Terisolasi + SQLite `3.53.4` Patched)

```bash
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

HERMES_UID=$(id -u) HERMES_GID=$(id -g) docker compose up -d --build
```

> **Catatan Keamanan VPS:** Dashboard hanya aktif di `127.0.0.1:9119`. Akses dari laptop Anda secara aman lewat *SSH tunnel*—jangan pernah membukanya ke `0.0.0.0` tanpa autentikasi:
> ```bash
> ssh -L 9119:localhost:9119 user-anda@ip-vps-anda
> ```

---

## Panduan Cepat & Fitur Runtime Opsional

### Perintah CLI Harian

```bash
hermes              # Mulai sesi rekayasa perangkat lunak interaktif
hermes setup        # Atur provider LLM, API key, dan integrasi
hermes model        # Ganti model atau provider kapan saja (tanpa lock-in)
hermes skills list  # Lihat seluruh skill aktif (termasuk 26 agent-skills)
hermes hooks list   # Periksa hook yang terdaftar
hermes gateway      # Jalankan gateway Telegram / Discord / Slack / WhatsApp / Signal
hermes doctor       # Diagnosa menyeluruh atas instalasi & lingkungan
```

### Hook Keamanan Opt-In (`~/.hermes/config.yaml`)

Kedua hook natif berstatus **OFF secara default** dan dapat diaktifkan tanpa menulis kode tambahan:

```yaml
hooks:
  agent_skills:
    # Cache sitasi dokumen HTTP 304/ETag + proteksi SSRF untuk web_extract
    sdd_cache: true
    # Direktori cache opsional (default: <HERMES_HOME>/sdd-cache)
    sdd_cache_dir: "~/.hermes/sdd-cache"
    # Proteksi blok /* simplify-ignore-start */ di memori (0 mutasi disk)
    simplify_ignore: true
```

### Menjalankan Guard Verifikasi Deterministik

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

## Filosofi

- **Test-Driven Development** — Tulis tes yang gagal lebih dulu; buktikan setiap perbaikan sebelum mengklaim berhasil.
- **Sistematis, bukan serampangan** — Teliti akar masalah dan ikuti alur kerja terstruktur daripada menebak.
- **Bukti sebelum klaim** — Amati hasil verifikasi segar sebelum menyatakan pekerjaan selesai.
- **Wawasan negatif itu krusial** — Red flags, anti-pattern, dan catatan eksperimen gagal mencegah kesalahan yang sama terulang.
- **Aman secara default (*fail-safe*)** — Hook dan stepper bersifat opt-in sehingga seluruh jaminan keamanan inti Hermes tetap terjaga tanpa regresi.

---

## Dokumentasi, Kredit & Lisensi

- **README Bahasa Inggris:** [README.md](README.md)
- **Panduan Engineering Skills:** [docs/agent-skills/getting-started.md](docs/agent-skills/getting-started.md) · [docs/agent-skills/adoption-guide.md](docs/agent-skills/adoption-guide.md) · [docs/agent-skills/agents.md](docs/agent-skills/agents.md) · [docs/agent-skills/skill-anatomy.md](docs/agent-skills/skill-anatomy.md)
- **Evaluasi Perilaku & Judge:** [evals/agent-skills/README.md](evals/agent-skills/README.md) · [evals/agent-skills/skill-impact.md](evals/agent-skills/skill-impact.md)
- **Hook Natif:** [hooks/agent-skills/SDD-CACHE.md](hooks/agent-skills/SDD-CACHE.md) · [hooks/agent-skills/SIMPLIFY-IGNORE.md](hooks/agent-skills/SIMPLIFY-IGNORE.md)
- **Kontribusi & Keamanan:** [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md)

**Kredit:** Dibangun di atas **[Hermes Agent](https://github.com/NousResearch/hermes-agent)** oleh **Nous Research** dan diperkuat oleh sistem skill rekayasa lengkap dari **[Agent Skills milik Addy Osmani](https://github.com/addyosmani/agent-skills)**. Dirilis di bawah **Lisensi MIT** — lihat [LICENSE](LICENSE).
