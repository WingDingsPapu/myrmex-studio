from __future__ import annotations

import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from myrmex.core.memory import AgentMemory
from myrmex.core.paths import get_profile_cli_env
from myrmex.core.proc_util import run_silent
from myrmex.core.secrets_vault import get_api_key

HTTPS = "https:" + chr(47) * 2
CLI_PROVIDER_IDS = {"agy", "claude", "codex", "ollama"}
_OLLAMA_CACHE: dict[str, object] = {"ts": 0.0, "ok": False, "detail": "Servicio Ollama apagado"}

PROVIDER_ACCOUNTS = [
    {
        "id": "gemini_api",
        "name": "Google Gemini (Nube Directa)",
        "kind": "api",
        "pro_models": ["gemini-flash", "gemini-hydrogen"],
        "login_hint": "Conecta tu API Key de Google AI Studio (aislada en este perfil).",
        "signup_url": f"{HTTPS}aistudio.google.com/apikey",
    },
    {
        "id": "anthropic_api",
        "name": "Anthropic Claude (Nube Directa)",
        "kind": "api",
        "pro_models": ["claude-opus", "claude-sonnet"],
        "login_hint": "Conecta tu API Key de Anthropic Claude (aislada en este perfil).",
        "signup_url": f"{HTTPS}console.anthropic.com/settings/keys",
    },
    {
        "id": "openai_api",
        "name": "OpenAI / GPT-Codex (Nube Directa)",
        "kind": "api",
        "pro_models": ["codex-5"],
        "login_hint": "Conecta tu API Key de OpenAI (aislada en este perfil).",
        "signup_url": f"{HTTPS}platform.openai.com/api-keys",
    },
    {
        "id": "groq",
        "name": "Groq LPU (Gratis Ultrarrapido)",
        "kind": "api",
        "pro_models": ["groq-llama"],
        "login_hint": "Inferencia gratuita de altisima velocidad con tu API Key.",
        "signup_url": f"{HTTPS}console.groq.com/keys",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter (DeepSeek R1 + Free)",
        "kind": "api",
        "pro_models": ["deepseek-r1", "openrouter-free"],
        "login_hint": "Modelos gratuitos y Pro unificados bajo una sola API Key.",
        "signup_url": f"{HTTPS}openrouter.ai/keys",
    },
    {
        "id": "cerebras",
        "name": "Cerebras Wafer (Gratis)",
        "kind": "api",
        "pro_models": ["cerebras-llama"],
        "login_hint": "Planificacion instantanea gratuita con API Key.",
        "signup_url": f"{HTTPS}cloud.cerebras.ai/",
    },
    {
        "id": "mistral",
        "name": "Mistral / Codestral (Gratis)",
        "kind": "api",
        "pro_models": ["mistral-devstral"],
        "login_hint": "Especialista en codigo Codestral con API Key.",
        "signup_url": f"{HTTPS}console.mistral.ai/api-keys/",
    },
    {
        "id": "ollama",
        "name": "Ollama Local (Offline 0 Tokens)",
        "kind": "cli",
        "pro_models": ["ollama-qwen"],
        "login_hint": "Opcional: 100% offline en tu GPU local. Vincula manualmente en este perfil.",
        "signup_url": f"{HTTPS}ollama.com/",
    },
    {
        "id": "agy",
        "name": "Antigravity / Gemini CLI (Opcional)",
        "kind": "cli",
        "pro_models": ["gemini-carbon", "gemini-neon"],
        "login_hint": "CLI local opcional. No se vincula automaticamente; activalo solo si deseas usarlo aqui.",
        "signup_url": f"{HTTPS}aistudio.google.com/",
    },
    {
        "id": "claude",
        "name": "Claude Code CLI (Opcional)",
        "kind": "cli",
        "pro_models": ["claude-opus", "claude-sonnet"],
        "login_hint": "CLI local opcional. Vinculalo manualmente en este perfil si lo tienes instalado.",
        "signup_url": f"{HTTPS}claude.ai/",
    },
    {
        "id": "codex",
        "name": "Codex CLI (Opcional)",
        "kind": "cli",
        "pro_models": ["codex-5"],
        "login_hint": "CLI local opcional. Vinculalo manualmente en este perfil si lo tienes instalado.",
        "signup_url": f"{HTTPS}chatgpt.com/",
    },
]


