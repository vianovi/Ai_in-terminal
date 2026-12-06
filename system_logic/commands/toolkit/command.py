from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from system_logic.commands.toolkit import ui
from system_logic.commands.toolkit.downloader import download_file, _format_size, detect_filename_and_ext
from system_logic.commands.toolkit.inspector import inspect_url
from system_logic.commands.toolkit.speedtester import run_speedtest
from system_logic.commands.toolkit.documents import default_output_dir, download_category
from system_logic.commands.toolkit.engine_router import download_with_gallery_dl, select_engine
from system_logic.commands.toolkit.presentation import field, section
from system_logic.terminal.ansi import (
    print_brief_error,
    print_info,
    print_success,
    print_warn,
    prompt_text,
)


def handle(argv: list[str], cfg: dict[str, Any]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        ui.print_help()
        return 0 if argv else 2

    subcmd = argv[0].strip().lower()
    rest = argv[1:]

    if subcmd == "image":
        from system_logic.commands.toolkit.image_command import handle as handle_image

        return handle_image(rest, cfg)

    if subcmd == "download":
        if "--yt" in rest:
            from system_logic.commands.toolkit.youtube_command import handle as handle_youtube

            return handle_youtube(rest, cfg)
        return _handle_download(rest)

    if subcmd == "media":
        if "--yt" in rest:
            from system_logic.commands.toolkit.youtube_command import handle as handle_youtube

            return handle_youtube(rest, cfg)
        from system_logic.commands.toolkit.media_command import handle as handle_media

        return handle_media(rest, cfg)

    if subcmd == "inspect":
        return _handle_inspect(rest)

    if subcmd == "speedtest":
        return _handle_speedtest(rest)

    if subcmd in {"convert", "documents"}:
        from system_logic.commands.toolkit.documents_command import handle as handle_documents

        return handle_documents(rest, cfg)

    print_brief_error(f"Subcommand toolkit '{subcmd}' tidak dikenal.")
    ui.print_help()
    return 2


def _handle_download(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        ui.print_download_help()
        return 0 if (argv and argv[0] in ("-h", "--help", "help")) else 2

    args = [arg for arg in argv if arg not in ("-h", "--help")]
    if any(arg.startswith("-") for arg in args) or len(args) > 1:
        print_brief_error("Gunakan: toolkit download [URL]. Lokasi dan nama ditanyakan setelah URL diperiksa.")
        return 2
    try:
        url = args[0] if args else prompt_text("Tempel URL file atau media › ").strip()
        if not url:
            print_warn("Dibatalkan; URL belum diisi.")
            return 0

        engine = select_engine(url)
        if engine == "gallery-dl":
            return _handle_gallery_download(url)

        print_info("Memeriksa sumber dan informasi file...")
        metadata = inspect_url(url)
        if metadata.get("status") != "ok":
            print_brief_error(str(metadata.get("message") or "URL tidak dapat diperiksa."))
            return 2

        content_type = str(metadata.get("content_type") or "Tidak diketahui").split(";", 1)[0]
        content_length = metadata.get("content_length")
        guessed_name = detect_filename_and_ext(
            str(metadata.get("final_url") or url),
            {
                "Content-Type": content_type,
                "Content-Disposition": str(metadata.get("content_disposition") or ""),
            },
        )
        section("INFORMASI SUMBER")
        field("URL akhir", str(metadata.get("final_url") or url))
        field("Jenis file", content_type)
        field(
            "Ukuran",
            _format_size(content_length) if content_length is not None else "tidak diinformasikan server",
        )
        field("Nama sumber", guessed_name)

        if "text/html" in content_type.lower() or guessed_name == "downloaded_file":
            print_info("Terdeteksi halaman web/media. Memeriksa pilihan unduhan yang tersedia...")
            from system_logic.commands.toolkit.media_command import handle as handle_media

            return handle_media([url], {})

        confirm = prompt_text("File ini dapat diunduh. Lanjutkan? [Y/n] › ").strip().lower()
        if confirm in {"n", "no", "tidak", "q"}:
            print_warn("Unduhan dibatalkan.")
            return 0
        chosen_name = prompt_text(f"Nama file [{guessed_name}] › ").strip() or guessed_name
        chosen_name = Path(chosen_name).name
        if not Path(chosen_name).suffix and Path(guessed_name).suffix:
            chosen_name += Path(guessed_name).suffix
        category = download_category(guessed_name, content_type)
        default_dir = default_output_dir(category)
        chosen_dir = prompt_text(f"Folder tujuan [{default_dir}] › ").strip()
        output_dir = Path(chosen_dir).expanduser() if chosen_dir else default_dir
        output_path = output_dir / Path(chosen_name).name
        section("RINGKASAN UNDUHAN")
        field("File", output_path.name)
        field("Lokasi", str(output_path.parent))
        print()
    except KeyboardInterrupt:
        print_warn("Unduhan dibatalkan.")
        return 130
    except (OSError, RuntimeError, ValueError, TypeError) as ex:
        print_brief_error(str(ex))
        return 2

    res = download_file(url, out_path=str(output_path))
    if res["status"] == "ok":
        print_success("Unduhan selesai")
        field("Disimpan di", str(res.get("file_path") or res.get("message", "")))
        if "size_bytes" in res:
            field("Ukuran", _format_size(res["size_bytes"]))
        return 0
    elif res["status"] == "cancelled":
        print_warn(res["message"])
        return 130
    else:
        print_brief_error(res["message"])
        return 2


def _handle_gallery_download(url: str) -> int:
    default_dir = default_output_dir("downloads")
    section("SUMBER TERDETEKSI")
    field("Host", urlparse(url).hostname or "unknown")
    field("Engine", "gallery-dl · extractor khusus host")
    field("Nama file", "Mengikuti nama yang diberikan sumber")
    print_info("Host dikenali; melewati yt-dlp dan pemeriksaan halaman generik.")
    location = prompt_text(f"Folder tujuan [{default_dir}] › ").strip()
    output_dir = Path(location).expanduser() if location else default_dir
    section("RINGKASAN UNDUHAN")
    field("Engine", "gallery-dl")
    field("Folder", str(output_dir))
    print()
    result = download_with_gallery_dl(url, output_dir)
    if result["status"] == "ok":
        print_success("Unduhan selesai")
        field("Disimpan di", str(result["output_dir"]))
        return 0
    print_brief_error(str(result.get("message") or "Unduhan gagal."))
    return 2


def _handle_inspect(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        ui.print_inspect_help()
        return 0 if (argv and argv[0] in ("-h", "--help", "help")) else 2

    url: str | None = None
    for arg in argv:
        if arg in ("-h", "--help"):
            ui.print_inspect_help()
            return 0
        if not arg.startswith("-") and url is None:
            url = arg
            
    if not url:
        print_brief_error("URL tidak ditemukan.")
        return 2
    print_info(f"Memeriksa URL: {url}")
    res = inspect_url(url)

    if res["status"] != "ok":
        print_brief_error(res["message"])
        return 2

    section("HASIL INSPEKSI URL")
    field("URL asal", str(res["url"]))
    if res['redirected']:
        field("URL akhir", f"{res['final_url']} (dialihkan)")
    else:
        field("URL akhir", f"{res['final_url']} (tanpa pengalihan)")
    field("HTTP", f"{res['http_code']} ({res['http_reason']})")
    field("Jenis konten", str(res['content_type'] or 'Tidak diketahui'))
    field("Ukuran", _format_size(res['content_length']) if res['content_length'] else 'Tidak ditentukan server')

    ssl_info = res.get("ssl_info")
    if ssl_info:
        section("SERTIFIKAT SSL/TLS")
        if not ssl_info.get("valid"):
            print_warn(f"  Status : ERROR ({ssl_info.get('error')})")
        else:
            if ssl_info.get("is_expired"):
                print_warn("  Status : TIDAK VALID (EXPIRED)")
            else:
                print_success("Sertifikat valid · TLS OK")
            field("Protokol", str(ssl_info.get('version')))
            field("Cipher suite", str(ssl_info.get('cipher')))
            field("Domain", f"CN={ssl_info.get('subject_cn')}")
            if ssl_info.get("subject_org"):
                field("Organisasi", str(ssl_info.get('subject_org')))
            field("Penerbit", f"CN={ssl_info.get('issuer_cn')} ({ssl_info.get('issuer_org') or ''})")
            field("Berlaku mulai", str(ssl_info.get('not_before')))
            field("Berlaku sampai", str(ssl_info.get('not_after')))

            days = ssl_info.get("days_remaining")
            if days is not None:
                if ssl_info.get("is_expired"):
                    print_warn(f"  Kedaluwarsa {abs(days)} hari yang lalu")
                elif days < 30:
                    print_warn(f"  Masa berlaku tersisa {days} hari · segera kedaluwarsa")
                else:
                    field("Masa berlaku", f"{days} hari lagi")

            alt_names = ssl_info.get("alt_names")
            if alt_names:
                display_alts = ", ".join(alt_names[:5])
                if len(alt_names) > 5:
                    display_alts += f" (+{len(alt_names) - 5} lainnya)"
                field("Nama alternatif", display_alts)

    print("")
    return 0


def _handle_speedtest(argv: list[str]) -> int:
    if argv and argv[0] in ("-h", "--help", "help"):
        ui.print_speedtest_help()
        return 0

    res = run_speedtest(verbose_ui=True)
    return 0 if res["status"] == "ok" else 2
