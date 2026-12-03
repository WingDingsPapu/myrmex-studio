from __future__ import annotations

import hashlib
import math
import re
import shutil
import struct
import os
import subprocess
from collections import Counter
from pathlib import Path


def _resolve_target(workspace_path: str, target: str) -> Path:
    p = Path(target.strip().strip('"').strip("'"))
    if p.is_absolute():
        return p
    return (Path(workspace_path) / p).resolve()


def _shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    total = float(len(data))
    ent = 0.0
    for c in counts.values():
        p = c / total
        ent -= p * math.log2(p)
    return ent


def _parse_binary_structure(data: bytes) -> tuple[str, list[str]]:
    details: list[str] = []
    if data[:2] == b"MZ" and len(data) >= 64:
        pe_off = struct.unpack_from("<I", data, 0x3C)[0]
        if pe_off + 24 <= len(data) and data[pe_off : pe_off + 4] == b"PE\x00\x00":
            machine, num_sec = struct.unpack_from("<HH", data, pe_off + 4)
            opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
            arch_map = {0x14C: "x86 (32-bit)", 0x8664: "x64 (AMD64)", 0xAA64: "ARM64"}
            arch = arch_map.get(machine, f"0x{machine:04X}")
            details.append(f"Arquitectura PE: {arch} · Secciones: {num_sec}")
            sec_off = pe_off + 24 + opt_size
            sec_lines: list[str] = []
            for i in range(min(num_sec, 16)):
                off = sec_off + i * 40
                if off + 40 > len(data):
                    break
                name = data[off : off + 8].split(b"\x00", 1)[0].decode("ascii", errors="ignore") or f"sec{i}"
                vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", data, off + 8)
                sec_slice = data[rptr : rptr + min(rsize, 65536)] if rptr < len(data) else b""
                s_ent = _shannon_entropy(sec_slice)
                sec_lines.append(f"  - `{name}` VA=0x{vaddr:X} Raw={rsize:,}B Entropia={s_ent:.2f}")
            details.extend(sec_lines)
            return "PE/COFF (Windows)", details

    if data[:4] == b"\x7fELF" and len(data) >= 20:
        bits = "64-bit" if data[4] == 2 else "32-bit"
        endian = "Little-Endian" if data[5] == 1 else "Big-Endian"
        machine = struct.unpack_from("<H" if data[5] == 1 else ">H", data, 18)[0]
        arch_map = {3: "x86", 62: "x86_64", 40: "ARM", 183: "AArch64", 243: "RISC-V"}
        details.append(f"ELF {bits} {endian} · ISA: {arch_map.get(machine, hex(machine))}")
        return "ELF (Linux/Unix)", details

    if data[:4] == b"\x00asm" and len(data) >= 8:
        ver = struct.unpack_from("<I", data, 4)[0]
        sec_names = {
            0: "Custom", 1: "Type", 2: "Import", 3: "Function", 4: "Table",
            5: "Memory", 6: "Global", 7: "Export", 8: "Start", 9: "Element",
            10: "Code", 11: "Data", 12: "DataCount",
        }
        pos = 8
        found_secs: list[str] = []
        while pos < len(data) and len(found_secs) < 20:
            sid = data[pos]
            pos += 1
            size = 0
            shift = 0
            while pos < len(data):
                b = data[pos]
                pos += 1
                size |= (b & 0x7F) << shift
                if (b & 0x80) == 0:
                    break
                shift += 7
            found_secs.append(f"{sec_names.get(sid, str(sid))}({size}B)")
            pos += size
        details.append(f"WebAssembly v{ver} · Secciones: {', '.join(found_secs)}")
        return "WASM Binary", details

    return "Binario Generico", ["Cabecera raw sin firma PE/ELF/WASM conocida."]


def inspect_binary(workspace_path: str, target_arg: str) -> tuple[bool, str]:
    src = _resolve_target(workspace_path, target_arg)
    if not src.exists() or not src.is_file():
        return False, f"Binario no encontrado: {src}"

    data = src.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    ent = _shannon_entropy(data[:262144])
    fmt, details = _parse_binary_structure(data)
    pack_note = "Alta entropia (posible compresion/cifrado)" if ent >= 7.2 else "Entropia normal (codigo/datos legibles)"

    out_dir = Path(workspace_path) / ".agent_cache" / "re"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / f"re_{src.stem}.md"
    lines = [
        f"# Auditoria Binaria Offline: {src.name}",
        "",
        f"- **Formato:** {fmt}",
        f"- **Tamano:** {len(data):,} bytes",
        f"- **SHA-256:** `{sha}`",
        f"- **Entropia Shannon:** {ent:.3f} ({pack_note})",
        "",
        "## Estructura Detectada",
        "",
    ] + details
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True, f"RE {src.name}: {fmt} · {len(data):,}B · Ent={ent:.2f} -> .agent_cache/re/{report.name} (0 tokens)."


