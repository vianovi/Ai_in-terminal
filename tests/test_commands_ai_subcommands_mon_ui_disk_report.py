from __future__ import annotations

import io
import json
import subprocess
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import system_logic.commands.ai.subcommands.mon.storage as mon_storage
import system_logic.commands.ai.subcommands.mon.ui.disk_report as disk_report
import system_logic.commands.ai.subcommands.mon.ui.reports as mon_reports


SAMPLE_LSBLK_JSON = json.dumps({
    "blockdevices": [
        {"name": "zram0", "type": "disk", "size": 8589934592, "rota": False},
        {"name": "loop0", "type": "disk", "size": 10485760, "rota": False},
        {
            "name": "nvme0n1",
            "model": "Micron_2400_MTFDKBA512QFM",
            "serial": "23444493640C",
            "rev": "V3MA003",
            "size": 512110190592,
            "type": "disk",
            "tran": "nvme",
            "rota": False,
            "rm": False,
            "children": [
                {
                    "name": "nvme0n1p8",
                    "type": "part",
                    "size": 42949672960,
                    "fstype": "ext4",
                    "mountpoint": "/",
                    "fssize": 42090679296,
                    "fsused": 31782757990,
                    "fsavail": 8160437862,
                    "fsuse%": "76%",
                }
            ],
        },
        {
            "name": "sda",
            "model": "Samsung SSD 870 EVO",
            "serial": "S5XXNX0T",
            "rev": "SVT02B6Q",
            "size": 1000204886016,
            "type": "disk",
            "tran": "sata",
            "rota": False,
            "rm": False,
            "children": [],
        },
    ]
})

SAMPLE_NVME_SMART_JSON = json.dumps({
    "smartctl": {"exit_status": 0, "messages": []},
    "device": {"type": "nvme", "protocol": "NVMe"},
    "model_name": "Micron_2400_MTFDKBA512QFM",
    "serial_number": "23444493640C",
    "firmware_version": "V3MA003",
    "smart_status": {"passed": True},
    "temperature": {"current": 41},
    "power_on_time": {"hours": 1420},
    "power_cycle_count": 310,
    "nvme_smart_health_information_log": {
        "critical_warning": 0,
        "temperature": 41,
        "available_spare": 100,
        "available_spare_threshold": 10,
        "percentage_used": 4,
        "data_units_read": 24000000,
        "data_units_written": 18500000,
        "power_cycles": 310,
        "power_on_hours": 1420,
        "unsafe_shutdowns": 12,
        "media_errors": 0,
        "num_err_log_entries": 0,
        "temperature_sensors": [41, 39],
    },
})

SAMPLE_SATA_SMART_JSON = json.dumps({
    "smartctl": {"exit_status": 0, "messages": []},
    "device": {"type": "sat", "protocol": "ATA"},
    "model_name": "Samsung SSD 870 EVO 1TB",
    "serial_number": "S5XXNX0T",
    "firmware_version": "SVT02B6Q",
    "logical_block_size": 512,
    "smart_status": {"passed": True},
    "temperature": {"current": 34},
    "power_on_time": {"hours": 500},
    "ata_smart_attributes": {
        "table": [
            {"id": 5, "name": "Reallocated_Sector_Ct", "value": 100, "raw": {"value": 0, "string": "0"}},
            {"id": 9, "name": "Power_On_Hours", "value": 99, "raw": {"value": 500, "string": "500"}},
            {"id": 12, "name": "Power_Cycle_Count", "value": 99, "raw": {"value": 45, "string": "45"}},
            {"id": 177, "name": "Wear_Leveling_Count", "value": 98, "raw": {"value": 2, "string": "2"}},
            {"id": 194, "name": "Temperature_Celsius", "value": 66, "raw": {"value": 34, "string": "34"}},
            {"id": 197, "name": "Current_Pending_Sector", "value": 100, "raw": {"value": 0, "string": "0"}},
            {"id": 198, "name": "Offline_Uncorrectable", "value": 100, "raw": {"value": 0, "string": "0"}},
            {"id": 199, "name": "UDMA_CRC_Error_Count", "value": 100, "raw": {"value": 3, "string": "3"}},
            {"id": 241, "name": "Total_LBAs_Written", "value": 99, "raw": {"value": 1000000000, "string": "1000000000"}},
            {"id": 242, "name": "Total_LBAs_Read", "value": 99, "raw": {"value": 2000000000, "string": "2000000000"}},
        ]
    },
})


