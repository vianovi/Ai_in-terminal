# Audit Implementasi XRAY

## Integrasi

- Root command diimplementasikan di `system_logic/commands/xray/`.
- `system_logic/app/bridge.py` sudah memiliki dispatch `xray`; tidak perlu rewrite bridge.
- `system_logic/core/paths.py` sudah mendefinisikan path XRAY; export memakai ulang `XRAY_EXPORT_DIR`.
- `system_logic/core/config.py` sekarang memiliki default config XRAY.

## Desain Keamanan

- Analisis file bersifat statis dan tidak pernah mengeksekusi file target.
- Embed steganografi menolak overwrite file sumber.
- Scan jaringan hanya menerima satu host dan menolak target CIDR/range luas.
- Tidak ada packet sniffing, stealth behavior, eksploitasi, credential handling, atau scanning agresif.
- Dependensi opsional dideteksi runtime dan dilaporkan sebagai warning atau kemampuan yang dilewati.

## Desain AI

- Interpretasi AI hanya berjalan melalui flag `--ai`.
- Helper backend Gemini existing dipakai ulang.
- Setting model/provider XRAY berada di `cfg["xray"]`.
- API key yang hilang atau provider tidak didukung akan melewati interpretasi AI tanpa menyembunyikan hasil mentah.
