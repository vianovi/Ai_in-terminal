from __future__ import annotations

import io
import json
import sqlite3
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock

import system_logic.commands.ai.subcommands.mon.collectors.hardware as mon_hw
import system_logic.commands.ai.subcommands.mon.storage as mon_storage
import system_logic.commands.ai.subcommands.mon.ui.battery_report as batt_report
import system_logic.commands.ai.subcommands.mon.ui.reports as mon_reports


def test_parse_battery_args_no_only_and_variants():
    opts = batt_report.parse_battery_args(["--sudo", "--json"])
    assert opts.error is None
    assert opts.use_sudo is True
    assert opts.as_json is True

    opts_h = batt_report.parse_battery_args(["--history", "--compare", "7"])
    assert opts_h.error is None and opts_h.show_history is True and opts_h.compare_days == 7

    opts_rng = batt_report.parse_battery_args(["--compare", "2026-02-01", "2025-12-28"])
    assert opts_rng.error is None and opts_rng.show_history is True
    assert opts_rng.compare_date == "2025-12-28" and opts_rng.compare_end_date == "2026-02-01"

    opts_full = batt_report.parse_battery_args(["--history", "--full"])
    assert opts_full.error is None and opts_full.full_history is True

    # Tidak ada flag --only pada battery
    assert batt_report.parse_battery_args(["--only", "BAT0"]).error is not None
    assert batt_report.parse_battery_args(["--full", "--compare", "5"]).error is not None
    assert batt_report.parse_battery_args(["-h"]).show_help is True


def test_power_reader_reads_enriched_sysfs_fields(tmp_path: Path):
    batt = tmp_path / "BAT0"
    batt.mkdir()
    (batt / "model_name").write_text("ASUS Battery\n")
    (batt / "manufacturer").write_text("ASUSTeK\n")
    (batt / "technology").write_text("Li-ion\n")
    (batt / "energy_full").write_text("32000000\n")
    (batt / "energy_full_design").write_text("42000000\n")
    (batt / "energy_now").write_text("24000000\n")
    (batt / "cycle_count").write_text("412\n")
    (batt / "charge_control_end_threshold").write_text("80\n")
    (batt / "voltage_min_design").write_text("11550000\n")
    (batt / "status").write_text("Discharging\n")
    (batt / "voltage_now").write_text("11800000\n")
    (batt / "power_now").write_text("7500000\n")

    pr = mon_hw.PowerReader()
    pr._batt_path = batt
    pr._ac_path = None

    cap = pr.read_capacity_health()
    assert cap["ok"] is True
    assert cap["manufacturer"] == "ASUSTeK"
    assert cap["technology"] == "Li-ion"
    assert cap["cycle_int"] == 412
    assert cap["charge_limit_pct"] == 80
    assert cap["voltage_design"] == 11.55

    live = pr.read()
    assert live["ok"] is True
    assert live["energy_now_wh"] == 24.0
    assert live["battery_direction"] == "out"


def test_evaluate_battery_diagnostic_levels():
    diag_ok = batt_report.evaluate_battery_diagnostic(
        {"ok": True, "health_pct": 85.0, "cycle_int": 150, "charge_limit_pct": 80},
        {"ok": True, "percent": 72, "plugged": True},
    )
    assert diag_ok.status == "HEALTHY"
    assert len(diag_ok.notes) >= 2
    assert any("80%" in n for n in diag_ok.notes)

    diag_crit = batt_report.evaluate_battery_diagnostic(
        {"ok": True, "health_pct": 45.0, "cycle_int": 900},
        {"ok": True, "percent": 10, "plugged": False},
    )
    assert diag_crit.status == "CRITICAL"
    assert len(diag_crit.alerts) >= 3