def test_parse_disk_args_variants():
    opts = disk_report.parse_disk_args(["--deep", "--only", "nvme0n1", "--history", "--compare", "5", "--json"])
    assert opts.error is None
    assert opts.use_sudo is True
    assert opts.deep is True
    assert opts.only == "nvme0n1"
    assert opts.show_history is True
    assert opts.compare_days == 5
    assert opts.as_json is True

    opts_days = disk_report.parse_disk_args(["--history", "--compare=14d"])
    assert opts_days.error is None and opts_days.compare_days == 14

    opts_range_two = disk_report.parse_disk_args(["--history", "--compare", "2026-01-07", "2025-12-28"])
    assert opts_range_two.error is None
    assert opts_range_two.compare_date == "2025-12-28"
    assert opts_range_two.compare_end_date == "2026-01-07"

    opts_range_dots = disk_report.parse_disk_args(["--compare=2025-12-28..2026-01-07"])
    assert opts_range_dots.error is None and opts_range_dots.show_history is True
    assert opts_range_dots.compare_date == "2025-12-28" and opts_range_dots.compare_end_date == "2026-01-07"

    opts_full = disk_report.parse_disk_args(["--history", "--full", "--only", "nvme0n1"])
    assert opts_full.error is None and opts_full.show_history is True and opts_full.full_history is True

    opts_pos = disk_report.parse_disk_args(["/dev/sda"])
    assert opts_pos.only == "/dev/sda"
    assert opts_pos.error is None

    assert disk_report.parse_disk_args(["--only"]).error is not None
    assert disk_report.parse_disk_args(["--compare"]).error is not None
    assert disk_report.parse_disk_args(["--compare", "0"]).error is not None
    assert disk_report.parse_disk_args(["--compare", "2026-02-30"]).error is not None
    assert disk_report.parse_disk_args(["--history", "--full", "--compare", "5"]).error is not None
    assert disk_report.parse_disk_args(["--history=21-12-2026"]).error is not None
    assert disk_report.parse_disk_args(["--bogus"]).error is not None
    assert disk_report.parse_disk_args(["-h"]).show_help is True


def test_build_disk_item_id_uses_model_and_serial():
    d1 = {"name": "sda", "model": "Samsung SSD 870 EVO", "serial": "SER-AAA"}
    d2 = {"name": "sdb", "model": "Samsung SSD 870 EVO", "serial": "SER-BBB"}
    id1 = disk_report.build_disk_item_id(d1)
    id2 = disk_report.build_disk_item_id(d2)
    assert id1 == "Samsung_SSD_870_EVO#SER-AAA"
    assert id2 == "Samsung_SSD_870_EVO#SER-BBB"
    assert id1 != id2

    # Jika nama device bertukar (sda <-> sdb), ID tetap sama karena berbasis seri
    d1_swapped = {"name": "sdb", "model": "Samsung SSD 870 EVO", "serial": "SER-AAA"}
    assert disk_report.build_disk_item_id(d1_swapped) == id1


def test_lsblk_disks_and_filter_disks():
    proc = subprocess.CompletedProcess(["lsblk"], 0, SAMPLE_LSBLK_JSON, "")
    with patch.object(disk_report.shutil, "which", return_value="/usr/bin/lsblk"), \
         patch.object(disk_report.subprocess, "run", return_value=proc):
        disks = disk_report.lsblk_disks()

    assert [d["name"] for d in disks] == ["nvme0n1", "sda"]
    assert disks[0]["partitions"][0]["mountpoint"] == "/"
    assert disks[0]["partitions"][0]["fsuse_pct"] == 76.0

    matched_dev, err = disk_report.filter_disks(disks, "/dev/nvme0n1")
    assert err is None and [d["name"] for d in matched_dev] == ["nvme0n1"]

    matched_mp, err = disk_report.filter_disks(disks, "/")
    assert err is None and [d["name"] for d in matched_mp] == ["nvme0n1"]

    missing, err = disk_report.filter_disks(disks, "nvme9n9")
    assert missing == [] and "nvme0n1" in (err or "")


