<p align="center">
  <img src="assets/banner.png" alt="GOOD HERMES" width="100%">
</p>

# GOOD HERMES ☤

<p align="center">
  <strong>AI Engineering Agent yang Disiplin, Terverifikasi, dan Terus Berkembang</strong><br>
  <em>Hermes Agent yang ditingkatkan melalui integrasi 1:1 ilmu positif + wawasan negatif dari Agent Skills</em>
</p>

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Language-English-1f6feb?style=for-the-badge" alt="English"></a>
  <a href="README.id.md"><img src="https://img.shields.io/badge/Bahasa-Indonesia-e11d48?style=for-the-badge" alt="Bahasa Indonesia"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-16a34a?style=for-the-badge" alt="Lisensi: MIT"></a>
  <img src="https://img.shields.io/badge/Guard%20CI%20%26%20Discovery-11%2F11%20Lulus-059669?style=for-the-badge" alt="11/11 Guard Lulus">
</p>

---

## Mengapa Hermes Diubah dan Disempurnakan Menjadi GOOD HERMES?

> **Apa jadinya jika sebuah AI agent otonom mampu menjalankan berbagai tool di mana saja, tetapi masih bisa melewatkan disiplin rekayasa, salah memilih skill, mengulang pengambilan dokumen tanpa validasi, berisiko merusak kode yang dilindungi, dan belum memiliki gerbang verifikasi deterministik untuk membuktikan hasilnya benar-benar aman?**

