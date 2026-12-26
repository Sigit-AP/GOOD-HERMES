# Adoption Decisions — Beku E-01 (Docs/Meta/Platform)

> **Status:** Keputusan beku gugus E irisan E-01, hasil ratifikasi komandan atas rekomendasi DP-E §2 (versi amendemen pasca C-DP-E F1/F2/F6). Dokumen ini adalah satu-satunya produk E-01; ia **tidak** mengubah file root mana pun (lihat §6 no-touch).
> **Sumber mandat:** `docs/comms/reports/DP-E-plan-docs-gates.md` seksi E-01 dan §2.1–§2.2 (versi amendemen), diperiksa terhadap `docs/comms/reports/C-DP-E-checker.md` (F1, F2, F6), `docs/comms/reports/DM10-docs-meta-platform.md` Tabel 1/3/4, dan `docs/comms/00-MASTER-STATUS-D.md:60` (keputusan komandan D:).
> **Target:** repo Hermes D: `D:\SIGIT\2 GITHUB\hermes-agent-main`. **Framework sumber:** `D:\SIGIT\2 GITHUB\agent-skills-main`.

---

## 1. Root-meta — disposisi per nama (8 nama)

Prinsip (DP-E §2.2 amendemen): keenam nama yang bertabrakan adalah dokumen repo Hermes sendiri; tidak satu pun yang 1TO1/ADAPTED terhadap isi SRC. Alias file-kedua di root ditolak untuk semua nama — kewajiban SRC yang bernilai dialihkan ke `docs/agent-skills/` (E-03/E-04), bukan digandakan di root.

