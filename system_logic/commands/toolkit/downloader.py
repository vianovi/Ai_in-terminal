from __future__ import annotations

import mimetypes
import os
import sys
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any, Callable

from system_logic.terminal.ansi import print_brief_error, print_info, print_success, print_warn

# Known MIME to extension fallback table
MIME_EXTENSION_MAP = {
    "text/html": ".html",
    "text/plain": ".txt",
    "text/css": ".css",
    "text/javascript": ".js",
    "application/javascript": ".js",
    "application/json": ".json",
    "application/pdf": ".pdf",
    "application/zip": ".zip",
    "application/x-tar": ".tar",
    "application/gzip": ".tar.gz",
    "application/x-gzip": ".gz",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/svg+xml": ".svg",
    "audio/mpeg": ".mp3",
    "video/mp4": ".mp4",
}


def _format_size(size_bytes: float | int | None) -> str:
    if size_bytes is None or size_bytes < 0:
        return "Tidakterhitung B"
    size = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"


def _format_speed(bytes_per_sec: float) -> str:
    if bytes_per_sec < 0:
        return "0 B/s"
    return f"{_format_size(bytes_per_sec)}/s"


def _format_time(seconds: float) -> str:
    if seconds < 0 or seconds > 86400 * 365:
        return "--:--"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def detect_filename_and_ext(url: str, headers: dict[str, str] | Any) -> str:
    filename = ""
    # 1. Parse Content-Disposition
    cd = ""
    if hasattr(headers, "get"):
        cd = headers.get("Content-Disposition", "") or headers.get("content-disposition", "")
    elif isinstance(headers, dict):
        cd = headers.get("Content-Disposition", "") or headers.get("content-disposition", "")

    if cd:
        # Search filename*=utf-8''... or filename="..."
        for part in cd.split(";"):
            part = part.strip()
            if part.lower().startswith("filename*="):
                val = part[10:].strip()
                if "''" in val:
                    val = val.split("''", 1)[1]
                filename = urllib.parse.unquote(val.strip("\"'"))
                break
            elif part.lower().startswith("filename="):
                filename = part[9:].strip().strip("\"'")
                break

    # 2. Fallback to URL path
    if not filename:
        parsed = urllib.parse.urlparse(url)
        path_name = os.path.basename(parsed.path)
        if path_name:
            filename = urllib.parse.unquote(path_name)

    if not filename:
        filename = "downloaded_file"

    # Check extension
    stem, ext = os.path.splitext(filename)
    if not ext:
        content_type = ""
        if hasattr(headers, "get"):
            content_type = headers.get("Content-Type", "") or headers.get("content-type", "")
        elif isinstance(headers, dict):
            content_type = headers.get("Content-Type", "") or headers.get("content-type", "")

        ct_clean = content_type.split(";")[0].strip().lower()
        guessed_ext = MIME_EXTENSION_MAP.get(ct_clean) or mimetypes.guess_extension(ct_clean)
        if guessed_ext:
            if guessed_ext == ".htm":
                guessed_ext = ".html"
            filename = stem + guessed_ext

    return filename


def render_progress_bar(
    downloaded: int,
    total: int | None,
    speed: float,
    elapsed: float,
    is_resumed: bool = False,
    bar_width: int = 30,
) -> None:
    res_str = "[RESUMED] " if is_resumed else ""
    dl_fmt = _format_size(downloaded)
    spd_fmt = _format_speed(speed)

    if total and total > 0:
        pct = min(100.0, (downloaded / total) * 100.0)
        filled = int(bar_width * pct / 100.0)
        bar = "=" * filled + ">" if filled < bar_width else "=" * filled
        bar = bar.ljust(bar_width)

        remaining_bytes = total - downloaded
        eta_sec = remaining_bytes / speed if speed > 0 else 0
        eta_fmt = _format_time(eta_sec)
        tot_fmt = _format_size(total)

        line = f"\r{res_str}[{bar}] {pct:5.1f}% | {dl_fmt}/{tot_fmt} | {spd_fmt} | ETA: {eta_fmt} "
    else:
        line = f"\r{res_str}[Downloading...] {dl_fmt} | {spd_fmt} | Waktu: {_format_time(elapsed)} "

    sys.stdout.write(line)
    sys.stdout.flush()