def test_run_battery_report_normal_records_snapshot_and_json(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "history.db"
    lock_path = tmp_path / "history.lock"
    monkeypatch.setattr(mon_storage, "MON_HISTORY_DB", db_path)
    monkeypatch.setattr(mon_storage, "MON_HISTORY_LOCK", lock_path)

    from system_logic.core.storage import init_mon_history_db
    init_mon_history_db(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("battery", "ASUS Battery", "health_pct", "2025-12-28", 83.83, "2025-12-28T10:00:00"),
        )
        conn.execute(
            "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("battery", "ASUS Battery", "capacity_full", "2025-12-28", 35.27, "2025-12-28T10:00:00"),
        )
        conn.commit()

    fake_pr = MagicMock()
    fake_pr.read_capacity_health.return_value = {
        "ok": True,
        "model": "ASUS Battery",
        "manufacturer": "ASUSTeK",
        "technology": "Li-ion",
        "serial": "",
        "health_pct": 75.91,
        "full": 31.93,
        "design": 42.07,
        "unit": "Wh",
        "cycle": "728",
        "cycle_int": 728,
        "charge_limit_pct": 80,
        "voltage_design": 11.85,
    }
    fake_pr.read.return_value = {
        "ok": True,
        "status_raw": "Charging",
        "percent": 71,
        "secs_left": 1800,
        "plugged": True,
        "watt": 3.35,
        "volt_str": "12.23 V",
        "amp_str": "0.274 A",
        "batt_name": "BAT0",
        "ac_online": True,
        "energy_now_wh": 22.69,
        "battery_direction": "in",
        "battery_direction_str": "3.35 W",
        "package_power_w": None,
        "package_power_str": "N/A",
        "package_power_status": "permission_denied_or_unreadable",
    }

    monkeypatch.setattr(batt_report, "PowerReader", lambda: fake_pr)
    monkeypatch.setattr(batt_report, "load_config", lambda: {"battery": {"history_default_days": 30}})

    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = mon_reports.run_battery_report([])
    out = buf.getvalue()
    assert rc == 0
    assert "ASUS Battery" in out
    assert "75.91%" in out
    assert "728 siklus" in out
    assert "TIME TRAVEL" in out
    assert "++" not in out
    assert "83.83%" in out

    # Pastikan snapshot hari ini tercatat ke SQLite
    with sqlite3.connect(str(db_path)) as conn:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM metrics WHERE category='battery' AND item_id='ASUS Battery'"
        ).fetchone()[0]
    assert cnt >= 4

    # Cek mode JSON + help + invalid arg
    buf_j = io.StringIO()
    with redirect_stdout(buf_j):
        rc_j = mon_reports.run_battery_report(["--json"])
    assert rc_j == 0
    jdata = json.loads(buf_j.getvalue())
    assert jdata["ok"] is True and jdata["item_id"] == "ASUS Battery"

    assert mon_reports.run_battery_report(["--help"]) == 0
    assert mon_reports.run_battery_report(["--only", "BAT0"]) == 2


