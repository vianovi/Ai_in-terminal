# Graph Report - AI_in-terminal  (2026-11-30)

## Corpus Check
- 232 files · ~90,355 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2021 nodes · 4565 edges · 158 communities (97 shown, 61 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 61 edges (avg confidence: 0.54)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `cb2c2d4e`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- ai.py
- status/ui.py
- run/storage.py
- reports.py
- file_forensics.py
- c_dim
- c_reset
- cmd/command.py
- ask/command.py
- registry.py
- hardware.py
- print_brief_error
- mon/storage.py
- net.py
- dashboard.py
- core/storage.py
- osint.py
- mon/utils.py
- Dependency Graph
- ansi.py
- Any
- TestCommandsAiSubcommandsRunCommand
- steg.py
- patch
- SafetyPolicy
- api_gemini.py
- 🔬 XRAY — Blueprint & Design Document (Final)
- ensure_dir
- SentinelEngine
- _oneshot
- mon/config.py
- TestCommandsToolkitCommand
- PingSampler
- _read_key_temps
- collectors.py
- draw_bar
- inspector.py
- api_openai.py
- typing
- gitx/command.py
- handle
- test_commands_ai_subcommands_help_ui.py
- pathlib
- run_git
- PowerReader
- xray/command.py
- gitx/ui/render.py
- test_xray_html_export.py
- TestCommandsToolkitDownloader
- run_profile
- MockResponse
- ToolkitUnitTests
- TestAskPrompts
- collect_system_stats
- MockClientResponse
- shutil
- os
- Jalankan di terminal Fish Shell (Fedora)
- _confirm_risky
- _parse_model_output
- TestAskUI
- MON Framework - Maintenance Guide
- toolkit/command.py
- 🎯 Module Responsibilities
- TestGenerateWrappers
- sys
- unittest
- downloader.py
- executor.py
- TestCLIDispatch
- execute_session_control
- toolkit/ui.py
- TestCoreConfig
- aiohttp_docs.md
- Audit Findings & Fixes
- print_system
- MockRetryClient
- TestCoreRemaining
- Peta Fitur XRAY
- Test_commands_ai_subcommands_mon_collectors_network
- aiohttp_retry.md
- Temuan dan Perbaikan
- rich_progress.md
- test_commands_ai_subcommands_mon_collectors_hardware.py
- test_commands_cmd_prompts.py
- TestCmdUI
- AsyncChunkIter
- Audit Implementasi XRAY
- Stage 1: Structural Scan - Branch: ask
- Reviewer Decision: APPROVE
- Stage 1: Structural Scan - Branch `cmd`
- Stage 1 — Structural Scan: Branch Toolkit
- Branch: xray - Stage 1 Structural Scan
- Stage 3 Review Report - Branch: xray
- 7. **collectors/** (Sensor Modules)
- 📝 Common Tasks
- 👨‍💻 Development Guidelines
- 🐛 Troubleshooting
- TestAskInternalHelpers
- TestTerminalAnsi
- Branch `ai` Stage 3: Cross-Review
- Keputusan: APPROVED
- Stage 3 — Cross-Review: Branch Toolkit
- ⚙️ Critical Components
- 📚 References
- 🔐 Security Notes
- Exception
- Branch `ai` Stage 1: Structural Scan
- Branch `ai` Stage 2: Deep Audit & Fix
- Stage 2 — Deep Audit & Fix: Branch Toolkit
- Branch: xray - Stage 2 Deep Audit & Fix
- Phase 1: Architectural Deep Dive
- test_app_bridge.py
- test_backends_api_gemini.py
- test_backends_local_ollama.py
- test_commands_ai_subcommands_gitx_actions_ai.py
- test_commands_ai_subcommands_gitx_actions_repo.py
- test_commands_ai_subcommands_gitx_command.py
- test_commands_ai_subcommands_gitx_core_git.py
- test_commands_ai_subcommands_gitx_ui_render.py
- test_commands_ai_subcommands_mon_collectors_process.py
- test_commands_ai_subcommands_mon_collectors_system.py
- test_commands_ai_subcommands_mon_command.py
- test_commands_ai_subcommands_mon_config.py
- test_commands_ai_subcommands_mon_sentinel.py
- test_commands_ai_subcommands_mon_storage.py
- test_commands_ai_subcommands_mon_ui_dashboard.py
- test_commands_ai_subcommands_mon_ui_render.py
- test_commands_ai_subcommands_mon_ui_reports.py
- test_commands_ai_subcommands_mon_utils.py
- test_commands_ai_subcommands_run_safety.py
- test_commands_ai_subcommands_run_storage.py
- test_commands_ai_subcommands_run_ui.py
- test_commands_ai_subcommands_status_collectors.py
- test_commands_ai_subcommands_status_models.py
- test_commands_xray_ai_helper.py
- test_commands_xray_command.py
- test_commands_xray_html_exporter.py
- test_commands_xray_ui.py
- test_core_last_error.py
- test_core_memory.py
- test_core_paths.py
- test_core_routing.py
- test_core_safety.py
- test_core_storage.py
- test_core_utils.py
- test_terminal_ansi.py
- future-improvements.md
- known-limitations.md
- README.md
- verification-notes.md
- phase2_docs.md
- progress.md
- .test_basic_import
- .test_aiohttp_client_timeout_configuration_stage2_fix

## God Nodes (most connected - your core abstractions)
1. `run_live_dashboard()` - 66 edges
2. `c_reset()` - 59 edges
3. `Dependency Graph` - 52 edges
4. `c_dim()` - 48 edges
5. `handle()` - 47 edges
6. `c_yellow()` - 44 edges
7. `print_brief_error()` - 43 edges
8. `c_cyan()` - 41 edges
9. `c_green()` - 40 edges
10. `RouteInfo` - 33 edges

## Surprising Connections (you probably didn't know these)
- `TestCmdHelpers` --uses--> `CmdResult`  [INFERRED]
  tests/test_commands_cmd_command.py → system_logic/commands/cmd/command.py
- `TestGenerateWrappers` --uses--> `CmdResult`  [INFERRED]
  tests/test_commands_cmd_command.py → system_logic/commands/cmd/command.py
- `TestHandleExecutionFlow` --uses--> `CmdResult`  [INFERRED]
  tests/test_commands_cmd_command.py → system_logic/commands/cmd/command.py
- `TestSafetyCheck` --uses--> `CmdResult`  [INFERRED]
  tests/test_commands_cmd_command.py → system_logic/commands/cmd/command.py
- `TestAskChatLoopFlows` --uses--> `RouteInfo`  [INFERRED]
  tests/test_commands_ask_command.py → system_logic/core/routing.py

## Import Cycles
- 3-file cycle: `system_logic/commands/ai/subcommands/run/__init__.py -> system_logic/commands/ai/subcommands/run/command.py -> system_logic/commands/ai/subcommands/run/executor.py -> system_logic/commands/ai/subcommands/run/__init__.py`

## Communities (158 total, 61 thin omitted)

### Community 0 - "ai.py"
Cohesion: 0.14
Nodes (27): action_ai_chat(), action_ai_commit_msg(), action_ai_summary(), _active_model_raw(), _ai_chat_system(), _api_generate(), _api_provider(), _api_ready() (+19 more)

### Community 1 - "status/ui.py"
Cohesion: 0.07
Nodes (49): deep_api(), deep_local(), _post_json(), Any, _badge_for_api(), _badge_for_local(), _dnf_hint(), Any (+41 more)

### Community 2 - "run/storage.py"
Cohesion: 0.17
Nodes (14): json5, find_profile(), handle(), Any, load_profiles(), log_history(), Any, AI Run - Storage & Profile Management. Handles JSON profile loading, history… (+6 more)

### Community 3 - "reports.py"
Cohesion: 0.06
Nodes (38): collect_network_stats(), collect_wifi_stats(), detect_primary_interface(), PingMonitor, Any, MON Network Collector. Membaca: Network I/O, WiFi signal, Ping monitoring.…, Membaca WiFi signal strength menggunakan iw. Args: iface: Interface WiFi (auto-…, Static wrapper untuk collect_wifi_stats(). Dipindah dari ui/dashboard.py ke… (+30 more)

### Community 4 - "file_forensics.py"
Cohesion: 0.10
Nodes (28): math, _analyze(), _entropy(), _entropy_assessment(), _entropy_file(), _entropy_visual_bar(), _error(), _extract_strings() (+20 more)

### Community 5 - "c_dim"
Cohesion: 0.11
Nodes (37): handle(), _print_help(), Any, MON Command Router. Entry point untuk semua subcommand 'ai mon'., Run live ping graph (alternate screen, non-scrolling). DNS resolve sekali di…, Main router untuk 'ai mon' command. Args: argv: Command line arguments setelah…, _run_net_live(), _auto_migrate_if_needed() (+29 more)

### Community 6 - "c_reset"
Cohesion: 0.13
Nodes (48): pick_date_interactive(), Helper UI sederhana untuk memilih tanggal dari list., format_answer_block(), format_markdown_ansi(), persona_label(), print_chat_header(), print_chat_turn(), print_chat_turn_stream() (+40 more)

### Community 7 - "cmd/command.py"
Cohesion: 0.11
Nodes (19): _build_messages(), commands/cmd/command.py ======================= Core handler untuk `cmd`…, Normalisasi teks multi-baris menjadi satu paragraf bersih. Dipakai untuk…, Hapus markdown code fence (```json ... ``` atau ``` ... ```) jika ada. Beberapa…, Bangun daftar pesan untuk dikirim ke model. Memory context digabung ke dalam…, _sanitize_text(), _strip_md_fence(), prompt_cmd_api() (+11 more)

### Community 8 - "ask/command.py"
Cohesion: 0.07
Nodes (48): _build_history(), _build_messages(), _chat_loop(), _compact_api_answer(), _full_system(), handle(), Any, commands/ask/command.py ======================= Core handler untuk `ask`… (+40 more)

### Community 9 - "registry.py"
Cohesion: 0.06
Nodes (22): importlib, Protocol, handle(), Any, handle(), Any, dispatch(), exists() (+14 more)

### Community 10 - "hardware.py"
Cohesion: 0.12
Nodes (23): psutil, collect_battery_stats(), collect_disk_stats(), collect_hardware_stats(), collect_thermal_stats(), Any, MON Hardware Collector. Membaca: Battery (live + capacity/health), Disk…, Membaca statistik battery sederhana via psutil. Untuk data lengkap… (+15 more)

### Community 11 - "print_brief_error"
Cohesion: 0.17
Nodes (18): BaseException, dispatch(), _prog_name(), Any, _root_help(), _create_template_if_missing(), Create template file if missing. Logic: 1. Check if PROFILE_FILE exists 2. If…, print_root_help() (+10 more)

### Community 12 - "mon/storage.py"
Cohesion: 0.09
Nodes (38): _date, _ensure_db_initialized(), get_comparison_text(), get_database_stats(), get_metric_value(), get_prev_date(), list_metric_dates(), _months_ago() (+30 more)

### Community 13 - "net.py"
Cohesion: 0.17
Nodes (25): ipaddress, IPv4Address, IPv6Address, _arp(), _error(), _ip_neigh(), _lookup(), _max_ports() (+17 more)

### Community 14 - "dashboard.py"
Cohesion: 0.10
Nodes (31): collections, _box_line(), _cpu_model(), _default_disk_label(), _distro_pretty(), _fmt_topcpu(), _fmt_topmem(), _mounted_partitions() (+23 more)

### Community 15 - "core/storage.py"
Cohesion: 0.20
Nodes (12): contextlib, fcntl, sqlite3, load_memory(), mem_context_text(), Any, save_memory(), get_all_metrics_sql() (+4 more)

### Community 16 - "osint.py"
Cohesion: 0.07
Nodes (40): email_utils, HTTPError, _dns_records(), _domain(), _email(), _error(), _fetch_headers(), _hibp_lookup() (+32 more)

### Community 17 - "mon/utils.py"
Cohesion: 0.17
Nodes (15): align_lr(), col_by_temp(), Path, MON Utilities (Helper Functions). Menangani eksekusi shell aman, formatting…, Format baris 'Task Manager': Teks Kiri ........ Teks Kanan. Memastikan padding…, Helper untuk string command. Otomatis split menggunakan shlex. Contoh:…, Membaca isi file text (sysfs/procfs) dengan aman., Membaca file dan mengonversi ke int (berguna untuk /sys/class/...). (+7 more)

### Community 18 - "Dependency Graph"
Cohesion: 0.04
Nodes (52): command.py, Dependency Graph, __init__.py, subcommands/gitx/actions/ai.py, subcommands/gitx/actions/__init__.py, subcommands/gitx/actions/repo.py, subcommands/gitx/command.py, subcommands/gitx/core/git.py (+44 more)

### Community 19 - "ansi.py"
Cohesion: 0.08
Nodes (34): alt_screen_enter(), alt_screen_exit(), c_blue(), c_gray(), c_italic(), c_underline(), clear_screen(), cursor_hide() (+26 more)

### Community 20 - "Any"
Cohesion: 0.12
Nodes (15): _cpu_freq_info(), get_swap_info(), Any, Get live power data via sysfs. Delegasi ke PowerReader dari collectors.hardware., Get battery capacity/health. Delegasi ke PowerReader dari collectors.hardware., Baca swap breakdown dari /proc/swaps via collect_swap_breakdown(). Return list…, Baca total swap aggregate via psutil. Dipakai oleh Sentinel untuk swap_pct…, Baca live power. Delegasi ke PowerReader. Wrapper ini dipertahankan agar kode… (+7 more)

### Community 21 - "TestCommandsAiSubcommandsRunCommand"
Cohesion: 0.06
Nodes (25): patch, Verifikasi aksi list ketika tidak ada profile., Verifikasi aksi history membaca riwayat dan menampilkannya., Verifikasi show tanpa argumen nama profil mengembalikan error code 2., Verifikasi show dengan nama profil yang ada menampilkan detail profil., Verifikasi show dengan nama profil tidak ditemukan mencetak pesan error., Verifikasi kill_all dengan target nama profil eksplisit., Verifikasi closed_app mengaktifkan wait_mode=True dan --yes mengaktifkan… (+17 more)

### Community 22 - "steg.py"
Cohesion: 0.32
Nodes (16): _detect(), _embed(), _error(), _extract(), _image_basic_info(), _lsb_analysis(), _meta(), _parse_embed_args() (+8 more)

### Community 23 - "patch"
Cohesion: 0.07
Nodes (9): dict, patch, Verifikasi krusial bugfix Stage 2: KeyboardInterrupt saat chat loop (di prompt…, TestAskChatLoopFlows, TestAskChatLoopKeyboardInterrupt, TestAskCompactApiAnswer, TestAskHandleEntryPoint, TestAskOneshot (+1 more)

### Community 24 - "SafetyPolicy"
Cohesion: 0.14
Nodes (13): Pattern, default_policy(), evaluate_command(), extend_policy(), _has_any_substring(), is_denied(), is_risky(), Create a new policy extending the default (or provided) policy. (+5 more)

### Community 25 - "api_gemini.py"
Cohesion: 0.33
Nodes (16): api_active_model_raw(), api_provider(), build_payload(), gemini_key(), gemini_model_id(), generate(), generate_stream(), list_models() (+8 more)

### Community 26 - "🔬 XRAY — Blueprint & Design Document (Final)"
Cohesion: 0.04
Nodes (44): 🤖 AI Integration (`--ai` flag), 🏗️ Arsitektur & Struktur Folder, Bahan Uji Coba Legal:, Bahan Uji Coba Legal:, Contoh dengan `--ai` flag:, Contoh Output `xray osint phone`:, CTF Relevance:, Detail Cara Kerja: (+36 more)

### Community 27 - "ensure_dir"
Cohesion: 0.20
Nodes (11): main(), copy, _deep_merge(), load_config(), Any, Merge src into dst recursively, without overwriting existing scalars., Load config with backward-compatible defaults merged in., _atomic_write_bytes() (+3 more)

### Community 28 - "SentinelEngine"
Cohesion: 0.17
Nodes (9): Any, Tulis log ke file secara atomic (append + fsync)., Cek apakah sudah waktunya log berdasarkan interval phase., Return [(name, rss_mb, pid)] sorted by RAM, descending., Cari proses RAM terbesar yang tidak ada di whitelist., Eksekusi kill di thread terpisah agar tidak blocking tick(). Urutan: SIGTERM →…, Evaluasi kondisi sistem berdasarkan data dari dashboard. Args: ram_pct: RAM…, Mesin pengawas sistem 5-phase. Cara pakai di dashboard: sentinel =… (+1 more)

### Community 29 - "_oneshot"
Cohesion: 0.19
Nodes (18): chat(), chat_stream(), list_models(), local_model_for(), ollama_host(), Any, Check readiness untuk status: - server reachable - model list non-empty -…, readiness() (+10 more)

### Community 30 - "mon/config.py"
Cohesion: 0.24
Nodes (12): _deep_merge(), _ensure_directories(), get_nested(), load_config(), Any, MON Configuration Manager. Menangani pemuatan konfigurasi dinamis (JSON) untuk…, Merge dua dict secara rekursif (deep merge). Untuk setiap key di override: -…, Pastikan semua direktori yang dibutuhkan ada. (+4 more)

### Community 31 - "TestCommandsToolkitCommand"
Cohesion: 0.07
Nodes (19): patch, Verifikasi flag bantuan mengembalikan kode keluar 0., Verifikasi status 'cancelled' dari downloader mengembalikan status 130., Verifikasi status 'error' dari downloader mengembalikan status 2., Verifikasi perbaikan Stage 2: Flag sebelum URL pada inspect tidak memecah…, Verifikasi inspect tanpa URL mengembalikan status 2 dan pesan error., Verifikasi inspect tanpa argumen mencetak bantuan dan mengembalikan 2., Verifikasi flag bantuan pada inspect mengembalikan kode keluar 0. (+11 more)

### Community 33 - "_read_key_temps"
Cohesion: 0.25
Nodes (7): Get key temperature readings (CPU, SSD, WiFi)., Baca temperatur kunci (CPU/NVMe/WiFi) via psutil., Baca fan RPM via psutil., read_fan_rpm(), _read_key_temps(), read_temperatures(), Human-friendly route label untuk meta line/UI. Format konsisten dan tidak…

### Community 34 - "collectors.py"
Cohesion: 0.16
Nodes (30): dataclasses, build_conclusion(), _clipboard_bin(), collect_snapshot(), _dep_check_import(), _find_repo_root(), _http_json_get(), _is_timeout() (+22 more)

### Community 35 - "draw_bar"
Cohesion: 0.24
Nodes (6): DiskIOSampler, Sampling /sys/block/<dev>/stat untuk active% dan R/W speed., clamp(), draw_bar(), Membatasi nilai n di antara lo dan hi., Membuat bar chart text: [████░░░] Warna otomatis berubah (Green -> Yellow ->…

### Community 36 - "inspector.py"
Cohesion: 0.12
Nodes (17): datetime, socket, _dict_from_ssl_dn(), _inspect_ssl(), inspect_url(), Any, Verifikasi _inspect_ssl dengan sertifikat yang masa berlakunya sudah habis.…, Verifikasi _inspect_ssl menangani ssl.SSLError. (+9 more)

### Community 37 - "api_openai.py"
Cohesion: 0.33
Nodes (3): not_supported(), Any, Test_backends_api_openai

### Community 38 - "typing"
Cohesion: 0.10
Nodes (3): Test_commands_ai_subcommands_mon_const, Test_commands_ai_subcommands_run_const, typing

### Community 39 - "gitx/command.py"
Cohesion: 0.16
Nodes (24): action_branches(), action_clean(), action_log(), action_open(), action_sync(), action_wip(), Path, GitX Actions — Repo (Non-AI). Semua aksi git yang aman: branches, log, sync,… (+16 more)

### Community 40 - "handle"
Cohesion: 0.19
Nodes (11): handle(), Entry point utama untuk command `cmd`. Args: argv : Argumen setelah nama…, RouteInfo, patch, Pengujian alur handle(), termasuk: - Fallback API ke LOCAL dengan message…, Verifikasi Fix Stage 2: Fallback saat validate_api_config gagal. Memastikan…, Verifikasi Fix Stage 2: Fallback saat pemanggilan _generate_api melempar…, Verifikasi Fix Stage 2: JSON parsing pada backend API yang mereturn null… (+3 more)

### Community 43 - "run_git"
Cohesion: 0.15
Nodes (18): collect_snapshot(), ensure_git_exists(), find_repo_root(), _parse_porcelain_status(), Any, Path, GitX Core — Git Engine. Subprocess helpers, repo detection, RepoSnapshot…, Snapshot kondisi repo git pada satu titik waktu. Semua field bersifat read-only… (+10 more)

### Community 44 - "PowerReader"
Cohesion: 0.15
Nodes (11): PowerReader, Path, RaplPowerReader, Membaca data battery lengkap langsung dari sysfs. Lebih presisi dari psutil…, Cari path battery pertama di sysfs., Find the AC/mains power-supply node, if exposed., Membaca kapasitas dan health battery dari sysfs. Returns dict: ok (bool), model…, Membaca live power data (percent, status, watt, volt, amp). Returns dict: ok… (+3 more)

### Community 45 - "xray/command.py"
Cohesion: 0.18
Nodes (14): hashlib, _export_result(), _normalize_result(), _parse_global_options(), Any, Path, _resolve_export_format(), _resolve_export_path() (+6 more)

### Community 46 - "gitx/ui/render.py"
Cohesion: 0.20
Nodes (18): _active_model(), _api_provider(), _backend_mode(), execute_git_commands(), print_header(), print_kv(), print_status(), Any (+10 more)

### Community 47 - "test_xray_html_export.py"
Cohesion: 0.20
Nodes (9): _escape_html(), generate_html_report(), generate_report(), Any, Generate and write the HTML report to the specified file path., Generate a sleek, modern dark-mode / cyberpunk interactive HTML report for XRAY…, _render_findings(), _render_value() (+1 more)

### Community 48 - "TestCommandsToolkitDownloader"
Cohesion: 0.12
Nodes (9): Verifikasi bahwa modul target_module dapat diimpor dengan benar., Verifikasi ekstraksi nama file dari header Content-Disposition., Verifikasi fallback deteksi nama file dari URL path., Verifikasi fallback nama standar saat tidak ada ekstensi atau MIME., Verifikasi bahwa protokol non-HTTP/HTTPS ditolak dengan pesan error., Verifikasi penanganan aiohttp.ClientConnectorError., Verifikasi penanganan asyncio.TimeoutError., Verifikasi penanganan aiohttp.ClientResponseError. (+1 more)

### Community 49 - "run_profile"
Cohesion: 0.19
Nodes (15): shlex, _process_prompts(), Any, Fallback execution logic jika core utilitas tidak ditemukan., UPGRADE: Mendeteksi input dinamis dari user sebelum eksekusi. Mengisi variabel…, Main loop untuk menjalankan profile., run_profile(), run_shell_command() (+7 more)

### Community 50 - "MockResponse"
Cohesion: 0.13
Nodes (3): AsyncIter, MockResponse, MockRetryClient

### Community 51 - "ToolkitUnitTests"
Cohesion: 0.17
Nodes (5): patch, Verifikasi parsing argumen dengan flag sebelum URL pada command handler., Verifikasi tampilan UI command inspect untuk sertifikat SSL kadaluarsa (Stage 2…, Verifikasi timeout aiohttp memiliki total=0 untuk unduhan file besar (Stage 2…, ToolkitUnitTests

### Community 52 - "TestAskPrompts"
Cohesion: 0.14
Nodes (4): patch, Verifikasi prompt_api_compact yang dimodularisasi di Stage 2., Verifikasi prompt_api_summarize yang dimodularisasi di Stage 2., TestAskPrompts

### Community 53 - "collect_system_stats"
Cohesion: 0.16
Nodes (13): collect_swap_breakdown(), collect_system_stats(), Any, MON System Collector. Membaca: CPU, RAM, Swap, Load Average, Uptime. UPDATED:…, Parse /proc/swaps dan return list swap device TERPISAH. Return list of dict:…, Membaca statistik sistem dasar. Returns dict: ok, cpu_pct, cpu_count, load_1m,…, get_cpu_percent(), get_loadavg() (+5 more)

### Community 54 - "MockClientResponse"
Cohesion: 0.14
Nodes (6): MockClientResponse, Verifikasi perbaikan Stage 2: Pada sesi resume (is_resumed=True, status 206),…, Verifikasi bahwa jika unduhan BUKAN resume (not is_resumed, status 200),…, Verifikasi jika out_path berupa file spesifik, path tersebut tetap digunakan., Verifikasi jika file sudah selesai diunduh penuh di disk, segera return tanpa…, Mock Response HTTP untuk client.head dan client.get.

### Community 55 - "shutil"
Cohesion: 0.21
Nodes (10): CompletedProcess, shutil, Any, Resolve shell executable path based on config. Supported cfg["exec"]["shell"]…, Run a command string via selected shell. Notes - Uses shell=True with explicit…, Run argv without invoking a shell (preferred when possible)., resolve_shell_executable(), run_argv() (+2 more)

### Community 56 - "os"
Cohesion: 0.18
Nodes (6): json, os, MON Sentinel (The Guardian). Sistem pengawas yang berjalan bersama 'ai mon…, core/paths.py ============= Definisi semua path yang digunakan oleh framework…, tempfile, threading

### Community 57 - "Jalankan di terminal Fish Shell (Fedora)"
Cohesion: 0.17
Nodes (13): =========================================, Install libmagic system (untuk python-magic):, Install semua sekaligus:, Install traceroute & net-tools (untuk xray net):, Jalankan di terminal Fish Shell (Fedora), Lokasi file yang perlu di-copy ke project:, Per Modul:, Verifikasi instalasi: (+5 more)

### Community 58 - "_confirm_risky"
Cohesion: 0.19
Nodes (8): _check_safety(), _confirm_risky(), Evaluasi command via safety policy default. Returns: Decision object dari…, Minta konfirmasi eksplisit dari user untuk command berisiko. Returns: True jika…, prompt_text(), Optional dependency: prompt_toolkit. If missing, fallback to built-in input()., Verifikasi Fix Stage 2: Double Evaluation pada Safety Check. _check_safety()…, TestSafetyCheck

### Community 59 - "_parse_model_output"
Cohesion: 0.26
Nodes (6): CmdResult, _parse_model_output(), Parse output mentah dari model lokal (Ollama) menjadi CmdResult. Strategi…, Hasil generate dari model: tiga field utama yang ditampilkan ke user., Verifikasi Fix Stage 2: JSON Parsing Edge Case (Null Values). Memastikan…, TestJsonParsingEdgeCases

### Community 60 - "TestAskUI"
Cohesion: 0.24
Nodes (4): patch, Verifikasi bahwa clear_screen dipanggil di print_chat_header saat non-plain., Saat plain=True, header ringkas dicetak dan clear_screen tetap dipanggil., TestAskUI

### Community 61 - "MON Framework - Maintenance Guide"
Cohesion: 0.17
Nodes (11): 🏗️ Architecture Overview, 🔄 Data Flow, Design Principles, Getting Help, History Snapshot Flow, Live Dashboard Flow, MON Framework - Maintenance Guide, Reporting Bugs (+3 more)

### Community 62 - "toolkit/command.py"
Cohesion: 0.30
Nodes (8): handle(), _handle_download(), _handle_inspect(), _handle_speedtest(), Any, _format_size(), Verifikasi perbaikan Stage 2: Sertifikat dengan is_expired=True dicetak sebagai…, Verifikasi pemformatan ukuran byte ke satuan yang mudah dibaca manusia.

### Community 63 - "🎯 Module Responsibilities"
Cohesion: 0.18
Nodes (11): 1. **command.py** (Router), 2. **config.py** (Configuration Manager), 3. **const.py** (Constants), 4. **storage.py** (Database Engine), 5. **sentinel.py** (OOM Guardian), 6. **utils.py** (Helpers), 8.1 **dashboard.py**, 8.2 **render.py** (+3 more)

### Community 64 - "TestGenerateWrappers"
Cohesion: 0.24
Nodes (7): _generate_api(), _generate_local(), Any, Generate via Gemini API dengan json_schema untuk enforce JSON output. Raises:…, Generate via Ollama lokal. Raises: Exception: Diteruskan ke caller. Returns:…, Pengujian wrapper API dan Ollama lokal., TestGenerateWrappers

### Community 65 - "sys"
Cohesion: 0.27
Nodes (6): sys, measure_download_speed(), measure_latency(), Any, run_speedtest(), Test_commands_toolkit_speedtester

### Community 66 - "unittest"
Cohesion: 0.27
Nodes (4): io, Test_commands_ai_ui, Unit tests untuk system_logic.commands.cmd.ui, unittest

### Community 67 - "downloader.py"
Cohesion: 0.33
Nodes (7): mimetypes, async_download_file(), detect_filename_and_ext(), download_file(), Any, Verifikasi fallback penambahan ekstensi berdasarkan MIME Content-Type., urllib_parse

### Community 68 - "executor.py"
Cohesion: 0.20
Nodes (5): subprocess, _confirm(), Execution Engine for 'ai run'. Menjalankan langkah-langkah dalam profile secara…, Helper untuk meminta konfirmasi user., Test_commands_ai_subcommands_run_executor

### Community 69 - "TestCLIDispatch"
Cohesion: 0.31
Nodes (3): patch, Empty argv or help flags should return status 2 and print help message., TestCLIDispatch

### Community 70 - "execute_session_control"
Cohesion: 0.36
Nodes (6): execute_session_control(), extract_targets(), _proc_running(), Any, _soft_term(), Test_commands_ai_subcommands_run_session

### Community 71 - "toolkit/ui.py"
Cohesion: 0.33
Nodes (6): print_download_help(), print_help(), print_inspect_help(), print_speedtest_help(), _prog_name(), Test_commands_toolkit_ui

### Community 72 - "TestCoreConfig"
Cohesion: 0.22
Nodes (4): Loading config when non-existent should create default config file and return…, Existing partial config should be deep-merged with DEFAULT_CONFIG without…, Test saving config atomically using atomic_write_json., TestCoreConfig

### Community 73 - "aiohttp_docs.md"
Cohesion: 0.29
Nodes (4): *async* StreamReader.iter_chunked(n), Asynchronous Iteration Support > StreamReader.iter_chunked(n), Catch aiohttp.ClientSSLError for both SSL errors, ## Streaming Response Content

### Community 74 - "Audit Findings & Fixes"
Cohesion: 0.29
Nodes (6): 1. Hardcoded Prompts in Command Logic (Code Smell), 2. Blocking Exit on KeyboardInterrupt (Logic Inconsistency / Bug), 3. Inline Import in UI Module (Code Smell), Audit Findings & Fixes, Overall Architecture Assessment, Stage 2: Deep Audit & Fix - Branch: ask

### Community 75 - "print_system"
Cohesion: 0.52
Nodes (6): print_help(), print_history(), print_list(), print_show(), Any, print_system()

### Community 78 - "Peta Fitur XRAY"
Cohesion: 0.33
Nodes (5): File, Net, OSINT, Peta Fitur XRAY, Steg

### Community 80 - "aiohttp_retry.md"
Cohesion: 0.33
Nodes (5): Custom Retry Condition with evaluate_response_callback, ExponentialRetry — exponential backoff strategy, ExponentialRetry Strategy Configuration, JitterRetry — exponential backoff with random jitter, JitterRetry Strategy

### Community 81 - "Temuan dan Perbaikan"
Cohesion: 0.33
Nodes (5): 1. JSON Parsing Edge Case (Null Values), 2. Double Evaluation pada Safety Check, 3. Inconsistency pada Fallback API ke Local, Stage 2: Deep Audit & Fix - Branch `cmd`, Temuan dan Perbaikan

### Community 82 - "rich_progress.md"
Cohesion: 0.33
Nodes (5): DownloadColumn.render(task), Example, Progress class with context manager, Rich Library > Progress, Show progress while reading from a URL with wrap_file

### Community 87 - "Audit Implementasi XRAY"
Cohesion: 0.40
Nodes (4): Audit Implementasi XRAY, Desain AI, Desain Keamanan, Integrasi

### Community 88 - "Stage 1: Structural Scan - Branch: ask"
Cohesion: 0.40
Nodes (4): 1. Directory Structure, 2. Dependency Graph, 3. Call Flow (Entrypoint to Backend), Stage 1: Structural Scan - Branch: ask

### Community 89 - "Reviewer Decision: APPROVE"
Cohesion: 0.40
Nodes (4): Conclusion, Fresh Eyes Analysis, Reviewer Decision: APPROVE, Stage 3 Review: Branch `ask`

### Community 90 - "Stage 1: Structural Scan - Branch `cmd`"
Cohesion: 0.40
Nodes (4): Call Flow (`handle(argv, cfg)`), Dependency Graph, Directory Structure, Stage 1: Structural Scan - Branch `cmd`

### Community 91 - "Stage 1 — Structural Scan: Branch Toolkit"
Cohesion: 0.40
Nodes (4): 1. Mapping Struktur, 2. Dependency Graph, 3. Call Flow, Stage 1 — Structural Scan: Branch Toolkit

### Community 92 - "Branch: xray - Stage 1 Structural Scan"
Cohesion: 0.40
Nodes (4): 1. Directory Structure, 2. Dependency Graph, 3. Call Flow (Functions/Classes), Branch: xray - Stage 1 Structural Scan

### Community 93 - "Stage 3 Review Report - Branch: xray"
Cohesion: 0.40
Nodes (4): Analisis Review, Keputusan Akhir, Kesimpulan, Stage 3 Review Report - Branch: xray

### Community 94 - "7. **collectors/** (Sensor Modules)"
Cohesion: 0.40
Nodes (5): 7.1 **system.py**, 7.2 **process.py**, 7.3 **hardware.py**, 7.4 **network.py**, 7. **collectors/** (Sensor Modules)

### Community 95 - "📝 Common Tasks"
Cohesion: 0.40
Nodes (5): Adding New Collector, Adding New Metric to History, Adding New UI Component, Adjusting Sentinel Thresholds, 📝 Common Tasks

### Community 96 - "👨‍💻 Development Guidelines"
Cohesion: 0.40
Nodes (5): Code Style, 👨‍💻 Development Guidelines, Documentation, Git Workflow, Testing Pattern

### Community 97 - "🐛 Troubleshooting"
Cohesion: 0.40
Nodes (5): Issue: History data not saving, Issue: "psutil not available", Issue: Sentinel killing wrong processes, Issue: Sentinel log not writing, 🐛 Troubleshooting

### Community 100 - "Branch `ai` Stage 3: Cross-Review"
Cohesion: 0.50
Nodes (3): Branch `ai` Stage 3: Cross-Review, Decision, Review Details

### Community 101 - "Keputusan: APPROVED"
Cohesion: 0.50
Nodes (3): Keputusan: APPROVED, Stage 3 Review - Branch `cmd`, Temuan Detail

### Community 102 - "Stage 3 — Cross-Review: Branch Toolkit"
Cohesion: 0.50
Nodes (3): Analisis Review (Fresh Eyes Audit), Keputusan: APPROVE, Stage 3 — Cross-Review: Branch Toolkit

### Community 103 - "⚙️ Critical Components"
Cohesion: 0.50
Nodes (4): 1. Atomic Writes (storage.py), 2. Sentinel Whitelist (sentinel.py), 3. Exception Handling, ⚙️ Critical Components

### Community 104 - "📚 References"
Cohesion: 0.50
Nodes (4): External Dependencies, Internal References, 📚 References, Related Projects

### Community 105 - "🔐 Security Notes"
Cohesion: 0.50
Nodes (4): File Permissions, Process Killing, 🔐 Security Notes, Sudo Usage

## Knowledge Gaps
- **197 isolated node(s):** `XRAY Terminal Framework`, `OSINT`, `File`, `Steg`, `Net` (+192 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **61 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `print_brief_error()` connect `print_brief_error` to `ai.py`, `run/storage.py`, `c_dim`, `c_reset`, `gitx/command.py`, `ask/command.py`, `cmd/command.py`, `handle`, `run_git`, `toolkit/ui.py`, `xray/command.py`, `gitx/ui/render.py`, `dashboard.py`, `run_profile`, `ansi.py`, `_oneshot`, `toolkit/command.py`?**
  _High betweenness centrality (0.039) - this node is a cross-community bridge._
- **Why does `TestCommandsAiSubcommandsRunCommand` connect `TestCommandsAiSubcommandsRunCommand` to `registry.py`?**
  _High betweenness centrality (0.038) - this node is a cross-community bridge._
- **Why does `run_live_dashboard()` connect `dashboard.py` to `PingSampler`, `_read_key_temps`, `reports.py`, `draw_bar`, `c_dim`, `c_reset`, `hardware.py`, `print_brief_error`, `PowerReader`, `mon/storage.py`, `mon/utils.py`, `ansi.py`, `Any`, `collect_system_stats`, `ensure_dir`, `SentinelEngine`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **What connects `XRAY Terminal Framework`, `OSINT`, `File` to the rest of the system?**
  _197 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `ai.py` be split into smaller, more focused modules?**
  _Cohesion score 0.13756613756613756 - nodes in this community are weakly interconnected._
- **Should `status/ui.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07243195785776997 - nodes in this community are weakly interconnected._
- **Should `reports.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05959183673469388 - nodes in this community are weakly interconnected._