| Nama | Disposisi | Alasan (DM10 Tabel 3 + own-read D, versi amendemen) | Tindakan di D |
|---|---|---|---|
| `.gitattributes` | ADOPT-D | SRC 73 B vs D 5440 B (`DM10-docs-meta-platform.md:88`); D sudah menormalkan LF untuk semua sumber termasuk `*.md/*.yml` (`.gitattributes:25-42`) — mengganti dengan versi SRC akan membuka regresi CRLF yang dicegah guard line-endings. | Tanpa edit; gerbang hash E-01 (§6). |
| `.gitignore` | ADOPT-D | SRC 143 B vs D 11851 B (`DM10-docs-meta-platform.md:89`); awalan D sendiri sudah mengabaikan venv/env/artefak runtime (`.gitignore:1-25`) — pola SRC tidak menanggung kewajiban itu. | Tanpa edit. |
| `AGENTS.md` | ADOPT-D | SRC = overview repo agent-skills + integrasi OpenCode (`DM10-docs-meta-platform.md:90`); D = `# Hermes Agent - Development Guide` hub-routing yang dibatasi guard ukuran (`AGENTS.md:1-6`; `scripts/check:121`). Menimpa = kehilangan panduan dev Hermes dan memecah rantai muat per-direktori. Kewajiban SRC (creating skill, orkestrasi) dialihkan ke E-03 `skill-anatomy`. | Tanpa edit root; konten SRC → E-03/E-04. |
| `CONTRIBUTING.md` | ADOPT-D | SRC `# Contributing to Agent Skills` (9506 B) vs D `# Contributing to Hermes Agent` (62759 B) (`DM10-docs-meta-platform.md:92`; `CONTRIBUTING.md:1-3`). Kewajiban khas SRC (adding skill/host guide) → E-04 `developer-onboarding` + E-03. | Tanpa edit root. |
| `LICENSE` | ADOPT-D | SRC MIT 1068 B vs D 1540 B (`DM10-docs-meta-platform.md:93`); teks D adalah MIT Nous Research ditambah *Fork Notice* OAuth (`LICENSE:1-3,25-30`) — menggantinya akan salah-atribusi copyright Hermes dan menghapus fork notice. Atribusi konten adaptasi sudah di header per-file (`DM10-docs-meta-platform.md:64`). | Tanpa edit; tidak ada alias lisensi kedua. |
| `README.md` | ADOPT-D | SRC `# Agent Skills` (26062 B, daftar 26 skill) vs D `# Hermes Agent` (17770 B) (`DM10-docs-meta-platform.md:94`; `README.md:5-17`). Daftar skill SRC sudah punya padanan hidup: `REGISTRY.md:6-35` (26/26) + E-03 `getting-started`. Edit root (termasuk sisipan tautan) ditunda — churn banner/locale tak sebanding manfaat gelombang ini. | Tanpa edit gelombang ini; tautan opsional = deferred. |
| `CLAUDE.md` | TOLAK | Mekanisme amendemen (F1): format ini dibaca kandidat konteks D — `_claude_md_candidates` (`CLAUDE.md`/`claude.md` di cwd) `agent/prompt_builder.py:1657-1669`, terdaftar di peta kandidat `agent/prompt_builder.py:1685-1690`, dimuat `build_context_files_prompt` `agent/prompt_builder.py:1781-1801`, dan tampil di `_CONTEXT_FILES = ("AGENTS.md", "CLAUDE.md", ".cursorrules")` `agent/coding_context.py:38`. Alasan menolak pembuatan di root D adalah **shadowing prioritas**: hanya satu tipe konteks yang dimuat, first-type-wins dengan urutan `.hermes.md → AGENTS.md chain → CLAUDE.md (cwd) → .cursorrules` (`agent/prompt_builder.py:1682-1684,1800-1801`) — karena root D memuat `AGENTS.md` tak-kosong, `CLAUDE.md` di root repo ini akan ter-shadow di dalam repo D sendiri. Ditambah teks SRC sendiri melarang penyalinannya: *"Don't copy it into another project"* (`agent-skills-main/CLAUDE.md:5`). | Tetap absen di repo D atas alasan shadowing prioritas + larangan salin SRC; dinyatakan dengan mekanisme ini. |
| `plugin.json` | TOLAK | Mekanisme amendemen (F2): formatnya didukung D — skema validasi `PLUGIN_SCHEMA_V1 = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"` `hermes_cli/agent_plugins.py:46` (identik dengan `$schema` manifest SRC), ditegakkan di `hermes_cli/agent_plugins.py:239-240`; discovery menerima paket portabel: *"portable `plugin.json` packages are accepted alongside YAML manifests"* `hermes_cli/plugins_discovery.py:141-144`, cabang parse-nya `:162-178`, builder `portable_plugin_manifest` di `hermes_cli/plugins_manifest.py:515-528`. Alasan menolak pembuatan di root D adalah **penempatan discovery**: discovery memindai direktori plugin bundled/user/project (`.hermes/plugins` bila opt-in) `hermes_cli/plugins_discovery.py:203-214`, bukan root repo — berkas di root D inert dan salah-tempat sebagai deklarasi paket `agent-skills`. | Tetap absen di root D atas alasan penempatan discovery (bukan format); dinyatakan dengan mekanisme ini. |

## 2. Platform manifests — 27 DISPOSITIONED dipertahankan

Keputusan beku: **27** manifest platform SRC dipertahankan berstatus `DISPOSITIONED-BY-PLATFORM` apa adanya (`DM10-docs-meta-platform.md:111`): Claude Code 14 (`.claude/` 11 + `.claude-plugin/` 2 + workflow `.github` 1 `test-plugin-install.yml`), Codex/agents 2, Gemini CLI 10, OpenCode 1. Tidak satu pun dari 27 itu diimpor atau dibangun di gelombang ini.

Satu-satunya pengecualian platform yang **bukan** dispositioned adalah `.github/ISSUE_TEMPLATE/skill-gap.yml` → MISSING di D (`DM10-docs-meta-platform.md:109,111`). Ini **issue-template** umpan-balik skill, bukan workflow; celah `.github` persis satu file ini, dan pembangunannya adalah irisan E-06 (bukan E-01). Token penentu E-01: `27` + `skill-gap.yml`.

## 3. Docs host — scope impor tunggal

Satu-satunya scope impor docs adalah **7 docs host-agnostic** (`DM10-docs-meta-platform.md:58`), yang dibangun sebagai dokumen baru di `docs/agent-skills/` pada E-03/E-04:

