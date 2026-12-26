# Reference — arsip workflow host-asing (bukan workflow aktif)

Direktori ini adalah arsip referensi workflow milik host asing dari framework `agent-skills`. File-file di sini **bukan workflow aktif** dan tidak dijalankan CI Hermes; workflow aktif CI Hermes ada di `.github/workflows/` pohon ini.

Isi:

- `workflows/test-plugin-install.yml` — salinan byte-identik dari `.github/workflows/test-plugin-install.yml` di framework (workflow instalasi/validasi plugin host Claude, termasuk langkah `claude plugin install agent-skills@addy-agent-skills --scope user`). Ditaruh di sini sebagai referensi kehadiran saja, sengaja **tidak** di `.github/workflows/` D agar tidak aktif di CI Hermes.
