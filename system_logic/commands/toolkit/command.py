from __future__ import annotations

import sys
from typing import Any

from system_logic.commands.toolkit import ui
from system_logic.commands.toolkit.downloader import download_file, _format_size
from system_logic.commands.toolkit.inspector import inspect_url
from system_logic.commands.toolkit.speedtester import run_speedtest
from system_logic.terminal.ansi import print_brief_error, print_info, print_success, print_warn


def handle(argv: list[str], cfg: dict[str, Any]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        ui.print_help()
        return 0 if argv else 2

    subcmd = argv[0].strip().lower()
    rest = argv[1:]

    if subcmd == "download":
        if "--yt" in rest:
            from system_logic.commands.toolkit.media_command import handle as handle_media

            return handle_media(rest, cfg, youtube_only=True)
        return _handle_download(rest)

    if subcmd == "media":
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

    url: str | None = None
    out_path: str | None = None

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            ui.print_download_help()
            return 0
        if arg == "--out":
            if i + 1 >= len(argv):
                print_brief_error("Opsi --out membutuhkan jalur lokasi penyimpanan.")
                return 2
            out_path = argv[i + 1]
            i += 2
            continue
        if arg.startswith("--out="):
            out_path = arg.split("=", 1)[1].strip() or None
            i += 1
            continue
        
        if url is None and not arg.startswith("-"):
            url = arg
        
        i += 1

    if not url:
        print_brief_error("URL tidak ditemukan.")
        return 2

    print_info(f"Mengunduh dari: {url}")
    if out_path:
        print_info(f"Tujuan: {out_path}")

    res = download_file(url, out_path=out_path)
    if res["status"] == "ok":
        print_success(res["message"])
        if "size_bytes" in res:
            print_info(f"Ukuran total: {_format_size(res['size_bytes'])}")
        return 0
    elif res["status"] == "cancelled":
        print_warn(res["message"])
        return 130
    else:
        print_brief_error(res["message"])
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

    print("\n=== HASIL INSPEKSI URL ===")
    print(f"  URL Asli           : {res['url']}")
    if res['redirected']:
        print(f"  Final Redirect URL : {res['final_url']} (DIALIKAN)")
    else:
        print(f"  Final Redirect URL : {res['final_url']} (Tanpa pengalihan)")

    print(f"  HTTP Response Code : {res['http_code']} ({res['http_reason']})")
    print(f"  Content-Type       : {res['content_type'] or 'Tidak diketahui'}")
    print(f"  Content-Length     : {_format_size(res['content_length']) if res['content_length'] else 'Tidak ditentukan'}")

    ssl_info = res.get("ssl_info")
    if ssl_info:
        print("\n--- INFORMASI SERTIFIKAT SSL/TLS ---")
        if not ssl_info.get("valid"):
            print_warn(f"  Status Sertifikat : ERROR ({ssl_info.get('error')})")
        else:
            if ssl_info.get("is_expired"):
                print_warn("  Status Sertifikat : TIDAK VALID (EXPIRED)")
            else:
                print("  Status Sertifikat : VALID (TLS OK)")
            print(f"  Protokol TLS      : {ssl_info.get('version')}")
            print(f"  Cipher Suite      : {ssl_info.get('cipher')}")
            print(f"  Subjek (Domain)   : CN={ssl_info.get('subject_cn')}")
            if ssl_info.get("subject_org"):
                print(f"  Organisasi Subjek : {ssl_info.get('subject_org')}")
            print(f"  Penerbit (Issuer) : CN={ssl_info.get('issuer_cn')} ({ssl_info.get('issuer_org') or ''})")
            print(f"  Berlaku Mulai     : {ssl_info.get('not_before')}")
            print(f"  Berlaku Sampai    : {ssl_info.get('not_after')}")

            days = ssl_info.get("days_remaining")
            if days is not None:
                if ssl_info.get("is_expired"):
                    print_warn(f"  Masa Kadaluarsa   : EXPIRED ({abs(days)} hari yang lalu)")
                elif days < 30:
                    print_warn(f"  Sisa Masa Berlaku : {days} hari lagi (SEGERA KADALUARSA)")
                else:
                    print(f"  Sisa Masa Berlaku : {days} hari lagi")

            alt_names = ssl_info.get("alt_names")
            if alt_names:
                display_alts = ", ".join(alt_names[:5])
                if len(alt_names) > 5:
                    display_alts += f" (+{len(alt_names) - 5} lainnya)"
                print(f"  Subject Alt Names : {display_alts}")

    print("")
    return 0


def _handle_speedtest(argv: list[str]) -> int:
    if argv and argv[0] in ("-h", "--help", "help"):
        ui.print_speedtest_help()
        return 0

    res = run_speedtest(verbose_ui=True)
    return 0 if res["status"] == "ok" else 2
