# Panduan kontributor dan agent

- Entry CLI: `ai-term`; lihat [peta arsitektur](ARCHITECTURE.md) sebelum mengubah registrasi atau path data.
- Tes: `pytest -q --disable-warnings`; analisis tipe: `mypy system_logic --follow-imports=silent`; kompilasi: `python -m compileall -q ai-term system_logic tests`.
- Baseline sebelum remediasi: 16 gagal/307 lulus; 5 error mypy. Lihat [investigasi](docs/exec-plans/architecture-20261130/baseline-investigation.md), [rencana](docs/exec-plans/architecture-20261130/refactor-plan.md), dan manifest/log di direktori itu untuk checkpoint dan progres.
- Jangan menjalankan command yang mengirim prompt/kredensial ke API atau mengeksekusi shell/profil tanpa fixture berizin. Tes unit harus mengisolasi jaringan dan file persisten.
- Jangan memindahkan modul secara mekanis tanpa memeriksa import dinamis `ai`/`xray`, string patch test, fish functions, dan file data lama.
- Pisahkan perbaikan bug baseline dari refaktor struktural. Setelah setiap batch, jalankan suite penuh, typecheck, compileall, dan smoke help; pertahankan UX dan exit code.