1. `docs/adoption-guide.md`
2. `docs/advanced-per-agent-configuration.md`
3. `docs/agents.md`
4. `docs/comparison.md`
5. `docs/developer-onboarding.md`
6. `docs/getting-started.md`
7. `docs/skill-anatomy.md`

**10 docs setup-host lain tidak diimpor** (`DM10-docs-meta-platform.md:41-54`): `docs/antigravity-setup.md`, `docs/codex-setup.md`, `docs/commandcode-setup.md`, `docs/copilot-cli-setup.md`, `docs/copilot-setup.md`, `docs/cursor-setup.md`, `docs/gemini-cli-setup.md`, `docs/opencode-setup.md`, `docs/windsurf-setup.md`, dan tangkapan `docs/other-hosts.md`. Penolakan ini permanen untuk gelombang ini: panduannya mendokumentasikan host yang bukan Hermes.

Catatan kejujuran label (DP-E E-01 amendemen): kesepuluh docs itu **tetap MISSING pada register DM13** — disposisi Planning ini bukan `DISPOSITIONED-BY-PLATFORM` (label itu hanya untuk platform-manifests, `DM10-docs-meta-platform.md:18`). Re-audit checker kelak yang memutuskan label ulang, bukan dokumen ini.

## 4. Format-gate — token keputusan

Token keputusan format-gate: **TOLAK untuk gelombang ini** (DP-E §2.1, bertahan pasca C-DP-E; diratifikasi sebagai butir 7 di §5).

- Bukti ketiadaan: pada 51 workflow, `ruff format` = 0 dan `oxfmt --check` = 0; Python hanya `ruff check --config ruff.toml .` yang blocking (`lint.yml:110-113`); JS `oxfmt` hanya jalur tulis/`pnpm run fix` pasca-merge ke main dengan `continue-on-error: true` (`js-autofix.yml:79-84`).
- Alasan: baseline drift format whole-repo tidak diketahui besarnya; mengadopsinya berarti reformat massal satu PR raksasa di tengah gelombang adopsi, atau main merah sampai backlog selesai. Preseden repo untuk backlog historis adalah ratchet/diff (ty hanya error-baru-produksi, `lint.yml:175-194`), bukan palu whole-repo.
- Trigger buka-ulang (eksplisit, kumulatif): (1) U24 ditutup dengan pencarian tuntas bercakupan dinyatakan, **dan** (2) ada irisan pengukuran non-blocking terpisah yang melaporkan jumlah file menyimpang per-bahasa, **dan** (3) bentuknya scoped-diff meniru gerbang ty (`lint.yml:175-194`), **dan** (4) bila ia masuk required-set, ia memotong lewat E-Q1 S1 + bump di E-Q3. Di luar itu statusnya tetap K TAK-ADA — penolakan sadar, bukan kelupaan.

## 5. Ketujuh keputusan komandan D: (sudah diputus)

Sumber: `docs/comms/00-MASTER-STATUS-D.md:60` — "Keputusan komandan D: (7 butir — semua rekomendasi diterima)". Ketujuh butir dicatat di sini persis sebagai keputusan yang kini sudah diputus (bukan rekomendasi terbuka):

| # | Keputusan komandan D: | Isi |
|---|---|---|
| 1 | **A1 flatten-lock** | Spek 4-subdir dipertahankan, file diratakan ke dir pemilik, pola observability. |
| 2 | **A2 pilot batch A** | DP-A6 pilot Red Flags batch A dulu, sebelum A7/A8. |
| 3 | **A3 merge REGISTRY:35** | Merge per `REGISTRY.md:35`: kanonik TDD D: dipertahankan, isi unik FW di-merge (baris `REGISTRY.md:35` adalah entri MERGED `test-driven-development`). |
| 4 | **A5 router keywords** | Kompensasi Tier-0 via `route_intent` router keywords, desc tetap ≤60 (bukan desc panjang). |
| 5 | **D1 persona disetujui** | Parameter `persona` DISETUJUI (reserved-set pasca F1 C-DP-B, gerbang B-PC-01→02 terbuka). |
| 6 | **baseline ukur langkah-0** | Baseline evals ukur langkah-0: ambang 95 FW TIDAK diwarisi; ambang diputus dari angka terukur. |
| 7 | **format-gate ditolak gelombang ini** | Format-gate memblokir ditolak gelombang ini (ratifikasi DP-E §2.1; buka ulang hanya via trigger §4 di atas: tutup U24 + ukur non-blocking + scoped-diff). |