def test_collect_sysfs_disk_info_reads_hwmon_pcie_and_stat(tmp_path: Path):
    sys_block = tmp_path / "sys_block"
    sys_pci = tmp_path / "sys_pci"
    blk = sys_block / "nvme0n1"
    dev = blk / "device"
    hwmon = dev / "hwmon3"
    queue = blk / "queue"
    pci_dev = sys_pci / "0000:01:00.0"
    for p in (hwmon, queue, pci_dev):
        p.mkdir(parents=True)

    (dev / "model").write_text("Micron_2400\n")
    (dev / "firmware_rev").write_text("V3MA003\n")
    (dev / "serial").write_text("23444493640C\n")
    (dev / "transport").write_text("pcie\n")
    (dev / "state").write_text("live\n")
    (dev / "address").write_text("0000:01:00.0\n")
    (queue / "rotational").write_text("0\n")
    (queue / "scheduler").write_text("none [kyber] bfq\n")
    (blk / "stat").write_text("10 0 2000 5 10 0 4000 8 2 10 20\n")
    (hwmon / "temp1_input").write_text("42500\n")
    (hwmon / "temp1_label").write_text("Composite\n")
    (hwmon / "temp1_max").write_text("82000\n")
    (pci_dev / "current_link_speed").write_text("8.0 GT/s PCIe\n")
    (pci_dev / "current_link_width").write_text("4\n")
    (pci_dev / "max_link_speed").write_text("16.0 GT/s PCIe\n")
    (pci_dev / "max_link_width").write_text("4\n")

    info = disk_report.collect_sysfs_disk_info("nvme0n1", sys_block_root=sys_block, sys_pci_root=sys_pci)
    assert info["model"] == "Micron_2400"
    assert info["firmware"] == "V3MA003"
    assert info["scheduler"] == "kyber"
    assert info["rotational"] is False
    assert info["pcie_link"] == "8.0 GT/s x4"
    assert info["pcie_downgraded"] is True
    assert info["temps"][0]["temp_c"] == 42.5
    assert info["boot_read_bytes"] == 2000 * 512
    assert info["boot_write_bytes"] == 4000 * 512


def test_parse_smartctl_json_nvme_sata_and_permission_denied():
    nvme = disk_report.parse_smartctl_json(SAMPLE_NVME_SMART_JSON)
    assert nvme is not None
    assert nvme["available"] is True
    assert nvme["health_text"] == "PASSED"
    assert nvme["health_pct"] == 96
    assert nvme["wear_pct"] == 4
    assert nvme["tbw_gb"] == round((18500000 * 512000) / 1e9, 2)
    assert nvme["tbr_gb"] == round((24000000 * 512000) / 1e9, 2)
    assert nvme["power_on_hours"] == 1420
    assert nvme["unsafe_shutdowns"] == 12

    sata = disk_report.parse_smartctl_json(SAMPLE_SATA_SMART_JSON)
    assert sata is not None
    assert sata["health_pct"] == 98
    assert sata["udma_crc_errors"] == 3
    assert sata["tbw_gb"] == round((1000000000 * 512) / 1e9, 2)
    assert sata["tbr_gb"] == round((2000000000 * 512) / 1e9, 2)

    denied = disk_report.parse_smartctl_json(json.dumps({
        "smartctl": {
            "exit_status": 2,
            "messages": [{"string": "Smartctl open device: /dev/nvme0n1 failed: Permission denied", "severity": "error"}],
        }
    }))
    assert denied is not None
    assert denied["permission_denied"] is True
    assert denied["available"] is False


def test_parse_smart_health_text_fallback_nvme_and_ata():
    nvme_a = "\n".join([
        "Temperature:                        38 Celsius",
        "Available Spare:                    100%",
        "Available Spare Threshold:          10%",
        "Percentage Used:                    3%",
        "Data Units Read:                    10,000,000 [5.12 TB]",
        "Data Units Written:                 5,000,000 [2.56 TB]",
        "Power Cycles:                       120",
        "Power On Hours:                     600",
        "Unsafe Shutdowns:                   4",
        "Media and Data Integrity Errors:    0",
    ])
    parsed = mon_reports._parse_smart_health(nvme_a, "SMART overall-health self-assessment test result: PASSED")
    assert parsed["health_text"] == "PASSED"
    assert parsed["temp_c"] == 38.0
    assert parsed["health_pct"] == 97
    assert parsed["power_on_hours"] == 600
    assert parsed["has_tbw"] is True and parsed["tbw_gb"] == 2560.0
    assert parsed["has_tbr"] is True and parsed["tbr_gb"] == 5120.0

    ata_a = "  5 Reallocated_Sector_Ct   0x0033   100   100   010    Pre-fail  Always       -       2\n" \
            "194 Temperature_Celsius     0x0022   065   050   000    Old_age   Always       -       35\n" \
            "197 Current_Pending_Sector  0x0012   100   100   000    Old_age   Always       -       1\n"
    ata_parsed = disk_report.parse_smart_health(ata_a, "SMART overall-health self-assessment test result: FAILED")
    assert ata_parsed["passed"] is False
    assert ata_parsed["reallocated_sectors"] == 2
    assert ata_parsed["pending_sectors"] == 1
    assert ata_parsed["temp_c"] == 35.0


