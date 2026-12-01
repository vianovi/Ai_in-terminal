# Stage 2 — Deep Audit & Fix: Branch Toolkit

## Daftar Temuan & Patch

1. **Bug: Argument Parsing Subcommand**
   - **Root Cause**: Logika parsing di `_handle_download` dan `_handle_inspect` (`command.py`) secara naif mengasumsikan `argv[0]` selalu merupakan URL. Apabila argumen flag/opsi seperti `--out` disuplai sebelum URL, program akan menganggap flag tersebut sebagai URL.
   - **Status**: `fixed`. Arg parser direvisi untuk memindai seluruh *array* argumen dan menetapkan argumen non-opsi (tanpa prefix `-`) pertama sebagai URL yang sah.

2. **Bug Fatal: Timeout Unduhan File Besar**
   - **Root Cause**: Pada `downloader.py`, instance `aiohttp.ClientTimeout` diset dengan argumen `total=timeout_sec` (default 30 detik). Hal ini membatasi *waktu total* operasi unduhan maksimal hanya 30 detik; file berukuran besar pasti akan gagal diunduh akibat *TimeoutError*.
   - **Status**: `fixed`. Konfigurasi timeout diubah ke `total=0` (tanpa batas total operasi), dengan menerapkan limitasi 30 detik hanya pada fase `connect` dan idle `sock_read`.

3. **Inkonsistensi Logika: Target File Saat Resume**
   - **Root Cause**: Apabila blok inspeksi *header* via `HEAD` gagal mendeteksi ekstensi/nama file, tetapi respon `GET` berikutnya berhasil mendeteksinya, kode akan mengubah `target_path`. Jika status awal operasi merupakan resume ke file temporer/sebagian yang sudah ada (`is_resumed = True`), perubahan nama acuan di tengah proses akan menyebabkan penulisan data diteruskan secara korup ke *path* file yang baru.
   - **Status**: `fixed`. Kondisi `target_path` pada saat `GET` kini dilindungi; ia hanya diizinkan untuk dikalkulasi/diubah ulang jika unduhan *bukan* merupakan sesi resume (`not is_resumed`).

4. **Code Smell / Inkonsistensi UI: Validasi Expired SSL**
   - **Root Cause**: `inspector.py` tetap mereturn `"valid": True` jika koneksi *handshake* sukses terjalin, dan hanya menyisipkan *flag* `"is_expired": True` jika tanggalnya usang. Namun `command.py` sebelumnya merender ini sebagai "VALID (TLS OK)" tanpa menonjolkan invaliditas utamanya.
   - **Status**: `fixed`. Render UI di `command.py` dimodifikasi untuk memprioritaskan label "TIDAK VALID (EXPIRED)" apabila mendeteksi flag kedaluwarsa.

5. **Peluang Upgrade Arsitektur: Hardcoded Speedtest Targets**
   - **Root Cause**: Target *endpoint* CDN untuk komputasi latensi dan throughput (Cloudflare, Google) saat ini sepenuhnya di-*hardcode* di dalam skrip `speedtester.py`.
   - **Status**: `deferred (Bukan blocker. Idealnya parameter CDN ini dipisahkan ke modul `core/config.py` atau dirender dari file JSON eksternal agar pengguna bisa menambah *custom endpoint*)`.
