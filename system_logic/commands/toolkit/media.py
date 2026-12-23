"""Local yt-dlp adapter for user-authorized media downloads."""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from system_logic.commands.toolkit.progress import download_progress, ytdlp_progress_hook
from system_logic.commands.toolkit.documents import default_output_dir


@dataclass(frozen=True)
class MediaInfo:
    title: str
    extractor: str
    duration_seconds: int | None
    thumbnail_url: str
    available_heights: tuple[int, ...]


def inspect_media(url: str, *, youtube_only: bool = False) -> MediaInfo:
    normalized = _validate_url(url, youtube_only=youtube_only)
    ydl_class = _youtube_dl()
    options = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True}
    with ydl_class(options) as ydl:
        try:
            info = ydl.extract_info(normalized, download=False)
        except Exception as ex:
            raise RuntimeError(_friendly_extractor_error(ex)) from None
    if not isinstance(info, dict):
        raise RuntimeError("Metadata media tidak terbaca.")
    heights = sorted(
        {
            int(item["height"])
            for item in info.get("formats", [])
            if isinstance(item, dict) and item.get("height") and str(item["height"]).isdigit()
        }
    )
    duration = info.get("duration")
    return MediaInfo(
        title=str(info.get("title") or "media"),
        extractor=str(info.get("extractor_key") or info.get("extractor") or "unknown"),
        duration_seconds=int(duration) if isinstance(duration, (int, float)) else None,
        thumbnail_url=str(info.get("thumbnail") or ""),
        available_heights=tuple(heights),
    )


def download_media(
    url: str,
    *,
    action: str,
    output_dir: str | Path | None = None,
    output_name: str | None = None,
    quality: int | None = None,
    youtube_only: bool = False,
    allow_thumbnail: bool = False,
) -> dict[str, Any]:
    """Download video/audio/thumbnail. Source-derived names are the default."""
    normalized = _validate_url(url, youtube_only=youtube_only)
    action = action.strip().lower()
    if action not in {"video", "audio", "thumbnail"}:
        raise ValueError("Pilih action video, audio, atau thumbnail.")
    if action == "thumbnail" and not (youtube_only or allow_thumbnail):
        raise ValueError("Unduhan thumbnail tersedia lewat mode YouTube --yt.")
    category = {"video": "media", "audio": "audio", "thumbnail": "thumbnails"}[action]
    destination = Path(output_dir).expanduser() if output_dir else _default_output_dir(category)
    destination.mkdir(parents=True, exist_ok=True)
    title = _sanitize_filename(output_name) if output_name else None
    output_template = str(destination / (f"{title}.%(ext)s" if title else "%(title).180B.%(ext)s"))
    options: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "overwrites": False,
        "outtmpl": output_template,
        "retries": 3,
    }
    if action == "video":
        options["format"] = _video_format(quality)
        if quality is not None:
            options["format"] = (
                f"bestvideo[height<={quality}]+bestaudio/"
                f"best[height<={quality}]/best"
            )
    elif action == "audio":
        options["format"] = "bestaudio/best"
        options["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "0",
            }
        ]
    else:
        options["skip_download"] = True
        options["writethumbnail"] = True

    ydl_class = _youtube_dl()
    progress = download_progress()
    task_id = progress.add_task(f"Unduh {action}", total=None)
    options["progress_hooks"] = [ytdlp_progress_hook(progress, task_id, f"Unduh {action}")]
    with progress:
        with ydl_class(options) as ydl:
            try:
                info = ydl.extract_info(normalized, download=True)
                filename = ""
                if action != "thumbnail" and isinstance(info, dict):
                    filename = str(info.get("filepath") or info.get("_filename") or "")
                if not filename and isinstance(info, dict):
                    try:
                        if action != "thumbnail":
                            filename = str(ydl.prepare_filename(info))
                    except Exception:
                        filename = ""
            except Exception as ex:
                raise RuntimeError(_friendly_extractor_error(ex)) from None
    return {
        "status": "ok",
        "title": str((info or {}).get("title") or "") if isinstance(info, dict) else "",
        "extractor": str((info or {}).get("extractor_key") or "") if isinstance(info, dict) else "",
        "output": filename,
        "output_dir": str(destination),
        "action": action,
    }


def _youtube_dl() -> Any:
    try:
        from yt_dlp import YoutubeDL  # type: ignore[import-untyped]
    except ImportError as ex:
        raise RuntimeError("Media downloader memerlukan yt-dlp.") from ex
    return YoutubeDL


def _friendly_extractor_error(error: Exception) -> str:
    message = str(error).strip()
    if message.startswith("ERROR: "):
        message = message[len("ERROR: "):]
    if "Unsupported URL" in message:
        return "Situs ini belum didukung oleh engine media. Coba tautan file langsung atau pastikan host tersedia di engine toolkit."
    return message or "Engine media gagal membaca atau mengunduh sumber ini."


def _validate_url(url: str, *, youtube_only: bool) -> str:
    candidate = url.strip()
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Masukkan URL publik yang diawali http:// atau https://.")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local")):
        raise ValueError("URL lokal tidak dapat digunakan sebagai sumber unduhan.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Alamat IP privat/lokal tidak dapat digunakan sebagai sumber.")
    if parsed.username or parsed.password:
        raise ValueError("URL dengan kredensial tertanam tidak didukung.")
    if youtube_only and not (
        host == "youtu.be"
        or host == "youtube.com"
        or host.endswith(".youtube.com")
        or host == "youtube-nocookie.com"
        or host.endswith(".youtube-nocookie.com")
    ):
        raise ValueError("Mode --yt hanya menerima URL dari YouTube.")
    return candidate


def _video_format(quality: int | None) -> str:
    if quality is None:
        return "bestvideo*+bestaudio/best"
    if quality < 144 or quality > 4320:
        raise ValueError("Kualitas video harus berada pada rentang 144–4320p.")
    return f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best"


def _default_output_dir(category: str) -> Path:
    return default_output_dir({"media": "video", "audio": "audio", "thumbnail": "thumbnails"}.get(category, category))


def _sanitize_filename(value: str) -> str:
    clean = re.sub(r"[\x00-\x1f/\\]+", "_", value.strip())
    clean = re.sub(r"\s+", " ", clean).strip(" .")
    if not clean or clean in {".", ".."}:
        raise ValueError("Nama output tidak valid.")
    return clean[:180]