def extract_strings(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    parts = raw_args.split()
    if not parts:
        return False, "Uso: /re strings <binario> [min_len]"
    src = _resolve_target(workspace_path, parts[0])
    min_len = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 6
    if not src.exists():
        return False, f"Archivo no encontrado: {src}"

    data = src.read_bytes()[:4 * 1024 * 1024]
    pat_ascii = re.compile(rb"[\x20-\x7e]{" + str(max(4, min_len)).encode() + rb",}")
    found = [m.decode("ascii", errors="ignore") for m in pat_ascii.findall(data)]
    pat_u16 = re.compile(rb"(?:[\x20-\x7e]\x00){" + str(max(4, min_len)).encode() + rb",}")
    found_u16 = [m.decode("utf-16le", errors="ignore") for m in pat_u16.findall(data)]

    seen: set[str] = set()
    uniq: list[str] = []
    for s in found + found_u16:
        clean = s.strip()
        if clean and clean not in seen:
            seen.add(clean)
            uniq.append(clean)

    out_dir = Path(workspace_path) / ".agent_cache" / "re"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_txt = out_dir / f"strings_{src.stem}.txt"
    out_txt.write_text("\n".join(uniq[:2000]), encoding="utf-8")
    preview = " | ".join(x[:28] for x in uniq[:4])
    return True, f"{len(uniq)} strings extraidos -> .agent_cache/re/{out_txt.name}. Muestra: {preview}"


def dump_hex(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    parts = raw_args.split()
    if not parts:
        return False, "Uso: /re hexdump <binario> [offset] [bytes]"
    src = _resolve_target(workspace_path, parts[0])
    offset = int(parts[1], 0) if len(parts) >= 2 else 0
    length = min(4096, int(parts[2], 0)) if len(parts) >= 3 else 512
    if not src.exists():
        return False, f"Archivo no encontrado: {src}"

    with src.open("rb") as fh:
        fh.seek(max(0, offset))
        chunk = fh.read(length)

    rows: list[str] = []
    for i in range(0, len(chunk), 16):
        sub = chunk[i : i + 16]
        hex_part = " ".join(f"{b:02X}" for b in sub).ljust(47)
        asc_part = "".join(chr(b) if 32 <= b < 127 else "." for b in sub)
        rows.append(f"{offset + i:08X}  {hex_part}  |{asc_part}|")

    out_dir = Path(workspace_path) / ".agent_cache" / "re"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"hex_{src.stem}_{offset:X}.txt"
    out_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return True, f"Hexdump ({len(chunk)}B desde 0x{offset:X}) -> .agent_cache/re/{out_file.name} (0 tokens)."


def decompile_headless(workspace_path: str, target_arg: str) -> tuple[bool, str]:
    src = _resolve_target(workspace_path, target_arg)
    if not src.exists():
        return False, f"Binario no encontrado: {src}"

    out_dir = Path(workspace_path) / ".agent_cache" / "re"
    out_dir.mkdir(parents=True, exist_ok=True)

    rz = shutil.which("rizin") or shutil.which("radare2") or shutil.which("r2")
    if rz:
        res = subprocess.run([rz, "-q", "-c", "aaa; afl", str(src)], capture_output=True, text=True, timeout=90, creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0 and res.stdout.strip():
            out_f = out_dir / f"funcs_{src.stem}.txt"
            out_f.write_text(res.stdout, encoding="utf-8")
            n_lines = len(res.stdout.splitlines())
            return True, f"Rizin/r2 analizo {n_lines} funciones -> .agent_cache/re/{out_f.name} (0 tokens)."

    objdump = shutil.which("objdump") or shutil.which("llvm-objdump")
    if objdump:
        res = subprocess.run([objdump, "-d", "-h", str(src)], capture_output=True, text=True, timeout=60, creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0 and res.stdout.strip():
            out_f = out_dir / f"disasm_{src.stem}.asm"
            out_f.write_text(res.stdout[:200000], encoding="utf-8")
            return True, f"Desensamblado con {Path(objdump).name} -> .agent_cache/re/{out_f.name} (0 tokens)."

    ghidra = shutil.which("analyzeHeadless") or shutil.which("analyzeHeadless.bat")
    if ghidra:
        proj_dir = out_dir / "ghidra_proj"
        proj_dir.mkdir(parents=True, exist_ok=True)
        res = subprocess.run(
            [ghidra, str(proj_dir), f"myrmex_{src.stem}", "-import", str(src), "-overwrite"],
            capture_output=True,
            text=True,
            timeout=180,
         creationflags=(0x08000000 if os.name == 'nt' else 0))
        if res.returncode == 0:
            return True, f"Ghidra Headless importo y analizo {src.name} en .agent_cache/re/ghidra_proj/ (0 tokens)."

    ok_i, msg_i = inspect_binary(workspace_path, str(src))
    return ok_i, f"{msg_i} (Instala rizin, llvm-objdump o Ghidra en PATH para desensamblado completo)"


def run_re(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    if not trimmed:
        return False, "Uso: /re inspect <bin> | /re strings <bin> [len] | /re hexdump <bin> [off] [len] | /re decompile <bin> | /re list"
    parts = trimmed.split(None, 1)
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if sub == "list":
        out_dir = Path(workspace_path) / ".agent_cache" / "re"
        files = sorted(out_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []
        if not files:
            return True, "No hay reportes en .agent_cache/re."
        return True, f"Reportes RE ({len(files)}): " + ", ".join(f.name for f in files[:10])
    if sub == "inspect" and rest:
        return inspect_binary(workspace_path, rest)
    if sub == "strings" and rest:
        return extract_strings(workspace_path, rest)
    if sub == "hexdump" and rest:
        return dump_hex(workspace_path, rest)
    if sub == "decompile" and rest:
        return decompile_headless(workspace_path, rest)
    return False, "Subcomando RE invalido. Usa: inspect, strings, hexdump, decompile o list."