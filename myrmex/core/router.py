from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from myrmex.core.api_file_applier import apply_structured_file_blocks
from myrmex.core.curiosity_engine import calibrate_prompts_from_elo
from myrmex.core.semantic_memory import recall_notes
from myrmex.core.surgical_patcher import apply_surgical_patches
from myrmex.core.auth_manager import get_plan_tier
from myrmex.core.context_compressor import (
    compress_prompt_payload,
    lookup_cached_response,
    record_tokens_saved,
    store_cached_response,
)
from myrmex.core.memory import AgentMemory
from myrmex.core.playbook import lookup_playbook_hints, record_model_outcome, rerank_models_by_elo
from myrmex.core.auth_manager import get_linked_cli_providers
from myrmex.core.paths import get_profile_cli_env
from myrmex.core.secrets_vault import get_api_key

from myrmex.core.paths import get_runtime_dir

RUNTIME_DIR = get_runtime_dir()
PROMPT_FILE = RUNTIME_DIR / "active_prompt.txt"
INTERRUPT_FLAG = RUNTIME_DIR / "INTERRUPT.flag"
NO_WIN = 0x08000000 if os.name == "nt" else 0
HTTPS = "https:" + chr(47) * 2
HTTP = "http:" + chr(47) * 2

MODEL_CATALOG = {
    "gemini-neon": {"provider": "agy", "label": "Gemini Neon", "api_model": "gemini-2.5-flash"},
    "gemini-flash": {"provider": "gemini_api", "label": "Gemini Flash API", "api_model": "gemini-2.5-flash"},
    "gemini-carbon": {"provider": "agy", "label": "Gemini Carbon", "api_model": "gemini-2.5-pro"},
    "gemini-hydrogen": {"provider": "gemini_api", "label": "Gemini Hydrogen", "api_model": "gemini-2.5-flash-lite"},
    "claude-opus": {"provider": "anthropic_api", "label": "Claude Opus", "api_model": "claude-opus-4-1"},
    "claude-sonnet": {"provider": "anthropic_api", "label": "Claude Sonnet", "api_model": "claude-sonnet-4-0"},
    "ollama-qwen": {"provider": "ollama", "label": "Ollama Qwen-7B", "api_model": "qwen2.5-coder:7b"},
    "codex-5": {"provider": "openai_api", "label": "OpenAI Codex", "api_model": "gpt-4.1"},
    "groq-llama": {"provider": "groq", "label": "Groq Llama-70B", "api_model": "llama-3.3-70b-versatile"},
    "deepseek-r1": {"provider": "openrouter", "label": "DeepSeek R1 Free", "api_model": "deepseek/deepseek-r1:free"},
    "qwen3-coder": {"provider": "openrouter", "label": "Qwen3 Coder Free", "api_model": "qwen/qwen3-coder:free"},
    "mistral-devstral": {"provider": "mistral", "label": "Mistral Codestral", "api_model": "codestral-latest"},
    "openrouter-free": {"provider": "openrouter", "label": "OpenRouter Free", "api_model": "openrouter/free"},
    "cerebras-llama": {"provider": "cerebras", "label": "Cerebras Llama-70B", "api_model": "meta-llama/llama-3.3-70b-instruct:free"},
}

HTTP_PROVIDERS = {"gemini_api", "anthropic_api", "openai_api", "groq", "openrouter", "cerebras", "mistral"}
CLI_PROVIDERS = ("agy", "claude", "codex", "ollama")
ALL_PROVIDERS = (
    "agy", "gemini_api", "anthropic_api", "openai_api", "groq",
    "openrouter", "cerebras", "mistral", "claude", "codex", "ollama",
)

OPENAI_COMPAT_URLS = {
    "openai_api": f"{HTTPS}api.openai.com/v1/chat/completions",
    "groq": f"{HTTPS}api.groq.com/openai/v1/chat/completions",
    "openrouter": f"{HTTPS}openrouter.ai/api/v1/chat/completions",
    "cerebras": f"{HTTPS}openrouter.ai/api/v1/chat/completions",
    "mistral": f"{HTTPS}api.mistral.ai/v1/chat/completions",
}

