# Rencana audit arsitektur — 2026-11-30

Status: SELESAI. Catatan di bawah mempertahankan keadaan historis saat perencanaan. Baseline arsitektur yang diterima: `3e14c27d3359c79908cbab7bdb4e99fad8796b6b`; checkpoint awal: `68f8cd3337dc76ad09e25d317c780f18480d87ee`.

## Peta sistem dan kontrak

- Entry: `ai-term` memuat konfigurasi lalu `system_logic/app/bridge.py:dispatch` memilih `ask`, `cmd`, `ai`, `toolkit`, `xray` melalui import tertunda. `fish/functions/*.fish` membungkus CLI terpasang. Root help sengaja exit 2; xray/ai help exit 0.
- `ai` → `system_logic/commands/ai/subcommands/registry.py` mengimpor `.<name>.command` saat registry pertama kali diimpor; daftar berurutan `run,help,status,models,mon,gitx,ghx`; ImportError dilewati. `status/collectors.py` menggunakan `__import__` untuk probe dependensi.
- `xray` → `system_logic/commands/xray/command.py:MODULES` memetakan nama publik ke empat string modul lalu `importlib.import_module` pada pemanggilan; hasil runner dinormalisasi, dicetak, baru opsi AI dan ekspor dijalankan. Jangan ganti urutan ini.
- `ask`/`cmd` memakai `core/routing.py`, backend lokal/API, terminal ANSI, memori dan pencatatan error; `mon` memakai SQLite dan migrasi JSON lama saat inisialisasi lazy; `run` mengatur profil serta eksekusi proses. `core/paths.py` mengikat file persisten di `~/.config/ai-term`, unduhan di `~/Downloads/toolkit`. Jangan memindahkan data atau mengganti schema.
- Dependensi internal hasil AST: app→commands (5), app→terminal (1), commands→core (32), terminal (30), backends (14), core→backends (3), backends→core (2). Graf panggilan terindeks melaporkan 0 siklus, tetapi bukan bukti tak ada siklus import/runtime. Dependensi eksternal yang terdeteksi termasuk psutil, prompt_toolkit, aiohttp, aiohttp_retry, rich, Pillow, magic, phonenumbers, stegano; modul opsional dan executable OS perlu divalidasi per alur. Tidak ada manifest dependency/CI terdeteksi. Import kondisional, mock target pada tests, path fish, dan dokumen XRAY adalah referensi implisit.

## Baseline terukur

- `pytest -q --disable-warnings`: 16 gagal, 307 lulus, 2 warning, 6 subtests lulus; exit 1. Kegagalan mencakup simbol terminal `alt_screen_enter`/`clear_screen` tidak tersedia untuk mock lama, fallback `ask`, `translate_api_error` tidak terdefinisi pada `cmd`, dan ekspektasi UI lama. Log lengkap: `/tmp/ai-term-architecture-pytest-full.log`.
- `python -m compileall -q ai-term system_logic tests`: exit 0.
- `mypy system_logic --follow-imports=silent`: 5 error dalam 3 file, exit 1. Log: `/tmp/ai-term-architecture-mypy-baseline.log`; `ruff` tidak terpasang.
- `./ai-term --help`: exit 2; `./ai-term xray --help`: exit 0; `./ai-term ai help`: exit 0. Output: `/tmp/ai-term-architecture-{help,xray,ai}-baseline.log`.
- Belum menguji mode chat interaktif, Ollama/Gemini, jaringan, perangkat, shell execution, MON live, dan file system sampingannya; tidak mengklaim ekuivalensi perilaku itu. Tidak menjalankan fitur berisiko atau yang memerlukan kredensial.

## Kandidat deepening dan pemetaan (semua bersyarat)

1. **Dokumentasi batas modul (kuat, rendah).** `ai-term`, `system_logic/app/bridge.py`, `system_logic/commands/ai/subcommands/registry.py`, `system_logic/commands/xray/command.py` → path tetap; tambahkan codemap singkat di `ARCHITECTURE.md` dan instruksi `AGENTS.md` hanya setelah persetujuan. Interface CLI sekarang tetap; tidak mengubah kode. Verifikasi: peta rute, shell wrapper, git diff dan smoke tests.
2. **Seam `ask` antara command dan UI (layak dieksplorasi, tinggi).** `system_logic/commands/ask/{command.py,ui.py,prompts.py}` → tetap pada path yang sama; hanya konsolidasi terukur bila ada tes karakterisasi terminal/chat dan baseline hijau. Perpindahan fisik: tidak diusulkan. Risiko: output ANSI, patch target, mode plain, interrupt, fallback API→lokal dan penyimpanan memori. Jangan menghapus unit test lama sebelum terbukti cakupan pengganti setara.
3. **Seam XRAY command, runner, exporter (layak dieksplorasi, sedang-tinggi).** `system_logic/commands/xray/{command.py,html_exporter.py,modules/*.py}` → tetap pada path saat ini; pertimbangkan pengorganisasian internal hanya setelah snapshot opsi/urutan hasil-ekspor tersedia. Risiko: string import dinamis, opsi CLI dan urutan side effect. Tidak mengusulkan penghapusan file.
4. **Seam dashboard MON dan collectors (spekulatif, sangat tinggi).** `system_logic/commands/ai/subcommands/mon/{ui/dashboard.py,collectors/*.py,storage.py,sentinel.py}` → tetap; butuh fixture waktu/terminal/SQLite migrasi sebelum menyentuh loop. Risiko: interval polling, concurrency, side effect dan migrasi data.

