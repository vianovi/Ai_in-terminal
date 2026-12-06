"""Interactive image generation/editing through a separately configured 9Router."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from rich.console import Console

from system_logic.backends.api_image import (
    ImageClient, ImageError, ImageSettings, load_attachments, save_images,
    validate_capabilities, validate_output_name,
)
from system_logic.commands.toolkit.documents import default_output_dir
from system_logic.commands.toolkit.presentation import field, section
from system_logic.terminal.ansi import print_brief_error, print_info, print_success, print_warn, prompt_text


PRESERVE_PROMPT = (
    "Enhance the supplied reference image(s) conservatively. Preserve identity, facial features, "
    "geometry, composition, text, logos, and meaningful details. Do not invent missing details "
    "or change content. Improve clarity only where supported by the reference. User instruction: "
)


def print_help() -> None:
    print_info("Toolkit Image · gambar melalui API 9Router (bukan pemrosesan lokal)")
    section("CONTOH")
    field("Interaktif", "toolkit image")
    field("Satu gambar", 'toolkit image "foto lama.jpg"')
    field("Referensi", 'toolkit image "depan.png" "samping.webp"')
    field("Model/prompt", 'toolkit image "foto.jpg" --model "provider/model" --prompt "Pulihkan warna"')
    section("ALUR DAN BATASAN")
    field("1 · Sumber", "Path relatif dari direktori aktif. Tanpa gambar: buat gambar baru dari prompt.")
    field("2 · Mode", "Enhance setia atau edit kreatif. AI generatif tidak menjamin detail pixel-perfect atau ukuran upscale tertentu.")
    field("3 · Model", "Katalog 9Router; edit/multi-gambar hanya jika metadata model mendukungnya.")
    field("4 · Simpan", "Nama mengikuti sumber; nama/folder dapat diganti di dalam proses. Default ~/Pictures/ai-astnt_images. File lama tidak ditimpa.")
    field("Format", "PNG, JPG/JPEG, WebP statis; maksimal 8 gambar, 20 MiB/file, total 40 MiB. Hasil: b64_json/data URL, bukan URL unduhan eksternal.")
    field("Privasi", "Setelah memilih kirim, prompt dan isi gambar diunggah ke 9Router/provider. Dapat memakai kuota/biaya. File .env tidak dibaca.")
    section("KONFIGURASI 9ROUTER")
    print('  Di ~/.config/ai-term/config.json, tambahkan blok (gabungkan, jangan timpa konfigurasi lain):')
    print('  "image": {"base_url": "http://localhost:20128", "model": "",')
    print('            "api_key_env": "NINEROUTER_KEY", "timeout_seconds": 300}')
    field("Environment", "NINEROUTER_URL mengungguli base_url. Export NINEROUTER_KEY bila router memerlukan autentikasi; tidak perlu mengisi key pada command.")
    field("Endpoint", "GET /v1/models/image, GET /v1/models/info, POST /v1/images/generations. URL dapat berakhiran /v1; HTTPS wajib untuk router non-localhost.")
    field("Batal", "q pada menu atau Ctrl-C. Sesudah request terkirim, Ctrl-C tidak menjamin pembatalan di provider.")


def _parse(argv: list[str]) -> tuple[list[str], str, str]:
    paths: list[str] = []
    flags: dict[str, str] = {}
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--":
            paths.extend(argv[index + 1:])
            break
        name, sep, inline = arg.partition("=")
        if name in {"--model", "--prompt"}:
            if name in flags:
                raise ImageError("Opsi model/prompt hanya boleh ditulis sekali.")
            if not sep:
                index += 1
                if index >= len(argv) or argv[index].startswith("--"):
                    raise ImageError("Opsi model/prompt memerlukan nilai. Lihat toolkit image --help.")
                inline = argv[index]
            if not inline.strip():
                raise ImageError("Model/prompt tidak boleh kosong.")
            flags[name] = inline
        elif arg.startswith("-"):
            raise ImageError("Opsi tidak dikenal. Nama/folder hasil ditanyakan di dalam proses; lihat toolkit image --help.")
        else:
            paths.append(arg)
        index += 1
    return paths, flags.get("--model", ""), flags.get("--prompt", "")


def _safe(text: str) -> str:
    return "".join(c for c in text if c.isprintable())


def _choose(prompt: str, choices: set[str], default: str = "") -> str:
    while True:
        choice = prompt_text(prompt).strip().lower() or default
        if choice in choices or choice == "q":
            return choice
        print_warn("Pilihan belum sesuai; masukkan nomor yang tersedia atau q untuk batal.")


def handle(argv: list[str], cfg: dict[str, Any]) -> int:
    if any(arg in {"-h", "--help"} for arg in argv) or argv == ["help"]:
        print_help()
        return 0
    try:
        return _handle(argv, cfg)
    except (KeyboardInterrupt, EOFError):
        print_info("Dibatalkan. Jika request sudah terkirim, periksa 9Router: proses provider mungkin masih berjalan.")
        return 130
    except ImageError as exc:
        print_brief_error(str(exc))
        return 2
    except OSError:
        print_brief_error("File/folder tidak dapat diakses atau penyimpanan gagal. Periksa izin dan ruang disk.")
        return 2


def _handle(argv: list[str], cfg: dict[str, Any]) -> int:
    paths, requested_model, prompt = _parse(argv)
    settings = ImageSettings.from_config(cfg)
    print_info("Toolkit Image · sumber → mode → model → hasil")
    print_warn("Pemrosesan ONLINE: isi gambar dan prompt dikirim ke 9Router/provider setelah konfirmasi. Kuota/biaya provider dapat berlaku.")
    if not paths:
        print_info("Tambahkan satu path per input (boleh relatif). Enter tanpa gambar = buat gambar baru; q = batal.")
        while True:
            value = prompt_text("Gambar lokal (Enter = lanjut) › ").strip()
            if value == "q":
                return 0
            if not value:
                break
            paths.append(value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'" else value)
            if len(paths) == 8:
                break
    attachments = load_attachments(paths)
    section("1 · SUMBER")
    if attachments:
        for index, item in enumerate(attachments, 1):
            mime = item.data_url.partition(";")[0].removeprefix("data:")
            field(f"Gambar {index}", f"{_safe(item.path.name)} · {mime} · {item.width} × {item.height} px · {item.size / 1024:.0f} KiB")
        field("Lampiran", "Isi file sebagai data URL/base64; path lokal tidak dikirim sebagai teks. Metadata yang tertanam dalam file ikut terkirim.")
        section("2 · TUJUAN")
        field("1 · Enhance", "Perjelas/restorasi dengan instruksi mempertahankan wajah, tulisan, logo, dan komposisi.")
        field("2 · Kreatif", "Recolor, ubah gaya/latar, atau gabungkan referensi sesuai prompt.")
        print_warn("AI dapat menafsirkan ulang detail. Enhance bukan upscale deterministik/pixel-perfect.")
        mode = _choose("Mode [1] / q batal › ", {"1", "2"}, "1")
        if mode == "q":
            return 0
    else:
        field("Jenis", "Gambar baru dari prompt; tanpa lampiran")
        mode = "2"
    if not prompt:
        prompt = prompt_text("Jelaskan hasil yang diinginkan (Enter = batal) › ").strip()
    if not prompt:
        return 0
    if len(prompt) > 20_000:
        raise ImageError("Prompt terlalu panjang; maksimal 20.000 karakter.")
    client = ImageClient(settings)
    with Console().status("Membaca katalog model gambar 9Router (belum mengunggah gambar)…"):
        models = client.models()
    section("3 · MODEL 9ROUTER")
    for index, model in enumerate(models, 1):
        field(str(index), _safe(model["id"]))
    chosen = requested_model or settings.model
    if chosen and chosen not in {m["id"] for m in models}:
        raise ImageError("Model dari command/config tidak ada pada katalog gambar. Pilih ID yang tersedia di atas.")
    if not chosen:
        number = _choose("Pilih nomor model / q batal › ", {str(i) for i in range(1, len(models) + 1)})
        if number == "q":
            return 0
        chosen = models[int(number) - 1]["id"]
    with Console().status("Memeriksa kemampuan model…"):
        info = client.model_info(chosen)
    validate_capabilities(info, len(attachments))
    field("Terpilih", _safe(chosen))
    field("Kemampuan", _safe(", ".join(str(cap) for cap in info.get("capabilities", []) or [])) or "Generasi gambar; kemampuan edit tidak dinyatakan")

    section("4 · NAMA DAN LOKASI HASIL")
    default_name = attachments[0].path.stem if attachments else "image"
    default_name = default_name.encode("utf-8")[:140].decode("utf-8", errors="ignore").lstrip(".") or "image"
    name = prompt_text(f"Nama tanpa ekstensi (Enter = {_safe(default_name)}) › ").strip() or default_name
    validate_output_name(name)
    folder_default = default_output_dir("images")
    folder_text = prompt_text(f"Folder hasil (Enter = {folder_default}) › ").strip()
    folder = Path(folder_text or folder_default).expanduser().resolve()
    if folder.exists() and not folder.is_dir():
        raise ImageError("Lokasi hasil harus berupa folder.")
    section("5 · SEBELUM DIKIRIM")
    field("Mode", "Enhance setia (generatif)" if mode == "1" else "Edit kreatif" if attachments else "Generasi gambar")
    field("Prompt", _safe(prompt))
    field("Model", _safe(chosen))
    field("Upload", f"{len(attachments)} gambar · {sum(a.size for a in attachments) / 1024 / 1024:.2f} MiB + prompt")
    field("Nama", name + " (ekstensi mengikuti format hasil; nama bentrok diberi nomor)")
    field("Folder", str(folder))
    field("Proses", "9Router/provider, BUKAN lokal. Tidak ada retry otomatis. Sumber tidak diubah.")
    if _choose("1 Kirim dan proses · q Batal [q] › ", {"1"}, "q") == "q":
        print_info("Dibatalkan; gambar/prompt belum dikirim.")
        return 0
    folder.mkdir(parents=True, exist_ok=True)
    if not os.access(folder, os.W_OK):
        raise ImageError("Folder hasil tidak dapat ditulis; gambar belum dikirim.")
    full_prompt = PRESERVE_PROMPT + prompt if mode == "1" else prompt
    with Console().status("Provider sedang memproses gambar… durasi bergantung model; Ctrl-C untuk berhenti menunggu."):
        images = client.generate(info, full_prompt, attachments)
        saved = save_images(images, folder, name)
    print_success(f"Selesai · {len(saved)} gambar tersimpan")
    for path in saved:
        print(f"  {path}")
    print_info("Periksa kembali wajah, teks, dan detail penting pada hasil AI.")
    return 0
