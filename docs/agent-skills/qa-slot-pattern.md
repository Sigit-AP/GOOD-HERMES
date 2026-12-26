# Pola Slot QA — Kontrak Registrasi Lane/Guard/Test

> **Sifat:** dokumen *pola* (DP-E, irisan E-Q1). Dokumen ini membekukan **cara mendaftarkan**
> pekerjaan QA baru ke gerbang repo Hermes — bukan isi irisan gugus mana pun. DP-A..DP-D
> merujuk pola ini; isi lane/guard/test milik mereka adalah ranah mereka. Penegak kontrak
> dokumen ini adalah meta-test `tests/ci/test_qa_slot_contract.py`.
> **Sumber anatomi:** dibaca own dari kode nyata repo ini (`ci.yaml`, `required_results.py`,
> `scripts/check`, workflow pendukung) — sitasi `file:line` di bawah adalah titik ceknya.

Nama check wajib (versi terdokumentasi pola ini): `All required checks pass (v3)`

Baris di atas adalah satu-satunya jangkar string versi dokumen ini. Meta-test E-Q1(c)
mengikat baris itu ke nama check aktual di `.github/workflows/ci.yaml` (job
`all-checks-pass`). **Bump versi (bila required-set bertambah) mengubah string itu di
`ci.yaml` dan di baris ini dalam irisan yang sama** — lihat S1 langkah (vi) dan akhir E-Q3.

## Aturan pakai

Tiap registrasi baru memilih **tepat satu** tipe slot (S1–S6) dan wajib menyertakan di PR-nya:

- tipe slot + nama lane/guard/suite yang didaftarkan;
- **semantik skip**: kapan pekerjaan ini boleh ter-skip dan kapan skip harus menggagalkan gate;
- perkiraan biaya (fakta repo: timeout per-file default runner test adalah 300s);
- **cermin lokal**: perintah lokal yang setara (`just check` / `just test …`);
- khusus S1: baris kandidat bump versi (langkah vi di bawah).

Slot termurah yang cukup selalu didahulukan: guard lokal (S2/S3/S4) sebelum lane orkestrator
baru (S1). S1 hanya untuk pekerjaan mahal/terisolasi yang memang harus jadi lane wajib PR.

## S1 — Lane orkestrator `workflow_call` (mahal/terisolasi)

Urutan wajib **enam langkah** (adjudikasi C-DM12, tersustained C-DP-E):

1. **(i) Output classifier diterbitkan dan dinyatakan.** Lane baru diterbitkan
   `scripts/ci/classify_changes.py` dan dinyatakan sebagai output composite action di
   `.github/actions/detect-changes/action.yml:14-77` (pola
   `value: ${{ steps.classify.outputs.<lane> }}`).
2. **(ii) Mapping output di job `detect`.** Tambah mapping di blok `outputs` job `detect`
   (`.github/workflows/ci.yaml:78-98`). Step `gate-lanes` meneruskan semua kunci secara
   generik (`.github/workflows/ci.yaml:136-143`) — tidak ada perubahan loop yang perlu.
3. **(iii) Blok job pemanggil.** Tiru preseden `tests` (`.github/workflows/ci.yaml:155-166`):
   `needs: detect`, `if:` atas output lane baru, `uses: ./.github/workflows/<baru>.yml`.
   Workflow baru **wajib** punya trigger `workflow_call`.
4. **(iv) Agregat.** Daftarkan job baru di `needs` `all-checks-pass`
   (`.github/workflows/ci.yaml:334-347`, 12 lane existing di luar `detect` saat pola ini
   dibekukan). Kegagalan/timeout job baru dengan sendirinya menggagalkan gate.
5. **(v) Registrasi skip-terpilih.** Bila lane ini terpilih-detect tetapi ter-skip harus
   **gagal** di PR non-release, masukkan job-nya ke `_UPDATE_CONSUMER_LANES`
   (`scripts/ci/required_results.py:54-60`; logika skip `required_results.py:76-88`).
   Tanpa langkah ini skip-nya lolos sebagai `allowed_skips` di run non-release.
