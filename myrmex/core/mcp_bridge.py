from __future__ import annotations

import json
import os
import shlex
import subprocess
from pathlib import Path

from myrmex.core.paths import APP_ROOT, get_profile_mcp_path

ROOT = APP_ROOT
MCP_CONFIG: Path | None = None


def _mcp_cfg_path() -> Path:
    return Path(MCP_CONFIG) if MCP_CONFIG is not None else get_profile_mcp_path()
NO_WIN = 0x08000000 if os.name == "nt" else 0


def ensure_mcp_config() -> dict:
    _mcp_cfg_path().parent.mkdir(parents=True, exist_ok=True)
    if not _mcp_cfg_path().exists():
        default_cfg = {
            "servers": {
                "filesystem-local": {
                    "command": "npx",
                    "args": ["-y", "@modelcontextprotocol/server-filesystem", str(Path.home() / "Projects")],
                    "enabled": False,
                    "description": "Acceso MCP estandar al sistema de archivos",
                },
                "playwright-mcp": {
                    "command": "npx",
                    "args": ["-y", "@playwright/mcp@latest"],
                    "enabled": False,
                    "description": "Automatizacion y auditoria de navegador MCP",
                },
            }
        }
        _mcp_cfg_path().write_text(json.dumps(default_cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        return default_cfg
    try:
        data = json.loads(_mcp_cfg_path().read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("servers"), dict):
            return data
    except Exception:
        pass
    return {"servers": {}}


def save_mcp_config(cfg: dict) -> None:
    _mcp_cfg_path().parent.mkdir(parents=True, exist_ok=True)
    _mcp_cfg_path().write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def list_mcp_servers() -> list[dict]:
    cfg = ensure_mcp_config()
    out: list[dict] = []
    for name, meta in (cfg.get("servers") or {}).items():
        if not isinstance(meta, dict):
            continue
        out.append(
            {
                "name": name,
                "command": str(meta.get("command") or ""),
                "args": list(meta.get("args") or []),
                "enabled": bool(meta.get("enabled", True)),
                "description": str(meta.get("description") or ""),
            }
        )
    return out


def add_mcp_server(name: str, command: str, args: list[str], description: str = "", enabled: bool = True) -> tuple[bool, str]:
    clean_name = "".join(ch for ch in (name or "").strip() if ch.isalnum() or ch in "-_").lower()
    if not clean_name or not (command or "").strip():
        return False, "Debes indicar un nombre valido y el comando del servidor MCP."
    cfg = ensure_mcp_config()
    cfg.setdefault("servers", {})[clean_name] = {
        "command": command.strip(),
        "args": [str(a) for a in args if str(a).strip()],
        "enabled": bool(enabled),
        "description": (description or "").strip(),
    }
    save_mcp_config(cfg)
    return True, f"Servidor MCP '{clean_name}' guardado en runtime/mcp_servers.json."


def _rpc_exchange(command: str, args: list[str], messages: list[dict], timeout_sec: int = 12) -> tuple[bool, list[dict], str]:
    cmd = [command] + list(args)
    if os.name == "nt" and command.lower() in {"npx", "npm", "uvx"}:
        cmd = ["cmd.exe", "/c"] + cmd
    payload = "\n".join(json.dumps(m, ensure_ascii=False) for m in messages) + "\n"
    try:
        res = subprocess.run(
            cmd,
            input=payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout_sec,
            creationflags=NO_WIN,
        )
    except subprocess.TimeoutExpired:
        return False, [], f"Timeout ({timeout_sec}s) esperando respuesta del servidor MCP."
    except FileNotFoundError:
        return False, [], f"Binario no encontrado: {command}"
    except Exception as exc:
        return False, [], str(exc)

    parsed: list[dict] = []
    for line in (res.stdout or "").splitlines():
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                obj = json.loads(s)
                if isinstance(obj, dict):
                    parsed.append(obj)
            except Exception:
                pass
    if parsed:
        return True, parsed, ""
    err = (res.stderr or res.stdout or f"rc={res.returncode}").strip()[:320]
    return False, [], err


def probe_mcp_server(name: str) -> tuple[bool, str]:
    cfg = ensure_mcp_config()
    meta = (cfg.get("servers") or {}).get(name)
    if not isinstance(meta, dict):
        return False, f"Servidor MCP '{name}' no registrado."
    msgs = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "MyrmexStudio", "version": "8.0.0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    ]
    ok, responses, err = _rpc_exchange(str(meta.get("command", "")), list(meta.get("args") or []), msgs, timeout_sec=14)
    if not ok:
        return False, f"MCP '{name}' fallo: {err}"
    tools: list[str] = []
    for r in responses:
        if r.get("id") == 2 and isinstance(r.get("result"), dict):
            for t in r["result"].get("tools") or []:
                if isinstance(t, dict) and t.get("name"):
                    tools.append(str(t["name"]))
    if tools:
        return True, f"MCP '{name}' activo ({len(tools)} herramientas): {', '.join(tools[:10])}"
    return True, f"MCP '{name}' respondio handshake JSON-RPC correctamente."


def call_mcp_tool(server_name: str, tool_name: str, arguments: dict | None = None) -> tuple[bool, str]:
    cfg = ensure_mcp_config()
    meta = (cfg.get("servers") or {}).get(server_name)
    if not isinstance(meta, dict):
        return False, f"Servidor MCP '{server_name}' no existe."
    msgs = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "MyrmexStudio", "version": "8.0.0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments or {}},
        },
    ]
    ok, responses, err = _rpc_exchange(str(meta.get("command", "")), list(meta.get("args") or []), msgs, timeout_sec=20)
    if not ok:
        return False, f"Error invocando {server_name}.{tool_name}: {err}"
    for r in responses:
        if r.get("id") == 2:
            if "error" in r:
                return False, f"MCP error: {r['error']}"
            return True, json.dumps(r.get("result"), ensure_ascii=False)[:2500]
    return True, "Llamada MCP completada sin cuerpo de retorno."


