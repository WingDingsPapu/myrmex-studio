from __future__ import annotations

import base64
import ctypes
import json
import os
from pathlib import Path

from myrmex.core.paths import get_profile_secrets_path

SECRETS_FILE: Path | None = None

PROVIDER_ENV_MAP = {
    "gemini_api": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "anthropic_api": ("ANTHROPIC_API_KEY",),
    "openai_api": ("OPENAI_API_KEY",),
    "groq": ("GROQ_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
    "cerebras": ("CEREBRAS_API_KEY",),
    "mistral": ("MISTRAL_API_KEY",),
}

PROVIDER_ALIASES = {
    "gemini": "gemini_api",
    "google": "gemini_api",
    "aistudio": "gemini_api",
    "claude": "anthropic_api",
    "anthropic": "anthropic_api",
    "openai": "openai_api",
    "chatgpt": "openai_api",
    "codex_api": "openai_api",
    "deepseek": "openrouter",
}


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_protect(raw_bytes: bytes) -> str:
    if os.name != "nt":
        return "b64:" + base64.b64encode(raw_bytes).decode("ascii")
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        buf = ctypes.create_string_buffer(raw_bytes, len(raw_bytes))
        blob_in = _DataBlob(len(raw_bytes), buf)
        blob_out = _DataBlob()
        if crypt32.CryptProtectData(ctypes.byref(blob_in), "MyrmexStudioVault", None, None, None, 0, ctypes.byref(blob_out)):
            try:
                encrypted = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
            finally:
                kernel32.LocalFree(blob_out.pbData)
    except Exception:
        pass
    return "b64:" + base64.b64encode(raw_bytes).decode("ascii")


def _dpapi_unprotect(token: str) -> bytes:
    if token.startswith("dpapi:") and os.name == "nt":
        try:
            crypt32 = ctypes.windll.crypt32
            kernel32 = ctypes.windll.kernel32
            raw = base64.b64decode(token[6:].encode("ascii"))
            buf = ctypes.create_string_buffer(raw, len(raw))
            blob_in = _DataBlob(len(raw), buf)
            blob_out = _DataBlob()
            if crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
                try:
                    return ctypes.string_at(blob_out.pbData, blob_out.cbData)
                finally:
                    kernel32.LocalFree(blob_out.pbData)
        except Exception:
            return b""
    if token.startswith("b64:"):
        try:
            return base64.b64decode(token[4:].encode("ascii"))
        except Exception:
            return b""
    return token.encode("utf-8")


def _resolve_vault_path(profile_id: str | None = None) -> Path:
    if SECRETS_FILE is not None and profile_id is None:
        return Path(SECRETS_FILE)
    return get_profile_secrets_path(profile_id)


def normalize_provider(name: str) -> str:
    clean = (name or "").strip().lower()
    return PROVIDER_ALIASES.get(clean, clean)


def _load_store(profile_id: str | None = None) -> dict[str, str]:
    vault_path = _resolve_vault_path(profile_id)
    if not vault_path.exists():
        return {}
    try:
        raw_text = vault_path.read_text(encoding="utf-8").strip()
        if not raw_text:
            return {}
        if raw_text.startswith(("dpapi:", "b64:")):
            dec = _dpapi_unprotect(raw_text).decode("utf-8", errors="ignore")
            data = json.loads(dec)
        else:
            data = json.loads(raw_text)
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if v}
    except Exception:
        pass
    return {}


def _save_store(store: dict[str, str], profile_id: str | None = None) -> None:
    vault_path = _resolve_vault_path(profile_id)
    vault_path.parent.mkdir(parents=True, exist_ok=True)
    payload_bytes = json.dumps(store, indent=2, ensure_ascii=False).encode("utf-8")
    protected = _dpapi_protect(payload_bytes)
    vault_path.write_text(protected, encoding="utf-8")
    if os.name != "nt":
        try:
            os.chmod(vault_path, 0o600)
        except OSError:
            pass


def get_api_key(provider: str, profile_id: str | None = None) -> str:
    pid = normalize_provider(provider)
    store = _load_store(profile_id)
    if store.get(pid):
        return store[pid].strip()
    if os.environ.get("MYRMEX_ALLOW_ENV_KEYS", "").strip() == "1":
        for env_name in PROVIDER_ENV_MAP.get(pid, ()):
            val = os.environ.get(env_name, "").strip()
            if val:
                return val
    return ""


def set_api_key(provider: str, value: str, profile_id: str | None = None) -> tuple[bool, str]:
    pid = normalize_provider(provider)
    if pid not in PROVIDER_ENV_MAP:
        return False, f"Proveedor '{provider}' no soportado en boveda."
    clean_val = (value or "").strip()
    if len(clean_val) < 8:
        return False, "La credencial ingresada parece demasiado corta."
    store = _load_store(profile_id)
    store[pid] = clean_val
    _save_store(store, profile_id)
    return True, f"Credencial cifrada guardada en el perfil activo para {pid}."


def delete_api_key(provider: str, profile_id: str | None = None) -> tuple[bool, str]:
    pid = normalize_provider(provider)
    store = _load_store(profile_id)
    if pid in store:
        del store[pid]
        _save_store(store, profile_id)
        return True, f"Credencial eliminada para {pid}."
    return False, f"No habia credencial guardada para {pid}."


def has_any_api_key(profile_id: str | None = None) -> bool:
    return any(bool(get_api_key(p, profile_id=profile_id)) for p in PROVIDER_ENV_MAP)


def masked_keys_summary(profile_id: str | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for pid in PROVIDER_ENV_MAP:
        k = get_api_key(pid, profile_id=profile_id)
        if not k:
            out.append((pid, "sin configurar"))
        elif len(k) > 10:
            out.append((pid, f"{k[:4]}...{k[-4:]}"))
        else:
            out.append((pid, "****"))
    return out
