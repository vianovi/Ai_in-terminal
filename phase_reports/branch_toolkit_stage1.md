# Stage 1 — Structural Scan: Branch Toolkit

## 1. Mapping Struktur
Direktori: `system_logic/commands/toolkit/`
- `__init__.py`: File inisialisasi package.
- `command.py`: Entry point (Core handler) untuk subcommand toolkit (`download`, `inspect`, `speedtest`).
- `downloader.py`: Modul untuk fungsionalitas unduh file dengan resume dan progress bar menggunakan `aiohttp` dan `rich`.
- `inspector.py`: Modul untuk inspeksi URL (HTTP status, headers, redirect) dan sertifikat SSL/TLS.
- `speedtester.py`: Modul untuk uji kecepatan jaringan dan latensi terhadap target CDN.
- `ui.py`: Modul antarmuka untuk menampilkan pesan bantuan (help) dan panduan penggunaan subcommand toolkit.

## 2. Dependency Graph
- **`command.py`** bergantung pada:
  - `system_logic.commands.toolkit.ui`
  - `system_logic.commands.toolkit.downloader`
  - `system_logic.commands.toolkit.inspector`
  - `system_logic.commands.toolkit.speedtester`
  - `system_logic.terminal.ansi` (print_brief_error, print_info, dll)
- **`downloader.py`** bergantung pada pustaka asinkron eksternal:
  - `aiohttp`, `aiohttp_retry`, `rich.progress`
  - Standard libraries: `asyncio`, `urllib.parse`, `mimetypes`, `os`, `time`, `pathlib`
- **`inspector.py`** bergantung pada standard libraries:
  - `socket`, `ssl`, `urllib.parse`, `urllib.request`, `urllib.error`, `datetime`
- **`speedtester.py`** bergantung pada standard libraries:
  - `socket`, `time`, `urllib.request`, `urllib.error`, `sys`
- **`ui.py`** bergantung pada:
  - `system_logic.terminal.ansi`
  - Standard libraries: `os`, `sys`

## 3. Call Flow
1. **Entry Point (`command.py:handle`)**:
   - Memparsing argumen CLI awal untuk subcommand.
   - Mendelegasikan ke fungsi spesifik (`_handle_download`, `_handle_inspect`, `_handle_speedtest`).
2. **Subcommand `download`**:
   - `command.py:_handle_download` -> `downloader.py:download_file` -> `downloader.py:async_download_file`
3. **Subcommand `inspect`**:
   - `command.py:_handle_inspect` -> `inspector.py:inspect_url`
   - Jika skema adalah HTTPS, `inspector.py:inspect_url` memanggil `_inspect_ssl` lalu ke `_dict_from_ssl_dn`.
4. **Subcommand `speedtest`**:
   - `command.py:_handle_speedtest` -> `speedtester.py:run_speedtest`
   - Dalam `run_speedtest` akan melakukan iterasi pada target dan memanggil `measure_latency` dan `measure_download_speed`.
