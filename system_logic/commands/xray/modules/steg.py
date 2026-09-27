from __future__ import annotations

import contextlib
import io
from pathlib import Path
from typing import Any


MAX_LSB_PIXELS = 200_000


def run(subcommand: str, args: list[str], cfg: dict[str, Any], opts: dict[str, Any]) -> dict[str, Any]:
    handlers = {
        "detect": _detect,
        "extract": _extract,
        "embed": _embed,
        "meta": _meta,
    }
    fn = handlers.get(subcommand)
    if fn is None:
        return _error("Subcommand steg tidak dikenal", f"Subcommand tidak dikenal: steg {subcommand}")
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


def _path_arg(args: list[str], usage: str) -> tuple[Path | None, dict[str, Any] | None]:
    if not args:
        return None, _error("File belum diisi", usage)
    path = Path(args[0]).expanduser()
    if not path.exists():
        return None, _error("File tidak ditemukan", f"File tidak ditemukan: {path}")
    if not path.is_file():
        return None, _error("File tidak valid", f"Target bukan regular file: {path}")
    return path, None


def _detect(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    path, err = _path_arg(args, "Cara pakai: xray steg detect <file>")
    if err:
        return err
    assert path is not None
    warnings: list[str] = []
    findings: dict[str, Any] = {"path": str(path)}

    try:
        from PIL import Image
    except Exception as ex:
        return _warn(
            "Deteksi Steg",
            "LSB detection tidak bisa berjalan karena Pillow tidak tersedia.",
            findings,
            [f"Dependensi Pillow tidak tersedia: {ex}"],
        )

    try:
        with Image.open(path) as img:
            findings.update(_image_basic_info(img))
            findings["lsb_analysis"] = _lsb_analysis(img)
    except Exception as ex:
        return _error("Gagal membaca image", f"Gagal membaca image: {ex}")

    reveal_result = _safe_reveal(path)
    findings["stegano_reveal_probe"] = reveal_result
    if reveal_result.get("message_found"):
        warnings.append("stegano.lsb.reveal menemukan payload teks. Perlakukan sebagai temuan potensial.")

    return _warn(
        "Deteksi Steg",
        "Deteksi v1 memakai statistik LSB ringan dan probe stegano tanpa mengubah file.",
        findings,
        warnings,
    )


def _extract(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    path, err = _path_arg(args, "Cara pakai: xray steg extract <file>")
    if err:
        return err
    assert path is not None
    warnings: list[str] = []
    result = _safe_reveal(path)
    if result.get("status") == "dependency_missing":
        warnings.append(str(result.get("error")))
    elif not result.get("message_found"):
        warnings.append("Tidak ada pesan LSB teks yang berhasil diekstrak dengan stegano.")
    return _warn(
        "Ekstraksi Steg",
        "Ekstraksi mencoba membaca payload LSB teks secara aman tanpa mengubah file.",
        {"path": str(path), "extract": result},
        warnings,
    )


def _embed(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if len(args) < 2:
        return _error("Argumen embed belum lengkap", "Cara pakai: xray steg embed <file> <message> [--output path]")
    source = Path(args[0]).expanduser()
    if not source.exists() or not source.is_file():
        return _error("Image sumber tidak valid", f"Image sumber tidak valid: {source}")
    output, message_parts, option_warnings = _parse_embed_args(source, args[1:])
    message = " ".join(message_parts).strip()
    if not message:
        return _error("Pesan belum diisi", "Pesan embed kosong.")
    if output.resolve() == source.resolve():
        return _error("Output tidak aman", "XRAY tidak akan overwrite image sumber.")
    if output.exists():
        return _error("Output sudah ada", f"Output sudah ada, pilih path lain: {output}")

    try:
        from stegano import lsb  # type: ignore[import-untyped]
    except Exception as ex:
        return _warn(
            "Embed Steg",
            "Embed tidak bisa berjalan karena dependency stegano tidak tersedia.",
            {"source": str(source), "output": str(output)},
            [f"Dependensi stegano tidak tersedia: {ex}"],
        )

    try:
        hidden = lsb.hide(str(source), message)
        output.parent.mkdir(parents=True, exist_ok=True)
        hidden.save(str(output))
    except Exception as ex:
        return _error("Embed gagal", f"Gagal embed pesan: {ex}")

    warnings = option_warnings
    if output.suffix.lower() not in (".png", ".bmp"):
        warnings.append("Format lossless seperti PNG/BMP lebih aman untuk LSB steganography.")
    return _warn(
        "Embed Steg",
        "Pesan berhasil disisipkan ke file output baru; file sumber tidak diubah.",
        {
            "source": str(source),
            "output": str(output),
            "message_length": len(message),
        },
        warnings,
    )


def _meta(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    path, err = _path_arg(args, "Cara pakai: xray steg meta <file>")
    if err:
        return err
    assert path is not None
    warnings: list[str] = []
    findings: dict[str, Any] = {"path": str(path), "size_bytes": path.stat().st_size}

    try:
        from PIL import Image
    except Exception as ex:
        return _warn(
            "Metadata Steg",
            "Metadata image terbatas karena Pillow tidak tersedia.",
            findings,
            [f"Dependensi Pillow tidak tersedia: {ex}"],
        )

    try:
        with Image.open(path) as img:
            findings.update(_image_basic_info(img))
            pil_info = {str(k): str(v) for k, v in img.info.items() if str(k).lower() not in ("icc_profile",)}
            if pil_info:
                findings["pil_info"] = pil_info
    except Exception as ex:
        return _error("Gagal membaca image", f"Gagal membaca image: {ex}")

    exif_data, exif_warning = _read_exif(path)
    if exif_data:
        findings["exif"] = exif_data
    if exif_warning:
        warnings.append(exif_warning)

    return _warn(
        "Metadata Steg",
        "Metadata image dibaca secara static tanpa mengubah file.",
        findings,
        warnings,
    )


def _parse_embed_args(source: Path, args: list[str]) -> tuple[Path, list[str], list[str]]:
    output: Path | None = None
    message_parts: list[str] = []
    warnings: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--output" and i + 1 < len(args):
            output = Path(args[i + 1]).expanduser()
            i += 2
            continue
        if arg.startswith("--output="):
            output = Path(arg.split("=", 1)[1]).expanduser()
            i += 1
            continue
        if arg.startswith("--"):
            warnings.append(f"Opsi embed tidak dikenal dan diabaikan: {arg}")
            i += 1
            continue
        message_parts.append(arg)
        i += 1
    if output is None:
        output = source.with_name(f"{source.stem}.xray-steg.png")
    return output, message_parts, warnings


def _image_basic_info(img: Any) -> dict[str, Any]:
    return {
        "format": img.format,
        "mode": img.mode,
        "width": img.size[0],
        "height": img.size[1],
        "frames": getattr(img, "n_frames", 1),
    }


def _lsb_analysis(img: Any) -> dict[str, Any]:
    try:
        sample = img.convert("RGB")
    except Exception as ex:
        return {
            "pixels_sampled": 0,
            "error": f"Gagal mengonversi image ke RGB: {ex}",
            "heuristic_suspicion": "tidak dapat dianalisis",
        }
    width, height = sample.size
    max_pixels = min(width * height, MAX_LSB_PIXELS)
    ones = [0, 0, 0]
    total = 0

    try:
        data = sample.getdata()
        for idx, pixel in enumerate(data):
            if idx >= max_pixels:
                break
            if not isinstance(pixel, (tuple, list)) or len(pixel) < 3:
                continue
            for channel in range(3):
                ones[channel] += pixel[channel] & 1
            total += 1
    except Exception as ex:
        return {
            "pixels_sampled": total,
            "error": f"Gagal membaca pixel data: {ex}",
            "heuristic_suspicion": "tidak dapat dianalisis",
        }

    channel_totals = max(total, 1)
    ratios = {
        "red": round(ones[0] / channel_totals, 4),
        "green": round(ones[1] / channel_totals, 4),
        "blue": round(ones[2] / channel_totals, 4),
    }
    avg_distance = sum(abs(v - 0.5) for v in ratios.values()) / 3
    suspicion = "rendah"
    if avg_distance < 0.015 and total >= 10_000:
        suspicion = "sedang"
    if avg_distance < 0.006 and total >= 50_000:
        suspicion = "sedang-tinggi"

    return {
        "pixels_sampled": total,
        "channel_lsb_one_ratio": ratios,
        "average_distance_from_half": round(avg_distance, 5),
        "heuristic_suspicion": suspicion,
        "note": "Statistik LSB adalah petunjuk, bukan bukti pasti.",
    }


def _safe_reveal(path: Path) -> dict[str, Any]:
    try:
        from stegano import lsb
    except Exception as ex:
        return {"status": "dependency_missing", "message_found": False, "error": f"Dependensi stegano tidak tersedia: {ex}"}
    try:
        message = lsb.reveal(str(path))
    except Exception as ex:
        return {"status": "ok", "message_found": False, "note": f"Tidak terdeteksi LSB payload / error stegano: {ex}"}
    if message:
        return {
            "status": "ok",
            "message_found": True,
            "message_length": len(message),
            "message_preview": message[:500],
        }
    return {"status": "ok", "message_found": False}


def _read_exif(path: Path) -> tuple[dict[str, str], str | None]:
    try:
        import exifread
    except Exception as ex:
        return {}, f"Dependensi exifread tidak tersedia; detail EXIF dilewati: {ex}"
    try:
        with path.open("rb") as f:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                tags = exifread.process_file(f, details=False)
    except Exception as ex:
        return {}, None  # Gambar tanpa EXIF atau error parsing ringan tidak perlu membuat crash atau warning palsu

    if not tags:
        return {}, None

    result: dict[str, str] = {}
    for key, value in tags.items():
        if key in ("JPEGThumbnail", "TIFFThumbnail", "Filename", "EXIF MakerNote"):
            continue
        try:
            result[str(key)] = str(value)
        except Exception:
            continue
        if len(result) >= 80:
            result["note"] = "EXIF dipotong pada 80 tag."
            break
    return result, None
