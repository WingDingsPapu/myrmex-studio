from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from myrmex import cli
from myrmex.core import auth_manager, paths, secrets_vault, updater
from myrmex.core.memory import AgentMemory
from myrmex.core.router import AgentRouter
from scripts import security_guard


class TestPublicReleaseCleanSlate(unittest.TestCase):
    def test_fresh_install_has_zero_accounts_or_env_keys_or_cli_sessions(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            home = Path(td) / "clean_home"
            fake_env = {
                "MYRMEX_HOME": str(home),
                "GEMINI_API_KEY": "AIzaSyFakeGlobalEnvKey12345678901234567",
                "GROQ_API_KEY": "gsk_global_env_should_not_leak_123456789",
            }
            with mock.patch.dict(os.environ, fake_env, clear=False):
                os.environ.pop("MYRMEX_PROFILE", None)
                os.environ.pop("MYRMEX_ALLOW_ENV_KEYS", None)
                with mock.patch.object(auth_manager.shutil, "which", return_value="/usr/bin/fake-cli"), mock.patch.object(
                    AgentRouter, "_resolve_binary", return_value="/usr/bin/fake-cli"
                ):
                    mem = AgentMemory()
                    accounts = auth_manager.detect_accounts_status(mem)
                    connected = [a["id"] for a in accounts if a["authenticated"]]
                    self.assertEqual(connected, [], f"No debe haber cuentas pre-conectadas al inicio: {connected}")

                    router = AgentRouter(mem)
                    for prov in ("agy", "claude", "codex", "ollama", "gemini_api", "groq"):
                        self.assertFalse(router._is_provider_available_locally(prov))

                    ok_l, _ = auth_manager.link_cli_provider("agy", mem)
                    self.assertTrue(ok_l)
                    self.assertTrue(router._is_provider_available_locally("agy"))
                    self.assertFalse(router._is_provider_available_locally("claude"))

                    ok_u, _ = auth_manager.unlink_cli_provider("agy", mem)
                    self.assertTrue(ok_u)
                    self.assertFalse(router._is_provider_available_locally("agy"))

    def test_multi_profile_isolation_and_dpapi_vault(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            home = Path(td) / "myrmex_studio_home"
            with mock.patch.dict(os.environ, {"MYRMEX_HOME": str(home)}, clear=False):
                os.environ.pop("MYRMEX_PROFILE", None)
                self.assertEqual(paths.get_active_profile(), "default")

                ok_c, _, pid = paths.create_profile("Agente Cliente", "Consultor")
                self.assertTrue(ok_c)
                self.assertEqual(pid, "agente-cliente")

                mem_def = AgentMemory(profile_id="default")
                mem_def.register_workspace("proj-a", str(home / "a"), "web")
                secrets_vault.set_api_key("groq", "gsk_default_1234567890", profile_id="default")

                ok_sw, _ = paths.set_active_profile("agente-cliente")
                self.assertTrue(ok_sw)
                mem_c = AgentMemory()
                self.assertEqual(mem_c.list_workspaces(), [])
                self.assertEqual(secrets_vault.get_api_key("groq"), "")

                secrets_vault.set_api_key("groq", "gsk_cliente_9876543210")
                self.assertEqual(secrets_vault.get_api_key("groq"), "gsk_cliente_9876543210")
                self.assertEqual(secrets_vault.get_api_key("groq", profile_id="default"), "gsk_default_1234567890")
                raw_vault = paths.get_profile_secrets_path("agente-cliente").read_text(encoding="utf-8")
                self.assertNotIn("gsk_cliente_9876543210", raw_vault)

                ok_del, _ = paths.delete_profile("agente-cliente")
                self.assertTrue(ok_del)
                self.assertEqual(paths.get_active_profile(), "default")

    def test_ollama_timeout_handled_gracefully(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            home = Path(td) / "myrmex_home"
            with mock.patch.dict(os.environ, {"MYRMEX_HOME": str(home)}, clear=False):
                auth_manager._OLLAMA_CACHE["ts"] = 0.0
                with mock.patch.object(auth_manager.shutil, "which", return_value="ollama"), mock.patch.object(
                    auth_manager, "run_silent", side_effect=subprocess.TimeoutExpired(["ollama", "list"], 2)
                ):
                    mem = AgentMemory()
                    auth_manager.link_cli_provider("ollama", mem)
                    accs = auth_manager.detect_accounts_status(mem)
                    ol = next(a for a in accs if a["id"] == "ollama")
                    self.assertFalse(ol["authenticated"])

    def test_desktop_ui_and_api_multi_profile_and_optin_cli(self) -> None:
        from myrmex.ui.desktop_api import build_desktop_bootstrap, handle_desktop_settings
        from myrmex.ui.desktop_ui import DESKTOP_HTML
        self.assertIn('id="tb-profile-sel"', DESKTOP_HTML)
        self.assertIn('id="sb-profile-sel"', DESKTOP_HTML)
        self.assertIn('id="profiles-list-box"', DESKTOP_HTML)
        self.assertIn("Vincular CLI", DESKTOP_HTML)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            home = Path(td) / "myrmex_home"
            with mock.patch.dict(os.environ, {"MYRMEX_HOME": str(home)}, clear=False):
                os.environ.pop("MYRMEX_PROFILE", None)
                boot = build_desktop_bootstrap(0)
                self.assertEqual(boot.get("active_profile"), "default")
                self.assertEqual([a["id"] for a in boot.get("accounts", []) if a["authenticated"]], [])
                res_c = handle_desktop_settings({"action": "create_profile", "name": "Perfil QA", "role": "QA", "activate": True})
                self.assertTrue(res_c.get("ok"))
                self.assertEqual(res_c.get("active_profile"), "perfil-qa")

    def test_full_repo_security_and_clean_architecture(self) -> None:
        root = paths.APP_ROOT
        all_rel = [
            str(p.relative_to(root)).replace("\\", "/")
            for p in root.rglob("*")
            if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts and ".venv" not in p.parts
        ]
        ok, issues = security_guard.scan_file_list(root, all_rel)
        self.assertTrue(ok, f"Violaciones de seguridad/privacidad: {issues}")
        self.assertEqual(cli.main(["version"]), 0)
        self.assertEqual(updater.get_local_version_info().get("repo"), "WingDingsPapu/myrmex-studio")


if __name__ == "__main__":
    unittest.main()
