"""
MON Sentinel (The Guardian).
Sistem pengawas yang berjalan bersama 'ai mon live' untuk mencegah
System Freeze/Crash akibat OOM (Out of Memory).

Arsitektur:
    - Sentinel TIDAK membaca data sendiri.
    - Data RAM/Swap dikirim dari dashboard loop via tick().
    - Sentinel hanya mengevaluasi data dan mengambil tindakan.
    - Status dikembalikan ke dashboard untuk ditampilkan di UI.

5-PHASE ANTI-FREEZE MODEL:
    Phase 0 (SLEEP)       : Semua normal, sentinel standby (tidak menulis log).
    Phase 1 (WATCH)       : RAM fisik >= phase1_ram_pct → tampil di UI saja (tidak log).
    Phase 2 (WARN)        : RAM fisik >= phase2_ram_pct → mulai log & warning kuning.
    Phase 3 (SWAP_ACTIVE) : available RAM rendah atau zRAM + swapfile aktif → log intensif.
    Phase 4 (DANGER)      : available RAM kritis / swapfile tinggi → kill bertingkat:
                            Tier 1A (tab browser) -> Tier 1B (app biasa) -> Tier 2 (last-resort priority).

Semua threshold configurable via mon_config.json (tidak ada hardcode threshold).

CHANGELOG v3.0:
    - 3-Tier priority kill (never_kill / disposable / priority_apps last-resort)
    - Trigger Phase 3 & 4 memakai available RAM % + zRAM % + swapfile %
    - Confirm ticks + post-kill cooldown anti-spike
    - Auto-rotate log 5 MB ke mon_log-archive dengan cap tanggal
    - Log dimulai dari Phase 2+ tanpa double-log fase lebih rendah
"""

from __future__ import annotations

import os
import shutil
import time
import datetime
import threading
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    import psutil as psutil_type
else:
    psutil_type = None

import psutil

from system_logic.core.paths import SENTINEL_LOG_ARCHIVE
from . import config


_BROWSER_PROCESS_NAMES = frozenset({
    "brave", "brave-browser", "chrome", "chromium", "google-chrome",
    "firefox", "firefox-bin", "librewolf", "vivaldi", "opera", "msedge",
})
_FIREFOX_TAB_NAMES = frozenset({"isolated web co", "web content", "webextensions"})


# ==========================================================
# SENTINEL ENGINE
# ==========================================================