def get_linked_cli_providers(mem: AgentMemory | None = None) -> set[str]:
    m = mem or AgentMemory()
    raw = m.get_setting("linked_cli_providers", "")
    return {x.strip().lower() for x in raw.split(",") if x.strip().lower() in CLI_PROVIDER_IDS}


def link_cli_provider(provider: str, mem: AgentMemory | None = None) -> tuple[bool, str]:
    pid = (provider or "").strip().lower()
    if pid not in CLI_PROVIDER_IDS:
        return False, f"'{provider}' no es un proveedor CLI local."
    bin_path = shutil.which(pid)
    if not bin_path:
        return False, f"CLI '{pid}' no encontrado en el sistema. Instala '{pid}' o usa la conexion Nube Directa."
    m = mem or AgentMemory()
    linked = get_linked_cli_providers(m)
    linked.add(pid)
    m.set_setting("linked_cli_providers", ",".join(sorted(linked)))
    return True, f"CLI '{pid}' vinculado en el perfil activo."


def unlink_cli_provider(provider: str, mem: AgentMemory | None = None) -> tuple[bool, str]:
    pid = (provider or "").strip().lower()
    if pid not in CLI_PROVIDER_IDS:
        return False, f"'{provider}' no es un proveedor CLI local."
    m = mem or AgentMemory()
    linked = get_linked_cli_providers(m)
    if pid in linked:
        linked.discard(pid)
        m.set_setting("linked_cli_providers", ",".join(sorted(linked)))
        return True, f"CLI '{pid}' desvinculado del perfil activo."
    return False, f"CLI '{pid}' no estaba vinculado en este perfil."


def get_plan_tier(mem: AgentMemory | None = None) -> str:
    m = mem or AgentMemory()
    tier = m.get_setting("plan_tier", "free").strip().lower()
    return tier if tier in {"free", "pro", "ultra"} else "free"


def set_plan_tier(tier: str, mem: AgentMemory | None = None) -> tuple[bool, str]:
    clean = tier.strip().lower()
    if clean not in {"free", "pro", "ultra"}:
        return False, "Plan invalido. Usa: free, pro o ultra."
    m = mem or AgentMemory()
    m.set_setting("plan_tier", clean)
    labels = {
        "free": "Plan Free (Prioriza modelos gratuitos y locales a 0 coste)",
        "pro": "Plan Pro (Desbloquea y prioriza Claude Opus, Gemini Carbon Pro y Codex)",
        "ultra": "Plan Ultra / Max (Maxima potencia arquitectonica en todos los forrajeos)",
    }
    return True, labels[clean]


def detect_accounts_status(mem: AgentMemory | None = None) -> list[dict]:
    m = mem or AgentMemory()
    disabled_raw = m.get_setting("disabled_providers", "")
    disabled = {x.strip().lower() for x in disabled_raw.split(",") if x.strip()}
    linked_cli = get_linked_cli_providers(m)

    out: list[dict] = []
    for acc in PROVIDER_ACCOUNTS:
        pid = acc["id"]
        kind = acc["kind"]
        authenticated = False
        linked = False
        detail = ""

        if kind == "cli":
            bin_path = shutil.which(pid)
            linked = pid in linked_cli
            if not linked:
                authenticated = False
                if bin_path:
                    detail = "Detectado en tu PC, pero sin vincular en este perfil (pulsa Vincular CLI)"
                else:
                    detail = "Sin vincular (CLI opcional no instalado)"
            elif not bin_path:
                authenticated = False
                detail = f"Vinculado en perfil, pero binario '{pid}' no esta en PATH"
            elif pid == "ollama":
                now_ts = time.time()
                if now_ts - float(_OLLAMA_CACHE.get("ts", 0.0)) > 20.0:
                    try:
                        res = run_silent([bin_path, "list"], timeout=2)
                        models_cnt = max(0, len((res.stdout or "").splitlines()) - 1) if res.returncode == 0 else 0
                        ok_ol = res.returncode == 0
                        det_ol = f"Vinculado y activo offline ({models_cnt} modelos)" if ok_ol else "Vinculado, pero servicio Ollama apagado"
                    except Exception:
                        ok_ol = False
                        det_ol = "Vinculado, pero Ollama no respondio a tiempo"
                    _OLLAMA_CACHE.update({"ts": now_ts, "ok": ok_ol, "detail": det_ol})
                authenticated = bool(_OLLAMA_CACHE.get("ok", False))
                detail = str(_OLLAMA_CACHE.get("detail", "Servicio Ollama apagado"))
            else:
                authenticated = True
                detail = f"CLI '{pid}' vinculado manualmente en este perfil"
        else:
            key = get_api_key(pid)
            authenticated = bool(key)
            linked = authenticated
            if key:
                masked = key[:4] + "..." + key[-4:] if len(key) > 10 else "****"
                detail = f"API Key cifrada activa ({masked})"
            else:
                detail = "Sin configurar (pulsa Conectar Cuenta)"

        out.append(
            {
                "id": pid,
                "name": acc["name"],
                "kind": kind,
                "authenticated": authenticated,
                "linked": linked,
                "enabled": pid not in disabled,
                "detail": detail,
                "login_hint": acc["login_hint"],
                "signup_url": acc["signup_url"],
                "pro_models": acc["pro_models"],
            }
        )
    return out


