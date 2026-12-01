# Peta arsitektur

`ai-term` memanggil `system_logic/core/config.py:load_config` sebelum `system_logic/app/bridge.py:dispatch`. Dispatcher memilih `ask`, `cmd`, `ai`, `toolkit`, atau `xray` lewat import tertunda. Fungsi di `fish/functions/*.fish` meneruskan argumen ke CLI.

| Lokasi | Tanggung jawab |
| --- | --- |
| `system_logic/core/` | Konfigurasi, path data, memori, storage JSON/SQLite, routing backend, keamanan perintah, eksekusi. |
| `system_logic/backends/` | Ollama lokal dan provider API; `core/routing.py` mengimpor backend secara tertunda, backend memakai `core/utils.py`. |
| `system_logic/terminal/` | ANSI, input dan output terminal. |
| `system_logic/commands/ask/`, `cmd/` | Tanya jawab dan usulan perintah; memakai routing/backend, UI, memori, dan catatan error. `cmd` memeriksa keamanan sebelum eksekusi. |
| `system_logic/commands/ai/subcommands/` | `registry.py` mengimpor `run`, `help`, `status`, `models`, `mon`, `gitx` saat import pertama; `ghx` dapat tidak ada. `mon` meliputi dashboard, collectors, sentinel, penyimpanan. |
| `system_logic/commands/toolkit/` | Unduhan, inspeksi URL, speed test. |
| `system_logic/commands/xray/` | `command.py:MODULES` memetakan empat nama publik ke string modul (`osint`, `steg`, `file_forensics`, `net`); import terjadi saat command dipanggil. Hasil dinormalisasi/dicetak sebelum AI atau ekspor opsional. `export.py` mengelola opsi, format, dan path ekspor; `command.py` tetap mengekspor nama-nama sebelumnya. |

**Kontrak implisit:** urutan import/registrasi, nama modul pada string import, target mock di `tests/`, opsi dan exit code CLI, serta efek terminal tidak boleh berubah tanpa tes perilaku. `ask` oneshot menggunakan streaming; chat memakai native scrollback, bukan alt-screen/clear-screen. Lihat [catatan XRAY](docs/ai-docs/xray/README.md).

**Path persisten:** `system_logic/core/paths.py` menetapkan `~/.config/ai-term/` untuk config, memory, last_error, run_profile, history, MON, dan ekspor XRAY; MON memakai `mon_data/history.db`, `mon_locks/history.lock`, serta migrasi `mon_history.json` lama. `run/const.py` menetapkan `run_history.json`; toolkit memakai `~/Downloads/toolkit/`. Jangan ubah lokasi/schema atau memicu migrasi dalam tes yang belum terisolasi.

Bukti dan risiko: [rencana struktur](docs/exec-plans/architecture-20261130/structure-proposal.md). Tidak ada manifest dependency/CI terdeteksi; beberapa dependensi impor dan executable OS bersifat opsional. Graf statis tidak membuktikan tidak adanya referensi runtime.