def download_file(
    url: str,
    out_path: str | None = None,
    timeout: float = 30.0,
    progress_callback: Callable[..., None] | None = render_progress_bar,
) -> dict[str, Any]:
    url = url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        return {
            "status": "error",
            "message": "URL tidak valid. Pengunduhan hanya mendukung protokol HTTP dan HTTPS.",
        }

    # Initial HEAD/GET to inspect headers & check range support
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ai-term-toolkit/1.0", "Accept-Encoding": "identity"},
    )

    try:
        # Open connection
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as ex:
        return {
            "status": "error",
            "message": f"Gagal mengunduh (HTTP Error {ex.code}: {ex.reason}).",
        }
    except urllib.error.URLError as ex:
        return {
            "status": "error",
            "message": f"Gagal terhubung ke host: {ex.reason}.",
        }
    except Exception as ex:
        return {
            "status": "error",
            "message": f"Terjadi kesalahan koneksi: {ex}.",
        }

    final_url = resp.geturl()
    headers = resp.headers
    content_length_hdr = headers.get("Content-Length")
    total_size = int(content_length_hdr) if content_length_hdr and content_length_hdr.isdigit() else None
    accept_ranges = headers.get("Accept-Ranges", "").lower() == "bytes"

    default_name = detect_filename_and_ext(final_url, headers)

    if out_path:
        target_p = Path(out_path).expanduser()
        if target_p.is_dir() or out_path.endswith("/") or out_path.endswith("\\"):
            target_path = target_p / default_name
        else:
            target_path = target_p
    else:
        target_path = Path.cwd() / default_name

    target_path.parent.mkdir(parents=True, exist_ok=True)

    existing_size = 0
    resume_possible = False
    if target_path.exists() and target_path.is_file():
        existing_size = target_path.stat().st_size
        if total_size and existing_size == total_size:
            resp.close()
            return {
                "status": "ok",
                "message": f"File '{target_path.name}' sudah terunduh secara lengkap.",
                "file_path": str(target_path.resolve()),
                "size_bytes": total_size,
                "resumed": True,
            }
        if existing_size > 0 and accept_ranges:
            resume_possible = True

    resp.close()

    # Setup request for actual download
    headers_req = {"User-Agent": "ai-term-toolkit/1.0", "Accept-Encoding": "identity"}
    mode = "wb"
    initial_downloaded = 0

    if resume_possible and existing_size > 0:
        headers_req["Range"] = f"bytes={existing_size}-"
        mode = "ab"
        initial_downloaded = existing_size

    req2 = urllib.request.Request(url, headers=headers_req)
    is_resumed = False

    try:
        resp2 = urllib.request.urlopen(req2, timeout=timeout)
        if resp2.status == 206:
            is_resumed = True
        elif is_resumed or mode == "ab":
            # If server ignored Range request and returned 200, fallback to overwrite
            mode = "wb"
            initial_downloaded = 0
            is_resumed = False

        if total_size is None:
            cl = resp2.headers.get("Content-Length")
            if cl and cl.isdigit():
                total_size = int(cl) + initial_downloaded
    except urllib.error.HTTPError as ex:
        if ex.code == 416: # Range Not Satisfiable
            mode = "wb"
            initial_downloaded = 0
            is_resumed = False
            req2 = urllib.request.Request(url, headers={"User-Agent": "ai-term-toolkit/1.0"})
            resp2 = urllib.request.urlopen(req2, timeout=timeout)
        else:
            return {
                "status": "error",
                "message": f"Gagal membuka alur unduh (HTTP Error {ex.code}: {ex.reason}).",
            }
    except Exception as ex:
        return {
            "status": "error",
            "message": f"Terjadi kesalahan saat memulai unduhan: {ex}.",
        }

    start_time = time.time()
    last_time = start_time
    downloaded = initial_downloaded
    chunk_size = 64 * 1024
    recent_samples: list[tuple[float, int]] = [(start_time, downloaded)]

    try:
        with open(target_path, mode) as f:
            while True:
                chunk = resp2.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                now = time.time()

                recent_samples.append((now, downloaded))
                while recent_samples and (now - recent_samples[0][0]) > 2.0:
                    recent_samples.pop(0)

                if len(recent_samples) > 1:
                    time_diff = recent_samples[-1][0] - recent_samples[0][0]
                    bytes_diff = recent_samples[-1][1] - recent_samples[0][1]
                    current_speed = bytes_diff / time_diff if time_diff > 0 else 0.0
                else:
                    current_speed = 0.0

                elapsed = now - start_time
                if progress_callback and (now - last_time >= 0.1 or (total_size and downloaded >= total_size)):
                    progress_callback(downloaded, total_size, current_speed, elapsed, is_resumed)
                    last_time = now
    except KeyboardInterrupt:
        if progress_callback:
            sys.stdout.write("\n")
            sys.stdout.flush()
        return {
            "status": "cancelled",
            "message": "Pengunduhan dibatalkan oleh pengguna.",
            "file_path": str(target_path.resolve()),
            "downloaded_bytes": downloaded,
        }
    except Exception as ex:
        if progress_callback:
            sys.stdout.write("\n")
            sys.stdout.flush()
        return {
            "status": "error",
            "message": f"Koneksi terputus saat mengunduh data: {ex}",
            "file_path": str(target_path.resolve()),
            "downloaded_bytes": downloaded,
        }
    finally:
        resp2.close()

    if progress_callback:
        total_elapsed = time.time() - start_time
        avg_speed = (downloaded - initial_downloaded) / total_elapsed if total_elapsed > 0 else 0.0
        progress_callback(downloaded, total_size or downloaded, avg_speed, total_elapsed, is_resumed)
        sys.stdout.write("\n")
        sys.stdout.flush()

    return {
        "status": "ok",
        "message": f"Berhasil mengunduh ke '{target_path}'",
        "file_path": str(target_path.resolve()),
        "size_bytes": downloaded,
        "resumed": is_resumed,
        "elapsed_seconds": round(time.time() - start_time, 2),
    }