def trigger_cli_login(provider: str, mem: AgentMemory | None = None) -> tuple[bool, str]:
    pid = (provider or "").strip().lower()
    if pid not in CLI_PROVIDER_IDS:
        return False, "Usa el boton Conectar Cuenta para guardar tu API Key cifrada."
    bin_path = shutil.which(pid)
    if not bin_path:
        return False, f"CLI '{pid}' no instalado. Usa la conexion Nube Directa o instala '{pid}' primero."

    link_cli_provider(pid, mem)

    cmd_map = {
        "claude": f'"{bin_path}" login',
        "codex": f'"{bin_path}" login',
        "agy": f'"{bin_path}" --version && echo CLI Antigravity vinculado en este perfil.',
        "ollama": f'"{bin_path}" list',
    }
    if os.name == "nt":
        subprocess.Popen(["cmd.exe", "/k", cmd_map[pid]], env=get_profile_cli_env(), creationflags=subprocess.CREATE_NEW_CONSOLE)
        return True, f"CLI '{pid}' vinculado en este perfil y ventana de inicio de sesion abierta."
    return True, f"CLI '{pid}' vinculado en este perfil."


def test_provider_connection(provider: str, mem: AgentMemory | None = None) -> tuple[bool, str]:
    pid = (provider or "").strip().lower()
    if pid in CLI_PROVIDER_IDS:
        if pid not in get_linked_cli_providers(mem):
            return False, f"CLI '{pid}' no esta vinculado en este perfil. Pulsa Vincular CLI primero."
        bin_path = shutil.which(pid)
        if not bin_path:
            return False, f"CLI '{pid}' no instalado en tu sistema."
        if pid == "ollama":
            try:
                res = run_silent([bin_path, "list"], timeout=4)
                return (res.returncode == 0), ("Ollama respondiendo." if res.returncode == 0 else "Inicia Ollama primero.")
            except Exception:
                return False, "Ollama no respondio a tiempo (inicia Ollama primero)."
        return True, f"CLI '{pid}' vinculado y disponible."

    key = get_api_key(pid)
    if not key:
        return False, f"Conecta primero tu API Key para '{pid}' en este perfil."

    try:
        if pid == "gemini_api":
            url = f"{HTTPS}generativelanguage.googleapis.com/v1beta/models?key={key}"
            req = urllib.request.Request(url, headers={"User-Agent": "MyrmexStudio/0.9"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    return True, "Conexion verificada con Google Gemini API."
        elif pid == "anthropic_api":
            url = f"{HTTPS}api.anthropic.com/v1/models"
            req = urllib.request.Request(
                url,
                headers={"x-api-key": key, "anthropic-version": "2023-06-01", "User-Agent": "MyrmexStudio/0.9"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    return True, "Conexion verificada con Anthropic Claude API."
        else:
            url_map = {
                "openai_api": f"{HTTPS}api.openai.com/v1/models",
                "groq": f"{HTTPS}api.groq.com/openai/v1/models",
                "openrouter": f"{HTTPS}openrouter.ai/api/v1/models",
                "cerebras": f"{HTTPS}api.cerebras.ai/v1/models",
                "mistral": f"{HTTPS}api.mistral.ai/v1/models",
            }
            if pid in url_map:
                req = urllib.request.Request(
                    url_map[pid],
                    headers={"Authorization": f"Bearer {key}", "User-Agent": "MyrmexStudio/0.9"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    if resp.status == 200:
                        return True, f"Conexion verificada con {pid.upper()}."
    except urllib.error.HTTPError as exc:
        return False, f"Error HTTP {exc.code}: credencial invalida o sin cuota."
    except Exception as exc:
        return False, f"Error de red: {exc}"
    return False, "Proveedor desconocido."