def test_evaluate_disk_diagnostic_levels():
    disk = {"name": "nvme0n1", "partitions": [{"mountpoint": "/", "fsuse_pct": 96.0}]}
    sysfs = {"temps": [{"temp_c": 40.0}], "pcie_downgraded": False}
    smart_crit = {"available": True, "passed": False, "health_pct": 95}
    diag = disk_report.evaluate_disk_diagnostic(disk, sysfs, smart_crit)
    assert diag.status == "CRITICAL"
    assert any("FAILED" in a for a in diag.alerts)
    assert any("hampir penuh" in a for a in diag.alerts)

    diag_lim = disk_report.evaluate_disk_diagnostic(
        {"name": "nvme0n1", "partitions": []},
        {"temps": [{"temp_c": 38.0}], "pcie_downgraded": False},
        {"available": False, "permission_denied": True},
    )
    assert diag_lim.status == "LIMITED"


def test_run_disk_report_json_and_register_serial_isolated(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "history.db"
    lock_path = tmp_path / "history.lock"
    monkeypatch.setattr(mon_storage, "MON_HISTORY_DB", db_path)
    monkeypatch.setattr(mon_storage, "MON_HISTORY_LOCK", lock_path)

    registered: list[tuple[str, str, str, str]] = []

    def fake_register(item_id: str, *, model: str = "", serial: str = "", dev_name: str = "") -> bool:
        registered.append((item_id, model, serial, dev_name))
        return True

    def fake_which(cmd: str) -> str | None:
        return f"/usr/bin/{cmd}" if cmd in ("lsblk", "smartctl") else None

    def fake_run(cmd, **kwargs):
        if cmd[0] == "lsblk":
            return subprocess.CompletedProcess(cmd, 0, SAMPLE_LSBLK_JSON, "")
        if "smartctl" in cmd:
            return subprocess.CompletedProcess(cmd, 0, SAMPLE_NVME_SMART_JSON, "")
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(disk_report.shutil, "which", fake_which)
    monkeypatch.setattr(disk_report.subprocess, "run", fake_run)
    monkeypatch.setattr(disk_report, "register_known_disk", fake_register)
    monkeypatch.setattr(disk_report, "load_config", lambda: {"disk": {"use_serial_id": True, "history_window_months": 30}})
    monkeypatch.setattr(disk_report, "collect_sysfs_disk_info", lambda name: {
        "model": "Micron_2400_MTFDKBA512QFM", "firmware": "V3MA003", "serial": "23444493640C",
        "transport": "pcie", "state": "live", "pci_address": "0000:01:00.0",
        "pcie_link": "16.0 GT/s x4", "pcie_max_link": "16.0 GT/s x4", "pcie_downgraded": False,
        "rotational": False, "logical_bs": 512, "physical_bs": 512, "scheduler": "none",
        "temps": [{"label": "Composite", "temp_c": 41.0, "max_c": None, "crit_c": None}],
        "boot_read_bytes": 1024, "boot_write_bytes": 2048, "in_flight_io": 0,
    })

    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = mon_reports.run_disk_report(["--only", "nvme0n1", "--json"])

    assert rc == 0
    out = json.loads(buf.getvalue())
    assert len(out["disks"]) == 1
    assert out["disks"][0]["item_id"] == "Micron_2400_MTFDKBA512QFM#23444493640C"
    assert out["disks"][0]["diagnostic"]["status"] == "HEALTHY"
    assert out["disks"][0]["smart"]["tbw_gb"] == round((18500000 * 512000) / 1e9, 2)
    assert registered == [("Micron_2400_MTFDKBA512QFM#23444493640C", "Micron_2400_MTFDKBA512QFM", "23444493640C", "nvme0n1")]

    # Help and invalid filter
    assert mon_reports.run_disk_report(["--help"]) == 0
    assert mon_reports.run_disk_report(["--only", "nonexistent"]) == 2


def test_run_disk_history_mode_no_sudo_compare_and_only(tmp_path: Path, monkeypatch):
    import sqlite3

    db_path = tmp_path / "history.db"
    lock_path = tmp_path / "history.lock"
    monkeypatch.setattr(mon_storage, "MON_HISTORY_DB", db_path)
    monkeypatch.setattr(mon_storage, "MON_HISTORY_LOCK", lock_path)

    from system_logic.core.storage import init_mon_history_db
    init_mon_history_db(db_path)
    nvme_id = "Micron_2400_MTFDKBA512QFM#23444493640C"
    usb_id = "WD_MyPassport#WD12345"
    with sqlite3.connect(str(db_path)) as conn:
        for dt, tbw, hp in [("2025-12-28", 27000.0, 90.0), ("2026-01-07", 27800.0, 89.0), ("2026-12-21", 45800.0, 80.0)]:
            conn.execute(
                "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("disk", nvme_id, "tbw_gb", dt, tbw, f"{dt}T10:00:00"),
            )
            conn.execute(
                "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("disk", nvme_id, "health_pct", dt, hp, f"{dt}T10:00:00"),
            )
        conn.execute(
            "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("disk", usb_id, "power_on_hours", "2026-12-20", 1200.0, "2026-12-20T10:00:00"),
        )
        conn.commit()

    def fake_which(cmd: str) -> str | None:
        return "/usr/bin/lsblk" if cmd == "lsblk" else None

    def fake_run(cmd, **kwargs):
        if cmd[0] == "lsblk":
            return subprocess.CompletedProcess(cmd, 0, SAMPLE_LSBLK_JSON, "")
        raise AssertionError(f"smartctl/sudo tidak boleh dipanggil di --history: {cmd}")

    monkeypatch.setattr(disk_report.shutil, "which", fake_which)
    monkeypatch.setattr(disk_report.subprocess, "run", fake_run)
    monkeypatch.setattr(disk_report, "load_config", lambda: {
        "disk": {
            "use_serial_id": True,
            "history_window_months": 30,
            "known_devices": {usb_id: {"model": "WD MyPassport", "serial": "WD12345", "last_dev": "sdb"}},
        }
    })
    monkeypatch.setattr(disk_report, "collect_sysfs_disk_info", lambda name: {"model": "", "serial": ""})

    # 1. --history penuh menampilkan terpasang + tidak terpasang, tanpa detail I/O Sejak Boot/partisi
    buf_all = io.StringIO()
    with redirect_stdout(buf_all):
        rc_all = mon_reports.run_disk_report(["--history"])
    out_all = buf_all.getvalue()
    assert rc_all == 0
    assert "STORAGE HISTORY" in out_all
    assert nvme_id in out_all
    assert usb_id in out_all and "Tidak terpasang" in out_all
    assert "GB/hari" in out_all
    assert "I/O Sejak Boot" not in out_all
    assert "PARTISI TERPASANG" not in out_all
    assert "Mode Compare" in out_all and "aktual:" in out_all
    assert out_all.index("Mode Compare") < out_all.index("Total Written") < out_all.index("Kesimpulan") < out_all.index("Riwayat")

    # 2. --history dikombinasi dengan --only / dan tanggal spesifik
    buf_only = io.StringIO()
    with redirect_stdout(buf_only):
        rc_only = mon_reports.run_disk_report(["--history", "2026-01-07", "--only", "/"])
    out_only = buf_only.getvalue()
    assert rc_only == 0
    assert nvme_id in out_only
    assert usb_id not in out_only
    assert "2026-01-07" in out_only

    # 3. --history --only serial + --json
    buf_json = io.StringIO()
    with redirect_stdout(buf_json):
        rc_json = mon_reports.run_disk_report(["--history", "--only", "WD12345", "--json"])
    assert rc_json == 0
    jdata = json.loads(buf_json.getvalue())
    assert jdata["mode"] == "history"
    assert len(jdata["disks"]) == 1 and jdata["disks"][0]["item_id"] == usb_id

    # 4. --compare rentang dua tanggal (2025-12-28 vs 2026-01-07)
    buf_rng = io.StringIO()
    with redirect_stdout(buf_rng):
        rc_rng = mon_reports.run_disk_report(["--history", "--only", "nvme0n1", "--compare", "2025-12-28", "2026-01-07"])
    out_rng = buf_rng.getvalue()
    assert rc_rng == 0
    assert "2025-12-28 vs 2026-01-07" in out_rng
    assert "+800.00 GB" in out_rng

    # 5. --full tanpa compare dan menampilkan seluruh baris (>15)
    with sqlite3.connect(str(db_path)) as conn:
        for day in range(1, 20):
            dt = f"2026-11-{day:02d}"
            conn.execute(
                "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("disk", nvme_id, "tbw_gb", dt, 40000.0 + day * 10, f"{dt}T10:00:00"),
            )
        conn.commit()

    buf_full = io.StringIO()
    with redirect_stdout(buf_full):
        rc_full = mon_reports.run_disk_report(["--history", "--full", "--only", "nvme0n1"])
    out_full = buf_full.getvalue()
    assert rc_full == 0
    assert "FULL DUMP" in out_full
    assert "Semua Riwayat (22 snapshot)" in out_full
    assert "No  Tanggal" in out_full
    assert "22  2026-12-21" in out_full
    assert "Total Written :" not in out_full
    assert "2025-12-28" in out_full and "2026-11-01" in out_full and "2026-12-21" in out_full


def test_compute_metric_delta_days_and_fallback():
    from datetime import date, timedelta
    today = date.today()
    d_6 = (today - timedelta(days=6)).isoformat()
    d_2 = (today - timedelta(days=2)).isoformat()
    d_0 = today.isoformat()

    # Jika pilih 5 hari lalu -> ambil nearest <= (today - 5d) yaitu d_6
    res_5 = disk_report._compute_metric_delta({d_6: 100.0, d_2: 120.0, d_0: 140.0}, compare_date=None, compare_days=5)
    assert res_5 is not None
    assert res_5["ref_date"] == d_6 and res_5["diff"] == 40.0

    # Default 30 hari: belum ada data >= 30 hari lalu -> fallback ke data terlama (d_6)
    res_30 = disk_report._compute_metric_delta({d_6: 100.0, d_2: 120.0, d_0: 140.0}, compare_date=None, compare_days=None, default_days=30)
    assert res_30 is not None
    assert res_30["ref_date"] == d_6 and res_30["diff"] == 40.0


def test_tiered_units_and_conditional_badges():
    assert disk_report._format_storage_gb(0.0) == "0 MB"
    assert disk_report._format_storage_gb(0.45) == "450.0 MB"
    assert disk_report._format_storage_gb(1.5) == "1.50 GB"
    assert disk_report._format_storage_gb(1250.0) == "1.25 TB"
    assert disk_report._format_storage_gb(2_500_000.0) == "2.50 PB"

    assert disk_report._format_power_on(12) == "12 jam"
    assert disk_report._format_power_on(24) == "24 jam (1 hari)"
    assert disk_report._format_power_on(24, compact=True) == "24j (1h)"
    assert disk_report._format_power_on(12309, compact=True) == "12,309j (1t 147h)"

    assert disk_report._temp_badge(38.0)[0] == "❄️"
    assert disk_report._temp_badge(78.0)[0] == "🔥"
    assert disk_report._health_badge(85)[0] == "😄"
    assert disk_report._health_badge(15)[0] == "😵"
    assert disk_report._partition_badge(50.0)[0] == "😌"
    assert disk_report._partition_badge(96.0)[0] == "🥵"
    assert disk_report._write_rate_badge(50.0)[2] == "Sedang"


def test_run_disk_report_non_sudo_graceful_and_sudo_smart(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "history.db"
    lock_path = tmp_path / "history.lock"
    monkeypatch.setattr(mon_storage, "MON_HISTORY_DB", db_path)
    monkeypatch.setattr(mon_storage, "MON_HISTORY_LOCK", lock_path)

    denied_json = json.dumps({
        "smartctl": {
            "exit_status": 2,
            "messages": [{"string": "Smartctl open device: /dev/nvme0n1 failed: Permission denied", "severity": "error"}],
        }
    })

    def fake_which(cmd: str) -> str | None:
        return f"/usr/bin/{cmd}" if cmd in ("lsblk", "smartctl") else None

    def fake_run(cmd, **kwargs):
        if cmd[0] == "lsblk":
            return subprocess.CompletedProcess(cmd, 0, SAMPLE_LSBLK_JSON, "")
        if "smartctl" in cmd:
            return subprocess.CompletedProcess(cmd, 2, denied_json, "")
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(disk_report.shutil, "which", fake_which)
    monkeypatch.setattr(disk_report.subprocess, "run", fake_run)
    monkeypatch.setattr(disk_report, "register_known_disk", lambda *a, **k: False)
    monkeypatch.setattr(disk_report, "load_config", lambda: {"disk": {"use_serial_id": True, "history_window_months": 30}})
    monkeypatch.setattr(disk_report, "collect_sysfs_disk_info", lambda name: {
        "model": "Micron_2400_MTFDKBA512QFM", "firmware": "V3MA003", "serial": "23444493640C",
        "transport": "pcie", "state": "live", "pci_address": "0000:01:00.0",
        "pcie_link": "16.0 GT/s x4", "pcie_max_link": "16.0 GT/s x4", "pcie_downgraded": False,
        "rotational": False, "logical_bs": 512, "physical_bs": 512, "scheduler": "none",
        "temps": [{"label": "Composite", "temp_c": 38.0, "max_c": None, "crit_c": None}],
        "boot_read_bytes": 1048576, "boot_write_bytes": 2097152, "in_flight_io": 0,
    })

    buf_text = io.StringIO()
    with redirect_stdout(buf_text):
        rc = mon_reports.run_disk_report(["--only", "nvme0n1"])
    out_text = buf_text.getvalue()
    assert rc == 0
    assert "LIMITED" in out_text
    assert "38°C" in out_text
    assert "I/O Sejak Boot:" in out_text
    assert "PARTISI TERPASANG" in out_text
    assert "ai mon disk --sudo" in out_text


def test_run_disk_report_sudo_time_travel_uses_clean_tiered_format(tmp_path: Path, monkeypatch):
    import sqlite3

    db_path = tmp_path / "history.db"
    lock_path = tmp_path / "history.lock"
    monkeypatch.setattr(mon_storage, "MON_HISTORY_DB", db_path)
    monkeypatch.setattr(mon_storage, "MON_HISTORY_LOCK", lock_path)

    from system_logic.core.storage import init_mon_history_db
    init_mon_history_db(db_path)
    nvme_id = "Micron_2400_MTFDKBA512QFM#23444493640C"
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("disk", nvme_id, "tbw_gb", "2026-01-07", 27750.4, "2026-01-07T10:00:00"),
        )
        conn.execute(
            "INSERT INTO metrics (category, item_id, metric, date, value, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("disk", nvme_id, "power_on_hours", "2026-01-07", 1000.0, "2026-01-07T10:00:00"),
        )
        conn.commit()

    def fake_which(cmd: str) -> str | None:
        return f"/usr/bin/{cmd}" if cmd in ("lsblk", "smartctl") else None

    def fake_run(cmd, **kwargs):
        if cmd[0] == "lsblk":
            return subprocess.CompletedProcess(cmd, 0, SAMPLE_LSBLK_JSON, "")
        return subprocess.CompletedProcess(cmd, 0, SAMPLE_NVME_SMART_JSON, "")

    monkeypatch.setattr(disk_report.shutil, "which", fake_which)
    monkeypatch.setattr(disk_report.subprocess, "run", fake_run)
    monkeypatch.setattr(disk_report, "register_known_disk", lambda *a, **k: False)
    monkeypatch.setattr(disk_report, "load_config", lambda: {"disk": {"use_serial_id": True, "history_window_months": 30}})
    monkeypatch.setattr(disk_report, "collect_sysfs_disk_info", lambda name: {
        "model": "Micron_2400_MTFDKBA512QFM", "firmware": "V3MA003", "serial": "23444493640C",
        "transport": "pcie", "state": "live", "pci_address": "0000:01:00.0",
        "pcie_link": "16.0 GT/s x4", "pcie_max_link": "16.0 GT/s x4", "pcie_downgraded": False,
        "rotational": False, "logical_bs": 512, "physical_bs": 512, "scheduler": "none",
        "temps": [{"label": "Composite", "temp_c": 41.0, "max_c": None, "crit_c": None}],
        "boot_read_bytes": 1048576, "boot_write_bytes": 2097152, "in_flight_io": 0,
    })

    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = mon_reports.run_disk_report(["--only", "nvme0n1"])
    out = buf.getvalue()
    assert rc == 0
    assert "TIME TRAVEL" in out
    assert "++" not in out
    assert "27.75 TB" in out
    assert "1,000 jam (41 hari)" in out
    assert "1,420 jam (59 hari)" in out
