from __future__ import annotations

import http.server
import io
import json
import socketserver
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from myrmex.core import canary_guard, context_compressor, hooks_engine, nocturnal_engine, playbook, rules_engine, skill_router, updater


class _MemoryStub:
    def __init__(self) -> None:
        self.settings: dict[str, str] = {}
        self.events: list[tuple[str, str, str, int | None]] = []
        self.tools: list[tuple[str, str]] = []

    def get_setting(self, key: str, default: str = "") -> str:
        return self.settings.get(key, default)

    def set_setting(self, key: str, value: str) -> None:
        self.settings[key] = str(value)

    def emit_event(self, workspace: str, kind: str, message: str, session_id: int | None = None) -> None:
        self.events.append((workspace, kind, message, session_id))

    def record_tool_use(self, name: str, detail: str) -> None:
        self.tools.append((name, detail))


class _FakeHttpResponse:
    def __init__(self, payload: bytes, status: int = 200) -> None:
        self._payload = payload
        self.status = status

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


class TestContextCompressor(unittest.TestCase):
    def test_summarize_python_ast_and_fallback(self) -> None:
        src = (
            "MAX_WORKERS = 4\n"
            "class ColonyQueen(Base):\n"
            "    def dispatch(self, task_id):\n"
            "        return task_id\n"
            "async def run_loop(limit):\n"
            "    return limit\n"
        )
        summary = context_compressor.summarize_python_ast(src)
        self.assertIn("CONST MAX_WORKERS", summary)
        self.assertIn("class ColonyQueen(Base):", summary)
        self.assertIn("def dispatch(self, task_id)", summary)
        self.assertIn("def run_loop(limit)", summary)

        broken = "def broken(:"
        self.assertEqual(context_compressor.summarize_python_ast(broken), broken)

    def test_summarize_js_symbols(self) -> None:
        js = (
            "export class AntCanvas {}\n"
            "async function refreshState() {}\n"
            "const renderHUD = (x) => x;\n"
        )
        summary = context_compressor.summarize_js_symbols(js)
        self.assertIn("AntCanvas [L1]", summary)
        self.assertIn("refreshState [L2]", summary)
        self.assertIn("renderHUD [L3]", summary)

    def test_compress_prompt_payload(self) -> None:
        short_text = "Hola Myrmex"
        out, saved = context_compressor.compress_prompt_payload(short_text)
        self.assertEqual(out, short_text)
        self.assertEqual(saved, 0)

        long_lines = [f"linea {i} " + ("x" * 60) for i in range(260)]
        long_text = "\n\n".join(long_lines)
        compact, saved_big = context_compressor.compress_prompt_payload(long_text)
        self.assertIn("[CONTEXTO COMPRIMIDO A 0 TOKENS]", compact)
        self.assertLess(len(compact), len(long_text))
        self.assertGreater(saved_big, 500)

    def test_extract_file_map_and_cache_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            (ws / "app.py").write_text("def greet(name):\n    return name\n", encoding="utf-8")
            (ws / "ui.js").write_text("function draw() {}\n", encoding="utf-8")
            ignored = ws / "__pycache__"
            ignored.mkdir()
            (ignored / "skip.py").write_text("def hidden():\n    pass\n", encoding="utf-8")

            fmap = context_compressor.extract_file_map(str(ws))
            self.assertIn("[app.py]", fmap)
            self.assertIn("def greet(name)", fmap)
            self.assertIn("[ui.js]", fmap)
            self.assertIn("draw [L1]", fmap)
            self.assertNotIn("skip.py", fmap)

            cache_file = Path(tmp) / "ast_cache.json"
            with mock.patch.object(context_compressor, "CACHE_FILE", cache_file):
                context_compressor.store_cached_response("ping", str(ws), "BUILD", "ignored")
                hit_build, saved_build = context_compressor.lookup_cached_response("ping", str(ws), "BUILD")
                self.assertIsNone(hit_build)
                self.assertEqual(saved_build, 0)

                context_compressor.store_cached_response("planificar fase 3", str(ws), "PLAN", "Plan listo")
                hit, saved = context_compressor.lookup_cached_response("planificar fase 3", str(ws), "PLAN")
                self.assertEqual(hit, "Plan listo")
                self.assertGreaterEqual(saved, 120)

                (ws / "app.py").write_text("def greet(name, extra):\n    return name + extra\n", encoding="utf-8")
                hit_after_change, _ = context_compressor.lookup_cached_response("planificar fase 3", str(ws), "PLAN")
                self.assertIsNone(hit_after_change)

    def test_record_tokens_saved(self) -> None:
        mem = _MemoryStub()
        self.assertEqual(context_compressor.record_tokens_saved(mem, 0), 0)
        self.assertEqual(context_compressor.record_tokens_saved(mem, 350), 350)
        self.assertEqual(context_compressor.record_tokens_saved(mem, 150), 500)


