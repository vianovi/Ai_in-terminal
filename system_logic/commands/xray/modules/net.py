from __future__ import annotations

import ipaddress
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any


COMMON_PORTS = [22, 25, 53, 80, 110, 143, 443, 465, 587, 993, 995, 3389]
SERVICE_HINTS = {
    22: "ssh",
    25: "smtp",
    53: "dns",
    80: "http",
    110: "pop3",
    143: "imap",
    443: "https",
    465: "smtps",
    587: "submission",
    993: "imaps",
    995: "pop3s",
    3389: "rdp",
}


def run(subcommand: str, args: list[str], cfg: dict[str, Any], opts: dict[str, Any]) -> dict[str, Any]:
    handlers = {
        "lookup": _lookup,
        "trace": _trace,
        "scan": _scan,
        "arp": _arp,
        "monitor": _monitor,
    }
    fn = handlers.get(subcommand)
    if fn is None:
        return _error("Subcommand net tidak dikenal", f"Subcommand tidak dikenal: net {subcommand}")
    return fn(args, cfg)


def _error(title: str, message: str) -> dict[str, Any]:
    return {
        "status": "error",
        "title": title,
        "summary": message,
        "errors": [message],
        "findings": {},
    }


def _warn(title: str, summary: str, findings: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    return {
        "status": "warn" if warnings else "ok",
        "title": title,
        "summary": summary,
        "findings": findings,
        "warnings": warnings,
    }


def _timeout(cfg: dict[str, Any]) -> float:
    try:
        return max(0.2, min(2.0, float(cfg.get("xray", {}).get("socket_timeout_seconds", 0.6))))
    except Exception:
        return 0.6


def _max_ports(cfg: dict[str, Any]) -> int:
    try:
        return max(1, min(24, int(cfg.get("xray", {}).get("max_scan_ports", 12))))
    except Exception:
        return 12


def _lookup(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if not args:
        return _error("Target belum diisi", "Cara pakai: xray net lookup <domain/ip>")
    target = args[0].strip()
    warnings: list[str] = []
    findings: dict[str, Any] = {"target": target}

    ip_obj = _parse_single_ip(target)
    if ip_obj:
        findings["ip"] = {
            "address": str(ip_obj),
            "version": ip_obj.version,
            "is_private": ip_obj.is_private,
            "is_global": ip_obj.is_global,
            "reverse": _reverse_lookup(str(ip_obj), warnings),
        }
    else:
        host = _validate_host(target)
        if not host:
            return _error("Target tidak valid", f"Target bukan IP/hostname valid: {target}")
        findings["host"] = host
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            addresses = sorted({str(item[4][0]) for item in infos})
            findings["addresses"] = addresses
            findings["reverse"] = {addr: _reverse_lookup(addr, warnings) for addr in addresses[:8]}
        except socket.gaierror as ex:
            warnings.append(f"DNS lookup gagal: {ex}")

    return _warn(
        "Lookup Jaringan",
        "Lookup memakai resolver lokal dan reverse lookup ringan.",
        findings,
        warnings,
    )


def _trace(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if not args:
        return _error("Target belum diisi", "Cara pakai: xray net trace <host>")
    target = args[0].strip()
    host = _target_single_host(target)
    if not host:
        return _error("Target tidak valid", "Trace hanya menerima satu hostname/IP, bukan CIDR/range.")
    if not shutil.which("traceroute"):
        return _warn(
            "Trace Jaringan",
            "Traceroute tidak bisa dijalankan karena binary tidak tersedia.",
            {"target": host},
            ["Program traceroute tidak tersedia."],
        )
    try:
        proc = subprocess.run(
            ["traceroute", "-m", "12", "-w", "2", "-q", "1", host],
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except Exception as ex:
        return _error("Trace gagal", f"Traceroute gagal: {ex}")
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    warnings = []
    if proc.returncode != 0:
        warnings.append(proc.stderr.strip() or f"traceroute return code {proc.returncode}")
    return _warn(
        "Trace Jaringan",
        "Traceroute dibatasi 12 hop, 1 probe per hop, dan timeout pendek.",
        {"target": host, "hops": lines[:20]},
        warnings,
    )


def _scan(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if not args:
        return _error("Target belum diisi", "Cara pakai: xray net scan <host> [--ports 22,80,443]")
    target = args[0].strip()
    host = _target_single_host(target)
    if not host:
        return _error("Target scan tidak aman", "XRAY v1 hanya mengizinkan scan satu host; CIDR/range luas ditolak.")

    ports, option_warnings = _parse_ports(args[1:], cfg)
    warnings = option_warnings
    resolved, resolve_warning = _resolve_for_scan(host)
    if resolve_warning:
        warnings.append(resolve_warning)
    if not resolved:
        return _warn("Scan Jaringan", "Target tidak bisa diresolusi.", {"target": host}, warnings)

    timeout = _timeout(cfg)
    started = time.monotonic()
    
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _worker(port: int) -> dict[str, Any]:
        state, latency_ms = _check_port(resolved, port, timeout=timeout)
        return {
            "port": port,
            "service_hint": SERVICE_HINTS.get(port, "tidak diketahui"),
            "state": state,
            "latency_ms": latency_ms,
        }

    rows_dict = {}
    max_workers = min(len(ports), 20)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_port = {executor.submit(_worker, port): port for port in ports}
        for future in as_completed(future_to_port):
            res = future.result()
            rows_dict[res["port"]] = res

    rows = [rows_dict[p] for p in ports]
    elapsed = round(time.monotonic() - started, 3)
    open_count = sum(1 for row in rows if row["state"] == "terbuka")
    return _warn(
        "Scan Jaringan",
        "Scan socket cepat & konservatif untuk satu host selesai.",
        {
            "target": host,
            "resolved_address": resolved,
            "ports_checked": len(ports),
            "open_count": open_count,
            "elapsed_seconds": elapsed,
            "results": rows,
        },
        warnings,
    )


def _arp(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = []
    entries = _read_proc_arp()
    if not entries:
        ip_entries, warning = _ip_neigh()
        entries = ip_entries
        if warning:
            warnings.append(warning)
    return _warn(
        "Tabel ARP",
        "Snapshot tabel ARP/neighbour lokal; tidak mengirim paket scan.",
        {"entries_count": len(entries), "entries": entries[:80]},
        warnings,
    )


def _monitor(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = []
    counters = _psutil_net_counters()
    if counters is None:
        counters = _proc_net_dev()
        if counters is None:
            return _warn(
                "Monitor Jaringan",
                "Snapshot interface tidak tersedia.",
                {},
                ["psutil tidak tersedia dan /proc/net/dev tidak bisa dibaca."],
            )
        warnings.append("psutil tidak tersedia; memakai fallback /proc/net/dev.")
    return _warn(
        "Monitor Jaringan",
        "Snapshot counter interface lokal; bukan packet sniffing.",
        {"interfaces": counters},
        warnings,
    )


def _parse_single_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _target_single_host(value: str) -> str | None:
    if "/" in value:
        try:
            network = ipaddress.ip_network(value, strict=False)
        except ValueError:
            return None
        if network.num_addresses != 1:
            return None
        return str(network.network_address)
    if "-" in value and any(ch.isdigit() for ch in value):
        return None
    ip_obj = _parse_single_ip(value)
    if ip_obj:
        return str(ip_obj)
    return _validate_host(value)


def _validate_host(value: str) -> str | None:
    host = value.strip().rstrip(".")
    if not host or len(host) > 253 or any(ch.isspace() for ch in host):
        return None
    try:
        ascii_host = host.encode("idna").decode("ascii")
    except Exception:
        return None
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.")
    if any(ch not in allowed for ch in ascii_host):
        return None
    if ascii_host.startswith("-") or ascii_host.endswith("-"):
        return None
    return ascii_host


def _reverse_lookup(address: str, warnings: list[str]) -> str | None:
    try:
        return socket.gethostbyaddr(address)[0]
    except Exception as ex:
        warnings.append(f"Reverse lookup gagal untuk {address}: {ex}")
        return None


def _parse_ports(args: list[str], cfg: dict[str, Any]) -> tuple[list[int], list[str]]:
    warnings: list[str] = []
    ports = COMMON_PORTS[: _max_ports(cfg)]
    i = 0
    while i < len(args):
        arg = args[i]
        value = ""
        if arg == "--ports" and i + 1 < len(args):
            value = args[i + 1]
            i += 2
        elif arg.startswith("--ports="):
            value = arg.split("=", 1)[1]
            i += 1
        else:
            warnings.append(f"Opsi scan tidak dikenal dan diabaikan: {arg}")
            i += 1
            continue
        if "-" in value:
            warnings.append("Range port ditolak di XRAY v1; gunakan daftar port yang dipisahkan koma.")
            continue
        parsed: list[int] = []
        for item in value.split(","):
            try:
                port = int(item.strip())
            except ValueError:
                warnings.append(f"Port tidak valid diabaikan: {item}")
                continue
            if 1 <= port <= 65535:
                parsed.append(port)
            else:
                warnings.append(f"Port di luar range diabaikan: {port}")
        max_ports = _max_ports(cfg)
        if len(parsed) > max_ports:
            warnings.append(f"Daftar port dipotong ke {max_ports} port untuk menjaga scan konservatif.")
        if parsed:
            ports = sorted(set(parsed))[:max_ports]
    return ports, warnings


def _resolve_for_scan(host: str) -> tuple[str | None, str | None]:
    ip_obj = _parse_single_ip(host)
    if ip_obj:
        return str(ip_obj), None
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        for item in infos:
            address = str(item[4][0])
            if address:
                return address, None
    except socket.gaierror as ex:
        return None, f"Resolusi target gagal: {ex}"
    return None, "Resolusi target tidak menghasilkan alamat."


def _check_port(address: str, port: int, *, timeout: float) -> tuple[str, float | None]:
    started = time.monotonic()
    try:
        with socket.create_connection((address, port), timeout=timeout):
            latency = round((time.monotonic() - started) * 1000, 2)
            return "terbuka", latency
    except (ConnectionRefusedError, OSError, TimeoutError):
        return "tertutup_atau_terfilter", None


def _read_proc_arp() -> list[dict[str, str]]:
    path = Path("/proc/net/arp")
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    entries = []
    for line in lines[1:]:
        parts = line.split()
        if len(parts) >= 6:
            entries.append(
                {
                    "ip": parts[0],
                    "hw_type": parts[1],
                    "flags": parts[2],
                    "mac": parts[3],
                    "device": parts[5],
                }
            )
    return entries


def _ip_neigh() -> tuple[list[dict[str, str]], str | None]:
    if not shutil.which("ip"):
        return [], "Tidak ada entry /proc/net/arp dan program ip tidak tersedia."
    try:
        proc = subprocess.run(["ip", "neigh", "show"], text=True, capture_output=True, timeout=5, check=False)
    except Exception as ex:
        return [], f"ip neigh gagal: {ex}"
    entries = []
    for line in proc.stdout.splitlines():
        parts = line.split()
        if not parts:
            continue
        row = {"raw": line}
        row["ip"] = parts[0]
        if "dev" in parts:
            idx = parts.index("dev")
            if idx + 1 < len(parts):
                row["device"] = parts[idx + 1]
        if "lladdr" in parts:
            idx = parts.index("lladdr")
            if idx + 1 < len(parts):
                row["mac"] = parts[idx + 1]
        row["state"] = parts[-1]
        entries.append(row)
    warning = None if entries else (proc.stderr.strip() or "ip neigh tidak mengembalikan entry.")
    return entries, warning


def _psutil_net_counters() -> dict[str, Any] | None:
    try:
        import psutil
    except Exception:
        return None
    data = psutil.net_io_counters(pernic=True)
    result: dict[str, Any] = {}
    for name, counters in data.items():
        result[name] = {
            "bytes_sent": counters.bytes_sent,
            "bytes_recv": counters.bytes_recv,
            "packets_sent": counters.packets_sent,
            "packets_recv": counters.packets_recv,
            "errin": counters.errin,
            "errout": counters.errout,
            "dropin": counters.dropin,
            "dropout": counters.dropout,
        }
    return result


def _proc_net_dev() -> dict[str, Any] | None:
    path = Path("/proc/net/dev")
    if not path.exists():
        return None
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[2:]
    except Exception:
        return None
    result: dict[str, Any] = {}
    for line in lines:
        if ":" not in line:
            continue
        name, values = line.split(":", 1)
        parts = values.split()
        if len(parts) < 16:
            continue
        result[name.strip()] = {
            "bytes_recv": int(parts[0]),
            "packets_recv": int(parts[1]),
            "errin": int(parts[2]),
            "dropin": int(parts[3]),
            "bytes_sent": int(parts[8]),
            "packets_sent": int(parts[9]),
            "errout": int(parts[10]),
            "dropout": int(parts[11]),
        }
    return result
