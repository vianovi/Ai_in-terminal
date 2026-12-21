# Catatan Masalah Teridentifikasi — Toolkit (`download` & `inspect`)

Dicatat pada 2026-12-21 sebagai temuan baseline tanpa perubahan kode sumber (menunggu pembahasan prioritas).

## Ringkasan Verifikasi Baseline (`81f291f`)

- `python -m pytest -q --disable-warnings`: `14 failed, 393 passed, 3 warnings, 18 subtests passed`
- `mypy system_logic --follow-imports=silent`: `0` error (113 file)
- `python -m compileall -q ai-term system_logic tests`: `exit 0`

## Temuan pada Modul Toolkit

Seluruh 14 kegagalan tes berasal dari ketidaksinkronan antara perubahan pada commit `8be227b` (`feat(toolkit): improve interactive downloads and local document conversion`) di [`system_logic/commands/toolkit/command.py`](../../../system_logic/commands/toolkit/command.py) dan unit test lama di [`tests/test_commands_toolkit_command.py`](../../../tests/test_commands_toolkit_command.py) serta [`tests/test_toolkit.py`](../../../tests/test_toolkit.py):

1. **Opsi `--out` dihapus pada `_handle_download` (4 tes gagal):**
   - `test_handle_download_url_first`, `test_handle_download_flag_before_url_stage2_fix`, `test_handle_download_flag_with_equal_syntax`, dan `test_command_download_flag_order`.
   - `_handle_download` sekarang menolak argumen berawalan `-` (selain `-h`/`--help` di posisi awal) dengan exit code `2` dan pesan bahwa lokasi/nama ditanyakan setelah URL diperiksa.
   - `test_handle_download_missing_url` juga gagal karena pesan error berubah dari `"URL tidak ditemukan."` menjadi `"Gunakan: toolkit download [URL]. Lokasi dan nama ditanyakan setelah URL diperiksa."`.

2. **Konflik mode interaktif tanpa argumen vs bantuan (`1` tes gagal + bug alur):**
   - [`ui.py`](../../../system_logic/commands/toolkit/ui.py) mendokumentasikan `toolkit download` (tanpa argumen) sebagai mode interaktif, dan `_handle_download` memiliki fallback `prompt_text("Tempel URL file atau media › ")`.
   - Namun kondisi awal `if not argv or argv[0] in ("-h", "--help", "help"):` langsung mencetak bantuan dan keluar dengan kode `2`, sehingga `prompt_text(...)` untuk URL tidak pernah terjangkau.
   - Sementara `test_handle_download_empty_argv` justru mengharapkan perilaku lama (keluar dengan kode `2` dan mencetak bantuan).

3. **Pemeriksaan flag bantuan di posisi non-pertama (`1` tes gagal):**
   - `test_handle_download_help_flags` (`_handle_download(["--out", "a.txt", "-h"])`) gagal karena `-h`/`--help` hanya dicek di `argv[0]`, lalu disaring dari `args`, sehingga `--out` memicu error argumen.

4. **Mocking alur `inspect_url` sebelum `download_file` (`2` tes gagal):**
   - `test_handle_download_cancelled_status` dan `test_handle_download_error_status` hanya me-mock `download_file` (dan `print_warn`/`print_brief_error`), sedangkan `_handle_download` kini memanggil `inspect_url(url)` terlebih dahulu dan terkena guard anti-jaringan pada fixture tes.

5. **Perubahan format UI `_handle_inspect` (`6` tes gagal):**
   - `_handle_inspect` diperbarui memakai helper `presentation.field()`, `print_success()`, dan redaksi baru (`(dialihkan)`, `(tanpa pengalihan)`, `Sertifikat valid · TLS OK`, `Kedaluwarsa ... hari yang lalu`, `Masa berlaku tersisa ... hari · segera kedaluwarsa`, `  Status : ERROR (...)`).
   - Tes lama di `tests/test_commands_toolkit_command.py` (5 tes) dan `tests/test_toolkit.py` (`test_command_inspect_expired_ssl_ui`) masih memeriksa string format UI lama.

## Keputusan yang Ditunda

Menunggu arahan pengguna sebelum menyentuh modul toolkit, termasuk keputusan apakah `toolkit download` akan mendukung mode interaktif sekaligus flag `--out` opsional, atau sepenuhnya diselaraskan ke alur interaktif baru.