class TestPlaybook(unittest.TestCase):
    def test_elo_recording_and_reranking(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = Path(tmp) / "test_playbook.db"
            with mock.patch.object(playbook, "DB_PATH", db_path):
                e1 = playbook.record_model_outcome("model-alpha", "python", True, elapsed_sec=10.0)
                self.assertGreater(e1, playbook.BASE_ELO)
                same = playbook.rerank_models_by_elo("python", ["model-beta", "model-alpha"])
                self.assertEqual(same, ["model-beta", "model-alpha"])

                e2 = playbook.record_model_outcome("model-alpha", "python", True, elapsed_sec=12.0)
                self.assertGreater(e2, e1)
                e_beta = playbook.record_model_outcome("model-beta", "python", False, elapsed_sec=30.0)
                self.assertLess(e_beta, playbook.BASE_ELO)
                playbook.record_model_outcome("model-beta", "python", False, elapsed_sec=35.0)

                reranked = playbook.rerank_models_by_elo("python", ["model-beta", "model-alpha"])
                self.assertEqual(reranked[0], "model-alpha")

                ranking = playbook.list_elo_ranking("python")
                self.assertEqual(len(ranking), 2)
                self.assertEqual(ranking[0]["model_id"], "model-alpha")
                self.assertEqual(ranking[0]["wins"], 2)
                self.assertEqual(ranking[1]["losses"], 2)

    def test_error_lessons_and_hints(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = Path(tmp) / "test_lessons.db"
            with mock.patch.object(playbook, "DB_PATH", db_path):
                self.assertFalse(playbook.record_error_lesson("err", "short", "python"))
                ok1 = playbook.record_error_lesson(
                    "NameError workdir undefined in skill_router line 146",
                    "Usar variable wpath en dispatch_skill_command",
                    "python",
                )
                ok2 = playbook.record_error_lesson(
                    "NameError workdir undefined in skill_router line 200",
                    "Usar siempre wpath verificado en dispatch_skill_command",
                    "python",
                )
                self.assertTrue(ok1)
                self.assertTrue(ok2)

                lessons = playbook.list_playbook_lessons(10)
                self.assertEqual(len(lessons), 1)
                self.assertEqual(lessons[0]["hits"], 2)

                hints = playbook.lookup_playbook_hints("NameError workdir skill_router", "python", limit=3)
                self.assertEqual(len(hints), 1)
                self.assertIn("wpath", hints[0])


class TestCanaryGuard(unittest.TestCase):
    def test_compile_all_modules_valid_and_broken(self) -> None:
        ok_real, msg_real = canary_guard.compile_all_modules(ROOT)
        self.assertTrue(ok_real, msg_real)

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ws = Path(tmp)
            (ws / "myrmex" / "core").mkdir(parents=True, exist_ok=True)
            (ws / "myrmex" / "ui").mkdir(parents=True, exist_ok=True)
            (ws / "myrmex" / "skills").mkdir(parents=True, exist_ok=True)
            (ws / "myrmex" / "core" / "good.py").write_text("VALUE = 42\n", encoding="utf-8")
            ok_tmp, _ = canary_guard.compile_all_modules(ws)
            self.assertTrue(ok_tmp)

            (ws / "myrmex" / "skills" / "bad.py").write_text("def broken(:\n", encoding="utf-8")
            ok_bad, msg_bad = canary_guard.compile_all_modules(ws)
            self.assertFalse(ok_bad)
            self.assertIn("myrmex/skills/bad.py", msg_bad)

    def test_probe_canary_server_json_html_and_closed(self) -> None:
        class _JsonHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                if self.path == "/api/desktop/bootstrap":
                    body = json.dumps({"ok": True}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, fmt: str, *args) -> None:
                return

        class _HtmlHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                if self.path == "/":
                    html = ("<!doctype html><html><title>Myrmex Studio</title><body>" + ("x" * 160) + "</body></html>").encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(html)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, fmt: str, *args) -> None:
                return

        with socketserver.TCPServer(("127.0.0.1", 0), _JsonHandler) as srv:
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            ok, detail = canary_guard._probe_canary_server(port)
            srv.shutdown()
            self.assertTrue(ok)
            self.assertIn("/api/desktop/bootstrap", detail)

        with socketserver.TCPServer(("127.0.0.1", 0), _HtmlHandler) as srv:
            port_h = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            ok_h, detail_h = canary_guard._probe_canary_server(port_h)
            srv.shutdown()
            self.assertTrue(ok_h)
            self.assertIn("HTML valida", detail_h)

        ok_closed, _ = canary_guard._probe_canary_server(port_h)
        self.assertFalse(ok_closed)

    def test_rollback_guard_and_compile_fail_path(self) -> None:
        with mock.patch.object(canary_guard, "current_branch", return_value="main"), mock.patch.object(
            canary_guard, "_run_git"
        ) as m_git:
            msg = canary_guard.rollback_self_evolution()
            self.assertIn("Rollback omitido", msg)
            m_git.assert_not_called()

        with mock.patch.object(canary_guard, "current_branch", return_value="dev/auto-mejora"), mock.patch.object(
            canary_guard, "_run_git", return_value=(0, "")
        ) as m_git:
            msg = canary_guard.rollback_self_evolution()
            self.assertIn("Auto-Rollback ejecutado", msg)
            self.assertEqual(m_git.call_count, 2)

        with mock.patch.object(canary_guard, "compile_all_modules", return_value=(False, "syntax err")), mock.patch.object(
            canary_guard, "rollback_self_evolution"
        ) as m_rb:
            ok, msg = canary_guard.run_canary_boot_test(auto_rollback=True)
            self.assertFalse(ok)
            self.assertIn("syntax err", msg)
            m_rb.assert_called_once()

    def test_current_branch_and_diff_schema(self) -> None:
        br = canary_guard.current_branch(ROOT)
        self.assertTrue(isinstance(br, str) and len(br) > 0)
        info = canary_guard.get_evolution_diff()
        for key in ("branch", "has_changes", "stat", "working_tree", "diff"):
            self.assertIn(key, info)


class TestUpdater(unittest.TestCase):
    def setUp(self) -> None:
        self._cache_backup = dict(updater._UPDATE_CACHE)

    def tearDown(self) -> None:
        updater._UPDATE_CACHE.clear()
        updater._UPDATE_CACHE.update(self._cache_backup)

    def test_parse_semver_ordering(self) -> None:
        self.assertLess(updater._parse_semver("7.1.0-beta.1"), updater._parse_semver("7.1.0"))
        self.assertLess(updater._parse_semver("v7.0.9"), updater._parse_semver("v7.1.0"))
        self.assertEqual(updater._parse_semver("invalid"), (0, 0, 0, 1))

    def test_channel_and_repo_settings(self) -> None:
        mem = _MemoryStub()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            vfile = Path(tmp) / "VERSION.json"
            vfile.write_text(json.dumps({"version": "7.0.0", "repo": ""}), encoding="utf-8")
            with mock.patch.object(updater, "VERSION_FILE", vfile):
                ok_bad, _ = updater.set_update_channel("nightly", mem=mem)
                self.assertFalse(ok_bad)
                ok_beta, _ = updater.set_update_channel("beta", mem=mem)
                self.assertTrue(ok_beta)
                self.assertEqual(updater.get_update_channel(mem=mem), "beta")

                ok_rbad, _ = updater.set_update_repo("solo-nombre", mem=mem)
                self.assertFalse(ok_rbad)
                ok_rok, _ = updater.set_update_repo("https://github.com/myrmex/studio.git/", mem=mem)
                self.assertTrue(ok_rok)
                self.assertEqual(updater.get_update_repo(mem=mem), "myrmex/studio")
                saved_json = json.loads(vfile.read_text(encoding="utf-8"))
                self.assertEqual(saved_json["repo"], "myrmex/studio")

    def test_check_for_updates_releases_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            vfile = Path(tmp) / "VERSION.json"
            vfile.write_text(json.dumps({"version": "7.0.0", "repo": "acme/myrmex"}), encoding="utf-8")
            rel_payload = json.dumps(
                {
                    "tag_name": "v7.2.0",
                    "body": "Mejoras fase 3",
                    "assets": [{"name": "myrmex_v7.2.0.zip", "browser_download_url": "https://example.test/release.zip"}],
                    "zipball_url": "https://example.test/zipball.zip",
                }
            ).encode("utf-8")

            with mock.patch.object(updater, "VERSION_FILE", vfile), mock.patch.object(
                updater, "get_update_repo", return_value="acme/myrmex"
            ), mock.patch.object(updater, "get_update_channel", return_value="stable"), mock.patch.object(
                updater.urllib.request, "urlopen", return_value=_FakeHttpResponse(rel_payload)
            ):
                st = updater.check_for_updates(force=True)
                self.assertTrue(st["update_available"])
                self.assertEqual(st["latest_version"], "7.2.0")
                self.assertEqual(st["download_url"], "https://example.test/release.zip")

            raw_ver = json.dumps({"version": "7.3.0", "changelog": ["Fix A", "Fix B"]}).encode("utf-8")
            calls = {"n": 0}

            def _fake_urlopen(req, timeout=8):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise RuntimeError("rate limited")
                return _FakeHttpResponse(raw_ver)

            with mock.patch.object(updater, "VERSION_FILE", vfile), mock.patch.object(
                updater, "get_update_repo", return_value="acme/myrmex"
            ), mock.patch.object(updater, "get_update_channel", return_value="stable"), mock.patch.object(
                updater.urllib.request, "urlopen", side_effect=_fake_urlopen
            ):
                st2 = updater.check_for_updates(force=True)
                self.assertTrue(st2["update_available"])
                self.assertEqual(st2["latest_version"], "7.3.0")
                self.assertIn("Fix A", str(st2["release_notes"]))

    def test_apply_auto_update_protects_secrets_and_blocks_zip_slip(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            fake_root = Path(tmp) / "app"
            (fake_root / "myrmex" / "core").mkdir(parents=True, exist_ok=True); (fake_root / "core").mkdir(parents=True)
            (fake_root / "runtime").mkdir(parents=True)
            (fake_root / "core" / "memory.db").write_bytes(b"ORIGINAL_DB")
            (fake_root / "runtime" / "secrets.json").write_text('{"key":"keep"}', encoding="utf-8")

            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("repo-main/myrmex/core/new_mod.py", "ANSWER = 7\n")
                zf.writestr("repo-main/core/memory.db", b"CORRUPTED_DB")
                zf.writestr("repo-main/runtime/secrets.json", '{"key":"stolen"}')
                zf.writestr("repo-main/core/../../escaped.py", "EVIL = 1\n")
                zf.writestr("repo-main/VERSION.json", json.dumps({"version": "7.2.0"}))
            zip_bytes = buf.getvalue()

            fake_status = {
                "update_available": True,
                "current_version": "7.0.0",
                "latest_version": "7.2.0",
                "download_url": "https://example.test/update.zip",
            }
            with mock.patch.object(updater, "ROOT", fake_root), mock.patch.object(
                updater, "check_for_updates", return_value=fake_status
            ), mock.patch.object(
                updater.urllib.request, "urlopen", return_value=_FakeHttpResponse(zip_bytes)
            ), mock.patch.object(updater, "_schedule_silent_restart") as m_restart:
                ok, msg = updater.apply_auto_update()
                self.assertTrue(ok, msg)
                self.assertEqual((fake_root / "core" / "memory.db").read_bytes(), b"ORIGINAL_DB")
                self.assertEqual((fake_root / "runtime" / "secrets.json").read_text(encoding="utf-8"), '{"key":"keep"}')
                self.assertTrue((fake_root / "myrmex" / "core" / "new_mod.py").exists())
                self.assertFalse((Path(tmp) / "escaped.py").exists())
                m_restart.assert_called_once()


class TestSkillRouterHardening(unittest.TestCase):
    def test_qa_elo_playbook_dispatch_returns_bool_and_emits(self) -> None:
        mem = _MemoryStub()
        ws = {"name": "demo", "path": str(ROOT)}
        with mock.patch("myrmex.skills.visual_qa.run_visual_qa", return_value=(True, "QA Visual PASS")) as m_qa:
            res = skill_router.dispatch_skill_command("/qa", "http://127.0.0.1:8787", mem, ws, 1)
            self.assertIs(res, True)
            m_qa.assert_called_once_with(str(ROOT), "http://127.0.0.1:8787")
            self.assertTrue(any(ev[1] == "PASS" and "QA Visual PASS" in ev[2] for ev in mem.events))

        with mock.patch("myrmex.core.playbook.list_elo_ranking", return_value=[]):
            res_elo = skill_router.dispatch_skill_command("/elo", "", mem, ws, 1)
            self.assertIs(res_elo, True)

        with mock.patch("myrmex.core.playbook.list_playbook_lessons", return_value=[]):
            res_pb = skill_router.dispatch_skill_command("/playbook", "", mem, ws, 1)
            self.assertIs(res_pb, True)


class TestRulesAndHooksHardening(unittest.TestCase):
    def test_scan_secrets_skips_runtime_vault_and_flags_source_leak(self) -> None:
        fake_groq = "gsk_" + ("A" * 24)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ws = Path(tmp)
            (ws / "runtime" / "backups").mkdir(parents=True)
            (ws / "runtime" / "worktrees" / "wt1").mkdir(parents=True)
            (ws / "runtime" / "secrets.json").write_text(json.dumps({"groq": fake_groq}), encoding="utf-8")
            (ws / "runtime" / "mcp_servers.json").write_text(json.dumps({"token": fake_groq}), encoding="utf-8")
            (ws / "runtime" / "backups" / "old.json").write_text(fake_groq, encoding="utf-8")
            (ws / "runtime" / "worktrees" / "wt1" / "k.txt").write_text(fake_groq, encoding="utf-8")
            (ws / "app.py").write_text("VALUE = 1\n", encoding="utf-8")

            ok_clean, msg_clean = rules_engine.scan_secrets(str(ws))
            self.assertTrue(ok_clean, msg_clean)

            (ws / "leak.py").write_text(f"API_KEY = '{fake_groq}'\n", encoding="utf-8")
            ok_leak, msg_leak = rules_engine.scan_secrets(str(ws))
            self.assertFalse(ok_leak)
            self.assertIn("[GROQ_KEY] leak.py", msg_leak)

    def test_post_patch_and_nocturnal_safe_hook_pass_with_runtime_vault(self) -> None:
        fake_groq = "gsk_" + ("B" * 24)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ws = Path(tmp)
            (ws / "runtime").mkdir(parents=True)
            (ws / "runtime" / "secrets.json").write_text(json.dumps({"groq": fake_groq}), encoding="utf-8")
            (ws / "ok_mod.py").write_text("X = 42\n", encoding="utf-8")

            ok_h, msg_h = hooks_engine.execute_hook(str(ws), "post_patch")
            self.assertTrue(ok_h, msg_h)
            ok_n, msg_n = nocturnal_engine._safe_execute_hook(str(ws), "post_patch")
            self.assertTrue(ok_n, msg_n)


if __name__ == "__main__":
    unittest.main()
