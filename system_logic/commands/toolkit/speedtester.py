from __future__ import annotations

import socket
import sys
import time
import urllib.request
import urllib.error
from typing import Any

TEST_TARGETS = [
    {
        "name": "Cloudflare CDN",
        "ping_host": "1.1.1.1",
        "download_url": "https://1.1.1.1/cdn-cgi/trace",
    },
    {
        "name": "Google Public CDN",
        "ping_host": "8.8.8.8",
        "download_url": "https://www.google.com/images/branding/googlelogo/2x/googlelogo_color_272x92dp.png",
    },
]


def measure_latency(host: str, port: int = 443, count: int = 3, timeout: float = 3.0) -> float | None:
    latencies: list[float] = []
    for _ in range(count):
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                t1 = time.perf_counter()
                latencies.append((t1 - t0) * 1000.0)
        except Exception:
            pass
        time.sleep(0.05)
    if not latencies:
        return None
    return sum(latencies) / len(latencies)


def measure_download_speed(url: str, duration: float = 3.0, timeout: float = 5.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ai-term-toolkit/1.0", "Cache-Control": "no-cache"},
    )

    t0 = time.perf_counter()
    downloaded = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            while True:
                chunk = resp.read(32 * 1024)
                if not chunk:
                    break
                downloaded += len(chunk)
                if (time.perf_counter() - t0) >= duration:
                    break
        t1 = time.perf_counter()
        elapsed = t1 - t0
        bytes_per_sec = downloaded / elapsed if elapsed > 0 else 0.0
        mbps = (bytes_per_sec * 8) / (1024 * 1024)
        mb_per_sec = bytes_per_sec / (1024 * 1024)
        return {
            "status": "ok",
            "downloaded_bytes": downloaded,
            "elapsed_seconds": elapsed,
            "bytes_per_sec": bytes_per_sec,
            "mbps": mbps,
            "mb_per_sec": mb_per_sec,
        }
    except Exception as ex:
        return {
            "status": "error",
            "message": str(ex),
        }


def run_speedtest(verbose_ui: bool = True) -> dict[str, Any]:
    if verbose_ui:
        sys.stdout.write("[+] Memulai uji latensi & kecepatan download CDN...\n\n")
        sys.stdout.flush()

    results: list[dict[str, Any]] = []

    for target in TEST_TARGETS:
        name = target["name"]
        host = target["ping_host"]
        url = target["download_url"]

        if verbose_ui:
            sys.stdout.write(f"  * Menghubungi {name} ({host})... ")
            sys.stdout.flush()

        latency = measure_latency(host)
        speed_info = measure_download_speed(url)

        target_res = {
            "target": name,
            "host": host,
            "latency_ms": round(latency, 2) if latency is not None else None,
            "speed": speed_info,
        }
        results.append(target_res)

        if verbose_ui:
            lat_str = f"{latency:.1f} ms" if latency is not None else "Timeout"
            if speed_info["status"] == "ok":
                spd_str = f"{speed_info['mbps']:.2f} Mbps ({speed_info['mb_per_sec']:.2f} MB/s)"
            else:
                spd_str = "Gagal tes download"
            sys.stdout.write(f"Latensi: {lat_str} | Speed: {spd_str}\n")
            sys.stdout.flush()

    # Overall Summary
    valid_latencies = [r["latency_ms"] for r in results if r["latency_ms"] is not None]
    avg_latency = sum(valid_latencies) / len(valid_latencies) if valid_latencies else None

    valid_speeds = [r["speed"]["mbps"] for r in results if r["speed"]["status"] == "ok"]
    max_speed_mbps = max(valid_speeds) if valid_speeds else 0.0

    if verbose_ui:
        sys.stdout.write("\n=== RINGKASAN SPEEDTEST ===\n")
        if avg_latency is not None:
            sys.stdout.write(f"  - Rata-rata Latensi : {avg_latency:.1f} ms\n")
        else:
            sys.stdout.write("  - Rata-rata Latensi : Tidak dapat dijangkau\n")

        sys.stdout.write(f"  - Kecepatan Puncak  : {max_speed_mbps:.2f} Mbps ({max_speed_mbps / 8:.2f} MB/s)\n")
        if max_speed_mbps > 50:
            rating = "Sangat Cepat (Sangat baik untuk streaming 4K & transfer berkas)"
        elif max_speed_mbps > 15:
            rating = "Cepat (Lancar untuk kebutuhan harian & video HD)"
        elif max_speed_mbps > 5:
            rating = "Sedang (Cukup untuk browsing & media sosial)"
        else:
            rating = "Lambat (Mungkin mengalami penundaan saat mengunduh)"
        sys.stdout.write(f"  - Kualitas Koneksi  : {rating}\n\n")
        sys.stdout.flush()

    return {
        "status": "ok",
        "targets": results,
        "avg_latency_ms": round(avg_latency, 2) if avg_latency is not None else None,
        "peak_mbps": round(max_speed_mbps, 2),
    }
