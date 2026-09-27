from __future__ import annotations

import hashlib
import math
import mimetypes
import re
import shutil
from pathlib import Path
from typing import Any


CHUNK_SIZE = 1024 * 1024
MAX_STRING_BYTES = 5 * 1024 * 1024
MAX_ENTROPY_BYTES = 50 * 1024 * 1024


def run(subcommand: str, args: list[str], cfg: dict[str, Any], opts: dict[str, Any]) -> dict[str, Any]:
    handlers = {
        "analyze": _analyze,
        "hash": _hash,
        "strings": _strings,
        "entropy": _entropy,
    }
    fn = handlers.get(subcommand)
    if fn is None:
        return _error("Subcommand file tidak dikenal", f"Subcommand tidak dikenal: file {subcommand}")
    return fn(args, cfg)


def _error(title: str, message: str) -> dict[str, Any]:
    return {
        "status": "error",
        "title": title,
        "summary": message,
        "errors": [message],
        "findings": {},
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


def _hash(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    path, err = _path_arg(args, "Cara pakai: xray file hash <file>")
    if err:
        return err
    assert path is not None
    digest = _hash_file(path)
    return {
        "status": "ok",
        "title": "Hash File",
        "target": str(path),
        "summary": "Hash file dihitung secara streaming tanpa mengeksekusi file.",
        "findings": {
            "path": str(path),
            "size_bytes": path.stat().st_size,
            "md5": digest["md5"],
            "sha1": digest["sha1"],
            "sha256": digest["sha256"],
        },
    }


def _strings(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    path, err = _path_arg(args, "Cara pakai: xray file strings <file> [--min-len N] [--limit N]")
    if err:
        return err
    assert path is not None
    min_len, limit, warnings = _parse_strings_options(args[1:])
    strings, truncated = _extract_strings(path, min_len=min_len, limit=limit)
    if truncated:
        warnings.append(f"File dibaca sebagian untuk strings: maksimum {MAX_STRING_BYTES} bytes.")
    return {
        "status": "warn" if warnings else "ok",
        "title": "Strings File",
        "target": str(path),
        "summary": "String terbaca diekstrak langsung dari bytes file.",
        "findings": {
            "path": str(path),
            "size_bytes": path.stat().st_size,
            "min_length": min_len,
            "returned_count": len(strings),
            "limit": limit,
            "strings": strings,
        },
        "warnings": warnings,
    }


def _entropy(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    path, err = _path_arg(args, "Cara pakai: xray file entropy <file>")
    if err:
        return err
    assert path is not None
    entropy, total, truncated = _entropy_file(path)
    warnings = []
    if truncated:
        warnings.append(f"Entropy dihitung dari {total} bytes pertama untuk menjaga stabilitas.")
    pct = round((entropy / 8.0) * 100, 2)
    assessment = _entropy_assessment(entropy)
    visual_bar = _entropy_visual_bar(entropy)
    return {
        "status": "warn" if warnings else "ok",
        "title": "Entropy File",
        "target": str(path),
        "summary": f"Shannon entropy: {entropy:.2f} / 8.00 ({pct}%) [{assessment}]",
        "findings": {
            "path": str(path),
            "size_bytes": path.stat().st_size,
            "bytes_analyzed": total,
            "entropy": {
                "value": round(entropy, 4),
                "display": f"{entropy:.2f} / 8.00 ({pct}%)",
                "percentage": pct,
                "visual_bar": visual_bar,
                "assessment": assessment,
            },
        },
        "warnings": warnings,
    }


def _analyze(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    path, err = _path_arg(args, "Cara pakai: xray file analyze <file>")
    if err:
        return err
    assert path is not None
    warnings: list[str] = []
    stat = path.stat()
    digest = _hash_file(path, algorithms=("sha256",))
    type_info, type_warnings = _file_type(path)
    warnings.extend(type_warnings)
    entropy, analyzed, truncated_entropy = _entropy_file(path)
    if truncated_entropy:
        warnings.append(f"Entropy dihitung dari {analyzed} bytes pertama.")
    sample_strings, truncated_strings = _extract_strings(path, min_len=6, limit=20)
    if truncated_strings:
        warnings.append(f"Strings sample dibaca dari maksimum {MAX_STRING_BYTES} bytes pertama.")

    pct = round((entropy / 8.0) * 100, 2)
    assessment = _entropy_assessment(entropy)
    visual_bar = _entropy_visual_bar(entropy)

    findings = {
        "path": str(path),
        "name": path.name,
        "extension": path.suffix or "(none)",
        "size_bytes": stat.st_size,
        "sha256": digest["sha256"],
        "type": type_info,
        "entropy": {
            "value": round(entropy, 4),
            "display": f"{entropy:.2f} / 8.00 ({pct}%)",
            "percentage": pct,
            "visual_bar": visual_bar,
            "bytes_analyzed": analyzed,
            "assessment": assessment,
        },
        "strings_sample": sample_strings,
        "optional_tools": {
            "python_magic": _has_python_magic(),
            "binwalk": bool(shutil.which("binwalk")),
            "binwalk_note": "Hanya dideteksi; scan binwalk mendalam tidak berjalan default di XRAY v1.",
        },
    }

    return {
        "status": "warn" if warnings else "ok",
        "title": "Analisis File",
        "target": str(path),
        "summary": "Analisis statis file selesai tanpa mengeksekusi file.",
        "findings": findings,
        "warnings": warnings,
        "recommendations": [
            "Jangan jalankan file mencurigakan; lanjutkan analisis di sandbox jika perlu.",
        ],
    }


def _hash_file(path: Path, algorithms: tuple[str, ...] = ("md5", "sha1", "sha256")) -> dict[str, str]:
    hashers = {name: hashlib.new(name) for name in algorithms}
    with path.open("rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            for hasher in hashers.values():
                hasher.update(chunk)
    return {name: hasher.hexdigest() for name, hasher in hashers.items()}


def _file_type(path: Path) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    info: dict[str, Any] = {
        "extension_guess": mimetypes.guess_type(str(path))[0],
        "magic_bytes_guess": _magic_bytes_guess(path),
    }
    try:
        import magic

        info["libmagic"] = magic.from_file(str(path))
        info["mime"] = magic.from_file(str(path), mime=True)
    except Exception as ex:
        warnings.append(f"python-magic tidak tersedia/bermasalah; fallback magic bytes dipakai: {ex}")
    return info, warnings


def _has_python_magic() -> bool:
    try:
        import magic  # noqa: F401

        return True
    except Exception:
        return False


def _magic_bytes_guess(path: Path) -> str:
    signatures = [
        (b"\x89PNG\r\n\x1a\n", "image PNG"),
        (b"\xff\xd8\xff", "image JPEG"),
        (b"GIF87a", "image GIF"),
        (b"GIF89a", "image GIF"),
        (b"%PDF", "dokumen PDF"),
        (b"PK\x03\x04", "arsip ZIP / dokumen Office / JAR"),
        (b"\x7fELF", "executable/shared object ELF"),
        (b"MZ", "executable Windows PE"),
        (b"Rar!\x1a\x07", "arsip RAR"),
        (b"7z\xbc\xaf\x27\x1c", "arsip 7-Zip"),
    ]
    try:
        with path.open("rb") as f:
            head = f.read(16)
    except Exception:
        return "tidak diketahui"
    for sig, label in signatures:
        if head.startswith(sig):
            return label
    if not head:
        return "file kosong"
    if all(32 <= b <= 126 or b in (9, 10, 13) for b in head):
        return "mirip teks"
    return "tidak diketahui"


def _entropy_file(path: Path) -> tuple[float, int, bool]:
    counts = [0] * 256
    total = 0
    truncated = False
    with path.open("rb") as f:
        while total < MAX_ENTROPY_BYTES:
            want = min(CHUNK_SIZE, MAX_ENTROPY_BYTES - total)
            chunk = f.read(want)
            if not chunk:
                break
            total += len(chunk)
            for b in chunk:
                counts[b] += 1
        if f.read(1):
            truncated = True
    if total == 0:
        return 0.0, 0, False
    entropy = 0.0
    for count in counts:
        if not count:
            continue
        p = count / total
        entropy -= p * math.log2(p)
    return entropy, total, truncated


def _entropy_assessment(value: float) -> str:
    if value >= 7.5:
        return "Encrypted/Compressed/Packed"
    if value >= 6.5:
        return "High Randomness/Compressed"
    if value <= 1.0:
        return "Repetitive/Empty"
    return "Normal Text/Code"


def _entropy_visual_bar(value: float, length: int = 20) -> str:
    pct = min(1.0, max(0.0, value / 8.0))
    filled = int(round(pct * length))
    bar = "█" * filled + "░" * (length - filled)
    return f"[{bar}] {value:.2f} / 8.00 ({pct * 100:.1f}%)"


def _parse_strings_options(args: list[str]) -> tuple[int, int, list[str]]:
    min_len = 4
    limit = 80
    warnings: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        try:
            if arg == "--min-len" and i + 1 < len(args):
                min_len = max(3, min(80, int(args[i + 1])))
                i += 2
                continue
            if arg.startswith("--min-len="):
                min_len = max(3, min(80, int(arg.split("=", 1)[1])))
                i += 1
                continue
            if arg == "--limit" and i + 1 < len(args):
                limit = max(1, min(1000, int(args[i + 1])))
                i += 2
                continue
            if arg.startswith("--limit="):
                limit = max(1, min(1000, int(arg.split("=", 1)[1])))
                i += 1
                continue
        except ValueError:
            warnings.append(f"Opsi strings tidak valid dan diabaikan: {arg}")
            if arg in ("--min-len", "--limit") or arg.startswith("--"):
                i += 2 if "=" not in arg else 1
            else:
                i += 1
            continue
        warnings.append(f"Opsi strings tidak dikenal dan diabaikan: {arg}")
        i += 1
    return min_len, limit, warnings


def _extract_strings(path: Path, *, min_len: int, limit: int) -> tuple[list[str], bool]:
    size = path.stat().st_size
    read_size = min(size, MAX_STRING_BYTES)
    with path.open("rb") as f:
        data = f.read(read_size)
    pattern = rb"[\x09\x20-\x7e]{" + str(min_len).encode("ascii") + rb",}"
    found = []
    for match in re.finditer(pattern, data):
        text = match.group(0).decode("utf-8", errors="replace").strip()
        if text:
            found.append(text)
        if len(found) >= limit:
            break
    return found, size > read_size
