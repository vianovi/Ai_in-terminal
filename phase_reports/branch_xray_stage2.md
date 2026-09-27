# Branch: xray - Stage 2 Deep Audit & Fix

## Daftar Temuan & Perbaikan

1. **Bug: Infinite parsing loop hazard on malformed options (file_forensics.py)**
   - **Root Cause**: Dalam `_parse_strings_options`, ketika meng-handle argumen yang membutuhkan nilai (misal `--limit`), jika konversi nilai tersebut ke integer gagal, blok `except ValueError` tidak melakukan iterasi index `i` dengan tepat (`i += 2`). Hal ini menyebabkan *fallthrough* ke default warning, yang kemudian mem-parse ulang nilai invalid pada iterasi berikutnya sebagai unrecognized flag.
   - **Status**: `fixed`
   - **Patch**: Menambahkan instruksi iterasi khusus dalam blok `except` berdasarkan prefix argumen agar iterator tetap singkron dan tidak mengulangi token yang sama.

2. **Bug: HIBP Email Encoding (osint.py)**
   - **Root Cause**: Parameter email di-inject langsung ke URL path dalam pemanggilan REST endpoint HaveIBeenPwned (`_hibp_lookup`), `f"https://.../breachedaccount/{email_address}"`. Karakter spesifik pada email (seperti `+` pada sub-addressing `user+tag@domain.com`) tidak di-URL encode, yang berpotensi menghasilkan malformed request atau HTTP 400.
   - **Status**: `fixed`
   - **Patch**: Melakukan import `urllib.parse.quote` dan menggunakannya untuk `quote(email_address)` sebelum disisipkan ke dalam path URL HIBP.

3. **Inkonsistensi / Code Smell: Export file naming (command.py)**
   - **Root Cause**: Jika path output diset secara statis via `--export` tanpa suffix yang didukung (misal `report.pdf`), argumen fallback men-chain nama `path.with_name(f"{path.name}.{fmt}")` menjadi `report.pdf.json`. Meski tidak menyebabkan kegagalan sistem, hal ini menghasilkan konvensi nama yang tidak idiomatis secara UX.
   - **Status**: `deferred (risiko rendah, fungsi ekspor tetap aman tanpa overwrite)`
   - **Patch**: Tidak dilakukan modifikasi langsung, perlu human-decision atau konfirmasi dari UI product manager, karena behavior fallback seperti `report.pdf.json` saat ini melindungi file `.pdf` agar tidak di-*replace*.

4. **Arsitektur: Error Handling subprocess di net.py dan osint.py**
   - **Root Cause**: Command eksternal (`whois`, `ip neigh`) di-_run_ dengan `timeout=5`. Walaupun error sudah ditangani dengan baik (tidak _crash_ jika gagal), subprocess management ini bisa ditingkatkan dengan standar module _wrapper_ atau _async_ ke depannya.
   - **Status**: `needs-human-decision (pertimbangan refactor menjadi async / background task)`
