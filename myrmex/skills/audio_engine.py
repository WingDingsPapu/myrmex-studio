from __future__ import annotations

import math
import random
import re
import shutil
import struct
import os
import subprocess
import wave
from datetime import datetime, timezone
from pathlib import Path


def _slug(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return clean[:36] or "audio"


def synth_sfx(workspace_path: str, preset_name: str) -> tuple[bool, str]:
    preset = preset_name.strip().lower() or "chime"
    out_dir = Path(workspace_path) / ".agent_cache" / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_wav = out_dir / f"sfx_{_slug(preset)}.wav"

    sr = 22050
    dur = 0.55 if preset != "ambient" else 1.8
    total = int(sr * dur)
    samples = bytearray()
    rng = random.Random(1337)

    for i in range(total):
        t = i / sr
        env = max(0.0, 1.0 - (t / dur))
        if preset == "laser":
            freq = 1280.0 * math.exp(-t * 6.5) + 120.0
            val = math.sin(2.0 * math.pi * freq * t) * env
        elif preset == "boom":
            freq = 135.0 * math.exp(-t * 4.0) + 32.0
            val = (math.sin(2.0 * math.pi * freq * t) * 0.65 + (rng.random() * 2.0 - 1.0) * 0.35) * (env * env)
        elif preset == "step":
            env_s = math.exp(-t * 28.0)
            val = ((rng.random() * 2.0 - 1.0) * 0.7 + math.sin(2.0 * math.pi * 110.0 * t) * 0.3) * env_s
        elif preset == "click":
            env_c = math.exp(-t * 55.0)
            val = math.sin(2.0 * math.pi * 1650.0 * t) * env_c
        elif preset == "ambient":
            fade = min(1.0, t * 3.0) * min(1.0, (dur - t) * 3.0)
            val = (
                0.35 * math.sin(2.0 * math.pi * 146.8 * t)
                + 0.25 * math.sin(2.0 * math.pi * 220.0 * t)
                + 0.18 * math.sin(2.0 * math.pi * 293.6 * t + math.sin(t * 2.5))
            ) * fade
        else:
            preset = "chime"
            val = (
                0.55 * math.sin(2.0 * math.pi * 523.25 * t)
                + 0.35 * math.sin(2.0 * math.pi * 659.25 * t)
                + 0.25 * math.sin(2.0 * math.pi * 783.99 * t)
            ) * (env * env)

        clipped = max(-0.98, min(0.98, val))
        samples.extend(struct.pack("<h", int(clipped * 32767)))

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(samples))

    return True, f"SFX procedural '{preset}' generado -> .agent_cache/audio/{out_wav.name} ({dur:.2f}s, 0 tokens)."


def synthesize_tts(workspace_path: str, text: str) -> tuple[bool, str]:
    clean = text.strip()
    if not clean:
        return False, "Uso: /audio tts <texto a locutar>"
    out_dir = Path(workspace_path) / ".agent_cache" / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%H%M%S")

    edge_bin = shutil.which("edge-tts")
    if edge_bin:
        out_mp3 = out_dir / f"tts_{ts}_{_slug(clean[:20])}.mp3"
        res = subprocess.run(
            [edge_bin, "--voice", "es-PE-CamilaNeural", "--text", clean, "--write-media", str(out_mp3)],
            capture_output=True,
            text=True,
         creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0 and out_mp3.exists():
            return True, f"Locucion Edge-TTS -> .agent_cache/audio/{out_mp3.name} (0 tokens)."

    out_wav = out_dir / f"tts_{ts}_{_slug(clean[:20])}.wav"
    safe_ps = clean.replace("'", "''")
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{str(out_wav)}'); "
        f"$s.Speak('{safe_ps}'); "
        "$s.Dispose();"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
    if res.returncode == 0 and out_wav.exists():
        return True, f"Locucion local Windows SAPI -> .agent_cache/audio/{out_wav.name} (0 tokens)."
    return False, f"No se pudo sintetizar voz: {(res.stderr or 'instala edge-tts').strip()[:180]}"


def clean_audio_file(workspace_path: str, target_arg: str) -> tuple[bool, str]:
    src = Path(target_arg.strip().strip('"'))
    if not src.is_absolute():
        src = (Path(workspace_path) / src).resolve()
    if not src.exists():
        return False, f"Archivo de audio no encontrado: {src}"

    out_dir = Path(workspace_path) / ".agent_cache" / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_wav = out_dir / f"clean_{src.stem}.wav"

    df_bin = shutil.which("deepFilter")
    if df_bin:
        res = subprocess.run([df_bin, str(src), "-o", str(out_dir)], capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0:
            return True, f"Limpieza neural DeepFilterNet completada en .agent_cache/audio/ (0 tokens)."

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        res = subprocess.run(
            [ffmpeg, "-y", "-i", str(src), "-af", "highpass=f=85,lowpass=f=8500,afftdn=nf=-25", str(out_wav)],
            capture_output=True,
            text=True,
         creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0 and out_wav.exists():
            return True, f"Audio limpiado con FFmpeg -> .agent_cache/audio/{out_wav.name} (0 tokens)."
        return False, f"FFmpeg fallo limpiando audio: {(res.stderr or '')[-160:]}"
    return False, "Instala FFmpeg o DeepFilterNet en PATH para limpiar ruido de grabaciones."


def run_audio(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    if not trimmed:
        return False, "Uso: /audio sfx <chime|laser|boom|step|click|ambient> | /audio tts <texto> | /audio clean <archivo> | /audio list"
    parts = trimmed.split(None, 1)
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if sub == "list":
        out_dir = Path(workspace_path) / ".agent_cache" / "audio"
        files = sorted(out_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []
        if not files:
            return True, "No hay pistas en .agent_cache/audio."
        return True, f"Pistas de audio ({len(files)}): " + ", ".join(f.name for f in files[:10])
    if sub == "sfx":
        return synth_sfx(workspace_path, rest or "chime")
    if sub == "tts":
        return synthesize_tts(workspace_path, rest)
    if sub == "clean":
        return clean_audio_file(workspace_path, rest)
    return False, "Subcomando audio invalido. Usa: sfx, tts, clean o list."