class SentinelEngine:
    """
    Mesin pengawas sistem 5-phase.

    Cara pakai di dashboard:
        sentinel = SentinelEngine()

        # Di main loop (setiap detik):
        result = sentinel.tick(ram_pct, swap_total_pct, swap_breakdown)

        # result["alert_level"] → 0=SLEEP, 1=WATCH, 2=WARN, 3=SWAP_ACTIVE, 4=DANGER
        # result["status"]      → string untuk UI
        # result["phase"]       → label phase
    """

    def __init__(self) -> None:
        self.cfg      = config.load_config()
        self.settings = self.cfg.get("sentinel", {})

        # Thread safety
        self._lock     = threading.Lock()
        self._log_lock = threading.Lock()

        # State
        self.active = self.settings.get("enabled", True)

        # Log path & archive path
        log_path_str = str(self.settings.get("log_path", "") or "").strip()
        if not log_path_str:
            log_path_str = "/tmp/sentinel.log"
        self.log_path = Path(log_path_str)

        archive_str = str(self.settings.get("archive_path", "") or "").strip()
        self.archive_dir = Path(archive_str) if archive_str else SENTINEL_LOG_ARCHIVE

        # Proteksi Tier 0 (never_kill) & Tier 2 (priority_apps)
        default_sentinel = config.DEFAULT_CONFIG.get("sentinel", {})
        never_kill_raw = self.settings.get("never_kill")
        if never_kill_raw is None:
            never_kill_raw = default_sentinel.get("never_kill", [])
        self.never_kill: set[str] = {str(x).strip() for x in never_kill_raw if str(x).strip()}
        self._never_kill_lower: set[str] = {x.lower() for x in self.never_kill}

        priority_raw = self.settings.get("priority_apps")
        if priority_raw is None:
            priority_raw = default_sentinel.get("priority_apps", [])
        self.priority_apps: set[str] = {str(x).strip() for x in priority_raw if str(x).strip()}

        # Kompatibilitas mundur: bila config lama masih memakai key 'whitelist',
        # item non-OS yang belum ada di never_kill dianggap sebagai priority_apps.
        for legacy_item in self.settings.get("whitelist", []) or []:
            item_s = str(legacy_item).strip()
            if item_s and item_s.lower() not in self._never_kill_lower and item_s.lower() not in {"python", "python3"}:
                self.priority_apps.add(item_s)
        self._priority_lower: set[str] = {x.lower() for x in self.priority_apps}

        self.protected_pids: set[int] = {os.getpid()}
        try:
            self.protected_pids.add(os.getppid())
        except Exception:
            pass
        if psutil:
            try:
                cur_proc = psutil.Process(os.getpid())
                for parent in cur_proc.parents():
                    pname = (parent.name() or "").lower()
                    if any(term in pname for term in ("fish", "bash", "zsh", "konsole", "terminal", "alacritty", "kitty", "wezterm", "tmux")):
                        self.protected_pids.add(parent.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                pass

        # --------------------------------------------------
        # THRESHOLDS — semua dari config, anti-freeze multi-tier
        # --------------------------------------------------
        t  = self.settings.get("thresholds", {})
        p1 = t.get("phase1_watch",       {})
        p2 = t.get("phase2_warn",        {})
        p3 = t.get("phase3_swap_active", {})
        p4 = t.get("phase4_danger",      {})

        self.limit_p1_ram            = float(p1.get("ram_pct", 78.0))
        self.limit_p2_ram            = float(p2.get("ram_pct", 84.0))
        self.limit_p3_avail          = float(p3.get("ram_avail_pct", 12.0))
        self.limit_p3_zram           = float(p3.get("zram_pct", 85.0))
        self.limit_p3_swap_file      = float(p3.get("swap_file_pct", 25.0))

        self.limit_p4_avail          = float(p4.get("ram_avail_pct", 6.0))
        self.limit_p4_zram           = float(p4.get("zram_pct", 92.0))
        self.limit_p4_swap_file      = float(p4.get("swap_file_pct", 40.0))
        self.limit_p4_zram_only_avail = float(p4.get("zram_only_avail_pct", 5.5))
        self.limit_p4_crit_avail     = float(p4.get("critical_ram_avail_pct", 2.5))
        self.limit_p4_crit_swap_file = float(p4.get("critical_swap_file_pct", 80.0))
        self.confirm_ticks           = max(1, int(p4.get("confirm_ticks", 3)))
        self.emergency_confirm_ticks = max(1, int(p4.get("emergency_confirm_ticks", 2)))
        self.min_victim_mb           = max(1.0, float(p4.get("min_victim_mb", 120.0)))
        self.post_kill_cooldown_sec  = max(0.0, float(p4.get("post_kill_cooldown_sec", 3.0)))

        self.kill_strategy           = str(self.settings.get("kill_strategy", "tiered_anti_freeze"))

        # --------------------------------------------------
        # LOGGING FREQUENCY & ROTATION (mulai catat di Phase 2+)
        # --------------------------------------------------
        lg = self.settings.get("logging", {})
        self.max_log_bytes   = int(max(0.001, float(lg.get("max_file_mb", 5.0))) * 1024 * 1024)
        self.log_interval_p2 = float(lg.get("phase2_interval_sec", 2.0))
        self.log_interval_p3 = float(lg.get("phase3_interval_sec", 1.0))
        self.log_interval_p4 = float(lg.get("phase4_interval_sec", 0.0))

        # Runtime state
        self.last_log_time_p2: float = 0.0
        self.last_log_time_p3: float = 0.0
        self.last_log_time_p4: float = 0.0
        self.last_logged_phase: int  = 0
        self.p4_streak: int          = 0
        self.last_kill_time: float   = 0.0
        self.last_action_summary: str = ""
        self.is_killing              = False
        self.status_message          = "SLEEP"

    def rule_summary(self, *, has_swap_file: bool = True) -> str:
        """Ringkasan singkat aturan pemicu Phase 4 untuk ditampilkan di UI."""
        if has_swap_file:
            return (
                f"Tab/App: Avail≤{self.limit_p4_avail:g}% & zRAM≥{self.limit_p4_zram:g}% & "
                f"Swap≥{self.limit_p4_swap_file:g}% · "
                f"Emergency: Swap≥{self.limit_p4_crit_swap_file:g}% or "
                f"(Avail≤{self.limit_p4_crit_avail:g}% & zRAM≥{self.limit_p4_zram:g}%)"
            )
        return (
            f"Tab/App: Avail≤{self.limit_p4_zram_only_avail:g}% & zRAM≥{self.limit_p4_zram:g}% · "
            f"Emergency: Avail≤{self.limit_p4_crit_avail:g}% & zRAM≥{self.limit_p4_zram:g}%"
        )

    # ----------------------------------------------------------
    # FORENSIC LOGGING & ARCHIVE ROTATION
    # ----------------------------------------------------------

    def _build_archive_path(self, now: Optional[datetime.datetime] = None) -> Path:
        """Buat path arsip bercap tanggal tanpa menimpa file yang sudah ada."""
        dt = now or datetime.datetime.now()
        date_tag = dt.strftime("%Y-%m-%d")
        first = self.archive_dir / f"sentinel-{date_tag}.log"
        if not first.exists():
            return first

        ts_tag = dt.strftime("%Y-%m-%d_%H%M%S")
        candidate = self.archive_dir / f"sentinel-{ts_tag}.log"
        if not candidate.exists():
            return candidate

        idx = 2
        while True:
            numbered = self.archive_dir / f"sentinel-{ts_tag}_{idx:02d}.log"
            if not numbered.exists():
                return numbered
            idx += 1

    def _rotate_log_if_needed(self, incoming_bytes: int = 0) -> None:
        """Pindahkan sentinel.log ke archive_dir jika ukurannya mendekati/mencapai batas."""
        if not self.log_path.exists():
            return
        try:
            current_size = self.log_path.stat().st_size
        except OSError:
            return
        if current_size <= 0 or (current_size + incoming_bytes) <= self.max_log_bytes:
            return

        self.archive_dir.mkdir(parents=True, exist_ok=True)
        dest = self._build_archive_path()
        shutil.move(str(self.log_path), str(dest))

    def _log_forensic(
        self,
        level:   str,
        ram:     float,
        swap:    float,
        message: str = "",
        *,
        sync:    Optional[bool] = None,
    ) -> None:
        """Tulis log ke file dengan batas ukuran otomatis & arsip bertanggal."""
        ts      = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        top_str = ", ".join(
            f"{n}({m:.0f}MB)" for n, m, _ in self._get_top_hogs(3)
        )
        line = (
            f"[{ts}] [{level}] "
            f"RAM:{ram:.1f}% SWAP:{swap:.1f}% | "
            f"{message} | Hogs: {top_str}\n"
        )
        incoming_bytes = len(line.encode("utf-8"))
        should_sync = (
            sync
            if sync is not None
            else level in {"PHASE_3", "PHASE_4", "ACTION_REQUIRED", "KILL_HARD", "KILL_SOFT", "KILL_FAIL", "KILL_ABORT"}
        )

        with self._log_lock:
            if not self.log_path.parent.exists():
                try:
                    self.log_path.parent.mkdir(parents=True, exist_ok=True)
                except (OSError, PermissionError) as e:
                    print(f"Sentinel: Cannot create log dir: {e}")
                    return

            try:
                self._rotate_log_if_needed(incoming_bytes)
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(line)
                    f.flush()
                    if should_sync:
                        os.fsync(f.fileno())
            except (OSError, IOError, PermissionError) as e:
                print(f"Sentinel Log Error: {e}")

    def _should_log(self, last_time: float, interval: float) -> bool:
        """Cek apakah sudah waktunya log berdasarkan interval phase."""
        if interval <= 0.0:
            return True
        return (time.time() - last_time) >= interval

    # ----------------------------------------------------------
    # PROCESS HELPERS
    # ----------------------------------------------------------

    def _get_top_hogs(self, limit: int = 5) -> List[Tuple[str, float, int]]:
        """Return [(name, rss_mb, pid)] sorted by RAM, descending."""
        if not psutil:
            return []
        procs: List[Tuple[str, float, int]] = []
        for p in psutil.process_iter(["name", "memory_info", "pid"]):
            try:
                mem = p.info.get("memory_info")
                if mem is None:
                    continue
                procs.append((
                    p.info.get("name", "unknown"),
                    mem.rss / (1024 * 1024),
                    p.info.get("pid", 0),
                ))
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError, KeyError):
                continue
        procs.sort(key=lambda x: x[1], reverse=True)
        return procs[:limit]

    @staticmethod
    def _is_browser_renderer(name_low: str, cmdline: Any) -> bool:
        """Deteksi proses tab/renderer browser (bukan main process / bukan editor)."""
        if name_low in _FIREFOX_TAB_NAMES:
            return True
        if name_low in _BROWSER_PROCESS_NAMES and isinstance(cmdline, (list, tuple)):
            return any(str(arg) == "--type=renderer" or str(arg).startswith("--type=renderer") for arg in cmdline)
        return False

    def _select_victim(self, *, allow_priority: bool = False) -> Tuple[Optional["psutil_type.Process"], str, float]:
        """
        Pilih korban secara bertingkat agar aplikasi kerja tetap terlindungi selama mungkin:
        - Tier 1A (TAB) : tab/renderer browser terberat (>= min_victim_mb)
        - Tier 1B (APP) : proses non-prioritas terberat (>= min_victim_mb)
        - Tier 2 (PRIO) : aplikasi prioritas (hanya bila allow_priority=True & Tier 1 kosong)
        """
        if not psutil:
            return None, "", 0.0

        tab_candidates:  List[Tuple["psutil_type.Process", float]] = []
        app_candidates:  List[Tuple["psutil_type.Process", float]] = []
        prio_candidates: List[Tuple["psutil_type.Process", float]] = []

        for p in psutil.process_iter(["name", "memory_info", "pid", "cmdline"]):
            try:
                pid = int(p.info.get("pid") or 0)
                if pid <= 2 or pid in self.protected_pids:
                    continue

                name = str(p.info.get("name") or "").strip()
                if not name or name.startswith("["):
                    continue

                mem_info = p.info.get("memory_info")
                if mem_info is None:
                    continue
                rss_mb = float(mem_info.rss) / (1024 * 1024)
                if rss_mb < self.min_victim_mb:
                    continue

                name_low = name.lower()
                if name_low in self._never_kill_lower:
                    continue

                if name_low in self._priority_lower:
                    if allow_priority:
                        prio_candidates.append((p, rss_mb))
                    continue

                if self.kill_strategy == "tiered_anti_freeze" and self._is_browser_renderer(
                    name_low, p.info.get("cmdline")
                ):
                    tab_candidates.append((p, rss_mb))
                else:
                    app_candidates.append((p, rss_mb))
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError, KeyError, ValueError):
                continue

        if tab_candidates:
            tab_candidates.sort(key=lambda x: x[1], reverse=True)
            proc, mb = tab_candidates[0]
            return proc, "TAB", mb

        if app_candidates:
            app_candidates.sort(key=lambda x: x[1], reverse=True)
            proc, mb = app_candidates[0]
            return proc, "APP", mb

        if allow_priority and prio_candidates:
            prio_candidates.sort(key=lambda x: x[1], reverse=True)
            proc, mb = prio_candidates[0]
            return proc, "PRIO", mb

        return None, "", 0.0

    def _execute_kill(
        self,
        target:   "psutil_type.Process",
        reason:   str,
        ram_pct:  float,
        swap_pct: float,
    ) -> None:
        """
        Eksekusi kill di thread terpisah agar tidak blocking tick().
        Urutan: SIGTERM → tunggu 3s → SIGKILL jika masih hidup.
        """
        if not target:
            return

        with self._lock:
            if self.is_killing:
                return
            self.is_killing = True

        def _do_kill() -> None:
            try:
                if not target.is_running():
                    self._log_forensic("KILL_SKIP", ram_pct, swap_pct, "Target already terminated")
                    return

                name = target.name()
                pid  = target.pid

                self._log_forensic(
                    "ACTION_REQUIRED", ram_pct, swap_pct,
                    f"Target: {name} (PID {pid}). Reason: {reason}"
                )

                target.terminate()
                _gone, alive = psutil.wait_procs([target], timeout=3)

                if alive:
                    for proc in alive:
                        try:
                            proc.kill()
                            self._log_forensic(
                                "KILL_HARD", ram_pct, swap_pct,
                                f"SIGKILL → {name}"
                            )
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                else:
                    self._log_forensic(
                        "KILL_SOFT", ram_pct, swap_pct,
                        f"{name} terminated gracefully"
                    )

            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError) as e:
                self._log_forensic("KILL_FAIL", ram_pct, swap_pct, f"Failed: {e}")
            finally:
                with self._lock:
                    self.last_kill_time = time.monotonic()
                    self.is_killing = False

        t = threading.Thread(target=_do_kill, daemon=True)
        t.start()

    # ----------------------------------------------------------
    # TICK — dipanggil dari dashboard loop setiap detik
    # ----------------------------------------------------------

    def tick(
        self,
        ram_pct:        float,
        swap_total_pct: float,
        swap_breakdown: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Evaluasi kondisi sistem berdasarkan data dari dashboard.

        Args:
            ram_pct:        RAM fisik usage % (dari psutil.virtual_memory)
            swap_total_pct: Swap aggregate % (zRAM + swapfile, dari psutil.swap_memory)
            swap_breakdown: List per-device dari collect_swap_breakdown()
                            Setiap entry: {name, filename, type, total, used, pct}

        Returns:
            Dict:
                active      (bool) — apakah sentinel enabled
                alert_level (int)  — 0=SLEEP,1=WATCH,2=WARN,3=SWAP_ACTIVE,4=DANGER
                status      (str)  — string untuk UI
                phase       (str)  — label phase
                ram_pct     (float)
                swap_pct    (float)
        """
        if not psutil or not self.active:
            return {
                "active":      False,
                "alert_level": 0,
                "status":      "DISABLED",
                "phase":       "DISABLED",
                "ram_pct":     ram_pct,
                "swap_pct":    swap_total_pct,
                "rule_summary": self.rule_summary(),
                "last_action":  self.last_action_summary,
            }

        now         = time.time()
        alert_level = 0
        status      = "SLEEP"
        phase       = "SLEEP"

        # --------------------------------------------------
        # Baca available RAM, zRAM %, dan swapfile %
        # --------------------------------------------------
        zram_total = 0
        zram_used  = 0
        swap_file_total = 0
        swap_file_used  = 0
        swap_file_pct   = 0.0

        for entry in swap_breakdown:
            if entry.get("name") == "zRAM":
                zram_total += int(entry.get("total", 0))
                zram_used  += int(entry.get("used",  0))
            elif entry.get("name") == "SWAP":
                swap_file_total += int(entry.get("total", 0))
                swap_file_used  += int(entry.get("used",  0))
                if swap_file_total <= 0:
                    swap_file_pct = max(swap_file_pct, float(entry.get("pct", 0.0)))

        if swap_file_total > 0:
            swap_file_pct = (swap_file_used / swap_file_total) * 100.0
        zram_pct = (zram_used / zram_total * 100.0) if zram_total > 0 else 0.0

        try:
            vm = psutil.virtual_memory()
            ram_total_b = float(getattr(vm, "total", 0) or 0)
            ram_avail_b = getattr(vm, "available", None)
            if ram_total_b > 0 and ram_avail_b is not None:
                ram_avail_pct = (float(ram_avail_b) / ram_total_b) * 100.0
            else:
                ram_avail_pct = max(0.0, 100.0 - float(ram_pct))
        except Exception:
            ram_avail_pct = max(0.0, 100.0 - float(ram_pct))

        has_swap_file = swap_file_total > 0 or swap_file_pct > 0.0
        has_zram = zram_total > 0
        zram_high = (zram_pct >= self.limit_p4_zram) if has_zram else True

        if has_swap_file:
            normal_p4 = (
                ram_avail_pct <= self.limit_p4_avail
                and zram_high
                and swap_file_pct >= self.limit_p4_swap_file
            )
            is_critical_last_resort = (
                swap_file_pct >= self.limit_p4_crit_swap_file
                or (ram_avail_pct <= self.limit_p4_crit_avail and zram_high)
            )
        else:
            normal_p4 = (ram_avail_pct <= self.limit_p4_zram_only_avail) and zram_high
            is_critical_last_resort = (ram_avail_pct <= self.limit_p4_crit_avail) and zram_high

        is_phase4 = normal_p4 or is_critical_last_resort
        required_ticks = self.emergency_confirm_ticks if is_critical_last_resort else self.confirm_ticks
        is_phase3 = (
            ram_avail_pct <= self.limit_p3_avail
            or (zram_pct >= self.limit_p3_zram and swap_file_pct >= self.limit_p3_swap_file)
        )
        is_phase2 = ram_pct >= self.limit_p2_ram
        is_phase1 = ram_pct >= self.limit_p1_ram

        # --------------------------------------------------
        # Evaluasi fase tertinggi:
        # Phase 0 (SLEEP) & Phase 1 (WATCH) hanya tampil di UI, tidak ditulis ke log.
        # Logging dimulai dari Phase 2 (WARN) ke atas tanpa double-log fase lebih rendah.
        # --------------------------------------------------
        if is_phase4:
            self.p4_streak += 1
            alert_level = 4
            phase       = "PHASE 4"
            kill_reason = (
                f"DANGER avail {ram_avail_pct:.1f}% / swapfile {swap_file_pct:.1f}%"
            )

            in_cooldown = (
                self.last_kill_time > 0.0
                and (time.monotonic() - self.last_kill_time) < self.post_kill_cooldown_sec
            )

            if self.is_killing:
                status = f"KILLING...  AVAIL:{ram_avail_pct:.1f}%  SWAP:{swap_file_pct:.1f}%"
            elif self.p4_streak < required_ticks:
                status = (
                    f"CRITICAL ({self.p4_streak}/{required_ticks})  "
                    f"AVAIL:{ram_avail_pct:.1f}%  SWAP:{swap_file_pct:.1f}%"
                )
                if self.last_logged_phase != 4:
                    self._log_forensic(
                        "PHASE_4", ram_pct, swap_total_pct,
                        f"Critical pressure ({self.p4_streak}/{required_ticks}): {kill_reason}",
                    )
            elif in_cooldown:
                status = f"COOLDOWN...  AVAIL:{ram_avail_pct:.1f}%  SWAP:{swap_file_pct:.1f}%"
            else:
                victim, tier, v_mb = self._select_victim(allow_priority=is_critical_last_resort)
                if victim:
                    try:
                        vname = victim.name()
                    except Exception:
                        vname = "unknown"
                    tier_tag = "TAB" if tier == "TAB" else ("PRIO" if tier == "PRIO" else "APP")
                    status = f"KILLING {tier_tag} {vname} ({v_mb:.0f}MB)  AVAIL:{ram_avail_pct:.1f}%"
                    ts_short = datetime.datetime.now().strftime("%H:%M:%S")
                    self.last_action_summary = (
                        f"[{ts_short}] {tier_tag} {vname} ({v_mb:.0f}MB) @ "
                        f"Avail {ram_avail_pct:.1f}%, Swap {swap_file_pct:.1f}%"
                    )
                    self._log_forensic(
                        "PHASE_4", ram_pct, swap_total_pct,
                        f"DANGER [{tier_tag}] — killing {vname} ({v_mb:.0f}MB). {kill_reason}",
                    )
                    self._execute_kill(victim, f"[{tier_tag}] {kill_reason}", ram_pct, swap_total_pct)
                else:
                    abort_interval = max(2.0, self.log_interval_p4)
                    if self.last_logged_phase != 4 or self._should_log(self.last_log_time_p4, abort_interval):
                        self._log_forensic(
                            "KILL_ABORT", ram_pct, swap_total_pct,
                            f"No victim >= {self.min_victim_mb:.0f}MB (last_resort={is_critical_last_resort})",
                        )
                        self.last_log_time_p4 = now
                    status = f"DANGER — NO VICTIM (AVAIL:{ram_avail_pct:.1f}%)"
            self.last_logged_phase = 4

        elif self.is_killing:
            self.p4_streak = 0
            alert_level = 4
            phase  = "PHASE 4"
            status = f"KILLING...  AVAIL:{ram_avail_pct:.1f}%  SWAP:{swap_file_pct:.1f}%"
            self.last_logged_phase = 4

        elif is_phase3:
            self.p4_streak = 0
            alert_level = 3
            phase       = "PHASE 3"
            status      = (
                f"SWAP ACTIVE  "
                f"AVAIL:{ram_avail_pct:.1f}%  "
                f"zRAM:{zram_pct:.0f}%  SWAP:{swap_file_pct:.1f}%"
            )

            if self.last_logged_phase != 3 or self._should_log(self.last_log_time_p3, self.log_interval_p3):
                self._log_forensic(
                    "PHASE_3", ram_pct, swap_total_pct,
                    f"Swap active — avail {ram_avail_pct:.1f}%, zRAM {zram_pct:.0f}%, swapfile {swap_file_pct:.1f}%",
                )
                self.last_log_time_p3 = now
            self.last_logged_phase = 3

        elif is_phase2:
            self.p4_streak = 0
            alert_level = 2
            phase       = "PHASE 2"
            status      = f"WARN  RAM:{ram_pct:.1f}%  AVAIL:{ram_avail_pct:.1f}%"

            if self.last_logged_phase != 2 or self._should_log(self.last_log_time_p2, self.log_interval_p2):
                self._log_forensic(
                    "PHASE_2", ram_pct, swap_total_pct,
                    f"Warning — RAM {ram_pct:.1f}% (avail {ram_avail_pct:.1f}%)",
                )
                self.last_log_time_p2 = now
            self.last_logged_phase = 2

        elif is_phase1:
            self.p4_streak = 0
            alert_level = 1
            phase       = "PHASE 1"
            status      = f"WATCH  RAM:{ram_pct:.1f}%  AVAIL:{ram_avail_pct:.1f}%"
            self.last_logged_phase = 0

        else:
            self.p4_streak = 0
            self.last_logged_phase = 0

        self.status_message = status

        return {
            "active":         True,
            "alert_level":    alert_level,
            "status":         status,
            "phase":          phase,
            "ram_pct":        ram_pct,
            "swap_pct":       swap_total_pct,
            "ram_avail_pct":  ram_avail_pct,
            "zram_pct":       zram_pct,
            "swap_file_pct":  swap_file_pct,
            "rule_summary":   self.rule_summary(has_swap_file=has_swap_file),
            "last_action":    self.last_action_summary,
        }