Catatan terkait (bukan butir ketujuh): ekstraksi 15 prompt.md plugin **tidak diratifikasi — tetap deferred** (default plan DP-D; `docs/comms/00-MASTER-STATUS-D.md:60`).

## 6. No-touch enam file root (gerbang hash E-01)

Keenam file root berikut adalah milik Hermes D: dan **tidak disentuh** oleh irisan ini dalam bentuk apa pun (DP-E E-01: bukti no-touch). Hash SHA-256 prefix-8 yang menjadi acuan gerbang adalah milik DM10 Tabel 3 (`DM10-docs-meta-platform.md:88-94`) sebagaimana diperbarui F6 C-DP-E untuk `.gitattributes`:

- `AGENTS.md` — `85bad1f4`
- `.gitattributes` — `03be9acd`
- `.gitignore` — `caf6b7d6`
- `CONTRIBUTING.md` — `1ef3d020`
- `LICENSE` — `15557f58`
- `README.md` — `d64434df`

Perubahan apa pun pada keenamnya oleh irisan ini adalah temuan checker yang sah. Dokumen keputusan ini dibaca sebagai izin menimpa root hanya bila kalimat no-touch ini diabaikan — mitigasinya adalah gerbang hash yang dijalankan builder dan direproduksi checker (laporan builder DB-E01).

## 7. Lampiran E-02 — token U20 dan tabel varian U19 (ditulis irisan E-Q2)

> **Sumber:** probe E-02 (`docs/comms/reports/DB-E02-build.md` §1.1/§2.0/§3) dan verdict checker-nya (`docs/comms/reports/C-DB-E02-checker.md`, APPROVE-scoped; E-02 checker-closed). Lampiran ini adalah mandat irisan E-Q2 (keputusan main, `docs/comms/00-MASTER-STATUS-D.md:97` butir 2): guard permanen `scripts/ci/check_agent_skills_surface.py` membaca token dan tabel di seksi ini — token hilang atau ambigu membuat guard merah (fail-closed).
> **Varian parsial:** plan lama membunyikan STOP pra-dispatch untuk dokumen parsial (DP-E varian (c)); keputusan main menggantikannya dengan revisi *extend-counterparts* untuk E-03 (`docs/comms/00-MASTER-STATUS-D.md:97` butir 1) — dokumen ditulis berbasis padanan parsial D + struktur framework, tanpa duplikasi diam-diam, coverage H2 diverifikasi pada padanan/path tombak per F4. E-04 tetap ditahan dengan perlakuan yang sama saat dispatch. Guard E-Q2 menerapkan semantik keputusan main ini, bukan STOP plan lama.

### 7.1 Token keputusan U20 (tepat satu)

```
U20-RESULT: NO-FALLBACK
```

Qualifier scope wajib (temuan F2 checker E-02): token `NO-FALLBACK` di atas terbukti pada **kode loader** (eksekusi fungsi produksi read-only `_collect_skill_candidates` atas root `skills/` repo — token nama-file tunggal → `[]`, `_serve_skill_file` terkunci pada `skill_root`; kontrol positif nama skill pemilik terdeteksi), **bukan** perilaku runtime profil Hermes terprovisioning — keluarga runtime U02/U03 (`DM13-synthesis-lexicon-freeze.md:171-172`) tetap terbuka dan tidak diklaim tertutup oleh token ini.

