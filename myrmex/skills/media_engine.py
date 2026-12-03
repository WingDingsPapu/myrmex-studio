from __future__ import annotations

import hashlib
import json
import shutil
import struct
import os
import subprocess
import wave
from pathlib import Path


def _resolve_file(workspace_path: str, target: str) -> Path:
    p = Path(target.strip().strip('"').strip("'"))
    if p.is_absolute():
        return p
    return (Path(workspace_path) / p).resolve()


def _parse_native_header(path: Path) -> str:
    data = path.read_bytes()[:64]
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return f"PNG {w}x{h}px"
    if data.startswith(b"BM") and len(data) >= 26:
        w, h = struct.unpack("<ii", data[18:26])
        return f"BMP {abs(w)}x{abs(h)}px"
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        try:
            with wave.open(str(path), "rb") as wf:
                dur = wf.getnframes() / float(wf.getframerate() or 1)
                return f"WAV {wf.getnchannels()}ch {wf.getframerate()}Hz {dur:.2f}s"
        except Exception:
            return "WAV"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    return path.suffix.upper().lstrip(".") or "BIN"


def forensic_inspect(workspace_path: str, target_arg: str) -> tuple[bool, str]:
    src = _resolve_file(workspace_path, target_arg)
    if not src.exists() or not src.is_file():
        return False, f"Archivo no encontrado: {src}"

    size_bytes = src.stat().st_size
    sha = hashlib.sha256(src.read_bytes()).hexdigest()[:16]
    fmt = _parse_native_header(src)
    extra = ""

    ffprobe = shutil.which("ffprobe")
    if ffprobe and src.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".ogg"}:
        res = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration,bit_rate", "-of", "json", str(src)],
            capture_output=True,
            text=True,
         creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0:
            try:
                info = json.loads(res.stdout).get("format") or {}
                dur = float(info.get("duration") or 0)
                if dur > 0:
                    extra = f" · ffprobe {dur:.1f}s"
            except Exception:
                pass

    out_dir = Path(workspace_path) / ".agent_cache" / "media"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / f"forense_{src.stem}.md"
    report.write_text(
        f"# Analisis Forense: {src.name}\n\n"
        f"- Formato detectado: {fmt}{extra}\n"
        f"- Tamano: {size_bytes:,} bytes\n"
        f"- SHA-256 (prefijo): {sha}\n"
        f"- Ruta: {src}\n",
        encoding="utf-8",
    )
    return True, f"Forense {src.name}: {fmt}{extra} · {size_bytes:,} B · sha256:{sha} -> .agent_cache/media/{report.name}"


def upscale_image(workspace_path: str, arg_str: str) -> tuple[bool, str]:
    parts = arg_str.split()
    if not parts:
        return False, "Uso: /media upscale <imagen> [2|4]"
    src = _resolve_file(workspace_path, parts[0])
    scale = int(parts[1]) if len(parts) >= 2 and parts[1] in {"2", "4"} else 2
    if not src.exists():
        return False, f"Imagen no encontrada: {src}"

    out_dir = Path(workspace_path) / ".agent_cache" / "media"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / f"{src.stem}_x{scale}.png"

    esrgan = shutil.which("realesrgan-ncnn-vulkan") or shutil.which("upscayl-bin")
    if esrgan:
        res = subprocess.run([esrgan, "-i", str(src), "-o", str(out_png), "-s", str(scale)], capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0 and out_png.exists():
            return True, f"Escalado GPU Real-ESRGAN x{scale} -> .agent_cache/media/{out_png.name} (0 tokens)."

    try:
        from PIL import Image

        with Image.open(src) as im:
            nw, nh = im.width * scale, im.height * scale
            resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
            resized.save(out_png)
        return True, f"Escalado Lanczos x{scale} ({nw}x{nh}) -> .agent_cache/media/{out_png.name} (0 tokens)."
    except Exception:
        return False, "Instala realesrgan-ncnn-vulkan (GPU) o Pillow (uv pip install pillow) para escalar imagenes."


def process_video(workspace_path: str, arg_str: str) -> tuple[bool, str]:
    parts = arg_str.split(None, 1)
    if len(parts) < 2:
        return False, "Uso: /media video <extract_audio|gif|subs> <archivo>"
    op = parts[0].lower()
    src = _resolve_file(workspace_path, parts[1])
    if not src.exists():
        return False, f"Video no encontrado: {src}"

    out_dir = Path(workspace_path) / ".agent_cache" / "media"
    out_dir.mkdir(parents=True, exist_ok=True)

    if op == "subs":
        whisper_bin = shutil.which("whisper") or shutil.which("faster-whisper")
        if not whisper_bin:
            return False, "Instala whisper o faster-whisper en PATH para subtitulado local offline."
        res = subprocess.run([whisper_bin, str(src), "--output_dir", str(out_dir), "--output_format", "srt"], capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0:
            return True, f"Subtitulos SRT generados en .agent_cache/media/ (0 tokens)."
        return False, f"Error generando subtitulos: {(res.stderr or '')[-160:]}"

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "FFmpeg no esta en PATH. Instala FFmpeg para procesar video/GIF/audio."

    if op == "extract_audio":
        out_mp3 = out_dir / f"{src.stem}.mp3"
        res = subprocess.run([ffmpeg, "-y", "-i", str(src), "-q:a", "2", "-map", "a", str(out_mp3)], capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0 and out_mp3.exists():
            return True, f"Audio extraido -> .agent_cache/media/{out_mp3.name} (0 tokens)."
    elif op == "gif":
        out_gif = out_dir / f"{src.stem}.gif"
        res = subprocess.run([ffmpeg, "-y", "-t", "5", "-i", str(src), "-vf", "fps=12,scale=480:-1:flags=lanczos", str(out_gif)], capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0 and out_gif.exists():
            return True, f"GIF generado -> .agent_cache/media/{out_gif.name} (0 tokens)."
    return False, f"Operacion '{op}' fallo o no es valida (usa extract_audio, gif o subs)."


def run_media(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    if not trimmed:
        return False, "Uso: /media info <archivo> | /media upscale <imagen> [2|4] | /media video <extract_audio|gif|subs> <video> | /media list"
    parts = trimmed.split(None, 1)
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if sub == "list":
        out_dir = Path(workspace_path) / ".agent_cache" / "media"
        files = sorted(out_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []
        if not files:
            return True, "No hay archivos en .agent_cache/media."
        return True, f"Archivos media ({len(files)}): " + ", ".join(f.name for f in files[:10])
    if sub == "info" and rest:
        return forensic_inspect(workspace_path, rest)
    if sub == "upscale" and rest:
        return upscale_image(workspace_path, rest)
    if sub == "video" and rest:
        return process_video(workspace_path, rest)
    return False, "Subcomando media invalido. Usa: info, upscale, video o list."