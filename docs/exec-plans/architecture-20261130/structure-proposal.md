# Eksplorasi opsi 1: dokumentasi batas modul

## Struktur sekarang → target yang disarankan

```text
ai-term                         → ai-term                         (tetap; entry CLI)
fish/functions/*.fish            → fish/functions/*.fish            (tetap; alias CLI)
system_logic/app/                → system_logic/app/                (tetap; dispatch)
system_logic/core/               → system_logic/core/               (tetap; config, paths, safety, storage, routing)
system_logic/backends/           → system_logic/backends/           (tetap; Ollama/Gemini/OpenAI candidate)
system_logic/terminal/           → system_logic/terminal/           (tetap; terminal/ANSI)
system_logic/commands/{ask,cmd,toolkit,xray}/ → path masing-masing tetap
system_logic/commands/ai/subcommands/{help,models,run,status,mon,gitx}/ → path masing-masing tetap
tests/                         → tests/                         (tetap; patch/import path terikat)
docs/ai-docs/xray/             → docs/ai-docs/xray/             (tetap)
docs/xray/                     → docs/xray/                     (tetap)
phase_reports/                 → phase_reports/                 (tetap; catatan historis)
dev_tools/archive/             → dev_tools/archive/             (tetap; jangan hapus)
project_guide/                → project_guide/                (tetap; HTML/JS)
[tidak ada]                   → AGENTS.md                      (usulan, dokumentasi saja)
[tidak ada]                   → ARCHITECTURE.md                (usulan, dokumentasi saja)
```

Penyederhanaan paling aman: struktur fisik tetap, sederhanakan *jalur navigasi pengetahuan* dengan dua indeks kecil daripada menambah lapisan direktori/adapter. Tidak ada file yang aman dipindah/dihapus berdasarkan bukti sekarang. Target menjaga interface CLI dan locality referensi. Tidak membuat `GLOSSARY.md` atau tree dokumentasi besar tanpa kebutuhan domain.

## Peta modul dan jalur eksekusi

- `ai-term:main` memanggil `core/config.py:load_config` **sebelum** `app/bridge.py:dispatch`. `load_config` dapat membuat `~/.config/ai-term/config.json` pada first run. Root dispatcher memakai import tertunda untuk `ask`, `cmd`, `ai`, `toolkit`, `xray`.
- `ask`: `command.py` → `core/routing.py` → `backends/{local_ollama,api_gemini}.py`, `prompts.py`, `ui.py`, `terminal/ansi.py`, `core/memory.py`, `core/last_error.py`. Oneshot streaming berbeda dari chat generation; exception API menuju fallback lokal; chat menyimpan ringkasan bila guard lolos. `ASK_MAGIC_HELLO` mengubah rute teks hello.
- `cmd`: `command.py` → prompt, routing, backend, `core/safety.py`/`core/exec.py`, `ui.py`; jalur API exception rusak pada import fungsi yang hilang. Perintah shell dan konfirmasi risiko adalah side effect sensitif.
- `ai`: `command.py` → `subcommands/registry.py` mengimpor saat registrasi pertama: `run`, `help`, `status`, `models`, `mon`, `gitx`; `ghx` belum ada dan dilewati. `run` mengeksekusi runbook/menulis history; `status` probe backend/runtime; `mon` collectors, dashboard, sentinel, SQLite; `gitx` subprocess git. `status/collectors.py` memakai `__import__` untuk probe dependency.
- `toolkit`: `command.py` → downloader `aiohttp`/`aiohttp_retry`/`rich`, inspector, speedtester, ui; unduhan via `core/paths.py`.
- `xray`: `command.py:MODULES` → `importlib.import_module` untuk `modules/{osint,steg,file_forensics,net}.py` pada eksekusi, lalu normalisasi hasil, render, `--ai` bantuan Gemini jika diminta, ekspor `json/txt/html` via `html_exporter.py` jika diminta. Binari sistem dan dependensi opsional perlu fixture berizin.
- Dependensi lintas lapisan terukur dengan AST: app→commands 5, app→terminal 1, perintah→core 32, perintah→terminal 30, perintah→backends 14, core→backends 3, backends→core 2. Ini bukan DAG berlapis ketat; core/backend saling merujuk. Graph call terindeks menyebut 0 siklus; import/runtime cycles tidak terjamin nihil.

