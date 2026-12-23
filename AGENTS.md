# Panduan kontributor dan agent

- Entry CLI: `ai-term`; lihat [peta arsitektur](ARCHITECTURE.md) sebelum mengubah registrasi atau path data.
- Tes: `python -m pytest -q --disable-warnings` (bukan executable `pytest` yang mungkin kehilangan root di `sys.path`); analisis tipe: `mypy system_logic --follow-imports=silent`; kompilasi: `python -m compileall -q ai-term system_logic tests`.
- Mulai dari [peta arsitektur](ARCHITECTURE.md); status/verifikasi lintas sesi di [manifest](docs/exec-plans/architecture-20261130/refactor-manifest.json) dan [log](docs/exec-plans/architecture-20261130/refactor-log.md). Baseline lama tercatat di [investigasi](docs/exec-plans/architecture-20261130/baseline-investigation.md).
- Jangan menjalankan command yang mengirim prompt/kredensial ke API atau mengeksekusi shell/profil tanpa fixture berizin. Tes unit harus mengisolasi jaringan dan file persisten.
- Jangan memindahkan modul secara mekanis tanpa memeriksa import dinamis `ai`/`xray`, string patch test, fish functions, dan file data lama.
- Pisahkan perbaikan bug baseline dari refaktor struktural. Setelah setiap batch, jalankan suite penuh, typecheck, compileall, dan smoke help; pertahankan UX dan exit code.
- Penempatan: aplikasi di `system_logic/`, unit test dan fixture di `tests/`, panduan web dan aset relatifnya di `docs/guide/`.
- Sebelum push ke GitHub, cek apakah `backup_config/` sudah sinkron (`python3 scripts/backup_config.py --check`); jika belum, jalankan `python3 scripts/backup_config.py` (atau `ai-backup` di fish) lalu ikut sertakan perubahannya. Jangan pernah menyalin `secrets.fish` ke repo.
- Jangan mengubah path/digests `graphify-out/` atau `.codebase-memory/` secara mekanis; cache Git-tracked tetap terlacak walaupun diabaikan untuk file baru. Tes pager di `tests/test_less_stream.py` memakai proses palsu agar discovery tetap dan tidak membuka terminal interaktif.
- `pytest.ini` membatasi discovery ke `tests/`; tes penempatan di `tests/test_repository_layout.py` menjaga root dan aset panduan. Regenerasi indeks hanya dengan `graphify update . --no-cluster` atau provider codebase-memory; audit snapshot/backup yang dihasilkan sebelum commit.
