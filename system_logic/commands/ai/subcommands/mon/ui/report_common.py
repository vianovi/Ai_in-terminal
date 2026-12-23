"""Shared CLI compare parsing, label hierarchy, and history delta helpers for MON reports."""
from __future__ import annotations

import re
from datetime import date as _date, timedelta as _timedelta
from typing import Any, Optional, Protocol

from system_logic.terminal import ansi

from ..storage import _nearest_date_on_or_before, _parse_iso_date


class CompareOptionsProtocol(Protocol):
    compare_date: Optional[str]
    compare_end_date: Optional[str]
    compare_days: Optional[int]


def is_valid_iso_date(val: str) -> bool:
    """Validate strict YYYY-MM-DD calendar dates."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", val or ""):
        return False
    try:
        _date.fromisoformat(val)
        return True
    except ValueError:
        return False


def parse_compare_token(raw_val: str, opts: CompareOptionsProtocol) -> Optional[str]:
    """Parse --compare value: N/Nd (days), YYYY-MM-DD, or DATE1..DATE2 / DATE1:DATE2 / DATE1,DATE2."""
    val = (raw_val or "").strip()
    if not val:
        return "Opsi --compare membutuhkan jumlah hari (mis. 5 / 30d) atau tanggal YYYY-MM-DD."

    m_days = re.fullmatch(r"(\d+)\s*[dDhH]?", val)
    if m_days:
        days = int(m_days.group(1))
        if days <= 0:
            return "Jumlah hari pada --compare harus lebih dari 0."
        opts.compare_days = days
        return None

    for sep in ("..", ":", ","):
        if sep in val:
            parts = [p.strip() for p in val.split(sep)]
            if len(parts) != 2 or not is_valid_iso_date(parts[0]) or not is_valid_iso_date(parts[1]):
                return f"Rentang tanggal --compare tidak valid: '{val}' (gunakan YYYY-MM-DD{sep}YYYY-MM-DD)."
            opts.compare_date, opts.compare_end_date = sorted(parts)
            return None

    if is_valid_iso_date(val):
        opts.compare_date = val
        return None

    return f"Format --compare tidak dikenal: '{val}' (contoh: 5, 30d, 2026-01-06, atau 2025-12-28..2026-01-07)."


def format_label(text: str, tier: str = "normal", width: int = 14) -> str:
    """Format left-column label with visual priority (accent | primary | normal | meta)."""
    padded = f"{text:<{width}}"
    if tier == "accent":
        return f"{ansi.c_bold()}{ansi.c_yellow()}{padded}{ansi.c_reset()}"
    if tier == "primary":
        return f"{ansi.c_bold()}{ansi.c_cyan()}{padded}{ansi.c_reset()}"
    if tier == "meta":
        return f"{ansi.c_dim()}{padded}{ansi.c_reset()}"
    return padded


def compute_metric_delta(
    date_vals: dict[str, float],
    *,
    compare_date: Optional[str],
    compare_end_date: Optional[str] = None,
    compare_days: Optional[int] = None,
    default_days: int = 30,
) -> Optional[dict[str, Any]]:
    """Compute comparison delta between baseline (days/date/range) and target snapshot."""
    if not date_vals:
        return None
    dates = sorted(date_vals.keys())

    if compare_end_date:
        resolved_end = compare_end_date if compare_end_date in dates else _nearest_date_on_or_before(dates, compare_end_date)
        if not resolved_end:
            return None
        end_dt = resolved_end
    else:
        end_dt = dates[-1]
    end_val = float(date_vals[end_dt])

    ref_dt: Optional[str] = None
    if compare_date:
        ref_dt = compare_date if compare_date in dates else _nearest_date_on_or_before(dates, compare_date)
    else:
        days_back = compare_days if compare_days is not None else default_days
        target_iso = (_date.today() - _timedelta(days=max(1, days_back))).isoformat()
        ref_dt = _nearest_date_on_or_before(dates, target_iso)

    if not ref_dt:
        ref_dt = dates[0]

    ref_val = float(date_vals[ref_dt]) if ref_dt in date_vals else end_val
    span_days = 0
    d_ref = _parse_iso_date(ref_dt)
    d_end = _parse_iso_date(end_dt)
    if d_ref and d_end:
        span_days = (d_end - d_ref).days

    end_idx = dates.index(end_dt)
    prev_dt = dates[end_idx - 1] if end_idx >= 1 else None
    prev_val = float(date_vals[prev_dt]) if prev_dt else None
    prev_days = 0
    if prev_dt:
        d_prev = _parse_iso_date(prev_dt)
        if d_prev and d_end:
            prev_days = (d_end - d_prev).days

    return {
        "latest_date": end_dt,
        "latest_value": end_val,
        "ref_date": ref_dt,
        "ref_value": ref_val,
        "diff": round(end_val - ref_val, 2),
        "span_days": span_days,
        "prev_date": prev_dt,
        "prev_value": prev_val,
        "prev_diff": round(end_val - prev_val, 2) if prev_val is not None else None,
        "prev_days": prev_days,
    }


def build_compare_summary_label(
    *,
    compare_date: Optional[str],
    compare_end_date: Optional[str],
    compare_days: Optional[int],
    default_days: int = 30,
    primary_delta: Optional[dict[str, Any]] = None,
    oldest_date: Optional[str] = None,
) -> str:
    """Build explicit compare description including requested target and actual date range."""
    if compare_date and compare_end_date:
        head = f"Rentang {compare_date} vs {compare_end_date}"
    elif compare_date:
        head = f"Tanggal {compare_date} vs terbaru"
    elif compare_days is not None:
        target_iso = (_date.today() - _timedelta(days=max(1, compare_days))).isoformat()
        head = f"{compare_days} hari terakhir (target {target_iso})"
    else:
        target_iso = (_date.today() - _timedelta(days=max(1, default_days))).isoformat()
        head = f"{default_days} hari terakhir (default, target {target_iso})"

    if not primary_delta:
        return head

    ref_dt = primary_delta.get("ref_date")
    lat_dt = primary_delta.get("latest_date")
    span = int(primary_delta.get("span_days") or 0)
    if ref_dt and lat_dt:
        fallback_note = ""
        if (compare_days is not None or (not compare_date and not compare_end_date)) and oldest_date and ref_dt == oldest_date:
            days_back = compare_days if compare_days is not None else default_days
            target_iso = (_date.today() - _timedelta(days=max(1, days_back))).isoformat()
            if ref_dt > target_iso:
                fallback_note = ", data terlama"
        return f"{head} · aktual: {ref_dt} -> {lat_dt} ({span} hari{fallback_note})"
    return head


def format_duration_sec(secs: Optional[int], *, lang: str = "id") -> str:
    """Format duration seconds into concise hours/minutes string."""
    if secs is None or secs <= 0:
        return ""
    mins = int(secs // 60)
    hours, rem_m = divmod(mins, 60)
    if lang == "en":
        if hours >= 24:
            days, rem_h = divmod(hours, 24)
            return f"{days}d {rem_h}h"
        if hours > 0:
            return f"{hours}h {rem_m}m"
        return f"{rem_m}m"
    if hours >= 24:
        days, rem_h = divmod(hours, 24)
        return f"{days} hari {rem_h} jam"
    if hours > 0:
        return f"{hours} jam {rem_m} mnt"
    return f"{rem_m} mnt"


def estimate_battery_time(
    cap: dict[str, Any],
    live: dict[str, Any],
    *,
    lang: str = "id",
) -> Optional[tuple[str, str]]:
    """Hitung estimasi waktu selesai cas atau sisa pakai (pakai psutil atau kalkulasi Wh/W)."""
    st = str(live.get("status_raw") or "")
    st_low = st.lower()
    is_charging = "charg" in st_low and "not charging" not in st_low and "discharg" not in st_low
    is_discharging = "discharg" in st_low

    secs_raw = live.get("secs_left")
    if isinstance(secs_raw, int) and secs_raw > 0:
        est = format_duration_sec(secs_raw, lang=lang)
        if est:
            if lang == "en":
                lbl = "Full in" if is_charging else "Est. Left"
            else:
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
                est = format_duration_sec(secs, lang=lang)
                if est:
                    if lang == "en":
                        suffix = f" (est. to {lim_pct}%)" if lim_pct < 100 else " (est. to 100%)"
                        lbl = f"To {lim_pct}%" if lim_pct < 100 else "Full in"
                    else:
                        suffix = f" (estimasi ke {lim_pct}%)" if lim_pct < 100 else " (estimasi ke 100%)"
                        lbl = f"Cas ke {lim_pct}%" if lim_pct < 100 else "Penuh dalam"
                    return lbl, f"⏳ ~{est}{ansi.c_dim()}{suffix}{ansi.c_reset()}"

    if is_discharging:
        w_out = live.get("battery_out_w") or live.get("battery_direction_w")
        if isinstance(w_out, (int, float)) and float(w_out) > 0.2 and float(e_now) > 0:
            secs = int((float(e_now) / float(w_out)) * 3600)
            est = format_duration_sec(secs, lang=lang)
            if est:
                if lang == "en":
                    return "Est. Left", f"⏳ ~{est} {ansi.c_dim()}(est. at current draw){ansi.c_reset()}"
                return "Estimasi Sisa", f"⏳ ~{est} {ansi.c_dim()}(estimasi daya saat ini){ansi.c_reset()}"

    return None