Satu pertanyaan mendasar tersebut merangkum **lima masalah utama rekayasa perangkat lunak** yang melatarbelakangi lahirnya **GOOD HERMES** di atas [Hermes Agent milik Nous Research](https://github.com/NousResearch/hermes-agent):

1. **Prosedur mudah dilewati & jalan pintas tersembunyi** — Agent yang pintar sekalipun tetap bisa memotong langkah di bawah tekanan jika tidak dibekali prosedur tegas, stop-gate, dan daftar *red flags* anti-rasionalisasi.
2. **Pemilihan skill kurang akurat & tautan referensi rawan rusak** — Indeks prompt yang ringkas sering salah meranking skill yang tepat atau menyimpan tautan lama yang rusak tanpa pengecekan otomatis.
3. **Hook runtime belum aman & boros** — Mengambil dokumen web berulang kali tanpa validasi HTTP `304`/SSRF memboroskan token sekaligus membuka celah keamanan, sementara hook proteksi kode yang mengubah file langsung di disk merusak mekanisme *stale-write refusal* milik Hermes.
4. **Belum ada gerbang verifikasi deterministik** — Tanpa harness eksekusi terisolasi, *semantic judge* yang dapat dicolokkan (*pluggable*), dan linter pemblokir, klaim "selesai" hanya menjadi tebakan, bukan bukti terukur.
5. **Hanya tahu hal positif tanpa wawasan negatif** — Agent engineering profesional tidak cukup hanya tahu "cara membuat"; ia juga harus memahami *anti-pattern, jebakan kegagalan, kapan harus menolak permintaan berbahaya, kapan harus diam, dan eksperimen mana yang pernah gagal*.

**GOOD HERMES** menjawab kelima masalah tersebut dengan mengintegrasikan **100% hal positif dan 100% wawasan negatif** dari framework `agent-skills` secara seimbang ke arsitektur natif Hermes—tanpa mengorbankan kekuatan inti Hermes (gateway multi-platform, berbagi *prompt-cache*, proteksi *stale-write*, `/review` & `/plan` inti, serta runtime `pm` terverifikasi SHA-256).

---

## Penilaian Sebelum vs Sesudah — Integrasi `1:1` Framework Skill

Seluruh angka di bawah berasal langsung dari hasil pengujian lokal segar (tanpa angka rekaan).

| Aspek / Fitur Turunan | Sebelum (Hermes Dasar) | Sesudah (**GOOD HERMES**) | Dampak Rekayasa Terukur |
|---|---|---|---|
| **Skill Alur Kerja SDLC** | Skill umum tanpa paket penuh SDLC terstruktur | **`26 / 26`** skill engineering (`10.134` baris teraudit, `0` prosedur hilang) | Menutup seluruh siklus: discovery → spec → TDD → security → ship |
| **Persona Reviewer Spesialis** | `0` persona terisolasi saat delegasi | **`5 / 5`** persona (`code-reviewer`, `security`, `a11y`, `webperf`, `test-engineer`) | Disuntikkan ke `context` anak (berbagi *prompt-cache* tetap utuh) |
| **Checklist & Skrip Skill** | Belum ter-flatten & belum dikunci hash | **`8 / 8`** checklist bersama + **`3 / 3`** skrip (`audit-a11y.sh`, `quality-gate.mjs`, `idea-refine.sh`) | **`0`** tautan referensi rusak (`25/25` skill lulus) |
| **Mode Perintah Tertanam** | Wrapper perintah parsial / belum seragam | **`10 / 10`** mode perintah (`/planning`, `/spec`, `/build`, `/ship`, `/review`, `/code-simplify`, `/test`, `/a11y`, `/webperf`, `/constraints`) | Perintah inti `/review` & `/plan` Hermes tetap utuh |
| **Wawasan Negatif & Anti-Pattern** | Peringatan tersebar & tidak terkunci | **`82`** seksi wawasan negatif (`+6` lebih kaya dari `76` di sumber), **`250+`** bullet *Red Flags* terkunci CI, **`58`** prompt negatif, **`8`** kasus *stays-quiet*, ledger eksperimen gagal `skill-impact.md` | Agent tahu apa yang harus dihindari, kapan menolak, dan kapan diam |
| **Akurasi Routing & Pencarian Skill** | Deskripsi rank-1 **`69 / 112` (62%)**, **`50`** diagnostik | Deskripsi rank-1 **`87 / 112` (78%)**, **`22`** diagnostik, **`0`** salah picu negatif; runtime `route-intent` **`112 / 112` (100%)** | **`+18` kenaikan rank-1**, **`-56%` diagnostik**, **`100%`** routing runtime |
| **Hook Keamanan Runtime** | Belum ada cache sitasi natif / proteksi kode di memori | Opt-in `hooks.agent_skills` di `config.yaml`: **`sdd-cache`** (HTTP `304`/ETag, guard SSRF `13` kasus, nol redirect, `replace_result` penuh) + **`simplify-ignore`** (*in-memory*, `0` mutasi disk, blokir pra-tulis) | **`178`** tes hook lulus; `0` risiko file rusak di disk |
| **Procedural Stepper** | Panduan langkah hanya berupa teks | Stepper linier opt-in (`agent/skill_stepper.py`, `tools/skill_stepper_tool.py`) terhubung ke registry (`277/39`), compaction & rotasi sesi, batas stop-nudge (`maks 2`) | Default **`OFF`** (identik byte-per-byte jika dimatikan) |
| **Gerbang Kualitas & Evaluasi** | Sebagian linter masih shadow / belum memblokir | **`11 / 11`** guard CI & discovery pemblokir (`RC=0`), `9` famili shadow linter dipromosikan ke blocking, **`413/413`** tes JS + **`46/46`** tes hook, `--native-executor` terisolasi (menolak `--yolo` & wildcard `*`) + `--judge-cmd` pluggable | Gladi offline **`42/42`** kasus perilaku & **`161/161`** ekspektasi lulus |

### Transparansi Kejujuran Status Verifikasi

GOOD HERMES menerapkan prinsip rekayasa **bukti sebelum klaim**:
- **Paritas Rekayasa Lokal (Kode, Skill, Wawasan Negatif, Hook, Stepper, Mesin Eval, Guard CI):** **100% Terverifikasi (`87 / 95` item GAS aktif lokal tertutup, `O = 0`, `P = 0`; `11 / 11` guard `RC = 0`)**.
- **Pengujian Eksternal / Live (`8` item tersisa secara jujur):** Eksekusi model LLM berbayar secara live atas 42 kasus perilaku & 161 penilaian semantik, 6 plugin grader `type: llm`, uji menu bot Telegram dengan token aktif, cabang shell `jq` di Linux, pengecekan profil hidup `~/.hermes`, serta run GitHub Actions & ruleset cabang live. Seluruh mesin dan panduan operatornya sudah siap langsung dijalankan begitu kredensial/infrastruktur tersedia.

---

## Arsitektur Inti — Kombinasi Seimbang (`Hermes + Agent Skills`)

Alih-alih menyalin framework luar secara mentah, GOOD HERMES menyelesaikan **10 titik bentrok arsitektur** agar Hermes dan Agent Skills saling menambal kekurangan:

1. **Penggabungan TDD (`test-driven-development`)** — Mempertahankan *Iron Law* Hermes di atas dan menyatukan pola *Prove-It*, *Test Pyramid*, *Beyonce Rule*, serta pintu `/test` di bawahnya.
2. **Indeks Hibrida (`≤60` Karakter + `route-intent`)** — Menjaga *system prompt* tetap hemat token sembari mencapai akurasi routing runtime **`112/112` (100%)** dan pencarian deskripsi **`87/112` (78%)**.
3. **Referensi Datar + Pengunci Hash CI** — Menyesuaikan checklist bersama ke loader non-rekursif Hermes dengan pemeriksaan tautan & hash otomatis.
4. **Persona di `context` Subagent** — Mendelegasikan audit spesialis tanpa mengubah *system prompt* anak sehingga *prompt-cache sharing* tetap bekerja.
5. **Proteksi `/review` & `/plan` Inti** — Memperkaya mesin review natif Hermes dengan gerbang 5-sumbu sambil membuka alur perencanaan framework lewat `/planning`.
6. **`simplify-ignore` Berbasis Memori** — Menyembunyikan blok kode terlindungi di memori saat `read_file` dan memblokir penghapusan placeholder sebelum `write_file`/`patch`, sehingga file asli di disk tidak pernah dimutasi dan *stale-write refusal* tetap 100% utuh.
7. **Pengiriman `sdd-cache` Terstruktur** — Memakai kanal `replace_result` tanpa pemotongan (`dispatch_count == 0`) untuk cache hit `304 Not Modified`, bukan lewat stderr error yang terpotong 400 karakter.
8. **Aktivasi Hook Deklaratif (`hooks.agent_skills`)** — Cukup aktifkan di `config.yaml` tanpa menulis kode; aman saat *hot-reload* dan otomatis nonaktif di `HERMES_SAFE_MODE=1`.
9. **Stepper Prosedural Linier Opt-In** — Melacak status langkah `(task_id, skill_name, content_hash)` melewati kompresi percakapan dan rotasi sesi, serta berhenti aman (`BLOCKED`) jika isi file berubah.
10. **Kekuatan Multi-Platform Hermes Tetap Utuh** — TUI penuh, gateway Telegram/Discord/Slack/WhatsApp/Signal, penjadwal cron bawaan, subagent paralel, memori lintas sesi, dan 6 backend terminal (Local, Docker, SSH, Modal, Daytona, Vercel Sandbox).

---

## Hasil Review Jalur Instalasi (Windows, Linux & VPS)

Sebelum repositori ini diunggah, seluruh berkas instalasi dan pemaketan (`setup-hermes.ps1`, `setup-hermes.sh`, `scripts/install.ps1`, `scripts/install.sh`, `activate`, `activate.ps1`, `pm/lock.json`, `pyproject.toml`, `Dockerfile`, `docker-compose.yml`) telah diaudit untuk mendeteksi potensi error lintas platform:

- **Sintaks & Lockfile:** Seluruh **6** skrip setup & aktivasi lulus pemeriksaan sintaks dengan **`0` error** (`bash -n` dan PowerShell AST parser). Berkas `pm/lock.json` menyediakan biner `uv`, `python`, `node`, `pnpm`, `ripgrep`, `ffmpeg`, dan `git` terverifikasi SHA-256 untuk `win32-x64`, `win32-arm64`, `linux-x64`, `linux-arm64`, `linux-x64-musl`, `linux-arm64-musl`, `darwin-x64`, dan `darwin-arm64`.
- **Potensi Jebakan Instalasi yang Ditemukan & Cara Menghindarinya:**
  1. **URL Repo Bawaan (`HERMES_REPO_URL`):** `scripts/install.sh` dan `scripts/install.ps1` secara default mengarah ke repo hulu `NousResearch/hermes-agent`. Karena itu, gunakan **`git clone https://github.com/Sigit-AP/GOOD-HERMES.git` + `setup-hermes.*`** (atau set `HERMES_REPO_URL` + channel `main`) agar yang terpasang benar-benar **GOOD HERMES**.
  2. **Beban VPS Headless (Tanpa GUI):** Di VPS tanpa tampilan desktop, lewati instalasi Chromium & *computer-use driver* (`--non-interactive --skip-browser --skip-computer-use` atau `--runtime-only`), atau gunakan Docker Compose (sudah menyertakan kompilasi SQLite `3.53.4` yang memperbaiki bug korupsi WAL-reset Debian Trixie).
  3. **Catatan Windows:** Jika PowerShell memblokir skrip lokal, jalankan `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` satu kali. Jika antivirus/Windows Defender menandai `uv.exe` sebagai *false positive*, tambahkan folder `%LOCALAPPDATA%\hermes\bin` ke daftar pengecualian.

*(Catatan kejujuran: jalur Linux dan VPS diverifikasi melalui audit statis skrip, lockfile, dan Dockerfile dari lingkungan Windows, bukan eksekusi langsung di server VPS jarak jauh.)*

---

## Panduan Instalasi

### 1. Windows (PowerShell Natif — Disarankan)

**Prasyarat:** [Git for Windows](https://git-scm.com/download/win) dan PowerShell 5.1+. Python, `uv`, serta seluruh dependensi disiapkan otomatis dengan verifikasi SHA-256.

```powershell
# 1. Clone repositori GOOD HERMES
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# 2. Izinkan skrip PowerShell lokal (cukup sekali jika terblokir)
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 3. Pasang runtime, tool, dan dependensi terverifikasi hash
.\setup-hermes.ps1

# 4. Aktifkan lingkungan di sesi terminal saat ini
.\activate.ps1

# 5. Atur provider LLM & API key, lalu mulai jalankan
hermes setup
hermes
```

> **Alternatif Bootstrap Windows (melalui `scripts/install.ps1`):**
> ```powershell
> $env:HERMES_REPO_URL = "https://github.com/Sigit-AP/GOOD-HERMES.git"
> $env:HERMES_INSTALL_CHANNEL = "main"
> irm https://raw.githubusercontent.com/Sigit-AP/GOOD-HERMES/main/scripts/install.ps1 | iex
> ```

---

### 2. Linux (Ubuntu, Debian, Fedora, Arch, WSL2)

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

# 4. Atur provider LLM & mulai jalankan
hermes setup
hermes
```

---

### 3. VPS / Server Linux Headless

#### Opsi A — Instalasi Langsung Ringan untuk VPS (Tanpa Beban Desktop/Chromium)

```bash
sudo apt-get update && sudo apt-get install -y git curl tar ca-certificates

# Bootstrap langsung ke GOOD HERMES (lewati Chromium & computer-use driver)
HERMES_REPO_URL="https://github.com/Sigit-AP/GOOD-HERMES.git" \
HERMES_INSTALL_CHANNEL="main" \
curl -fsSL https://raw.githubusercontent.com/Sigit-AP/GOOD-HERMES/main/scripts/install.sh | \
  bash -s -- --channel main --non-interactive --skip-browser --skip-computer-use --install-gateway-service

source ~/.bashrc
hermes setup
hermes doctor
```

*Atau dari clone manual (jejak runtime minimal):*
```bash
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES
bash ./setup-hermes.sh --runtime-only
source ./activate
hermes setup
```

#### Opsi B — Docker Compose di VPS (Terisolasi & Siap Produksi)

```bash
git clone https://github.com/Sigit-AP/GOOD-HERMES.git
cd GOOD-HERMES

# Build & jalankan gateway + dashboard khusus localhost (UID/GID aman)
HERMES_UID=$(id -u) HERMES_GID=$(id -g) docker compose up -d --build
```

> **Catatan Keamanan VPS:** Dashboard hanya mendengar di `127.0.0.1:9119`. Akses dari laptop Anda secara aman menggunakan *SSH tunnel*—jangan pernah membukanya ke `0.0.0.0` tanpa autentikasi:
> ```bash
> ssh -L 9119:localhost:9119 user-anda@ip-vps-anda
> ```

---

## Panduan Cepat & Mengaktifkan Fitur GOOD HERMES

### Perintah Dasar CLI

```bash
hermes              # Mulai sesi AI engineering interaktif
hermes setup        # Atur provider LLM, API key, dan integrasi platform
hermes model        # Ganti provider atau model kapan saja (tanpa lock-in)
hermes skills list  # Lihat seluruh skill aktif (termasuk 26 agent-skills)
hermes hooks list   # Lihat daftar hook yang terdaftar
hermes gateway      # Jalankan gateway Telegram / Discord / Slack / WhatsApp / Signal
hermes doctor       # Jalankan diagnosa lengkap lingkungan
```

### Mengaktifkan Hook Natif Secara Opt-In (`~/.hermes/config.yaml`)

Kedua hook keamanan bersifat **opt-in (mati secara default)** dan dapat diaktifkan tanpa menulis kode:

```yaml
hooks:
  agent_skills:
    # Cache sitasi dokumen HTTP 304/ETag + proteksi SSRF untuk web_extract
    sdd_cache: true
    # Opsional: lokasi folder cache (default: <HERMES_HOME>/sdd-cache)
    sdd_cache_dir: "~/.hermes/sdd-cache"
    # Proteksi blok /* simplify-ignore-start */ di memori (0 mutasi disk)
    simplify_ignore: true
```

Detail kontrak lengkap tersedia di [hooks/agent-skills/SDD-CACHE.md](hooks/agent-skills/SDD-CACHE.md) dan [hooks/agent-skills/SIMPLIFY-IGNORE.md](hooks/agent-skills/SIMPLIFY-IGNORE.md).

### Menjalankan Guard Kualitas & Paritas Deterministik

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

## Peta Dokumentasi

- **README Bahasa Inggris:** [README.md](README.md)
- **Panduan Agent Skills:** [docs/agent-skills/getting-started.md](docs/agent-skills/getting-started.md) · [docs/agent-skills/adoption-guide.md](docs/agent-skills/adoption-guide.md) · [docs/agent-skills/agents.md](docs/agent-skills/agents.md) · [docs/agent-skills/skill-anatomy.md](docs/agent-skills/skill-anatomy.md)
- **Evaluasi Perilaku & Semantic Judge:** [evals/agent-skills/README.md](evals/agent-skills/README.md) · [evals/agent-skills/skill-impact.md](evals/agent-skills/skill-impact.md)
- **Hook Natif:** [hooks/agent-skills/SDD-CACHE.md](hooks/agent-skills/SDD-CACHE.md) · [hooks/agent-skills/SIMPLIFY-IGNORE.md](hooks/agent-skills/SIMPLIFY-IGNORE.md)
- **Kontribusi & Keamanan:** [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md)

---

## Kredit & Lisensi

Dibangun di atas **[Hermes Agent](https://github.com/NousResearch/hermes-agent)** oleh **Nous Research** dan diperkuat melalui integrasi `1:1` praktik rekayasa positif serta wawasan negatif dari **Agent Skills**. Dirilis di bawah **Lisensi MIT** — lihat [LICENSE](LICENSE).