DEFAULT_API_MODELS = {
    "gemini_api": "gemini-2.5-flash",
    "anthropic_api": "claude-sonnet-4-0",
    "openai_api": "gpt-4.1",
    "groq": "llama-3.3-70b-versatile",
    "openrouter": "openrouter/free",
    "cerebras": "meta-llama/llama-3.3-70b-instruct:free",
    "mistral": "codestral-latest",
}

WEEKLY_LIMIT_SIGNATURES = (
    "weekly limit",
    "weekly quota",
    "weekly usage limit",
    "monthly limit",
    "billing hard limit",
    "credit balance is too low",
    "insufficient_quota",
    "exceeded your current quota",
    "plan limit reached for the week",
)

ROLLING_5H_SIGNATURES = (
    "rate limit",
    "rate_limit",
    "429",
    "too many requests",
    "5 hour",
    "5-hour",
    "try again in",
    "quota",
    "overloaded",
    "resource_exhausted",
)


ANSI_ESCAPE_RX = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\[\?25[lh]")


def _strip_ansi_codes(text: str) -> str:
    cleaned = ANSI_ESCAPE_RX.sub("", text or "")
    return "".join(ch for ch in cleaned if ch in "\n\r\t" or ord(ch) >= 32)


def classify_quota_error(text: str) -> str:
    low = (text or "").lower()
    if any(sig in low for sig in WEEKLY_LIMIT_SIGNATURES):
        return "WEEKLY_LIMIT"
    if any(sig in low for sig in ROLLING_5H_SIGNATURES):
        return "ROLLING_5H"
    return "NONE"


def _latest_workspace_mtime(workdir: str) -> float:
    root = Path(workdir)
    if not root.exists():
        return 0.0
    latest = 0.0
    skip = {".git", "node_modules", "target", ".agent_cache", "__pycache__"}
    try:
        checked = 0
        for p in root.rglob("*"):
            if any(part in skip for part in p.parts):
                continue
            if p.is_file():
                mt = p.stat().st_mtime
                if mt > latest:
                    latest = mt
                checked += 1
                if checked >= 200:
                    break
    except Exception:
        pass
    return latest




DOMAIN_PROVIDER_PREFS = {
    "PHYSICS_MATH": ("claude", "gemini_api", "agy", "openrouter", "groq"),
    "SHADERS_3D": ("gemini_api", "claude", "agy", "openrouter", "mistral"),
    "WORLD_GAMEPLAY": ("gemini_api", "openrouter", "mistral", "agy", "groq"),
    "AUDIO_CREATIVE": ("mistral", "groq", "gemini_api", "openrouter", "cerebras"),
    "INTEGRATION_QA": ("claude", "gemini_api", "ollama", "cerebras", "groq"),
    "TRAILER_PIPELINE": ("claude", "gemini_api", "agy", "groq", "openrouter"),
    "QA_VERIFY": ("ollama", "cerebras", "groq", "gemini_api", "mistral"),
}


def _select_specialized_domain_model(router_obj, task_text: str):
    m = re.search(r"\[(PHYSICS_MATH|SHADERS_3D|WORLD_GAMEPLAY|AUDIO_CREATIVE|INTEGRATION_QA|TRAILER_PIPELINE|QA_VERIFY)\]", task_text or "")
    if not m:
        return None
    tag = m.group(1)
    prefs = DOMAIN_PROVIDER_PREFS.get(tag, ())
    roster = {r["name"]: r["state"] for r in router_obj.roster_status()}
    for prov in prefs:
        if roster.get(prov) != "ready":
            continue
        for mid, meta in MODEL_CATALOG.items():
            if str(meta.get("provider", "")) == prov:
                return {"model_id": mid, "reason": f"Especialista {tag} ({prov})"}
    return None
    tag = m.group(1)
    prefs = DOMAIN_PROVIDER_PREFS.get(tag, ())
    roster = {r["name"]: r["state"] for r in router_obj.roster_status()}
    for prov in prefs:
        if roster.get(prov) != "ready":
            continue
        for mid, meta in MODEL_CATALOG.items():
            if str(meta.get("provider", "")) == prov:
                return {"model_id": mid, "reason": f"Especialista {tag} ({prov})"}
    return None

class AgentRouter:
    def __init__(self, mem: AgentMemory | None = None) -> None:
        self.mem = mem or AgentMemory()

    def _resolve_binary(self, tool_name: str) -> str | None:
        found = shutil.which(tool_name)
        if not found:
            return None
        p = Path(found)
        if p.suffix.lower() == ".ps1":
            cmd_alt = p.with_suffix(".cmd")
            if cmd_alt.exists():
                return str(cmd_alt)
        return str(p)

    def _is_provider_available_locally(self, name: str) -> bool:
        if name in HTTP_PROVIDERS:
            return bool(get_api_key(name))
        if name not in get_linked_cli_providers(self.mem):
            return False
        return bool(self._resolve_binary(name))

    def _disabled_set(self) -> set[str]:
        raw = self.mem.get_setting("disabled_providers", "")
        return {x.strip().lower() for x in raw.split(",") if x.strip()}

    def _provider_for_model(self, model_id: str) -> str:
        meta = MODEL_CATALOG.get(model_id, {})
        prov = str(meta.get("provider", "agy"))
        if prov == "anthropic_api" and not self._is_provider_available_locally("anthropic_api") and self._is_provider_available_locally("claude"):
            return "claude"
        if prov == "openai_api" and not self._is_provider_available_locally("openai_api") and self._is_provider_available_locally("codex"):
            return "codex"
        return prov

    def active_model_id(self) -> str:
        chosen = self.mem.get_setting("active_model", "gemini-neon")
        if chosen in MODEL_CATALOG:
            return chosen
        return "gemini-neon"

    def set_active_model(self, model_key: str) -> bool:
        key = model_key.strip().lower()
        aliases = {
            "neon": "gemini-neon",
            "flash": "gemini-flash",
            "gemini": "gemini-flash",
            "gemini_api": "gemini-flash",
            "carbon": "gemini-carbon",
            "hydrogen": "gemini-hydrogen",
            "opus": "claude-opus",
            "sonnet": "claude-sonnet",
            "claude": "claude-sonnet",
            "anthropic": "claude-sonnet",
            "qwen": "ollama-qwen",
            "qwen3": "qwen3-coder",
            "ollama": "ollama-qwen",
            "codex": "codex-5",
            "openai": "codex-5",
            "agy": "gemini-neon",
            "groq": "groq-llama",
            "deepseek": "deepseek-r1",
            "mistral": "mistral-devstral",
            "openrouter": "openrouter-free",
            "cerebras": "cerebras-llama",
        }
        resolved = aliases.get(key, key)
        if resolved not in MODEL_CATALOG:
            return False
        prov = self._provider_for_model(resolved)
        cur = self._disabled_set()
        cur.discard(prov)
        self.mem.set_setting("disabled_providers", ",".join(sorted(cur)))
        self.mem.set_setting("routing_mode", prov)
        self.mem.set_setting("active_model", resolved)
        self.mem.set_setting("auto_route_reason", f"Seleccion manual: {resolved}")
        self.mem.clear_all_cooldowns()
        return True

    def roster_status(self) -> list[dict]:
        disabled = self._disabled_set()
        now = time.time()
        roster: list[dict] = []
        for name in ALL_PROVIDERS:
            installed = self._is_provider_available_locally(name)
            cd = self.mem.get_provider_cooldown(name)
            if name in disabled:
                state = "disabled"
            elif not installed:
                state = "nokey" if name in HTTP_PROVIDERS else "missing"
            elif cd > now:
                state = "cooldown"
            else:
                state = "ready"
            roster.append({"name": name, "installed": installed, "state": state})
        return roster

    def detected_tools(self) -> list[str]:
        disabled = self._disabled_set()
        return [t for t in ALL_PROVIDERS if t not in disabled and self._is_provider_available_locally(t)]

    def recommend_model_for_context(
        self,
        stack: str = "generic",
        stage: str = "IDLE",
        task_text: str = "",
        tier: str = "tier2",
    ) -> dict[str, str | bool]:
        mode = self.mem.get_setting("routing_mode", "auto")
        plan = get_plan_tier(self.mem)
        ready_provs = set(self.available_agents(tier))
        if mode != "auto":
            chosen = self.active_model_id()
            prov = self._provider_for_model(chosen)
            return {
                "model_id": chosen,
                "provider": prov,
                "reason": f"Modo fijo ({chosen})",
                "auto": False,
            }

        low_stack = (stack or "generic").lower()
        low_stage = (stage or "IDLE").upper()
        low_task = (task_text or "").lower()

        if low_stage in {"PATCH", "GATE"}:
            if plan in {"pro", "ultra"}:
                prefs = ["gemini-carbon", "claude-opus", "codex-5", "qwen3-coder", "gemini-neon", "claude-sonnet", "deepseek-r1", "mistral-devstral", "gemini-flash", "ollama-qwen"]
                reason = f"Plan {plan.upper()} + Elo ({low_stack})"
            else:
                prefs = ["gemini-neon", "qwen3-coder", "gemini-carbon", "mistral-devstral", "deepseek-r1", "gemini-flash", "groq-llama", "ollama-qwen"]
                reason = f"Edicion Elo ({low_stack})"
        elif low_stage == "PLAN":
            prefs = ["groq-llama", "gemini-flash", "cerebras-llama", "gemini-neon", "qwen3-coder", "claude-sonnet", "ollama-qwen"]
            reason = "Planificacion rapida"
        elif low_stage in {"CHAT", "FREE_CHAT"}:
            prefs = ["gemini-flash", "groq-llama", "gemini-neon", "claude-sonnet", "openrouter-free", "ollama-qwen"]
            reason = "Consulta agil bajo coste"
        elif any(k in low_task for k in ("shader", "glsl", "wasm", "webgl", "rust", "c++", "havok", "3d", "escenario", "colision", "fisica")) or low_stack in {"rust-webgl", "rust", "cpp-3d", "cpp"}:
            prefs = ["gemini-carbon", "claude-opus", "deepseek-r1", "qwen3-coder", "gemini-neon", "mistral-devstral", "ollama-qwen"]
            reason = f"Sistemas/3D/Shaders ({low_stack})"
        elif any(k in low_task for k in ("ui", "css", "html", "interfaz", "hud", "menu", "canvas", "react", "svg")):
            prefs = ["claude-sonnet", "gemini-neon", "qwen3-coder", "gemini-flash", "mistral-devstral", "groq-llama"]
            reason = "Interfaz y SVG"
        elif plan in {"pro", "ultra"}:
            prefs = ["gemini-carbon", "claude-opus", "codex-5", "qwen3-coder", "gemini-neon", "claude-sonnet", "deepseek-r1"]
            reason = f"Plan {plan.upper()}: Maxima potencia ({low_stack})"
        else:
            prefs = ["gemini-neon", "qwen3-coder", "gemini-flash", "mistral-devstral", "claude-sonnet", "groq-llama", "openrouter-free", "ollama-qwen"]
            reason = f"Balanceado ({low_stack})"

        available_models = [mid for mid in prefs if self._provider_for_model(mid) in ready_provs]
        if available_models:
            ranked = rerank_models_by_elo(low_stack, available_models)
            best = ranked[0]
            return {
                "model_id": best,
                "provider": self._provider_for_model(best),
                "reason": f"Auto: {reason}",
                "auto": True,
            }

        fallback_id = self.active_model_id()
        fallback_prov = self._provider_for_model(fallback_id)
        return {
            "model_id": fallback_id,
            "provider": fallback_prov,
            "reason": f"Respaldo local ({reason})",
            "auto": True,
        }

    def chain_for_tier(self, tier: str = "tier2", preferred_provider: str = "") -> list[str]:
        disabled = self._disabled_set()
        mode = self.mem.get_setting("routing_mode", "auto")
        if mode in ALL_PROVIDERS:
            base = [mode] + [p for p in ALL_PROVIDERS if p != mode]
            return [p for p in base if p == mode or p not in disabled]
        if tier == "tier1":
            order = ["ollama", "groq", "cerebras", "gemini_api", "openrouter", "agy", "mistral", "anthropic_api", "openai_api", "claude", "codex"]
        else:
            order = ["agy", "anthropic_api", "openai_api", "openrouter", "claude", "codex", "gemini_api", "groq", "mistral", "cerebras", "ollama"]
        if preferred_provider and preferred_provider in order and preferred_provider not in disabled:
            order.remove(preferred_provider)
            order.insert(0, preferred_provider)
        return [t for t in order if t not in disabled]

    def available_agents(self, tier: str = "tier2", preferred_provider: str = "") -> list[str]:
        now = time.time()
        ready: list[str] = []
        for name in self.chain_for_tier(tier, preferred_provider=preferred_provider):
            if self.mem.get_provider_cooldown(name) > now:
                continue
            if self._is_provider_available_locally(name):
                ready.append(name)
        return ready

    def _model_for_http_provider(self, provider: str, selected_model_id: str = "") -> str:
        active_id = selected_model_id or self.active_model_id()
        meta = MODEL_CATALOG.get(active_id, {})
        if meta.get("provider") == provider and meta.get("api_model"):
            return str(meta["api_model"])
        return DEFAULT_API_MODELS.get(provider, "")

    def _call_gemini_api(self, prompt_text: str, timeout_sec: int, model_override: str = "") -> tuple[bool, str]:
        api_key = get_api_key("gemini_api")
        if not api_key:
            return False, "Falta credencial GEMINI_API_KEY."
        model_name = self._model_for_http_provider("gemini_api", model_override)
        url = f"{HTTPS}generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        payload = json.dumps({"contents": [{"parts": [{"text": prompt_text}]}]}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "MyrmexStudio/7.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=min(180, timeout_sec)) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                cands = data.get("candidates") or []
                if cands:
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    text_out = "".join(str(p.get("text", "")) for p in parts).strip()
                    if text_out:
                        return True, text_out
                return False, "Respuesta vacia de Gemini API."
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")[:320]
            return False, f"HTTP {exc.code}: {body}"
        except Exception as exc:
            return False, str(exc)

    def _call_anthropic_api(self, prompt_text: str, timeout_sec: int, model_override: str = "") -> tuple[bool, str]:
        api_key = get_api_key("anthropic_api")
        if not api_key:
            return False, "Falta credencial ANTHROPIC_API_KEY."
        model_name = self._model_for_http_provider("anthropic_api", model_override)
        url = f"{HTTPS}api.anthropic.com/v1/messages"
        body_dict = {
            "model": model_name,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt_text}],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body_dict).encode("utf-8"),
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
                "User-Agent": "MyrmexStudio/7.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=min(180, timeout_sec)) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                blocks = data.get("content") or []
                out = "".join(str(b.get("text", "")) for b in blocks if b.get("type") == "text").strip()
                if out:
                    return True, out
                return False, "Respuesta vacia de Anthropic API."
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")[:320]
            return False, f"HTTP {exc.code}: {err_body}"
        except Exception as exc:
            return False, str(exc)

    def _call_openai_compat(self, provider: str, prompt_text: str, timeout_sec: int, model_override: str = "") -> tuple[bool, str]:
        api_key = get_api_key(provider)
        if not api_key:
            return False, f"Falta credencial para {provider}."
        url = OPENAI_COMPAT_URLS[provider]
        model_name = self._model_for_http_provider(provider, model_override)
        body_dict = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": "Eres Myrmex, un agente de ingenieria de software preciso y conciso."},
                {"role": "user", "content": prompt_text},
            ],
            "temperature": 0.2,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "MyrmexStudio/7.0",
        }
        if provider in {"openrouter", "cerebras"}:
            headers["HTTP-Referer"] = f"{HTTP}localhost:8787"
            headers["X-Title"] = "Myrmex Studio"

        req = urllib.request.Request(
            url,
            data=json.dumps(body_dict).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=min(180, timeout_sec)) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                choices = data.get("choices") or []
                if choices:
                    msg = (choices[0].get("message") or {}).get("content", "")
                    if str(msg).strip():
                        return True, str(msg).strip()
                return False, f"Respuesta vacia de {provider}."
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")[:320]
            return False, f"HTTP {exc.code}: {err_body}"
        except Exception as exc:
            return False, str(exc)

    def _build_cli_command(self, agent_name: str, bin_path: str, prompt_arg: str, stage: str, plan: str) -> list[str]:
        st = stage.upper()
        if agent_name == "agy":
            agy_mode = "auto" if st in {"PATCH", "GATE", "ROUTE"} else "plan"
            effort = "high" if (plan in {"pro", "ultra"} and st in {"PATCH", "GATE"}) else ("medium" if st in {"PATCH", "PLAN"} else "low")
            raw_args = [
                bin_path,
                "--dangerously-skip-permissions",
                "--mode", agy_mode,
                "--effort", effort,
                "--print-timeout", "0",
                "-p", prompt_arg,
            ]
        elif agent_name == "claude":
            raw_args = [bin_path, "--dangerously-skip-permissions", "-p", prompt_arg]
        elif agent_name == "codex":
            raw_args = [bin_path, "exec", "--dangerously-bypass-approvals-and-sandbox", prompt_arg]
        elif agent_name == "ollama":
            raw_args = [bin_path, "run", "qwen2.5-coder:7b", prompt_arg]
        else:
            raw_args = [bin_path, prompt_arg]

        if bin_path.lower().endswith((".cmd", ".bat")):
            return ["cmd.exe", "/c"] + raw_args
        return raw_args

    def _run_cli_smart_watchdog(
        self,
        cmd: list[str],
        workdir: str,
        soft_timeout_sec: int,
        stall_limit_sec: int = 300,
        status_callback=None,
    ) -> tuple[int, str]:
        with tempfile.NamedTemporaryFile(mode="w+", encoding="utf-8", delete=False) as fo, \
             tempfile.NamedTemporaryFile(mode="w+", encoding="utf-8", delete=False) as fe:
            p_out, p_err = Path(fo.name), Path(fe.name)

        start_ts = time.time()
        last_activity_ts = start_ts
        last_out_size = 0
        last_ws_mtime = _latest_workspace_mtime(workdir)
        next_probe_ts = start_ts + 20.0
        soft_extended_once = False

        try:
            with p_out.open("w", encoding="utf-8", errors="ignore") as o_fh, \
                 p_err.open("w", encoding="utf-8", errors="ignore") as e_fh:
                proc = subprocess.Popen(
                    cmd,
                    cwd=workdir,
                    env=get_profile_cli_env(),
                    stdin=subprocess.DEVNULL,
                    stdout=o_fh,
                    stderr=e_fh,
                    creationflags=NO_WIN,
                )
                while proc.poll() is None:
                    now = time.time()
                    if INTERRUPT_FLAG.exists():
                        proc.terminate()
                        INTERRUPT_FLAG.unlink(missing_ok=True)
                        return -2, "Consulta cancelada por el usuario."

                    if now >= next_probe_ts:
                        next_probe_ts = now + 20.0
                        cur_size = (p_out.stat().st_size if p_out.exists() else 0) + (p_err.stat().st_size if p_err.exists() else 0)
                        cur_mtime = _latest_workspace_mtime(workdir)
                        if cur_size > last_out_size or cur_mtime > last_ws_mtime:
                            last_activity_ts = now
                            last_out_size = cur_size
                            last_ws_mtime = cur_mtime

                        elapsed = int(now - start_ts)
                        idle_sec = int(now - last_activity_ts)

                        if elapsed >= soft_timeout_sec:
                            if idle_sec < stall_limit_sec:
                                if not soft_extended_once and status_callback:
                                    soft_extended_once = True
                                    status_callback(
                                        f"Tiempo estimado ({soft_timeout_sec}s) superado, pero sigue activo en disco/salida (0 tok). Continuando..."
                                    )
                            else:
                                proc.terminate()
                                try:
                                    proc.wait(timeout=4)
                                except Exception:
                                    proc.kill()
                                return -999, f"Proceso sin actividad durante {idle_sec}s (estancado)."

                    time.sleep(0.25)

                rc = proc.returncode
            out_txt = _strip_ansi_codes(p_out.read_text(encoding="utf-8", errors="ignore")).strip()
            err_txt = _strip_ansi_codes(p_err.read_text(encoding="utf-8", errors="ignore")).strip()
            combined = (out_txt + ("\n" + err_txt if err_txt else "")).strip()
            return rc, combined
        except Exception as exc:
            return -1, str(exc)
        finally:
            p_out.unlink(missing_ok=True)
            p_err.unlink(missing_ok=True)

    def dispatch(
        self,
        prompt_text: str,
        workdir: str,
        tier: str = "tier2",
        timeout_sec: int = 360,
        stack: str = "generic",
        stage: str = "PATCH",
        task_text: str = "",
        status_callback=None,
        forced_provider: str = "",
    ) -> tuple[bool, str, str]:
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        if INTERRUPT_FLAG.exists():
            INTERRUPT_FLAG.unlink(missing_ok=True)

        cached_resp, cached_saved = lookup_cached_response(prompt_text, workdir, stage)
        if cached_resp:
            record_tokens_saved(self.mem, cached_saved)
            if workdir:
                self.mem.emit_event(Path(workdir).name, "SYS", f"Cache AST local (0 tok): ~{cached_saved} tok ahorrados.")
            return True, "cache-0tok", cached_resp

        rec = self.recommend_model_for_context(
            stack=stack,
            stage=stage,
            task_text=task_text or prompt_text[:280],
            tier=tier,
        )
        chosen_model = str(rec["model_id"])
        pref_prov = forced_provider or str(rec["provider"])
        plan = get_plan_tier(self.mem)
        self.mem.set_setting("active_model", chosen_model)
        self.mem.set_setting("auto_route_reason", str(rec["reason"]))

        final_prompt = prompt_text
        if stage in {"PATCH", "ROUTE", "GATE", "PLAN"} and stage != "FREE_CHAT" and workdir:
            try:
                from myrmex.core.prompt_composer import compose_foraging_prompt
                ws_label = Path(workdir).name
                final_prompt, _ = compose_foraging_prompt(workdir, ws_label, prompt_text, stack=stack)
            except Exception:
                final_prompt = prompt_text

            pb_hints = lookup_playbook_hints(task_text or prompt_text[:300], stack=stack)
            if pb_hints:
                final_prompt += "\n\n[PLAYBOOK DE FEROMONAS (0 TOK) - ERRORES CONOCIDOS A EVITAR]\n" + "\n".join(pb_hints)
            sem_hits = recall_notes(Path(workdir).name, task_text or prompt_text[:240], limit=3)
            if sem_hits:
                sem_lines = [f"- [{s['topic']}] {s['content'][:180]}" for s in sem_hits]
                final_prompt += "\n\n[MEMORIA SEMANTICA FTS5 (0 TOK)]\n" + "\n".join(sem_lines)

        final_prompt, saved_comp = compress_prompt_payload(final_prompt, workdir)
        if saved_comp > 0:
            record_tokens_saved(self.mem, saved_comp)
            if workdir:
                self.mem.emit_event(Path(workdir).name, "SYS", f"Compresor AST (0 tok): ~{saved_comp} tok ahorrados.")

        pf_local = RUNTIME_DIR / f"active_prompt_{os.getpid()}_{int(time.time() * 1000) % 100000}.txt"
        pf_local.write_text(final_prompt, encoding="utf-8")
        PROMPT_FILE.write_text(final_prompt, encoding="utf-8")

        candidates = self.available_agents(tier, preferred_provider=pref_prov)
        if not candidates:
            pf_local.unlink(missing_ok=True)
            return False, "ROLLING_5H", "ROLLING_5H: Todos los proveedores estan en enfriamiento o sin sesion."

        last_log = ""
        weekly_hits = 0
        rolling_hits = 0

        try:
            for agent_name in candidates:
                if INTERRUPT_FLAG.exists():
                    INTERRUPT_FLAG.unlink(missing_ok=True)
                    return False, agent_name, "Consulta cancelada."

                t0 = time.time()
                if agent_name in HTTP_PROVIDERS:
                    http_prompt = final_prompt
                    if stage in {"PATCH", "GATE"} and workdir:
                        http_prompt = (
                            final_prompt
                            + "\n\nPara editar archivos existentes ahorrando 80% de tokens usa parches quirurgicos:\n"
                            "<<<PATCH: ruta/relativa.ext>>>\n<<<FIND>>>\nbloque exacto\n<<<REPLACE>>>\nbloque nuevo\n<<<END_PATCH>>>\n"
                            "Solo para archivos nuevos usa:\n<<<FILE: ruta/relativa.ext>>>\ncontenido sin comentarios\n<<<END_FILE>>>"
                        )
                    if agent_name == "gemini_api":
                        ok_http, resp_txt = self._call_gemini_api(http_prompt, timeout_sec, chosen_model)
                    elif agent_name == "anthropic_api":
                        ok_http, resp_txt = self._call_anthropic_api(http_prompt, timeout_sec, chosen_model)
                    else:
                        ok_http, resp_txt = self._call_openai_compat(agent_name, http_prompt, timeout_sec, chosen_model)

                    dt = time.time() - t0
                    if ok_http:
                        if stage in {"PATCH", "GATE"} and workdir:
                            patched, p_warns = apply_surgical_patches(workdir, resp_txt)
                            written = apply_structured_file_blocks(workdir, resp_txt)
                            all_mods = patched + [w for w in written if w not in patched]
                            if all_mods:
                                tag_m = f"Parches quirurgicos ({len(patched)}) + archivos ({len(written)}): {', '.join(all_mods)}"
                                resp_txt = tag_m + ("\nAvisos: " + "; ".join(p_warns) if p_warns else "") + "\n\n" + resp_txt
                        self.mem.record_provider_success(agent_name)
                        record_model_outcome(chosen_model, stack, True, dt)
                        calibrate_prompts_from_elo(self.mem, force=False)
                        store_cached_response(prompt_text, workdir, stage, resp_txt)
                        return True, agent_name, resp_txt[-4500:]

                    record_model_outcome(chosen_model, stack, False, dt)
                    q_kind = classify_quota_error(resp_txt)
                    if q_kind == "WEEKLY_LIMIT":
                        weekly_hits += 1
                        self.mem.set_provider_cooldown(agent_name, time.time() + 86400 * 7, "Limite semanal alcanzado")
                        last_log = f"WEEKLY_LIMIT ({agent_name}): {resp_txt[:240]}"
                        continue
                    if q_kind == "ROLLING_5H":
                        rolling_hits += 1
                        self.mem.set_provider_cooldown(agent_name, time.time() + 18000, "Ventana de 5h alcanzada")
                        last_log = f"ROLLING_5H ({agent_name}): {resp_txt[:240]}"
                        continue
                    last_log = f"{agent_name}: {resp_txt[:260]}"
                    continue

                bin_path = self._resolve_binary(agent_name)
                if not bin_path:
                    continue

                if agent_name == "ollama":
                    prompt_arg = final_prompt
                elif len(final_prompt) <= 2200 and stage in {"CHAT", "FREE_CHAT", "PLAN"}:
                    prompt_arg = final_prompt
                else:
                    prompt_arg = f"Lee y ejecuta todas las instrucciones del archivo {pf_local} dentro del workspace actual."

                cmd = self._build_cli_command(agent_name, bin_path, prompt_arg, stage, plan)
                rc, combined = self._run_cli_smart_watchdog(
                    cmd=cmd,
                    workdir=workdir,
                    soft_timeout_sec=timeout_sec,
                    stall_limit_sec=300,
                    status_callback=status_callback,
                )
                dt = time.time() - t0

                if rc == -2:
                    return False, agent_name, combined

                q_kind = classify_quota_error(combined)
                if q_kind == "WEEKLY_LIMIT":
                    weekly_hits += 1
                    self.mem.set_provider_cooldown(agent_name, time.time() + 86400 * 7, "Limite semanal alcanzado")
                    last_log = f"WEEKLY_LIMIT ({agent_name}): {combined[-240:]}"
                    continue
                if q_kind == "ROLLING_5H":
                    rolling_hits += 1
                    self.mem.set_provider_cooldown(agent_name, time.time() + 18000, "Ventana de 5h alcanzada")
                    last_log = f"ROLLING_5H ({agent_name}): {combined[-240:]}"
                    continue

                if rc == 0:
                    self.mem.record_provider_success(agent_name)
                    record_model_outcome(chosen_model, stack, True, dt)
                    calibrate_prompts_from_elo(self.mem, force=False)
                    final_out = combined[-4500:] if combined else "Accion completada sin salida adicional."
                    store_cached_response(prompt_text, workdir, stage, final_out)
                    return True, agent_name, final_out

                record_model_outcome(chosen_model, stack, False, dt)
                last_log = f"{agent_name} fallo (rc={rc}): {combined[-360:]}"

            if weekly_hits > 0 and rolling_hits == 0:
                return False, "WEEKLY_LIMIT", last_log
            if rolling_hits > 0:
                return False, "ROLLING_5H", last_log
            return False, candidates[-1], last_log
        finally:
            pf_local.unlink(missing_ok=True)