## Path data dan registrasi implisit yang tidak boleh berubah

`core/paths.py`: `~/.config/ai-term/{config.json,memory.json,last_error.json,run_profile.json,run_history.json,mon_config.json,mon_history.json}` (mon_history.json legacy), `~/.config/ai-term/mon_data/history.db`, `mon_locks/history.lock`, `mon_logs/sentinel.log`+archive, `xray/exports`; `~/Downloads/toolkit/{video,audio,images,files}` beserta toolkit.log dan toolkit-failed.txt. `mon/storage.py` melakukan inisialisasi lazy dan migrasi JSON→SQLite dengan rename backup; path program `~/.local/bin/ai-term` dan fish functions juga direferensikan `core/paths.py`. Variabel `MON_HISTORY_PATH` di `mon/const.py` menunjuk DB, sedangkan nama sama di `core/paths.py` menunjuk JSON lama: jangan ubah tanpa audit seluruh pemakai. `run/const.py` punya fallback import serta `HISTORY_FILE`. Tidak ada bukti aman memindahkan data/ubah schema.

## Tiga alternatif dibandingkan

A. **Direkomendasikan: dua dokumen pendek, tak ada move** — `AGENTS.md` berisi perintah baseline yang akurat, status gagal, tautan ke `ARCHITECTURE.md` dan rencana; `ARCHITECTURE.md` memetakan rute, dynamic registration, import dan data paths. Manfaat navigasi tinggi, risiko kode nol, risiko dokumentasi usang rendah bila review diff/bukti ulang. Biaya: dua file baru.
B. Satu file `ARCHITECTURE.md` saja — diff lebih kecil tetapi tidak ada petunjuk pertama untuk agent yang mencari `AGENTS.md`; manfaat sedang, risiko rendah.
C. Pindahkan `phase_reports/`, `dev_tools/archive/`, `docs/xray/` agar tree rapi — nilai navigasi spekulatif dan risiko tinggi (rujukan historis, script patch, tautan). **Ditunda**; tidak menghapus apa pun. One-adapter-is-hypothetical: jangan ciptakan adapter baru untuk sekadar organisasi.

## Batch dokumentasi yang diajukan (belum diizinkan eksekusi)

1. Pastikan lagi checkpoint/working tree dan hasil test referensi; jangan menyentuh catatan untracked pengguna.
2. Tambah `AGENTS.md` (navigation, baseline gate, daftar kontrak yang jangan diubah) dan `ARCHITECTURE.md` (codemap di atas, tautan ke dokumen XRAY dan log). Tidak menyentuh source/test atau konfigurasi runtime; seluruh mapping lama→baru adalah identitas.
3. Verifikasi dokumentasi terhadap `ai-term`, `bridge.py`, dua registry dan `paths.py`; cek tautan/format, `git diff --check`, baseline pytest+mypy+compileall+smoke tanpa membuat klaim pass pada test lama; bandingkan jumlah kegagalan dan kategori dengan baseline.
4. Catat hasil di manifest/log. Stop bila ada ketidaksesuaian; pulihkan hanya perubahan batch yang diketahui, jangan reset seluruh repo.

Perlu persetujuan tertulis terpisah untuk batch A dan, bila diminta, remediasi baseline. Perubahan source tetap terlarang sampai ada rencana source yang rinci dan disetujui.

Pembaruan 2026-12-01 (riwayat, bukan penggantian analisis awal): scope seluruh repo kini disetujui. Mapping yang terverifikasi: `fix_streaming.py` dan `scratch_test_api.py` → `dev_tools/archive/`; seluruh 27 `phase_reports/*` → `docs/reports/legacy/*`. `test_less_stream.py`, `project_guide/`, `graphify-out/`, dan `.codebase-memory/` tetap karena test discovery/asset relatif/indeks eksternal; lihat manifest untuk gate dan checkpoint.
