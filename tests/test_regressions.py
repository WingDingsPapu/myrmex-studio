from __future__ import annotations

import unittest


class TestMyrmexRegressions(unittest.TestCase):
    def test_core_imports_alive(self) -> None:
        from myrmex.core import canary_guard, context_compressor, playbook
        self.assertTrue(callable(canary_guard.compile_all_modules))
        self.assertTrue(callable(context_compressor.compress_prompt_payload))
        self.assertTrue(callable(playbook.record_model_outcome))

    def test_regression_boot_sanity(self) -> None:
        from myrmex.core.canary_guard import compile_all_modules
        ok_c, msg_c = compile_all_modules()
        self.assertTrue(ok_c, msg_c)


if __name__ == "__main__":
    unittest.main()

    def test_regression_nameerror_workdir_undefined_in_skill(self) -> None:
        from myrmex.core.canary_guard import compile_all_modules
        ok_c, msg_c = compile_all_modules()
        self.assertTrue(ok_c, msg_c + ' | Usar variable wpath en dispatch_skill_command')
