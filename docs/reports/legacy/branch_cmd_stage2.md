# Stage 2: Deep Audit & Fix - Branch `cmd`

## Temuan dan Perbaikan

### 1. JSON Parsing Edge Case (Null Values)
- **Status:** `fixed`
- **Root Cause:** `dict.get("key", "")` returns `""` if the key is missing, but if the JSON contains `"key": null`, it returns `None`. Thus, `str(data.get("purpose", ""))` evaluated to `"None"` as a string instead of an empty string.
- **Perbaikan:** Diubah menjadi `str(data.get("key") or "")` di fungsi `_parse_model_output` dan saat parsing output API Gemini secara langsung di `command.py`.

### 2. Double Evaluation pada Safety Check
- **Status:** `fixed`
- **Root Cause:** `_check_safety()` mengembalikan tuple `(blocked, needs_confirm)` dan membuang `decision_obj`. Saat `needs_confirm` bernilai True, fungsi pemanggil (`handle`) terpaksa memanggil ulang `evaluate_command()` hanya untuk mendapatkan `flags` untuk fungsi konfirmasi.
- **Perbaikan:** Mengubah signature `_check_safety()` agar langsung mereturn `decision_obj`. Dengan demikian `decision_obj.flags`, `decision_obj.blocked`, dan `decision_obj.needs_confirm` dapat langsung diakses tanpa eksekusi ulang.

### 3. Inconsistency pada Fallback API ke Local
- **Status:** `fixed`
- **Root Cause:** Saat gagal menghubungkan ke backend API (Gemini), flow fallback akan mengatur `used_backend = "local"` tetapi payload `messages` tetap berisi `sys_prompt` versi API. Hal ini menyebabkan Ollama menerima prompt API yang panjang dan meminta output berupa JSON, sehingga proses tidak optimal dan rentan gagal parsing.
- **Perbaikan:** Membangun ulang (rebuild) `sys_prompt` (menggunakan `prompt_cmd_local()`) dan `messages` di dalam block catch exception/fallback sebelum melempar instruksinya ke model lokal.