def test_run_battery_history_compare_full_and_json(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "history.db"
    lock_path = tmp_path / "history.lock"
    monkeypatch.setattr(mon_storage, "MON_HISTORY_DB", db_path)
    monkeypatch.setattr(mon_storage, "MON_HISTORY_LOCK", lock_path)

    from system_logic.core.storage import init_mon_history_db
    init_mon_history_db(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        for day in range(1, 21):
            dt = f"2026-11-{day:02d}"
            conn.execute(
                "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("battery", "ASUS Battery", "health_pct", dt, round(80.0 - day * 0.1, 2), f"{dt}T10:00:00"),
            )
            conn.execute(
                "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("battery", "ASUS Battery", "capacity_full", dt, round(33.6 - day * 0.04, 2), f"{dt}T10:00:00"),
            )
        conn.execute(
            "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("battery", "ASUS Battery", "health_pct", "2026-12-21", 75.91, "2026-12-21T10:00:00"),
        )
        conn.execute(
            "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("battery", "ASUS Battery", "capacity_full", "2026-12-21", 31.93, "2026-12-21T10:00:00"),
        )
        conn.commit()

    fake_pr = MagicMock()
    fake_pr.read_capacity_health.return_value = {
        "ok": True,
        "model": "ASUS Battery",
        "manufacturer": "ASUSTeK",
        "technology": "Li-ion",
        "design": 42.07,
        "unit": "Wh",
    }
    monkeypatch.setattr(batt_report, "PowerReader", lambda: fake_pr)
    monkeypatch.setattr(batt_report, "load_config", lambda: {"battery": {"history_default_days": 30}})

    # 1. Default --history (30 hari) tanpa live power clutter, urutan Mode Compare -> Compare -> Kesimpulan -> Riwayat
    buf_def = io.StringIO()
    with redirect_stdout(buf_def):
        rc_def = mon_reports.run_battery_report(["--history"])
    out_def = buf_def.getvalue()
    assert rc_def == 0
    assert "BATTERY HISTORY" in out_def
    assert "LIVE POWER" not in out_def
    assert "Mode Compare" in out_def and "aktual:" in out_def
    assert out_def.index("Mode Compare") < out_def.index("Health") < out_def.index("Kesimpulan") < out_def.index("Riwayat (15 terbaru)")
    assert "No  Tanggal" in out_def
    assert "Riwayat (15 terbaru)" in out_def
    assert "dari 21 hari tersimpan" in out_def
    assert "%/hari" in out_def
    assert "mWh/hari" in out_def

    # 2. --compare rentang 2 tanggal
    buf_rng = io.StringIO()
    with redirect_stdout(buf_rng):
        rc_rng = mon_reports.run_battery_report(["--history", "--compare", "2026-11-01", "2026-11-11"])
    out_rng = buf_rng.getvalue()
    assert rc_rng == 0
    assert "2026-11-01 vs 2026-11-11" in out_rng
    assert "-1.00%" in out_rng

    # 3. --full tanpa compare & tampilkan seluruh 21 baris
    buf_full = io.StringIO()
    with redirect_stdout(buf_full):
        rc_full = mon_reports.run_battery_report(["--history", "--full"])
    out_full = buf_full.getvalue()
    assert rc_full == 0
    assert "FULL DUMP" in out_full
    assert "Semua Riwayat (21 snapshot)" in out_full
    assert "21  2026-12-21" in out_full
    assert "Mode Compare" not in out_full

    # 4. --history --json
    buf_j = io.StringIO()
    with redirect_stdout(buf_j):
        rc_j = mon_reports.run_battery_report(["--history", "--json"])
    assert rc_j == 0
    jdata = json.loads(buf_j.getvalue())
    assert jdata["mode"] == "history"
    assert jdata["batteries"][0]["item_id"] == "ASUS Battery"


def test_battery_delta_days_and_fallback():
    from datetime import date, timedelta
    today = date.today()
    d_6 = (today - timedelta(days=6)).isoformat()
    d_2 = (today - timedelta(days=2)).isoformat()
    d_0 = today.isoformat()

    res_5 = batt_report._compute_metric_delta({d_6: 80.0, d_2: 79.0, d_0: 78.0}, compare_date=None, compare_days=5)
    assert res_5 is not None and res_5["ref_date"] == d_6 and res_5["diff"] == -2.0

    # Belum ada 30 hari -> fallback data terlama (d_6)
    res_30 = batt_report._compute_metric_delta({d_6: 80.0, d_2: 79.0, d_0: 78.0}, compare_date=None, default_days=30)
    assert res_30 is not None and res_30["ref_date"] == d_6 and res_30["diff"] == -2.0


def test_snapshot_same_day_overwrites_and_keeps_history(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "history.db"
    lock_path = tmp_path / "history.lock"
    monkeypatch.setattr(mon_storage, "MON_HISTORY_DB", db_path)
    monkeypatch.setattr(mon_storage, "MON_HISTORY_LOCK", lock_path)

    from system_logic.core.storage import init_mon_history_db
    init_mon_history_db(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("battery", "ASUS Battery", "health_pct", "2025-12-28", 83.83, "2025-12-28T10:00:00"),
        )
        conn.commit()

    # Jalankan 2x di hari yang sama -> nimpa nilai hari ini, jumlah baris hari ini tetap 1, data lama tetap ada
    assert mon_storage.snapshot_metric("battery", "ASUS Battery", "health_pct", 75.50) is True
    assert mon_storage.snapshot_metric("battery", "ASUS Battery", "health_pct", 76.10) is True

    with sqlite3.connect(str(db_path)) as conn:
        rows = conn.execute(
            "SELECT date, value FROM metrics WHERE category='battery' AND item_id='ASUS Battery' AND metric='health_pct' ORDER BY date"
        ).fetchall()
    assert len(rows) == 2
    assert rows[0] == ("2025-12-28", 83.83)
    assert rows[1][1] == 76.10


def test_estimate_time_line_charging_and_discharging_fallback():
    cap = {"ok": True, "full": 32.0, "unit": "Wh", "charge_limit_pct": 80}
    # Target 80% = 25.6 Wh, sekarang 17.6 Wh, daya masuk 8.0 W -> ~1 jam 0 mnt
    est_chg = batt_report._estimate_time_line(
        cap,
        {"status_raw": "Charging", "secs_left": -2, "energy_now_wh": 17.6, "battery_in_w": 8.0},
    )
    assert est_chg is not None and est_chg[0] == "Cas ke 80%" and "1 jam" in est_chg[1]

    est_dis = batt_report._estimate_time_line(
        cap,
        {"status_raw": "Discharging", "secs_left": -1, "energy_now_wh": 16.0, "battery_out_w": 8.0},
    )
    assert est_dis is not None and est_dis[0] == "Estimasi Sisa" and "2 jam" in est_dis[1]