Cabang aktif guard `references` dengan token ini adalah keluarga `NO-FALLBACK*` (mencakup token exact di atas dan `NO-FALLBACK-BY-DEFAULT`): resolusi-relatif wajib 21/21 pasangan (skill penyitir, file) + identitas-hash badan tiap salinan per-skill = kanonis pemiliknya pada peta `skills/agent-skills/REGISTRY.md:45-56` §2. Cabang informasional tidak aktif.

### 7.2 Tabel varian U19 per dokumen (7 dokumen host-agnostic)

Verdict per baris persis tabel DB-E02 §1.1 (0 lengkap, 4 parsial, 3 tidak-ada-padanan). Kolom varian dibaca guard untuk memilih subcheck `docs` per dokumen.

| Dokumen | Varian U19 | Path padanan | Irisan pemilik |
|---|---|---|---|
| `skill-anatomy.md` | parsial | `apps/docs/content/en/developer-guide/creating-skills.md` | E-03 extend-counterparts (keputusan main di atas) |
| `getting-started.md` | parsial | `apps/docs/content/en/getting-started/quickstart.mdx` | E-03 extend-counterparts (keputusan main di atas) |
| `agents.md` | parsial | `apps/docs/content/en/user-guide/features/personality.md` | E-04, ditahan — perlakuan extend-counterparts yang sama saat dispatch |
| `adoption-guide.md` | tidak-ada-padanan | — | E-04 tulis baru varian (a) |
| `developer-onboarding.md` | parsial | `apps/docs/content/en/developer-guide/contributing.md` | E-04, ditahan — perlakuan extend-counterparts yang sama saat dispatch |
| `advanced-per-agent-configuration.md` | tidak-ada-padanan | — | E-04 tulis baru varian (a) |
| `comparison.md` | tidak-ada-padanan | — | E-04 tulis baru varian (a) |

### 7.3 Catatan U21 (sitasi probe, bukan token guard)

Engine `DEFINITION_OF_DONE` terbukti ada (`agent/agent_skills_quality.py:224`; klaim `REGISTRY.md:49` benar, koreksi kondisional E-05 tidak terpicu). Klaim versi `Requires Hermes v2.1.32` tidak berlandaskan sumber versi Hermes (`pyproject.toml:7` = `0.0.0`) → kalimat wajib dihapus di E-05 pada kanonis dan salinannya (DB-E02 §3; C-DB-E02 §3). Rujukan bukti: `docs/comms/reports/DB-E02-build.md` dan `docs/comms/reports/C-DB-E02-checker.md`.

---

## Addendum pasca-E-01 (presence restoration, perintah komandan "100% full 1:1")

Tabel §1 di atas (baris 21-22) mencatat TOLAK untuk `CLAUDE.md` dan
`plugin.json` root pada saat E-01. Sesudahnya, atas perintah komandan
"semua ada sampai 100% full 1:1", ketiga artefak presence-restoration
ditempatkan byte-identik ke FW dan berlabel INERT (bukan mekanisme hidup):

- `CLAUDE.md` (root) — byte-identik FW (SHA-256 `36e753dd…`); inert karena
  ter-shadow `AGENTS.md` dalam urutan kandidat loader
  (`agent/prompt_builder.py` `_load_agents_md or _load_claude_md`).
- `plugin.json` (root) — byte-identik FW (SHA-256 `f7684d7d…`); inert karena
  discovery hanya memindai direktori bundled/user/`.hermes/plugins`.
- `.agents/plugins/marketplace.json` — byte-identik FW (SHA-256 `6CC4446B…`);
  inert (tak ada pembaca di kode D); validator versions kini 5/5.

Addendum ini tidak mengubah keputusan E-01 untuk 6 root-meta tabrakan
(ADOPT-D tetap). Bukti inventaris: `docs/comms/reports/A6-rootmeta-inventory-now.md`.

Catatan label arsip (temuan A8): salinan setup-host di
`docs/agent-skills/setup/` hadir byte-identik sebagai arsip historis
(`setup/README.md` menyatakannya arsip), sementara §3 di atas mencatat
penolakan impor aktif — label tidak selaras; kehadiran arsip ≠ impor aktif.
