from __future__ import annotations

import asyncio
import mimetypes
import os
import time
import urllib.parse
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp_retry import RetryClient, ExponentialRetry
from rich.progress import (
    Progress,
    BarColumn,
    DownloadColumn,
    TransferSpeedColumn,
    TimeRemainingColumn,
    TextColumn,
)

MIME_EXTENSION_MAP: dict[str, str] = {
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


def detect_filename_and_ext(url: str, headers: dict[str, str]) -> str:
    filename = ""
    cd = headers.get("Content-Disposition", "") or headers.get("content-disposition", "")
    if cd:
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

    if not filename:
        parsed = urllib.parse.urlparse(url)
        path_name = os.path.basename(parsed.path)
        if path_name:
            filename = urllib.parse.unquote(path_name)

    if not filename:
        filename = "downloaded_file"

    stem, ext = os.path.splitext(filename)
    if not ext:
        content_type = headers.get("Content-Type", "") or headers.get("content-type", "")
        ct_clean = content_type.split(";")[0].strip().lower()
        guessed_ext = MIME_EXTENSION_MAP.get(ct_clean) or mimetypes.guess_extension(ct_clean)
        if guessed_ext:
            if guessed_ext == ".htm":
                guessed_ext = ".html"
            filename = stem + guessed_ext

    return filename


async def async_download_file(url: str, out_path: str | None = None, timeout_sec: float = 30.0) -> dict[str, Any]:
    url = url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        return {
            "status": "error",
            "message": "URL tidak valid. Pengunduhan hanya mendukung protokol HTTP dan HTTPS.",
        }

    retry_options = ExponentialRetry(
        attempts=5,
        start_timeout=1.0,
        max_timeout=10.0,
        factor=2.0,
        statuses={429, 500, 502, 503, 504},
        retry_all_server_errors=True,
    )

    client_timeout = aiohttp.ClientTimeout(total=0, connect=timeout_sec, sock_read=timeout_sec)

    try:
        async with aiohttp.ClientSession(timeout=client_timeout) as session:
            retry_client = RetryClient(client_session=session, retry_options=retry_options)
            async with retry_client as client:
                try:
                    async with client.head(url, allow_redirects=True) as resp_head:
                        final_url = str(resp_head.url)
                        headers = dict(resp_head.headers)
                        content_length_hdr = headers.get("Content-Length")
                        total_size = int(content_length_hdr) if content_length_hdr and content_length_hdr.isdigit() else None
                        accept_ranges = headers.get("Accept-Ranges", "").lower() == "bytes"
                        default_name = detect_filename_and_ext(final_url, headers)
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    final_url = url
                    total_size = None
                    accept_ranges = False
                    default_name = "downloaded_file"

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
                        return {
                            "status": "ok",
                            "message": f"File '{target_path.name}' sudah terunduh secara lengkap.",
                            "file_path": str(target_path.resolve()),
                            "size_bytes": total_size,
                            "resumed": True,
                        }
                    if existing_size > 0 and accept_ranges:
                        resume_possible = True

                req_headers = {"User-Agent": "ai-term-toolkit/1.0", "Accept-Encoding": "identity"}
                mode = "wb"
                initial_downloaded = 0

                if resume_possible and existing_size > 0:
                    req_headers["Range"] = f"bytes={existing_size}-"
                    mode = "ab"
                    initial_downloaded = existing_size

                is_resumed = False

                async with client.get(url, headers=req_headers) as resp:
                    resp.raise_for_status()
                    
                    if resp.status == 206:
                        is_resumed = True
                    else:
                        mode = "wb"
                        initial_downloaded = 0
                        is_resumed = False

                    actual_final_url = str(resp.url)
                    headers_actual = dict(resp.headers)
                    if (not default_name or default_name == "downloaded_file") and not is_resumed:
                        default_name = detect_filename_and_ext(actual_final_url, headers_actual)
                        if out_path:
                            target_p = Path(out_path).expanduser()
                            if target_p.is_dir() or out_path.endswith("/") or out_path.endswith("\\"):
                                target_path = target_p / default_name
                            else:
                                target_path = target_p
                        else:
                            target_path = Path.cwd() / default_name
                            
                    if total_size is None:
                        cl = headers_actual.get("Content-Length")
                        if cl and cl.isdigit():
                            total_size = int(cl) + initial_downloaded

                    progress = Progress(
                        TextColumn("[progress.description]{task.description}"),
                        BarColumn(),
                        "[progress.percentage]{task.percentage:>3.0f}%",
                        DownloadColumn(),
                        TransferSpeedColumn(),
                        TimeRemainingColumn(),
                    )

                    start_time = time.time()
                    downloaded = initial_downloaded

                    desc = f"[RESUMED] {target_path.name}" if is_resumed else target_path.name
                    with progress:
                        task_id = progress.add_task(desc, total=total_size, completed=downloaded)
                        with open(target_path, mode) as f:
                            async for chunk in resp.content.iter_chunked(64 * 1024):
                                f.write(chunk)
                                downloaded += len(chunk)
                                progress.update(task_id, completed=downloaded)

                    return {
                        "status": "ok",
                        "message": f"Berhasil mengunduh ke '{target_path}'",
                        "file_path": str(target_path.resolve()),
                        "size_bytes": downloaded,
                        "resumed": is_resumed,
                        "elapsed_seconds": round(time.time() - start_time, 2),
                    }
    except aiohttp.ClientConnectorError as ex:
        return {
            "status": "error",
            "message": f"Gagal terhubung ke host (DNS/Koneksi ditolak): {ex.os_error or ex}",
        }
    except asyncio.TimeoutError:
        return {
            "status": "error",
            "message": "Koneksi terputus: Timeout saat mengunduh data.",
        }
    except aiohttp.ClientResponseError as ex:
        return {
            "status": "error",
            "message": f"Gagal mengunduh (HTTP Error {ex.status}: {ex.message}).",
        }
    except aiohttp.ClientError as ex:
        return {
            "status": "error",
            "message": f"Terjadi kesalahan koneksi HTTP: {ex}.",
        }
    except Exception as ex:
        return {
            "status": "error",
            "message": f"Terjadi kesalahan koneksi: {ex}.",
        }


def download_file(
    url: str,
    out_path: str | None = None,
    timeout: float = 30.0,
    progress_callback: Any = None,
) -> dict[str, Any]:
    return asyncio.run(async_download_file(url, out_path, timeout))