Urutan usulan jika dipilih: dokumentasi → isolasi baseline (perbaikan kegagalan lama hanya lewat perubahan scope yang disetujui terpisah) → tes karakterisasi berizin → satu kandidat per batch. Gate setiap batch: tes penuh, compileall, mypy dengan hasil tidak memburuk, output dan exit CLI help identik, audit import string/patch target, cek siklus, review diff; smoke interaktif/eksternal hanya bila fixture aman tersedia. Bila gagal, hentikan batch, identifikasi tepat file batch dan pulihkan *hanya* perubahan batch setelah memastikan tidak menimpa perubahan pengguna; jangan `git checkout .` atau stash global. Baseline yang gagal membuat klaim behavior-preserving belum dapat diberikan.

Keputusan terbaru: pengguna menyetujui implementasi dokumentasi, remediasi baseline, dan refaktor terkontrol. Baseline remediasi dipisahkan dalam commit sendiri; [baseline-investigation.md](baseline-investigation.md) dan [structure-proposal.md](structure-proposal.md) menyimpan bukti audit lama. Batch arsitektur yang sempit: pisahkan opsi+resolusi+penulisan ekspor XRAY dari `system_logic/commands/xray/command.py` ke `system_logic/commands/xray/export.py` (XrayOptions, _export_result, _resolve_export_format, _resolve_export_path). `command.py` tetap mempublikasikan nama-nama lama lewat import; baris `handle` dan urutan normalisasi→render→AI opsional→ekspor tidak berubah. Tes kontrak untuk format/path dan ekspor JSON/TXT/HTML sudah ada (`tests/test_xray_basic.py`, `tests/test_xray_html_export.py`); tambahkan cek referensi simbol, lalu verifikasi suite penuh, mypy, compileall, smoke help. Tidak menyentuh modul scanner, data persisten atau test lama di batch arsitektur. Bila ada regresi, jangan commit batch; pulihkan hanya file batch ini. Bila selesai, pertimbangkan kandidat berikutnya hanya jika manfaat lebih besar dari risiko.

Hasil: baseline dikomit `4204f37`, pemisahan XRAY dikomit `a498ddf`; suite penuh 327 lulus, mypy dan compileall bersih, tiga help CLI identik dibanding checkpoint. Pemindahan lain ditunda karena belum ada fixture perilaku interaktif/eksternal yang cukup untuk membuktikan kesetaraan.

## Ekspansi lingkup repository — 2026-12-01

Checkpoint sebelum batch: `e5ee637`. Inventaris 500 file Git: 242 graphify-out (228 cache), 100 system_logic, 81 tests, 27 phase_reports, 17 dev_tools, 13 docs, 5 fish, 4 project_guide, 3 .codebase-memory, tiga skrip Python root, dan file konfigurasi/entry/archive. Direktori .agents/.aws/.codex kosong di worktree; cache ter-ignore dan workspace lokal jangan dihapus. Baseline discovery 327 test, suite 327 lulus (+6 subtests), mypy 0/97, compileall 0. `test_less_stream.py::test_pager` ternyata ter-collect: **jangan pindah/abaikan**, memanggil `less`/subprocess saat test. `project_guide/index.html` memakai path relatif `update_checkpoints/*.js`, perlu tetap bersama; graphify-out manifest mengikat path dan graphify-out/.graphify_root serta .codebase-memory adalah artefak tooling, tidak dipindah tanpa regenerasi/konfirmasi.

Batch R1 (aman, prioritas): `fix_streaming.py` → `dev_tools/archive/fix_streaming.py`, `scratch_test_api.py` → `dev_tools/archive/scratch_test_api.py` dengan byte sama, tanpa menjalankan skrip (yang pertama mengubah source, yang kedua menghubungi API). Ada snapshot path lama di graphify-out/manifest.json yang historis; jangan mengedit artefak itu. Verifikasi tidak ada import atau CLI binding aktif, test discovery tetap 327, suite/mypy/compileall/smoke tiga bantuan identik, check diff.

Batch R2 (sesudah R1): konsolidasikan `phase_reports/*` → `docs/reports/legacy/*` hanya jika semua referensi tekstual dan tautan diperbarui tanpa menyentuh aset HTML/JS; konten laporan byte-identik; pembuktian old/new mapping + pemeriksaan tautan. Alternatif jika referensi luar repo tidak dapat disangkal: pertahankan `phase_reports/` dan klasifikasi saja; utamakan fungsi, bukan kosmetik.

Batch R3 (governance): perbarui `AGENTS.md`, `ARCHITECTURE.md` dengan penempatan dan pembatasan yang telah terukur; tambahkan cek struktur minimal yang hanya menguji lokasi hasil relokasi yang pasti, bukan asumsi semua script lama aman. Periksa konfigurasi pytest dan .gitignore; jangan mengabaikan tracked artifacts hanya demi angka. File aplikasi, registry dinamis, fish wrapper, path persisten, archive ZIP, dan graph tooling dipertahankan bila tidak ada manfaat terukur dari pemindahan.

Selesai saat setiap batch lolos gate (test discovery, suite, mypy, compileall, smoke) lalu commit terpisah. Hentikan/rollback hanya batch gagal; tidak pernah reset seluruh worktree.

## Penutupan

Semua batch yang disetujui dan dapat diverifikasi selesai; riwayat dan hasil per batch tercatat di manifest/log. Utang teknis non-blocking: belum ada replay end-to-end untuk API, terminal interaktif, eksekusi shell, dan migrasi data persisten; indeks HTML parsial, tiga JSON Graphify tanpa node, dan pointer Graphify bersifat host-specific. Batas ini tidak menyatakan kesetaraan perilaku pada alur yang belum diuji.