def _load_registry(workspace_path: str) -> dict[str, dict]:
    merged: dict[str, dict] = {}
    global_cfg = _mcp_cfg_path()
    for p in (global_cfg, Path(workspace_path) / ".myrmex" / "mcp_servers.json"):
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for k, v in data.items():
                        if isinstance(v, dict) and v.get("command"):
                            merged[str(k)] = v
            except Exception:
                pass
    return merged


def _save_project_server(workspace_path: str, name: str, cmd_list: list[str]) -> None:
    p = Path(workspace_path) / ".myrmex" / "mcp_servers.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    current: dict[str, dict] = {}
    if p.exists():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                current = loaded
        except Exception:
            current = {}
    current[name] = {"command": cmd_list[0], "args": cmd_list[1:]}
    p.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")


def _mcp_stdio_rpc(server_cfg: dict, method: str, params: dict | None = None, timeout_sec: int = 20) -> tuple[bool, dict | str]:
    cmd = [str(server_cfg["command"])] + [str(a) for a in (server_cfg.get("args") or [])]
    init_req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "myrmex-cli", "version": "3.7"},
        },
    }
    init_notif = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
    call_req = {"jsonrpc": "2.0", "id": 2, "method": method, "params": params or {}}
    stdin_payload = (
        json.dumps(init_req) + "\n"
        + json.dumps(init_notif) + "\n"
        + json.dumps(call_req) + "\n"
    )
    try:
        proc = subprocess.run(
            cmd,
            input=stdin_payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout_sec,
         creationflags=(0x08000000 if os.name == 'nt' else 0))
    except Exception as exc:
        return False, f"Error lanzando servidor MCP: {exc}"

    for ln in (proc.stdout or "").splitlines():
        s = ln.strip()
        if not s.startswith("{"):
            continue
        try:
            msg = json.loads(s)
            if msg.get("id") == 2:
                if "error" in msg:
                    return False, str(msg["error"])
                return True, msg.get("result") or {}
        except Exception:
            continue
    err_tail = (proc.stderr or proc.stdout or "sin respuesta JSON-RPC")[:220]
    return False, err_tail


def run_mcp_cmd(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    reg = _load_registry(workspace_path)
    if not trimmed or trimmed.lower() == "list":
        if not reg:
            return True, "MCP Perezoso (0 tok en reposo): sin servidores registrados. Uso: /mcp add <nombre> <comando> | /mcp discover <nombre> | /mcp call <nombre> <tool> <json>"
        summary = " | ".join(f"{k}: {v['command']}" for k, v in reg.items())
        return True, f"Servidores MCP registrados ({len(reg)}, carga bajo demanda): {summary}"

    parts = trimmed.split(None, 2)
    sub = parts[0].lower()

    if sub == "add" and len(parts) >= 3:
        name = parts[1].strip().lower()
        cmd_parts = shlex.split(parts[2], posix=False)
        if not cmd_parts:
            return False, "Debes indicar el comando ejecutable del servidor MCP."
        _save_project_server(workspace_path, name, cmd_parts)
        return True, f"Servidor MCP '{name}' registrado en .myrmex/mcp_servers.json (0 tokens hasta invocacion)."

    if sub == "discover" and len(parts) >= 2:
        name = parts[1].strip().lower()
        if name not in reg:
            return False, f"Servidor MCP '{name}' no registrado."
        ok, res = _mcp_stdio_rpc(reg[name], "tools/list", {})
        if not ok:
            return False, f"MCP discover fallo en '{name}': {res}"
        tools = (res.get("tools") if isinstance(res, dict) else []) or []
        names = [str(t.get("name", "")) for t in tools[:15]]
        out_dir = Path(workspace_path) / ".agent_cache" / "mcp"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{name}_tools.json").write_text(json.dumps(tools, indent=2, ensure_ascii=False), encoding="utf-8")
        return True, f"MCP '{name}' expone {len(tools)} tools: {', '.join(names)} -> .agent_cache/mcp/{name}_tools.json"

    if sub == "call" and len(parts) >= 3:
        name = parts[1].strip().lower()
        if name not in reg:
            return False, f"Servidor MCP '{name}' no registrado."
        rest_parts = parts[2].split(None, 1)
        tool_name = rest_parts[0].strip()
        arg_json = rest_parts[1].strip() if len(rest_parts) > 1 else "{}"
        try:
            tool_args = json.loads(arg_json)
        except Exception as exc:
            return False, f"JSON invalido para argumentos MCP: {exc}"
        ok, res = _mcp_stdio_rpc(reg[name], "tools/call", {"name": tool_name, "arguments": tool_args})
        if not ok:
            return False, f"MCP call fallo: {res}"
        out_dir = Path(workspace_path) / ".agent_cache" / "mcp"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"last_{name}_{tool_name}.json"
        out_file.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        preview = json.dumps(res, ensure_ascii=False)[:180]
        return True, f"MCP {name}.{tool_name} OK -> .agent_cache/mcp/{out_file.name} | {preview}"

    return False, "Uso: /mcp list | /mcp add <nombre> <cmd> | /mcp discover <nombre> | /mcp call <nombre> <tool> <json>"
