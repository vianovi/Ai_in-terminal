"""
MON Battery Intelligence Report (`ai mon batt`).

Menyediakan laporan kesehatan dan daya baterai secara ringkas & informatif:
- Kesehatan kapasitas (usable vs design), jumlah siklus, batas pengisian (charge limit), dan teknologi
- Daya langsung (persen, status adapter, arah arus masuk/keluar, watt/volt/amp, CPU package via RAPL)
- Pencatatan snapshot harian otomatis ke SQLite MON (`battery`)
- Mode `--history`, `--compare` (N hari / tanggal / rentang), dan `--full` tanpa clutter detail live
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import date as _date, timedelta as _timedelta
from typing import Any, List, Optional

from system_logic.terminal import ansi

from ..collectors.hardware import PowerReader
from ..config import get_nested, load_config
from ..storage import (
    get_category_metrics,
    snapshot_metric,
)
from .report_common import (
    build_compare_summary_label as _build_compare_summary_label,
    compute_metric_delta as _compute_metric_delta,
    format_label as _lbl,
    is_valid_iso_date as _is_valid_iso_date,
    parse_compare_token as _parse_compare_token,
)


@dataclass
class BatteryReportOptions:
    """Parsed CLI options untuk `ai mon batt`."""

    use_sudo: bool = False
    show_history: bool = False
    full_history: bool = False
    compare_date: Optional[str] = None
    compare_end_date: Optional[str] = None
    compare_days: Optional[int] = None
    as_json: bool = False
    show_help: bool = False
    error: Optional[str] = None


@dataclass
class BatteryDiagnostic:
    """Ringkasan penilaian kesehatan dan peringatan baterai."""

    status: str  # HEALTHY | ATTENTION | CRITICAL
    color: str
    alerts: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


# ==========================================================
# CLI Argument Parsing & Help
# ==========================================================

def parse_battery_args(args: List[str]) -> BatteryReportOptions:
    """Parse argumen CLI untuk `ai mon batt` (tanpa --only)."""
    opts = BatteryReportOptions()
    i = 0
    while i < len(args):
        raw = str(args[i] or "").strip()
        if not raw:
            i += 1
            continue
        if raw in ("-h", "--help", "help"):
            opts.show_help = True
            return opts
        if raw == "--sudo":
            opts.use_sudo = True
            i += 1
            continue
        if raw == "--history":
            opts.show_history = True
            if i + 1 < len(args) and _is_valid_iso_date(str(args[i + 1] or "").strip()):
                opts.compare_date = str(args[i + 1]).strip()
                i += 2
            else:
                i += 1
            continue
        if raw.startswith("--history="):
            val = raw.split("=", 1)[1].strip()
            if not _is_valid_iso_date(val):
                opts.error = f"Format tanggal --history tidak valid: '{val}' (gunakan YYYY-MM-DD)."
                return opts
            opts.show_history = True
            opts.compare_date = val
            i += 1
            continue
        if raw == "--full":
            opts.show_history = True
            opts.full_history = True
            i += 1
            continue
        if raw == "--compare":
            if i + 1 >= len(args):
                opts.error = "Opsi --compare membutuhkan jumlah hari atau tanggal (YYYY-MM-DD)."
                return opts
            opts.show_history = True
            err = _parse_compare_token(str(args[i + 1] or ""), opts)
            if err:
                opts.error = err
                return opts
            if (
                opts.compare_date
                and opts.compare_end_date is None
                and i + 2 < len(args)
                and _is_valid_iso_date(str(args[i + 2] or "").strip())
            ):
                d1, d2 = sorted([opts.compare_date, str(args[i + 2]).strip()])
                opts.compare_date, opts.compare_end_date = d1, d2
                i += 3
            else:
                i += 2
            continue
        if raw.startswith("--compare="):
            opts.show_history = True
            err = _parse_compare_token(raw.split("=", 1)[1], opts)
            if err:
                opts.error = err
                return opts
            i += 1
            continue
        if raw == "--json":
            opts.as_json = True
            i += 1
            continue
        opts.error = f"Argumen tidak dikenal: {raw}. Lihat 'ai mon batt --help'."
        return opts

    if opts.full_history and (opts.compare_date or opts.compare_end_date or opts.compare_days is not None):
        opts.error = "Opsi --full menampilkan semua data tanpa compare; jangan digabung dengan --compare."
    return opts


def print_battery_help() -> None:
    """Tampilkan bantuan khusus untuk `ai mon batt`."""
    ansi.print_info("AI Monitor — Battery Intelligence & History (`ai mon batt`)")
    print()
    print(f"{ansi.c_bold()}PENGGUNAAN{ansi.c_reset()}")
    print("  ai mon batt [--sudo] [--json]")
    print("  ai mon batt --history [--compare TARGET] [--full] [--json]")
    print()
    print(f"{ansi.c_bold()}OPSI{ansi.c_reset()}")
    print("  --sudo                     Baca daya CPU package (Intel RAPL) bila butuh privilege")
    print("  --history                  Mode riwayat & perbandingan historis (default 30 hari)")
    print("  --compare N | TGL [TGL2]   Compare N hari terakhir (mis. 5 / 30d), vs TGL, atau TGL1..TGL2")
    print("  --full                     Tampilkan seluruh riwayat snapshot tanpa compare")
    print("  --json                     Keluarkan hasil terstruktur dalam format JSON")
    print("  -h, --help                 Tampilkan bantuan ini")
    print()
    print(f"{ansi.c_bold()}CONTOH{ansi.c_reset()}")
    print("  ai mon batt")
    print("  ai mon batt --history")
    print("  ai mon batt --history --compare 7")
    print("  ai mon batt --history --compare 2025-12-28 2026-02-17")
    print("  ai mon batt --history --full")
    print()


# ==========================================================
# Formatting & Conditional Badges
# ==========================================================

def _draw_health_bar(pct: float, width: int = 12, *, color: Optional[str] = None) -> tuple[str, str]:
    val = max(0.0, min(100.0, float(pct)))
    fill = int(width * val / 100.0)
    col = color or (ansi.c_green() if val >= 80 else (ansi.c_yellow() if val >= 50 else ansi.c_red()))
    bar = f"{col}{'█' * fill}{ansi.c_dim()}{'░' * (width - fill)}{ansi.c_reset()}"
    return bar, col


def _health_badge(health_pct: float) -> tuple[str, str, str]:
    if health_pct >= 80.0:
        return "😄", ansi.c_green(), "Sangat Baik"
    if health_pct >= 65.0:
        return "🙂", ansi.c_yellow(), "Normal"
    if health_pct >= 50.0:
        return "😕", ansi.c_yellow(), "Mulai Menurun"
    return "😵", ansi.c_red(), "Perlu Ganti"


def _level_badge(pct: int, *, plugged: Optional[bool], status_raw: str) -> tuple[str, str, str]:
    st_low = status_raw.lower()
    if "full" in st_low:
        return "🔋", ansi.c_green(), "Penuh"
    if "charging" in st_low and "not charging" not in st_low:
        return "⚡", ansi.c_cyan(), "Mengisi"
    if plugged:
        return "🔌", ansi.c_cyan(), "Tersambung"
    if pct <= 15:
        return "🪫", ansi.c_red(), "Baterai Kritis!"
    if pct <= 30:
        return "😟", ansi.c_yellow(), "Baterai Rendah"
    return "🔋", ansi.c_green(), "Normal"


def _cycle_badge(cycles: int) -> tuple[str, str, str]:
    if cycles >= 800:
        return "🥵", ansi.c_red(), "Tinggi"
    if cycles >= 500:
        return "😓", ansi.c_yellow(), "Sedang-Tinggi"
    if cycles >= 200:
        return "🔋", ansi.c_cyan(), "Normal"
    return "🌱", ansi.c_green(), "Rendah"


def _status_badge(status: str) -> str:
    return {
        "HEALTHY": "✅ HEALTHY",
        "ATTENTION": "⚠️ ATTENTION",
        "CRITICAL": "🚨 CRITICAL",
    }.get(status, status)


def _estimate_time_line(cap: dict[str, Any], live: dict[str, Any]) -> Optional[tuple[str, str]]:
    """Hitung estimasi waktu selesai cas atau sisa pakai (pakai psutil atau kalkulasi Wh/W)."""
    st = str(live.get("status_raw") or "")
    st_low = st.lower()
    is_charging = "charg" in st_low and "not charging" not in st_low and "discharg" not in st_low
    is_discharging = "discharg" in st_low

    secs_raw = live.get("secs_left")
    if isinstance(secs_raw, int) and secs_raw > 0:
        est = _format_duration_sec(secs_raw)
        if est:
            lbl = "Penuh dalam" if is_charging else "Estimasi Sisa"
            return lbl, f"⏳ {est}"

    e_now = live.get("energy_now_wh")
    if not isinstance(e_now, (int, float)):
        return None

    if is_charging and cap.get("ok") and str(cap.get("unit") or "Wh") == "Wh":
        w_in = live.get("battery_in_w") or live.get("battery_direction_w")
        if isinstance(w_in, (int, float)) and float(w_in) > 0.2:
            lim = cap.get("charge_limit_pct")
            lim_pct = int(lim) if isinstance(lim, int) and 0 < lim <= 100 else 100
            target_wh = float(cap["full"]) * (lim_pct / 100.0)
            if target_wh > float(e_now):
                secs = int(((target_wh - float(e_now)) / float(w_in)) * 3600)
                est = _format_duration_sec(secs)
                if est:
                    suffix = f" (estimasi ke {lim_pct}%)" if lim_pct < 100 else " (estimasi ke 100%)"
                    lbl = f"Cas ke {lim_pct}%" if lim_pct < 100 else "Penuh dalam"
                    return lbl, f"⏳ ~{est}{ansi.c_dim()}{suffix}{ansi.c_reset()}"

    if is_discharging:
        w_out = live.get("battery_out_w") or live.get("battery_direction_w")
        if isinstance(w_out, (int, float)) and float(w_out) > 0.2 and float(e_now) > 0:
            secs = int((float(e_now) / float(w_out)) * 3600)
            est = _format_duration_sec(secs)
            if est:
                return "Estimasi Sisa", f"⏳ ~{est} {ansi.c_dim()}(estimasi daya saat ini){ansi.c_reset()}"

    return None


def _format_duration_sec(secs: Optional[int]) -> str:
    if secs is None or secs <= 0:
        return ""
    mins = int(secs // 60)
    hours, rem_m = divmod(mins, 60)
    if hours >= 24:
        days, rem_h = divmod(hours, 24)
        return f"{days} hari {rem_h} jam"
    if hours > 0:
        return f"{hours} jam {rem_m} mnt"
    return f"{rem_m} mnt"


def _format_watt(w: Optional[float]) -> str:
    if w is None:
        return "N/A"
    abs_w = abs(float(w))
    if abs_w < 1.0:
        return f"{w * 1000.0:.0f} mW"
    return f"{w:.2f} W"


# ==========================================================
# History Delta Helpers
# ==========================================================

def _format_delta_line(metric: str, delta: dict[str, Any], *, unit: str = "%") -> str:
    lat_val = float(delta["latest_value"])
    ref_val = float(delta["ref_value"])
    if metric == "cycle_count":
        lat_s = f"{int(round(lat_val)):,}x"
        ref_s = f"{int(round(ref_val)):,}x"
    else:
        lat_s = f"{lat_val:.2f}{unit}"
        ref_s = f"{ref_val:.2f}{unit}"

    if delta["ref_date"] == delta["latest_date"]:
        return f"{lat_s} {ansi.c_dim()}[{delta['latest_date']}] (baru 1 snapshot){ansi.c_reset()}"

    diff_val = float(delta["diff"])
    span_days = int(delta.get("span_days") or 0)
    days_txt = f"{span_days} hari"
    rate_txt = ""
    if metric == "cycle_count":
        diff_s = f"{int(round(diff_val)):+,}x"
        emo, dcol = ("🔄", ansi.c_cyan()) if diff_val > 0 else ("⚪", ansi.c_dim())
        if span_days > 0 and diff_val != 0:
            rate_txt = f" · ~{diff_val / span_days:.2f} siklus/hari"
    elif diff_val <= -5.0:
        diff_s = f"{diff_val:+.2f}{unit}"
        emo, dcol = "📉", ansi.c_red()
    elif diff_val < 0:
        diff_s = f"{diff_val:+.2f}{unit}"
        emo, dcol = "📉", ansi.c_yellow()
    elif diff_val > 0:
        diff_s = f"{diff_val:+.2f}{unit}"
        emo, dcol = "📈", ansi.c_green()
    else:
        diff_s = f"{diff_val:+.2f}{unit}"
        emo, dcol = "✨", ansi.c_green()

    if span_days > 0:
        per_day = diff_val / span_days
        if metric == "health_pct":
            rate_txt = f" · {dcol}~{per_day:+.3f}%/hari{ansi.c_reset()}"
        elif metric == "capacity_full":
            if abs(per_day) < 0.1 and unit.strip() == "Wh":
                rate_txt = f" · {dcol}~{per_day * 1000.0:+.1f} mWh/hari{ansi.c_reset()}"
            else:
                rate_txt = f" · {dcol}~{per_day:+.2f}{unit}/hari{ansi.c_reset()}"

    return (
        f"{ref_s} {ansi.c_dim()}[{delta['ref_date']}]{ansi.c_reset()} -> "
        f"{lat_s} {ansi.c_dim()}[{delta['latest_date']}]{ansi.c_reset()} "
        f"({emo} {dcol}{diff_s}{ansi.c_reset()} / {days_txt}{rate_txt})"
    )


# ==========================================================
# Diagnostics & Snapshots
# ==========================================================

def evaluate_battery_diagnostic(cap: dict[str, Any], live: dict[str, Any]) -> BatteryDiagnostic:
    alerts: List[str] = []
    notes: List[str] = []
    severity = 0

    def bump(level: int, msg: str) -> None:
        nonlocal severity
        severity = max(severity, level)
        alerts.append(msg)

    if cap.get("ok"):
        health = float(cap["health_pct"])
        if health < 50.0:
            bump(2, f"Kesehatan baterai kritis ({health:.1f}% vs desain) — pertimbangkan penggantian.")
        elif health < 70.0:
            bump(1, f"Kesehatan baterai mulai menurun ({health:.1f}% vs desain).")
        elif health < 80.0:
            cyc_txt = f" setelah {cap['cycle_int']:,} siklus" if isinstance(cap.get("cycle_int"), int) else ""
            notes.append(f"Kesehatan sel normal ({health:.2f}%{cyc_txt}) — hindari pengosongan hingga <15%.")
        else:
            notes.append(f"Kesehatan sel baterai prima ({health:.2f}% vs desain pabrik).")

        cyc = cap.get("cycle_int")
        if isinstance(cyc, int):
            if cyc >= 800:
                bump(1, f"Siklus pengisian sudah tinggi ({cyc:,} siklus).")

        limit = cap.get("charge_limit_pct")
        if isinstance(limit, int) and limit < 100:
            notes.append(f"Batas cas aktif di {limit}% (Battery Care) untuk memperpanjang umur baterai.")
        else:
            notes.append("Aktifkan batas cas 80% (bila didukung laptop) jika sering tersambung ke charger.")

    if live.get("ok"):
        pct = live.get("percent")
        plugged = live.get("plugged")
        if isinstance(pct, int) and not plugged and pct <= 15:
            bump(2, f"Daya baterai sangat rendah ({pct}%) — segera sambungkan charger.")
        elif isinstance(pct, int) and not plugged and pct <= 25:
            bump(1, f"Daya baterai rendah ({pct}%).")

    if severity >= 2:
        return BatteryDiagnostic("CRITICAL", ansi.c_red(), alerts=alerts, notes=notes)
    if severity == 1:
        return BatteryDiagnostic("ATTENTION", ansi.c_yellow(), alerts=alerts, notes=notes)
    return BatteryDiagnostic("HEALTHY", ansi.c_green(), alerts=alerts, notes=notes)


def _record_and_compare_battery(
    item_id: str,
    cap: dict[str, Any],
    *,
    default_days: int = 30,
) -> dict[str, Any]:
    if not cap.get("ok"):
        return {"comparisons": {}, "dates": [], "degradation": ""}

    health = round(float(cap["health_pct"]), 2)
    full = round(float(cap["full"]), 2)
    unit = str(cap.get("unit") or "Wh")
    cyc = cap.get("cycle_int")

    snapshot_metric("battery", item_id, "health_pct", health)
    snapshot_metric("battery", item_id, "capacity_full", full)
    if isinstance(cyc, int):
        snapshot_metric("battery", item_id, "cycle_count", float(cyc))

    db_batt = get_category_metrics("battery")
    item_metrics = db_batt.get(item_id, {})
    today_iso = _date.today().isoformat()

    comparisons: dict[str, str] = {}
    degradation_line = ""
    for mname, val, munit in (
        ("health_pct", health, "%"),
        ("capacity_full", full, f" {unit}"),
        ("cycle_count", float(cyc) if isinstance(cyc, int) else None, ""),
    ):
        if val is None:
            continue
        m_map = dict(item_metrics.get(mname, {}))
        m_map[today_iso] = float(val)
        delta = _compute_metric_delta(m_map, compare_date=None, default_days=default_days)
        if delta:
            comparisons[mname] = _format_delta_line(mname, delta, unit=munit)
            if mname == "health_pct" and int(delta.get("span_days") or 0) >= 7:
                drop_per_month = max(0.0, (-float(delta["diff"]) / int(delta["span_days"])) * 30.0)
                d_emo, d_col, d_lbl = _degradation_badge(drop_per_month)
                degradation_line = f"{d_emo} {d_col}{d_lbl}{ansi.c_reset()}"

    dates = sorted(item_metrics.get("health_pct", {}).keys())
    return {"comparisons": comparisons, "dates": dates, "degradation": degradation_line}


def _read_rapl_with_sudo() -> Optional[float]:
    """Opsional baca Intel RAPL via sudo bila user meminta `--sudo`."""
    if os.geteuid() == 0 or not shutil.which("sudo"):
        return None
    rapl_path = "/sys/class/powercap/intel-rapl:0/energy_uj"
    if not os.path.exists(rapl_path):
        return None
    if os.access(rapl_path, os.R_OK):
        return None

    can_nopass = subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=3, check=False).returncode == 0
    if not can_nopass:
        if not sys.stdin.isatty():
            return None
        if subprocess.run(["sudo", "-v"], timeout=30, check=False).returncode != 0:
            return None

    try:
        p1 = subprocess.run(["sudo", "-n", "cat", rapl_path], capture_output=True, text=True, timeout=3, check=False)
        if p1.returncode != 0:
            return None
        t0 = time.monotonic()
        time.sleep(0.12)
        p2 = subprocess.run(["sudo", "-n", "cat", rapl_path], capture_output=True, text=True, timeout=3, check=False)
        t1 = time.monotonic()
        if p2.returncode != 0:
            return None
        e1 = float(p1.stdout.strip())
        e2 = float(p2.stdout.strip())
        dt = t1 - t0
        if dt > 0 and e2 >= e1:
            return round(((e2 - e1) / dt) / 1_000_000.0, 2)
    except Exception:
        return None
    return None


# ==========================================================
# History Mode (--history, --compare, --full)
# ==========================================================

def _collect_all_dates(metrics_map: dict[str, dict[str, float]]) -> List[str]:
    dates: set[str] = set()
    for date_vals in metrics_map.values():
        if isinstance(date_vals, dict):
            dates.update(str(d) for d in date_vals.keys())
    return sorted(dates)


def _build_history_rows(metrics_map: dict[str, dict[str, float]], limit: Optional[int] = 15) -> List[dict[str, Any]]:
    all_dates = _collect_all_dates(metrics_map)
    dates = all_dates if limit is None else all_dates[-limit:]
    rows: List[dict[str, Any]] = []
    for dt in dates:
        rows.append({
            "date": dt,
            "health_pct": metrics_map.get("health_pct", {}).get(dt),
            "capacity_full": metrics_map.get("capacity_full", {}).get(dt),
            "cycle_count": metrics_map.get("cycle_count", {}).get(dt),
        })
    return rows


def _degradation_badge(monthly_drop_pct: float) -> tuple[str, str, str]:
    if monthly_drop_pct <= 0.05:
        return "✨", ansi.c_green(), "Stabil"
    if monthly_drop_pct < 1.0:
        return "🌿", ansi.c_green(), f"Degradasi Ringan (-{monthly_drop_pct:.2f}%/bln)"
    if monthly_drop_pct < 2.5:
        return "⚠️", ansi.c_yellow(), f"Degradasi Sedang (-{monthly_drop_pct:.2f}%/bln)"
    return "🚨", ansi.c_red(), f"Degradasi Cepat (-{monthly_drop_pct:.2f}%/bln)"


def _battery_history_insight(entry: dict[str, Any]) -> str:
    parts: List[str] = []
    comps = entry.get("comparisons") or {}
    hp_comp = comps.get("health_pct")
    if isinstance(hp_comp, dict):
        hp_lat = float(hp_comp["latest_value"])
        h_emo, h_col, h_lbl = _health_badge(hp_lat)
        parts.append(f"{h_emo} {h_col}Health {hp_lat:.2f}% ({h_lbl}){ansi.c_reset()}")

        span = int(hp_comp.get("span_days") or 0)
        diff = float(hp_comp.get("diff") or 0.0)
        if span >= 7:
            drop_per_month = max(0.0, (-diff / span) * 30.0)
            d_emo, d_col, d_lbl = _degradation_badge(drop_per_month)
            parts.append(f"{d_emo} {d_col}{d_lbl}{ansi.c_reset()}")

    cyc_comp = comps.get("cycle_count")
    if isinstance(cyc_comp, dict):
        cyc = int(round(float(cyc_comp["latest_value"])))
        c_emo, c_col, c_lbl = _cycle_badge(cyc)
        parts.append(f"{c_emo} {c_col}{cyc:,} siklus ({c_lbl}){ansi.c_reset()}")

    if not parts and len(entry.get("dates") or []) <= 1:
        parts.append(f"🔵 {ansi.c_cyan()}Baru 1 snapshot — jalankan lagi di hari lain untuk tren{ansi.c_reset()}")
    return " · ".join(parts)


def _render_history_block(entry: dict[str, Any], *, full_mode: bool = False) -> None:
    item_id = entry["item_id"]
    active = entry.get("active", False)
    dot = "🔌" if active else "💤"
    status_txt = "Terdeteksi" if active else "Arsip DB"
    col = ansi.c_green() if active else ansi.c_dim()
    unit = entry.get("unit") or "Wh"

    print(f"\n{ansi.tag(item_id, ansi.c_cyan())} {dot} {ansi.c_dim()}({col}{status_txt}{ansi.c_reset()}{ansi.c_dim()}){ansi.c_reset()}")
    if entry.get("meta_line"):
        print(f"  {_lbl('Identitas', 'meta')}: {ansi.c_dim()}{entry['meta_line']}{ansi.c_reset()}")

    dates = entry["dates"]
    if not dates:
        print(f"  {ansi.c_dim()}Belum ada snapshot historis untuk baterai ini. Jalankan `ai mon batt` untuk mulai merekam.{ansi.c_reset()}")
        return

    print(f"  {_lbl('Tracking', 'meta')}: 📅 {ansi.c_dim()}{len(dates)} hari tersimpan di DB ({dates[0]} -> {dates[-1]}){ansi.c_reset()}")
    if not full_mode:
        if entry.get("compare_label"):
            print(f"  {_lbl('Mode Compare', 'meta')}: {ansi.c_dim()}{entry['compare_label']}{ansi.c_reset()}")

        comps = entry["comparisons"]
        if "health_pct" in comps:
            print(f"  {_lbl('Health', 'primary')}: {_format_delta_line('health_pct', comps['health_pct'], unit='%')}")
            prev_h = comps["health_pct"]
            if prev_h.get("prev_date") and prev_h["prev_date"] != prev_h["ref_date"] and not entry.get("custom_range"):
                p_diff = float(prev_h["prev_diff"])
                print(
                    f"  {_lbl('Snapshot Lalu', 'meta')}: {ansi.c_dim()}{prev_h['prev_value']:.2f}% [{prev_h['prev_date']}] -> "
                    f"{prev_h['latest_value']:.2f}% ({p_diff:+.2f}% / {prev_h['prev_days']} hari){ansi.c_reset()}"
                )
        if "capacity_full" in comps:
            print(f"  {_lbl('Capacity', 'primary')}: {_format_delta_line('capacity_full', comps['capacity_full'], unit=f' {unit}')}")
        if "cycle_count" in comps:
            print(f"  {_lbl('Cycles')}: {_format_delta_line('cycle_count', comps['cycle_count'], unit='')}")

        insight = _battery_history_insight(entry)
        if insight:
            print(f"  {_lbl('Kesimpulan', 'accent')}: {insight}")

    rows = entry["rows"]
    if rows:
        if full_mode:
            title = f"Semua Riwayat ({len(rows)} snapshot):"
        elif len(dates) > len(rows):
            title = f"Riwayat ({len(rows)} terbaru) · dari {len(dates)} hari tersimpan (semua: --full):"
        else:
            title = f"Riwayat ({len(rows)} terbaru):"
        num_w = max(4, len(str(len(rows))) + 2)
        print(f"  {ansi.c_bold()}{title}{ansi.c_reset()}")
        print(f"    {ansi.c_dim()}{'No':<{num_w}}{'Tanggal':<12}{'Health':<14}{'Capacity':<14}{'Cycles'}{ansi.c_reset()}")
        for idx, r in enumerate(rows, start=1):
            no_s = f"{ansi.c_dim()}{idx:<{num_w}}{ansi.c_reset()}"
            if isinstance(r.get("health_pct"), (int, float)):
                hp_val = float(r["health_pct"])
                h_emo, h_col, _ = _health_badge(hp_val)
                hp_plain = f"{hp_val:.2f}%"
                hp_s = f"{h_emo} {h_col}{hp_plain:<11}{ansi.c_reset()}"
            else:
                hp_s = f"{'-':<14}"

            if isinstance(r.get("capacity_full"), (int, float)):
                cap_plain = f"{float(r['capacity_full']):.2f} {unit}"
                cap_s = f"{cap_plain:<14}"
            else:
                cap_s = f"{'-':<14}"

            cyc_s = f"{int(round(float(r['cycle_count']))):,}x" if isinstance(r.get("cycle_count"), (int, float)) else "-"
            print(f"    {no_s}{r['date']:<12}{hp_s}{cap_s}{cyc_s}")


def _run_history_mode(opts: BatteryReportOptions, cfg: dict[str, Any]) -> int:
    """Mode khusus `--history`: tanpa sudo, fokus riwayat & perbandingan historis baterai."""
    default_days = int(get_nested(cfg, ["battery", "history_default_days"], 30) or 30)
    pr = PowerReader()
    cap = pr.read_capacity_health()
    live_model = str(cap.get("model") or "") if cap.get("ok") else ""
    live_unit = str(cap.get("unit") or "Wh") if cap.get("ok") else "Wh"
    meta_bits = [b for b in (str(cap.get("manufacturer") or ""), str(cap.get("technology") or "")) if b] if cap.get("ok") else []
    if cap.get("ok") and cap.get("design"):
        meta_bits.append(f"Desain {float(cap['design']):.2f} {live_unit}")
    live_meta = " · ".join(meta_bits)

    db_batt = get_category_metrics("battery")
    if live_model and live_model not in db_batt:
        db_batt = dict(db_batt)
        db_batt[live_model] = {}

    rendered_entries: List[dict[str, Any]] = []
    for item_id, item_metrics in sorted(db_batt.items()):
        all_dates = _collect_all_dates(item_metrics)
        comps: dict[str, dict[str, Any]] = {}
        if not opts.full_history:
            for mname in ("health_pct", "capacity_full", "cycle_count"):
                d_info = _compute_metric_delta(
                    item_metrics.get(mname, {}),
                    compare_date=opts.compare_date,
                    compare_end_date=opts.compare_end_date,
                    compare_days=opts.compare_days,
                    default_days=default_days,
                )
                if d_info:
                    comps[mname] = d_info

        primary_delta = comps.get("health_pct") or comps.get("capacity_full") or comps.get("cycle_count")
        item_compare_label = "" if opts.full_history else _build_compare_summary_label(
            compare_date=opts.compare_date,
            compare_end_date=opts.compare_end_date,
            compare_days=opts.compare_days,
            default_days=default_days,
            primary_delta=primary_delta,
            oldest_date=all_dates[0] if all_dates else None,
        )

        is_active = bool(live_model and item_id == live_model)
        rendered_entries.append({
            "item_id": item_id,
            "active": is_active,
            "unit": live_unit if is_active else "Wh",
            "meta_line": live_meta if is_active else "",
            "dates": all_dates,
            "compare_label": item_compare_label,
            "custom_range": bool(opts.compare_date and opts.compare_end_date),
            "comparisons": comps,
            "rows": _build_history_rows(item_metrics, limit=None if opts.full_history else 15),
        })

    if opts.as_json:
        print(json.dumps({"mode": "history", "full": opts.full_history, "batteries": rendered_entries}, indent=2, ensure_ascii=False))
        return 0

    header_title = "BATTERY HISTORY (FULL DUMP)" if opts.full_history else "BATTERY HISTORY (COMPARE & TREND)"
    ansi.print_system(header_title)
    if not rendered_entries:
        print("Belum ada data baterai atau riwayat historis yang tersimpan.")
        return 0

    for entry in rendered_entries:
        _render_history_block(entry, full_mode=opts.full_history)
    print()
    return 0


# ==========================================================
# Entry Point & Normal Rendering
# ==========================================================

def run_battery_report(args: List[str]) -> int:
    """Jalankan laporan baterai lengkap atau mode `--history`."""
    opts = parse_battery_args(args)
    if opts.show_help:
        print_battery_help()
        return 0
    if opts.error:
        if opts.as_json:
            print(json.dumps({"error": opts.error}, ensure_ascii=False))
        else:
            ansi.print_brief_error(opts.error)
        return 2

    cfg = load_config()
    window_days = int(get_nested(cfg, ["battery", "history_default_days"], 30) or 30)

    if opts.show_history:
        return _run_history_mode(opts, cfg)

    pr = PowerReader()
    cap = pr.read_capacity_health()
    live = pr.read()
    if live.get("package_power_w") is None:
        time.sleep(0.1)
        live = pr.read()

    if opts.use_sudo and live.get("package_power_w") is None:
        sudo_pkg = _read_rapl_with_sudo()
        if sudo_pkg is not None:
            live["package_power_w"] = sudo_pkg
            live["package_power_str"] = f"{sudo_pkg:.2f} W"
            live["package_power_status"] = "ok"

    if not cap.get("ok") and not live.get("ok"):
        if opts.as_json:
            print(json.dumps({"ok": False, "error": "Sensor baterai tidak ditemukan."}, ensure_ascii=False))
        else:
            ansi.print_system("BATTERY INTELLIGENCE (HEALTH + POWER)")
            print("Sensor baterai tidak ditemukan.")
        return 0

    model = cap.get("model") or live.get("batt_name") or "BAT"
    model_id = str(model)
    diag = evaluate_battery_diagnostic(cap, live)
    hist = _record_and_compare_battery(model_id, cap, default_days=window_days)

    if opts.as_json:
        payload = {
            "ok": True,
            "item_id": model_id,
            "capacity": cap,
            "live": live,
            "diagnostic": {
                "status": diag.status,
                "alerts": diag.alerts,
                "notes": diag.notes,
            },
            "history": hist,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
        return 0

    ansi.print_system("BATTERY INTELLIGENCE (HEALTH + POWER)")
    mfg = str(cap.get("manufacturer") or "").strip()
    tech = str(cap.get("technology") or "").strip()
    meta_bits = [b for b in (mfg, tech) if b]
    meta_txt = f" {ansi.c_dim()}({', '.join(meta_bits)}){ansi.c_reset()}" if meta_bits else ""
    badge = f"[{diag.color}{_status_badge(diag.status)}{ansi.c_reset()}]"
    print(f"\n{ansi.tag(model_id, ansi.c_cyan())} 🔌{meta_txt}  {badge}")

    if cap.get("ok"):
        health = float(cap["health_pct"])
        full = float(cap["full"])
        design = float(cap["design"])
        unit = str(cap["unit"])
        cyc_int = cap.get("cycle_int")
        h_emo, hcol, h_lbl = _health_badge(health)
        hbar, _ = _draw_health_bar(health, width=12, color=hcol)

        print(f"  {_lbl('Health', 'primary')}: {h_emo} {hcol}{health:.2f}% ({h_lbl}){ansi.c_reset()}  [{hbar}]  {ansi.c_dim()}(vs desain){ansi.c_reset()}")
        print(f"  {_lbl('Capacity')}: {full:.2f} / {design:.2f} {unit}")

        if isinstance(cyc_int, int):
            c_emo, ccol, c_lbl = _cycle_badge(cyc_int)
            print(f"  {_lbl('Cycles')}: {c_emo} {ccol}{cyc_int:,} siklus ({c_lbl}){ansi.c_reset()}")
        elif cap.get("cycle"):
            print(f"  {_lbl('Cycles')}: {cap['cycle']}")

        if isinstance(cap.get("charge_limit_pct"), int):
            lim = cap["charge_limit_pct"]
            lim_note = " (Battery Care aktif)" if lim < 100 else ""
            print(f"  {_lbl('Limit Cas', 'meta')}: {ansi.c_dim()}{lim}%{lim_note}{ansi.c_reset()}")
        if cap.get("voltage_design"):
            print(f"  {_lbl('Volt Desain', 'meta')}: {ansi.c_dim()}{cap['voltage_design']:.2f} V{ansi.c_reset()}")

        comps = hist.get("comparisons") or {}
        dates = hist.get("dates") or []
        if comps:
            print(f"  {ansi.c_bold()}[ TIME TRAVEL ]{ansi.c_reset()}")
            for key, label in (("health_pct", "Health"), ("capacity_full", "Capacity"), ("cycle_count", "Cycles")):
                if key in comps:
                    print(f"    • {label:<10}: {comps[key]}")
            if hist.get("degradation"):
                print(f"    • {'Tren':<10}: {hist['degradation']}")
            if dates:
                print(f"    {ansi.c_dim()}Tracking: 📅 {len(dates)} snapshots ({dates[0]} -> {dates[-1]}) · Detail: ai mon batt --history{ansi.c_reset()}")
    else:
        print(f"  {ansi.c_yellow()}Info:{ansi.c_reset()} kapasitas/design tidak tersedia di sysfs, hanya tampilkan live-power.")

    if live.get("ok"):
        pct = live.get("percent")
        st = str(live.get("status_raw") or "Unknown")
        v = live.get("volt_str") or "N/A"
        a = live.get("amp_str") or "N/A"
        ac_online = live.get("ac_online")
        adapter_txt = f"{ansi.c_green()}ONLINE{ansi.c_reset()}" if ac_online is True else (f"{ansi.c_yellow()}OFFLINE{ansi.c_reset()}" if ac_online is False else "N/A")

        print(f"\n  {ansi.c_bold()}[ LIVE POWER ]{ansi.c_reset()}")
        st_low = st.lower()
        st_col = (
            ansi.c_green() if "full" in st_low else
            ansi.c_cyan() if ("charg" in st_low and "not charging" not in st_low and "discharg" not in st_low) else
            ansi.c_yellow() if "discharg" in st_low else
            ansi.c_dim()
        )
        st_colored = f"{st_col}{st}{ansi.c_reset()}"
        if isinstance(pct, int):
            l_emo, lcol, l_lbl = _level_badge(pct, plugged=live.get("plugged"), status_raw=st)
            bar_col = ansi.c_red() if pct <= 15 else (ansi.c_yellow() if pct <= 30 else lcol)
            lbar, _ = _draw_health_bar(float(pct), width=12, color=bar_col)
            print(f"  {_lbl('Level', 'primary')}: {l_emo} {lcol}{pct}% ({l_lbl}){ansi.c_reset()}  [{lbar}]  Adapter: {adapter_txt}  Status: {st_colored}")
        else:
            print(f"  {_lbl('Level', 'primary')}: ?  Adapter: {adapter_txt}  Status: {st_colored}")

        if live.get("energy_now_wh") is not None:
            print(f"  {_lbl('Tersimpan')}: {live['energy_now_wh']:.2f} Wh")

        est_pair = _estimate_time_line(cap, live)
        if est_pair:
            est_lbl, est_val = est_pair
            print(f"  {_lbl(est_lbl)}: {est_val}")

        direction = str(live.get("battery_direction") or "unknown")
        direction_label = {
            "in": "Daya Masuk",
            "out": "Daya Keluar",
            "hold": "Daya Tahan",
        }.get(direction, "Aliran Daya")
        direction_w = live.get("battery_direction_str") or "N/A"
        print(f"  {_lbl(direction_label)}: {ansi.c_yellow()}{direction_w}{ansi.c_reset()} @ {v} | {a}")

        pkg = live.get("package_power_str") or "N/A"
        if live.get("package_power_status") == "permission_denied_or_unreadable":
            pkg = f"{ansi.c_dim()}N/A (pakai --sudo){ansi.c_reset()}"
        elif live.get("package_power_status") == "sampling":
            pkg = f"{ansi.c_dim()}N/A (sampling){ansi.c_reset()}"
        else:
            pkg = f"{ansi.c_cyan()}{pkg}{ansi.c_reset()}"
        print(f"  {_lbl('CPU Package', 'meta')}: {pkg}")

    if diag.alerts or diag.notes:
        print(f"\n  {ansi.c_bold()}[ DIAGNOSTIK ]{ansi.c_reset()}")
        for al in diag.alerts:
            acol = ansi.c_red() if diag.status == "CRITICAL" else ansi.c_yellow()
            print(f"    {acol}• {al}{ansi.c_reset()}")
        for nt in diag.notes:
            print(f"    {ansi.c_dim()}• {nt}{ansi.c_reset()}")

    print()
    return 0
