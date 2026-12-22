"""
MON Sentinel (The Guardian).
Sistem pengawas yang berjalan bersama 'ai mon live' untuk mencegah
System Freeze/Crash akibat OOM (Out of Memory).

Arsitektur:
    - Sentinel TIDAK membaca data sendiri.
    - Data RAM/Swap dikirim dari dashboard loop via tick().
    - Sentinel hanya mengevaluasi data dan mengambil tindakan.
    - Status dikembalikan ke dashboard untuk ditampilkan di UI.

5-PHASE MODEL:
    Phase 0 (SLEEP)       : Semua normal, sentinel tidur.
    Phase 1 (WATCH)       : RAM >= phase1_ram_pct → log forensic mulai.
    Phase 2 (WARN)        : RAM >= phase2_ram_pct → visual warning ke UI.
    Phase 3 (SWAP_ACTIVE) : RAM total (fisik+zRAM) >= phase3_ram_total_pct
                            → kernel autopilot swap, sentinel log intensif.
    Phase 4 (DANGER)      : Swap file >= phase4_swap_file_pct → KILL process.

Semua threshold configurable via mon_config.json (tidak ada hardcode threshold).

CHANGELOG v2.0:
    - 5-phase model menggantikan 3-phase lama
    - tick() sekarang terima ram_pct, swap_total_pct, swap_breakdown
    - Phase 3 trigger dari ram_total_pct (RAM+zRAM gabungan)
    - Phase 4 trigger dari swap_file_pct (swap file saja)
    - Logging frequency per phase (configurable)
    - _execute_kill() tetap non-blocking (thread terpisah)
    - Semua threshold baca dari config, zero hardcode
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

        # Whitelist — tidak akan di-kill di Phase 4
        self.whitelist: set[Any] = set(self.settings.get("whitelist", []))
        if psutil:
            try:
                self.whitelist.add(psutil.Process(os.getpid()).name())
                self.whitelist.add("ai-term")
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                pass

        # --------------------------------------------------
        # THRESHOLDS — semua dari config, zero hardcode
        # --------------------------------------------------
        t  = self.settings.get("thresholds", {})
        p1 = t.get("phase1_watch",       {})
        p2 = t.get("phase2_warn",        {})
        p3 = t.get("phase3_swap_active", {})
        p4 = t.get("phase4_danger",      {})

        # Phase 1: RAM fisik >= ini → mulai watch & log
        self.limit_p1_ram       = float(p1.get("ram_pct",         75.0))

        # Phase 2: RAM fisik >= ini → visual warning
        self.limit_p2_ram       = float(p2.get("ram_pct",         80.0))

        # Phase 3: (ram_used + zram_used) / (ram_total + zram_total) >= ini
        self.limit_p3_total     = float(p3.get("ram_total_pct",   85.0))

        # Phase 4: swap FILE (disk) >= ini → kill
        self.limit_p4_swap_file = float(p4.get("swap_file_pct",   95.0))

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
        self.last_logged_phase: int  = 0
        self.is_killing              = False
        self.status_message          = "SLEEP"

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

    def _find_victim(self) -> Optional["psutil_type.Process"]:
        """Cari proses RAM terbesar yang tidak ada di whitelist."""
        if not psutil:
            return None

        candidates: List[Tuple["psutil_type.Process", int]] = []
        for p in psutil.process_iter(["name", "memory_info", "pid", "username"]):
            try:
                name     = p.info.get("name", "")
                mem_info = p.info.get("memory_info")
                if not name or mem_info is None:
                    continue
                if name in self.whitelist:
                    continue
                candidates.append((p, mem_info.rss))
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError, KeyError):
                continue

        candidates.sort(key=lambda x: x[1], reverse=True)
        return candidates[0][0] if candidates else None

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

                # Soft kill dulu
                target.terminate()
                gone, alive = psutil.wait_procs([target], timeout=3)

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
            }

        now         = time.time()
        alert_level = 0
        status      = "SLEEP"
        phase       = "SLEEP"

        # --------------------------------------------------
        # Hitung RAM total gabungan (fisik + zRAM)
        # untuk trigger Phase 3
        # --------------------------------------------------
        zram_total = 0
        zram_used  = 0
        swap_file_pct = 0.0

        for entry in swap_breakdown:
            if entry.get("name") == "zRAM":
                zram_total += int(entry.get("total", 0))
                zram_used  += int(entry.get("used",  0))
            elif entry.get("name") == "SWAP":
                swap_file_pct = float(entry.get("pct", 0.0))

        # Hitung % RAM total (fisik + zRAM) dari psutil
        try:
            vm          = psutil.virtual_memory()
            ram_used_b  = vm.used
            ram_total_b = vm.total
            combined_used  = ram_used_b  + zram_used
            combined_total = ram_total_b + zram_total
            ram_total_pct  = (combined_used / combined_total * 100.0) if combined_total > 0 else 0.0
        except Exception:
            ram_total_pct = ram_pct  # fallback

        # --------------------------------------------------
        # Evaluasi fase tertinggi:
        # Phase 0 (SLEEP) & Phase 1 (WATCH) hanya tampil di UI, tidak ditulis ke log.
        # Logging dimulai dari Phase 2 (WARN) ke atas tanpa double-log fase lebih rendah.
        # --------------------------------------------------
        if swap_file_pct >= self.limit_p4_swap_file:
            alert_level = 4
            phase       = "PHASE 4"
            kill_reason = f"DANGER swap file {swap_file_pct:.1f}% >= {self.limit_p4_swap_file:.0f}%"

            if not self.is_killing:
                victim = self._find_victim()
                if victim:
                    try:
                        vname = victim.name()
                    except Exception:
                        vname = "unknown"
                    status = f"KILLING {vname}  ({kill_reason})"
                    self._log_forensic(
                        "PHASE_4", ram_pct, swap_total_pct,
                        f"DANGER — killing {vname}. {kill_reason}",
                    )
                    self._execute_kill(victim, kill_reason, ram_pct, swap_total_pct)
                else:
                    self._log_forensic(
                        "KILL_ABORT", ram_pct, swap_total_pct,
                        "No victim — semua proses di whitelist",
                    )
                    status = "DANGER — NO VICTIM (semua di whitelist)"
            else:
                status = f"KILLING...  SWAP:{swap_file_pct:.1f}%"
            self.last_logged_phase = 4

        elif self.is_killing:
            alert_level = 4
            phase  = "PHASE 4"
            status = f"KILLING...  RAM:{ram_pct:.1f}%  SWAP:{swap_file_pct:.1f}%"
            self.last_logged_phase = 4

        elif ram_total_pct >= self.limit_p3_total:
            alert_level = 3
            phase       = "PHASE 3"
            status      = (
                f"SWAP ACTIVE  "
                f"RAM+zRAM:{ram_total_pct:.1f}%  "
                f"SWAP:{swap_file_pct:.1f}%"
            )

            if self.last_logged_phase != 3 or self._should_log(self.last_log_time_p3, self.log_interval_p3):
                self._log_forensic(
                    "PHASE_3", ram_pct, swap_total_pct,
                    f"Swap active — RAM+zRAM {ram_total_pct:.1f}% >= {self.limit_p3_total:.0f}%",
                )
                self.last_log_time_p3 = now
            self.last_logged_phase = 3

        elif ram_pct >= self.limit_p2_ram:
            alert_level = 2
            phase       = "PHASE 2"
            status      = f"WARN  RAM:{ram_pct:.1f}%"

            if self.last_logged_phase != 2 or self._should_log(self.last_log_time_p2, self.log_interval_p2):
                self._log_forensic(
                    "PHASE_2", ram_pct, swap_total_pct,
                    f"Warning — RAM fisik {ram_pct:.1f}% >= {self.limit_p2_ram:.0f}%",
                )
                self.last_log_time_p2 = now
            self.last_logged_phase = 2

        elif ram_pct >= self.limit_p1_ram:
            alert_level = 1
            phase       = "PHASE 1"
            status      = f"WATCH  RAM:{ram_pct:.1f}%"
            self.last_logged_phase = 0

        else:
            self.last_logged_phase = 0

        self.status_message = status

        return {
            "active":         True,
            "alert_level":    alert_level,
            "status":         status,
            "phase":          phase,
            "ram_pct":        ram_pct,
            "swap_pct":       swap_total_pct,
            "ram_total_pct":  ram_total_pct,
            "swap_file_pct":  swap_file_pct,
        }