6. **(vi) Kandidat bump versi — eksekusi ditunda ke E-Q3.** Registrasi S1 **mencatat**
   kandidat bump pada PR-nya; bump aktual nama check (naik satu versi) + sinkron ruleset
   **hanya terjadi satu kali per gelombang di irisan tunggal E-Q3**, bukan per-registrasi
   (harmonisasi F6: satu bump per gelombang; mandat teks asal
   `.github/workflows/ci.yaml:321-327` "when the required set gains a job … bump the
   version here and in the protect-main ruleset in the same rollout"). Risiko jendela
   PR-lama selama gelombang diterima sadar dan wajib ditutup E-Q3 sebelum klaim
   *enforced* apa pun. Bila nol lane S1 baru dalam gelombang: tidak ada bump sama sekali.

**Peringatan nama:** lane berprefix `e2e` otomatis dikunci mati di PR/push oleh
`gate-lanes` (`.github/workflows/ci.yaml:134,137-138`) — pilih nama dengan sadar.

## S2 — Guard murah repo-wide (default termurah)

Satu nama baru di `_GUARDS` (`scripts/check:109-131`) + skrip pelaksananya mengikuti pola
`scripts/ci/check_<nama>.py`. Bila guard-nya anggota lane `lint`, tambahkan namanya pada
daftar `--only` di `.github/workflows/lint.yml:73-75`. Bila harus jalan juga pada PR
docs-only yang melewati lane python (classifier menempatkan `docs/` di `_PY_SKIP`),
pasang sebagai step `repo-guards.yml` pola `!cancelled()` bare-checkout
(`.github/workflows/repo-guards.yml:84-87`, urutan bare-checkout-dulu
`repo-guards.yml:18-20`) **dan** tetap daftarkan di `_GUARDS` sebagai cermin lokal
("green local = green lint lane", `scripts/check:13-14`; nama tak dikenal pada `--only`
= error, bukan hijau kosong, `scripts/check:275-284`). Langkah file-tulis wajib di
`$RUNNER_TEMP`, bukan checkout (`.github/workflows/repo-guards.yml:15-16`).

## S3 — Suite Python di `tests/`

Subdirektori baru di bawah `tests/` masuk `testpaths` (`pyproject.toml:802`) dan ikut
`just test-all` (`justfile:102-105`, dipanggil lane `tests`); tanpa workflow baru.
Marker `integration`/`live` dikeluarkan dari run default (`pyproject.toml:815`) — suite
yang butuh keduanya **bukan** S3 (ia S5).

## S4 — Unit JS `check:*`

Skrip `check:*`/`check` di `package.json` workspace pemilik; penemuan otomatis
(`.github/scripts/run-workspace-checks.mjs:1-10`), biaya shard opsional di `UNIT_COSTS`
(`.github/scripts/run-workspace-checks.mjs:39-52`); `js-tests.yml` tidak diubah.

## S5 — Terjadwal/dispatch non-PR

Trigger `schedule` + `workflow_dispatch`, **di luar** `needs` agregat secara disadari.
Pola preseden: `live-providers.yml:103-107` (`-m live` + `--junitxml`, secret-gated).
Inilah slot default untuk `eval-sebagai-gate-PR` bila pemiliknya tidak membuktikan
biaya/runtime muat di PR — keputusan isi milik pemilik simpul, prosedur ini milik pola.

## S6 — Composite action

`.github/actions/<nama>/action.yml` meniru `detect-changes`/`setup-pm` bila setup/cleanup
lintas-lane dibutuhkan. Composite action adalah penampung setup, **bukan gerbang sendiri**.

## Tabel disposisi K per-fungsi (14/14)

Status fungsi per survei DM12; kolom kanan adalah disposisi pola ini (pasca-amendemen F5 —
tiga sel SEBAGIAN yang sebelumnya hilang tanpa disposisi kini ditutup eksplisit):

| # | Fungsi penampung K | Status | Disposisi pola ini |
|---|---|---|---|
| 1 | Node validator statik (Python) terdaftar sebagai gate bernama | SIAP | S2 lane `lint` (`scripts/check` + `--only` `lint.yml:73-75`) |
| 2 | Node validator statik (repo-wide, murah) | SIAP | S2 step `repo-guards.yml` bare-checkout |
| 3 | Node validator JS/TS (unit `check:*` baru) | SIAP | S4 (penemuan otomatis `run-workspace-checks.mjs:1-10`) |
| 4 | Suite test baru sebagai gate (Python) | SIAP | S3 subdir `tests/` ikut `testpaths` (`pyproject.toml:802`) |
| 5 | Suite test baru sebagai gate (JS) | SIAP | S4 skrip `test`/`check:test:*` per-workspace |
| 6 | Lane baru di gerbang wajib PR | SIAP | S1 + bump gelombang tunggal di E-Q3 (langkah vi) |
| 7 | Composite action penampung (setup/cleanup) | SIAP | S6 |
| 8 | Meta-test atas struktur workflow | SIAP | Meta-test kontrak ini (`tests/ci/test_qa_slot_contract.py`) + meta-test existing |
| 9 | Eval runner terjadwal/dispatch (secret-gated, di luar PR) | SIAP-SEBAGIAN | S5 disediakan (pola `live-providers.yml:103-107`); isi runner milik pemilik simpulnya, ditunda ke simpul itu |
| 10 | Eval runner sebagai gate PR wajib | TAK-ADA | Ditunda ke pemilik simpul; prosedur masuknya S5 (default) atau S1 bila muat PR |
| 11 | Gate format memblokir (Python/JS) | TAK-ADA | **TOLAK** gelombang ini (keputusan format-gate di dokumen keputusan E-01; trigger buka-ulang eksplisit di sana) |
| 12 | Gerbang keamanan terjadwal | SIAP-SEBAGIAN | Diterima apa adanya; pengetatan ditunda di luar gelombang. OSV detection-only (`fail-on-vuln` disabled) + CodeQL mingguan tidak masuk agregat PR gelombang ini; menaikkan `fail-on-vuln`/menjadikannya gate merge = keputusan pemilik keamanan. Bila dibuka kelak: S5 (tetap terjadwal) atau S1 (→ bump E-Q3) |
| 13 | Gerbang lokal pra-push setara CI | SIAP-SEBAGIAN | Diterima **SEBAGIAN** apa adanya (scoped-diff), bukan paritas-penuh. Jalur cepat hanya changed-files dan cek di luar covered-set dilaporkan `not run:`; "cermin lokal" pada kontrak ini berarti mekanisme scoped itu (`just check`/`scripts/pre_push.py`), dengan CI sebagai penegak akhir (hook dapat dilewati `--no-verify`). Paritas penuh lokal↔CI ditolak untuk gelombang ini |
| 14 | Verifikasi artefak instalasi | SIAP-SEBAGIAN | Ditunda (tidak dibangun gelombang ini). Preseden yang ada hanya stamp bootstrap yang sangat spesifik; bila gugus pemilik artefak membutuhkannya, registrasinya lewat S2 (skrip `verify-*`/`check_*` baru pola preseden itu) dan isinya milik gugus tersebut |

## Versi, ruleset, dan label klaim yang sah (U23)

- Kalimat pola tentang ruleset adalah **teks mandat** di `ci.yaml:321-327`, bukan bukti
  ruleset aktual. Jalan penutupnya (API GitHub rulesets & check-runs) berada **di luar
  repo** dan dieksekusi admin GitHub pada E-Q3 — pola ini tidak menyembunyikan label itu.
- Sampai sinkron ruleset terbukti via API, status klaim yang sah untuk lane S1 mana pun
  hanyalah: `terdaftar-di-kode, ruleset-UNVERIFIED`.
- Bump tunggal per gelombang (S1 langkah vi) dieksekusi E-Q3 bersama pembaruan string
  versi pada baris jangkar di atas; meta-test E-Q1(c) mengikat keduanya.

## Penegak kontrak

`tests/ci/test_qa_slot_contract.py` mengassert atas struktur nyata `ci.yaml` +
`scripts/ci/required_results.py` + `scripts/check` + `lint.yml` (bukan isi gugus lain):
(a) tiap job di `needs` agregat punya blok `uses:` (pengecualian tertulis hanya `detect`);
(b) tiap kunci `_UPDATE_CONSUMER_LANES` adalah job yang benar-benar ada, satu arah —
kelalaian memasukkan lane S1 baru ke daftar itu adalah ranah audit arah-sebalik E-Q3;
(c) string versi baris jangkar dokumen ini sama dengan nama check aktual di `ci.yaml`.
Meta-test pendamping yang sudah ada: `tests/ci/test_workflow_job_graph.py`,
`tests/ci/test_required_results.py`, `tests/ci/test_tree_guard_routing.py`,
`tests/ci/test_combined_check_jobs.py`.
