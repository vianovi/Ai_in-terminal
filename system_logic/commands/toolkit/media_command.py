"""Interactive UX for universal media downloads and YouTube-focused mode."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from system_logic.commands.toolkit.documents import default_output_dir
from system_logic.commands.toolkit.media import download_media, inspect_media
from system_logic.terminal.ansi import (
    Spinner,
    print_brief_error,
    print_info,
    print_success,
    prompt_text,
)


def handle(argv: list[str], _cfg: dict[str, Any], *, youtube_only: bool = False) -> int:
    rest: list[str] = []
    for arg in argv:
        if arg == "--yt":
            youtube_only = True
        elif arg in ("-h", "--help", "help"):
            print_help()
            return 0
        elif arg.startswith("-"):
            print_brief_error(f"Opsi tidak dikenal: {arg}")
            return 2
        else:
            rest.append(arg)
    if len(rest) > 1:
        print_brief_error("Masukkan satu URL media untuk setiap sesi unduhan.")
        return 2
    try:
        url = rest[0] if rest else prompt_text("Tempel URL video › ").strip()
        if not url:
            print_info("Dibatalkan; URL belum diisi.")
            return 0
        info = inspect_media(url, youtube_only=youtube_only)
        print_info(f"Sumber: {info.title} · {info.extractor}")
        if info.duration_seconds is not None:
            print_info(f"Durasi: {info.duration_seconds} detik")

        print("\nPilih hasil:")
        print("  1  Video")
        print("  2  Audio MP3")
        if youtube_only:
            print("  3  Thumbnail YouTube")
        action_choice = prompt_text("Pilihan › ").strip()
        action_map = {"1": "video", "2": "audio"}
        if youtube_only:
            action_map["3"] = "thumbnail"
        action = action_map.get(action_choice)
        if not action:
            print_info("Dibatalkan; pilihan tidak valid.")
            return 0

        quality: int | None = None
        if action == "video":
            if info.available_heights:
                print_info("Resolusi tersedia: " + ", ".join(f"{height}p" for height in info.available_heights))
            quality_text = prompt_text("Batas resolusi, kosong = kualitas terbaik › ").strip().lower()
            if quality_text:
                quality_text = quality_text.removesuffix("p")
                quality = int(quality_text)

        category = {"video": "media", "audio": "audio", "thumbnail": "thumbnails"}[action]
        output_name = prompt_text(f"Nama file [{info.title}] › ").strip() or None
        default_dir = default_output_dir(category)
        location = prompt_text(f"Folder output [{default_dir}] › ").strip()
        output_dir = Path(location).expanduser() if location else default_dir
        with Spinner("Toolkit sedang memproses unduhan..."):
            result = download_media(
                url,
                action=action,
                output_dir=output_dir,
                output_name=output_name,
                quality=quality,
                youtube_only=youtube_only,
            )
    except KeyboardInterrupt:
        print_brief_error("Unduhan dibatalkan")
        return 130
    except (OSError, RuntimeError, ValueError, TypeError) as ex:
        print_brief_error(str(ex))
        return 2
    print_success(f"Selesai: {result.get('output') or result['output_dir']}")
    return 0


def print_help() -> None:
    print_info("Toolkit Media Downloader")
    print("  toolkit media [URL]          Downloader universal via yt-dlp")
    print("  toolkit media --yt [URL]     Mode YouTube + opsi thumbnail")
    print("  toolkit download --yt [URL]  Alias dari mode YouTube")
    print("URL dapat ditempel langsung atau dimasukkan setelah command dijalankan.")
    print("Pilih video/audio, kualitas, nama, dan folder setelah sumber terbaca.")
    print("Unduh hanya konten yang haknya kamu miliki atau diizinkan.")
