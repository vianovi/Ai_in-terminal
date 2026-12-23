# Graph Report - AI_in-terminal  (2026-09-26)

## Corpus Check
- 99 files · ~50,248 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 7 file(s) not represented in the graph (top: .fish 5, (none) 1, .zip 1)

## Summary
- 967 nodes · 2721 edges · 43 communities (35 shown, 8 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 38 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- System & Network Monitoring (0)
- Interactive AI Ask Command (1)
- System & Network Monitoring (2)
- System & Network Monitoring (3)
- XRAY Forensic & OSINT Suite (4)
- System & Network Monitoring (5)
- Interactive AI Ask Command (6)
- AI Command Generator (7)
- Interactive AI Ask Command (8)
- ai-term (9)
- System & Network Monitoring (10)
- XRAY Forensic & OSINT Suite (11)
- System & Network Monitoring (12)
- System & Network Monitoring (13)
- System & Network Monitoring (14)
- datetime (15)
- email_utils (16)
- System & Network Monitoring (17)
- ChatSpinner (18)
- ansi.py (19)
- PowerReader (20)
- _build_history() (21)
- contextlib (22)
- System & Network Monitoring (23)
- Command Execution & Safety (24)
- Core Configuration & Paths (25)
- System & Network Monitoring (26)
- System & Network Monitoring (27)
- Command Execution & Safety (28)
- Exception (29)
- System & Network Monitoring (30)
- System & Network Monitoring (31)
- System & Network Monitoring (32)
- Get key temperature readi (33)
- NetSpeedometer (34)
- DiskIOSampler (35)
- BaseException (36)

## God Nodes (most connected - your core abstractions)
1. `run_live_dashboard()` - 62 edges
2. `c_reset()` - 52 edges
3. `c_dim()` - 42 edges
4. `c_yellow()` - 39 edges
5. `print_brief_error()` - 38 edges
6. `c_cyan()` - 34 edges
7. `c_green()` - 34 edges
8. `_chat_loop()` - 32 edges
9. `tag()` - 32 edges
10. `handle()` - 31 edges

## Surprising Connections (you probably didn't know these)
- `run_live_dashboard()` --uses--> `WiFiReader`  [INFERRED]
  system_logic/commands/ai/subcommands/mon/ui/dashboard.py → system_logic/commands/ai/subcommands/mon/collectors/network.py
- `run_network_diag()` --uses--> `WiFiReader`  [INFERRED]
  system_logic/commands/ai/subcommands/mon/ui/reports.py → system_logic/commands/ai/subcommands/mon/collectors/network.py
- `print_root_help()` --calls--> `print_info()`  [EXTRACTED]
  system_logic/commands/ai/ui.py → system_logic/terminal/ansi.py
- `_root_help()` --calls--> `print_info()`  [EXTRACTED]
  system_logic/app/bridge.py → system_logic/terminal/ansi.py
- `dispatch()` --calls--> `handle()`  [EXTRACTED]
  system_logic/app/bridge.py → system_logic/commands/xray/command.py

## Import Cycles
- 3-file cycle: `system_logic/commands/ai/subcommands/run/__init__.py -> system_logic/commands/ai/subcommands/run/command.py -> system_logic/commands/ai/subcommands/run/executor.py -> system_logic/commands/ai/subcommands/run/__init__.py`
- 5-file cycle: `system_logic/commands/ai/subcommands/mon/__init__.py -> system_logic/commands/ai/subcommands/mon/command.py -> system_logic/commands/ai/subcommands/mon/ui/__init__.py -> system_logic/commands/ai/subcommands/mon/ui/dashboard.py -> system_logic/commands/ai/subcommands/mon/sentinel.py -> system_logic/commands/ai/subcommands/mon/__init__.py`

## Communities (43 total, 8 thin omitted)

### Community 0 - "System & Network Monitoring (0)"
Cohesion: 0.06
Nodes (86): action_ai_chat(), run_turn(), action_ai_commit_msg(), action_ai_summary(), _ai_chat_system(), _api_generate(), _api_provider(), _api_ready() (+78 more)

### Community 1 - "Interactive AI Ask Command (1)"
Cohesion: 0.07
Nodes (70): dataclasses, deep_api(), deep_local(), _post_json(), _badge_for_api(), _badge_for_local(), _dnf_hint(), _render_snapshot() (+62 more)

### Community 2 - "System & Network Monitoring (2)"
Cohesion: 0.06
Nodes (49): CompletedProcess, json5, pathlib, shlex, shutil, find_profile(), handle(), AI Run - Constants & Path Management. Single source of truth untuk path… (+41 more)

### Community 3 - "System & Network Monitoring (3)"
Cohesion: 0.06
Nodes (45): collections, psutil, socket, MON Collectors Package. Modul-modul sensor untuk membaca data sistem (Read-…, collect_network_stats(), MON Network Collector. Membaca: Network I/O, WiFi signal, Ping monitoring.…, Static wrapper untuk collect_wifi_stats(). Dipindah dari ui/dashboard.py ke…, Membaca statistik network I/O. Args: iface: Interface spesifik (None = total… (+37 more)

### Community 4 - "XRAY Forensic & OSINT Suite (4)"
Cohesion: 0.10
Nodes (33): hashlib, math, mimetypes, _export_result(), _normalize_result(), _parse_global_options(), Any, Path (+25 more)

### Community 5 - "System & Network Monitoring (5)"
Cohesion: 0.12
Nodes (36): _auto_migrate_if_needed(), Check apakah ada legacy JSON file, kalau ada migrate ke SQLite. Hanya jalan…, _fan_label(), _net_quality(), Return (label, color) based on network metrics., color_by_value(), draw_bar(), draw_ping_graph() (+28 more)

### Community 6 - "Interactive AI Ask Command (6)"
Cohesion: 0.12
Nodes (33): _print_help(), Print help text lengkap., _print_help(), pick_date_interactive(), Helper UI sederhana untuk memilih tanggal dari list., format_answer_block(), persona_label(), print_chat_header() (+25 more)

### Community 7 - "AI Command Generator (7)"
Cohesion: 0.09
Nodes (31): json, os, re, _build_messages(), CmdResult, _confirm_risky(), _generate_api(), handle() (+23 more)

### Community 8 - "Interactive AI Ask Command (8)"
Cohesion: 0.10
Nodes (28): _compact_api_answer(), handle(), _oneshot(), commands/ask/command.py ======================= Core handler untuk `ask`…, Opsional: ringkas jawaban API yang terlalu panjang agar nyaman di terminal.…, Render jawaban oneshot ke terminal. Jika backend API dan jawaban panjang, coba…, Entry point utama untuk command `ask`. Args: argv : Argumen setelah nama…, Mode oneshot: satu pertanyaan, satu jawaban, langsung keluar. Args: cfg :… (+20 more)

### Community 9 - "ai-term (9)"
Cohesion: 0.09
Nodes (21): main(), importlib, Protocol, sys, dispatch(), _prog_name(), _root_help(), handle() (+13 more)

### Community 10 - "System & Network Monitoring (10)"
Cohesion: 0.10
Nodes (23): collect_battery_stats(), collect_disk_stats(), collect_hardware_stats(), collect_thermal_stats(), Any, Path, MON Hardware Collector. Membaca: Battery (live + capacity/health), Disk…, Membaca live power data (percent, status, watt, volt, amp). Returns dict: ok… (+15 more)

### Community 11 - "XRAY Forensic & OSINT Suite (11)"
Cohesion: 0.17
Nodes (26): print_kv(), Print key-value pair dengan format rapi., print_root_help_hint(), Tampilkan hint singkat ke user saat command tidak dikenal. Dipakai oleh modul…, handle(), _append_text_value(), print_ai_analysis(), print_ai_warning() (+18 more)

### Community 12 - "System & Network Monitoring (12)"
Cohesion: 0.12
Nodes (24): _date, get_comparison_text(), get_database_stats(), get_metric_value(), get_prev_date(), list_metric_dates(), _months_ago(), _nearest_date_on_or_before() (+16 more)

### Community 13 - "System & Network Monitoring (13)"
Cohesion: 0.21
Nodes (24): IPv4Address, IPv6Address, _arp(), _check_port(), _error(), _ip_neigh(), _lookup(), _max_ports() (+16 more)

### Community 14 - "System & Network Monitoring (14)"
Cohesion: 0.09
Nodes (23): _cpu_model(), _default_disk_label(), _distro_pretty(), _fmt_topcpu(), _fmt_topmem(), get_top_cpu_processes(), _mounted_partitions(), _nvme_model_hint() (+15 more)

### Community 15 - "datetime (15)"
Cohesion: 0.17
Nodes (19): datetime, fcntl, sqlite3, load_memory(), save_memory(), _atomic_write_bytes(), atomic_write_json(), atomic_write_text() (+11 more)

### Community 16 - "email_utils (16)"
Cohesion: 0.26
Nodes (21): email_utils, ipaddress, _dns_records(), _domain(), _email(), _error(), _fetch_headers(), _hibp_lookup() (+13 more)

### Community 17 - "System & Network Monitoring (17)"
Cohesion: 0.12
Nodes (20): subprocess, collect_wifi_stats(), Membaca WiFi signal strength menggunakan iw. Args: iface: Interface WiFi (auto-…, align_columns(), Layout dua kolom kiri-kanan yang rapi, memperhitungkan ANSI escape codes saat…, _format_bitrate(), MON Static Reports. Battery report, Disk SMART, Network diagnostics, Sensors…, Format bitrate ke bps/Kbps/Mbps. (+12 more)

### Community 18 - "ChatSpinner (18)"
Cohesion: 0.10
Nodes (15): ChatSpinner, _default_spinner_style(), _emoji(), MuteInputDuringWait, no_emoji(), Any, Best-effort check whether the target stream likely supports ANSI colors. This…, Temporarily mute user input while we are showing a spinner: - disable echo… (+7 more)

### Community 19 - "ansi.py (19)"
Cohesion: 0.19
Nodes (17): alt_screen_enter(), alt_screen_exit(), c_blue(), c_gray(), c_italic(), c_magenta(), c_underline(), clear_screen() (+9 more)

### Community 20 - "PowerReader (20)"
Cohesion: 0.12
Nodes (16): PowerReader, Membaca data battery lengkap langsung dari sysfs. Lebih presisi dari psutil…, _cpu_freq_info(), Any, Get live power data via sysfs. Delegasi ke PowerReader dari collectors.hardware., Get battery capacity/health. Delegasi ke PowerReader dari collectors.hardware., Baca swap breakdown dari /proc/swaps via collect_swap_breakdown(). Return list…, Baca total swap aggregate via psutil. Dipakai oleh Sentinel untuk swap_pct… (+8 more)

### Community 21 - "_build_history() (21)"
Cohesion: 0.13
Nodes (19): _build_history(), _build_messages(), _chat_loop(), _persona_for(), _full_system(), Gabungkan sys_prompt dan mem_ctx menjadi satu string system content. Dipakai…, Bangun daftar pesan untuk dikirim ke model. Memory context digabung ke dalam…, Bangun history awal untuk chat mode (hanya system message). User message akan… (+11 more)

### Community 22 - "contextlib (22)"
Cohesion: 0.35
Nodes (17): contextlib, io, _detect(), _embed(), _error(), _extract(), _image_basic_info(), _lsb_analysis() (+9 more)

### Community 23 - "System & Network Monitoring (23)"
Cohesion: 0.16
Nodes (13): handle(), MON Command Router. Entry point untuk semua subcommand 'ai mon'., Run live ping graph (alternate screen, non-scrolling). DNS resolve sekali di…, Main router untuk 'ai mon' command. Args: argv: Command line arguments setelah…, _run_net_live(), MON - System Monitoring & Intelligence Framework. Modular architecture untuk…, MON UI Package. Modul-modul untuk rendering dan display (View Layer)., _lsblk_disks() (+5 more)

### Community 24 - "Command Execution & Safety (24)"
Cohesion: 0.23
Nodes (14): Pattern, _parse_safe(), _check_safety(), Evaluasi command via safety policy default. Returns: Tuple (blocked,…, default_policy(), evaluate_command(), extend_policy(), _has_any_substring() (+6 more)

### Community 25 - "Core Configuration & Paths (25)"
Cohesion: 0.32
Nodes (13): api_active_model_raw(), api_provider(), build_payload(), gemini_key(), gemini_model_id(), generate(), list_models(), model_support_summary() (+5 more)

### Community 26 - "System & Network Monitoring (26)"
Cohesion: 0.14
Nodes (8): PingMonitor, Any, Get WiFi stats. Returns dict dengan keys: ok, iface, ssid, signal_dbm,…, Background ping monitor menggunakan threading. Menyimpan history ping times…, Start background ping monitoring., Stop background monitoring., Execute single ping, return RTT in milliseconds. Uses resolved IP — no repeated…, Get current ping statistics.

### Community 27 - "System & Network Monitoring (27)"
Cohesion: 0.18
Nodes (10): copy, MON Constants - Path & Config Locations. Menggunakan centralized path…, _deep_merge(), load_config(), Any, Merge src into dst recursively, without overwriting existing scalars., Load config with backward-compatible defaults merged in., system_logic.core Core layer:… (+2 more)

### Community 28 - "Command Execution & Safety (28)"
Cohesion: 0.15
Nodes (8): Any, Tulis log ke file secara atomic (append + fsync)., Cek apakah sudah waktunya log berdasarkan interval phase., Return [(name, rss_mb, pid)] sorted by RAM, descending., Cari proses RAM terbesar yang tidak ada di whitelist., Eksekusi kill di thread terpisah agar tidak blocking tick(). Urutan: SIGTERM →…, Evaluasi kondisi sistem berdasarkan data dari dashboard. Args: ram_pct: RAM…, _do_kill()

### Community 29 - "Exception (29)"
Cohesion: 0.29
Nodes (11): Exception, chat(), list_models(), local_model_for(), ollama_host(), Check readiness untuk status: - server reachable - model list non-empty -…, readiness(), _generate_local() (+3 more)

### Community 30 - "System & Network Monitoring (30)"
Cohesion: 0.23
Nodes (12): _deep_merge(), _ensure_directories(), get_nested(), load_config(), Any, MON Configuration Manager. Menangani pemuatan konfigurasi dinamis (JSON) untuk…, Merge dua dict secara rekursif (deep merge). Untuk setiap key di override: -…, Pastikan semua direktori yang dibutuhkan ada. (+4 more)

### Community 31 - "System & Network Monitoring (31)"
Cohesion: 0.20
Nodes (12): _ensure_db_initialized(), Lazy initialization - hanya jalan saat pertama kali dipakai., Menyimpan snapshot harian. Hanya menyimpan jika data hari ini BELUM ada. Args:…, snapshot_metric(), file_lock(), init_mon_history_db(), migrate_json_to_sqlite(), Context manager untuk file locking dengan fcntl. (+4 more)

### Community 33 - "Get key temperature readi (33)"
Cohesion: 0.22
Nodes (8): Get key temperature readings (CPU, SSD, WiFi)., Baca temperatur kunci (CPU/NVMe/WiFi) via psutil., Baca fan RPM via psutil., read_fan_rpm(), _read_fan_rpm(), _read_key_temps(), read_temperatures(), Human-friendly route label untuk meta line/UI. Format konsisten dan tidak…

### Community 34 - "NetSpeedometer (34)"
Cohesion: 0.29
Nodes (5): NetSpeedometer, Alias backwards-compatible ke render.NetSpeedTracker. Nama 'NetSpeedometer'…, NetSpeedTracker, Track RX/TX network speed (bytes/sec). Ini adalah merge dari dua class yang…, Baca network stats terbaru dan hitung speed.

### Community 36 - "BaseException (36)"
Cohesion: 0.67
Nodes (3): BaseException, print_exception(), For cases where we want to surface an exception in a user-friendly way.

## Knowledge Gaps
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `run_live_dashboard()` connect `System & Network Monitoring (14)` to `System & Network Monitoring (32)`, `Get key temperature readi (33)`, `NetSpeedometer (34)`, `DiskIOSampler (35)`, `System & Network Monitoring (3)`, `System & Network Monitoring (5)`, `Interactive AI Ask Command (6)`, `System & Network Monitoring (0)`, `XRAY Forensic & OSINT Suite (11)`, `datetime (15)`, `System & Network Monitoring (17)`, `ChatSpinner (18)`, `ansi.py (19)`, `PowerReader (20)`, `System & Network Monitoring (23)`, `System & Network Monitoring (26)`, `System & Network Monitoring (31)`?**
  _High betweenness centrality (0.069) - this node is a cross-community bridge._
- **Why does `print_brief_error()` connect `System & Network Monitoring (0)` to `System & Network Monitoring (2)`, `XRAY Forensic & OSINT Suite (4)`, `System & Network Monitoring (5)`, `Interactive AI Ask Command (6)`, `AI Command Generator (7)`, `Interactive AI Ask Command (8)`, `ai-term (9)`, `BaseException (36)`, `XRAY Forensic & OSINT Suite (11)`, `System & Network Monitoring (14)`, `ansi.py (19)`, `_build_history() (21)`, `System & Network Monitoring (23)`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Why does `SentinelEngine` connect `System & Network Monitoring (3)` to `Command Execution & Safety (28)`, `System & Network Monitoring (14)`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **Should `System & Network Monitoring (0)` be split into smaller, more focused modules?**
  _Cohesion score 0.05512308015989901 - nodes in this community are weakly interconnected._
- **Should `Interactive AI Ask Command (1)` be split into smaller, more focused modules?**
  _Cohesion score 0.07373417721518988 - nodes in this community are weakly interconnected._
- **Should `System & Network Monitoring (2)` be split into smaller, more focused modules?**
  _Cohesion score 0.059887005649717516 - nodes in this community are weakly interconnected._
- **Should `System & Network Monitoring (3)` be split into smaller, more focused modules?**
  _Cohesion score 0.06386066763425254 - nodes in this community are weakly interconnected._