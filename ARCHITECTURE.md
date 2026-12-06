# Peta arsitektur

`ai-term` memanggil `system_logic/core/config.py:load_config` sebelum `system_logic/app/bridge.py:dispatch`. Dispatcher memilih `ask`, `cmd`, `ai`, `toolkit`, atau `xray` lewat import tertunda. Fungsi di `fish/functions/*.fish` meneruskan argumen ke CLI.

| Lokasi | Tanggung jawab |
| --- | --- |
| `system_logic/core/` | Konfigurasi, path data, memori, storage JSON/SQLite, routing backend, keamanan perintah, eksekusi. |
| `system_logic/backends/` | Ollama lokal dan provider API; `core/routing.py` mengimpor backend secara tertunda, backend memakai `core/utils.py`. |
| `system_logic/terminal/` | ANSI, input dan output terminal. |
| `system_logic/commands/ask/`, `cmd/` | Tanya jawab dan usulan perintah; memakai routing/backend, UI, memori, dan catatan error. `cmd` memeriksa keamanan sebelum eksekusi. |
| `system_logic/commands/ai/subcommands/` | `registry.py` mengimpor `run`, `help`, `status`, `models`, `mon`, `gitx` saat import pertama; `ghx` dapat tidak ada. `mon` meliputi dashboard, collectors, sentinel, penyimpanan. |
| `system_logic/commands/toolkit/` | Unduhan langsung, media yt-dlp, konversi gambar/PDF lokal, OCR, dan utilitas lama. `image_command.py` memakai `backends/api_image.py` khusus 9Router, terpisah dari `ask`/provider teks. |
| `system_logic/commands/xray/` | `command.py:MODULES` memetakan empat nama publik ke string modul (`osint`, `steg`, `file_forensics`, `net`); import terjadi saat command dipanggil. Hasil dinormalisasi/dicetak sebelum AI atau ekspor opsional. `export.py` mengelola opsi, format, dan path ekspor; `command.py` tetap mengekspor nama-nama sebelumnya. |

**Kontrak implisit:** urutan import/registrasi, nama modul pada string import, target mock di `tests/`, opsi dan exit code CLI, serta efek terminal tidak boleh berubah tanpa tes perilaku. `ask` oneshot menggunakan streaming; chat memakai native scrollback, bukan alt-screen/clear-screen. Lihat [catatan XRAY](docs/ai-docs/xray/README.md).

**Path persisten:** `system_logic/core/paths.py` menetapkan `~/.config/ai-term/` untuk config, memory, last_error, run_profile, history, MON, dan ekspor XRAY; MON memakai `mon_data/history.db`, `mon_locks/history.lock`, serta migrasi `mon_history.json` lama. `run/const.py` menetapkan `run_history.json`; toolkit memakai `~/Downloads/toolkit/`. Jangan ubah lokasi/schema atau memicu migrasi dalam tes yang belum terisolasi.

Bukti dan risiko: [rencana struktur](docs/exec-plans/architecture-20261130/structure-proposal.md). Tidak ada manifest dependency/CI terdeteksi; beberapa dependensi impor dan executable OS bersifat opsional. Graf statis tidak membuktikan tidak adanya referensi runtime.

## Penempatan dan perubahan struktur

- `system_logic/` hanya source runtime; `tests/` menampung tes/fixture dan menggunakan mock jaringan. Nama modul Python sesuai path import; registrasi dinamis dan patch string adalah kontrak.
- `dev_tools/archive/` menyimpan skrip eksperimen/perbaikan historis, termasuk `fix_streaming.py` (mengubah source) dan `scratch_test_api.py` (memanggil API). Jangan jalankan untuk memvalidasi struktur. Tes pager dipindah ke `tests/test_less_stream.py` dan memeriksa input/argumen `less` tanpa menjalankan subprocess.
- `docs/reports/legacy/` menyimpan laporan fase yang bukan spesifikasi terkini; `docs/exec-plans/` menyimpan rencana, manifest, dan log yang menjadi sumber progres; `docs/xray/` dan `docs/ai-docs/xray/` masih dipisah sebagai blueprint vs catatan implementasi. Jangan gabung tanpa audit tautan.
- `docs/guide/index.html` memuat `update_checkpoints/*.js` relatif; cek semua sumber skrip saat memindahkan aset. `archive/ai_logic.zip` adalah backup historis, bukan runtime. `graphify-out/` dan `.codebase-memory/` adalah snapshot tooling yang mungkin menyimpan path lama; cache terlacak tidak boleh dihapus atau ditulis ulang tanpa penilaian tool/identitas.
- Perubahan struktur: catat mapping lama→baru, periksa referensi path/import/dynamic registration, lalu bandingkan jumlah tes ditemukan, hasil suite, `mypy`, `compileall`, bantuan CLI dan status Git sebelum commit. Pertahankan data di home pengguna; jangan mengubah `core/paths.py` demi merapikan repo.

`pytest.ini` membatasi unit discovery ke `tests/`; test pager memakai `Popen` dan waktu palsu. `tests/test_repository_layout.py` memeriksa file root Git-tracked dan path aset panduan. Dua indeks di root adalah keluaran tooling: Graphify `graphify update <repo> --no-cluster` dan indeks codebase-memory dengan persistence. Snapshot lama Graphify dipertahankan sebagai backup bertanggal; Graphify menyimpan path root absolut host ini dan melaporkan tiga JSON tanpa node, sementara parser HTML codebase-memory hanya parsial. Jangan menganggapnya jaminan kelengkapan runtime.
