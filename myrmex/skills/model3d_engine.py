from __future__ import annotations

import json
import math
import shutil
import struct
import os
import subprocess
import zlib
from pathlib import Path


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def _write_rgb_png(path: Path, width: int, height: int, rgb_bytes: bytes) -> None:
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        start = y * stride
        raw.extend(rgb_bytes[start : start + stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(data)


def _hash2d(ix: int, iy: int, seed: int) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _tile_noise(u: float, v: float, period: int, seed: int) -> float:
    x = u * period
    y = v * period
    x0 = int(math.floor(x)) % period
    y0 = int(math.floor(y)) % period
    x1 = (x0 + 1) % period
    y1 = (y0 + 1) % period
    tx = x - math.floor(x)
    ty = y - math.floor(y)
    sx = tx * tx * (3.0 - 2.0 * tx)
    sy = ty * ty * (3.0 - 2.0 * ty)
    v00 = _hash2d(x0, y0, seed)
    v10 = _hash2d(x1, y0, seed)
    v01 = _hash2d(x0, y1, seed)
    v11 = _hash2d(x1, y1, seed)
    top = v00 + (v10 - v00) * sx
    bot = v01 + (v11 - v01) * sx
    return top + (bot - top) * sy


PBR_PRESETS = {
    "stone": {"base": (118, 122, 128), "var": 44, "rough": (150, 235), "seed": 11, "scale": 8, "streak": 1.0},
    "wood": {"base": (132, 86, 52), "var": 38, "rough": (130, 210), "seed": 23, "scale": 6, "streak": 3.5},
    "soil": {"base": (114, 72, 46), "var": 48, "rough": (185, 245), "seed": 37, "scale": 10, "streak": 1.0},
    "metal": {"base": (146, 158, 172), "var": 28, "rough": (45, 115), "seed": 53, "scale": 8, "streak": 2.0},
    "moss": {"base": (68, 124, 52), "var": 42, "rough": (175, 240), "seed": 71, "scale": 12, "streak": 1.0},
    "crystal": {"base": (64, 186, 232), "var": 55, "rough": (20, 85), "seed": 97, "scale": 6, "streak": 1.4},
}


def generate_pbr_pack(workspace_path: str, material_name: str) -> tuple[bool, str]:
    mat = material_name.strip().lower() or "stone"
    preset = PBR_PRESETS.get(mat, PBR_PRESETS["stone"])
    size = 128
    seed = int(preset["seed"])
    base_scale = int(preset["scale"])
    streak = float(preset["streak"])
    br, bg, bb = preset["base"]
    amp = int(preset["var"])
    rmin, rmax = preset["rough"]

    heights = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            u_s = (u * streak) % 1.0
            h1 = _tile_noise(u_s, v, base_scale, seed)
            h2 = _tile_noise(u_s, v, base_scale * 2, seed + 7)
            h3 = _tile_noise(u, v, base_scale * 4, seed + 19)
            heights[y * size + x] = h1 * 0.55 + h2 * 0.30 + h3 * 0.15

    albedo = bytearray(size * size * 3)
    normal = bytearray(size * size * 3)
    roughness = bytearray(size * size * 3)
    ao = bytearray(size * size * 3)

    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            idx = y * size + x
            h = heights[idx]
            delta = (h - 0.5) * 2.0 * amp

            out_i = idx * 3
            albedo[out_i] = max(0, min(255, int(br + delta)))
            albedo[out_i + 1] = max(0, min(255, int(bg + delta * 0.92)))
            albedo[out_i + 2] = max(0, min(255, int(bb + delta * 0.85)))

            dx = (heights[y * size + xp] - heights[y * size + xm]) * 3.8
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 3.8
            dz = 1.0
            inv = 1.0 / math.sqrt(dx * dx + dy * dy + dz * dz)
            normal[out_i] = max(0, min(255, int((-dx * inv * 0.5 + 0.5) * 255)))
            normal[out_i + 1] = max(0, min(255, int((-dy * inv * 0.5 + 0.5) * 255)))
            normal[out_i + 2] = max(0, min(255, int((dz * inv * 0.5 + 0.5) * 255)))

            r_val = max(0, min(255, int(rmin + (1.0 - h) * (rmax - rmin))))
            roughness[out_i] = r_val
            roughness[out_i + 1] = r_val
            roughness[out_i + 2] = r_val

            ao_val = max(0, min(255, int(90 + h * 165)))
            ao[out_i] = ao_val
            ao[out_i + 1] = ao_val
            ao[out_i + 2] = ao_val

    out_dir = Path(workspace_path) / ".agent_cache" / "3d" / f"pbr_{mat}"
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_rgb_png(out_dir / "albedo.png", size, size, bytes(albedo))
    _write_rgb_png(out_dir / "normal.png", size, size, bytes(normal))
    _write_rgb_png(out_dir / "roughness.png", size, size, bytes(roughness))
    _write_rgb_png(out_dir / "ao.png", size, size, bytes(ao))

    manifest = {
        "material": mat,
        "resolution": f"{size}x{size}",
        "seamless": True,
        "maps": {
            "albedo": "albedo.png",
            "normal": "normal.png",
            "roughness": "roughness.png",
            "ao": "ao.png",
        },
    }
    (out_dir / "material.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return True, f"Set PBR seamless '{mat}' (albedo/normal/roughness/ao) -> .agent_cache/3d/pbr_{mat}/ (0 tokens)."


def _export_obj_with_blender(obj_path: Path, out_path: Path) -> bool:
    blender = shutil.which("blender")
    if not blender:
        return False
    ext = out_path.suffix.lower()
    if ext == ".glb":
        export_stmt = f"bpy.ops.export_scene.gltf(filepath=r'{out_path}', export_format='GLB')"
    elif ext == ".fbx":
        export_stmt = f"bpy.ops.export_scene.fbx(filepath=r'{out_path}')"
    elif ext == ".stl":
        export_stmt = f"bpy.ops.wm.stl_export(filepath=r'{out_path}')"
    else:
        return False
    expr = (
        "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); "
        f"bpy.ops.wm.obj_import(filepath=r'{obj_path}'); {export_stmt}"
    )
    res = subprocess.run([blender, "--background", "--python-expr", expr], capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
    return res.returncode == 0 and out_path.exists()


def generate_procedural_mesh(workspace_path: str, shape_name: str) -> tuple[bool, str]:
    shape = shape_name.strip().lower() or "crystal"
    out_dir = Path(workspace_path) / ".agent_cache" / "3d"
    out_dir.mkdir(parents=True, exist_ok=True)
    obj_path = out_dir / f"{shape}.obj"

    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []

    if shape == "cube":
        verts = [
            (-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
            (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1),
        ]
        faces = [
            (1, 2, 3), (1, 3, 4), (5, 7, 6), (5, 8, 7),
            (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3),
            (3, 7, 8), (3, 8, 4), (4, 8, 5), (4, 5, 1),
        ]
    elif shape == "pyramid":
        verts = [(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1), (0, 2, 0)]
        faces = [(1, 2, 3), (1, 3, 4), (1, 5, 2), (2, 5, 3), (3, 5, 4), (4, 5, 1)]
    elif shape == "pillar":
        sides = 8
        for i in range(sides):
            ang = 2.0 * math.pi * i / sides
            verts.append((math.cos(ang), 0.0, math.sin(ang)))
        for i in range(sides):
            ang = 2.0 * math.pi * i / sides
            verts.append((math.cos(ang) * 0.9, 3.0, math.sin(ang) * 0.9))
        for i in range(sides):
            ni = (i + 1) % sides
            b0, b1 = i + 1, ni + 1
            t0, t1 = i + 1 + sides, ni + 1 + sides
            faces.append((b0, b1, t1))
            faces.append((b0, t1, t0))
    elif shape == "terrain":
        grid = 10
        for z in range(grid):
            for x in range(grid):
                h = 0.45 * math.sin(x * 0.7) * math.cos(z * 0.7) + 0.25 * _hash2d(x, z, 42)
                verts.append((x - grid * 0.5, h, z - grid * 0.5))
        for z in range(grid - 1):
            for x in range(grid - 1):
                i0 = z * grid + x + 1
                i1 = i0 + 1
                i2 = i0 + grid
                i3 = i2 + 1
                faces.append((i0, i1, i3))
                faces.append((i0, i3, i2))
    else:
        shape = "crystal"
        sides = 6
        verts.append((0.0, -1.2, 0.0))
        for i in range(sides):
            ang = 2.0 * math.pi * i / sides
            verts.append((math.cos(ang) * 0.65, 0.0, math.sin(ang) * 0.65))
        verts.append((0.0, 1.8, 0.0))
        top_idx = sides + 2
        for i in range(sides):
            ni = (i + 1) % sides
            c0, c1 = i + 2, ni + 2
            faces.append((1, c1, c0))
            faces.append((c0, c1, top_idx))

    lines = [f"o {shape}"]
    for vx, vy, vz in verts:
        lines.append(f"v {vx:.4f} {vy:.4f} {vz:.4f}")
    for vx, vy, vz in verts:
        lines.append(f"vt {(vx * 0.5 + 0.5):.4f} {(vz * 0.5 + 0.5):.4f}")
    for a, b, c in faces:
        lines.append(f"f {a}/{a} {b}/{b} {c}/{c}")
    obj_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    glb_path = out_dir / f"{shape}.glb"
    glb_ok = _export_obj_with_blender(obj_path, glb_path)
    extra = f" + Blender GLB ({glb_path.name})" if glb_ok else " (OBJ listo; instala Blender CLI para exportar GLB automatico)"
    return True, f"Malla 3D '{shape}' ({len(verts)} verts, {len(faces)} tris) -> .agent_cache/3d/{obj_path.name}{extra}"


def convert_mesh_file(workspace_path: str, arg_str: str) -> tuple[bool, str]:
    parts = arg_str.split()
    if len(parts) < 2:
        return False, "Uso: /3d convert <archivo.obj> <glb|fbx|stl>"
    src = Path(parts[0].strip('"'))
    if not src.is_absolute():
        src = (Path(workspace_path) / src).resolve()
    if not src.exists():
        return False, f"Malla no encontrada: {src}"
    ext = parts[1].lower().lstrip(".")
    if ext not in {"glb", "fbx", "stl"}:
        return False, "Formato destino soportado: glb, fbx o stl."
    if not shutil.which("blender"):
        return False, "Blender CLI no esta en PATH. Instala Blender para conversion headless."
    out_path = Path(workspace_path) / ".agent_cache" / "3d" / f"{src.stem}.{ext}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok = _export_obj_with_blender(src, out_path)
    if ok:
        return True, f"Convertido con Blender CLI -> .agent_cache/3d/{out_path.name} (0 tokens)."
    return False, f"Blender no pudo convertir {src.name} a .{ext}."


def run_3d(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    if not trimmed:
        return False, "Uso: /3d pbr <stone|wood|soil|metal|moss|crystal> | /3d mesh <crystal|cube|pyramid|pillar|terrain> | /3d convert <obj> <glb|fbx|stl> | /3d list"
    parts = trimmed.split(None, 1)
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if sub == "list":
        out_dir = Path(workspace_path) / ".agent_cache" / "3d"
        items = sorted(out_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []
        if not items:
            return True, "No hay assets 3D/PBR en .agent_cache/3d."
        return True, f"Assets 3D ({len(items)}): " + ", ".join(p.name for p in items[:10])
    if sub == "pbr":
        return generate_pbr_pack(workspace_path, rest or "stone")
    if sub == "mesh":
        return generate_procedural_mesh(workspace_path, rest or "crystal")
    if sub == "convert":
        return convert_mesh_file(workspace_path, rest)
    return False, "Subcomando 3D invalido. Usa: pbr, mesh, convert o list."